"""المراحل 3–5: قوالب الهياكل (مدرسة/جامعة/معهد/تحفيظ)، الإضافة الجماعية، الأعوام والفصول، ومتابعة الحفظ.
كل الدوال تعتمد على حدود org.py (المؤسسة + النطاق + الرتبة)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .core import get_db, lt
from .database import AcademicTerm, OrgUnit, QuranLog, User, UserUnit
from .org import KIND_AR, TREE, _audit, _in_scope, _inst, _need, _scope_paths, _unit, org_user

router = APIRouter(prefix="/api/org")

AR_ORD = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر"]
MAX_SEED = 800


# ───────── قوالب
def _school(tpl: str, sections: int, split_secondary: bool):
    if tpl == "yemen":
        stages = [("التعليم الأساسي", [f"الصف {AR_ORD[i]} الأساسي" for i in range(9)]),
                  ("المرحلة الثانوية", [f"الصف {AR_ORD[i]} الثانوي" for i in range(3)])]
    elif tpl == "p6m3s3":
        stages = [("المرحلة الابتدائية", [f"الصف {AR_ORD[i]} الابتدائي" for i in range(6)]),
                  ("المرحلة المتوسطة", [f"الصف {AR_ORD[i]} المتوسط" for i in range(3)]),
                  ("المرحلة الثانوية", [f"الصف {AR_ORD[i]} الثانوي" for i in range(3)])]
    else:
        raise HTTPException(422, "قالب غير معروف")
    out = []
    for sname, grades in stages:
        gl = []
        for gi, g in enumerate(grades):
            secs = ["شعبة " + x for x in "أبجدهوزحطي"[:sections]]
            if split_secondary and sname.endswith("الثانوية") and gi >= 1:
                secs = ["علمي", "أدبي"]
            gl.append((g, secs))
        out.append((sname, gl))
    return out


UNI = {
    "medicine": ("كلية الطب والعلوم الصحية", 6, {"قسم الطب البشري": ["الطب العام"], "قسم طب الأسنان": ["طب الأسنان"], "قسم الصيدلة": ["الصيدلة"],
                                                  "قسم التمريض": ["التمريض"], "قسم المختبرات الطبية": ["المختبرات الطبية"]}),
    "engineering": ("كلية الهندسة", 5, {"قسم الهندسة المدنية": ["الهندسة المدنية"], "قسم الهندسة المعمارية": ["الهندسة المعمارية"],
                                         "قسم الهندسة الكهربائية": ["هندسة القوى", "هندسة الاتصالات"], "قسم الهندسة الميكانيكية": ["الهندسة الميكانيكية"]}),
    "computer": ("كلية الحاسوب وتقنية المعلومات", 4, {"قسم علوم الحاسوب": ["علوم الحاسوب"], "قسم نظم المعلومات": ["نظم المعلومات"], "قسم هندسة البرمجيات": ["هندسة البرمجيات"]}),
    "education": ("كلية التربية", 4, {"قسم العلوم التربوية": ["تربية عامة"], "قسم اللغات": ["اللغة العربية", "اللغة الإنجليزية"], "قسم العلوم": ["الرياضيات", "الفيزياء", "الكيمياء", "الأحياء"]}),
    "commerce": ("كلية العلوم الإدارية والتجارة", 4, {"قسم المحاسبة": ["المحاسبة"], "قسم إدارة الأعمال": ["إدارة الأعمال"], "قسم الاقتصاد": ["الاقتصاد"]}),
    "sharia": ("كلية الشريعة والقانون", 4, {"قسم الشريعة": ["الشريعة الإسلامية"], "قسم القانون": ["القانون"]}),
    "arts": ("كلية الآداب", 4, {"قسم اللغة العربية": ["اللغة العربية وآدابها"], "قسم التاريخ": ["التاريخ"], "قسم الإعلام": ["الإعلام"]}),
    "science": ("كلية العلوم", 4, {"قسم الرياضيات": ["الرياضيات"], "قسم الفيزياء": ["الفيزياء"], "قسم الكيمياء": ["الكيمياء"], "قسم الأحياء": ["الأحياء"]}),
}
QURAN_TRACKS = ["مسار الحفظ", "مسار المراجعة", "مسار التلقين والتجويد"]


class SeedIn(BaseModel):
    template: str                                   # yemen | p6m3s3 | uni:<key> | quran
    sections: int = Field(default=0, ge=0, le=10)   # عدد الشُّعب لكل صف (مدرسة)
    split_secondary: bool = False                   # علمي/أدبي للثاني والثالث الثانوي (قالب اليمن)
    levels: int = Field(default=0, ge=0, le=8)      # تجاوز عدد المستويات (جامعة)


def _add(db, u, cache: dict, kind: str, name: str, parent: OrgUnit | None, counter: list) -> OrgUnit:
    key = (parent.id if parent else None, name)
    if key in cache:
        return cache[key]
    counter[0] += 1
    if counter[0] > MAX_SEED:
        raise HTTPException(422, "حجم القالب كبير؛ قلّل الخيارات")
    x = OrgUnit(institution_id=u.institution_id, kind=kind, name=name, parent_id=parent.id if parent else None, created_by=u.id)
    db.add(x)
    db.flush()
    x.path = (parent.path if parent else "/") + f"{x.id}/"
    cache[key] = x
    return x


@router.post("/seed")
def seed(b: SeedIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    _need(db, u, "units.manage")
    inst = _inst(db, u)
    cache = {(x.parent_id, x.name): x for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.status == "active")}
    cnt = [0]
    t = b.template
    _units_before = len(cache)
    if inst.type == "school" and t in ("yemen", "p6m3s3"):
        for sname, grades in _school(t, b.sections, b.split_secondary):
            st = _add(db, u, cache, "stage", sname, None, cnt)
            for g, secs in grades:
                gr = _add(db, u, cache, "grade", g, st, cnt)
                for sc in secs:
                    _add(db, u, cache, "section", sc, gr, cnt)
    elif inst.type in ("university", "college") and t.startswith("uni:"):
        key = t[4:]
        if key not in UNI:
            raise HTTPException(422, "كلية غير معروفة")
        fname, years, depts = UNI[key]
        years = b.levels or years
        parent = _add(db, u, cache, "faculty", fname, None, cnt) if inst.type == "university" else None
        for dname, specs in depts.items():
            d = _add(db, u, cache, "department", dname, parent, cnt)
            for sp in specs:
                s_ = _add(db, u, cache, "specialization", sp, d, cnt)
                for lv in range(years):
                    _add(db, u, cache, "level", f"المستوى {AR_ORD[lv]}", s_, cnt)
    elif inst.type == "quran" and t == "quran":
        for tr in QURAN_TRACKS:
            _add(db, u, cache, "track", tr, None, cnt)
    else:
        raise HTTPException(422, "القالب لا يناسب نوع المؤسسة")
    from .billing import check_limit
    check_limit(db, u, "units", cnt[0])                 # يُرفض القالب كله إن تجاوز حد الباقة (لم يُحفظ شيء بعد)
    db.commit()
    _audit(db, u, "org_unit", t, f"قالب هيكل: أُنشئ {cnt[0]} عنصراً", request)
    db.commit()
    return {"created": cnt[0]}


@router.get("/seed/templates")
def templates(u: User = Depends(org_user), db: Session = Depends(get_db)):
    t = _inst(db, u).type
    if t == "school":
        return {"rows": [{"id": "yemen", "label": "اليمن: التعليم الأساسي (1–9) + الثانوية (1–3)"}, {"id": "p6m3s3", "label": "ابتدائي 6 + متوسط 3 + ثانوي 3"}], "school": True}
    if t in ("university", "college"):
        return {"rows": [{"id": "uni:" + k, "label": v[0]} for k, v in UNI.items()], "school": False}
    if t == "quran":
        return {"rows": [{"id": "quran", "label": "مسارات: حفظ / مراجعة / تلقين وتجويد"}], "school": False}
    return {"rows": [], "school": False}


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
