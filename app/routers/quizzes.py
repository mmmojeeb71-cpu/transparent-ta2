import json, random, uuid
from datetime import timedelta
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import admin_only, current, enqueue, get_db, log, mail_html, need, secs
from ..database import Attempt, Attendance, Batch, LabSession, Quiz, User, now
from ..quizparse import extract_text, parse_questions

router = APIRouter()
Q = Depends(need("quiz.manage"))
DEFAULT_OPTS = {"time_mode": "total", "shuffle_q": True, "shuffle_opts": True, "allow_back": True,
                "show_result": "immediate", "pass_percent": 50, "max_violations": 3,
                "require_attendance": C.REQUIRE_ATT, "email_result": True, "join_minutes": 0}


def norm_opts(o: dict) -> dict:
    d = dict(DEFAULT_OPTS)
    d.update({k: o[k] for k in (o or {}) if k in DEFAULT_OPTS})
    for k in ("shuffle_q", "shuffle_opts", "allow_back", "require_attendance", "email_result"):
        d[k] = bool(d[k])
    for k in ("pass_percent", "max_violations", "join_minutes"):
        d[k] = max(0, int(d[k] or 0))
    if d["time_mode"] not in ("total", "per_question"):
        d["time_mode"] = "total"
    if d["show_result"] not in ("immediate", "after_close", "never"):
        d["show_result"] = "immediate"
    if d["time_mode"] == "per_question":
        d["allow_back"] = False                       # لا رجوع مع توزيع الوقت على الأسئلة
    return d


def qopts(q: Quiz) -> dict:
    try:
        return norm_opts(json.loads(q.opts or "{}"))
    except ValueError:
        return dict(DEFAULT_OPTS)


def _selected(q, at, o):
    qs = json.loads(q.questions)
    rnd = random.Random(at.id * 7919 + at.user_id)
    idx = list(range(len(qs)))
    if o["shuffle_q"]:
        rnd.shuffle(idx)
    if q.count:
        idx = idx[:q.count]
    return qs, rnd, idx


def _finalize(db, q, at, answers, o, auto=False):
    qs, _, idx = _selected(q, at, o)
    at.score = sum(1 for i in idx if answers.get(str(i)) == qs[i]["answer"])
    at.total, at.submitted_at, at.answers, at.auto = len(idx), now(), json.dumps(answers), int(auto)
    db.commit()


# ───────── المعيد
@router.post("/api/admin/quiz/parse")
async def parse_quiz(text: str = Form(""), file: UploadFile | None = File(None), _=Q):
    try:
        if file and file.filename:
            text = extract_text(file.filename, await file.read())
        qs = parse_questions(text)
    except Exception as e:                                       # noqa: BLE001
        raise HTTPException(422, f"تعذّر قراءة الأسئلة: {e}")
    return {"count": len(qs), "questions": qs}


class QuizIn(BaseModel):
    session_id: int
    title: str
    duration_min: float
    count: int = 0
    questions: list[dict]
    opts: dict = {}


@router.post("/api/admin/quizzes")
def add_quiz(b: QuizIn, request: Request, db: Session = Depends(get_db), me=Q):
    if not b.questions or not db.get(LabSession, b.session_id):
        raise HTTPException(422, "اختر محاضرة وأضف أسئلة")
    q = Quiz(uid=uuid.uuid4().hex, session_id=b.session_id, title=b.title.strip() or "كويز",
             duration=int(b.duration_min * 60), count=min(b.count, len(b.questions)) if b.count > 0 else 0,
             questions=json.dumps(b.questions, ensure_ascii=False), opts=json.dumps(norm_opts(b.opts)))
    db.add(q)
    db.commit()
    log(db, "quiz_create", "info", me, target=q.title, detail=f"{len(b.questions)} سؤال — {b.duration_min} د", request=request)
    return {"id": q.id}


