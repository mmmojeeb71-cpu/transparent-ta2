"""المزامنة بين اللابتوب والسحابة (ثنائية الاتجاه، تلقائية كل دقيقة عند تغيّر البيانات)."""
import hashlib, json, secrets, urllib.request
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import get_db, log, lt, primary_id, set_setting, setting, username_taken
from ..database import (Attempt, Attendance, Batch, Event, LabSession, Outbox, Quiz, SessionLocal, SyncLog, User, now)
from ..mailer import MailError, mail_configured, provider, send_mail
from ..netutil import explain_exc, url_problem

router = APIRouter()


def _ep(dt):
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) if dt else None


def _dt(ep):
    return datetime.utcfromtimestamp(ep) if ep else None


def _iso(s):
    return datetime.fromisoformat(s) if s else now()


# ───────── جهة اللابتوب
def _scope(db):
    """كل المزامنة تخص المعيد الأصل فقط؛ المعيدون السحابيون الآخرون لا يظهرون هنا إطلاقاً."""
    pid = primary_id(db)
    if pid is None:
        raise HTTPException(503, "لا يوجد حساب معيد أصل بعد")
    db.tenant = pid
    return pid


def build_payload(db):
    _scope(db)
    bn = {b.id: b.name for b in db.query(Batch)}
    sess = db.query(LabSession).all()
    suid = {s.id: s.uid for s in sess}
    users = {u.id: u for u in db.query(User)}
    students = [{"username": u.username, "email": u.email, "name": u.name, "pw_hash": u.pw_hash,
                 "batch": bn.get(u.batch_id, ""), "status": u.status} for u in users.values() if u.role == "student"]
    sessions = [{"uid": s.uid, "title": s.title, "created_at": s.created_at.isoformat(), "att_mode": s.att_mode,
                 "att_until": _ep(s.att_until), "att_opened_at": _ep(s.att_opened_at), "att_total": s.att_total,
                 "late_after": s.late_after, "batch": bn.get(s.batch_id, "")} for s in sess]
    attendance = [{"session": suid[a.session_id], "username": users[a.user_id].username, "status": a.status,
                   "method": a.method, "at": a.at.isoformat(), "ip": a.ip, "note": a.note}
                  for a in db.query(Attendance).filter_by(source="local")
                  if a.session_id in suid and a.user_id in users]
    quizzes = []
    for q in db.query(Quiz):
        res = [{"username": users[a.user_id].username, "score": a.score, "total": a.total,
                "at": a.submitted_at.isoformat(), "violations": a.violations}
               for a in db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None)   # noqa: E711
               if a.user_id in users]
        quizzes.append({"uid": q.uid, "session": suid.get(q.session_id), "title": q.title, "duration": q.duration,
                        "opts": q.opts, "results": res})
    return {"students": students, "sessions": sessions, "attendance": attendance, "quizzes": quizzes}


class SyncError(Exception):
    pass


def _call(path, payload=None, timeout=90):
    bad = url_problem(C.CLOUD_URL)
    if bad:
        raise SyncError(f"CLOUD_URL غير صالح: {bad}")
    req = urllib.request.Request(C.CLOUD_URL + path, json.dumps(payload).encode() if payload is not None else None,
                                 method="POST" if payload is not None else "GET",
                                 headers={"Content-Type": "application/json", "X-API-Key": C.SYNC_API_KEY,
                                          "User-Agent": "TransparentTA-Sync/" + C.VERSION})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except SyncError:
        raise
    except Exception as e:                                       # noqa: BLE001
        raise SyncError(explain_exc(e, C.CLOUD_URL)) from e


def record(direction, ok, detail):
    """سجل المزامنة في جلسة مستقلة كي لا يتأثر بأي تراجع في المعاملة الرئيسية."""
    try:
        with SessionLocal() as d:
            d.add(SyncLog(direction=direction, ok=int(ok), detail=str(detail)[:300]))
            d.commit()
            old = d.query(SyncLog.id).order_by(SyncLog.id.desc()).offset(60).first()
            if old:
                d.query(SyncLog).filter(SyncLog.id <= old[0]).delete()
                d.commit()
    except Exception:                                            # noqa: BLE001
        pass


