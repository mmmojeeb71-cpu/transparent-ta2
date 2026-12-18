import json, random, uuid
import re
from datetime import timedelta
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from .. import antifraud as AF
from ..core import admin_only, client, current, enqueue, get_db, log, lt, mail_html, need, rate, secs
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
    from ..billing import check_limit
    check_limit(db, me, "quizzes", 1)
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
def set_opts(qid: int, b: OptsIn, request: Request, db: Session = Depends(get_db), me=Q):
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    q.opts = json.dumps(norm_opts(b.opts))
    db.commit()
    log(db, "quiz_options", "info", me, target=f"كويز {qid}", request=request)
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
def del_quiz(qid: int, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    na = db.query(Attempt).filter_by(quiz_id=qid).delete()
    nq = db.query(Quiz).filter_by(id=qid).delete()
    db.commit()
    if nq:
        log(db, "quiz_delete", "high", me, target=f"كويز {qid}", detail=f"حُذفت {na} محاولة", request=request)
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
                    "passed": pct >= pp and not a.invalid, "violations": a.violations, "auto": bool(a.auto),
                    "seconds": int((a.submitted_at - a.started_at).total_seconds()),
                    "risk": a.risk or 0, "level": _level(a.risk or 0), "invalid": bool(a.invalid)})
    return out


@router.post("/api/admin/quizzes/{qid}/reset/{uid}")
def reset_attempt(qid: int, uid: int, request: Request, db: Session = Depends(get_db), me=Q):
    u = db.get(User, uid)
    db.query(Attempt).filter_by(quiz_id=qid, user_id=uid).delete()
    db.commit()
    log(db, "quiz_reset", "warn", me, target=u.username if u else uid, detail=f"كويز #{qid}", request=request)
    return {"ok": True}


def _level(score: int) -> str:
    return "high" if score >= 50 else "medium" if score >= 25 else "low"


def _flags(at) -> dict:
    try:
        d = json.loads(at.flags or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _log_items(at) -> list:
    try:
        return json.loads(at.answers_log or "[]")
    except ValueError:
        return []


def _answers(at) -> dict:
    try:
        d = json.loads(at.answers or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def score_risk(at, similar=0) -> dict:
    fl = _flags(at)
    r = AF.risk(violations=at.violations or 0, gaps=at.gaps or 0, fast=AF.fast_ratio(_log_items(at)),
                tab_switches=at.tab_switches or 0, blocked=at.blocked or 0, ip_changes=at.ip_changes or 0,
                fp_changed=1 if fl.get("fp_changed") else 0, similar=similar)
    at.risk, fl["list"] = r["score"], r["flags"]
    at.flags = json.dumps(fl, ensure_ascii=False)
    return r


def _similar(db, q, o):
    items = []
    for at in db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None):   # noqa: E711
        qs, _, idx = _selected(q, at, o)
        ans = _answers(at)
        wrong = {i: ans[str(i)] for i in idx if str(i) in ans and ans[str(i)] != qs[i]["answer"]}
        u = db.get(User, at.user_id)
        items.append({"id": at.user_id, "name": (u.name or u.username) if u else str(at.user_id), "wrong": wrong,
                      "at": at.submitted_at.timestamp(), "ip": at.ip})
    return AF.similar_pairs(items)


@router.get("/api/admin/quizzes/{qid}/monitor")
def monitor(qid: int, db: Session = Depends(get_db), _=Q):
    """مراقبة حيّة: من يجيب الآن، آخر نبض، المخالفات، درجة الخطر، وأزواج التشابه المشبوهة."""
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "غير موجود")
    o = qopts(q)
    pairs = _similar(db, q, o)
    sim = {}
    for p in pairs:
        for k in ("a", "b"):
            sim[p[k]] = sim.get(p[k], 0) + 1
    rows = []
    for at, u in db.query(Attempt, User).join(User, User.id == Attempt.user_id).filter(Attempt.quiz_id == qid):
        r = score_risk(at, sim.get(u.id, 0))
        rows.append({"user_id": u.id, "name": u.name or u.username, "done": bool(at.submitted_at), "invalid": bool(at.invalid),
                     "answered": len(_answers(at)), "ping_ago": int((now() - at.last_ping).total_seconds()) if at.last_ping else None,
                     "violations": at.violations, "gaps": at.gaps, "blocked": at.blocked, "risk": r["score"], "level": r["level"],
                     "flags": r["flags"]})
    db.commit()
    rows.sort(key=lambda x: (-x["risk"], x["name"]))
    return {"active": bool(q.active), "remaining": secs(q.started_at + timedelta(seconds=q.duration)) if q.active and q.started_at else 0,
            "rows": rows, "pairs": pairs}


