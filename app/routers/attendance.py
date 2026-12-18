import time
import uuid
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import STAFF, STATUS_AR, admin_only, get_db, log, lt, need, secs
from .. import antifraud as AF
from ..database import Attempt, Attendance, Batch, LabSession, Quiz, Subject, User, now
from .sync import push_now

router = APIRouter()
A = Depends(need("attendance.manage"))


def _secret(s) -> str:
    """سرّ الرمز المتغيّر: مشتق من سرّ التطبيق ومعرّف المحاضرة؛ لا يُخزَّن ولا يُرسل للطالب."""
    return f"{C.APP_SECRET}|{s.uid}"


def _eligible(db, s):
    q = db.query(User).filter_by(role="student", status="active")
    if s.batch_id:
        q = q.filter(User.batch_id == s.batch_id)
    return q.order_by(User.name, User.username).all()


def _quiet_push(db):
    if C.MODE == "local" and C.CLOUD_URL:
        try:
            push_now(db, force=True)
        except Exception:                                        # noqa: BLE001
            pass


@router.get("/api/admin/sessions")
def sessions(db: Session = Depends(get_db), _=A):
    bn = {b.id: b.name for b in db.query(Batch)}
    sn = {s.id: s.name for s in db.query(Subject)}
    return [{"id": s.id, "title": s.title, "date": lt(s.created_at), "batch": bn.get(s.batch_id, "كل الدفعات"),
             "subject": sn.get(s.subject_id, ""), "open": secs(s.att_until) > 0, "mode": s.att_mode}
            for s in db.query(LabSession).order_by(LabSession.id.desc())]


class SessionIn(BaseModel):
    title: str
    subject_id: int | None = None
    batch_id: int | None = None


@router.post("/api/admin/sessions")
def new_session(b: SessionIn, request: Request, db: Session = Depends(get_db), me=A):
    s = LabSession(uid=uuid.uuid4().hex, title=b.title.strip() or "محاضرة معمل",
                   subject_id=b.subject_id or None, batch_id=b.batch_id or None)
    db.add(s)
    db.commit()
    log(db, "session_create", "info", me, target=s.title, request=request)
    return {"id": s.id}


