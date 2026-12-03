"""بوابة المؤسسة (المرحلة 2): الهيكل العام (وحدات)، المستخدمون والأدوار، تفويض الصلاحيات للأسفل، وسجل التدقيق.

العزل (طبقات متراكبة):
  1) TenantSession: كل استعلام مقيّد بـ owner_id (مستأجر المؤسسة = حساب مالكها).
  2) حارس الكتابة before_flush: يمنع حفظ أي سجل لمستأجر آخر.
  3) هذه الوحدة تفحص institution_id صراحةً في كل استعلام وكل وصول لسجل بالمعرّف (لا تعتمد على 1 فقط).
  4) النطاق: مدير القسم يرى ويدير وحدات قسمه وأبنائها فقط؛ ولا يتعامل إلا مع من رتبتهم أدنى من رتبته داخل نطاقه.
الصلاحية الممنوحة تُفوَّض لمن هم أدنى رتبةً وداخل نطاق المانح، ولا يمنح أحد ما لا يملكه."""
from __future__ import annotations

import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import config as C
from .core import current, get_db, log, lt, rate, taken_msg, username_taken
from .database import Event, Institution, OrgGrant, OrgUnit, User, UserUnit, now
from .institutions import MAIL_RE, USER_RE, _invite
from .security import hash_pw

router = APIRouter(prefix="/api/org")

RANK = {"owner": 100, "admin": 80, "dept_head": 60, "staff": 40, "teacher": 30, "student": 10, "guardian": 5}
ROLE_AR = {"owner": "مالك المؤسسة", "admin": "مدير المؤسسة", "dept_head": "مدير قسم/وحدة", "staff": "موظف إداري", "teacher": "معلم/مدرّس",
           "student": "طالب", "guardian": "ولي أمر"}
CREATABLE = ("admin", "dept_head", "staff", "teacher", "student", "guardian")              # المالك يُنشأ بالاعتماد فقط
PERMS = {"users.manage": "إدارة المستخدمين", "units.manage": "إدارة الهيكل", "grants.delegate": "تفويض الصلاحيات",
         "backup.create": "إنشاء نسخة احتياطية", "backup.restore": "استعادة نسخة احتياطية", "reports.export": "تصدير التقارير",
         "students.manage": "إدارة الطلاب", "content.manage": "إدارة المحتوى", "exams.manage": "إدارة الاختبارات", "attendance.manage": "إدارة الحضور",
         "admissions.manage": "مراجعة طلبات القبول", "quran.log": "تسجيل الحفظ والمراجعة",
         "school.manage": "إدارة شؤون المدرسة (مقررات، جدول، ملفات، سلوك، كادر)", "results.manage": "إدخال النتائج والدرجات الرسمية"}
ROLE_PERMS = {
    "owner": set(PERMS),
    "admin": {"users.manage", "units.manage", "grants.delegate", "backup.create", "reports.export", "students.manage", "content.manage", "exams.manage", "attendance.manage", "admissions.manage", "quran.log", "school.manage", "results.manage"},
    "dept_head": {"users.manage", "grants.delegate", "reports.export", "students.manage", "content.manage", "exams.manage", "attendance.manage", "admissions.manage", "quran.log", "results.manage"},
    "staff": {"admissions.manage"}, "teacher": {"content.manage", "exams.manage", "attendance.manage", "quran.log", "results.manage"}, "student": set(), "guardian": set(),
}
# تسلسل الوحدات المسموح لكل نوع مؤسسة: {نوع الأب أو None للجذر: [الأنواع المسموحة للابن]}
KIND_AR = {"stage": "مرحلة", "grade": "صف", "section": "شعبة", "faculty": "كلية", "department": "قسم", "specialization": "تخصص", "level": "مستوى",
           "program": "برنامج", "cohort": "دفعة", "group": "مجموعة", "halaqa": "حلقة", "track": "مسار", "practical": "قسم عملي"}
TREE = {
    "school": {None: ["stage"], "stage": ["grade"], "grade": ["section", "practical"]},
    "university": {None: ["faculty"], "faculty": ["department"], "department": ["specialization"], "specialization": ["level"], "level": ["group", "practical"]},
    "college": {None: ["department"], "department": ["specialization"], "specialization": ["level"], "level": ["group", "practical"]},
    "institute": {None: ["program"], "program": ["cohort"], "cohort": ["group", "practical"]},
    "quran": {None: ["track"], "track": ["halaqa"]},
}


