"""الإشراف الوطني: حسابات الوزارة/المحافظة/المديرية تقرأ **إحصاءات مجمّعة فقط** عن المدارس ضمن نطاقها.
لا أسماء طلاب ولا درجات فردية ولا بيانات اتصال: فقط أعداد ونسب. الحسابات يُنشئها مدير المنصة حصراً، وكل قراءة تُدقَّق."""
from __future__ import annotations

import re
import secrets
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from . import cache
from .core import current, get_db, log, super_only, username_taken
from .database import Institution, InstAttendance, OrgUnit, OversightScope, User, now
from .school import GOVERNORATES
from .security import hash_pw

router = APIRouter(prefix="/api/national")
USER_RE = re.compile(r"^[a-z0-9_.]{3,32}$")
LEVELS = {"ministry": "الوزارة", "governorate": "مكتب تربية المحافظة", "district": "مديرية التربية"}
PAGE_MAX = 200


def oversight(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> tuple:
    sc = db.query(OversightScope).filter(OversightScope.user_id == u.id).first() if u.role == "oversight" else None
    if not sc:
        raise HTTPException(403, "للجهات الإشرافية فقط")
    db.tenant = None                                        # قراءة عابرة للمؤسسات — مسموحة هنا لأن المخرجات مجمّعة فقط
    return u, sc


def _inst_filter(q, sc: OversightScope):
    q = q.filter(Institution.type == "school")
    if sc.level in ("governorate", "district"):
        q = q.filter(Institution.governorate == sc.governorate)
    if sc.level == "district":
        q = q.filter(Institution.district == sc.district)
    return q


def _ids(db, sc, extra=None) -> list[int]:
    q = _inst_filter(db.query(Institution.id), sc)
    if extra:
        q = extra(q)
    return [r[0] for r in q.all()]


# ───────── إدارة الحسابات (مدير المنصة)
class AccIn(BaseModel):
    username: str
    name: str = Field(..., min_length=2, max_length=100)
    level: str
    governorate: str = ""
    district: str = Field("", max_length=80)


@router.post("/accounts")
def acc_create(b: AccIn, request: Request, db: Session = Depends(get_db), me: User = Depends(super_only)):
    uname = b.username.strip().lower()
    if not USER_RE.match(uname):
        raise HTTPException(422, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو .")
    if b.level not in LEVELS:
        raise HTTPException(422, "مستوى غير صالح")
    if b.level != "ministry" and b.governorate not in GOVERNORATES:
        raise HTTPException(422, "اختر المحافظة")
    if b.level == "district" and not b.district.strip():
        raise HTTPException(422, "أدخل المديرية")
    if username_taken(uname):
        raise HTTPException(409, "اسم المستخدم مستخدم")
    pw = secrets.token_urlsafe(10)
    x = User(username=uname, name=b.name.strip(), role="oversight", kind=LEVELS[b.level], status="active", pw_hash=hash_pw(pw), owner_id=None, institution_id=None, inst_role="")
    db.add(x)
    db.flush()
    db.add(OversightScope(user_id=x.id, level=b.level, governorate="" if b.level == "ministry" else b.governorate, district=b.district.strip() if b.level == "district" else "", created_by=me.id))
    db.commit()
    log(db, "oversight_create", "high", me, target=uname, detail=b.level, request=request)
    return {"id": x.id, "username": uname, "temp_password": pw}


@router.get("/accounts")
def acc_list(db: Session = Depends(get_db), me: User = Depends(super_only)):
    rows = db.query(OversightScope, User).join(User, User.id == OversightScope.user_id).order_by(OversightScope.id.desc()).limit(500).all()
    return {"rows": [{"id": u.id, "username": u.username, "name": u.name, "status": u.status, "level": s.level, "level_ar": LEVELS.get(s.level, ""), "governorate": s.governorate, "district": s.district} for s, u in rows]}


class StB(BaseModel):
    status: str


@router.put("/accounts/{uid}")
def acc_status(uid: int, b: StB, request: Request, db: Session = Depends(get_db), me: User = Depends(super_only)):
    x = db.get(User, uid)
    if not x or x.role != "oversight" or b.status not in ("active", "suspended"):
        raise HTTPException(404, "غير موجود")
    x.status = b.status
    if b.status != "active":
        x.token = ""
    db.commit()
    log(db, "oversight_status", "high", me, target=x.username, detail=b.status, request=request)
    return {"ok": True}


# ───────── قراءة الإشراف
@router.get("/me")
def me(o=Depends(oversight)):
    u, sc = o
    return {"name": u.name, "level": sc.level, "level_ar": LEVELS[sc.level], "governorate": sc.governorate, "district": sc.district, "governorates": GOVERNORATES}


def _agg(db, ids: list[int]) -> dict:
    """يقسّم المعرّفات إلى دفعات (حد متغيرات SQL ≈ 32 ألفاً) ثم يدمج النتائج."""
    out: dict = {}
    for k in range(0, len(ids), 4000):
        out.update(_agg1(db, ids[k:k + 4000]))
    return out


def _agg1(db, ids: list[int]) -> dict:
    """أعداد لكل مؤسسة: طلاب/طالبات/معلمون/شعب + نسبة الحضور آخر 30 يوماً. استعلامات مجمّعة (GROUP BY) لا حلقات."""
    out = {i: {"students": 0, "girls": 0, "teachers": 0, "sections": 0, "att_total": 0, "att_ok": 0} for i in ids}
    if not ids:
        return out
    fem = case((User.gender.in_(("female", "f", "F", "أنثى", "انثى", "بنت")), 1), else_=0)
    for iid, role, n, g in db.query(User.institution_id, User.inst_role, func.count(User.id), func.sum(fem)).filter(
            User.institution_id.in_(ids), User.status.in_(("active", "invited")), User.inst_role.in_(("student", "teacher"))).group_by(User.institution_id, User.inst_role):
        if role == "student":
            out[iid]["students"], out[iid]["girls"] = n, int(g or 0)
        else:
            out[iid]["teachers"] = n
    for iid, n in db.query(OrgUnit.institution_id, func.count(OrgUnit.id)).filter(OrgUnit.institution_id.in_(ids), OrgUnit.kind == "section", OrgUnit.status == "active").group_by(OrgUnit.institution_id):
        out[iid]["sections"] = n
    since = (date.today() - timedelta(days=30)).isoformat()
    for iid, tot, ok in db.query(InstAttendance.institution_id, func.count(InstAttendance.id), func.sum(case((InstAttendance.status.in_(("present", "late")), 1), else_=0))).filter(
            InstAttendance.institution_id.in_(ids), InstAttendance.day >= since).group_by(InstAttendance.institution_id):
        out[iid]["att_total"], out[iid]["att_ok"] = tot, int(ok or 0)
    return out


def _rate(a):
    return round(a["att_ok"] / a["att_total"] * 100, 1) if a["att_total"] else None


@router.get("/overview")
def overview(request: Request, o=Depends(oversight), db: Session = Depends(get_db)):
    u, sc = o
    log(db, "national_view", "info", u, target="overview", request=request, owner=None)
    ck = f"nat:ov:{sc.level}:{sc.governorate}:{sc.district}"
    hit = cache.get(ck)
    if hit is not None:
        return hit
    rows = _inst_filter(db.query(Institution.id, Institution.governorate, Institution.district, Institution.status, Institution.ownership, Institution.gender_type), sc).all()
    agg = _agg(db, [r[0] for r in rows])
    groups: dict = {}
    tot = {"schools": 0, "active": 0, "students": 0, "girls": 0, "teachers": 0, "sections": 0, "att_total": 0, "att_ok": 0}
    for iid, gov, dis, st, own, gen in rows:
        key = (dis or "—") if sc.level == "governorate" else ((dis or "—") if sc.level == "district" else (gov or "غير محدد"))
        g = groups.setdefault(key, {"name": key, "schools": 0, "students": 0, "girls": 0, "teachers": 0, "sections": 0, "att_total": 0, "att_ok": 0})
        a = agg[iid]
        for t in (g, tot):
            t["schools"] += 1
            for k in ("students", "girls", "teachers", "sections", "att_total", "att_ok"):
                t[k] += a[k]
        if st == "active":
            tot["active"] += 1
    gl = sorted(groups.values(), key=lambda x: -x["students"])
    for g in gl:
        g["att_rate"] = _rate(g)
        g["ratio"] = round(g["students"] / g["teachers"], 1) if g["teachers"] else None
        g.pop("att_total"); g.pop("att_ok")
    tot["att_rate"] = _rate(tot)
    tot["ratio"] = round(tot["students"] / tot["teachers"], 1) if tot["teachers"] else None
    tot.pop("att_total"); tot.pop("att_ok")
    res = {"scope": {"level": sc.level, "governorate": sc.governorate, "district": sc.district}, "totals": tot, "groups": gl, "group_label": "المديرية" if sc.level != "ministry" else "المحافظة"}
    cache.put(ck, res, 60)
    return res


@router.get("/schools")
def schools(limit: int = 50, offset: int = 0, q: str = "", governorate: str = "", o=Depends(oversight), db: Session = Depends(get_db)):
    """قائمة المدارس بأعدادها (ترقيم صفحات — آمن لعشرات الآلاف). لا بيانات أفراد."""
    u, sc = o
    limit = max(1, min(limit, PAGE_MAX))
    base = _inst_filter(db.query(Institution), sc)
    if governorate and sc.level == "ministry":
        base = base.filter(Institution.governorate == governorate)
    if q.strip():
        like = f"%{q.strip()[:60].replace('%', '').replace('_', '')}%"
        base = base.filter((Institution.name.like(like)) | (Institution.school_code.like(like)))
    total = base.count()
    rows = base.order_by(Institution.governorate, Institution.district, Institution.name).offset(max(0, offset)).limit(limit).all()
    agg = _agg(db, [r.id for r in rows])
    return {"total": total, "rows": [{"id": r.id, "name": r.display_name or r.name, "code": r.school_code, "governorate": r.governorate, "district": r.district, "status": r.status,
                                      "ownership": r.ownership, "gender_type": r.gender_type, "shifts": r.shifts, **{k: agg[r.id][k] for k in ("students", "girls", "teachers", "sections")},
                                      "att_rate": _rate(agg[r.id])} for r in rows]}