@router.delete("/api/admin/sessions/{sid}")
def del_session(sid: int, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    s = db.get(LabSession, sid)
    if s:
        for q in db.query(Quiz).filter_by(session_id=sid):
            db.query(Attempt).filter_by(quiz_id=q.id).delete()
            db.delete(q)
        db.query(Attendance).filter_by(session_id=sid).delete()
        log(db, "session_delete", "warn", me, target=s.title, request=request)
        db.delete(s)
        db.commit()
    return {"ok": True}


class OpenIn(BaseModel):
    mode: str = "local"               # local | online | both
    minutes: float = 10
    late_after: float = 0
    req_code: bool = False            # رمز متغيّر من 4 أرقام يتغيّر كل 30 ثانية ويُعرض على شاشة المعيد فقط


@router.post("/api/admin/sessions/{sid}/attendance/open")
def open_att(sid: int, b: OpenIn, request: Request, db: Session = Depends(get_db), me=A):
    s = db.get(LabSession, sid)
    if not s:
        raise HTTPException(404, "غير موجود")
    allowed = ("online",) if C.MODE == "cloud" else ("local", "online", "both")
    if b.mode not in allowed or b.minutes <= 0:
        raise HTTPException(422, "خيار غير صالح لهذه النسخة")
    s.att_mode, s.att_total = b.mode, int(b.minutes * 60)
    s.att_opened_at, s.att_until = now(), now() + timedelta(seconds=int(b.minutes * 60))
    s.late_after = int(b.late_after * 60)
    s.req_code = 1 if b.req_code else 0
    db.commit()
    log(db, "attendance_open", "info", me, target=s.title,
        detail=f"النمط: {b.mode} — المدة {b.minutes} د — التأخير بعد {b.late_after} د", request=request)
    cloud = None
    if C.MODE == "local" and b.mode in ("online", "both"):
        ok, msg = push_now(db, force=True)
        cloud = {"ok": ok, "msg": str(msg)[:160]}
        if not ok:
            log(db, "sync_failed", "high", me, target=s.title, detail="تعذّر فتح التحضير أونلاين: " + str(msg)[:150], request=request)
    return {"ok": True, "cloud": cloud}


class MinIn(BaseModel):
    minutes: float = 5


@router.post("/api/admin/sessions/{sid}/attendance/extend")
def extend_att(sid: int, b: MinIn, request: Request, db: Session = Depends(get_db), me=A):
    s = db.get(LabSession, sid)
    if not s or not s.att_mode:
        raise HTTPException(404, "غير موجود")
    base = s.att_until if secs(s.att_until) > 0 else now()
    s.att_until = base + timedelta(minutes=b.minutes)
    s.att_total = max(s.att_total, secs(s.att_until))
    db.commit()
    log(db, "attendance_extend", "info", me, target=f"جلسة {sid}", detail=f"+{b.minutes} دقيقة", request=request)
    _quiet_push(db)
    return {"ok": True}


@router.post("/api/admin/sessions/{sid}/attendance/close")
def close_att(sid: int, request: Request, db: Session = Depends(get_db), me=A):
    s = db.get(LabSession, sid)
    if s:
        s.att_until = None
        db.commit()
        log(db, "attendance_close", "info", me, target=s.title, request=request)
        _quiet_push(db)
    return {"ok": True}


@router.get("/api/admin/sessions/{sid}/live")
def live(sid: int, db: Session = Depends(get_db), _=A):
    s = db.get(LabSession, sid)
    if not s:
        raise HTTPException(404, "غير موجود")
    att = {a.user_id: a for a in db.query(Attendance).filter_by(session_id=sid)}
    users = {u.id: u for u in db.query(User)}
    elig = _eligible(db, s)
    present = sorted([a for a in att.values() if a.status in ("present", "late")], key=lambda a: a.at, reverse=True)
    quizzes = []
    for q in db.query(Quiz).filter_by(session_id=sid):
        quizzes.append({"id": q.id, "title": q.title, "active": bool(q.active)})
    code = None
    if s.req_code and secs(s.att_until) > 0:
        code = {"code": AF.totp_code(_secret(s), time.time()), "left": AF.code_left(time.time())}
    return {"code": code, "req_code": bool(s.req_code), "att_remaining": secs(s.att_until), "att_total": s.att_total, "mode": s.att_mode, "batch": s.batch_id,
            "present": [{"id": a.user_id, "name": users[a.user_id].name or users[a.user_id].username,
                         "at": lt(a.at, "%H:%M:%S"), "status": STATUS_AR[a.status], "method": a.method, "source": a.source,
                         "code": bool(a.via_code)}
                        for a in present if a.user_id in users],
            "missing": [{"id": u.id, "name": u.name or u.username,
                         "status": STATUS_AR.get(att[u.id].status, "") if u.id in att else ""}
                        for u in elig if u.id not in att or att[u.id].status not in ("present", "late")],
            "eligible": len(elig), "quizzes": quizzes}


class ManualIn(BaseModel):
    session_id: int
    user_id: int
    status: str                       # present | late | absent | excused | none
    note: str = ""


@router.post("/api/admin/attendance/manual")
def manual(b: ManualIn, request: Request, db: Session = Depends(get_db), me=A):
    s, u = db.get(LabSession, b.session_id), db.get(User, b.user_id)
    if not s or not u or b.status not in ("present", "late", "absent", "excused", "none"):
        raise HTTPException(422, "بيانات غير صالحة")
    a = db.query(Attendance).filter_by(session_id=b.session_id, user_id=b.user_id).first()
    if b.status == "none":
        if a:
            db.delete(a)
    elif a:
        a.status, a.method, a.note, a.source, a.at = b.status, "manual", b.note, C.MODE, now()
    else:
        db.add(Attendance(session_id=b.session_id, user_id=b.user_id, status=b.status, method="manual",
                          source=C.MODE, note=b.note))
    db.commit()
    log(db, "attendance_manual", "info", me, target=f"{u.username} @ {s.title}", detail=f"{b.status} {b.note}", request=request)
    return {"ok": True}