# ───────── الهوية والنطاق
def org_user(u: User = Depends(current)) -> User:
    if not u.institution_id or u.inst_role not in RANK:
        raise HTTPException(403, "هذه البوابة لمستخدمي المؤسسات فقط")
    return u


def _inst(db, u: User) -> Institution:
    i = db.get(Institution, u.institution_id)
    if not i:
        raise HTTPException(403, "المؤسسة غير موجودة")
    return i


def _member_paths(db, u: User) -> list[str] | None:
    """نطاق العضوية: None = كل المؤسسة (مالك/مدير). وإلا مسارات الوحدات التي ينتمي إليها (ونطاقها يشمل أبناءها)."""
    if u.inst_role in ("owner", "admin"):
        return None
    ids = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == u.id)]
    if not ids:
        return []
    return [x.path for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.id.in_(ids), OrgUnit.status == "active")]


def _grants(db, u: User, perm: str | None = None):
    q = db.query(OrgGrant).filter(OrgGrant.institution_id == u.institution_id, OrgGrant.user_id == u.id)
    if perm:
        q = q.filter(OrgGrant.perm == perm)
    return [g for g in q if not g.expires_at or g.expires_at > now()]


def _perm_paths(db, u: User, perm: str) -> list[str] | None:
    """نطاق **هذه الصلاحية تحديداً**: None = كل المؤسسة. صلاحية الدور تسري على وحدات العضوية، وصلاحية مفوَّضة على وحدة تسري على تلك الوحدة
    وأبنائها فقط (لا تتسرب إلى بقية وحدات المستخدم)، وتفويض على مستوى المؤسسة (unit_id فارغ، يمنحه المالك/المدير) يسري على الكل."""
    if u.inst_role in ("owner", "admin"):
        return None
    paths = list(_member_paths(db, u) or []) if perm in ROLE_PERMS.get(u.inst_role, ()) else []
    for g in _grants(db, u, perm):
        if g.unit_id is None:
            return None
        x = db.get(OrgUnit, g.unit_id)
        if x and x.institution_id == u.institution_id and x.status == "active":
            paths.append(x.path)
    return paths


def _scope_paths(db, u: User) -> list[str] | None:
    """نطاق الطلب الحالي: بعد استدعاء _need(perm) يكون نطاق تلك الصلاحية؛ وبدونه نطاق العضوية (قراءة)."""
    ps = u.__dict__.get("_pscope", "unset")
    return _member_paths(db, u) if ps == "unset" else ps


def _in_scope(paths: list[str] | None, unit: OrgUnit | None) -> bool:
    if paths is None:
        return True
    return unit is not None and any(unit.path.startswith(p) for p in paths)


def _my_perms(db, u: User) -> set[str]:
    p = set(ROLE_PERMS.get(u.inst_role, ()))
    for g in db.query(OrgGrant).filter(OrgGrant.institution_id == u.institution_id, OrgGrant.user_id == u.id):
        if not g.expires_at or g.expires_at > now():
            p.add(g.perm)
    return p


def _need(db, u: User, perm: str):
    if perm not in _my_perms(db, u):
        log(db, "permission_denied", "warn", u, target=perm, detail="org", owner=u.owner_id)
        db.commit()
        raise HTTPException(403, "لا تملك صلاحية هذا الإجراء")
    u.__dict__["_pscope"] = _perm_paths(db, u, perm)                 # كل فحوص النطاق التالية في هذا الطلب تخص هذه الصلاحية


def _unit(db, u: User, uid: int, paths) -> OrgUnit:
    x = db.get(OrgUnit, uid)
    if not x or x.institution_id != u.institution_id or not _in_scope(paths, x):
        raise HTTPException(404, "الوحدة غير موجودة")                        # لا نكشف وجود وحدة خارج النطاق
    return x


def _target(db, u: User, uid: int, paths) -> User:
    t = db.get(User, uid)
    if not t or t.institution_id != u.institution_id or t.inst_role not in RANK:
        raise HTTPException(404, "المستخدم غير موجود")
    if paths is not None:
        mine = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == t.id)]
        units = db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.id.in_(mine or [0])).all()
        if not any(_in_scope(paths, x) for x in units):
            raise HTTPException(404, "المستخدم غير موجود")
    return t


def _below(u: User, role: str):
    if RANK.get(role, 0) >= RANK[u.inst_role]:
        raise HTTPException(403, "لا يمكنك التعامل مع دور مساوٍ لرتبتك أو أعلى منها")


