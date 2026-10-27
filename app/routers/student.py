import json
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from .. import config as C
from ..core import STATUS_AR, client, current, get_db, log, secs, setting
from ..database import Attempt, Attendance, LabSession, Quiz, User, now
from .quizzes import qopts

router = APIRouter()


def _mode_ok(s):
    return s.att_mode in (("local", "both") if C.MODE == "local" else ("online", "both"))


def _batch_ok(s, u):
    return not s.batch_id or s.batch_id == u.batch_id


def _shown(q, at):
    o = qopts(q)
    if not at or not at.submitted_at:
        return False
    return o["show_result"] == "immediate" or (o["show_result"] == "after_close" and not q.active)


@router.get("/api/student/state")
def state(u: User = Depends(current), db: Session = Depends(get_db)):
    out = {"name": u.name or u.username, "attendance": None, "quiz": None}
    sess = [s for s in db.query(LabSession).order_by(LabSession.id.desc()).limit(30) if _batch_ok(s, u)]
    cur = next((s for s in sess if secs(s.att_until) > 0 and _mode_ok(s)), sess[0] if sess else None)
    if cur:
        a = db.query(Attendance).filter_by(session_id=cur.id, user_id=u.id).first()
        rem = secs(cur.att_until) if _mode_ok(cur) else 0
        out["attendance"] = {"session_id": cur.id, "title": cur.title, "open": rem > 0, "remaining": rem,
                             "total": cur.att_total, "done": bool(a and a.status in ("present", "late")),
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
def mark(sid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    s = db.get(LabSession, sid)
    ip, _ = client(request)
    if not s or secs(s.att_until) == 0 or not _mode_ok(s) or not _batch_ok(s, u):
        log(db, "attendance_denied", "warn", u, target=s.title if s else sid, detail="البوابة مغلقة أو غير متاحة لك", request=request)
        raise HTTPException(403, "بوابة التحضير مغلقة")
    a = db.query(Attendance).filter_by(session_id=sid, user_id=u.id).first()
    if a and a.status in ("present", "late"):
        return {"ok": True, "status": STATUS_AR[a.status]}
    late = bool(s.late_after and s.att_opened_at and (now() - s.att_opened_at).total_seconds() > s.late_after)
    status, method = ("late" if late else "present"), ("local" if C.MODE == "local" else "online")
    if C.MODE == "local" and setting(db, "same_ip_check") == "1" and ip:
        dup = db.query(Attendance, User).join(User, User.id == Attendance.user_id).filter(
            Attendance.session_id == sid, Attendance.ip == ip, Attendance.user_id != u.id, Attendance.method != "manual").first()
        if dup:
            log(db, "attendance_same_ip", "high", u, target=s.title,
                detail=f"نفس عنوان IP ({ip}) الخاص بالطالب {dup[1].username} — احتمال تحضير بالإنابة", request=request)
    if a:
        a.status, a.method, a.source, a.ip, a.at = status, method, C.MODE, ip, now()
    else:
        db.add(Attendance(session_id=sid, user_id=u.id, status=status, method=method, source=C.MODE, ip=ip))
    db.commit()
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
        if not _batch_ok(s, u):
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
