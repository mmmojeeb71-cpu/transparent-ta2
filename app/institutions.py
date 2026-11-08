"""بوابة المؤسسات (المرحلة 1): تسجيل مؤسسة بوثائق إثبات، متابعة الحالة، مراجعة الإدارة العامة (قبول/رفض/استكمال)،
دعوة تفعيل مؤقتة لمدير المؤسسة، وإيقاف/تفعيل المؤسسة.
الأمان: الملفات تُفحص بالبصمة الثنائية (لا بالامتداد فقط) وتُخزَّن بمفاتيح عشوائية خاصة ولا تُقدَّم إلا لمدير النظام؛
الرمز السري لمتابعة الطلب والدعوة يُخزَّنان مُجزَّأين (HMAC) ولا يُسجَّلان؛ نقاط التسجيل بحدود معدل وحقل فخ للروبوتات."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import config as C
from . import storage
from .core import client, enqueue, get_db, log, lt, mail_html, rate, set_setting, setting, super_only, username_taken
from .database import AppDocument, Institution, Invitation, InstApplication, User, now
from .security import hash_pw

router = APIRouter()
S = Depends(super_only)

TYPES = {"school": "مدرسة", "university": "جامعة", "college": "كلية", "institute": "معهد", "quran": "مدرسة تحفيظ قرآن"}
REQUIRED_HINT = {
    "school": "ترخيص المدرسة أو خطاب رسمي من الجهة المشرفة (وزارة/إدارة تعليم) باسم المدرسة",
    "university": "ترخيص الجامعة أو قرار الاعتماد الرسمي، وخطاب تفويض لمقدم الطلب",
    "college": "قرار إنشاء الكلية أو خطاب رسمي من الجامعة التابعة لها، وخطاب تفويض لمقدم الطلب",
    "institute": "ترخيص المعهد أو السجل التجاري/التعليمي، وخطاب تفويض لمقدم الطلب",
    "quran": "ترخيص الجهة المشرفة على التحفيظ أو خطاب رسمي من إدارة الأوقاف/الجمعية، وهوية المسؤول",
}
COUNTRIES = ["اليمن", "السعودية", "مصر", "الإمارات", "الكويت", "قطر", "البحرين", "عُمان", "العراق", "الأردن", "فلسطين", "لبنان",
             "سوريا", "السودان", "ليبيا", "تونس", "الجزائر", "المغرب", "موريتانيا", "الصومال", "جيبوتي", "جزر القمر",
             "تركيا", "باكستان", "فرنسا", "إسبانيا", "روسيا", "الصين", "المملكة المتحدة", "الولايات المتحدة", "دولة أخرى"]
STATUS_AR = {"review": "قيد المراجعة", "need_info": "مطلوب استكمال بيانات", "approved": "مقبول", "rejected": "مرفوض", "cancelled": "ملغي"}
POLICY_DEFAULTS = {"inst_doc_types": "pdf,jpg,png,webp", "inst_doc_max_mb": "5", "inst_doc_max_count": "6", "inst_reg_open": "1"}
MAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USER_RE = re.compile(r"^[a-z0-9_.]{3,32}$")
MAGIC = {"pdf": (b"%PDF-", "application/pdf"), "png": (b"\x89PNG\r\n\x1a\n", "image/png"), "jpg": (b"\xff\xd8\xff", "image/jpeg")}
INVITE_DAYS = 7


def pol(db, key: str) -> str:
    v = setting(db, key, None)
    return v if v not in (None, "") else POLICY_DEFAULTS[key]


def _h(v: str) -> str:
    return hmac.new(C.APP_SECRET.encode(), v.encode(), hashlib.sha256).hexdigest()


def _kind_of(data: bytes) -> tuple[str, str] | None:
    for ext, (sig, mime) in MAGIC.items():
        if data.startswith(sig):
            return ext, mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


async def _read_docs(db, files: list[UploadFile], already: int = 0) -> list[tuple[str, str, str, bytes]]:
    allowed = {x.strip().lower().lstrip(".") for x in pol(db, "inst_doc_types").split(",") if x.strip()}
    if "jpeg" in allowed:
        allowed.add("jpg")
    cap = max(1, min(int(pol(db, "inst_doc_max_mb") or 5), 25)) * 1024 * 1024
    mx = max(1, min(int(pol(db, "inst_doc_max_count") or 6), 20))
    files = [f for f in (files or []) if f and f.filename]
    if already + len(files) > mx:
        raise HTTPException(422, f"الحد الأقصى {mx} وثائق للطلب")
    out = []
    for f in files:
        data = await f.read(cap + 1)
        if len(data) > cap:
            raise HTTPException(413, f"الملف «{f.filename[:40]}» أكبر من {cap // 1048576}MB")
        k = _kind_of(data)
        if not k or k[0] not in allowed:
            raise HTTPException(422, "نوع الملف غير مسموح. المسموح: " + "، ".join(sorted(allowed)))
        out.append((re.sub(r"[^\w.\- ]", "_", f.filename)[:120], k[0], k[1], data))
    return out


def _store(db, app_id: int, docs, scope="inst", doc_type="proof"):
    for name, ext, mime, data in docs:
        key = f"idoc-{secrets.token_hex(16)}.{ext}"
        storage.save(key, data)
        db.add(AppDocument(scope=scope, app_id=app_id, doc_type=doc_type, orig_name=name, mime=mime, size=len(data),
                           sha256=hashlib.sha256(data).hexdigest(), key=key))


def _base(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


# ═════════════ عام (بلا تسجيل دخول)
@router.get("/api/inst/meta")
def meta(db: Session = Depends(get_db)):
    return {"open": C.MODE == "cloud" and pol(db, "inst_reg_open") != "0", "types": TYPES, "hints": REQUIRED_HINT, "countries": COUNTRIES,
            "doc_types": pol(db, "inst_doc_types"), "doc_max_mb": int(pol(db, "inst_doc_max_mb")), "doc_max_count": int(pol(db, "inst_doc_max_count"))}


@router.post("/api/inst/apply")
async def apply(request: Request, db: Session = Depends(get_db), type: str = Form(...), name: str = Form(...), display_name: str = Form(""),
                country: str = Form(...), city: str = Form(""), address: str = Form(""), website: str = Form(""),
                contact_name: str = Form(...), contact_title: str = Form(""), email: str = Form(...), phone: str = Form(""),
                expected_students: int = Form(0), expected_staff: int = Form(0), plan_wanted: str = Form(""),
                lat: float = Form(...), lng: float = Form(...),
                hp: str = Form(""), agree: str = Form(""), docs: list[UploadFile] = File(default=[])):
    if C.MODE != "cloud" or pol(db, "inst_reg_open") == "0":
        raise HTTPException(403, "تسجيل المؤسسات مغلق حالياً")
    ip, _ = client(request)
    rate(f"instreg:{ip}", 4, 3600, "طلبات كثيرة من نفس الشبكة، حاول لاحقاً")
    if hp:
        return {"ok": True, "ref": "TTI-000000", "code": "x"}                 # روبوت: نجاح شكلي بلا أثر
    email = email.strip().lower()
    if type not in TYPES:
        raise HTTPException(422, "نوع المؤسسة غير صالح")
    if len(name.strip()) < 3 or len(contact_name.strip()) < 3:
        raise HTTPException(422, "اكتب الاسم الرسمي واسم المسؤول")
    if not MAIL_RE.match(email):
        raise HTTPException(422, "البريد الإلكتروني غير صالح")
    if country not in COUNTRIES:
        raise HTTPException(422, "اختر الدولة")
    if agree != "1":
        raise HTTPException(422, "يجب الموافقة على الشروط وسياسة الخصوصية")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (abs(lat) < 0.001 and abs(lng) < 0.001):
        raise HTTPException(422, "حدّد موقع المؤسسة على الخريطة")
    if not [d for d in docs if d and d.filename]:
        raise HTTPException(422, "أرفق وثيقة إثبات واحدة على الأقل")
    rate(f"instmail:{email}", 3, 86400, "طلبات كثيرة لهذا البريد")
    for old in db.query(InstApplication).filter(InstApplication.email == email, InstApplication.status.in_(("review", "need_info"))).all():
        old.status, old.updated_at = "cancelled", now()           # طلب جديد يحل محل القديم بدل منع المتقدم
        old.internal_notes = (old.internal_notes + "\n" if old.internal_notes else "") + f"[{lt(now())}] استُبدل بطلب أحدث من المتقدم نفسه"
    files = await _read_docs(db, docs)
    ref, code = "TTI-" + secrets.token_hex(3).upper(), secrets.token_urlsafe(9)
    a = InstApplication(ref=ref, code_hash=_h(code), type=type, name=name.strip()[:200], display_name=(display_name or name).strip()[:120],
                        country=country, city=city.strip()[:80], address=address.strip()[:250], website=website.strip()[:200],
                        contact_name=contact_name.strip()[:120], contact_title=contact_title.strip()[:80], email=email, phone=phone.strip()[:40],
                        expected_students=max(0, min(expected_students, 10_000_000)), expected_staff=max(0, min(expected_staff, 1_000_000)),
                        plan_wanted=plan_wanted.strip()[:40], ip=ip, lat=round(lat, 6), lng=round(lng, 6))
    db.add(a)
    db.flush()
    _store(db, a.id, files)
    db.commit()
    enqueue(db, email, f"استلمنا طلب تسجيل مؤسستك — {ref}",
            mail_html("تم استلام طلبك", [("الرقم المرجعي", ref, True), ("رمز المتابعة", code, True), ("المؤسسة", a.name)],
                      "احتفظ بالرقم المرجعي والرمز لمتابعة حالة الطلب. لا نطلب كلمة سر في أي رسالة.", level="verify",
                      intro="سنراجع الوثائق ونبلغك بالنتيجة على هذا البريد.", button=("متابعة الطلب", f"{_base(request)}/institutions?ref={ref}")))
    for sup in db.query(User).filter(User.role == "super").all():
        from .notify import notify
        notify(db, sup.id, "طلب تسجيل مؤسسة جديد " + ref, a.name, "system", "/super", dedupe="inst-new-" + ref)
    log(db, "inst_apply", "info", None, ref, f"{TYPES[type]} — {a.name}", request, owner=None)
    db.commit()
    return {"ok": True, "ref": ref, "code": code}


class StatusIn(BaseModel):
    ref: str
    code: str


def _owned(db, ref: str, code: str) -> InstApplication:
    a = db.query(InstApplication).filter(InstApplication.ref == ref.strip().upper()).first()
    if not a or not hmac.compare_digest(a.code_hash, _h(code.strip())):
        raise HTTPException(404, "الرقم المرجعي أو الرمز غير صحيح")
    return a


@router.post("/api/inst/status")
def status(b: StatusIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"inststat:{ip}", 20, 600, "محاولات كثيرة، حاول بعد قليل")
    a = _owned(db, b.ref, b.code)
    docs = db.query(AppDocument).filter_by(scope="inst", app_id=a.id).count()
    return {"ref": a.ref, "status": a.status, "label": STATUS_AR.get(a.status, a.status), "notes": a.review_notes if a.status in ("rejected", "need_info") else "",
            "name": a.name, "type": TYPES.get(a.type, a.type), "created": lt(a.created_at), "updated": lt(a.updated_at), "docs": docs,
            "can_add_docs": a.status in ("review", "need_info")}


@router.post("/api/inst/docs")
async def add_docs(request: Request, db: Session = Depends(get_db), ref: str = Form(...), code: str = Form(...), docs: list[UploadFile] = File(default=[])):
    ip, _ = client(request)
    rate(f"instdocs:{ip}", 10, 3600, "محاولات كثيرة")
    a = _owned(db, ref, code)
    if a.status not in ("review", "need_info"):
        raise HTTPException(400, "لا يمكن إضافة وثائق لهذا الطلب")
    have = db.query(AppDocument).filter_by(scope="inst", app_id=a.id).count()
    files = await _read_docs(db, docs, have)
    if not files:
        raise HTTPException(422, "اختر ملفاً")
    _store(db, a.id, files)
    if a.status == "need_info":
        a.status = "review"
    a.updated_at = now()
    db.commit()
    return {"ok": True}


# ═════════════ دعوة التفعيل
def _invite(db, request: Request, inst: Institution, user: User, email: str, role="owner") -> str:
    """دعوة واحدة فقط: ضغطة مزدوجة/إعادة طلب خلال دقيقة لا ترسل رسالة ثانية؛ وإعادة الإرسال بعد ذلك تُبطل الرمز السابق وترسل رمزاً جديداً."""
    if db.query(Invitation.id).filter(Invitation.user_id == user.id, Invitation.accepted_at == None,                # noqa: E711
                                      Invitation.created_at > now() - timedelta(seconds=60)).first():
        return ""
    tok = secrets.token_urlsafe(32)
    db.query(Invitation).filter(Invitation.user_id == user.id, Invitation.accepted_at == None).delete(synchronize_session=False)  # noqa: E711
    db.add(Invitation(email=email, institution_id=inst.id, user_id=user.id, inst_role=role, token_hash=_h(tok),
                      expires_at=now() + timedelta(days=INVITE_DAYS)))
    db.commit()
    url = f"{_base(request)}/institutions?invite={tok}"
    from .org import ROLE_AR
    owner = role == "owner"
    enqueue(db, email, (f"تمت الموافقة على مؤسستك — فعّل حساب المدير ({inst.display_name})" if owner else f"دعوة للانضمام إلى {inst.display_name}"),
            mail_html("تمت الموافقة على مؤسستك" if owner else "دعوة للانضمام", [("المؤسسة", inst.name), ("الدور", ROLE_AR.get(role, role))],
                      f"الرابط صالح {INVITE_DAYS} أيام ويُستخدم مرة واحدة. اختر فيه اسم المستخدم وكلمة السر بنفسك.", level="verify",
                      intro="اضغط الزر لتفعيل حسابك.", button=("تفعيل الحساب", url)), dedupe_s=0)
    return url


def _inv(db, tok: str) -> Invitation:
    inv = db.query(Invitation).filter(Invitation.token_hash == _h(tok)).first() if tok and len(tok) > 20 else None
    if not inv or inv.accepted_at or inv.expires_at < now():
        raise HTTPException(400, "رابط الدعوة غير صالح أو منتهٍ")
    return inv


@router.get("/api/inst/invite")
def invite_info(t: str, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"instinv:{ip}", 30, 600, "محاولات كثيرة")
    inv = _inv(db, t)
    inst = db.get(Institution, inv.institution_id)
    return {"institution": inst.name if inst else "", "email": inv.email}


class AcceptIn(BaseModel):
    t: str
    username: str
    password: str = Field(min_length=10, max_length=128)


@router.post("/api/inst/accept")
def accept(b: AcceptIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"instacc:{ip}", 10, 600, "محاولات كثيرة")
    inv = _inv(db, b.t)
    uname = b.username.strip().lower()
    if not USER_RE.match(uname) or uname in (C.ADMIN_USER, C.SUPER_USER, "admin", "root", "owner", "super", "system"):
        raise HTTPException(422, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو .")
    if b.password.lower() == uname:
        raise HTTPException(422, "كلمة السر لا تطابق اسم المستخدم")
    if username_taken(uname):
        raise HTTPException(409, "اسم المستخدم مستخدم، اختر غيره")
    u = db.get(User, inv.user_id)
    inst = db.get(Institution, inv.institution_id)
    if not u or not inst or inst.status != "active":
        raise HTTPException(400, "المؤسسة غير متاحة")
    u.username, u.pw_hash, u.status, u.token = uname, hash_pw(b.password), "active", ""
    inv.accepted_at = now()
    db.commit()
    log(db, "inst_activate", "info", u, inst.name, "تفعيل حساب مدير المؤسسة", request, owner=None)
    return {"ok": True}


# ═════════════ مدير النظام
def _adict(a: InstApplication, docs=None):
    d = {"ref": a.ref, "type": TYPES.get(a.type, a.type), "type_key": a.type, "name": a.name, "display_name": a.display_name, "country": a.country,
         "city": a.city, "address": a.address, "website": a.website, "contact": a.contact_name, "title": a.contact_title, "email": a.email,
         "phone": a.phone, "students": a.expected_students, "staff": a.expected_staff, "plan": a.plan_wanted, "status": a.status,
         "label": STATUS_AR.get(a.status, a.status), "notes": a.review_notes, "internal": a.internal_notes, "created": lt(a.created_at),
         "updated": lt(a.updated_at), "institution_id": a.institution_id, "lat": a.lat, "lng": a.lng}
    if docs is not None:
        d["docs"] = [{"id": x.id, "name": x.orig_name, "mime": x.mime, "size": x.size, "sha256": x.sha256[:12]} for x in docs]
    return d


@router.get("/api/super/inst/applications")
def apps(status: str = "", type: str = "", q: str = "", limit: int = 30, offset: int = 0, db: Session = Depends(get_db), _=S):
    qs = db.query(InstApplication)
    if status:
        qs = qs.filter(InstApplication.status == status)
    if type:
        qs = qs.filter(InstApplication.type == type)
    if q:
        like = f"%{q.strip()[:60]}%"
        qs = qs.filter((InstApplication.name.ilike(like)) | (InstApplication.email.ilike(like)) | (InstApplication.ref.ilike(like)))
    total = qs.count()
    rows = qs.order_by(InstApplication.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    pending = db.query(InstApplication).filter(InstApplication.status == "review").count()
    return {"total": total, "pending": pending, "rows": [_adict(a) for a in rows]}


@router.get("/api/super/inst/applications/{ref}")
def app_detail(ref: str, db: Session = Depends(get_db), _=S):
    a = db.query(InstApplication).filter(InstApplication.ref == ref).first()
    if not a:
        raise HTTPException(404, "غير موجود")
    return _adict(a, db.query(AppDocument).filter_by(scope="inst", app_id=a.id).order_by(AppDocument.id).all())


@router.get("/api/super/inst/docs/{did}")
def doc_download(did: int, request: Request, db: Session = Depends(get_db), me=S):
    d = db.get(AppDocument, did)
    if not d:
        raise HTTPException(404, "غير موجود")
    log(db, "inst_doc_view", "info", me, d.orig_name, f"وثيقة طلب #{d.app_id}", request, owner=None)
    url = storage.signed_url(d.key, d.orig_name)
    if url:
        return RedirectResponse(url, status_code=302)
    from pathlib import Path
    f = C.UPLOAD_DIR / Path(d.key).name
    if not f.exists():
        raise HTTPException(404, "الملف غير موجود على الخادم")
    from urllib.parse import quote
    return Response(f.read_bytes(), media_type=d.mime or "application/octet-stream",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(d.orig_name), "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "no-store"})


class ReviewIn(BaseModel):
    action: str                                            # approve | reject | need_info
    notes: str = Field(default="", max_length=600)
    internal: str = Field(default="", max_length=2000)


@router.post("/api/super/inst/applications/{ref}/review")
def review(ref: str, b: ReviewIn, request: Request, db: Session = Depends(get_db), me=S):
    a = db.query(InstApplication).filter(InstApplication.ref == ref).first()
    if not a:
        raise HTTPException(404, "غير موجود")
    if a.status in ("approved", "cancelled"):
        raise HTTPException(400, "الطلب مغلق")
    if b.action not in ("approve", "reject", "need_info"):
        raise HTTPException(400, "إجراء غير صالح")
    if b.action in ("reject", "need_info") and len(b.notes.strip()) < 3:
        raise HTTPException(422, "اكتب السبب أو المطلوب استكماله (يراه مقدم الطلب)")
    if b.internal:
        a.internal_notes = (a.internal_notes + "\n" if a.internal_notes else "") + f"[{lt(now())}] {b.internal.strip()}"
    a.reviewed_by, a.reviewed_at, a.updated_at = me.id, now(), now()
    if b.action == "approve":
        if db.query(User).filter(User.email == a.email, User.institution_id != None, User.inst_role == "owner").first():       # noqa: E711
            raise HTTPException(409, "هذا البريد مدير لمؤسسة أخرى")
        inst = Institution(name=a.name, display_name=a.display_name, type=a.type, country=a.country, city=a.city, address=a.address,
                           website=a.website, status="active", approved_by=me.id, approved_at=now(), lat=a.lat, lng=a.lng)
        db.add(inst)
        db.flush()
        u = User(username="inv-" + secrets.token_hex(6), email=a.email, name=a.contact_name, role="teacher", kind="مدير مؤسسة",
                 institution=a.display_name, institution_id=inst.id, inst_role="owner", status="invited", pw_hash=hash_pw(secrets.token_urlsafe(24)),
                 created_ip=a.ip)
        db.add(u)
        db.flush()
        u.owner_id = u.id
        inst.admin_user_id = u.id
        a.status, a.institution_id, a.review_notes = "approved", inst.id, b.notes.strip()
        db.commit()
        invite_url = _invite(db, request, inst, u, a.email)
    else:
        invite_url = ""
        a.status, a.review_notes = ("rejected" if b.action == "reject" else "need_info"), b.notes.strip()
        db.commit()
        enqueue(db, a.email, f"بخصوص طلب مؤسستك {a.ref}: {STATUS_AR[a.status]}",
                mail_html("تحديث على طلبك", [("الرقم المرجعي", a.ref, True), ("الحالة", STATUS_AR[a.status]), ("الملاحظة", a.review_notes)],
                          "يمكنك متابعة الطلب وإضافة وثائق من صفحة المتابعة.", level="verify" if b.action == "need_info" else "danger"))
    log(db, "inst_review", "warn", me, a.ref, f"{b.action}: {a.name}", request, owner=None)
    db.commit()
    return {**_adict(a), "invite_url": invite_url}


@router.get("/api/super/inst/list")
def institutions(status: str = "", q: str = "", limit: int = 30, offset: int = 0, db: Session = Depends(get_db), _=S):
    qs = db.query(Institution)
    if status:
        qs = qs.filter(Institution.status == status)
    if q:
        qs = qs.filter(Institution.name.ilike(f"%{q.strip()[:60]}%"))
    total = qs.count()
    rows = qs.order_by(Institution.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    return {"total": total, "rows": [{"id": i.id, "name": i.name, "type": TYPES.get(i.type, i.type), "country": i.country, "city": i.city, "status": i.status,
                                      "reason": i.status_reason, "approved": lt(i.approved_at) if i.approved_at else "",
                                      "users": db.query(User).filter(User.institution_id == i.id).count()} for i in rows]}


class InstStatusIn(BaseModel):
    status: str
    reason: str = Field(default="", max_length=300)


@router.put("/api/super/inst/{iid}/status")
def inst_status(iid: int, b: InstStatusIn, request: Request, db: Session = Depends(get_db), me=S):
    i = db.get(Institution, iid)
    if not i or b.status not in ("active", "suspended"):
        raise HTTPException(400, "طلب غير صالح")
    if b.status == "suspended" and len(b.reason.strip()) < 3:
        raise HTTPException(422, "اكتب سبب الإيقاف")
    i.status, i.status_reason = b.status, b.reason.strip() if b.status == "suspended" else ""
    if b.status == "suspended":                                                       # إنهاء الجلسات الحالية فوراً دون حذف أي بيانات
        db.query(User).filter((User.institution_id == i.id) | (User.owner_id == i.admin_user_id)).update({"token": ""}, synchronize_session=False)
    db.commit()
    from . import cache
    cache.drop(f"inststat:{i.id}")
    cache.drop(f"instown:{i.admin_user_id}")
    log(db, "inst_status", "high", me, i.name, f"{b.status}: {b.reason}", request, owner=None)
    db.commit()
    return {"ok": True}


@router.post("/api/super/inst/{iid}/resend-invite")
def resend_invite(iid: int, request: Request, db: Session = Depends(get_db), me=S):
    i = db.get(Institution, iid)
    u = db.get(User, i.admin_user_id) if i and i.admin_user_id else None
    if not u or u.status != "invited":
        raise HTTPException(400, "الحساب مفعّل مسبقاً أو غير موجود")
    _invite(db, request, i, u, u.email)
    return {"ok": True}


@router.get("/api/super/inst/policy")
def get_policy(db: Session = Depends(get_db), _=S):
    return {k: pol(db, k) for k in POLICY_DEFAULTS}


class PolicyIn(BaseModel):
    inst_doc_types: str = "pdf,jpg,png,webp"
    inst_doc_max_mb: int = Field(default=5, ge=1, le=25)
    inst_doc_max_count: int = Field(default=6, ge=1, le=20)
    inst_reg_open: bool = True


@router.put("/api/super/inst/policy")
def put_policy(b: PolicyIn, request: Request, db: Session = Depends(get_db), me=S):
    types = [x.strip().lower().lstrip(".") for x in b.inst_doc_types.split(",") if x.strip()]
    if not types or any(t not in ("pdf", "jpg", "jpeg", "png", "webp") for t in types):
        raise HTTPException(422, "الأنواع المسموحة: pdf, jpg, png, webp")
    for k, v in (("inst_doc_types", ",".join(types)), ("inst_doc_max_mb", b.inst_doc_max_mb), ("inst_doc_max_count", b.inst_doc_max_count),
                 ("inst_reg_open", "1" if b.inst_reg_open else "0")):
        set_setting(db, k, v, owner=None)
    log(db, "platform_settings", "info", me, "institutions", "سياسة تسجيل المؤسسات", request, owner=None)
    return {"ok": True}
