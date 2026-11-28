"""وحدة المدرسة: بيانات المدرسة الرسمية، المقررات وإسناد المعلمين، جدول الحصص، النتائج وشهادات الفصل،
ملف الطالب وأولياء الأمور، السلوك، سجل الكادر ودوامه.
كل نقطة: مصادقة مؤسسة (org_user) + صلاحية (school.manage / results.manage) + نطاق وحدات + عزل المستأجر + تدقيق."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .core import get_db
from .database import (BehaviorRecord, Guardianship, Institution, OrgUnit, ResultEntry, SchoolSubject, StaffAttendance, StaffRecord,
                       StudentProfile, TeachingAssignment, TimetableSlot, User, UserUnit, now)
from .org import RANK, _audit, _in_scope, _need, _scope_paths, _unit, org_user

router = APIRouter(prefix="/api/school")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

GOVERNORATES = ["أمانة العاصمة", "صنعاء", "عدن", "تعز", "الحديدة", "إب", "ذمار", "حجة", "عمران", "صعدة", "المحويت", "ريمة", "البيضاء", "الجوف",
                "مأرب", "شبوة", "حضرموت", "المهرة", "أبين", "لحج", "الضالع", "سقطرى"]
OWNERSHIP = {"public": "حكومية", "private": "أهلية/خاصة", "community": "مجتمعية"}
GENDER = {"boys": "بنين", "girls": "بنات", "mixed": "مختلطة"}
STATUSES = {"active": "منتظم", "transferred": "منقول", "withdrawn": "منسحب", "graduated": "متخرّج"}
TERMS = {"t1": "الفصل الأول", "t2": "الفصل الثاني"}
WORK_SHARE = 0.4                                          # أعمال الفصل 40% والامتحان 60% (افتراضي قابل للتعديل بتشريع الوزارة)
MAX_SECOND_ROUND = 2                                      # أقصى عدد مواد رسوب يُسمح معه بدور ثانٍ (افتراضي يُستبدل بلائحة الوزارة)
NO_REPEAT = re.compile(r"(الأول|الثاني|الثالث)\s+الأساسي")  # لا رسوب في الصفوف 1–3
SUBJECTS_BASIC_LOW = ["القرآن الكريم", "التربية الإسلامية", "اللغة العربية", "الرياضيات", "العلوم", "التربية الفنية", "التربية الرياضية"]
SUBJECTS_BASIC = ["القرآن الكريم", "التربية الإسلامية", "اللغة العربية", "اللغة الإنجليزية", "الرياضيات", "العلوم", "الاجتماعيات", "التربية الفنية",
                  "التربية الرياضية"]
SUBJECTS_SEC_COMMON = ["القرآن الكريم", "التربية الإسلامية", "اللغة العربية", "اللغة الإنجليزية", "الرياضيات", "الحاسوب"]
SUBJECTS_SCI = ["الفيزياء", "الكيمياء", "الأحياء"]
SUBJECTS_ART = ["التاريخ", "الجغرافيا", "علم الاجتماع", "الفلسفة"]


def _day(v: str) -> str:
    v = (v or "").strip() or date.today().isoformat()
    if not DAY.match(v):
        raise HTTPException(422, "تاريخ غير صالح")
    try:
        date.fromisoformat(v)
    except ValueError:
        raise HTTPException(422, "تاريخ غير صالح")
    return v


def _inst(db, u) -> Institution:
    i = db.get(Institution, u.institution_id)
    if not i or i.type != "school":
        raise HTTPException(403, "هذه الوحدة خاصة بالمدارس")
    return i


def _grade(db, u, unit_id: int) -> OrgUnit:
    x = _unit(db, u, unit_id, _scope_paths(db, u))
    if x.kind != "grade":
        raise HTTPException(422, "اختر صفاً دراسياً")
    return x


def _section(db, u, unit_id: int) -> OrgUnit:
    x = _unit(db, u, unit_id, _scope_paths(db, u))
    if x.kind != "section":
        raise HTTPException(422, "اختر شعبة")
    return x


def _subject(db, u, sid: int) -> SchoolSubject:
    s = db.get(SchoolSubject, sid)
    if not s or s.institution_id != u.institution_id:
        raise HTTPException(404, "المقرر غير موجود")
    return s


def _is_manager(u) -> bool:
    return RANK.get(u.inst_role, 0) >= RANK["dept_head"]


def _student(db, u, sid: int) -> User:
    """الطالب ضمن مؤسستي ونطاقي (بعد _need)."""
    x = db.get(User, sid)
    if not x or x.institution_id != u.institution_id or x.inst_role != "student":
        raise HTTPException(404, "الطالب غير موجود")
    paths = _scope_paths(db, u)
    if paths is not None:
        uids = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == sid)]
        us = db.query(OrgUnit).filter(OrgUnit.id.in_(uids or [0])).all()
        if not any(_in_scope(paths, y) for y in us):
            raise HTTPException(404, "الطالب غير موجود")
    return x


def _section_students(db, u, unit: OrgUnit) -> list[User]:
    ids = {m.user_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.unit_id == unit.id)}
    return db.query(User).filter(User.institution_id == u.institution_id, User.id.in_(ids or [0]), User.inst_role == "student",
                                 User.status.in_(("active", "invited"))).order_by(User.name, User.id).all()


def _n(v, lo, hi, what):
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise HTTPException(422, f"{what}: قيمة غير صالحة")
    if v != v or v in (float("inf"), float("-inf")):
        raise HTTPException(422, f"{what}: قيمة غير صالحة")
    if v < lo or v > hi:
        raise HTTPException(422, f"{what}: يجب أن تكون بين {lo:g} و{hi:g}")
    return v


# ───────────────────────── 1) بيانات المدرسة
class ProfileIn(BaseModel):
    school_code: str = Field("", max_length=30)
    governorate: str = Field("", max_length=40)
    district: str = Field("", max_length=80)
    ownership: str = "public"
    gender_type: str = "mixed"
    shifts: str = "single"
    working_days: str = "0,1,2,3,4"
    periods_per_day: int = Field(6, ge=1, le=10)
    pass_mark: float = Field(50, ge=1, le=100)
    school_year: str = Field("", max_length=9)
    address: str = Field("", max_length=250)


@router.get("/profile")
def profile(u: User = Depends(org_user), db: Session = Depends(get_db)):
    i = _inst(db, u)
    return {"school_code": i.school_code or "", "governorate": i.governorate or "", "district": i.district or "", "ownership": i.ownership or "public",
            "gender_type": i.gender_type or "mixed", "shifts": i.shifts or "single", "working_days": i.working_days or "0,1,2,3,4",
            "periods_per_day": i.periods_per_day or 6, "pass_mark": i.pass_mark or 50, "results_published": bool(i.results_published), "school_year": i.school_year or "", "address": i.address or "",
            "name": i.name, "governorates": GOVERNORATES, "ownerships": OWNERSHIP, "genders": GENDER}


@router.put("/profile")
def profile_save(b: ProfileIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "لمدير المدرسة فقط")
    i = _inst(db, u)
    if b.governorate and b.governorate not in GOVERNORATES:
        raise HTTPException(422, "محافظة غير معروفة")
    if b.ownership not in OWNERSHIP or b.gender_type not in GENDER or b.shifts not in ("single", "double"):
        raise HTTPException(422, "قيمة غير صالحة")
    days = sorted({int(x) for x in b.working_days.split(",") if x.strip().isdigit() and 0 <= int(x) <= 6})
    if not days:
        raise HTTPException(422, "حدّد يوماً دراسياً واحداً على الأقل")
    if b.school_year and not re.match(r"^\d{4}-\d{4}$", b.school_year):
        raise HTTPException(422, "العام الدراسي بصيغة 2026-2027")
    for k in ("school_code", "governorate", "district", "ownership", "gender_type", "shifts", "periods_per_day", "pass_mark", "school_year", "address"):
        setattr(i, k, getattr(b, k))
    i.working_days = ",".join(map(str, days))
    db.commit()
    _audit(db, u, "school_profile", i.id)
    return {"ok": True}


# ───────────────────────── 2) المقررات وإسناد المعلمين
class SubjectIn(BaseModel):
    unit_id: int
    name: str = Field(..., min_length=1, max_length=80)
    track: str = ""
    periods: int = Field(2, ge=0, le=12)
    max_score: float = Field(100, ge=1, le=1000)


def _suggest(grade_name: str, track: str) -> list[str]:
    if NO_REPEAT.search(grade_name):
        return SUBJECTS_BASIC_LOW
    if "الأساسي" in grade_name:
        return SUBJECTS_BASIC
    if "الثانوي" in grade_name:
        if track == "science":
            return SUBJECTS_SEC_COMMON + SUBJECTS_SCI
        if track == "arts":
            return SUBJECTS_SEC_COMMON + SUBJECTS_ART
        return SUBJECTS_SEC_COMMON
    return []


@router.get("/subjects")
def subjects(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    g = _unit(db, u, unit_id, _scope_paths(db, u))
    gid = g.id if g.kind == "grade" else (g.parent_id or 0)
    rows = db.query(SchoolSubject).filter(SchoolSubject.institution_id == u.institution_id, SchoolSubject.unit_id == gid,
                                          SchoolSubject.status == "active").order_by(SchoolSubject.sort, SchoolSubject.id).all()
    return {"grade_id": gid, "rows": [{"id": s.id, "name": s.name, "track": s.track, "periods": s.periods, "max_score": s.max_score} for s in rows]}


@router.post("/subjects")
def subject_add(b: SubjectIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _inst(db, u)
    g = _grade(db, u, b.unit_id)
    if b.track not in ("", "science", "arts"):
        raise HTTPException(422, "مسار غير صالح")
    if db.query(SchoolSubject).filter(SchoolSubject.institution_id == u.institution_id, SchoolSubject.unit_id == g.id,
                                      SchoolSubject.name == b.name.strip(), SchoolSubject.track == b.track, SchoolSubject.status == "active").first():
        raise HTTPException(409, "المقرر موجود في هذا الصف")
    n = db.query(SchoolSubject).filter(SchoolSubject.unit_id == g.id).count()
    s = SchoolSubject(institution_id=u.institution_id, unit_id=g.id, name=b.name.strip(), track=b.track, periods=b.periods, max_score=b.max_score, sort=n)
    db.add(s)
    db.commit()
    _audit(db, u, "subject_add", s.id, b.name)
    return {"id": s.id}


@router.post("/subjects/seed")
def subjects_seed(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """يقترح قائمة مقررات للصف (قابلة للتعديل — ليست لائحة رسمية؛ تُطابَق مع منهج الوزارة قبل الاعتماد)."""
    _need(db, u, "school.manage")
    _inst(db, u)
    g = _grade(db, u, unit_id)
    tracks = ("science", "arts") if ("الثانوي" in g.name and not re.search(r"الأول\s+الثانوي", g.name)) else ("",)
    added = 0
    have = {(s.name, s.track) for s in db.query(SchoolSubject).filter(SchoolSubject.institution_id == u.institution_id, SchoolSubject.unit_id == g.id,
                                                                    SchoolSubject.status == "active")}
    for t in tracks:
        for nm in _suggest(g.name, t):
            if (nm, t) in have:
                continue
            db.add(SchoolSubject(institution_id=u.institution_id, unit_id=g.id, name=nm, track=t, periods=2, max_score=100, sort=added))
            have.add((nm, t))
            added += 1
    db.commit()
    _audit(db, u, "subjects_seed", g.id, str(added))
    return {"added": added}


@router.delete("/subjects/{sid}")
def subject_del(sid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    s = _subject(db, u, sid)
    _unit(db, u, s.unit_id, _scope_paths(db, u))
    if db.query(ResultEntry).filter(ResultEntry.subject_id == s.id).first():
        s.status = "archived"                              # لا حذف لمقرر له نتائج
    else:
        db.query(TeachingAssignment).filter(TeachingAssignment.subject_id == s.id).delete()
        db.query(TimetableSlot).filter(TimetableSlot.subject_id == s.id).delete()
        db.delete(s)
    db.commit()
    _audit(db, u, "subject_del", sid)
    return {"ok": True}


class AssignIn(BaseModel):
    subject_id: int
    unit_id: int
    teacher_id: int


@router.get("/assignments")
def assignments(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    sec = _unit(db, u, unit_id, _scope_paths(db, u))
    rows = db.query(TeachingAssignment).filter(TeachingAssignment.institution_id == u.institution_id, TeachingAssignment.unit_id == sec.id).all()
    names = {x.id: (x.name or x.username) for x in db.query(User).filter(User.id.in_([r.teacher_id for r in rows] or [0]))}
    sn = {x.id: x.name for x in db.query(SchoolSubject).filter(SchoolSubject.id.in_([r.subject_id for r in rows] or [0]))}
    return {"rows": [{"id": r.id, "subject_id": r.subject_id, "subject": sn.get(r.subject_id, ""), "teacher_id": r.teacher_id, "teacher": names.get(r.teacher_id, "")} for r in rows]}


@router.get("/teachers")
def teachers(u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    rows = db.query(User).filter(User.institution_id == u.institution_id, User.inst_role.in_(("teacher", "dept_head", "admin")),
                                 User.status.in_(("active", "invited"))).order_by(User.name).all()
    return {"rows": [{"id": x.id, "name": x.name or x.username, "role": x.inst_role} for x in rows]}


@router.post("/assignments")
def assign(b: AssignIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _inst(db, u)
    sec = _section(db, u, b.unit_id)
    s = _subject(db, u, b.subject_id)
    if s.unit_id != sec.parent_id:
        raise HTTPException(422, "المقرر لا يتبع صف هذه الشعبة")
    t = db.get(User, b.teacher_id)
    if not t or t.institution_id != u.institution_id or t.inst_role not in ("teacher", "dept_head", "admin"):
        raise HTTPException(404, "المعلم غير موجود")
    a = db.query(TeachingAssignment).filter(TeachingAssignment.subject_id == s.id, TeachingAssignment.unit_id == sec.id).first()
    if a:
        a.teacher_id = t.id
    else:
        db.add(TeachingAssignment(institution_id=u.institution_id, subject_id=s.id, unit_id=sec.id, teacher_id=t.id))
    if not db.query(UserUnit).filter(UserUnit.user_id == t.id, UserUnit.unit_id == sec.id).first():
        db.add(UserUnit(institution_id=u.institution_id, user_id=t.id, unit_id=sec.id, role="member"))   # الإسناد يمنح المعلم نطاق شعبته
    db.commit()
    _audit(db, u, "teach_assign", f"{s.id}/{sec.id}", str(t.id))
    return {"ok": True}


@router.delete("/assignments/{aid}")
def unassign(aid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    a = db.get(TeachingAssignment, aid)
    if not a or a.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    _unit(db, u, a.unit_id, _scope_paths(db, u))
    tid, uid_ = a.teacher_id, a.unit_id
    db.delete(a)
    db.flush()
    if not db.query(TeachingAssignment).filter(TeachingAssignment.teacher_id == tid, TeachingAssignment.unit_id == uid_).first():
        m = db.query(UserUnit).filter(UserUnit.user_id == tid, UserUnit.unit_id == uid_, UserUnit.role == "member").first()
        if m:
            db.delete(m)                                       # لا يبقى معلم في شعبة لم يعد يدرّس فيها
    db.commit()
    _audit(db, u, "teach_unassign", aid)
    return {"ok": True}


# ───────────────────────── 3) جدول الحصص
class SlotIn(BaseModel):
    unit_id: int
    day: int = Field(..., ge=0, le=6)
    period: int = Field(..., ge=1, le=10)
    subject_id: int | None = None
    teacher_id: int | None = None
    room: str = Field("", max_length=30)


@router.get("/timetable")
def timetable(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    i = _inst(db, u)
    sec = _unit(db, u, unit_id, _scope_paths(db, u))
    rows = db.query(TimetableSlot).filter(TimetableSlot.institution_id == u.institution_id, TimetableSlot.unit_id == sec.id).all()
    sn = {x.id: x.name for x in db.query(SchoolSubject).filter(SchoolSubject.id.in_([r.subject_id for r in rows if r.subject_id] or [0]))}
    tn = {x.id: (x.name or x.username) for x in db.query(User).filter(User.id.in_([r.teacher_id for r in rows if r.teacher_id] or [0]))}
    return {"days": [int(x) for x in (i.working_days or "0,1,2,3,4").split(",") if x != ""], "periods": i.periods_per_day or 6,
            "rows": [{"id": r.id, "day": r.day, "period": r.period, "subject_id": r.subject_id, "subject": sn.get(r.subject_id, ""),
                      "teacher_id": r.teacher_id, "teacher": tn.get(r.teacher_id, ""), "room": r.room} for r in rows]}


@router.put("/timetable")
def timetable_set(b: SlotIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    i = _inst(db, u)
    sec = _section(db, u, b.unit_id)
    if b.period > (i.periods_per_day or 6) or str(b.day) not in (i.working_days or "0,1,2,3,4").split(","):
        raise HTTPException(422, "اليوم أو الحصة خارج إعدادات المدرسة")
    tid = b.teacher_id
    if b.subject_id:
        s = _subject(db, u, b.subject_id)
        if s.unit_id != sec.parent_id:
            raise HTTPException(422, "المقرر لا يتبع صف هذه الشعبة")
        if not tid:
            a = db.query(TeachingAssignment).filter(TeachingAssignment.subject_id == s.id, TeachingAssignment.unit_id == sec.id).first()
            tid = a.teacher_id if a else None
    if tid:                                                  # تعارض: المعلم نفسه في شعبة أخرى بنفس اليوم والحصة
        c = db.query(TimetableSlot).filter(TimetableSlot.institution_id == u.institution_id, TimetableSlot.teacher_id == tid,
                                           TimetableSlot.day == b.day, TimetableSlot.period == b.period, TimetableSlot.unit_id != sec.id).first()
        if c:
            o = db.get(OrgUnit, c.unit_id)
            raise HTTPException(409, f"تعارض: المعلم مشغول في «{o.name if o else '—'}» بالحصة نفسها")
    if b.room.strip():
        c = db.query(TimetableSlot).filter(TimetableSlot.institution_id == u.institution_id, TimetableSlot.room == b.room.strip(),
                                           TimetableSlot.day == b.day, TimetableSlot.period == b.period, TimetableSlot.unit_id != sec.id).first()
        if c:
            raise HTTPException(409, "تعارض: القاعة مستخدمة في الحصة نفسها")
    r = db.query(TimetableSlot).filter(TimetableSlot.unit_id == sec.id, TimetableSlot.day == b.day, TimetableSlot.period == b.period).first()
    if not b.subject_id:
        if r:
            db.delete(r)
            db.commit()
        return {"ok": True}
    if r:
        r.subject_id, r.teacher_id, r.room = b.subject_id, tid, b.room.strip()
    else:
        db.add(TimetableSlot(institution_id=u.institution_id, unit_id=sec.id, day=b.day, period=b.period, subject_id=b.subject_id, teacher_id=tid, room=b.room.strip()))
    db.commit()
    _audit(db, u, "timetable_set", sec.id, f"{b.day}/{b.period}")
    return {"ok": True}


@router.get("/timetable/teacher")
def timetable_teacher(teacher_id: int | None = None, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """جدول معلم: لنفسي، أو لغيري بصلاحية school.manage."""
    tid = teacher_id or u.id
    if tid != u.id:
        _need(db, u, "school.manage")
    rows = db.query(TimetableSlot).filter(TimetableSlot.institution_id == u.institution_id, TimetableSlot.teacher_id == tid).all()
    un = {x.id: x.name for x in db.query(OrgUnit).filter(OrgUnit.id.in_([r.unit_id for r in rows] or [0]))}
    sn = {x.id: x.name for x in db.query(SchoolSubject).filter(SchoolSubject.id.in_([r.subject_id for r in rows if r.subject_id] or [0]))}
    return {"rows": [{"day": r.day, "period": r.period, "unit": un.get(r.unit_id, ""), "subject": sn.get(r.subject_id, ""), "room": r.room} for r in rows]}


# ───────────────────────── 4) النتائج والشهادات
class ResultRow(BaseModel):
    student_id: int
    work: float | None = None
    exam: float | None = None


class ResultsIn(BaseModel):
    unit_id: int
    subject_id: int
    term: str = "t1"
    rows: list[ResultRow] = Field(..., max_length=200)


def _year(db, u) -> str:
    i = db.get(Institution, u.institution_id)
    return (i.school_year or "") or f"{date.today().year}-{date.today().year + 1}"


def _may_enter(db, u, subj: SchoolSubject, sec: OrgUnit):
    """المدير/رئيس القسم يُدخلان لأي مقرر ضمن نطاقهما؛ المعلم فقط لمقرره المُسنَد في شعبته."""
    if _is_manager(u):
        return
    a = db.query(TeachingAssignment).filter(TeachingAssignment.subject_id == subj.id, TeachingAssignment.unit_id == sec.id).first()
    if not a or a.teacher_id != u.id:
        raise HTTPException(403, "ليس هذا المقرر مُسنداً إليك في هذه الشعبة")


@router.get("/results/sheet")
def sheet(unit_id: int, subject_id: int, term: str = "t1", u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "results.manage")
    _inst(db, u)
    if term not in TERMS:
        raise HTTPException(422, "فصل غير صالح")
    sec = _section(db, u, unit_id)
    s = _subject(db, u, subject_id)
    if s.unit_id != sec.parent_id:
        raise HTTPException(422, "المقرر لا يتبع صف هذه الشعبة")
    _may_enter(db, u, s, sec)
    year = _year(db, u)
    st = _section_students(db, u, sec)
    got = {r.student_id: r for r in db.query(ResultEntry).filter(ResultEntry.subject_id == s.id, ResultEntry.year == year, ResultEntry.term == term,
                                                                 ResultEntry.student_id.in_([x.id for x in st] or [0]))}
    return {"year": year, "max": s.max_score, "work_max": round(s.max_score * WORK_SHARE, 2), "exam_max": round(s.max_score * (1 - WORK_SHARE), 2),
            "rows": [{"student_id": x.id, "name": x.name or x.username, "work": getattr(got.get(x.id), "work", None), "exam": getattr(got.get(x.id), "exam", None)} for x in st]}


@router.put("/results")
def sheet_save(b: ResultsIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "results.manage")
    _inst(db, u)
    if b.term not in TERMS:
        raise HTTPException(422, "فصل غير صالح")
    sec = _section(db, u, b.unit_id)
    s = _subject(db, u, b.subject_id)
    if s.unit_id != sec.parent_id:
        raise HTTPException(422, "المقرر لا يتبع صف هذه الشعبة")
    _may_enter(db, u, s, sec)
    year = _year(db, u)
    ok = {x.id for x in _section_students(db, u, sec)}
    wmax, emax = s.max_score * WORK_SHARE, s.max_score * (1 - WORK_SHARE)
    n = 0
    for r in b.rows:
        if r.student_id not in ok:
            raise HTTPException(422, "طالب ليس في هذه الشعبة")
        w, e = _n(r.work, 0, wmax, "أعمال الفصل"), _n(r.exam, 0, emax, "الامتحان")
        row = db.query(ResultEntry).filter(ResultEntry.student_id == r.student_id, ResultEntry.subject_id == s.id, ResultEntry.year == year,
                                           ResultEntry.term == b.term).first()
        if row:
            row.work, row.exam, row.by, row.at, row.unit_id = w, e, u.id, now(), sec.id
        else:
            db.add(ResultEntry(institution_id=u.institution_id, student_id=r.student_id, subject_id=s.id, unit_id=sec.id, year=year, term=b.term, work=w, exam=e, by=u.id))
        n += 1
    db.commit()
    _audit(db, u, "results_save", f"{s.id}/{sec.id}/{b.term}", str(n))
    return {"saved": n}


def _calc(db, inst: Institution, sec: OrgUnit, students: list[User], year: str) -> dict:
    """يحسب نتيجة كل طالب: لكل مقرر مجموع كل فصل، والمعدل السنوي، ثم النجاح/الدور الثاني/الرسوب."""
    subs = db.query(SchoolSubject).filter(SchoolSubject.institution_id == inst.id, SchoolSubject.unit_id == sec.parent_id, SchoolSubject.status == "active").order_by(SchoolSubject.sort, SchoolSubject.id).all()
    ids = [x.id for x in students] or [0]
    ents = db.query(ResultEntry).filter(ResultEntry.year == year, ResultEntry.student_id.in_(ids), ResultEntry.subject_id.in_([x.id for x in subs] or [0])).all()
    by: dict = {}
    for e in ents:
        by.setdefault((e.student_id, e.subject_id), {})[e.term] = e
    pm = (inst.pass_mark or 50) / 100
    g = db.get(OrgUnit, sec.parent_id)
    norepeat = bool(g and NO_REPEAT.search(g.name or ""))
    out = []
    for st in students:
        cols, tot, mx, failed, missing = [], 0.0, 0.0, 0, 0
        for s in subs:
            ts = by.get((st.id, s.id), {})
            vals = {}
            for t in TERMS:
                e = ts.get(t)
                vals[t] = None if (not e or (e.work is None and e.exam is None)) else round((e.work or 0) + (e.exam or 0), 2)
            have = [v for v in vals.values() if v is not None]
            ann = round(sum(have) / len(have), 2) if have else None
            if ann is None:
                missing += 1
            else:
                tot += ann
                mx += s.max_score
                if ann < s.max_score * pm:
                    failed += 1
            cols.append({"subject_id": s.id, "subject": s.name, "max": s.max_score, "t1": vals["t1"], "t2": vals["t2"], "annual": ann})
        pct = round(tot / mx * 100, 2) if mx else None
        if missing or pct is None:
            res = "incomplete"
        elif failed == 0:
            res = "pass"
        elif norepeat:
            res = "pass_auto"
        elif failed <= MAX_SECOND_ROUND:
            res = "second_round"
        else:
            res = "fail"
        out.append({"student_id": st.id, "name": st.name or st.username, "subjects": cols, "total": round(tot, 2), "max": mx, "percent": pct, "failed": failed,
                    "missing": missing, "result": res})
    ranked = sorted([o for o in out if o["percent"] is not None], key=lambda o: -o["percent"])
    for k, o in enumerate(ranked, 1):
        o["rank"] = k
    return {"year": year, "pass_mark": inst.pass_mark or 50, "norepeat": norepeat, "subjects": [{"id": s.id, "name": s.name, "max": s.max_score} for s in subs], "students": out}


@router.get("/results/summary")
def summary(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """كشف نتائج الشعبة (يُطبع للشعبة): للمدير/رئيس القسم أو معلم يملك إسناداً فيها."""
    _need(db, u, "results.manage")
    i = _inst(db, u)
    sec = _section(db, u, unit_id)
    if not _is_manager(u) and not db.query(TeachingAssignment).filter(TeachingAssignment.unit_id == sec.id, TeachingAssignment.teacher_id == u.id).first():
        raise HTTPException(403, "لا تملك صلاحية على هذه الشعبة")
    r = _calc(db, i, sec, _section_students(db, u, sec), _year(db, u))
    r["unit"] = sec.name
    r["school"] = i.display_name or i.name
    return r


@router.get("/report-card/{student_id}")
def report_card(student_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """شهادة طالب. للإدارة (بنطاقها) أو للطالب نفسه أو ولي أمره المربوط."""
    i = _inst(db, u)
    if u.inst_role in ("student", "guardian") and not i.results_published:
        raise HTTPException(403, "النتائج لم تُعتمد بعد من إدارة المدرسة")
    if u.inst_role == "student":
        if u.id != student_id:
            raise HTTPException(403, "ممنوع")
        st = u
    elif u.inst_role == "guardian":
        if not db.query(Guardianship).filter(Guardianship.guardian_id == u.id, Guardianship.student_id == student_id).first():
            raise HTTPException(403, "ممنوع")
        st = db.get(User, student_id)
    else:
        _need(db, u, "results.manage")
        if not _is_manager(u):
            raise HTTPException(403, "للإدارة فقط")
        st = _student(db, u, student_id)
    if not st or st.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    m = db.query(UserUnit).filter(UserUnit.user_id == st.id, UserUnit.institution_id == u.institution_id).all()
    sec = next((x for x in (db.get(OrgUnit, y.unit_id) for y in m) if x and x.kind == "section"), None)
    if not sec:
        raise HTTPException(404, "الطالب غير مسجّل في شعبة")
    r = _calc(db, i, sec, [st], _year(db, u))
    pr = db.query(StudentProfile).filter(StudentProfile.student_id == st.id).first()
    grade = db.get(OrgUnit, sec.parent_id)
    allr = _calc(db, i, sec, _section_students(db, u, sec), r["year"]) if u.inst_role != "student" and u.inst_role != "guardian" else None
    d = r["students"][0]
    if allr:
        d["rank"] = next((x.get("rank") for x in allr["students"] if x["student_id"] == st.id), None)
    else:
        d.pop("rank", None)                                # الطالب/ولي الأمر لا يرون ترتيب الآخرين
    d["reg_no"] = pr.reg_no if pr else ""
    return {"school": i.display_name or i.name, "school_code": i.school_code, "governorate": i.governorate, "district": i.district, "grade": grade.name if grade else "",
            "section": sec.name, "year": r["year"], "pass_mark": r["pass_mark"], "result": d}


class PubIn(BaseModel):
    published: bool


@router.put("/results/publish")
def results_publish(b: PubIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """اعتماد النتائج: قبل الاعتماد لا يرى الطالب ولا ولي الأمر أي شهادة."""
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "لمدير المدرسة فقط")
    i = _inst(db, u)
    i.results_published = int(b.published)
    db.commit()
    _audit(db, u, "results_publish", i.id, str(int(b.published)))
    return {"published": bool(i.results_published)}


# ───────────────────────── 5) ملف الطالب وأولياء الأمور
class ProfileStudentIn(BaseModel):
    reg_no: str = Field("", max_length=30)
    birth_date: str = Field("", max_length=10)
    birth_place: str = Field("", max_length=80)
    nationality: str = Field("", max_length=40)
    address: str = Field("", max_length=200)
    guardian_name: str = Field("", max_length=100)
    guardian_phone: str = Field("", max_length=30)
    prev_school: str = Field("", max_length=120)
    enrolled_on: str = Field("", max_length=10)
    health_note: str = Field("", max_length=300)
    special_need: bool = False
    displaced: bool = False


def _pdict(p: StudentProfile | None) -> dict:
    keys = ("reg_no", "birth_date", "birth_place", "nationality", "address", "guardian_name", "guardian_phone", "prev_school", "enrolled_on", "health_note", "status", "status_on", "status_note")
    d = {k: (getattr(p, k) if p else "") or "" for k in keys}
    d["status"] = d["status"] or "active"
    d["special_need"] = bool(p and p.special_need)
    d["displaced"] = bool(p and p.displaced)
    return d


@router.get("/students")
def students_list(unit_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    sec = _section(db, u, unit_id)
    st = _section_students(db, u, sec)
    pr = {p.student_id: p for p in db.query(StudentProfile).filter(StudentProfile.student_id.in_([x.id for x in st] or [0]))}
    return {"rows": [{"id": x.id, "name": x.name or x.username, "reg_no": getattr(pr.get(x.id), "reg_no", "") or "", "status": getattr(pr.get(x.id), "status", "active") or "active"} for x in st]}


@router.get("/student/{sid}")
def student_get(sid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    x = _student(db, u, sid)
    p = db.query(StudentProfile).filter(StudentProfile.student_id == sid).first()
    gs = db.query(Guardianship).filter(Guardianship.student_id == sid).all()
    gn = {y.id: (y.name or y.username) for y in db.query(User).filter(User.id.in_([g.guardian_id for g in gs] or [0]))}
    return {"id": x.id, "name": x.name or x.username, "profile": _pdict(p), "statuses": STATUSES,
            "guardians": [{"id": g.id, "user_id": g.guardian_id, "name": gn.get(g.guardian_id, ""), "relation": g.relation} for g in gs]}


@router.put("/student/{sid}")
def student_save(sid: int, b: ProfileStudentIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _student(db, u, sid)
    for k in ("birth_date", "enrolled_on"):
        v = getattr(b, k)
        if v:
            _day(v)
    p = db.query(StudentProfile).filter(StudentProfile.student_id == sid).first()
    if not p:
        p = StudentProfile(institution_id=u.institution_id, student_id=sid)
        db.add(p)
    for k in ("reg_no", "birth_date", "birth_place", "nationality", "address", "guardian_name", "guardian_phone", "prev_school", "enrolled_on", "health_note"):
        setattr(p, k, getattr(b, k).strip())
    p.special_need, p.displaced, p.updated_at = int(b.special_need), int(b.displaced), now()
    db.commit()
    _audit(db, u, "student_profile", sid)
    return {"ok": True}


class StatusIn(BaseModel):
    status: str
    on: str = ""
    note: str = Field("", max_length=200)


@router.post("/student/{sid}/status")
def student_status(sid: int, b: StatusIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """نقل/انسحاب/تخرّج: لا حذف للطالب؛ يُحفظ التاريخ والسبب، وتُوقَف الحسابات عند الانسحاب/النقل."""
    _need(db, u, "school.manage")
    x = _student(db, u, sid)
    if b.status not in STATUSES:
        raise HTTPException(422, "حالة غير صالحة")
    p = db.query(StudentProfile).filter(StudentProfile.student_id == sid).first()
    if not p:
        p = StudentProfile(institution_id=u.institution_id, student_id=sid)
        db.add(p)
    p.status, p.status_on, p.status_note, p.updated_at = b.status, _day(b.on), b.note.strip(), now()
    if b.status in ("transferred", "withdrawn"):
        x.status = "suspended"
    elif b.status == "active" and x.status == "suspended":
        x.status = "active"
    db.commit()
    _audit(db, u, "student_status", sid, b.status)
    return {"ok": True}


class GuardianIn(BaseModel):
    student_id: int
    guardian_id: int
    relation: str = Field("father", max_length=20)


@router.get("/guardians/candidates")
def guardian_candidates(u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    rows = db.query(User).filter(User.institution_id == u.institution_id, User.inst_role == "guardian").order_by(User.name).limit(500).all()
    return {"rows": [{"id": x.id, "name": x.name or x.username} for x in rows]}


@router.post("/guardians")
def guardian_link(b: GuardianIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _student(db, u, b.student_id)
    g = db.get(User, b.guardian_id)
    if not g or g.institution_id != u.institution_id or g.inst_role != "guardian":
        raise HTTPException(404, "ولي الأمر غير موجود")
    if not db.query(Guardianship).filter(Guardianship.guardian_id == g.id, Guardianship.student_id == b.student_id).first():
        db.add(Guardianship(institution_id=u.institution_id, guardian_id=g.id, student_id=b.student_id, relation=b.relation.strip() or "father"))
        db.commit()
        _audit(db, u, "guardian_link", b.student_id, str(g.id))
    return {"ok": True}


@router.delete("/guardians/{gid}")
def guardian_unlink(gid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    g = db.get(Guardianship, gid)
    if not g or g.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    _student(db, u, g.student_id)
    db.delete(g)
    db.commit()
    _audit(db, u, "guardian_unlink", gid)
    return {"ok": True}


@router.get("/guardian/children")
def my_children(u: User = Depends(org_user), db: Session = Depends(get_db)):
    """بوابة ولي الأمر: أبناؤه فقط (لا يرى أي طالب آخر)."""
    if u.inst_role != "guardian":
        raise HTTPException(403, "لأولياء الأمور فقط")
    gs = db.query(Guardianship).filter(Guardianship.guardian_id == u.id).all()
    ch = {x.id: x for x in db.query(User).filter(User.id.in_([g.student_id for g in gs] or [0]), User.institution_id == u.institution_id)}
    return {"rows": [{"id": g.student_id, "name": (ch[g.student_id].name or ch[g.student_id].username), "relation": g.relation} for g in gs if g.student_id in ch]}


@router.get("/guardian/child/{sid}")
def child_view(sid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    from .database import InstAttendance
    if u.inst_role != "guardian" or not db.query(Guardianship).filter(Guardianship.guardian_id == u.id, Guardianship.student_id == sid).first():
        raise HTTPException(403, "ممنوع")
    att = db.query(InstAttendance).filter(InstAttendance.institution_id == u.institution_id, InstAttendance.student_id == sid).order_by(InstAttendance.id.desc()).limit(60).all()
    cnt: dict = {}
    for a in att:
        cnt[a.status] = cnt.get(a.status, 0) + 1
    beh = db.query(BehaviorRecord).filter(BehaviorRecord.student_id == sid, BehaviorRecord.kind != "note").order_by(BehaviorRecord.id.desc()).limit(30).all()
    return {"attendance": cnt, "behavior": [{"date": b.on_date, "kind": b.kind, "title": b.title} for b in beh]}


# ───────────────────────── 6) السلوك
class BehaviorIn(BaseModel):
    student_id: int
    kind: str = "note"
    title: str = Field(..., min_length=1, max_length=120)
    action: str = Field("", max_length=160)
    on_date: str = ""


@router.get("/behavior")
def behavior(student_id: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _student(db, u, student_id)
    rows = db.query(BehaviorRecord).filter(BehaviorRecord.student_id == student_id).order_by(BehaviorRecord.id.desc()).limit(200).all()
    return {"rows": [{"id": r.id, "date": r.on_date, "kind": r.kind, "title": r.title, "action": r.action} for r in rows]}


@router.post("/behavior")
def behavior_add(b: BehaviorIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _student(db, u, b.student_id)
    if b.kind not in ("positive", "violation", "note"):
        raise HTTPException(422, "نوع غير صالح")
    db.add(BehaviorRecord(institution_id=u.institution_id, student_id=b.student_id, on_date=_day(b.on_date), kind=b.kind, title=b.title.strip(), action=b.action.strip(), by=u.id))
    db.commit()
    _audit(db, u, "behavior_add", b.student_id, b.kind)
    return {"ok": True}


@router.delete("/behavior/{rid}")
def behavior_del(rid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    r = db.get(BehaviorRecord, rid)
    if not r or r.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    _student(db, u, r.student_id)
    db.delete(r)
    db.commit()
    _audit(db, u, "behavior_del", rid)
    return {"ok": True}


# ───────────────────────── 7) الكادر ودوامه
class StaffIn(BaseModel):
    qualification: str = Field("", max_length=80)
    specialization: str = Field("", max_length=80)
    category: str = "permanent"
    job: str = Field("", max_length=60)
    weekly_load: int = Field(0, ge=0, le=60)


def _staff_guard(u):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "لمدير المدرسة فقط")


@router.get("/staff")
def staff(u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _staff_guard(u)
    us = db.query(User).filter(User.institution_id == u.institution_id, User.inst_role.in_(("teacher", "staff", "dept_head", "admin")),
                               User.status.in_(("active", "invited"))).order_by(User.name).limit(1000).all()
    rec = {r.user_id: r for r in db.query(StaffRecord).filter(StaffRecord.user_id.in_([x.id for x in us] or [0]))}
    load = {}
    for t in db.query(TimetableSlot).filter(TimetableSlot.institution_id == u.institution_id, TimetableSlot.teacher_id.isnot(None)):
        load[t.teacher_id] = load.get(t.teacher_id, 0) + 1
    return {"rows": [{"id": x.id, "name": x.name or x.username, "role": x.inst_role, "qualification": getattr(rec.get(x.id), "qualification", "") or "",
                      "specialization": getattr(rec.get(x.id), "specialization", "") or "", "category": getattr(rec.get(x.id), "category", "permanent") or "permanent",
                      "job": getattr(rec.get(x.id), "job", "") or "", "load": load.get(x.id, 0)} for x in us]}


@router.put("/staff/{uid}")
def staff_save(uid: int, b: StaffIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _staff_guard(u)
    x = db.get(User, uid)
    if not x or x.institution_id != u.institution_id or x.inst_role in ("student", "guardian"):
        raise HTTPException(404, "غير موجود")
    if b.category not in ("permanent", "contract", "volunteer"):
        raise HTTPException(422, "فئة غير صالحة")
    r = db.query(StaffRecord).filter(StaffRecord.user_id == uid).first()
    if not r:
        r = StaffRecord(institution_id=u.institution_id, user_id=uid)
        db.add(r)
    r.qualification, r.specialization, r.category, r.job, r.weekly_load = b.qualification.strip(), b.specialization.strip(), b.category, b.job.strip(), b.weekly_load
    db.commit()
    _audit(db, u, "staff_save", uid)
    return {"ok": True}


class StaffAttIn(BaseModel):
    day: str = ""
    rows: list[dict] = Field(..., max_length=500)


@router.get("/staff-attendance")
def staff_att(day: str = "", u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _staff_guard(u)
    d = _day(day)
    us = db.query(User).filter(User.institution_id == u.institution_id, User.inst_role.in_(("teacher", "staff", "dept_head", "admin")),
                               User.status.in_(("active", "invited"))).order_by(User.name).limit(1000).all()
    got = {a.user_id: a.status for a in db.query(StaffAttendance).filter(StaffAttendance.day == d, StaffAttendance.institution_id == u.institution_id)}
    return {"day": d, "rows": [{"id": x.id, "name": x.name or x.username, "status": got.get(x.id, "")} for x in us]}


@router.put("/staff-attendance")
def staff_att_save(b: StaffAttIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "school.manage")
    _staff_guard(u)
    d = _day(b.day)
    ok = {x.id for x in db.query(User.id).filter(User.institution_id == u.institution_id, User.inst_role.notin_(("student", "guardian")))}
    n = 0
    for r in b.rows:
        uid, st = r.get("id"), r.get("status")
        if uid not in ok or st not in ("present", "absent", "late", "excused"):
            continue
        a = db.query(StaffAttendance).filter(StaffAttendance.user_id == uid, StaffAttendance.day == d).first()
        if a:
            a.status, a.by = st, u.id
        else:
            db.add(StaffAttendance(institution_id=u.institution_id, user_id=uid, day=d, status=st, by=u.id))
        n += 1
    db.commit()
    _audit(db, u, "staff_att", d, str(n))
    return {"saved": n}
