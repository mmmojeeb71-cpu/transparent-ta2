"""أدوات المعلم داخل المؤسسة (كما في الفصل الدراسي): قائمة الطلاب، التحضير اليومي، الاختبارات والدرجات، ومحتوى/إعلانات الوحدة.
كل نقطة تتطلب الصلاحية المقابلة (students.manage / attendance.manage / exams.manage / content.manage) ويُفرض نطاقها على الوحدة المطلوبة
(وحدات عضوية المعلم أو ما فُوِّض له) — وقراءة الطالب لبياناته فقط عبر /my."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .core import get_db, lt
from .database import Assessment, Grade, InstAttendance, OrgUnit, UnitPost, User, UserUnit, now
from .notify import notify
from .org import _audit, _need, _scope_paths, _unit, org_user

router = APIRouter(prefix="/api/teach")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ATT = ("present", "absent", "late", "excused")
KINDS = ("quiz", "homework", "midterm", "final", "activity", "oral")


def _day(v: str) -> str:
    v = (v or "").strip() or date.today().isoformat()
    if not DAY.match(v):
        raise HTTPException(422, "تاريخ غير صالح")
    try:
        date.fromisoformat(v)
    except ValueError:
        raise HTTPException(422, "تاريخ غير صالح")
    return v


def _scoped(db, u: User, perm: str, unit_id: int) -> OrgUnit:
    _need(db, u, perm)
    return _unit(db, u, unit_id, _scope_paths(db, u))


def _roster(db, u: User, unit: OrgUnit) -> list[User]:
    """طلاب الوحدة وكل ما تحتها (نشطون فقط)."""
    ids = [x.id for x in db.query(OrgUnit.id).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.path.like(unit.path + "%"), OrgUnit.status == "active")]
    uids = {m.user_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.unit_id.in_(ids or [0]))}
    return db.query(User).filter(User.institution_id == u.institution_id, User.id.in_(uids or [0]), User.inst_role == "student",
                                 User.status.in_(("active", "invited"))).order_by(User.name, User.id).all()


def _sd(x: User) -> dict:
    return {"id": x.id, "name": x.name or x.username, "username": x.username, "gender": getattr(x, "gender", "") or "", "emp_no": getattr(x, "emp_no", "") or ""}


@router.get("/roster")
def roster(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    from .org import _my_perms
    perms = _my_perms(db, u)
    perm = next((p for p in ("students.manage", "attendance.manage", "exams.manage", "content.manage", "quran.log") if p in perms), None)
    if not perm:
        raise HTTPException(403, "لا تملك صلاحية")
    unit = _scoped(db, u, perm, unit_id)
    rows = _roster(db, u, unit)
    return {"unit": {"id": unit.id, "name": unit.name}, "rows": [_sd(x) for x in rows]}


# ───────── التحضير
@router.get("/attendance")
def att_get(unit_id: int, day: str = "", u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "attendance.manage", unit_id)
    day = _day(day)
    cur = {a.student_id: a for a in db.query(InstAttendance).filter(InstAttendance.unit_id == unit.id, InstAttendance.day == day)}
    rows = [{**_sd(s), "status": cur[s.id].status if s.id in cur else "", "note": cur[s.id].note if s.id in cur else ""} for s in _roster(db, u, unit)]
    return {"day": day, "taken": bool(cur), "rows": rows}


class AttRow(BaseModel):
    student_id: int
    status: str
    note: str = Field(default="", max_length=200)


class AttIn(BaseModel):
    unit_id: int
    day: str = ""
    rows: list[AttRow] = Field(max_length=2000)


@router.post("/attendance")
def att_save(b: AttIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "attendance.manage", b.unit_id)
    day = _day(b.day)
    ok = {s.id for s in _roster(db, u, unit)}
    cur = {a.student_id: a for a in db.query(InstAttendance).filter(InstAttendance.unit_id == unit.id, InstAttendance.day == day)}
    n = 0
    for r in b.rows:
        if r.student_id not in ok or r.status not in ATT:
            continue
        a = cur.get(r.student_id)
        if a:
            a.status, a.note, a.by, a.updated_at = r.status, r.note.strip(), u.id, now()
        else:
            db.add(InstAttendance(owner_id=u.owner_id, institution_id=u.institution_id, unit_id=unit.id, student_id=r.student_id, day=day,
                                  status=r.status, note=r.note.strip(), by=u.id))
        n += 1
    db.commit()
    _audit(db, u, "org_user", unit.name, f"تحضير {day}: {n} طالب")
    return {"ok": True, "saved": n}


@router.get("/attendance/summary")
def att_summary(unit_id: int, start: str = "", end: str = "", u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "attendance.manage", unit_id)
    q = db.query(InstAttendance.student_id, InstAttendance.status, func.count(InstAttendance.id)).filter(InstAttendance.unit_id == unit.id)
    if start:
        q = q.filter(InstAttendance.day >= _day(start))
    if end:
        q = q.filter(InstAttendance.day <= _day(end))
    agg: dict = {}
    for sid, st, c in q.group_by(InstAttendance.student_id, InstAttendance.status):
        agg.setdefault(sid, {})[st] = c
    days = db.query(func.count(func.distinct(InstAttendance.day))).filter(InstAttendance.unit_id == unit.id).scalar() or 0
    out = []
    for s in _roster(db, u, unit):
        a = agg.get(s.id, {})
        tot = sum(a.values())
        out.append({**_sd(s), "present": a.get("present", 0), "absent": a.get("absent", 0), "late": a.get("late", 0), "excused": a.get("excused", 0),
                    "rate": round(100 * (a.get("present", 0) + a.get("late", 0)) / tot) if tot else None})
    return {"days": days, "rows": out}


# ───────── الاختبارات والدرجات
class AssIn(BaseModel):
    unit_id: int
    title: str = Field(min_length=2, max_length=120)
    kind: str = "quiz"
    max_score: float = Field(default=100, gt=0, le=1000)
    weight: float = Field(default=0, ge=0, le=100)
    on_date: str = ""


def _ass(db, u: User, aid: int) -> tuple[Assessment, OrgUnit]:
    a = db.get(Assessment, aid)
    if not a or a.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    return a, _scoped(db, u, "exams.manage", a.unit_id)


@router.get("/assessments")
def ass_list(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "exams.manage", unit_id)
    rows = db.query(Assessment).filter(Assessment.unit_id == unit.id).order_by(Assessment.id.desc()).limit(300).all()
    gc = dict(db.query(Grade.assessment_id, func.count(Grade.id)).filter(Grade.assessment_id.in_([a.id for a in rows] or [0]), Grade.score != None)   # noqa: E711
              .group_by(Grade.assessment_id).all())
    return {"rows": [{"id": a.id, "title": a.title, "kind": a.kind, "max": a.max_score, "weight": a.weight, "date": a.on_date, "published": bool(a.published), "graded": gc.get(a.id, 0)} for a in rows]}


@router.post("/assessments")
def ass_create(b: AssIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "exams.manage", b.unit_id)
    if b.kind not in KINDS:
        raise HTTPException(422, "نوع غير صالح")
    a = Assessment(owner_id=u.owner_id, institution_id=u.institution_id, unit_id=unit.id, title=b.title.strip(), kind=b.kind, max_score=b.max_score,
                   weight=b.weight, on_date=_day(b.on_date), created_by=u.id)
    db.add(a)
    db.commit()
    return {"id": a.id}


class AssPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    max_score: float | None = Field(default=None, gt=0, le=1000)
    weight: float | None = Field(default=None, ge=0, le=100)
    published: bool | None = None


@router.put("/assessments/{aid}")
def ass_edit(aid: int, b: AssPatch, u: User = Depends(org_user), db: Session = Depends(get_db)):
    a, unit = _ass(db, u, aid)
    if b.title is not None:
        a.title = b.title.strip()
    if b.max_score is not None:
        if db.query(Grade.id).filter(Grade.assessment_id == a.id, Grade.score > b.max_score).first():
            raise HTTPException(409, "توجد درجات أعلى من الدرجة العظمى الجديدة")
        a.max_score = b.max_score
    if b.weight is not None:
        a.weight = b.weight
    if b.published is not None:
        was, a.published = a.published, 1 if b.published else 0
        if a.published and not was:
            for s in _roster(db, u, unit):
                notify(db, s.id, "نُشرت درجة جديدة", f"{a.title} — {unit.name}", "info", "/student", dedupe=f"grade-{a.id}-{s.id}")
    db.commit()
    return {"ok": True}


@router.delete("/assessments/{aid}")
def ass_del(aid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    a, _ = _ass(db, u, aid)
    db.query(Grade).filter(Grade.assessment_id == a.id).delete(synchronize_session=False)
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/assessments/{aid}/grades")
def grades_get(aid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    a, unit = _ass(db, u, aid)
    cur = {g.student_id: g for g in db.query(Grade).filter(Grade.assessment_id == a.id)}
    return {"max": a.max_score, "title": a.title, "rows": [{**_sd(s), "score": cur[s.id].score if s.id in cur else None, "note": cur[s.id].note if s.id in cur else ""} for s in _roster(db, u, unit)]}


class GradeRow(BaseModel):
    student_id: int
    score: float | None = None
    note: str = Field(default="", max_length=200)


class GradesIn(BaseModel):
    rows: list[GradeRow] = Field(max_length=2000)


@router.post("/assessments/{aid}/grades")
def grades_save(aid: int, b: GradesIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    a, unit = _ass(db, u, aid)
    ok = {s.id for s in _roster(db, u, unit)}
    cur = {g.student_id: g for g in db.query(Grade).filter(Grade.assessment_id == a.id)}
    n = 0
    for r in b.rows:
        if r.student_id not in ok:
            continue
        if r.score is not None and not (0 <= r.score <= a.max_score):
            raise HTTPException(422, f"الدرجة يجب أن تكون بين 0 و{a.max_score:g}")
        g = cur.get(r.student_id)
        if g:
            g.score, g.note, g.by, g.updated_at = r.score, r.note.strip(), u.id, now()
        else:
            db.add(Grade(owner_id=u.owner_id, assessment_id=a.id, student_id=r.student_id, score=r.score, note=r.note.strip(), by=u.id))
        n += 1
    db.commit()
    return {"ok": True, "saved": n}


@router.get("/gradebook")
def gradebook(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "exams.manage", unit_id)
    ass = db.query(Assessment).filter(Assessment.unit_id == unit.id).order_by(Assessment.id).limit(60).all()
    gs: dict = {}
    for g in db.query(Grade).filter(Grade.assessment_id.in_([a.id for a in ass] or [0])):
        gs[(g.student_id, g.assessment_id)] = g.score
    rows = []
    for s in _roster(db, u, unit):
        sc = [gs.get((s.id, a.id)) for a in ass]
        got = [(v, a) for v, a in zip(sc, ass) if v is not None]
        pct = round(100 * sum(v for v, _ in got) / sum(a.max_score for _, a in got), 1) if got else None
        rows.append({**_sd(s), "scores": sc, "percent": pct})
    return {"assessments": [{"id": a.id, "title": a.title, "max": a.max_score} for a in ass], "rows": rows}


# ───────── المحتوى والإعلانات
class PostIn(BaseModel):
    unit_id: int
    kind: str = "notice"
    title: str = Field(min_length=2, max_length=140)
    body: str = Field(default="", max_length=4000)
    url: str = Field(default="", max_length=500)


@router.get("/posts")
def posts(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "content.manage", unit_id)
    rows = db.query(UnitPost).filter(UnitPost.unit_id == unit.id, UnitPost.deleted == 0).order_by(UnitPost.id.desc()).limit(100).all()
    return {"rows": [{"id": p.id, "kind": p.kind, "title": p.title, "body": p.body, "url": p.url, "at": lt(p.created_at)} for p in rows]}


@router.post("/posts")
def post_create(b: PostIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "content.manage", b.unit_id)
    if b.kind not in ("notice", "link", "lesson", "homework"):
        raise HTTPException(422, "نوع غير صالح")
    url = b.url.strip()
    if url and not re.match(r"^https?://", url, re.I):
        raise HTTPException(422, "الرابط يجب أن يبدأ بـ http:// أو https://")
    p = UnitPost(owner_id=u.owner_id, institution_id=u.institution_id, unit_id=unit.id, kind=b.kind, title=b.title.strip(), body=b.body.strip(), url=url, created_by=u.id)
    db.add(p)
    db.commit()
    for s in _roster(db, u, unit)[:500]:
        notify(db, s.id, "جديد في " + unit.name, p.title, "info", "/student", dedupe=f"post-{p.id}-{s.id}")
    return {"id": p.id}


@router.delete("/posts/{pid}")
def post_del(pid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    p = db.get(UnitPost, pid)
    if not p or p.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    _scoped(db, u, "content.manage", p.unit_id)
    p.deleted = 1
    db.commit()
    return {"ok": True}


# ───────── الطالب: ما يخصه فقط
@router.get("/my")
def my(u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role != "student":
        raise HTTPException(403, "للطلاب فقط")
    mine = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == u.id)]
    units = db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.id.in_(mine or [0])).all()
    anc = set()
    for x in units:
        anc |= {int(i) for i in x.path.strip("/").split("/") if i}
    names = {x.id: x.name for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.id.in_(list(anc) or [0]))}
    posts = db.query(UnitPost).filter(UnitPost.institution_id == u.institution_id, UnitPost.unit_id.in_(list(anc) or [0]), UnitPost.deleted == 0).order_by(UnitPost.id.desc()).limit(30).all()
    att = dict(db.query(InstAttendance.status, func.count(InstAttendance.id)).filter(InstAttendance.student_id == u.id).group_by(InstAttendance.status).all())
    grades = (db.query(Grade, Assessment).join(Assessment, Assessment.id == Grade.assessment_id)
              .filter(Grade.student_id == u.id, Assessment.published == 1, Grade.score != None).order_by(Assessment.id.desc()).limit(60).all())   # noqa: E711
    return {"units": [{"id": x.id, "name": x.name} for x in units],
            "posts": [{"title": p.title, "body": p.body, "url": p.url, "kind": p.kind, "unit": names.get(p.unit_id, ""), "at": lt(p.created_at)} for p in posts],
            "attendance": {k: att.get(k, 0) for k in ATT},
            "grades": [{"title": a.title, "kind": a.kind, "score": g.score, "max": a.max_score, "unit": names.get(a.unit_id, ""), "date": a.on_date} for g, a in grades]}


# ═════════ التحضير والكويز عبر الإنترنت (نفس نظام المعيد/الدكتور الفردي، مربوط بوحدة المؤسسة)
import json
import time
import uuid
from datetime import timedelta

from fastapi import File, Form, UploadFile

from . import antifraud as AF
from .core import STATUS_AR, secs
from .database import Attempt, Attendance, LabSession, Quiz


def _sess(db, u: User, sid: int, perm: str) -> tuple[LabSession, OrgUnit]:
    s = db.get(LabSession, sid)
    if not s or not s.unit_id:
        raise HTTPException(404, "الحصة غير موجودة")
    return s, _scoped(db, u, perm, s.unit_id)


class OnOpen(BaseModel):
    unit_id: int
    minutes: float = Field(default=10, gt=0, le=240)
    late_after: float = Field(default=0, ge=0, le=240)
    req_code: bool = False
    title: str = Field(default="", max_length=160)


@router.post("/online/open")
def on_open(b: OnOpen, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "attendance.manage", b.unit_id)
    today = date.today().isoformat()
    s = db.query(LabSession).filter(LabSession.unit_id == unit.id).order_by(LabSession.id.desc()).first()
    if not s or s.created_at.strftime("%Y-%m-%d") != now().strftime("%Y-%m-%d") or (b.title.strip() and s.title != b.title.strip()):
        s = LabSession(uid=uuid.uuid4().hex, title=b.title.strip() or f"{unit.name} — {today}", unit_id=unit.id)
        db.add(s)
        db.flush()
    s.att_mode, s.att_total = "online", int(b.minutes * 60)
    s.att_opened_at, s.att_until = now(), now() + timedelta(seconds=int(b.minutes * 60))
    s.late_after, s.req_code = int(b.late_after * 60), 1 if b.req_code else 0
    db.commit()
    _audit(db, u, "org_user", unit.name, f"فتح التحضير عبر الإنترنت ({b.minutes:g} د)")
    return {"ok": True, "session_id": s.id}


@router.get("/online/live")
def on_live(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "attendance.manage", unit_id)
    s = db.query(LabSession).filter(LabSession.unit_id == unit.id).order_by(LabSession.id.desc()).first()
    if not s:
        return {"session": None}
    from .routers.attendance import _secret
    att = {a.user_id: a for a in db.query(Attendance).filter_by(session_id=s.id)}
    roster = _roster(db, u, unit)
    code = None
    if s.req_code and secs(s.att_until) > 0:
        code = {"code": AF.totp_code(_secret(s), time.time()), "left": AF.code_left(time.time())}
    here = [{"id": x.id, "name": x.name or x.username, "status": STATUS_AR.get(att[x.id].status, ""), "at": lt(att[x.id].at, "%H:%M:%S")}
            for x in roster if x.id in att and att[x.id].status in ("present", "late")]
    miss = [{"id": x.id, "name": x.name or x.username} for x in roster if x.id not in att or att[x.id].status not in ("present", "late")]
    quizzes = [{"id": q.id, "title": q.title, "active": bool(q.active), "minutes": q.duration // 60, "questions": len(json.loads(q.questions or "[]")),
                "submitted": db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None).count()}   # noqa: E711
               for q in db.query(Quiz).filter_by(session_id=s.id).order_by(Quiz.id.desc())]
    return {"session": {"id": s.id, "title": s.title, "open": secs(s.att_until) > 0, "remaining": secs(s.att_until), "total": s.att_total}, "code": code,
            "present": here, "missing": miss, "eligible": len(roster), "quizzes": quizzes}


class OnMin(BaseModel):
    minutes: float = Field(default=5, gt=0, le=240)


@router.post("/online/{sid}/extend")
def on_extend(sid: int, b: OnMin, u: User = Depends(org_user), db: Session = Depends(get_db)):
    s, _ = _sess(db, u, sid, "attendance.manage")
    base = s.att_until if secs(s.att_until) > 0 else now()
    s.att_until = base + timedelta(minutes=b.minutes)
    s.att_total = max(s.att_total or 0, secs(s.att_until))
    db.commit()
    return {"ok": True}


@router.post("/online/{sid}/close")
def on_close(sid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """يغلق البوابة ويرحّل النتيجة إلى سجل التحضير اليومي: من حضر = حاضر/متأخر، ومن لم يحضر = غائب (دون المساس بمن حُضّر يدوياً بعذر)."""
    s, unit = _sess(db, u, sid, "attendance.manage")
    s.att_until = None
    day = s.created_at.strftime("%Y-%m-%d")
    att = {a.user_id: a for a in db.query(Attendance).filter_by(session_id=s.id)}
    cur = {a.student_id: a for a in db.query(InstAttendance).filter(InstAttendance.unit_id == unit.id, InstAttendance.day == day)}
    n = 0
    for x in _roster(db, u, unit):
        a = att.get(x.id)
        st = a.status if a and a.status in ("present", "late", "excused") else "absent"
        old = cur.get(x.id)
        if old:
            if old.status == "excused" and st == "absent":
                continue
            old.status, old.by, old.updated_at = st, u.id, now()
        else:
            db.add(InstAttendance(owner_id=u.owner_id, institution_id=u.institution_id, unit_id=unit.id, student_id=x.id, day=day, status=st, by=u.id))
        n += 1
    db.commit()
    _audit(db, u, "org_user", unit.name, f"إغلاق التحضير عبر الإنترنت وترحيل {n} طالب")
    return {"ok": True, "saved": n}


@router.post("/online/{sid}/mark")
def on_mark(sid: int, student_id: int, status: str, u: User = Depends(org_user), db: Session = Depends(get_db)):
    s, unit = _sess(db, u, sid, "attendance.manage")
    if status not in ("present", "late", "absent", "excused", "none") or student_id not in {x.id for x in _roster(db, u, unit)}:
        raise HTTPException(422, "بيانات غير صالحة")
    a = db.query(Attendance).filter_by(session_id=s.id, user_id=student_id).first()
    if status == "none":
        if a:
            db.delete(a)
    elif a:
        a.status, a.method, a.at = status, "manual", now()
    else:
        db.add(Attendance(owner_id=u.owner_id, session_id=s.id, user_id=student_id, status=status, method="manual", source="cloud"))
    db.commit()
    return {"ok": True}


# ───── الكويزات
def _quiz(db, u: User, qid: int) -> tuple[Quiz, LabSession, OrgUnit]:
    q = db.get(Quiz, qid)
    s = db.get(LabSession, q.session_id) if q else None
    if not q or not s or not s.unit_id:
        raise HTTPException(404, "الكويز غير موجود")
    return q, s, _scoped(db, u, "exams.manage", s.unit_id)


@router.post("/online/quiz")
async def on_quiz_new(unit_id: int = Form(...), title: str = Form(""), minutes: float = Form(10), text: str = Form(""), shuffle: str = Form("1"),
                      file: UploadFile | None = File(None), u: User = Depends(org_user), db: Session = Depends(get_db)):
    unit = _scoped(db, u, "exams.manage", unit_id)
    from .quizparse import extract_text, parse_questions
    from .routers.quizzes import norm_opts
    try:
        if file and file.filename:
            text = extract_text(file.filename, await file.read())
        qs = parse_questions(text)
    except Exception as e:                                                       # noqa: BLE001
        raise HTTPException(422, f"تعذّر قراءة الأسئلة: {e}")
    if not qs or not (0 < minutes <= 240):
        raise HTTPException(422, "أضف أسئلة بصيغة صحيحة ومدة بين 1 و240 دقيقة")
    from .billing import check_limit
    check_limit(db, u, "quizzes", 1)
    s = db.query(LabSession).filter(LabSession.unit_id == unit.id).order_by(LabSession.id.desc()).first()
    if not s or s.created_at.strftime("%Y-%m-%d") != now().strftime("%Y-%m-%d"):
        s = LabSession(uid=uuid.uuid4().hex, title=f"{unit.name} — {date.today().isoformat()}", unit_id=unit.id)
        db.add(s)
        db.flush()
    q = Quiz(uid=uuid.uuid4().hex, session_id=s.id, title=(title.strip() or "كويز")[:160], duration=int(minutes * 60), count=0,
             questions=json.dumps(qs, ensure_ascii=False), opts=json.dumps(norm_opts({"shuffle_q": shuffle == "1", "shuffle_opts": shuffle == "1", "require_attendance": False})))
    db.add(q)
    db.commit()
    _audit(db, u, "org_user", unit.name, f"كويز جديد: {q.title} ({len(qs)} سؤال)")
    return {"ok": True, "id": q.id, "questions": len(qs)}


@router.post("/online/quiz/{qid}/{action}")
def on_quiz_action(qid: int, action: str, u: User = Depends(org_user), db: Session = Depends(get_db)):
    q, s, unit = _quiz(db, u, qid)
    if action not in ("start", "stop"):
        raise HTTPException(404, "غير موجود")
    if action == "start":
        sids = [x.id for x in db.query(LabSession.id).filter(LabSession.unit_id == unit.id)]
        db.query(Quiz).filter(Quiz.active == 1, Quiz.session_id.in_(sids or [0])).update({"active": 0}, synchronize_session=False)   # يوقف كويز هذه الوحدة فقط
        q.active, q.started_at = 1, now()
    else:
        q.active = 0
    db.commit()
    return {"ok": True}


@router.delete("/online/quiz/{qid}")
def on_quiz_del(qid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    q, s, unit = _quiz(db, u, qid)
    db.query(Attempt).filter_by(quiz_id=q.id).delete()
    db.delete(q)
    db.commit()
    return {"ok": True}


@router.get("/online/quiz/{qid}/results")
def on_quiz_results(qid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    q, s, unit = _quiz(db, u, qid)
    rows = db.query(Attempt, User).join(User, User.id == Attempt.user_id).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None).order_by(Attempt.score.desc()).all()   # noqa: E711
    return {"title": q.title, "rows": [{"name": x.name or x.username, "score": a.score, "total": a.total, "percent": round(100 * a.score / a.total, 1) if a.total else 0,
                                        "invalid": bool(a.invalid)} for a, x in rows]}


@router.post("/online/quiz/{qid}/to-grades")
def on_quiz_grades(qid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """ترحيل نتائج الكويز إلى سجل الدرجات كاختبار (غير منشور للطلاب حتى يراجعه المعلم)."""
    q, s, unit = _quiz(db, u, qid)
    rows = db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None, func.coalesce(Attempt.invalid, 0) == 0).all()   # noqa: E711
    if not rows:
        raise HTTPException(422, "لا نتائج مسلَّمة بعد")
    mx = max(a.total for a in rows) or 1
    a_ = Assessment(owner_id=u.owner_id, institution_id=u.institution_id, unit_id=unit.id, title=q.title, kind="quiz", max_score=mx, weight=0,
                    on_date=date.today().isoformat(), published=0, created_by=u.id)
    db.add(a_)
    db.flush()
    ok = {x.id for x in _roster(db, u, unit)}
    for a in rows:
        if a.user_id in ok:
            db.add(Grade(owner_id=u.owner_id, assessment_id=a_.id, student_id=a.user_id, score=a.score, note="كويز إلكتروني", by=u.id))
    db.commit()
    return {"ok": True, "assessment_id": a_.id}
