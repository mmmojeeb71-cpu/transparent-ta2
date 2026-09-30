import json, uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config as C, syncer
from ..core import S, audit, fmt_dt, get_db, need
from ..database import Attempt, Attendance, Batch, LabSession, Quiz, User, now
from ..quizlib import finalize_expired, selected
from ..quizparse import extract_text, parse_questions
from ..reports import ST_AR, flags_text, pct

router = APIRouter()
VIEW = ("attendance.view", "attendance.manage", "quiz.view", "quiz.create", "quiz.control")


def secs(dt) -> int:
    return max(0, int((dt - now()).total_seconds())) if dt else 0


def targets(db, s):
    q = db.query(User).filter(User.role != "admin", User.active != 0)
    if s.batch_id:
        q = q.filter(User.batch_id == s.batch_id)
    return q.order_by(User.name, User.username).all()


# ───────────────────────── المحاضرات ─────────────────────────
@router.get("/api/admin/sessions")
def sessions(db: Session = Depends(get_db), _=Depends(need(*VIEW, "reports.view"))):
    bn = {b.id: b.name for b in db.query(Batch)}
    return [{"id": s.id, "title": s.title, "date": fmt_dt(s.created_at), "batch_id": s.batch_id, "batch": bn.get(s.batch_id, "الكل"),
             "mode": s.att_mode, "open": secs(s.att_until) > 0} for s in db.query(LabSession).order_by(LabSession.id.desc())]


class SessionIn(BaseModel):
    title: str
    batch_id: int | None = None
    note: str = ""


@router.post("/api/admin/sessions")
def new_session(b: SessionIn, request: Request, db: Session = Depends(get_db), me=Depends(need("attendance.manage"))):
    s = LabSession(uid=uuid.uuid4().hex, title=b.title.strip() or "محاضرة معمل", batch_id=b.batch_id, note=b.note[:300],
                   att_mode=S(db, "default_att_mode"), late_after=S(db, "default_late_after") * 60)
    db.add(s)
    db.commit()
    audit(db, "session_created", "info", me, target=s.title, request=request)
    syncer.enqueue(db, "session")
    return {"id": s.id}


@router.delete("/api/admin/sessions/{sid}")
def del_session(sid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("attendance.manage"))):
    s = db.get(LabSession, sid)
    if s:
        for q in db.query(Quiz).filter_by(session_id=sid):
            db.query(Attempt).filter_by(quiz_id=q.id).delete()
            db.delete(q)
        db.query(Attendance).filter_by(session_id=sid).delete()
        db.delete(s)
        db.commit()
        audit(db, "session_deleted", "warning", me, target=s.title, detail="حذف المحاضرة مع حضورها وكويزاتها", request=request)
    return {"ok": True}


# ───────────────────────── بوابة التحضير ─────────────────────────
class GateIn(BaseModel):
    minutes: float
    mode: str = ""                 # local | online | both
    late_after_min: float | None = None


@router.post("/api/admin/sessions/{sid}/attendance")
def set_gate(sid: int, b: GateIn, request: Request, db: Session = Depends(get_db), me=Depends(need("attendance.manage"))):
    s = db.get(LabSession, sid)
    if not s:
        raise HTTPException(404, "غير موجود")
    if b.mode in ("local", "online", "both"):
        s.att_mode = b.mode
    if b.late_after_min is not None:
        s.late_after = int(max(0, b.late_after_min) * 60)
    s.att_total = int(b.minutes * 60)
    s.att_until = now() + timedelta(seconds=s.att_total) if b.minutes > 0 else None
    s.att_opened_at = now() if b.minutes > 0 else s.att_opened_at
    s.gate_updated = now()
    db.commit()
    audit(db, "att_gate", "info", me, target=s.title,
          detail=(f"فُتحت {b.minutes:g} دقيقة — الطريقة: {ST_MODE[s.att_mode]}" + (f" — التأخر بعد {s.late_after // 60} د" if s.late_after else "")) if b.minutes > 0 else "أُغلقت البوابة",
          request=request)
    syncer.enqueue(db, "gate")
    return {"ok": True}


ST_MODE = {"local": "محلي فقط", "online": "عبر الإنترنت فقط", "both": "محلي + إنترنت"}