def check_cloud():
    """فحص الاتصال بالاستضافة قبل أي مزامنة: يرجع قائمة خطوات (اسم، نجاح، تفصيل)."""
    steps = []
    bad = url_problem(C.CLOUD_URL)
    steps.append(("صحة رابط CLOUD_URL", not bad, bad or C.CLOUD_URL))
    if bad:
        return steps
    try:
        h = _call("/api/health", timeout=60)
    except SyncError as e:
        steps.append(("الوصول إلى الاستضافة", False, str(e)))
        return steps
    steps.append(("الوصول إلى الاستضافة", True, f"الإصدار {h.get('version', '؟')}"))
    steps.append(("الاستضافة بوضع cloud", h.get("mode") == "cloud",
                  "سليم" if h.get("mode") == "cloud" else f"الوضع الحالي '{h.get('mode')}' — اضبط APP_MODE=cloud على Render"))
    steps.append(("مفتاح المزامنة SYNC_API_KEY", bool(h.get("key_ok")),
                  "متطابق" if h.get("key_ok") else "غير متطابق مع الاستضافة (أو غير مضبوط هناك)"))
    steps.append(("قاعدة بيانات الاستضافة", bool(h.get("db_persistent")),
                  "PostgreSQL" if h.get("db_persistent") else "SQLite مؤقتة: ستُمسح البيانات — ضع DATABASE_URL"))
    steps.append(("البريد على الاستضافة", h.get("mail") in ("brevo", "smtp"),
                  {"brevo": "Brevo (HTTPS)", "smtp": "SMTP (محجوب على Render المجاني)", "none": "غير مضبوط"}.get(h.get("mail"), "؟")))
    return steps


def push_now(db: Session, force=False):
    """رفع التغييرات (إن وُجدت) ثم السحب دائماً: تحضير الطلاب الأونلاين وأحداث السحابة، ثم ترحيل بريد السحابة إن لزم."""
    if C.MODE != "local":
        return False, "المزامنة تُشغَّل من اللابتوب (APP_MODE=local)"
    _scope(db)
    bad = url_problem(C.CLOUD_URL)
    if bad:
        set_setting(db, "sync_error", f"CLOUD_URL: {bad}")
        return False, f"CLOUD_URL: {bad}"

    def fail(msg):
        streak = int(setting(db, "sync_fail_streak") or 0) + 1
        set_setting(db, "sync_fail_streak", streak)
        set_setting(db, "sync_error", str(msg)[:250])
        record("push", False, msg)
        if streak in (1, 30):
            log(db, "sync_failed", "warn", detail=str(msg)[:200])
        return False, str(msg)[:250]

    payload = build_payload(db)
    h = hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    res = None
    if force or setting(db, "sync_hash") != h:
        try:
            res = _call("/api/sync/receive", payload)
        except SyncError as e:
            return fail(e)
        set_setting(db, "sync_hash", h)
        record("push", True, f"طلاب {res.get('students', 0)} • حضور جديد {res.get('attendance_added', 0)} • نتائج {res.get('results_synced', 0)}")
    try:
        got = pull(db)
        if got["attendance"] or got["events"]:
            record("pull", True, f"حضور أونلاين جديد {got['attendance']} • أحداث سحابية {got['events']}")
        relayed = relay_outbox(db)
        if relayed:
            record("pull", True, f"أُرسل {relayed} رسالة بريد نيابةً عن السحابة")
    except SyncError as e:
        if res is None:
            return fail(e)
        set_setting(db, "sync_error", "فشل السحب: " + str(e)[:200])
        record("pull", False, str(e))
    except Exception as e:                                       # noqa: BLE001
        set_setting(db, "sync_error", "خطأ في السحب: " + str(e)[:200])
        record("pull", False, str(e))
        if res is None:
            return False, str(e)[:200]
    set_setting(db, "sync_fail_streak", 0)
    if res is not None or not setting(db, "sync_error").startswith("فشل"):
        set_setting(db, "sync_error", "")
    set_setting(db, "last_sync", lt_now())
    return True, res if res is not None else "لا تغييرات للرفع"


def lt_now():
    from ..core import lt
    return lt(now(), "%Y-%m-%d %H:%M:%S")