@router.get("/api/admin/quizzes")
def quizzes(db: Session = Depends(get_db), _=Q):
    ss = {s.id: s.title for s in db.query(LabSession)}
    out = []
    for q in db.query(Quiz).order_by(Quiz.id.desc()):
        n = db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None).count()   # noqa: E711
        out.append({"id": q.id, "title": q.title, "session": ss.get(q.session_id, ""), "minutes": q.duration // 60,
                    "questions": len(json.loads(q.questions)), "count": q.count, "active": bool(q.active),
                    "submitted": n, "opts": qopts(q),
                    "remaining": secs(q.started_at + timedelta(seconds=q.duration)) if q.active else 0})
    return out


class OptsIn(BaseModel):
    opts: dict


@router.put("/api/admin/quizzes/{qid}/opts")
def set_opts(qid: int, b: OptsIn, db: Session = Depends(get_db), _=Q):
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    q.opts = json.dumps(norm_opts(b.opts))
    db.commit()
    return {"ok": True}


@router.post("/api/admin/quizzes/{qid}/{action}")
def quiz_action(qid: int, action: str, request: Request, db: Session = Depends(get_db), me=Q):
    q = db.get(Quiz, qid)
    if not q or action not in ("start", "stop"):
        raise HTTPException(404, "غير موجود")
    if action == "start":
        db.query(Quiz).filter(Quiz.active == 1).update({"active": 0})
        q.active, q.started_at = 1, now()
    else:
        q.active = 0
    db.commit()
    log(db, "quiz_start" if action == "start" else "quiz_stop", "info", me, target=q.title,
        detail="بدأه المعيد" if action == "start" else "أوقفه المعيد", request=request)
    return {"ok": True}


@router.delete("/api/admin/quizzes/{qid}")
def del_quiz(qid: int, db: Session = Depends(get_db), _=Depends(admin_only)):
    db.query(Attempt).filter_by(quiz_id=qid).delete()
    db.query(Quiz).filter_by(id=qid).delete()
    db.commit()
    return {"ok": True}


@router.get("/api/admin/quizzes/{qid}/results")
def results(qid: int, db: Session = Depends(get_db), _=Q):
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    pp = qopts(q)["pass_percent"]
    rows = db.query(Attempt, User).join(User, User.id == Attempt.user_id).filter(
        Attempt.quiz_id == qid, Attempt.submitted_at != None).order_by(Attempt.score.desc())   # noqa: E711
    out = []
    for a, u in rows:
        pct = round(100 * a.score / a.total, 1) if a.total else 0
        out.append({"user_id": u.id, "name": u.name or u.username, "score": a.score, "total": a.total, "percent": pct,
                    "passed": pct >= pp, "violations": a.violations, "auto": bool(a.auto),
                    "seconds": int((a.submitted_at - a.started_at).total_seconds())})
    return out


@router.post("/api/admin/quizzes/{qid}/reset/{uid}")
def reset_attempt(qid: int, uid: int, request: Request, db: Session = Depends(get_db), me=Q):
    u = db.get(User, uid)
    db.query(Attempt).filter_by(quiz_id=qid, user_id=uid).delete()
    db.commit()
    log(db, "quiz_reset", "warn", me, target=u.username if u else uid, detail=f"كويز #{qid}", request=request)
    return {"ok": True}


# ───────── الطالب
class TabIn(BaseModel):
    tab_id: str


class SubmitIn(TabIn):
    answers: dict = {}
    auto: bool = False


class EvIn(TabIn):
    type: str