def _audit(db, u, kind, target="", detail="", request=None):
    log(db, kind, "info", u, target=target, detail=detail, request=request, owner=u.owner_id)


# ───────── معلومات
@router.get("/me")
def me(u: User = Depends(org_user), db: Session = Depends(get_db)):
    i = _inst(db, u)
    paths = _member_paths(db, u)
    from .branding import get_brand
    return {"institution": {"id": i.id, "name": i.name, "type": i.type, "country": i.country, "brand": get_brand(i)}, "role": u.inst_role, "role_label": ROLE_AR[u.inst_role],
            "perms": sorted(_my_perms(db, u)), "all_perms": PERMS, "roles": {k: ROLE_AR[k] for k in CREATABLE if RANK[k] < RANK[u.inst_role]},
            "kinds": KIND_AR, "whole": paths is None, "legacy_tools": u.inst_role in ("owner", "admin")}


# ───────── الهيكل
class UnitIn(BaseModel):
    kind: str
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(default="", max_length=30)
    parent_id: int | None = None
    head_user_id: int | None = None


class UnitEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=30)
    head_user_id: int | None = None
    status: str | None = None


def _udict(x: OrgUnit, heads: dict, counts: dict):
    return {"id": x.id, "kind": x.kind, "kind_label": KIND_AR.get(x.kind, x.kind), "name": x.name, "code": x.code, "parent_id": x.parent_id,
            "head": heads.get(x.head_user_id, ""), "head_user_id": x.head_user_id, "status": x.status, "members": counts.get(x.id, 0), "path": x.path}


@router.get("/units")
def units(status: str = "active", u: User = Depends(org_user), db: Session = Depends(get_db)):
    paths = _member_paths(db, u)
    if paths is not None:                                      # للعرض: وحدات العضوية + الوحدات المفوَّضة له
        for g in _grants(db, u):
            if g.unit_id is None:
                paths = None
                break
            x = db.get(OrgUnit, g.unit_id)
            if x and x.status == "active":
                paths.append(x.path)
    q = db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id)
    if status in ("active", "archived"):
        q = q.filter(OrgUnit.status == status)
    rows = [x for x in q.order_by(OrgUnit.path).limit(5000).all() if _in_scope(paths, x)]
    hid = {x.head_user_id for x in rows if x.head_user_id}
    heads = {h.id: (h.name or h.username) for h in db.query(User).filter(User.institution_id == u.institution_id, User.id.in_(hid or [0]))}
    counts: dict = {}
    from sqlalchemy import func
    for uid, n in db.query(UserUnit.unit_id, func.count(UserUnit.id)).filter(UserUnit.institution_id == u.institution_id,
                                                                            UserUnit.unit_id.in_([x.id for x in rows] or [0])).group_by(UserUnit.unit_id).all():
        counts[uid] = n
    return {"rows": [_udict(x, heads, counts) for x in rows]}


@router.post("/units")
def unit_create(b: UnitIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    paths = _scope_paths(db, u)
    parent = _unit(db, u, b.parent_id, paths) if b.parent_id else None
    if parent is None and paths is not None:
        raise HTTPException(403, "الوحدات الجذرية للمالك والمدير فقط")
    from .billing import check_limit
    check_limit(db, u, "units", 1)
    allowed = TREE.get(inst.type, {}).get(parent.kind if parent else None, [])
    if b.kind not in allowed:
        raise HTTPException(422, "نوع الوحدة غير مسموح هنا. المسموح: " + ("، ".join(KIND_AR[k] for k in allowed) or "لا شيء"))
    if db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.parent_id == (parent.id if parent else None),
                                OrgUnit.name == b.name.strip(), OrgUnit.status == "active").first():
        raise HTTPException(409, "يوجد عنصر بالاسم نفسه في هذا المستوى")
    x = OrgUnit(institution_id=u.institution_id, kind=b.kind, name=b.name.strip(), code=b.code.strip(), parent_id=parent.id if parent else None, created_by=u.id)
    db.add(x)
    db.flush()
    x.path = (parent.path if parent else "/") + f"{x.id}/"
    if b.head_user_id:
        _set_head(db, u, x, b.head_user_id)
    db.commit()
    _audit(db, u, "org_unit", x.name, f"إنشاء {KIND_AR[x.kind]}", request)
    db.commit()
    return {"id": x.id}