def pull(db: Session) -> dict:
    _scope(db)
    since = int(setting(db, "cloud_event_cursor") or 0)
    d = _call(f"/api/sync/pull?since={since}")
    sess = {s.uid: s for s in db.query(LabSession)}
    bn = {b.name: b.id for b in db.query(Batch)}
    for s in d["sessions"]:
        if s["uid"] not in sess:
            ns = LabSession(uid=s["uid"], title=s["title"], created_at=_iso(s["created_at"]), att_mode="online",
                            batch_id=bn.get(s.get("batch")))
            db.add(ns)
            db.flush()
            sess[s["uid"]] = ns
    users = {u.username: u.id for u in db.query(User)}
    n_att = n_ev = 0
    for a in d["attendance"]:
        s, uid = sess.get(a["session"]), users.get(a["username"])
        if s and uid and not db.query(Attendance).filter_by(session_id=s.id, user_id=uid).first():
            db.add(Attendance(session_id=s.id, user_id=uid, status=a["status"], method=a["method"], source="cloud",
                              at=_iso(a["at"]), ip=a.get("ip", "")))
            n_att += 1
    for e in d["events"]:
        if not db.query(Event).filter_by(uid=e["uid"]).first():
            db.add(Event(uid=e["uid"], at=_iso(e["at"]), severity=e["severity"], kind=e["kind"], actor_name=e["actor_name"],
                         target=e["target"], detail=e["detail"], ip=e["ip"], ua=e["ua"], node="cloud"))
            n_ev += 1
    if d.get("last_event_id"):
        set_setting(db, "cloud_event_cursor", d["last_event_id"])
    db.commit()
    return {"attendance": n_att, "events": n_ev}


def relay_outbox(db: Session) -> int:
    """إن لم يكن للسحابة مزوّد بريد (Brevo)، يرسل اللابتوب رسائلها عبر Gmail ثم يؤكد ذلك."""
    if not mail_configured():
        return 0
    items = _call("/api/sync/outbox?limit=20").get("items", [])
    sent, failed = [], []
    for m in items:
        try:
            send_mail(m["to"], m["subject"], m["html"])
            sent.append(m["id"])
        except MailError as e:
            if e.offline or not e.permanent:
                break
            failed.append({"id": m["id"], "error": str(e)[:200]})
    if sent or failed:
        _call("/api/sync/outbox/ack", {"sent": sent, "failed": failed})
    return len(sent)


def sync_status(db):
    if C.MODE == "local":
        _scope(db)
    pending = False
    if C.MODE == "local" and C.CLOUD_URL:
        payload = build_payload(db)
        pending = setting(db, "sync_hash") != hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {"mode": C.MODE, "cloud_url": C.CLOUD_URL, "url_problem": url_problem(C.CLOUD_URL) if C.MODE == "local" else "",
            "last_sync": setting(db, "last_sync"), "error": setting(db, "sync_error"), "pending": pending,
            "fail_streak": int(setting(db, "sync_fail_streak") or 0),
            "log": [{"at": lt(r.at, "%Y-%m-%d %H:%M:%S"), "direction": r.direction, "ok": bool(r.ok), "detail": r.detail}
                    for r in db.query(SyncLog).order_by(SyncLog.id.desc()).limit(20)]}


# ───────── جهة السحابة
def key_ok(x_api_key: str) -> bool:
    if C.SYNC_API_KEY in ("", "change-me"):
        return False
    return secrets.compare_digest(x_api_key.strip().encode(), C.SYNC_API_KEY.encode())


def _key(x_api_key: str):
    if C.MODE != "cloud":
        raise HTTPException(403, "هذه النسخة ليست سحابية (APP_MODE يجب أن يكون cloud)")
    if C.SYNC_API_KEY in ("", "change-me"):
        raise HTTPException(503, "SYNC_API_KEY غير مضبوط على الاستضافة")
    if not key_ok(x_api_key):
        raise HTTPException(401, "مفتاح المزامنة غير صحيح")


class SyncIn(BaseModel):
    students: list[dict]
    sessions: list[dict]
    attendance: list[dict]
    quizzes: list[dict]