@router.post("/api/student/quiz/{qid}/start")
def start(qid: int, b: TabIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.get(Quiz, qid)
    if not q or not q.active:
        raise HTTPException(404, "الكويز غير متاح الآن")
    o = qopts(q)
    if o["require_attendance"] and not db.query(Attendance).filter(
            Attendance.session_id == q.session_id, Attendance.user_id == u.id,
            Attendance.status.in_(["present", "late"])).first():
        raise HTTPException(403, "يجب تسجيل الحضور أولاً")
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if at and at.submitted_at:
        raise HTTPException(409, "لقد سلّمت هذا الكويز من قبل")
    if not at:
        if secs(q.started_at + timedelta(minutes=o["join_minutes"] or q.duration / 60)) == 0:
            raise HTTPException(403, "انتهت مهلة الدخول للكويز")
        at = Attempt(quiz_id=qid, user_id=u.id, ip=request.client.host if request.client else "")
        db.add(at)
        db.flush()
        log(db, "quiz_start", "info", u, target=q.title, request=request)
    elif at.tab_id and at.tab_id != b.tab_id:
        log(db, "multi_tab", "high", u, target=q.title, detail="فتح الكويز في تبويب/نافذة ثانية أثناء محاولة قائمة", request=request)
    at.tab_id = b.tab_id
    db.commit()
    left = q.duration - int((now() - at.started_at).total_seconds())
    if left <= 0:
        _finalize(db, q, at, {}, o, True)
        raise HTTPException(409, "انتهى وقتك")
    qs, rnd, idx = _selected(q, at, o)
    out = []
    for i in idx:
        opts = list(enumerate(qs[i]["options"]))
        if qs[i]["type"] != "tf" and o["shuffle_opts"]:
            rnd.shuffle(opts)
        out.append({"id": i, "q": qs[i]["q"], "options": [{"k": k, "t": t} for k, t in opts]})
    return {"remaining": left, "questions": out, "violations": at.violations,
            "opts": {"time_mode": o["time_mode"], "allow_back": o["allow_back"], "max_violations": o["max_violations"],
                     "per_q": max(5, q.duration // max(1, len(idx)))}}


@router.post("/api/student/quiz/{qid}/event")
def event(qid: int, b: EvIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.get(Quiz, qid)
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if not q or not at or at.submitted_at:
        return {"violations": 0}
    counted = b.type in ("hidden", "blur", "fullscreen_exit")
    if counted:
        at.violations += 1
    db.commit()
    log(db, "quiz_violation", "warn" if counted else "info", u, target=q.title,
        detail=f"{b.type} (مجموع المخالفات {at.violations})", request=request)
    return {"violations": at.violations}


@router.post("/api/student/quiz/{qid}/submit")
def submit(qid: int, b: SubmitIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.get(Quiz, qid)
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if not q or not at:
        raise HTTPException(404, "لا توجد محاولة")
    o = qopts(q)
    if not at.submitted_at:
        if at.tab_id != b.tab_id:
            log(db, "multi_tab", "high", u, target=q.title, detail="محاولة تسليم من تبويب غير الأخير", request=request)
            raise HTTPException(409, "تم فتح الكويز في تبويب آخر، وهذا التبويب لم يعد صالحاً")
        late = (now() - at.started_at).total_seconds() > q.duration + 10
        if late:
            log(db, "late_submit", "warn", u, target=q.title, detail="تسليم بعد انتهاء الوقت — لم تُحتسب الإجابات", request=request)
        _finalize(db, q, at, {} if late else b.answers, o, b.auto)
        pct = round(100 * at.score / at.total, 1) if at.total else 0
        log(db, "quiz_submit", "info", u, target=q.title,
            detail=f"{at.score}/{at.total} ({pct}%) — مخالفات: {at.violations}{' — تسليم تلقائي' if b.auto else ''}", request=request)
        if o["email_result"] and u.email:
            rows = [("الكويز", q.title)]
            if o["show_result"] == "immediate":
                rows += [("الدرجة", f"{at.score} / {at.total}"), ("النسبة", f"{pct}%"),
                         ("الحالة", "ناجح" if pct >= o["pass_percent"] else "راسب")]
            else:
                rows.append(("الحالة", "تم استلام إجاباتك، وستظهر النتيجة لاحقاً حسب إعداد المعيد"))
            enqueue(db, u.email, f"نتيجة كويز: {q.title}", mail_html(f"مرحباً {u.name or u.username}", rows))
    sh = o["show_result"] == "immediate"
    return {"score": at.score if sh else None, "total": at.total if sh else None,
            "percent": round(100 * at.score / at.total, 1) if sh and at.total else None,
            "passed": (100 * at.score / at.total >= o["pass_percent"]) if sh and at.total else None}