def _set_head(db, u: User, x: OrgUnit, uid: int):
    h = db.get(User, uid)
    if not h or h.institution_id != u.institution_id or h.inst_role not in ("dept_head", "admin", "owner"):
        raise HTTPException(422, "مدير الوحدة يجب أن يكون «مدير قسم/وحدة» داخل المؤسسة")
    x.head_user_id = h.id
    db.flush()                                                 # الجلسة بلا autoflush: أرسل العضويات المعلّقة قبل الفحص كي لا تتكرر
    if not db.query(UserUnit).filter_by(user_id=h.id, unit_id=x.id).first():
        db.add(UserUnit(institution_id=u.institution_id, user_id=h.id, unit_id=x.id, role="head"))
    else:
        db.query(UserUnit).filter_by(user_id=h.id, unit_id=x.id).update({"role": "head"})


@router.put("/units/{uid}")
def unit_edit(uid: int, b: UnitEdit, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "units.manage")
    x = _unit(db, u, uid, _scope_paths(db, u))
    if b.name:
        x.name = b.name.strip()
    if b.code is not None:
        x.code = b.code.strip()
    if b.status in ("active", "archived"):
        x.status = b.status                                   # أرشفة لا حذف: السجلات التاريخية تبقى
    if b.head_user_id:
        if u.inst_role not in ("owner", "admin"):
            raise HTTPException(403, "تعيين مدير الوحدة للمالك والمدير")
        _set_head(db, u, x, b.head_user_id)
    x.updated_at = now()
    db.commit()
    _audit(db, u, "org_unit", x.name, "تعديل", request)
    db.commit()
    return {"ok": True}


class MoveIn(BaseModel):
    parent_id: int | None = None


@router.put("/units/{uid}/move")
def unit_move(uid: int, b: MoveIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """نقل وحدة (بكل فروعها وأعضائها) إلى أب آخر مسموح بنوعه، مع تحديث المسارات. لا يُنقل تحت نفسه."""
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    paths = _scope_paths(db, u)
    x = _unit(db, u, uid, paths)
    parent = _unit(db, u, b.parent_id, paths) if b.parent_id else None
    if parent is None and paths is not None:
        raise HTTPException(403, "النقل إلى المستوى الرئيسي للمالك والمدير فقط")
    if parent and (parent.id == x.id or parent.path.startswith(x.path)):
        raise HTTPException(422, "لا يمكن نقل الوحدة تحت نفسها أو تحت أحد فروعها")
    if (x.parent_id or None) == (parent.id if parent else None):
        raise HTTPException(422, "الوحدة في هذا المكان أصلاً")
    allowed = TREE.get(inst.type, {}).get(parent.kind if parent else None, [])
    if x.kind not in allowed:
        raise HTTPException(422, f"لا يصح وضع «{KIND_AR.get(x.kind, x.kind)}» تحت «{KIND_AR.get(parent.kind, parent.kind) if parent else 'المستوى الرئيسي'}». المسموح هناك: "
                            + ("، ".join(KIND_AR[k] for k in allowed) or "لا شيء"))
    if db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.parent_id == (parent.id if parent else None),
                                OrgUnit.name == x.name, OrgUnit.status == "active", OrgUnit.id != x.id).first():
        raise HTTPException(409, "يوجد عنصر بالاسم نفسه في الوجهة؛ غيّر الاسم أولاً")
    old = x.path
    new = (parent.path if parent else "/") + f"{x.id}/"
    sub = db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.path.like(old + "%")).all()
    for y in sub:
        y.path = new + y.path[len(old):]
    x.parent_id, x.updated_at = parent.id if parent else None, now()
    db.commit()
    _audit(db, u, "org_unit", x.name, f"نقل وحدة ({len(sub)} عنصراً بفروعها)", request)
    db.commit()
    return {"ok": True, "moved": len(sub)}


class TransferIn(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=500)
    to_unit_id: int
    from_unit_id: int | None = None
    mode: str = "move"                         # move: ينقل من الوحدة المصدر | add: يضيف عضوية إضافية (نظري + عملي)


