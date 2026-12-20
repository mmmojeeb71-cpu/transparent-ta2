import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session
from .. import config as C
from .. import storage
from ..core import (DEFAULTS, KIND_AR, SEV, TENANT_KEYS, _TZ, admin_only, get_db, log, lt, primary_only, set_setting, setting)
from ..database import Event, Outbox, User
from ..emailtpl import render
from ..mailer import MailError, mail_configured, provider, send_mail
from ..worker import process_outbox
from .sync import check_cloud, push_now, record, sync_status

router = APIRouter()
A = Depends(admin_only)
P = Depends(primary_only)


@router.get("/api/admin/events")
def events(min: str = "info", unread: int = 0, kind: str = "", severity: str = "", user_id: int = 0,
           limit: int = 100, offset: int = 0, since: str = "", until: str = "", q: str = "", device: str = "",
           db: Session = Depends(get_db), _=A):
    purge_old(db)
    qry_text, q = q.strip()[:60], db.query(Event).order_by(Event.id.desc())
    if device.strip():
        q = q.filter(Event.ua.ilike("%" + device.strip()[:30].replace("%", "").replace("_", "") + "%"))
    tz = timedelta(hours=_TZ["v"])
    for val, op in ((since, "ge"), (until, "lt")):               # تاريخ بتوقيت المعيد YYYY-MM-DD؛ until شامل لذلك اليوم
        if val:
            try:
                d = datetime.strptime(val[:10], "%Y-%m-%d") + (timedelta(days=1) if op == "lt" else timedelta(0)) - tz
            except ValueError:
                raise HTTPException(422, "صيغة التاريخ YYYY-MM-DD")
            q = q.filter(Event.at >= d) if op == "ge" else q.filter(Event.at < d)
    if qry_text:
        like = "%" + qry_text.replace("%", "").replace("_", "") + "%"
        q = q.filter(or_(Event.actor_name.ilike(like), Event.target.ilike(like), Event.detail.ilike(like), Event.ip.ilike(like)))
    if min in SEV and SEV[min] > 0:
        q = q.filter(Event.severity.in_([k for k, v in SEV.items() if v >= SEV[min]]))
    if unread:
        q = q.filter(Event.is_read == 0)
    if kind:
        q = q.filter(Event.kind == kind)
    if severity:
        q = q.filter(Event.severity == severity)
    if user_id:
        q = q.filter(Event.actor_id == user_id)
    total = q.count()
    rows = q.offset(offset).limit(min_(limit, 300)).all()
    return {"total": total, "rows": [{"id": e.id, "at": lt(e.at, "%Y-%m-%d %H:%M:%S"), "severity": e.severity,
                                      "kind": e.kind, "label": KIND_AR.get(e.kind, e.kind), "actor": e.actor_name,
                                      "target": e.target, "detail": e.detail, "ip": e.ip, "ua": e.ua,
                                      "node": e.node, "read": bool(e.is_read)} for e in rows]}


def min_(a, b):
    return a if a < b else b


_PURGED: dict = {}


def purge_old(db, force=False) -> int:
    """مدة الاحتفاظ (event_retention_days، 0 = بلا حذف): تُحذف أحداث info/warn الأقدم منها مرة كل ساعة كحد أقصى لكل معيد؛
    الأحداث الخطيرة (high) لا تُحذف تلقائياً. العملية نفسها تُسجَّل في السجل."""
    try:
        days = int(setting(db, "event_retention_days") or 0)
    except ValueError:
        return 0
    t = getattr(db, "tenant", None)
    if days < 30 or t in (None, -1) or (not force and time.time() - _PURGED.get(t, 0) < 3600):
        return 0
    _PURGED[t] = time.time()
    n = db.query(Event).filter(Event.at < datetime.utcnow() - timedelta(days=days), Event.severity.in_(["info", "warn"])).delete(synchronize_session=False)
    db.commit()
    if n:
        log(db, "events_purge", "info", None, detail=f"حُذف {n} حدثاً أقدم من {days} يوماً", owner=t)
    return n


