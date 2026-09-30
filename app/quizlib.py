"""منطق الكويز المشترك: اختيار الأسئلة، التصحيح، مؤشرات الاشتباه، إرسال النتيجة."""
import json, random
from datetime import timedelta

from sqlalchemy.orm import Session

from . import config as C
from .core import S, audit, fmt_dt
from .database import Attempt, LabSession, Quiz, User, now
from .mailer import send_async
from .reports import similar_pairs

GRACE = 10          # ثوانٍ سماح للتسليم بعد انتهاء الوقت


def selected(q: Quiz, at: Attempt):
    """ترتيب ثابت لكل طالب (يسمح بالاستئناف) → (الأسئلة, المولّد العشوائي, فهارس المختار)."""
    qs = json.loads(q.questions or "[]")
    rnd = random.Random(at.id * 7919 + at.user_id)
    idx = list(range(len(qs)))
    if q.shuffle_q or (q.count and q.count < len(qs)):
        rnd.shuffle(idx)
    if q.count:
        idx = idx[:q.count]
    if not q.shuffle_q:
        idx.sort()
    return qs, rnd, idx


def bump(at: Attempt, key: str, n: int = 1):
    d = json.loads(at.flags or "{}")
    d[key] = d.get(key, 0) + n
    at.flags = json.dumps(d, ensure_ascii=False)


def can_see_score(q: Quiz) -> bool:
    return q.show_result == "now" or (q.show_result == "after" and not q.active)


def finalize(db: Session, q: Quiz, at: Attempt, answers: dict, auto: str = "", late: bool = False, request=None):
    qs, _, idx = selected(q, at)
    clean = {str(k): v for k, v in (answers or {}).items() if str(k).isdigit() and int(k) in idx}
    at.answers = json.dumps(clean)
    at.score = sum(1 for i in idx if clean.get(str(i)) == qs[i]["answer"])
    at.total, at.submitted_at = len(idx), now()
    if auto:
        at.auto = auto
    used = (at.submitted_at - at.started_at).total_seconds()
    fp = S(db, "fast_submit_pct")
    if fp and q.duration and used < q.duration * fp / 100 and len(idx) >= 5:
        bump(at, "fast")
    if late:
        bump(at, "late")
    db.commit()
    u = db.get(User, at.user_id)
    p = round(100 * at.score / at.total, 1) if at.total else 0
    audit(db, "quiz_submit", "info", u, target=q.title, detail=f"{at.score}/{at.total} ({p}%)" + (f" — {auto}" if auto else ""), request=request)
    if json.loads(at.flags or "{}").get("fast"):
        audit(db, "quiz_fast_submit", "warning", u, target=q.title, detail=f"سلّم خلال {int(used)} ثانية من أصل {q.duration}", request=request)
    if late:
        audit(db, "quiz_late_submit", "warning", u, target=q.title, detail="تسليم بعد انتهاء الوقت — حُسبت الإجابات المحفوظة فقط", request=request)
    # كشف تطابق الأخطاء مع زملاء آخرين
    mw = S(db, "similar_wrong_min")
    if mw:
        others = [(x.name or x.username, a) for a, x in db.query(Attempt, User).join(User, User.id == Attempt.user_id)
                  .filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None, Attempt.id != at.id)]  # noqa: E711
        for n1, n2, same, both, com in similar_pairs(json.loads(q.questions or "[]"), [(u.name or u.username, at)] + others, mw):
            if n1 == (u.name or u.username):
                audit(db, "quiz_similarity", "warning", u, target=q.title,
                      detail=f"تطابق أخطاء مع {n2}: {same} إجابة خاطئة متطابقة من {both} خطأ مشترك", request=request,
                      dedupe=f"sim:{q.id}:{u.id}:{n2}")
    if q.show_result == "now" and S(db, "quiz_result_email") and u and u.email:
        ok = p >= q.pass_percent
        html = (f'<div dir="rtl" style="font-family:Tahoma,Arial;line-height:1.9"><h2>نتيجتك في «{q.title}»</h2>'
                f'<p>الدرجة: <b>{at.score} / {at.total}</b> ({p}%)<br>الحالة: <b style="color:{"#0a7" if ok else "#c00"}">{"ناجح" if ok else "راسب"}</b>'
                f'<br>وقت التسليم: {fmt_dt(at.submitted_at, "%Y-%m-%d %H:%M")}</p><p style="color:#888">{C.SITE_NAME}</p></div>')
        send_async(u.email, f"نتيجة {q.title}", html)


def finalize_expired(db: Session):
    """أي محاولة انتهى وقتها ولم تُسلَّم (أُغلق المتصفح مثلاً) يسلّمها الخادم بآخر إجابات محفوظة."""
    rows = db.query(Attempt, Quiz).join(Quiz, Quiz.id == Attempt.quiz_id).filter(Attempt.submitted_at == None).all()  # noqa: E711
    for at, q in rows:
        if (now() - at.started_at).total_seconds() > q.duration + GRACE * 3:
            bump(at, "server_submit")
            finalize(db, q, at, json.loads(at.answers or "{}"), auto="سلّمه الخادم بعد انتهاء الوقت")


def require_att(db: Session, q: Quiz) -> bool:
    return bool(q.require_att == 1 or (q.require_att == -1 and S(db, "require_att_for_quiz")))