@router.post("/units/transfer")
def unit_transfer(b: TransferIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """نقل أعضاء بين الوحدات أو إضافتهم لوحدة أخرى مع بقائهم في الأولى (طالب مشترك في شعبة نظرية وقسم عملي)."""
    _need(db, u, "users.manage")
    if b.mode not in ("move", "add"):
        raise HTTPException(422, "نمط غير صالح")
    paths = _scope_paths(db, u)
    to = _unit(db, u, b.to_unit_id, paths)
    src = _unit(db, u, b.from_unit_id, paths) if b.from_unit_id else None
    if b.mode == "move" and not src:
        raise HTTPException(422, "حدّد الوحدة المصدر للنقل")
    moved = added = skipped = 0
    for tid in dict.fromkeys(b.user_ids):
        t = _target(db, u, tid, paths)
        if t.inst_role in ("owner", "guardian") or RANK[t.inst_role] >= RANK[u.inst_role]:
            skipped += 1
            continue
        have = {m.unit_id: m for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == t.id)}
        if b.mode == "move" and src.id not in have:
            skipped += 1
            continue
        if to.id not in have:
            db.add(UserUnit(institution_id=u.institution_id, user_id=t.id, unit_id=to.id, role="member"))
            added += 1
        if b.mode == "move" and src.id != to.id:
            if have[src.id].role == "head":
                skipped += 1                    # لا يُنقل مدير الوحدة تلقائياً؛ يُغيَّر من «تعديل الوحدة»
                continue
            db.delete(have[src.id])
            moved += 1
    db.commit()
    _audit(db, u, "org_user", to.name, f"{'نقل' if b.mode == 'move' else 'إضافة'} أعضاء: {added} جديد، {moved} منقول، {skipped} متجاهل", request)
    db.commit()
    return {"ok": True, "added": added, "moved": moved, "skipped": skipped}


# ───────── المستخدمون
class UserIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    role: str
    email: str = ""
    username: str = ""
    unit_ids: list[int] = []
    phone: str = Field(default="", max_length=40)
    job_title: str = Field(default="", max_length=80)
    emp_no: str = Field(default="", max_length=30)
    hired_on: str = Field(default="", max_length=10)
    gender: str = Field(default="", max_length=8)
    note: str = Field(default="", max_length=300)
    perms: list[str] = []                 # صلاحيات إضافية تُمنح عند الإنشاء (ضمن ما يملكه المنشئ)
    head_unit_ids: list[int] = []         # وحدات يصبح مديرها (للمالك/المدير)
    send_invite: bool = True              # دعوة بالبريد، أو كلمة سر مؤقتة تُعرض مرة واحدة


class UserEdit(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    role: str | None = None
    status: str | None = None
    unit_ids: list[int] | None = None
    phone: str | None = Field(default=None, max_length=40)
    job_title: str | None = Field(default=None, max_length=80)
    emp_no: str | None = Field(default=None, max_length=30)
    hired_on: str | None = Field(default=None, max_length=10)
    gender: str | None = Field(default=None, max_length=8)
    note: str | None = Field(default=None, max_length=300)


def _udict2(db, t: User, unit_names: dict, mem: dict):
    return {"id": t.id, "name": t.name, "username": t.username if t.status != "invited" else "", "email": t.email, "role": t.inst_role,
            "role_label": ROLE_AR.get(t.inst_role, t.inst_role), "status": t.status, "last_login": lt(t.last_login) if t.last_login else "",
            "units": [unit_names.get(i, "") for i in mem.get(t.id, [])], "unit_ids": mem.get(t.id, []), "phone": t.phone or "", "job_title": t.job_title or "",
            "emp_no": t.emp_no or "", "hired_on": t.hired_on or "", "gender": t.gender or "", "note": t.note or ""}


@router.get("/users")
def users(role: str = "", unit_id: int = 0, q: str = "", limit: int = 30, offset: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "users.manage")
    paths = _scope_paths(db, u)
    qs = db.query(User).filter(User.institution_id == u.institution_id, User.inst_role.in_(list(RANK)))
    if paths is not None:                                      # نطاق محدود: من لهم عضوية داخل نطاقي فقط
        ok_units = [x.id for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id) if _in_scope(paths, x)]
        member_ids = [m.user_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.unit_id.in_(ok_units or [0]))]
        qs = qs.filter(User.id.in_(member_ids or [0]))
    if role in RANK:
        qs = qs.filter(User.inst_role == role)
    if unit_id:
        _unit(db, u, unit_id, paths)
        qs = qs.filter(User.id.in_([m.user_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.unit_id == unit_id)] or [0]))
    if q:
        like = f"%{q.strip()[:60]}%"
        qs = qs.filter((User.name.ilike(like)) | (User.username.ilike(like)) | (User.email.ilike(like)))
    total = qs.count()
    rows = qs.order_by(User.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    mem: dict = {}
    for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id.in_([t.id for t in rows] or [0])):
        mem.setdefault(m.user_id, []).append(m.unit_id)
    names = {x.id: x.name for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id)}
    return {"total": total, "rows": [_udict2(db, t, names, mem) for t in rows]}