@router.post("/api/admin/quizzes/{qid}/invalidate/{uid}")
def invalidate(qid: int, uid: int, request: Request, db: Session = Depends(get_db), me=Q):
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=uid).first()
    u = db.get(User, uid)
    if not at or not u:
        raise HTTPException(404, "غير موجود")
    fl = _flags(at)
    fl["orig_score"] = at.score
    at.invalid, at.score, at.flags = 1, 0, json.dumps(fl, ensure_ascii=False)
    if not at.submitted_at:
        at.submitted_at, at.total = now(), at.total or 0
    db.commit()
    log(db, "quiz_invalidate", "warn", me, target=u.username, detail=f"كويز #{qid}", request=request)
    return {"ok": True}


# ───────── الطالب
class TabIn(BaseModel):
    tab_id: str
    fp: str = ""


class SubmitIn(TabIn):
    answers: dict = {}
    auto: bool = False


class EvIn(TabIn):
    type: str


class AnsIn(TabIn):
    id: int                 # رقم السؤال الأصلي
    k: int                  # مفتاح الخيار الأصلي
    pos: int                # ترتيب السؤال في قائمة هذا الطالب
    t: int = 0              # ms منذ بدء الكويز حسب ساعة المتصفح (للكشف عن السرعة غير البشرية فقط)


