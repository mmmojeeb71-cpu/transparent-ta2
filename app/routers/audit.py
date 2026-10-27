from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import (DEFAULTS, KIND_AR, SEV, admin_only, get_db, log, lt, set_setting, setting)
from ..database import Event, Outbox, User
from ..emailtpl import render
from ..mailer import MailError, mail_configured, provider, send_mail
from ..worker import process_outbox
from .sync import check_cloud, push_now, record, sync_status

router = APIRouter()
A = Depends(admin_only)


@router.get("/api/admin/events")
def events(min: str = "info", unread: int = 0, kind: str = "", severity: str = "", user_id: int = 0,
           limit: int = 100, offset: int = 0, db: Session = Depends(get_db), _=A):
    q = db.query(Event).order_by(Event.id.desc())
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


SETTING_KEYS = list(DEFAULTS.keys())


@router.get("/api/admin/settings")
def get_settings(db: Session = Depends(get_db), me=A):
    d = {k: setting(db, k) for k in SETTING_KEYS}
    d["admin_email"] = me.email
    d["pending_mail"] = db.query(Outbox).filter(Outbox.sent_at == None).count()      # noqa: E711
    return d


@router.put("/api/admin/settings")
def put_settings(b: dict, request: Request, db: Session = Depends(get_db), me=A):
    changed = []
    for k, v in b.items():
        if k == "admin_email":
            me.email = str(v).strip().lower()
            db.commit()
            changed.append(k)
        elif k in SETTING_KEYS:
            set_setting(db, k, v)
            changed.append(k)
    log(db, "settings_change", "warn", me, detail=", ".join(changed), request=request)
    return {"ok": True}


@router.get("/api/admin/sync/status")
def status(db: Session = Depends(get_db), _=A):
    return sync_status(db)


@router.post("/api/admin/sync/now")
def sync_now(db: Session = Depends(get_db), _=A):
    ok, msg = push_now(db, force=True)
    if not ok:
        raise HTTPException(502, f"تعذّرت المزامنة: {msg}")
    return {"ok": True, "result": msg}


@router.post("/api/admin/sync/test")
def sync_test(_=A):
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
def mail_test(b: MailTestIn, request: Request, db: Session = Depends(get_db), me=A):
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
def mail_retry(db: Session = Depends(get_db), _=A):
    db.query(Outbox).filter(Outbox.sent_at == None).update({"tries": 0, "last_error": ""})     # noqa: E711
    db.commit()
    sent, failed = process_outbox(50)
    return {"sent": sent, "failed": failed}


@router.get("/api/admin/diagnostics")
def diagnostics(db: Session = Depends(get_db), _=A):
    pend = db.query(Outbox).filter(Outbox.sent_at == None)       # noqa: E711
    return {"version": C.VERSION, "mode": C.MODE, "warnings": C.warnings(), "mail_provider": provider(),
            "db": "PostgreSQL" if not C.DATABASE_URL.startswith("sqlite") else "SQLite",
            "site_url": C.SITE_URL, "cloud_url": C.CLOUD_URL,
            "outbox": {"pending": pend.filter(Outbox.tries < 8).count(), "failed": pend.filter(Outbox.tries >= 8).count(),
                       "sent": db.query(Outbox).filter(Outbox.sent_at != None).count(),          # noqa: E711
                       "errors": [{"to": m.to_addr, "subject": m.subject, "error": m.last_error, "tries": m.tries}
                                  for m in pend.filter(Outbox.last_error != "").order_by(Outbox.id.desc()).limit(5)]}}


@router.get("/api/admin/status")
def live_status(db: Session = Depends(get_db), _=A):
    """مؤشرات الشريط الجانبي الحيّة (تُستعلم كل ~15 ثانية)."""
    from datetime import timedelta
    from ..core import secs
    from ..database import LabSession, Quiz
    unread = db.query(Event).filter(Event.is_read == 0, Event.severity != "info")
    pend = db.query(Outbox).filter(Outbox.sent_at == None)       # noqa: E711
    ses = next((s for s in db.query(LabSession).order_by(LabSession.id.desc()).limit(10) if secs(s.att_until) > 0), None)
    quiz = db.query(Quiz).filter(Quiz.active == 1).first()
    sy = sync_status(db)
    return {"mode": C.MODE, "version": C.VERSION,
            "alerts": {"count": unread.count(), "high": unread.filter(Event.severity == "high").count()},
            "mail": {"provider": provider(), "pending": pend.filter(Outbox.tries < 8).count(), "failed": pend.filter(Outbox.tries >= 8).count()},
            "sync": {"configured": bool(C.CLOUD_URL) and not sy["url_problem"], "pending": sy["pending"], "error": sy["error"],
                     "last": sy["last_sync"]} if C.MODE == "local" else None,
            "lab": {"local_url": C.LOCAL_URL, "ssid": C.HOTSPOT_SSID, "site_url": C.SITE_URL},
            "attendance": {"title": ses.title, "remaining": secs(ses.att_until)} if ses else None,
            "quiz": {"title": quiz.title, "remaining": secs(quiz.started_at + timedelta(seconds=quiz.duration))} if quiz else None}