def _check_units(db, u: User, ids: list[int], paths) -> list[OrgUnit]:
    out = [_unit(db, u, i, paths) for i in dict.fromkeys(ids)]
    if len(out) > 20:
        raise HTTPException(422, "عدد الوحدات كبير")
    return out


@router.post("/users")
def user_create(b: UserIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "users.manage")
    rate(f"orgusers:{u.id}", 120, 3600, "عدد كبير من العمليات، حاول لاحقاً")
    if b.role not in CREATABLE:
        raise HTTPException(422, "دور غير صالح")
    _below(u, b.role)
    paths = _scope_paths(db, u)
    units_ = _check_units(db, u, b.unit_ids, paths)
    if paths is not None and not units_:
        raise HTTPException(422, "حدّد وحدة واحدة على الأقل ضمن نطاقك")
    inst = _inst(db, u)
    from .billing import check_limit
    check_limit(db, u, "students" if b.role == "student" else "staff", 1)
    email = b.email.strip().lower()
    if email and not MAIL_RE.match(email):
        raise HTTPException(422, "البريد غير صالح")
    uname = b.username.strip().lower()
    temp = ""
    use_invite = bool(email) and b.send_invite
    if use_invite:                                             # دعوة تفعيل مؤقتة: يختار اسمه وكلمة سره
        uname, status = "inv-" + secrets.token_hex(6), "invited"
        pw = secrets.token_urlsafe(24)
    else:                                                      # بلا دعوة: اسم مستخدم + كلمة سر مؤقتة تُعرض مرة واحدة
        if not uname and email:
            uname = (re.sub(r"[^a-z0-9_.]", "", email.split("@")[0])[:20] or "user") + secrets.token_hex(2)
        if not USER_RE.match(uname):
            raise HTTPException(422, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو .")
        if username_taken(uname):
            raise HTTPException(409, taken_msg(uname))
        temp = pw = secrets.token_urlsafe(9)
        status = "active"
    t = User(username=uname, name=b.name.strip(), email=email, role="student" if b.role == "student" else "teacher", kind=ROLE_AR[b.role],
             institution=inst.display_name, institution_id=inst.id, inst_role=b.role, status=status, pw_hash=hash_pw(pw), owner_id=inst_tenant(db, inst),
             created_ip="", phone=b.phone.strip(), job_title=b.job_title.strip(), emp_no=b.emp_no.strip(), hired_on=b.hired_on.strip(),
             gender=b.gender.strip(), note=b.note.strip())
    db.add(t)
    db.flush()
    from sqlalchemy import delete
    db.execute(delete(UserUnit).where(UserUnit.user_id == t.id))             # مستخدم جديد: لا عضويات سابقة؛ يحذف بقايا يتيمة (من استعادة/حذف قديم) تسبب تعارض المفتاح
    db.execute(delete(OrgGrant).where(OrgGrant.user_id == t.id))
    for uid_ in dict.fromkeys(x.id for x in units_):
        db.add(UserUnit(institution_id=inst.id, user_id=t.id, unit_id=uid_, role="member"))
    db.flush()
    # صلاحيات إضافية عند الإنشاء: لا تتجاوز ما يملكه المنشئ، ولا تُفوَّض الأعلى منه
    mine = _my_perms(db, u)
    for pm in dict.fromkeys(b.perms):
        if pm not in PERMS or pm not in mine or pm in ROLE_PERMS.get(b.role, set()):
            continue
        if (pm == "grants.delegate" and u.inst_role not in ("owner", "admin")) or (pm == "backup.restore" and u.inst_role != "owner"):
            continue
        if b.role == "student":
            continue
        pp = _perm_paths(db, u, pm)
        if pp is not None and not all(_in_scope(pp, x) for x in units_):
            continue                                              # لا تُمنح الصلاحية على وحدات لا يملكها المنشئ بها
        targets = [None] if paths is None else [x.id for x in units_]
        for uid_ in targets:
            db.add(OrgGrant(institution_id=inst.id, user_id=t.id, perm=pm, unit_id=uid_, granted_by=u.id))
    if b.head_unit_ids and u.inst_role in ("owner", "admin"):
        for hu in _check_units(db, u, b.head_unit_ids, paths):
            _set_head(db, u, hu, t.id)
    db.commit()
    if use_invite:
        _invite(db, request, inst, t, email, b.role)
    _audit(db, u, "org_user", t.name, f"إنشاء {ROLE_AR[b.role]}", request)
    db.commit()
    return {"id": t.id, "invited": use_invite, "username": uname if temp else "", "temp_password": temp}


def inst_tenant(db, inst: Institution) -> int:
    """معرّف المستأجر = حساب مالك المؤسسة (نفسه owner_id لكل بياناتها)."""
    return inst.admin_user_id


@router.put("/users/{tid}")
def user_edit(tid: int, b: UserEdit, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "users.manage")
    paths = _scope_paths(db, u)
    t = _target(db, u, tid, paths)
    if t.id == u.id:
        raise HTTPException(403, "لا تعدّل حسابك من هنا")
    _below(u, t.inst_role)
    if b.name:
        t.name = b.name.strip()
    if b.role and b.role != t.inst_role:
        if b.role not in CREATABLE:
            raise HTTPException(422, "دور غير صالح")
        _below(u, b.role)
        t.inst_role, t.kind = b.role, ROLE_AR[b.role]
        t.role = "student" if b.role == "student" else "teacher"
        t.token = ""                                          # إنهاء الجلسة الحالية ليُطبَّق الدور الجديد فوراً
    for f_ in ("phone", "job_title", "emp_no", "hired_on", "gender", "note"):
        v_ = getattr(b, f_)
        if v_ is not None:
            setattr(t, f_, v_.strip())
    if b.status in ("active", "suspended") and t.status != "invited":
        t.status = b.status
        if b.status == "suspended":
            t.token = ""
    if b.unit_ids is not None:
        want = {x.id for x in _check_units(db, u, b.unit_ids, paths)}
        have = {m.unit_id: m for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == t.id)}
        for uid, m in have.items():
            if uid not in want and (paths is None or _in_scope(paths, db.get(OrgUnit, uid))):
                db.delete(m)
        for uid in want - set(have):
            db.add(UserUnit(institution_id=u.institution_id, user_id=t.id, unit_id=uid, role="member"))
    db.commit()
    _audit(db, u, "org_user", t.name, "تعديل مستخدم", request)
    db.commit()
    return {"ok": True}