@router.get("/api/admin/events/export")
def events_export(request: Request, since: str = "", until: str = "", kind: str = "", severity: str = "", device: str = "", q: str = "",
                  db: Session = Depends(get_db), me=A):
    """تصدير CSV للأحداث المصفّاة (حتى 5000 صف) — والتصدير نفسه يُسجَّل في السجل."""
    import csv
    import io
    from fastapi.responses import Response
    data = events(min="info", unread=0, kind=kind, severity=severity, user_id=0, limit=300, offset=0, since=since, until=until, q=q, device=device, db=db, _=me)
    rows, off = list(data["rows"]), 300
    while off < min(data["total"], 5000):
        rows += events(min="info", unread=0, kind=kind, severity=severity, user_id=0, limit=300, offset=off, since=since, until=until, q=q, device=device, db=db, _=me)["rows"]
        off += 300
    o = io.StringIO()
    w = csv.writer(o)
    w.writerow(["id", "time", "severity", "kind", "actor", "target", "detail", "ip", "device"])
    safe = lambda v: ("'" + str(v)) if str(v)[:1] in "=+-@" else v                       # noqa: E731 — يمنع حقن الصيغ في Excel
    for r in rows:
        w.writerow([r["id"], r["at"], r["severity"], r["label"], safe(r["actor"]), safe(r["target"]), safe(r["detail"]), r["ip"], safe(r["ua"])])
    log(db, "events_export", "warn", me, detail=f"{len(rows)} صفاً", request=request)
    return Response("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="events.csv"'})


@router.get("/api/admin/alerts/count")
def alert_count(db: Session = Depends(get_db), _=A):
    return {"count": db.query(Event).filter(Event.is_read == 0, Event.severity != "info").count(),
            "high": db.query(Event).filter(Event.is_read == 0, Event.severity == "high").count()}


class ReadIn(BaseModel):
    ids: list[int] = []
    all: bool = False


@router.post("/api/admin/events/read")
def mark_read(b: ReadIn, db: Session = Depends(get_db), _=A):
    q = db.query(Event).filter(Event.is_read == 0)
    if not b.all:
        q = q.filter(Event.id.in_(b.ids))
    q.update({"is_read": 1}, synchronize_session=False)
    db.commit()
    return {"ok": True}


NODE_KEYS = ("max_login_fails", "lockout_minutes", "block_shared_device", "same_ip_check", "auto_sync", "tz_offset")


def _editable(me):
    """المعيد السحابي يضبط تنبيهاته فقط. المعيد الأصل على اللابتوب يضبط أيضاً إعدادات العقدة المحلية."""
    return list(TENANT_KEYS) + (list(NODE_KEYS) if (me.role == "admin" and C.MODE == "local") else [])


@router.get("/api/admin/settings")
def get_settings(db: Session = Depends(get_db), me=A):
    d = {k: setting(db, k) for k in _editable(me)}
    d["editable"] = _editable(me)
    d["admin_email"] = me.email
    d["pending_mail"] = db.query(Outbox).filter(Outbox.sent_at == None).count() if me.role == "admin" else 0      # noqa: E711
    return d


@router.put("/api/admin/settings")
def put_settings(b: dict, request: Request, db: Session = Depends(get_db), me=A):
    changed = []
    if "event_retention_days" in b:
        try:
            d = int(b["event_retention_days"])
        except (TypeError, ValueError):
            d = -1
        if d != 0 and not 30 <= d <= 3650:
            raise HTTPException(422, "مدة الاحتفاظ: 0 (بلا حذف) أو من 30 إلى 3650 يوماً")
    for k, v in b.items():
        if k == "admin_email":
            changed.append(f"{k}: {me.email} ← {str(v).strip().lower()}")
            me.email = str(v).strip().lower()
            db.commit()
        elif k in _editable(me):
            old = setting(db, k)
            if str(old) != str(v):
                changed.append(f"{k}: {old} ← {v}")
            set_setting(db, k, v)
    log(db, "settings_change", "warn", me, detail="; ".join(changed)[:900] or "بلا تغيير", request=request)
    return {"ok": True}


@router.get("/api/admin/sync/status")
def status(db: Session = Depends(get_db), _=P):
    return sync_status(db)


@router.post("/api/admin/sync/now")
def sync_now(db: Session = Depends(get_db), _=P):
    ok, msg = push_now(db, force=True)
    if not ok:
        raise HTTPException(502, f"تعذّرت المزامنة: {msg}")
    return {"ok": True, "result": msg}


@router.post("/api/admin/sync/test")
def sync_test(_=P):
    if C.MODE != "local":
        raise HTTPException(400, "اختبار الاتصال يُجرى من اللابتوب")
    steps = check_cloud()
    ok = all(s[1] for s in steps)
    record("test", ok, "؛ ".join(f"{n}: {'✓' if g else '✗'}" for n, g, _ in steps)[:290])
    return {"ok": ok, "steps": [{"name": n, "ok": g, "detail": d} for n, g, d in steps]}


# ───────── تشخيص البريد
class MailTestIn(BaseModel):
    to: str = ""


@router.post("/api/admin/mail/test")
def mail_test(b: MailTestIn, request: Request, db: Session = Depends(get_db), me=P):
    to = (b.to or me.email or "").strip()
    if "@" not in to:
        raise HTTPException(422, "اكتب بريد المستلم (أو احفظ بريد المعيد في الإعدادات)")
    try:
        send_mail(to, f"اختبار البريد — {C.SITE_NAME}",
                  render("✅ البريد يعمل بنجاح", rows=[("النسخة", "محلية" if C.MODE == "local" else "سحابية"), ("الطريقة", provider()),
                                                       ("المستلم", to)], note="هذه رسالة اختبار من لوحة التشخيص."))
    except MailError as e:
        log(db, "email_failed", "warn", me, target=to, detail=str(e)[:200], request=request)
        raise HTTPException(502, str(e))
    except Exception as e:                                       # noqa: BLE001
        raise HTTPException(502, f"فشل الإرسال: {str(e)[:200]}")
    return {"ok": True, "provider": provider()}


@router.post("/api/admin/mail/retry")
def mail_retry(request: Request, db: Session = Depends(get_db), me=P):
    db.query(Outbox).filter(Outbox.sent_at == None).update({"tries": 0, "last_error": ""})     # noqa: E711
    db.commit()
    sent, failed = process_outbox(50)
    log(db, "mail_retry", "info", me, detail=f"أُرسل {sent} وفشل {failed}", request=request)
    return {"sent": sent, "failed": failed}


@router.get("/api/admin/diagnostics")
def diagnostics(db: Session = Depends(get_db), _=P):
    pend = db.query(Outbox).filter(Outbox.sent_at == None)       # noqa: E711
    return {"version": C.VERSION, "mode": C.MODE, "warnings": C.warnings(), "mail_provider": provider(),
            "db": "PostgreSQL" if not C.DATABASE_URL.startswith("sqlite") else "SQLite",
            "site_url": C.SITE_URL, "cloud_url": C.CLOUD_URL, "storage": storage.status(),
            "outbox": {"pending": pend.filter(Outbox.tries < 8).count(), "failed": pend.filter(Outbox.tries >= 8).count(),
                       "sent": db.query(Outbox).filter(Outbox.sent_at != None).count(),          # noqa: E711
                       "errors": [{"to": m.to_addr, "subject": m.subject, "error": m.last_error, "tries": m.tries}
                                  for m in pend.filter(Outbox.last_error != "").order_by(Outbox.id.desc()).limit(5)]}}


@router.post("/api/admin/storage/test")
def storage_test(request: Request, db: Session = Depends(get_db), me=P):
    """إعادة اختبار فعلي لكل مزوّدي التخزين الآن (كتابة ← قراءة ← حذف) وترحيل ما على القرص المحلي."""
    import threading
    st = storage.status(retest=True)
    threading.Thread(target=storage.migrate_local, daemon=True).start()
    log(db, "storage_test", "info", me, detail=f"النشط: {st['active_label']}", request=request)
    return st


@router.get("/api/admin/status")
def live_status(db: Session = Depends(get_db), me=A):
    """مؤشرات الشريط الجانبي الحيّة (تُستعلم كل ~15 ثانية)."""
    from datetime import timedelta
    from ..core import secs
    from ..database import LabSession, Quiz
    unread = db.query(Event).filter(Event.is_read == 0, Event.severity != "info")
    pend = db.query(Outbox).filter(Outbox.sent_at == None)       # noqa: E711
    ses = next((s for s in db.query(LabSession).order_by(LabSession.id.desc()).limit(10) if secs(s.att_until) > 0), None)
    quiz = db.query(Quiz).filter(Quiz.active == 1).first()
    prim = me.role == "admin"
    sy = sync_status(db) if (prim and C.MODE == "local") else None
    return {"mode": C.MODE, "version": C.VERSION,
            "alerts": {"count": unread.count(), "high": unread.filter(Event.severity == "high").count()},
            "mail": {"provider": provider(), "pending": pend.filter(Outbox.tries < 8).count(), "failed": pend.filter(Outbox.tries >= 8).count()} if prim else None,
            "role": me.role, "kind": me.kind,
            "sync": {"configured": bool(C.CLOUD_URL) and not sy["url_problem"], "pending": sy["pending"], "error": sy["error"],
                     "last": sy["last_sync"]} if sy else None,
            "lab": {"local_url": C.LOCAL_URL, "ssid": C.HOTSPOT_SSID, "site_url": C.SITE_URL} if prim else {"site_url": C.SITE_URL},
            "attendance": {"title": ses.title, "remaining": secs(ses.att_until)} if ses else None,
            "quiz": {"title": quiz.title, "remaining": secs(quiz.started_at + timedelta(seconds=quiz.duration))} if quiz else None}
