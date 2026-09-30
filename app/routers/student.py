import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import config as C, syncer
from ..core import audit, current, get_db
from ..database import Attempt, Attendance, LabSession, Quiz, User, now
from ..quizlib import bump, can_see_score, finalize, finalize_expired, require_att, selected
from ..reports import ST_AR

router = APIRouter()


def secs(dt) -> int:
    return max(0, int((dt - now()).total_seconds())) if dt else 0


def channel_ok(s: LabSession) -> bool:
    return s.att_mode == "both" or (s.att_mode == "local" and C.MODE == "local") or (s.att_mode == "online" and C.MODE == "cloud")


@router.get("/api/student/state")
def state(u: User = Depends(current), db: Session = Depends(get_db)):
    finalize_expired(db)
    out = {"name": u.name or u.username, "attendance": None, "quiz": None, "mode": C.MODE}
    s = db.query(LabSession).filter(or_(LabSession.batch_id == None, LabSession.batch_id == u.batch_id)  # noqa: E711
                                    ).order_by(LabSession.id.desc()).first()
    if not s:
        return out
    a = db.query(Attendance).filter_by(session_id=s.id, user_id=u.id).first()
    rem = secs(s.att_until)
    out["attendance"] = {"session_id": s.id, "title": s.title, "open": rem > 0, "remaining": rem, "total": s.att_total,
                         "done": a is not None and a.status != "absent", "status": a.status if a else "", "mode": s.att_mode,
                         "channel_ok": channel_ok(s)}
    q = db.query(Quiz).filter_by(session_id=s.id, active=1).first()
    if q:
        at = db.query(Attempt).filter_by(quiz_id=q.id, user_id=u.id).first()
        join = secs(q.started_at + timedelta(seconds=q.duration))
        done = bool(at and at.submitted_at)
        show = can_see_score(q)
        out["quiz"] = {"id": q.id, "title": q.title, "minutes": q.duration // 60, "join_remaining": join, "submitted": done,
                       "show": show, "score": at.score if at and show else 0, "total": at.total if at and show else 0,
                       "in_progress": bool(at and not at.submitted_at),
                       "needs_attendance": require_att(db, q) and not (a and a.status in ("present", "late", "excused"))}
    return out