@router.post("/users/{tid}/reinvite")
def reinvite(tid: int, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "users.manage")
    t = _target(db, u, tid, _scope_paths(db, u))
    _below(u, t.inst_role)
    if t.status != "invited" or not t.email:
        raise HTTPException(400, "الحساب مفعّل أو بلا بريد")
    _invite(db, request, _inst(db, u), t, t.email, t.inst_role)
    return {"ok": True}


# ───────── تفويض الصلاحيات للأسفل
class GrantIn(BaseModel):
    user_id: int
    perm: str
    unit_id: int | None = None
    days: int = Field(default=0, ge=0, le=3650)


@router.get("/grants")
def grants(user_id: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "grants.delegate")
    paths = _scope_paths(db, u)
    q = db.query(OrgGrant).filter(OrgGrant.institution_id == u.institution_id)
    if user_id:
        q = q.filter(OrgGrant.user_id == user_id)
    rows = q.order_by(OrgGrant.id.desc()).limit(300).all()
    names = {t.id: (t.name or t.username) for t in db.query(User).filter(User.institution_id == u.institution_id, User.id.in_([g.user_id for g in rows] or [0]))}
    out = []
    for g in rows:
        un = db.get(OrgUnit, g.unit_id) if g.unit_id else None
        if paths is not None and (g.granted_by != u.id and not _in_scope(paths, un)):
            continue
        out.append({"id": g.id, "user_id": g.user_id, "user": names.get(g.user_id, ""), "perm": g.perm, "label": PERMS.get(g.perm, g.perm),
                    "unit": un.name if un else "كل المؤسسة", "expires": lt(g.expires_at) if g.expires_at else "", "by": g.granted_by})
    return {"rows": out}