def _per_q(q, n):
    return max(5, q.duration // max(1, n))


def _fp(b) -> str:
    return re.sub(r"[^0-9a-f]", "", (b.fp or "").lower())[:64]


def _attempt(db, qid, u, b, request=None):
    q = db.get(Quiz, qid)
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if not q or not at:
        raise HTTPException(404, "لا توجد محاولة")
    if at.tab_id != b.tab_id and not at.submitted_at:
        raise HTTPException(409, "تم فتح الكويز في تبويب آخر، وهذا التبويب لم يعد صالحاً")
    return q, at


def _touch(db, at, b, request):
    """نبض: يحدّث آخر اتصال، ويرصد الانقطاع وتغيّر IP وبصمة الجهاز."""
    n = now()
    if at.last_ping and (n - at.last_ping).total_seconds() > 25:
        at.gaps = (at.gaps or 0) + 1
    at.last_ping = n
    ip = request.client.host if request.client else ""
    xf = request.headers.get("x-forwarded-for", "")
    if C.MODE == "cloud" and xf:
        ip = xf.split(",")[0].strip()
    if ip and at.ip and ip != at.ip:
        at.ip_changes = (at.ip_changes or 0) + 1
        at.ip = ip
    fp = _fp(b)
    if fp:
        if at.fp and at.fp != fp:
            fl = _flags(at)
            fl["fp_changed"] = 1
            at.flags = json.dumps(fl)
        at.fp = at.fp or fp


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
        ip, _ = client(request)
        at = Attempt(quiz_id=qid, user_id=u.id, ip=ip, fp=_fp(b), last_ping=now())
        db.add(at)
        db.flush()
        log(db, "quiz_start", "info", u, target=q.title, request=request)
    elif at.tab_id and at.tab_id != b.tab_id:
        at.tab_switches = (at.tab_switches or 0) + 1
        log(db, "multi_tab", "high", u, target=q.title, detail="فتح الكويز في تبويب/نافذة ثانية أثناء محاولة قائمة", request=request)
    at.tab_id = b.tab_id
    _touch(db, at, b, request)
    db.commit()
    left = q.duration - int((now() - at.started_at).total_seconds())
    if left <= 0:
        _finalize(db, q, at, _answers(at), o, True)
        raise HTTPException(409, "انتهى وقتك")
    qs, rnd, idx = _selected(q, at, o)
    out = []
    for i in idx:
        opts = list(enumerate(qs[i]["options"]))
        if qs[i]["type"] != "tf" and o["shuffle_opts"]:
            rnd.shuffle(opts)
        out.append({"id": i, "q": qs[i]["q"], "options": [{"k": k, "t": t} for k, t in opts]})
    return {"remaining": left, "elapsed": int((now() - at.started_at).total_seconds()), "questions": out,
            "violations": at.violations, "saved": _answers(at),
            "opts": {"time_mode": o["time_mode"], "allow_back": o["allow_back"], "max_violations": o["max_violations"],
                     "per_q": _per_q(q, len(idx))}}


@router.post("/api/student/quiz/{qid}/answer")
def answer(qid: int, b: AnsIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    """حفظ فوري لكل إجابة على الخادم: لا يمكن تغيير سؤال انتهت نافذته، ولا يعتمد الخادم على ما يرسله المتصفح عند التسليم."""
    rate(f"ans:{u.id}", 90, 60, "إرسال سريع جداً")
    q, at = _attempt(db, qid, u, b)
    if at.submitted_at:
        raise HTTPException(409, "تم تسليم الكويز")
    o = qopts(q)
    qs, _, idx = _selected(q, at, o)
    elapsed = (now() - at.started_at).total_seconds()
    if elapsed > q.duration + 3:
        _finalize(db, q, at, _answers(at), o, True)
        raise HTTPException(409, "انتهى الوقت")
    if b.pos < 0 or b.pos >= len(idx) or idx[b.pos] != b.id or b.k < 0 or b.k >= len(qs[b.id]["options"]):
        raise HTTPException(422, "إجابة غير صالحة")
    if o["time_mode"] == "per_question" and elapsed > (b.pos + 1) * _per_q(q, len(idx)) + 4:
        log(db, "late_answer", "warn", u, target=q.title, detail=f"إجابة السؤال {b.pos + 1} بعد انتهاء وقته", request=request)
        return {"ok": False, "late": True}
    ans = _answers(at)
    if o["time_mode"] == "per_question" and str(b.id) in ans:
        return {"ok": True, "kept": True}                    # لا تعديل مع الوقت لكل سؤال
    ans[str(b.id)] = b.k
    lg = _log_items(at)
    lg.append([b.pos, b.k, max(0, int(b.t))])
    at.answers, at.answers_log = json.dumps(ans), json.dumps(lg[-400:])
    _touch(db, at, b, request)
    db.commit()
    return {"ok": True}


@router.post("/api/student/quiz/{qid}/ping")
def ping(qid: int, b: TabIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"ping:{u.id}", 30, 60, "نبضات كثيرة")
    q, at = _attempt(db, qid, u, b)
    if at.submitted_at:
        return {"done": True}
    _touch(db, at, b, request)
    db.commit()
    left = q.duration - int((now() - at.started_at).total_seconds())
    return {"remaining": max(0, left), "active": bool(q.active), "violations": at.violations}


COUNTED = ("hidden", "blur", "fullscreen_exit")
BLOCKED = ("copy", "paste", "cut", "contextmenu", "blocked_key", "print", "devtools")


@router.post("/api/student/quiz/{qid}/event")
def event(qid: int, b: EvIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"ev:{u.id}", 60, 60, "أحداث كثيرة")
    q = db.get(Quiz, qid)
    at = db.query(Attempt).filter_by(quiz_id=qid, user_id=u.id).first()
    if not q or not at or at.submitted_at:
        return {"violations": 0}
    counted = b.type in COUNTED
    if counted:
        at.violations += 1
    elif b.type in BLOCKED:
        at.blocked = (at.blocked or 0) + 1
    db.commit()
    if counted or at.blocked <= 3:
        log(db, "quiz_violation" if counted else "quiz_blocked_key", "warn" if counted else "info", u, target=q.title,
            detail=f"{b.type} (مجموع المخالفات {at.violations})", request=request)
    o = qopts(q)
    closed = False
    if counted and o["max_violations"] and at.violations >= o["max_violations"]:
        _close(db, q, at, u, o, request, "تجاوز الحد الأقصى للمخالفات")
        closed = True
    return {"violations": at.violations, "closed": closed}


def _close(db, q, at, u, o, request, why):
    _finalize(db, q, at, _answers(at), o, True)
    r = score_risk(at)
    db.commit()
    pct = round(100 * at.score / at.total, 1) if at.total else 0
    log(db, "quiz_submit", "info", u, target=q.title, detail=f"{at.score}/{at.total} ({pct}%) — {why}", request=request)
    if r["level"] == "high":
        log(db, "quiz_risk_high", "high", u, target=q.title, detail="درجة الخطر " + str(r["score"]) + ": " + "، ".join(f["why"] for f in r["flags"]), request=request)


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
            log(db, "late_submit", "warn", u, target=q.title, detail="تسليم بعد انتهاء الوقت — اعتُمد المحفوظ على الخادم فقط", request=request)
        final = _answers(at)                                  # المرجع هو المحفوظ على الخادم
        if not late and o["time_mode"] == "total":
            for k, v in (b.answers or {}).items():            # إجابات لم يصل حفظها (انقطاع شبكة): تُقبل في وضع الوقت الكلي فقط
                if str(k) not in final and isinstance(v, int):
                    final[str(k)] = v
        _finalize(db, q, at, final, o, b.auto)
        r = score_risk(at)
        db.commit()
        pct = round(100 * at.score / at.total, 1) if at.total else 0
        log(db, "quiz_submit", "info", u, target=q.title,
            detail=f"{at.score}/{at.total} ({pct}%) — مخالفات: {at.violations} — خطر {r['score']}{' — تسليم تلقائي' if b.auto else ''}", request=request)
        if r["level"] == "high":
            log(db, "quiz_risk_high", "high", u, target=q.title, detail="درجة الخطر " + str(r["score"]) + ": " + "، ".join(f["why"] for f in r["flags"]), request=request)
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
