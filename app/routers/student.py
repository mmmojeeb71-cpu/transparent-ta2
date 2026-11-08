import re
import time
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from .. import config as C
from pydantic import BaseModel
from .. import antifraud as AF
from ..core import STATUS_AR, client, current, get_db, log, rate, secs, setting
from ..database import Attempt, Attendance, LabSession, Quiz, User, now
from .attendance import _secret
from .quizzes import qopts

router = APIRouter()
_STATE: dict = {}
_ANC: dict = {}          # ذاكرة مؤقتة 2 ثانية لكل طالب: تخفّف الضغط عند مئات الطلاب الذين يستعلمون كل 3 ثوانٍ


class MarkIn(BaseModel):
    code: str = ""
    fp: str = ""


def _mode_ok(s):
    return s.att_mode in (("local", "both") if C.MODE == "local" else ("online", "both"))


def _anc_ids(db, u) -> set:
    """مؤسسات: معرّفات وحدات الطالب وكل أسلافها (الصف الذي يفتح المعلم حصته يشمل شعبة الطالب)."""
    hit = _ANC.get(u.id)
    if hit and time.time() - hit[0] < 30:
        return hit[1]
    from ..database import OrgUnit, UserUnit
    mine = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.user_id == u.id)]
    ids = set()
    for x in db.query(OrgUnit.path).filter(OrgUnit.id.in_(mine or [0])):
        ids |= {int(i) for i in x[0].strip("/").split("/") if i.isdigit()}
    _ANC[u.id] = (time.time(), ids)
    return ids


def _batch_ok(s, u, db=None):
    if getattr(s, "unit_id", None):                                   # حصة مؤسسة: لأعضاء تلك الوحدة وما تحتها فقط
        return bool(db is not None and u.institution_id and s.unit_id in _anc_ids(db, u))
    if u.institution_id and u.inst_role == "student" and not s.batch_id:
        return False                                                  # طالب مؤسسة لا يرى جلسات النظام الفردي
    return not s.batch_id or s.batch_id == u.batch_id


def _shown(q, at):
    o = qopts(q)
    if not at or not at.submitted_at:
        return False
    return o["show_result"] == "immediate" or (o["show_result"] == "after_close" and not q.active)


@router.get("/api/student/state")
def state(u: User = Depends(current), db: Session = Depends(get_db)):
    hit = _STATE.get(u.id)
    if hit and time.time() - hit[0] < 2:
        return hit[1]
    out = _state(u, db)
    _STATE[u.id] = (time.time(), out)
    if len(_STATE) > 5000:
        for k in [k for k, v in _STATE.items() if time.time() - v[0] > 30]:
            _STATE.pop(k, None)
    return out


def _state(u, db):
    out = {"name": u.name or u.username, "attendance": None, "quiz": None}
    q0 = db.query(LabSession)
    if u.institution_id and u.inst_role == "student":
        q0 = q0.filter(LabSession.unit_id.in_(list(_anc_ids(db, u)) or [0]))       # فهرس على unit_id: لا تُزاحم حصص المعلمين الآخرين
    sess = [s for s in q0.order_by(LabSession.id.desc()).limit(30) if _batch_ok(s, u, db)]
    cur = next((s for s in sess if secs(s.att_until) > 0 and _mode_ok(s)), sess[0] if sess else None)
    if cur:
        a = db.query(Attendance).filter_by(session_id=cur.id, user_id=u.id).first()
        rem = secs(cur.att_until) if _mode_ok(cur) else 0
        out["attendance"] = {"session_id": cur.id, "title": cur.title, "open": rem > 0, "remaining": rem,
                             "total": cur.att_total, "req_code": bool(cur.req_code), "done": bool(a and a.status in ("present", "late")),
                             "status": STATUS_AR.get(a.status, "") if a else ""}
    sids = {s.id for s in sess}
    q = next((x for x in db.query(Quiz).filter_by(active=1).order_by(Quiz.id.desc()) if x.session_id in sids), None)
    if q:
        o = qopts(q)
        at = db.query(Attempt).filter_by(quiz_id=q.id, user_id=u.id).first()
        has_att = db.query(Attendance).filter(Attendance.session_id == q.session_id, Attendance.user_id == u.id,
                                              Attendance.status.in_(["present", "late"])).first() is not None
        join = secs(q.started_at + timedelta(minutes=o["join_minutes"] or q.duration / 60))
        sh = _shown(q, at)
        out["quiz"] = {"id": q.id, "title": q.title, "minutes": q.duration // 60, "join_remaining": join,
                       "submitted": bool(at and at.submitted_at), "in_progress": bool(at and not at.submitted_at),
                       "score": at.score if sh else None, "total": at.total if sh else None,
                       "needs_attendance": o["require_attendance"] and not has_att, "time_mode": o["time_mode"]}
    return out