@router.get("/api/admin/sessions/{sid}/live")
def live(sid: int, db: Session = Depends(get_db), _=Depends(need(*VIEW))):
    finalize_expired(db)
    s = db.get(LabSession, sid)
    if not s:
        raise HTTPException(404, "غير موجود")
    att = {a.user_id: a for a in db.query(Attendance).filter_by(session_id=sid)}
    roster = []
    for u in targets(db, s):
        a = att.get(u.id)
        roster.append({"id": u.id, "name": u.name or u.username, "username": u.username, "status": a.status if a else "absent",
                       "channel": a.channel if a else "", "at": fmt_dt(a.at, "%H:%M:%S") if a else "", "note": a.note if a else ""})
    roster.sort(key=lambda r: (r["status"] == "absent", r["at"] or "99", r["name"]))
    counts = {k: sum(1 for r in roster if r["status"] == k) for k in ("present", "late", "excused", "absent")}
    quizzes = []
    for q in db.query(Quiz).filter_by(session_id=sid).order_by(Quiz.id):
        quizzes.append({"id": q.id, "title": q.title, "minutes": q.duration // 60, "active": bool(q.active),
                        "remaining": secs(q.started_at + timedelta(seconds=q.duration)) if q.active and q.started_at else 0, "total": q.duration,
                        "submitted": db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None).count(),  # noqa: E711
                        "in_progress": db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at == None).count(),  # noqa: E711
                        "questions": len(json.loads(q.questions or "[]")), "count": q.count, "pass_percent": q.pass_percent,
                        "shuffle_q": bool(q.shuffle_q), "shuffle_opts": bool(q.shuffle_opts), "show_result": q.show_result,
                        "max_leaves": q.max_leaves, "require_att": q.require_att})
    return {"title": s.title, "mode": s.att_mode, "late_after": s.late_after // 60, "att_remaining": secs(s.att_until), "att_total": s.att_total,
            "roster": roster, "counts": counts, "students": len(roster), "quizzes": quizzes, "server_mode": C.MODE}


class ManualIn(BaseModel):
    user_id: int
    status: str                    # present | late | excused | absent | clear
    note: str = ""


@router.post("/api/admin/sessions/{sid}/attendance/manual")
def manual(sid: int, b: ManualIn, request: Request, db: Session = Depends(get_db), me=Depends(need("attendance.manage"))):
    s, u = db.get(LabSession, sid), db.get(User, b.user_id)
    if not s or not u:
        raise HTTPException(404, "غير موجود")
    row = db.query(Attendance).filter_by(session_id=sid, user_id=u.id).first()
    if b.status == "clear":
        if row:
            db.delete(row)
    elif b.status in ("present", "late", "excused", "absent"):
        if not row:
            row = Attendance(session_id=sid, user_id=u.id)
            db.add(row)
        row.status, row.channel, row.note, row.marked_by, row.at = b.status, "manual", b.note[:300], me.name or me.username, now()
    else:
        raise HTTPException(422, "حالة غير صحيحة")
    db.commit()
    audit(db, "att_manual", "info", me, target=f"{u.name or u.username} @ {s.title}", detail=ST_AR.get(b.status, "حذف السجل") + (f" — {b.note}" if b.note else ""), request=request)
    syncer.enqueue(db, "attendance")
    return {"ok": True}


# ───────────────────────── الكويزات ─────────────────────────
@router.post("/api/admin/quiz/parse")
async def parse_quiz(text: str = Form(""), file: UploadFile | None = File(None), _=Depends(need("quiz.create"))):
    try:
        if file and file.filename:
            text = extract_text(file.filename, await file.read())
        qs = parse_questions(text)
    except Exception as e:                                       # noqa: BLE001
        raise HTTPException(422, f"تعذّر قراءة الأسئلة: {e}")
    return {"count": len(qs), "questions": qs}


class QuizIn(BaseModel):
    title: str
    duration_min: float
    count: int = 0
    questions: list[dict]
    pass_percent: int | None = None
    shuffle_q: bool = True
    shuffle_opts: bool = True
    show_result: str | None = None
    max_leaves: int | None = None
    require_att: int = -1


class QuizOpts(BaseModel):
    title: str | None = None
    duration_min: float | None = None
    count: int | None = None
    pass_percent: int | None = None
    shuffle_q: bool | None = None
    shuffle_opts: bool | None = None
    show_result: str | None = None
    max_leaves: int | None = None
    require_att: int | None = None


@router.post("/api/admin/sessions/{sid}/quizzes")
def add_quiz(sid: int, b: QuizIn, request: Request, db: Session = Depends(get_db), me=Depends(need("quiz.create"))):
    if not b.questions:
        raise HTTPException(422, "لا توجد أسئلة")
    if not db.get(LabSession, sid):
        raise HTTPException(404, "المحاضرة غير موجودة")
    q = Quiz(uid=uuid.uuid4().hex, session_id=sid, title=b.title.strip() or "كويز", duration=int(b.duration_min * 60),
             count=min(b.count, len(b.questions)) if b.count > 0 else 0, questions=json.dumps(b.questions, ensure_ascii=False),
             pass_percent=b.pass_percent if b.pass_percent is not None else S(db, "default_pass_percent"),
             shuffle_q=1 if b.shuffle_q else 0, shuffle_opts=1 if b.shuffle_opts else 0,
             show_result=b.show_result if b.show_result in ("now", "after", "never") else S(db, "default_show_result"),
             max_leaves=b.max_leaves if b.max_leaves is not None else S(db, "default_max_leaves"),
             require_att=b.require_att if b.require_att in (-1, 0, 1) else -1)
    db.add(q)
    db.commit()
    audit(db, "quiz_created", "info", me, target=q.title, detail=f"{len(b.questions)} سؤالاً — {b.duration_min:g} دقيقة", request=request)
    return {"id": q.id}


