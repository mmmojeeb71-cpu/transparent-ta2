"""قبول الطلاب: التقديم العام (بلا حساب) بوثائق، ومراجعة المخوَّلين داخل المؤسسة، وإنشاء حساب الطالب عند القبول.
العزل: الطلب يحمل institution_id وowner_id مستأجر المؤسسة؛ المراجعة محصورة بنطاق المراجِع؛ الوثائق لا تُقدَّم إلا لمن يملك صلاحية على الطلب."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import config as C
from . import storage
from .core import client, enqueue, get_db, log, lt, mail_html, rate, taken_msg, username_taken
from .database import AppDocument, Institution, OrgUnit, StudentApplication, User, UserUnit, now
from .institutions import MAIL_RE, STATUS_AR, TYPES, _base, _h, _invite, _read_docs, _store
from .org import ROLE_AR, _in_scope, _inst, _need, _scope_paths, _unit, org_user
from .security import hash_pw

pub = APIRouter(prefix="/api/join")
router = APIRouter(prefix="/api/org/admissions")

# الوحدة التي يتقدّم الطالب إليها حسب نوع المؤسسة
APPLY_KIND = {"school": "grade", "university": "specialization", "college": "specialization", "institute": "program", "quran": "track"}
FIELD_CAT = [  # (المفتاح، العنوان، النوع، الخيارات) — الأوضاع: 0 مخفي، 1 اختياري، 2 مطلوب
    ("name_en", "الاسم بالإنجليزية", "text", ""), ("birth_date", "تاريخ الميلاد", "date", ""), ("birth_place", "مكان الميلاد", "text", ""),
    ("gender", "الجنس", "select", "ذكر|أنثى"), ("nationality", "الجنسية", "text", ""), ("national_id", "رقم الهوية / الجواز", "text", ""),
    ("address", "عنوان السكن", "text", ""), ("city", "المدينة", "text", ""), ("emergency_phone", "هاتف للطوارئ", "tel", ""),
    ("guardian_relation", "صلة ولي الأمر", "text", ""), ("guardian_email", "بريد ولي الأمر", "email", ""), ("guardian_job", "وظيفة ولي الأمر", "text", ""),
    ("prev_grade", "آخر صف/مستوى أنهاه", "text", ""), ("prev_gpa", "المعدل / النسبة السابقة", "text", ""), ("prev_year", "سنة الانتهاء", "text", ""),
    ("blood_type", "فصيلة الدم", "select", "A+|A-|B+|B-|AB+|AB-|O+|O-"), ("health_notes", "ملاحظات صحية", "textarea", ""),
    ("special_needs", "احتياجات خاصة", "textarea", ""), ("siblings", "إخوة مسجلون في المؤسسة", "text", ""), ("transport", "يحتاج مواصلات", "select", "نعم|لا"),
]
CAT = {k: (lab, typ, opt) for k, lab, typ, opt in FIELD_CAT}
BASE_FIELDS = {"email": "البريد الإلكتروني", "phone": "الهاتف", "guardian_name": "اسم ولي الأمر", "guardian_phone": "هاتف ولي الأمر", "previous": "المدرسة/الجامعة السابقة"}
DEFAULT_SET = {"open": False, "required_docs": "", "min_docs": 1, "fields": {}, "questions": [], "photo": 0}


def _settings(inst: Institution) -> dict:
    try:
        return {**DEFAULT_SET, **json.loads(inst.settings or "{}")}
    except ValueError:
        return dict(DEFAULT_SET)


# ═════════ عام
@pub.get("/institutions")
def institutions(q: str = "", type: str = "", country: str = "", limit: int = 30, offset: int = 0, request: Request = None, db: Session = Depends(get_db)):
    rate(f"joinlist:{client(request)[0]}", 400, 600, "طلبات كثيرة، انتظر دقيقة ثم أعد المحاولة")
    qs = db.query(Institution).filter(Institution.status == "active")
    if type in TYPES:
        qs = qs.filter(Institution.type == type)
    if country:
        qs = qs.filter(Institution.country == country)
    if q:
        qs = qs.filter(Institution.name.ilike(f"%{q.strip()[:60]}%"))
    rows = [i for i in qs.order_by(Institution.name).offset(max(offset, 0)).limit(min(max(limit, 1), 200) * 2).all() if _settings(i)["open"]][:min(max(limit, 1), 200)]
    return {"rows": [{"id": i.id, "name": i.name, "type": TYPES.get(i.type, i.type), "tkey": i.type, "country": i.country, "city": i.city} for i in rows]}


@pub.get("/institutions/{iid}")
def institution(iid: int, request: Request, db: Session = Depends(get_db)):
    rate(f"joininfo:{client(request)[0]}", 60, 600, "طلبات كثيرة")
    i = db.get(Institution, iid)
    if not i or i.status != "active" or not _settings(i)["open"]:
        raise HTTPException(404, "المؤسسة غير متاحة للتقديم")
    st = _settings(i)
    kind = APPLY_KIND.get(i.type)
    units = db.query(OrgUnit).filter(OrgUnit.institution_id == i.id, OrgUnit.kind == kind, OrgUnit.status == "active").order_by(OrgUnit.path).limit(500).all()
    from .branding import get_brand
    br = get_brand(i)
    form = [{"key": k, "label": CAT[k][0], "type": CAT[k][1], "options": CAT[k][2].split("|") if CAT[k][2] else [], "mode": int(st["fields"].get(k, 0))}
            for k, *_ in FIELD_CAT if int(st["fields"].get(k, 0)) > 0]
    base = {k: int(st["fields"].get(k, 1)) for k in BASE_FIELDS}
    return {"id": i.id, "name": i.name, "type": TYPES.get(i.type, i.type), "country": i.country, "city": i.city, "required_docs": st["required_docs"],
            "min_docs": st["min_docs"], "units": [{"id": x.id, "name": x.name} for x in units], "form": form, "base": base, "photo": int(st.get("photo", 0)),
            "questions": [{"i": n, "q": q["q"], "req": int(q.get("req", 0))} for n, q in enumerate(st.get("questions", []))],
            "logo": br["logo"], "tagline": br["tagline"], "color": br["color"]}


@pub.post("/apply")
async def apply(request: Request, db: Session = Depends(get_db), institution_id: int = Form(...), unit_id: int = Form(0), name: str = Form(...),
                email: str = Form(""), phone: str = Form(""), guardian_name: str = Form(""), guardian_phone: str = Form(""), previous: str = Form(""),
                notes: str = Form(""), agree: str = Form(""), hp: str = Form(""), extra: str = Form("{}"), docs: list[UploadFile] = File(default=[]),
                photo: UploadFile | None = File(default=None)):
    ip, _ = client(request)
    rate(f"joinapp:{ip}", 6, 3600, "طلبات كثيرة من نفس الشبكة")
    if hp:
        return {"ok": True, "ref": "TTS-000000", "code": "x"}
    inst = db.get(Institution, institution_id)
    if not inst or inst.status != "active" or not _settings(inst)["open"]:
        raise HTTPException(403, "التقديم غير متاح لهذه المؤسسة")
    st = _settings(inst)
    email = email.strip().lower()
    if len(name.strip()) < 3:
        raise HTTPException(422, "اكتب الاسم الكامل")
    if email and not MAIL_RE.match(email):
        raise HTTPException(422, "البريد غير صالح")
    if not email and len(phone.strip()) < 6 and (int(st["fields"].get("email", 1)) or int(st["fields"].get("phone", 1))):
        raise HTTPException(422, "اكتب بريداً أو رقم هاتف للتواصل")
    if agree != "1":
        raise HTTPException(422, "يجب الموافقة على الشروط وسياسة الخصوصية")
    unit = None
    if unit_id:
        unit = db.query(OrgUnit).filter_by(id=unit_id, institution_id=inst.id, kind=APPLY_KIND.get(inst.type), status="active").first()
        if not unit:
            raise HTTPException(422, "اختيار غير صالح")
    # الحقول التي طلبتها المؤسسة
    try:
        ex = json.loads(extra or "{}")
        ex = ex if isinstance(ex, dict) else {}
    except ValueError:
        ex = {}
    base_vals = {"email": email, "phone": phone, "guardian_name": guardian_name, "guardian_phone": guardian_phone, "previous": previous}
    for k, lab in BASE_FIELDS.items():
        if int(st["fields"].get(k, 1)) == 2 and not str(base_vals[k]).strip():
            raise HTTPException(422, f"الحقل مطلوب: {lab}")
    details: dict = {}
    for k, lab, typ, opt in FIELD_CAT:
        mode = int(st["fields"].get(k, 0))
        if not mode:
            continue
        v = str(ex.get(k, "")).strip()[:300 if typ == "textarea" else 120]
        if mode == 2 and not v:
            raise HTTPException(422, f"الحقل مطلوب: {lab}")
        if v and typ == "select" and v not in opt.split("|"):
            raise HTTPException(422, f"قيمة غير صالحة: {lab}")
        if v and typ == "date" and not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise HTTPException(422, f"تاريخ غير صالح: {lab}")
        if v:
            details[k] = v
    answers = ex.get("q") if isinstance(ex.get("q"), dict) else {}
    for n, qq in enumerate(st.get("questions", [])):
        v = str(answers.get(str(n), "")).strip()[:400]
        if int(qq.get("req", 0)) and not v:
            raise HTTPException(422, f"السؤال مطلوب: {qq['q']}")
        if v:
            details["q:" + qq["q"][:80]] = v
    pmode = int(st.get("photo", 0))
    pfile = []
    if photo is not None and photo.filename:
        pfile = await _read_docs(db, [photo])
        if pfile[0][1] not in ("png", "jpg"):
            raise HTTPException(422, "الصورة الشخصية: PNG أو JPG")
    if pmode == 2 and not pfile:
        raise HTTPException(422, "ارفع صورتك الشخصية")
    files = await _read_docs(db, [d for d in docs if d and d.filename])
    if len(files) < int(st["min_docs"]):
        raise HTTPException(422, f"أرفق {st['min_docs']} وثيقة على الأقل")
    if email:
        rate(f"joinmail:{email}:{inst.id}", 3, 86400, "طلبات كثيرة لهذا البريد")
        if db.query(StudentApplication).filter(StudentApplication.institution_id == inst.id, StudentApplication.email == email,
                                               StudentApplication.status.in_(("review", "need_info"))).first():
            raise HTTPException(409, "لديك طلب قيد المراجعة. تابعه برقمه المرجعي.")
    ref, code = "TTS-" + secrets.token_hex(3).upper(), secrets.token_urlsafe(9)
    a = StudentApplication(ref=ref, code_hash=_h(code), institution_id=inst.id, owner_id=inst.admin_user_id, unit_id=unit.id if unit else None,
                           name=name.strip()[:120], email=email, phone=phone.strip()[:40], guardian_name=guardian_name.strip()[:120],
                           guardian_phone=guardian_phone.strip()[:40], previous=previous.strip()[:200], notes=notes.strip()[:500], ip=ip,
                           details=json.dumps(details, ensure_ascii=False))
    db.add(a)
    db.flush()
    if pfile:
        pfile = [("صورة شخصية — " + pfile[0][0], pfile[0][1], pfile[0][2], pfile[0][3])]
        _store(db, a.id, pfile, scope="student", doc_type="photo")
    _store(db, a.id, files, scope="student")
    db.commit()
    if email:
        enqueue(db, email, f"استلمنا طلب التحاقك — {ref}",
                mail_html("تم استلام طلبك", [("الرقم المرجعي", ref, True), ("رمز المتابعة", code, True), ("المؤسسة", inst.name)],
                          "احتفظ بالرقم والرمز لمتابعة الطلب.", level="verify", intro="ستراجع المؤسسة طلبك وتبلغك بالنتيجة.", button=("متابعة الطلب", f"{_base(request)}/join?ref={ref}")))
        db.commit()
    return {"ok": True, "ref": ref, "code": code}


class StatusIn(BaseModel):
    ref: str
    code: str


def _owned(db, ref: str, code: str) -> StudentApplication:
    a = db.query(StudentApplication).filter(StudentApplication.ref == ref.strip().upper()).first()
    if not a or not hmac.compare_digest(a.code_hash, _h(code.strip())):
        raise HTTPException(404, "الرقم المرجعي أو الرمز غير صحيح")
    return a


@pub.post("/status")
def status(b: StatusIn, request: Request, db: Session = Depends(get_db)):
    rate(f"joinstat:{client(request)[0]}", 20, 600, "محاولات كثيرة")
    a = _owned(db, b.ref, b.code)
    i = db.get(Institution, a.institution_id)
    return {"ref": a.ref, "label": STATUS_AR.get(a.status, a.status), "status": a.status, "institution": i.name if i else "", "name": a.name,
            "notes": a.review_notes if a.status in ("rejected", "need_info") else "", "created": lt(a.created_at), "updated": lt(a.updated_at),
            "can_add_docs": a.status in ("review", "need_info")}


@pub.post("/docs")
async def add_docs(request: Request, db: Session = Depends(get_db), ref: str = Form(...), code: str = Form(...), docs: list[UploadFile] = File(default=[])):
    rate(f"joindocs:{client(request)[0]}", 10, 3600, "محاولات كثيرة")
    a = _owned(db, ref, code)
    if a.status not in ("review", "need_info"):
        raise HTTPException(400, "لا يمكن إضافة وثائق")
    have = db.query(AppDocument).filter_by(scope="student", app_id=a.id).count()
    files = await _read_docs(db, [d for d in docs if d and d.filename], have)
    if not files:
        raise HTTPException(422, "اختر ملفاً")
    _store(db, a.id, files, scope="student")
    if a.status == "need_info":
        a.status = "review"
    a.updated_at = now()
    db.commit()
    return {"ok": True}


# ═════════ مراجعة المؤسسة
def _adict(a: StudentApplication, unit_name: str, docs=None):
    d = {"ref": a.ref, "name": a.name, "email": a.email, "phone": a.phone, "guardian": a.guardian_name, "guardian_phone": a.guardian_phone, "previous": a.previous,
         "notes": a.notes, "unit_id": a.unit_id, "unit": unit_name, "status": a.status, "label": STATUS_AR.get(a.status, a.status), "review_notes": a.review_notes,
         "internal": a.internal_notes, "created": lt(a.created_at), "user_id": a.user_id}
    try:
        dj = json.loads(a.details or "{}")
    except ValueError:
        dj = {}
    d["details"] = [[(CAT[k][0] if k in CAT else k[2:] if k.startswith("q:") else k), v] for k, v in dj.items()]
    if docs is not None:
        d["docs"] = [{"id": x.id, "name": x.orig_name, "size": x.size, "sha256": x.sha256[:12]} for x in docs]
    return d


def _visible(db, u: User, paths, a: StudentApplication) -> bool:
    if a.institution_id != u.institution_id:
        return False
    if paths is None:
        return True
    return bool(a.unit_id) and _in_scope(paths, db.get(OrgUnit, a.unit_id))


def _get(db, u: User, ref: str, paths) -> StudentApplication:
    a = db.query(StudentApplication).filter(StudentApplication.ref == ref).first()
    if not a or not _visible(db, u, paths, a):
        raise HTTPException(404, "الطلب غير موجود")
    return a


@router.get("")
def listing(status: str = "", q: str = "", limit: int = 30, offset: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "admissions.manage")
    paths = _scope_paths(db, u)
    qs = db.query(StudentApplication).filter(StudentApplication.institution_id == u.institution_id)
    if paths is not None:
        ok_units = [x.id for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id) if _in_scope(paths, x)]
        qs = qs.filter(StudentApplication.unit_id.in_(ok_units or [0]))
    if status:
        qs = qs.filter(StudentApplication.status == status)
    if q:
        like = f"%{q.strip()[:60]}%"
        qs = qs.filter((StudentApplication.name.ilike(like)) | (StudentApplication.ref.ilike(like)) | (StudentApplication.email.ilike(like)))
    total = qs.count()
    rows = qs.order_by(StudentApplication.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    names = {x.id: x.name for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id)}
    return {"total": total, "rows": [_adict(a, names.get(a.unit_id, "")) for a in rows]}


@router.get("/settings")
def get_settings(u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    return {**_settings(_inst(db, u)), "catalog": [{"key": k, "label": lab} for k, lab, *_ in FIELD_CAT], "base": BASE_FIELDS}


class SettingsIn(BaseModel):
    open: bool = False
    required_docs: str = Field(default="", max_length=800)
    min_docs: int = Field(default=1, ge=0, le=10)
    fields: dict[str, int] = {}
    questions: list[dict] = []
    photo: int = Field(default=0, ge=0, le=2)


@router.put("/settings")
def put_settings(b: SettingsIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "للمالك والمدير فقط")
    i = _inst(db, u)
    fields = {k: max(0, min(2, int(v))) for k, v in b.fields.items() if k in CAT or k in BASE_FIELDS}
    qs_ = [{"q": str(q.get("q", "")).strip()[:120], "req": 1 if q.get("req") else 0} for q in b.questions[:10] if str(q.get("q", "")).strip()]
    i.settings = json.dumps({"open": b.open, "required_docs": b.required_docs.strip(), "min_docs": b.min_docs, "fields": fields, "questions": qs_, "photo": b.photo}, ensure_ascii=False)
    db.commit()
    log(db, "org_unit", "info", u, target=i.name, detail="إعدادات القبول", request=request, owner=u.owner_id)
    db.commit()
    return {"ok": True}


@router.get("/{ref}")
def detail(ref: str, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "admissions.manage")
    a = _get(db, u, ref, _scope_paths(db, u))
    un = db.get(OrgUnit, a.unit_id) if a.unit_id else None
    return _adict(a, un.name if un else "", db.query(AppDocument).filter_by(scope="student", app_id=a.id).order_by(AppDocument.id).all())


@router.get("/docs/{did}")
def doc(did: int, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "admissions.manage")
    d = db.get(AppDocument, did)
    a = db.get(StudentApplication, d.app_id) if d and d.scope == "student" else None
    if not a or not _visible(db, u, _scope_paths(db, u), a):
        raise HTTPException(404, "غير موجود")
    log(db, "inst_doc_view", "info", u, target=d.orig_name, detail=f"وثيقة طلب {a.ref}", request=request, owner=u.owner_id)
    url = storage.signed_url(d.key, d.orig_name)
    if url:
        return RedirectResponse(url, status_code=302)
    from pathlib import Path
    f = C.UPLOAD_DIR / Path(d.key).name
    if not f.exists():
        raise HTTPException(404, "الملف غير موجود")
    return Response(f.read_bytes(), media_type=d.mime or "application/octet-stream",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(d.orig_name), "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


class ReviewIn(BaseModel):
    action: str
    notes: str = Field(default="", max_length=600)
    internal: str = Field(default="", max_length=2000)
    unit_id: int | None = None                  # وحدة القبول النهائية (إن اختلفت عن المطلوبة)
    username: str = ""                          # عند عدم وجود بريد


@router.post("/{ref}/review")
def review(ref: str, b: ReviewIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _need(db, u, "admissions.manage")
    paths = _scope_paths(db, u)
    a = _get(db, u, ref, paths)
    if a.status == "approved":
        raise HTTPException(400, "الطلب مقبول مسبقاً")
    if b.action not in ("approve", "reject", "need_info"):
        raise HTTPException(400, "إجراء غير صالح")
    if b.action != "approve" and len(b.notes.strip()) < 3:
        raise HTTPException(422, "اكتب السبب أو المطلوب (يراه مقدم الطلب)")
    if b.internal:
        a.internal_notes = (a.internal_notes + "\n" if a.internal_notes else "") + f"[{lt(now())}] {b.internal.strip()}"
    a.reviewed_by, a.reviewed_at, a.updated_at = u.id, now(), now()
    inst = _inst(db, u)
    out = {}
    if b.action == "approve":
        unit = _unit(db, u, b.unit_id or a.unit_id, paths) if (b.unit_id or a.unit_id) else None
        if unit is None and paths is not None:
            raise HTTPException(422, "حدّد الوحدة التي يُقبل فيها الطالب")
        from .billing import check_limit
        check_limit(db, u, "students", 1)
        uname, temp, st_ = "", "", "active"
        if a.email:
            uname, st_, pw = "inv-" + secrets.token_hex(6), "invited", secrets.token_urlsafe(24)
        else:
            import re
            uname = b.username.strip().lower()
            if not re.match(r"^[a-z0-9_.]{3,32}$", uname):
                raise HTTPException(422, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو .")
            if username_taken(uname):
                raise HTTPException(409, taken_msg(uname))
            temp = pw = secrets.token_urlsafe(9)
        s = User(username=uname, name=a.name, email=a.email, role="student", kind=ROLE_AR["student"], institution=inst.display_name, institution_id=inst.id,
                 inst_role="student", status=st_, pw_hash=hash_pw(pw), owner_id=inst.admin_user_id)
        db.add(s)
        db.flush()
        from sqlalchemy import delete
        db.execute(delete(UserUnit).where(UserUnit.user_id == s.id))          # بقايا يتيمة تسبب تعارض المفتاح الفريد
        if unit:
            db.add(UserUnit(institution_id=inst.id, user_id=s.id, unit_id=unit.id, role="member"))
        a.status, a.user_id, a.review_notes = "approved", s.id, b.notes.strip()
        db.commit()
        if a.email:
            _invite(db, request, inst, s, a.email, "student")
        out = {"username": uname if temp else "", "temp_password": temp, "invited": bool(a.email)}
    else:
        a.status, a.review_notes = ("rejected" if b.action == "reject" else "need_info"), b.notes.strip()
        db.commit()
        if a.email:
            enqueue(db, a.email, f"بخصوص طلب التحاقك {a.ref}: {STATUS_AR[a.status]}",
                    mail_html("تحديث على طلبك", [("الرقم المرجعي", a.ref, True), ("الحالة", STATUS_AR[a.status]), ("الملاحظة", a.review_notes)],
                              "يمكنك متابعة الطلب وإضافة وثائق من صفحة المتابعة.", level="verify" if b.action == "need_info" else "danger"))
    log(db, "org_user", "info", u, target=a.ref, detail=f"قبول طلب: {b.action}", request=request, owner=u.owner_id)
    db.commit()
    return {**_adict(a, ""), **out}
