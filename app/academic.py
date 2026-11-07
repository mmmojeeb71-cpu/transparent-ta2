"""المراحل 3–5: قوالب الهياكل (مدرسة/جامعة/معهد/تحفيظ)، الإضافة الجماعية، الأعوام والفصول، ومتابعة الحفظ.
كل الدوال تعتمد على حدود org.py (المؤسسة + النطاق + الرتبة)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import catalog
from .core import get_db, lt
from .database import AcademicTerm, OrgUnit, QuranLog, User, UserUnit
from .org import KIND_AR, TREE, _audit, _in_scope, _inst, _need, _scope_paths, _unit, org_user

router = APIRouter(prefix="/api/org")

AR_ORD = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر"]
MAX_SEED = 1500


# ───────── قوالب (الكتالوج في catalog.py)
class SeedIn(BaseModel):
    template: str                                   # معرّف القالب من /seed/templates
    sections: int = Field(default=0, ge=0, le=10)   # شُعب لكل صف (مدرسة) / مجموعات لكل دفعة (معهد)
    split_secondary: bool = False                   # تفريع الثانوي: علمي/أدبي أو ما يقابله في النظام
    kg: bool = False                                # إضافة رياض الأطفال
    levels: int = Field(default=0, ge=0, le=8)      # تجاوز عدد سنوات الدراسة (جامعة)
    level_style: str = "levels"                     # levels | years | semesters | us
    cohort: str = Field(default="", max_length=80)  # اسم الدفعة (معهد)
    pick: list[str] | None = None                   # مفاتيح العناصر المختارة (None = الكل)؛ تُضاف آباؤها تلقائياً
    parent_id: int | None = None                    # إنشاء تحت وحدة موجودة بدل الجذر


def _opts(b: SeedIn) -> dict:
    return {"sections": b.sections, "split": b.split_secondary, "kg": b.kg, "levels": b.levels,
            "level_style": b.level_style if b.level_style in ("levels", "years", "semesters", "us") else "levels", "cohort": b.cohort.strip()}


def _tree(inst, b: SeedIn):
    try:
        return catalog.build(inst.type, b.template, _opts(b))
    except KeyError:
        raise HTTPException(422, "القالب لا يناسب نوع المؤسسة")


def _target(db, u, b: SeedIn, inst):
    paths = _scope_paths(db, u)
    parent = _unit(db, u, b.parent_id, paths) if b.parent_id else None
    if parent is None and paths is not None:
        raise HTTPException(403, "الإنشاء عند الجذر للمالك والمدير فقط")
    return parent


def _add(db, u, cache: dict, kind: str, name: str, parent: OrgUnit | None, counter: list) -> OrgUnit:
    key = (parent.id if parent else None, name)
    if key in cache:
        return cache[key]
    counter[0] += 1
    if counter[0] > MAX_SEED:
        raise HTTPException(422, "حجم القالب كبير؛ اختر عناصر أقل")
    x = OrgUnit(institution_id=u.institution_id, kind=kind, name=name, parent_id=parent.id if parent else None, created_by=u.id)
    db.add(x)
    db.flush()
    x.path = (parent.path if parent else "/") + f"{x.id}/"
    cache[key] = x
    return x


@router.post("/seed/preview")
def seed_preview(b: SeedIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """يعرض شجرة القالب لاختيار ما يُنشأ، مع تعليم الموجود مسبقاً."""
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    parent = _target(db, u, b, inst)
    flat = catalog.flatten(_tree(inst, b))
    roots_ok = TREE.get(inst.type, {}).get(parent.kind if parent else None, [])
    if flat and flat[0]["kind"] not in roots_ok:
        raise HTTPException(422, "هذا القالب لا يُضاف تحت هذه الوحدة. اختر مستوى مناسباً (أو الجذر)")
    have = {(x.parent_id, x.name): x.id for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.status == "active")}
    ids: dict = {}
    for f in flat:
        pid = (ids.get(f["p"]) if f["p"] is not None else (parent.id if parent else None))
        ids[f["k"]] = have.get((pid, f["name"])) if pid is not None or f["p"] is None else None
        f["exists"] = ids[f["k"]] is not None
        f["label"] = KIND_AR.get(f["kind"], f["kind"])
    return {"nodes": flat, "total": len(flat), "new": sum(1 for f in flat if not f["exists"])}


@router.post("/seed")
def seed(b: SeedIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    parent = _target(db, u, b, inst)
    flat = catalog.flatten(_tree(inst, b))
    roots_ok = TREE.get(inst.type, {}).get(parent.kind if parent else None, [])
    if flat and flat[0]["kind"] not in roots_ok:
        raise HTTPException(422, "هذا القالب لا يُضاف تحت هذه الوحدة")
    keep = None
    if b.pick is not None:
        keep = set()
        for k in b.pick:
            parts = k.split(".")
            for i in range(1, len(parts) + 1):                 # الآباء تُضاف تلقائياً مع العنصر المختار
                keep.add(".".join(parts[:i]))
        if not keep:
            raise HTTPException(422, "اختر عنصراً واحداً على الأقل")
    cache = {(x.parent_id, x.name): x for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.status == "active")}
    cnt, made = [0], {}
    for f in flat:
        if keep is not None and f["k"] not in keep:
            continue
        par = made.get(f["p"]) if f["p"] is not None else parent
        if f["p"] is not None and par is None:
            continue
        made[f["k"]] = _add(db, u, cache, f["kind"], f["name"], par, cnt)
    from .billing import check_limit
    check_limit(db, u, "units", cnt[0])                 # يُرفض القالب كله إن تجاوز حد الباقة (لم يُحفظ شيء بعد)
    db.commit()
    _audit(db, u, "org_unit", b.template, f"قالب هيكل: أُنشئ {cnt[0]} عنصراً" + (" (مختار)" if keep is not None else ""), request)
    db.commit()
    return {"created": cnt[0]}


@router.get("/seed/templates")
def templates(u: User = Depends(org_user), db: Session = Depends(get_db)):
    t = _inst(db, u).type
    return {"rows": catalog.list_templates(t), "type": t, "school": t == "school", "uni": t in ("university", "college"), "institute": t == "institute"}


class CloneIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: int | None = None              # None = نفس أب المصدر
    to_root: bool = False
    with_children: bool = True


@router.post("/units/{uid}/clone")
def clone(uid: int, b: CloneIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """نسخ وحدة (وفروعها) كهيكل جديد للتعديل عليه: عام دراسي جديد، كلية مشابهة، صف بشعب مثله…  لا تُنسخ العضويات."""
    _need(db, u, "units.manage")
    paths = _scope_paths(db, u)
    src = _unit(db, u, uid, paths)
    if b.to_root:
        parent = None
    elif b.parent_id:
        parent = _unit(db, u, b.parent_id, paths)
    else:
        parent = db.get(OrgUnit, src.parent_id) if src.parent_id else None
    if parent is None and paths is not None:
        raise HTTPException(403, "النسخ عند الجذر للمالك والمدير فقط")
    inst = _inst(db, u)
    if src.kind not in TREE.get(inst.type, {}).get(parent.kind if parent else None, []):
        raise HTTPException(422, "لا يمكن وضع هذا النوع تحت الوحدة المختارة")
    if parent and (parent.path + "").startswith(src.path):
        raise HTTPException(422, "لا يمكن النسخ داخل الوحدة نفسها")
    cache = {(x.parent_id, x.name): x for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.status == "active")}
    if (parent.id if parent else None, b.name.strip()) in cache:
        raise HTTPException(409, "يوجد عنصر بهذا الاسم في المكان المختار")
    kids: dict = {}
    for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.status == "active", OrgUnit.path.like(src.path + "%")):
        kids.setdefault(x.parent_id, []).append(x)
    cnt = [0]

    def rec(node, par, name):
        new = _add(db, u, cache, node.kind, name, par, cnt)
        new.code = node.code
        if b.with_children:
            for c in sorted(kids.get(node.id, []), key=lambda z: z.id):
                rec(c, new, c.name)
        return new
    top = rec(src, parent, b.name.strip())
    from .billing import check_limit
    check_limit(db, u, "units", cnt[0])
    db.commit()
    _audit(db, u, "org_unit", b.name, f"نسخ من «{src.name}»: {cnt[0]} عنصراً", request)
    db.commit()
    return {"id": top.id, "created": cnt[0]}


class BulkIn(BaseModel):
    parent_id: int | None = None
    kind: str
    names: list[str] = Field(min_length=1, max_length=200)


@router.post("/units/bulk")
def bulk(b: BulkIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    paths = _scope_paths(db, u)
    parent = _unit(db, u, b.parent_id, paths) if b.parent_id else None
    if parent is None and paths is not None:
        raise HTTPException(403, "الوحدات الجذرية للمالك والمدير فقط")
    if b.kind not in TREE.get(inst.type, {}).get(parent.kind if parent else None, []):
        raise HTTPException(422, "نوع الوحدة غير مسموح هنا")
    cache = {(x.parent_id, x.name): x for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.parent_id == (parent.id if parent else None))}
    cnt = [0]
    before = len(cache)
    for n in b.names:
        n = n.strip()[:120]
        if n:
            _add(db, u, cache, b.kind, n, parent, cnt)
    from .billing import check_limit
    check_limit(db, u, "units", len(cache) - before)
    db.commit()
    _audit(db, u, "org_unit", KIND_AR[b.kind], f"إضافة جماعية: {len(cache) - before}", request)
    db.commit()
    return {"created": len(cache) - before}


# ───────── الأعوام والفصول
class TermIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = "year"
    parent_id: int | None = None
    starts: str = ""
    ends: str = ""


def _d(v: str):
    if not v:
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise HTTPException(422, "التاريخ بصيغة YYYY-MM-DD")


@router.get("/terms")
def terms(u: User = Depends(org_user), db: Session = Depends(get_db)):
    rows = db.query(AcademicTerm).filter(AcademicTerm.institution_id == u.institution_id).order_by(AcademicTerm.starts.desc(), AcademicTerm.id.desc()).limit(200).all()
    return {"rows": [{"id": t.id, "name": t.name, "kind": t.kind, "parent_id": t.parent_id, "starts": t.starts, "ends": t.ends, "current": bool(t.is_current)} for t in rows]}


@router.post("/terms")
def term_create(b: TermIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    if b.kind not in ("year", "term"):
        raise HTTPException(422, "نوع غير صالح")
    s, e = _d(b.starts), _d(b.ends)
    if s and e and e < s:
        raise HTTPException(422, "النهاية قبل البداية")
    if b.parent_id and not db.query(AcademicTerm).filter_by(id=b.parent_id, institution_id=u.institution_id, kind="year").first():
        raise HTTPException(404, "العام غير موجود")
    t = AcademicTerm(institution_id=u.institution_id, name=b.name.strip(), kind=b.kind, parent_id=b.parent_id, starts=b.starts, ends=b.ends)
    db.add(t)
    db.commit()
    _audit(db, u, "org_unit", t.name, "إضافة عام/فصل", request)
    db.commit()
    return {"id": t.id}


@router.put("/terms/{tid}/current")
def term_current(tid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    t = db.query(AcademicTerm).filter_by(id=tid, institution_id=u.institution_id).first()
    if not t:
        raise HTTPException(404, "غير موجود")
    db.query(AcademicTerm).filter(AcademicTerm.institution_id == u.institution_id, AcademicTerm.kind == t.kind).update({"is_current": 0})
    t.is_current = 1
    db.commit()
    return {"ok": True}


# ───────── متابعة الحفظ (التحفيظ)
SURAHS = ["الفاتحة", "البقرة", "آل عمران", "النساء", "المائدة", "الأنعام", "الأعراف", "الأنفال", "التوبة", "يونس", "هود", "يوسف", "الرعد", "إبراهيم", "الحجر", "النحل",
          "الإسراء", "الكهف", "مريم", "طه", "الأنبياء", "الحج", "المؤمنون", "النور", "الفرقان", "الشعراء", "النمل", "القصص", "العنكبوت", "الروم", "لقمان", "السجدة",
          "الأحزاب", "سبأ", "فاطر", "يس", "الصافات", "ص", "الزمر", "غافر", "فصلت", "الشورى", "الزخرف", "الدخان", "الجاثية", "الأحقاف", "محمد", "الفتح", "الحجرات",
          "ق", "الذاريات", "الطور", "النجم", "القمر", "الرحمن", "الواقعة", "الحديد", "المجادلة", "الحشر", "الممتحنة", "الصف", "الجمعة", "المنافقون", "التغابن", "الطلاق",
          "التحريم", "الملك", "القلم", "الحاقة", "المعارج", "نوح", "الجن", "المزمل", "المدثر", "القيامة", "الإنسان", "المرسلات", "النبأ", "النازعات", "عبس", "التكوير",
          "الانفطار", "المطففين", "الانشقاق", "البروج", "الطارق", "الأعلى", "الغاشية", "الفجر", "البلد", "الشمس", "الليل", "الضحى", "الشرح", "التين", "العلق", "القدر",
          "البينة", "الزلزلة", "العاديات", "القارعة", "التكاثر", "العصر", "الهمزة", "الفيل", "قريش", "الماعون", "الكوثر", "الكافرون", "النصر", "المسد", "الإخلاص", "الفلق", "الناس"]
QKIND = {"hifz": "حفظ جديد", "muraja": "مراجعة", "talqin": "تلقين/تجويد"}


class QuranIn(BaseModel):
    student_id: int
    kind: str = "hifz"
    surah: int = Field(ge=1, le=114)
    from_ayah: int = Field(ge=1, le=286)
    to_ayah: int = Field(ge=1, le=286)
    rating: int = Field(default=0, ge=0, le=5)
    note: str = Field(default="", max_length=300)
    on_date: str = ""


def _student_in_scope(db, u: User, sid: int) -> tuple[User, int | None]:
    paths = _scope_paths(db, u)
    t = db.get(User, sid)
    if not t or t.institution_id != u.institution_id or t.inst_role != "student":
        raise HTTPException(404, "الطالب غير موجود")
    mem = db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == sid).all()
    units = [db.get(OrgUnit, m.unit_id) for m in mem]
    if paths is not None and not any(_in_scope(paths, x) for x in units if x):
        raise HTTPException(404, "الطالب غير موجود")
    return t, (mem[0].unit_id if mem else None)


@router.post("/quran/logs")
def quran_add(b: QuranIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "quran.log")
    if _inst(db, u).type != "quran":
        raise HTTPException(400, "خاص بمدارس التحفيظ")
    if b.kind not in QKIND or b.to_ayah < b.from_ayah:
        raise HTTPException(422, "بيانات غير صالحة")
    t, unit = _student_in_scope(db, u, b.student_id)
    day = b.on_date or date.today().isoformat()
    _d(day)
    db.add(QuranLog(institution_id=u.institution_id, student_id=t.id, unit_id=unit, teacher_id=u.id, kind=b.kind, surah=b.surah, from_ayah=b.from_ayah,
                    to_ayah=b.to_ayah, rating=b.rating, note=b.note.strip(), on_date=day))
    db.commit()
    return {"ok": True}


@router.get("/quran/logs")
def quran_list(student_id: int, limit: int = 50, offset: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "quran.log")
    t, _ = _student_in_scope(db, u, student_id)
    q = db.query(QuranLog).filter(QuranLog.institution_id == u.institution_id, QuranLog.student_id == t.id)
    total = q.count()
    rows = q.order_by(QuranLog.on_date.desc(), QuranLog.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 200)).all()
    cnt: dict = {}
    for r in q.filter(QuranLog.kind == "hifz"):
        cnt[r.surah] = max(cnt.get(r.surah, 0), r.to_ayah)
    return {"student": t.name, "total": total, "memorized_surahs": len(cnt),
            "rows": [{"id": r.id, "date": r.on_date, "kind": QKIND.get(r.kind, r.kind), "surah": SURAHS[r.surah - 1], "from": r.from_ayah, "to": r.to_ayah, "rating": r.rating, "note": r.note} for r in rows]}


@router.get("/quran/surahs")
def surahs(_=Depends(org_user)):
    return {"rows": SURAHS, "kinds": QKIND}