@router.put("/api/admin/quizzes/{qid}")
def edit_quiz(qid: int, b: QuizOpts, request: Request, db: Session = Depends(get_db), me=Depends(need("quiz.create"))):
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    if b.title is not None:
        q.title = b.title.strip() or q.title
    if b.duration_min is not None and b.duration_min > 0:
        q.duration = int(b.duration_min * 60)
    if b.count is not None:
        q.count = max(0, min(b.count, len(json.loads(q.questions or "[]"))))
    if b.pass_percent is not None:
        q.pass_percent = max(0, min(100, b.pass_percent))
    if b.shuffle_q is not None:
        q.shuffle_q = 1 if b.shuffle_q else 0
    if b.shuffle_opts is not None:
        q.shuffle_opts = 1 if b.shuffle_opts else 0
    if b.show_result in ("now", "after", "never"):
        q.show_result = b.show_result
    if b.max_leaves is not None:
        q.max_leaves = max(0, b.max_leaves)
    if b.require_att in (-1, 0, 1):
        q.require_att = b.require_att
    db.commit()
    audit(db, "quiz_updated", "info", me, target=q.title, request=request)
    return {"ok": True}


@router.delete("/api/admin/quizzes/{qid}")
def del_quiz(qid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("quiz.create"))):
    q = db.get(Quiz, qid)
    if q:
        db.query(Attempt).filter_by(quiz_id=qid).delete()
        db.delete(q)
        db.commit()
        audit(db, "quiz_deleted", "warning", me, target=q.title, request=request)
    return {"ok": True}


@router.post("/api/admin/quizzes/{qid}/{action}")
def quiz_action(qid: int, action: str, request: Request, db: Session = Depends(get_db), me=Depends(need("quiz.control"))):
    q = db.get(Quiz, qid)
    if not q or action not in ("start", "stop"):
        raise HTTPException(404, "غير موجود")
    if action == "start":
        db.query(Quiz).filter_by(session_id=q.session_id).update({"active": 0})
        q.active, q.started_at = 1, now()
    else:
        q.active = 0
    db.commit()
    audit(db, "quiz_started" if action == "start" else "quiz_stopped", "info", me, target=q.title, request=request)
    syncer.enqueue(db, "quiz")
    return {"ok": True}


@router.get("/api/admin/quizzes/{qid}/results")
def quiz_results(qid: int, db: Session = Depends(get_db), _=Depends(need("quiz.view", "quiz.control", "quiz.create"))):
    finalize_expired(db)
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    rows = db.query(Attempt, User).join(User, User.id == Attempt.user_id).filter(Attempt.quiz_id == qid).order_by(Attempt.score.desc())
    out = []
    for a, u in rows:
        p = pct(a.score, a.total)
        d = int(((a.submitted_at or now()) - a.started_at).total_seconds())
        out.append({"attempt_id": a.id, "user_id": u.id, "name": u.name or u.username, "score": a.score, "total": a.total, "pct": p,
                    "passed": p >= q.pass_percent, "done": bool(a.submitted_at), "time": f"{d // 60}:{d % 60:02d}", "leaves": a.leaves or 0,
                    "flags": flags_text(a.flags), "auto": a.auto or ""})
    return {"pass_percent": q.pass_percent, "rows": out}


@router.get("/api/admin/attempts/{aid}")
def attempt_detail(aid: int, db: Session = Depends(get_db), _=Depends(need("quiz.view", "quiz.control"))):
    a = db.get(Attempt, aid)
    if not a:
        raise HTTPException(404, "غير موجود")
    q, u = db.get(Quiz, a.quiz_id), db.get(User, a.user_id)
    qs, _r, idx = selected(q, a)
    ans = json.loads(a.answers or "{}")
    items = []
    for i in idx:
        k = ans.get(str(i))
        opts = qs[i]["options"]
        items.append({"q": qs[i]["q"], "chosen": opts[k] if isinstance(k, int) and 0 <= k < len(opts) else None,
                      "correct": opts[qs[i]["answer"]], "ok": k == qs[i]["answer"]})
    return {"student": u.name or u.username, "quiz": q.title, "score": a.score, "total": a.total, "flags": flags_text(a.flags), "items": items}


@router.post("/api/admin/quizzes/{qid}/reopen/{uid}")
def reopen(qid: int, uid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("quiz.control"))):
    a = db.query(Attempt).filter_by(quiz_id=qid, user_id=uid).first()
    if a:
        u, q = db.get(User, uid), db.get(Quiz, qid)
        db.delete(a)
        db.commit()
        audit(db, "quiz_reopen", "warning", me, target=f"{u.name or u.username} — {q.title}", detail="حُذفت محاولته ليعيد الكويز", request=request)
    return {"ok": True}