@router.post("/api/student/attendance/{sid}")
def mark(sid: int, request: Request, b: MarkIn = MarkIn(), u: User = Depends(current), db: Session = Depends(get_db)):
    s = db.get(LabSession, sid)
    ip, _ = client(request)
    rate(f"mark:{u.id}", 20, 300, "محاولات كثيرة، انتظر قليلاً")
    if not s or secs(s.att_until) == 0 or not _mode_ok(s) or not _batch_ok(s, u, db):
        log(db, "attendance_denied", "warn", u, target=s.title if s else sid, detail="البوابة مغلقة أو غير متاحة لك", request=request)
        raise HTTPException(403, "بوابة التحضير مغلقة")
    a = db.query(Attendance).filter_by(session_id=sid, user_id=u.id).first()
    if a and a.status in ("present", "late"):
        return {"ok": True, "status": STATUS_AR[a.status]}
    via_code = 0
    if s.req_code:
        given = re.sub(r"\D", "", b.code)[:6]
        if not AF.code_ok(_secret(s), given, time.time()):
            log(db, "attendance_code_fail", "warn", u, target=s.title, detail="رمز تحضير خاطئ أو منتهٍ", request=request)
            raise HTTPException(403, "الرمز غير صحيح أو انتهت صلاحيته. اقرأ الرمز الحالي من شاشة المعيد.")
        via_code = 1
    fp = re.sub(r"[^0-9a-f]", "", b.fp.lower())[:64]
    if fp:
        twin = db.query(Attendance, User).join(User, User.id == Attendance.user_id).filter(
            Attendance.session_id == sid, Attendance.fp == fp, Attendance.user_id != u.id).first()
        if twin:
            log(db, "fp_shared", "high", u, target=s.title, detail=f"بصمة الجهاز نفسها سجّلت حضور {twin[1].username} — احتمال تحضير بالإنابة", request=request)
    late = bool(s.late_after and s.att_opened_at and (now() - s.att_opened_at).total_seconds() > s.late_after)
    status, method = ("late" if late else "present"), ("local" if C.MODE == "local" else "online")
    if C.MODE == "local" and setting(db, "same_ip_check") == "1" and ip:
        dup = db.query(Attendance, User).join(User, User.id == Attendance.user_id).filter(
            Attendance.session_id == sid, Attendance.ip == ip, Attendance.user_id != u.id, Attendance.method != "manual").first()
        if dup:
            log(db, "attendance_same_ip", "high", u, target=s.title,
                detail=f"نفس عنوان IP ({ip}) الخاص بالطالب {dup[1].username} — احتمال تحضير بالإنابة", request=request)
    if a:
        a.status, a.method, a.source, a.ip, a.at, a.fp, a.via_code = status, method, C.MODE, ip, now(), fp, via_code
    else:
        db.add(Attendance(session_id=sid, user_id=u.id, status=status, method=method, source=C.MODE, ip=ip, fp=fp, via_code=via_code))
    db.commit()
    _STATE.pop(u.id, None)
    log(db, "attendance_mark", "info", u, target=s.title, detail=f"{STATUS_AR[status]} — {method}", request=request)
    return {"ok": True, "status": STATUS_AR[status]}


@router.get("/api/student/records")
def records(u: User = Depends(current), db: Session = Depends(get_db)):
    att = {a.session_id: a for a in db.query(Attendance).filter_by(user_id=u.id)}
    atts = {a.quiz_id: a for a in db.query(Attempt).filter_by(user_id=u.id) if a.submitted_at}
    quizzes = {}
    for q in db.query(Quiz):
        quizzes.setdefault(q.session_id, []).append(q)
    out = []
    for s in db.query(LabSession).order_by(LabSession.id.desc()):
        if not _batch_ok(s, u, db):
            continue
        a = att.get(s.id)
        qs = []
        for q in quizzes.get(s.id, []):
            at = atts.get(q.id)
            if at:
                sh = _shown(q, at)
                qs.append({"title": q.title, "score": at.score if sh else None, "total": at.total if sh else None,
                           "percent": round(100 * at.score / at.total) if sh and at.total else None})
        out.append({"title": s.title, "date": s.created_at.strftime("%Y-%m-%d"),
                    "status": STATUS_AR.get(a.status, "غائب") if a else "غائب", "quizzes": qs})
    return out