@router.post("/api/sync/receive")
def receive(b: SyncIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    _scope(db)

    def batch_id(name):
        if not name:
            return None
        r = db.query(Batch).filter_by(name=name).first()
        if not r:
            r = Batch(name=name)
            db.add(r)
            db.flush()
        return r.id
    umap = {}
    for s in b.students:
        u = db.query(User).filter_by(username=s["username"]).first()
        if not u and username_taken(s["username"]):
            continue                                             # الاسم محجوز لمعيد آخر على المنصة
        if not u:
            u = User(username=s["username"], role="student", pw_hash=s["pw_hash"])
            db.add(u)
        u.email, u.name, u.pw_hash, u.status = s.get("email", ""), s.get("name", ""), s["pw_hash"], s.get("status", "active")
        u.batch_id = batch_id(s.get("batch"))
        db.flush()
        umap[u.username] = u.id
    smap, n_att, n_res = {}, 0, 0
    for s in b.sessions:
        ls = db.query(LabSession).filter_by(uid=s["uid"]).first()
        if not ls:
            ls = LabSession(uid=s["uid"], created_at=_iso(s["created_at"]))
            db.add(ls)
        ls.title, ls.att_mode, ls.att_until = s["title"], s["att_mode"], _dt(s["att_until"])
        ls.att_opened_at, ls.att_total, ls.late_after = _dt(s["att_opened_at"]), s["att_total"], s["late_after"]
        ls.batch_id = batch_id(s.get("batch"))
        db.flush()
        smap[s["uid"]] = ls.id
    for a in b.attendance:
        sid, uid = smap.get(a["session"]), umap.get(a["username"])
        if not sid or not uid:
            continue
        ex = db.query(Attendance).filter_by(session_id=sid, user_id=uid).first()
        if ex and ex.source == "cloud" and a["method"] != "manual":
            continue                                             # تحضير أونلاين سابق يبقى كما هو
        if not ex:
            ex = Attendance(session_id=sid, user_id=uid)
            db.add(ex)
            n_att += 1
        ex.status, ex.method, ex.source, ex.at, ex.ip, ex.note = a["status"], a["method"], "local", _iso(a["at"]), a.get("ip", ""), a.get("note", "")
    for qd in b.quizzes:
        if not qd.get("session") or qd["session"] not in smap:
            continue
        q = db.query(Quiz).filter_by(uid=qd["uid"]).first()
        if not q:
            q = Quiz(uid=qd["uid"], questions="[]", active=0)
            db.add(q)
        q.session_id, q.title, q.duration, q.opts = smap[qd["session"]], qd["title"], qd["duration"], qd.get("opts", "{}")
        db.flush()
        for r in qd["results"]:
            uid = umap.get(r["username"])
            if not uid:
                continue
            at = db.query(Attempt).filter_by(quiz_id=q.id, user_id=uid).first()
            if not at:
                at = Attempt(quiz_id=q.id, user_id=uid)
                db.add(at)
            at.score, at.total, at.violations, at.submitted_at = r["score"], r["total"], r.get("violations", 0), _iso(r["at"])
            n_res += 1
    db.commit()
    return {"ok": True, "students": len(umap), "sessions": len(smap), "attendance_added": n_att, "results_synced": n_res}


@router.get("/api/sync/pull")
def pull_ep(since: int = 0, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    _scope(db)
    users = {u.id: u.username for u in db.query(User)}
    ses = {s.id: s for s in db.query(LabSession)}
    bn = {b.id: b.name for b in db.query(Batch)}
    rows = db.query(Attendance).filter_by(source="cloud").all()
    need = {a.session_id for a in rows if a.session_id in ses}
    evs = db.query(Event).filter(Event.id > since).order_by(Event.id).limit(500).all()
    return {"sessions": [{"uid": ses[i].uid, "title": ses[i].title, "created_at": ses[i].created_at.isoformat(),
                          "batch": bn.get(ses[i].batch_id, "")} for i in need],
            "attendance": [{"session": ses[a.session_id].uid, "username": users.get(a.user_id, ""), "status": a.status,
                            "method": a.method, "at": a.at.isoformat(), "ip": a.ip}
                           for a in rows if a.session_id in ses and a.user_id in users],
            "events": [{"uid": e.uid, "at": e.at.isoformat(), "severity": e.severity, "kind": e.kind,
                        "actor_name": e.actor_name, "target": e.target, "detail": e.detail, "ip": e.ip, "ua": e.ua} for e in evs],
            "last_event_id": evs[-1].id if evs else since}


@router.get("/api/sync/outbox")
def outbox_out(limit: int = 20, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    if provider() != "none":                                     # للسحابة مزوّد بريد خاص بها: لا حاجة للترحيل
        return {"items": []}
    rows = db.query(Outbox).filter(Outbox.sent_at == None, Outbox.tries < 8).order_by(Outbox.id).limit(min(limit, 50)).all()   # noqa: E711
    return {"items": [{"id": m.id, "to": m.to_addr, "subject": m.subject, "html": m.html} for m in rows]}


class AckIn(BaseModel):
    sent: list[int] = []
    failed: list[dict] = []


@router.post("/api/sync/outbox/ack")
def outbox_ack(b: AckIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    for m in db.query(Outbox).filter(Outbox.id.in_(b.sent)):
        m.sent_at, m.html, m.last_error = now(), "", "أُرسلت عبر اللابتوب"
    for f in b.failed:
        m = db.get(Outbox, f.get("id"))
        if m:
            m.tries, m.last_error = 8, str(f.get("error", ""))[:240]
    db.commit()
    return {"ok": True}