@router.post("/api/student/attendance/{sid}")
def mark_attendance(sid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    s = db.get(LabSession, sid)
    if not s or secs(s.att_until) == 0:
        audit(db, "att_closed_attempt", "info", u, target=s.title if s else sid, request=request)
        raise HTTPException(403, "بوابة التحضير مغلقة")
    if s.batch_id and s.batch_id != u.batch_id:
        audit(db, "att_wrong_channel", "warning", u, target=s.title, detail="محاضرة تخص دفعة أخرى", request=request)
        raise HTTPException(403, "هذه المحاضرة مخصصة لدفعة أخرى")
    if not channel_ok(s):
        audit(db, "att_wrong_channel", "warning", u, target=s.title, detail=f"التحضير {s.att_mode} لكن المحاولة من نسخة {C.MODE}", request=request)
        raise HTTPException(403, "التحضير لهذه المحاضرة متاح داخل المعمل فقط (الشبكة المحلية)" if s.att_mode == "local"
                            else "التحضير لهذه المحاضرة متاح عبر الإنترنت فقط")
    a = db.query(Attendance).filter_by(session_id=sid, user_id=u.id).first()
    if a and a.status != "absent":
        return {"ok": True, "status": a.status}
    late = bool(s.late_after and s.att_opened_at and (now() - s.att_opened_at).total_seconds() > s.late_after)
    if not a:
        a = Attendance(session_id=sid, user_id=u.id)
        db.add(a)
    from ..core import client_ip
    a.status, a.channel, a.at, a.ip = ("late" if late else "present"), ("local" if C.MODE == "local" else "cloud"), now(), client_ip(request)
    db.commit()
    audit(db, "att_marked", "info", u, target=s.title, detail=f"{ST_AR[a.status]} — {'داخل المعمل' if a.channel == 'local' else 'عبر الإنترنت'}", request=request)
    syncer.enqueue(db, "attendance")
    return {"ok": True, "status": a.status}


class TabIn(BaseModel):
    tab_id: str


class SubmitIn(TabIn):
    answers: dict = {}
    reason: str = ""            # leaves | time | ""


class SaveIn(TabIn):
    answers: dict = {}


class EventIn(TabIn):
    type: str


def _open_attempt(db, qid, u, tab):
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    return at if at and not at.submitted_at and at.tab_id == tab else None


@router.post("/api/student/quiz/{qid}/start")
def quiz_start(qid: int, b: TabIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    from ..core import client_ip
    q = db.get(Quiz, qid)
    if not q or not q.active:
        raise HTTPException(404, "الكويز غير متاح الآن")
    if require_att(db, q):
        a = db.query(Attendance).filter_by(session_id=q.session_id, user_id=u.id).first()
        if not (a and a.status in ("present", "late", "excused")):
            raise HTTPException(403, "يجب تسجيل الحضور أولاً")
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if at and at.submitted_at:
        raise HTTPException(409, "لقد سلّمت هذا الكويز من قبل")
    if not at:
        if secs(q.started_at + timedelta(seconds=q.duration)) == 0:
            raise HTTPException(403, "انتهت مهلة الدخول للكويز")
        at = Attempt(quiz_id=qid, user_id=u.id)
        db.add(at)
        db.flush()
        audit(db, "quiz_begin", "info", u, target=q.title, request=request)
    elif at.tab_id and at.tab_id != b.tab_id:
        bump(at, "multi_tab")
        audit(db, "quiz_multi_tab", "warning", u, target=q.title, detail="فُتح الكويز في تبويب/نافذة أخرى وأُبطل التبويب السابق", request=request)
    at.tab_id, at.ip = b.tab_id, client_ip(request)
    db.commit()
    left = q.duration - int((now() - at.started_at).total_seconds())
    if left <= 0:
        finalize(db, q, at, json.loads(at.answers or "{}"), late=False, request=request)
        raise HTTPException(409, "انتهى وقتك")
    qs, rnd, idx = selected(q, at)
    out = []
    for i in idx:
        opts = list(enumerate(qs[i]["options"]))
        if qs[i]["type"] != "tf" and q.shuffle_opts:
            rnd.shuffle(opts)
        out.append({"id": i, "q": qs[i]["q"], "options": [{"k": k, "t": t} for k, t in opts]})
    return {"remaining": left, "questions": out, "max_leaves": q.max_leaves, "leaves": at.leaves or 0,
            "answers": {k: v for k, v in json.loads(at.answers or "{}").items()}}


@router.post("/api/student/quiz/{qid}/save")
def quiz_save(qid: int, b: SaveIn, u: User = Depends(current), db: Session = Depends(get_db)):
    at = _open_attempt(db, qid, u, b.tab_id)
    if at:
        at.answers = json.dumps(b.answers)
        db.commit()
    return {"ok": bool(at)}


EVENT_LABEL = {"leave": "غادر صفحة الكويز", "copy": "حاول النسخ", "paste": "حاول اللصق", "cut": "حاول القص", "contextmenu": "فتح قائمة الفأرة اليمنى",
               "fullscreen_exit": "خرج من وضع ملء الشاشة", "print": "حاول الطباعة"}


@router.post("/api/student/quiz/{qid}/event")
def quiz_event(qid: int, b: EventIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    q, at = db.get(Quiz, qid), _open_attempt(db, qid, u, b.tab_id)
    if not q or not at or b.type not in EVENT_LABEL:
        return {"ok": False}
    bump(at, b.type)
    auto = False
    if b.type == "leave":
        at.leaves = (at.leaves or 0) + 1
        auto = bool(q.max_leaves and at.leaves >= q.max_leaves)
    db.commit()
    if b.type == "leave":
        audit(db, "quiz_leave", "warning", u, target=q.title, detail=f"{EVENT_LABEL[b.type]} (المرة {at.leaves}" + (f" من {q.max_leaves})" if q.max_leaves else ")"),
              request=request, dedupe=f"leave:{q.id}:{u.id}")
    elif json.loads(at.flags or "{}").get(b.type, 0) <= 3:      # لا نغرق السجل بتكرار نفس المحاولة
        audit(db, "quiz_client_event", "info", u, target=q.title, detail=EVENT_LABEL[b.type], request=request)
    return {"ok": True, "leaves": at.leaves or 0, "auto_submit": auto}


@router.post("/api/student/quiz/{qid}/submit")
def quiz_submit(qid: int, b: SubmitIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.get(Quiz, qid)
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if not q or not at:
        raise HTTPException(404, "لا توجد محاولة")
    if not at.submitted_at:
        if at.tab_id != b.tab_id:
            bump(at, "multi_tab")
            db.commit()
            audit(db, "quiz_stale_tab", "warning", u, target=q.title, detail="حاول التسليم من تبويب أُبطل بفتح الكويز في مكان آخر", request=request)
            raise HTTPException(409, "تم فتح الكويز في تبويب آخر، وهذا التبويب لم يعد صالحاً")
        late = (now() - at.started_at).total_seconds() > q.duration + 10
        auto = {"leaves": "تسليم تلقائي بسبب تجاوز مرات مغادرة الصفحة", "time": "تسليم تلقائي بانتهاء الوقت"}.get(b.reason, "")
        finalize(db, q, at, json.loads(at.answers or "{}") if late else b.answers, auto=auto, late=late, request=request)
    show = can_see_score(q)
    p = round(100 * at.score / at.total, 1) if at.total else 0
    return {"show": show, "score": at.score if show else None, "total": at.total if show else None,
            "passed": (p >= q.pass_percent) if show else None, "percent": p if show else None}


@router.get("/api/student/records")
def records(u: User = Depends(current), db: Session = Depends(get_db)):
    att = {a.session_id: a for a in db.query(Attendance).filter_by(user_id=u.id)}
    atts = {a.quiz_id: a for a in db.query(Attempt).filter_by(user_id=u.id) if a.submitted_at}
    out = []
    for s in db.query(LabSession).filter(or_(LabSession.batch_id == None, LabSession.batch_id == u.batch_id  # noqa: E711
                                            )).order_by(LabSession.id.desc()):
        a = att.get(s.id)
        quizzes = []
        for q in db.query(Quiz).filter_by(session_id=s.id):
            if q.id in atts and can_see_score(q):
                x = atts[q.id]
                p = round(100 * x.score / x.total, 1) if x.total else 0
                quizzes.append({"title": q.title, "score": x.score, "total": x.total, "percent": p, "passed": p >= q.pass_percent})
            elif q.id in atts:
                quizzes.append({"title": q.title, "score": None, "total": None, "percent": None, "passed": None})
        out.append({"title": s.title, "date": s.created_at.strftime("%Y-%m-%d"), "present": bool(a and a.status in ("present", "late")),
                    "status": ST_AR.get(a.status if a else "absent", "غائب"), "quizzes": quizzes})
    return out