@router.post("/grants")
def grant_create(b: GrantIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "grants.delegate")
    if b.perm not in PERMS:
        raise HTTPException(422, "صلاحية غير معروفة")
    if b.perm not in _my_perms(db, u):
        raise HTTPException(403, "لا تستطيع منح صلاحية لا تملكها")
    if b.perm == "grants.delegate" and u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "تفويض حق التفويض للمالك والمدير فقط")
    paths = _scope_paths(db, u)
    t = _target(db, u, b.user_id, paths)
    _below(u, t.inst_role)
    unit = None
    if b.unit_id:
        unit = _unit(db, u, b.unit_id, paths)
        pp = _perm_paths(db, u, b.perm)
        if not _in_scope(pp, unit):
            raise HTTPException(403, "لا تملك هذه الصلاحية على هذه الوحدة لتفوّضها")
    elif paths is not None:
        raise HTTPException(403, "الصلاحية على مستوى المؤسسة يمنحها المالك أو المدير فقط")
    if b.perm == "backup.restore" and u.inst_role != "owner" and not unit:
        raise HTTPException(403, "استعادة المؤسسة كاملة للمالك")
    db.add(OrgGrant(institution_id=u.institution_id, user_id=t.id, perm=b.perm, unit_id=unit.id if unit else None, granted_by=u.id,
                    expires_at=(now() + timedelta(days=b.days)) if b.days else None))
    db.commit()
    _audit(db, u, "org_grant", t.name, f"{b.perm} @ {unit.name if unit else 'المؤسسة'}", request)
    db.commit()
    return {"ok": True}


@router.delete("/grants/{gid}")
def grant_delete(gid: int, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "grants.delegate")
    g = db.get(OrgGrant, gid)
    if not g or g.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    t = db.get(User, g.user_id)
    if g.granted_by != u.id and u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "يسحب الصلاحية من منحها أو المدير")
    _audit(db, u, "org_grant", t.name if t else "", f"سحب {g.perm}", request)
    db.delete(g)
    db.commit()
    return {"ok": True}


# ───────── تفويض جماعي: عدة صلاحيات دفعة واحدة / منح الكل / سحب الكل (يعيد استخدام نفس فحوص الرتبة والنطاق لكل صلاحية)
class GrantBulk(BaseModel):
    user_id: int
    perms: list[str] = Field(default_factory=list, max_length=40)
    all: bool = False                                       # كل ما أملكه وأستطيع تفويضه
    unit_id: int | None = None
    days: int = Field(default=0, ge=0, le=3650)


@router.post("/grants/bulk")
def grants_bulk(b: GrantBulk, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "grants.delegate")
    want = [p for p in PERMS if p in _my_perms(db, u)] if b.all else list(dict.fromkeys(b.perms))
    if not want:
        raise HTTPException(422, "اختر صلاحية واحدة على الأقل")
    have = {(g.perm, g.unit_id) for g in db.query(OrgGrant).filter(OrgGrant.institution_id == u.institution_id, OrgGrant.user_id == b.user_id)}
    done, skipped = [], []
    for pm in want:
        if (pm, b.unit_id) in have:
            continue
        try:
            grant_create(GrantIn(user_id=b.user_id, perm=pm, unit_id=b.unit_id, days=b.days), request, u, db)
            done.append(pm)
        except HTTPException as e:
            db.rollback()
            skipped.append({"perm": pm, "label": PERMS.get(pm, pm), "why": str(e.detail)})
    return {"ok": True, "granted": len(done), "skipped": skipped}


@router.delete("/grants/user/{uid}")
def grants_revoke_all(uid: int, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "grants.delegate")
    t = db.get(User, uid)
    if not t or t.institution_id != u.institution_id:
        raise HTTPException(404, "غير موجود")
    n = 0
    for g in db.query(OrgGrant).filter(OrgGrant.institution_id == u.institution_id, OrgGrant.user_id == uid).all():
        if g.granted_by != u.id and u.inst_role not in ("owner", "admin"):
            continue
        db.delete(g)
        n += 1
    _audit(db, u, "org_grant", t.name, f"سحب كل الصلاحيات ({n})", request)
    db.commit()
    return {"ok": True, "revoked": n}


# ───────── سجل التدقيق (حدود المؤسسة فقط)
@router.get("/audit")
def audit(limit: int = 50, offset: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    q = db.query(Event).filter(Event.owner_id == u.owner_id).order_by(Event.id.desc())
    total = q.count()
    rows = q.offset(max(offset, 0)).limit(min(max(limit, 1), 200)).all()
    return {"total": total, "rows": [{"at": lt(e.at, "%Y-%m-%d %H:%M:%S"), "kind": e.kind, "actor": e.actor_name, "target": e.target, "detail": e.detail, "ip": e.ip} for e in rows]}
