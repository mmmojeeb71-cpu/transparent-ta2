"""بوابة المؤسسات (المرحلة 1): تسجيل مؤسسة بوثائق إثبات، متابعة الحالة، مراجعة الإدارة العامة (قبول/رفض/استكمال)،
دعوة تفعيل مؤقتة لمدير المؤسسة، وإيقاف/تفعيل المؤسسة.
الأمان: الملفات تُفحص بالبصمة الثنائية (لا بالامتداد فقط) وتُخزَّن بمفاتيح عشوائية خاصة ولا تُقدَّم إلا لمدير النظام؛
الرمز السري لمتابعة الطلب والدعوة يُخزَّنان مُجزَّأين (HMAC) ولا يُسجَّلان؛ نقاط التسجيل بحدود معدل وحقل فخ للروبوتات."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import timedelta

from fastapi.concurrency import run_in_threadpool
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
POLICY_DEFAULTS = {"inst_doc_types": "pdf,jpg,png,webp", "inst_doc_max_mb": "5", "inst_doc_max_count": "6", "inst_reg_open": "1", "brand_logo_kb": "1000", "brand_banner_kb": "2500"}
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
    from .core import public_base
    return public_base(request)



# ═════════════ الفحص المسبق (قبل الإرسال): ما سترفضه المنصة يُرفض هنا، وما يُشتبه فيه يُحذَّر منه ويُكمل المتقدم
DISPOSABLE = {"mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "temp-mail.org", "yopmail.com", "trashmail.com",
              "getnada.com", "sharklasers.com", "throwawaymail.com", "maildrop.cc", "dispostable.com", "fakeinbox.com", "mintemail.com"}
FREE_MAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "icloud.com", "aol.com", "proton.me", "protonmail.com",
             "mail.com", "gmx.com", "yandex.com", "ymail.com", "msn.com"}
JUNK = {"test", "testing", "تجربة", "تجريبي", "asdf", "qwerty", "xxx", "abc", "aaa", "123"}
COUNTRY_BOX = {"اليمن": (12.0, 19.6, 41.5, 54.8)}             # (lat min, lat max, lng min, lng max) تقريبي
EDITABLE = {  # حقل الطلب → (العنوان، اسم الخاصية)
    "name": "الاسم الرسمي", "display_name": "اسم العرض", "country": "الدولة", "city": "المدينة", "address": "العنوان", "website": "الموقع الإلكتروني",
    "contact_name": "اسم المسؤول", "contact_title": "صفة المسؤول", "email": "البريد الرسمي", "phone": "الهاتف",
    "expected_students": "عدد الطلاب المتوقع", "expected_staff": "عدد الموظفين المتوقع", "location": "موقع المؤسسة على الخريطة"}


def _norm(v: str) -> str:
    return re.sub(r"[\s\-_.،,]+", " ", (v or "").strip().lower())


def _junky(v: str) -> bool:
    t = re.sub(r"[\W_\d]+", "", v or "", flags=re.U)
    return len(t) < 3 or len(set(t)) <= 2 or _norm(v) in JUNK


def check_rules(d: dict) -> tuple[list[str], list[str]]:
    """فحص نقي بلا قاعدة بيانات. d: الحقول (قد تكون جزئية: يُفحص الموجود فقط). يرجع (أخطاء تمنع الإرسال، تحذيرات)."""
    err: list[str] = []
    warn: list[str] = []
    if "name" in d and _junky(d["name"]):
        err.append("الاسم الرسمي للمؤسسة غير مقبول: اكتب الاسم الحقيقي كما في وثائق الترخيص")
    if "contact_name" in d and _junky(d["contact_name"]):
        err.append("اسم المسؤول غير مقبول: اكتب اسمه الحقيقي")
    if d.get("name") and d.get("contact_name") and _norm(d["name"]) == _norm(d["contact_name"]):
        warn.append("اسم المسؤول مطابق لاسم المؤسسة؛ تأكد أنك كتبت اسم الشخص المسؤول")
    em = (d.get("email") or "").strip().lower()
    if "email" in d:
        if not MAIL_RE.match(em):
            err.append("البريد الإلكتروني غير صالح")
        else:
            dom = em.rsplit("@", 1)[1]
            if dom in DISPOSABLE:
                err.append("لا تُقبل عناوين البريد المؤقتة/المؤقّتة الاستخدام؛ استخدم بريد المؤسسة أو بريد المسؤول الدائم")
            elif dom in FREE_MAIL:
                warn.append("البريد من مزوّد مجاني (" + dom + ")؛ يفضَّل بريد رسمي باسم المؤسسة. يمكنك المتابعة إن كان هذا بريد المسؤول الفعلي")
            if re.match(r"^(test|asdf|aaa+|xxx+|no-?reply|noreply|admin\d*)@", em):
                err.append("البريد يبدو تجريبياً أو غير مخصص لشخص؛ اكتب بريد المسؤول الفعلي")
    ph = (d.get("phone") or "").strip()
    if "phone" in d and ph:
        digits = re.sub(r"\D", "", ph)
        if not 6 <= len(digits) <= 15 or len(set(digits)) <= 2:
            err.append("رقم الهاتف غير صالح (6–15 رقماً)")
    elif "phone" in d:
        warn.append("لم تُدخل رقم هاتف؛ يسرّع وجوده التواصل معك عند الحاجة")
    web = (d.get("website") or "").strip()
    if web:
        m = re.match(r"^(https?://)?([a-z0-9؀-ۿ.-]+\.[a-z؀-ۿ]{2,})(/\S*)?$", web.lower())
        if not m:
            err.append("الموقع الإلكتروني غير صالح (مثال: https://school.edu.ye)")
    elif "website" in d:
        warn.append("لم تُدخل موقعاً إلكترونياً؛ ليس إلزامياً لكنه يساعد في التحقق")
    es, ef = int(d.get("expected_students") or 0), int(d.get("expected_staff") or 0)
    if es > 5_000_000 or ef > 500_000:
        err.append("الأعداد المتوقعة غير واقعية؛ صحّحها")
    elif es and ef and ef > es:
        warn.append("عدد الموظفين أكبر من عدد الطلاب؛ تأكد من الأرقام")
    box = COUNTRY_BOX.get(d.get("country") or "")
    if box and d.get("lat") is not None and d.get("lng") is not None and not (box[0] <= float(d["lat"]) <= box[1] and box[2] <= float(d["lng"]) <= box[3]):
        warn.append("الموقع المحدد على الخريطة يقع خارج حدود " + d["country"] + "؛ تأكد من العلامة")
    return err, warn


def check_db(db, d: dict, exclude_ref: str = "") -> tuple[list[str], list[str]]:
    """فحوص تحتاج القاعدة: بريد مدير مؤسسة أخرى/سابق، مؤسسة بالاسم نفسه، رفض سابق..."""
    err: list[str] = []
    warn: list[str] = []
    em = (d.get("email") or "").strip().lower()
    if em:
        own = db.query(User).filter(User.email == em, User.institution_id != None, User.inst_role == "owner").first()          # noqa: E711
        if own:
            inst = db.get(Institution, own.institution_id)
            err.append("هذا البريد مسجّل كمدير لمؤسسة أخرى" + (f" («{inst.name}»)" if inst else "")
                       + " ولا تقبل المنصة تكراره (حتى لو كان رئيساً سابقاً). استخدم بريد المسؤول الحالي أو اطلب من إدارة المنصة نقل الإدارة")
        elif db.query(User.id).filter(User.email == em).first():
            warn.append("يوجد حساب سابق على المنصة بهذا البريد؛ سيُراجع الطلب مع بيانات الحساب")
        q = db.query(InstApplication).filter(InstApplication.email == em, InstApplication.status == "rejected")
        if exclude_ref:
            q = q.filter(InstApplication.ref != exclude_ref)
        if q.first():
            warn.append("سبق رفض طلب من هذا البريد؛ تأكد من معالجة سبب الرفض السابق قبل المتابعة")
    nm = _norm(d.get("name", ""))
    if nm:
        same = db.query(Institution).filter(Institution.type == d.get("type", Institution.type)).all() if d.get("type") else db.query(Institution).all()
        for i in same:
            if _norm(i.name) == nm and i.country == d.get("country", i.country):
                if not d.get("city") or _norm(i.city) == _norm(d.get("city", "")):
                    err.append("توجد مؤسسة مسجلة بهذا الاسم في المنصة. إن كنت تتبعها فاطلب الانضمام من إدارتها")
                else:
                    warn.append("توجد مؤسسة بالاسم نفسه في مدينة أخرى؛ ستتأكد الإدارة من أنهما مختلفتان")
                break
        q = db.query(InstApplication).filter(InstApplication.status.in_(("review", "need_info")))
        if exclude_ref:
            q = q.filter(InstApplication.ref != exclude_ref)
        if any(_norm(o.name) == nm and o.email != em for o in q.limit(200)):
            warn.append("يوجد طلب قيد المراجعة بالاسم نفسه من بريد آخر")
    return err, warn


def full_check(db, d: dict, exclude_ref: str = "") -> tuple[list[str], list[str]]:
    e1, w1 = check_rules(d)
    e2, w2 = check_db(db, d, exclude_ref)
    return e1 + e2, w1 + w2


def _refuse(err: list[str]):
    raise HTTPException(422, "لن تقبل المنصة الطلب للأسباب التالية:\n• " + "\n• ".join(err))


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
                hp: str = Form(""), agree: str = Form(""), ack: str = Form(""), docs: list[UploadFile] = File(default=[])):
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
    fields = dict(type=type, name=name, country=country, city=city, website=website, contact_name=contact_name, email=email, phone=phone,
                  expected_students=expected_students, expected_staff=expected_staff, lat=lat, lng=lng)
    err, warn = full_check(db, fields)
    if err:
        _refuse(err)
    if warn and ack != "1":
        return {"ok": False, "warnings": warn}            # لا يُنشأ شيء: يعرضها الواجهة ويعيد المتقدم الإرسال مع ack=1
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
                        plan_wanted=plan_wanted.strip()[:40], ip=ip, lat=round(lat, 6), lng=round(lng, 6),
                        warnings="\n".join(warn)[:1500])
    db.add(a)
    db.flush()
    await run_in_threadpool(_store, db, a.id, files)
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
            "can_add_docs": a.status in ("review", "need_info"), **_need_view(a)}


def _need_view(a: InstApplication) -> dict:
    """ما يستطيع المتقدم تعديله: الحقول التي طلبتها الإدارة فقط (أو كلها إن لم تحدد)، مع قيمها الحالية. يُعرض فقط عند طلب الاستكمال."""
    if a.status != "need_info":
        return {"need": []}
    want = [k for k in (a.need_fields or "").split(",") if k in EDITABLE] or list(EDITABLE)
    cur = {"name": a.name, "display_name": a.display_name, "country": a.country, "city": a.city, "address": a.address, "website": a.website,
           "contact_name": a.contact_name, "contact_title": a.contact_title, "email": a.email, "phone": a.phone,
           "expected_students": a.expected_students, "expected_staff": a.expected_staff, "location": f"{a.lat},{a.lng}" if a.lat is not None else ""}
    return {"need": [{"key": k, "label": EDITABLE[k], "value": cur[k]} for k in want], "need_all": not (a.need_fields or "").strip()}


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
    await run_in_threadpool(_store, db, a.id, files)
    if a.status == "need_info":
        a.status = "review"
    a.updated_at = now()
    db.commit()
    return {"ok": True}


@router.post("/api/inst/revise")
async def revise(request: Request, db: Session = Depends(get_db), ref: str = Form(...), code: str = Form(...), changes: str = Form("{}"),
                 ack: str = Form(""), docs: list[UploadFile] = File(default=[])):
    """تعديل/إضافة ما طلبته الإدارة فقط. لا يُقبل الطلب مباشرة أبداً: بعد التعديل يعود إلى «قيد المراجعة» ويراجعه المخوَّل من جديد."""
    ip, _ = client(request)
    rate(f"instrev:{ip}", 12, 3600, "محاولات كثيرة")
    a = _owned(db, ref, code)
    if a.status not in ("review", "need_info"):
        raise HTTPException(400, "لا يمكن تعديل هذا الطلب")
    try:
        ch = json.loads(changes or "{}")
        ch = ch if isinstance(ch, dict) else {}
    except ValueError:
        ch = {}
    allowed = {k for k in (a.need_fields or "").split(",") if k in EDITABLE} or set(EDITABLE)
    if a.status != "need_info":
        allowed = set()                                    # قيد المراجعة: إضافة وثائق فقط
    bad = [k for k in ch if k not in allowed]
    if bad:
        raise HTTPException(403, "لم تطلب الإدارة تعديل: " + "، ".join(EDITABLE.get(k, k) for k in bad))
    cur = {"name": a.name, "display_name": a.display_name, "country": a.country, "city": a.city, "address": a.address, "website": a.website,
           "contact_name": a.contact_name, "contact_title": a.contact_title, "email": a.email, "phone": a.phone,
           "expected_students": a.expected_students, "expected_staff": a.expected_staff}
    new = dict(cur)
    for k, v in ch.items():
        if k == "location":
            continue
        if k in ("expected_students", "expected_staff"):
            try:
                new[k] = max(0, int(v or 0))
            except (TypeError, ValueError):
                raise HTTPException(422, "قيمة عددية غير صالحة: " + EDITABLE[k])
        else:
            new[k] = str(v or "").strip()
    lat, lng = a.lat, a.lng
    if "location" in ch:
        try:
            la, ln = (float(x) for x in str(ch["location"]).split(","))
        except ValueError:
            raise HTTPException(422, "حدّد موقع المؤسسة على الخريطة")
        if not (-90 <= la <= 90 and -180 <= ln <= 180) or (abs(la) < 0.001 and abs(ln) < 0.001):
            raise HTTPException(422, "حدّد موقع المؤسسة على الخريطة")
        lat, lng = round(la, 6), round(ln, 6)
    if "country" in ch and new["country"] not in COUNTRIES:
        raise HTTPException(422, "اختر الدولة")
    new["email"] = new["email"].lower()
    if "name" in ch and len(new["name"]) < 3 or "contact_name" in ch and len(new["contact_name"]) < 3:
        raise HTTPException(422, "الاسم قصير جداً")
    files = await _read_docs(db, docs, db.query(AppDocument).filter_by(scope="inst", app_id=a.id).count())
    if not ch and not files:
        raise HTTPException(422, "لم تُغيّر شيئاً ولم ترفع ملفاً")
    chk = {k: new[k] for k in new if k in ch}              # نفحص الحقول المعدَّلة فقط
    chk.update(type=a.type, lat=lat, lng=lng)
    chk.setdefault("country", a.country)
    err, warn = full_check(db, chk, exclude_ref=a.ref)
    if err:
        _refuse(err)
    if warn and ack != "1":
        return {"ok": False, "warnings": warn}
    log_lines = [f"[{lt(now())}] عدّل المتقدم بعد طلب الاستكمال:"]
    for k in ch:
        if k == "location":
            log_lines.append(f"  - {EDITABLE[k]}: {a.lat},{a.lng} ← {lat},{lng}")
        else:
            log_lines.append(f"  - {EDITABLE[k]}: {cur[k]} ← {new[k]}")
            setattr(a, k, new[k][:200] if isinstance(new[k], str) else new[k])
    a.lat, a.lng = lat, lng
    if files:
        await run_in_threadpool(_store, db, a.id, files)
        log_lines.append(f"  - أضاف {len(files)} وثيقة")
    if warn:
        a.warnings = "\n".join(warn)[:1500]
    a.internal_notes = (a.internal_notes + "\n" if a.internal_notes else "") + "\n".join(log_lines)
    a.status, a.need_fields, a.updated_at = "review", "", now()           # عودة إلى المراجعة، لا قبول مباشر
    db.commit()
    from .notify import notify
    for sup in db.query(User).filter(User.role == "super").all():
        notify(db, sup.id, "استكمل مقدّم الطلب " + a.ref, a.name, "system", "/super", dedupe=f"inst-rev-{a.ref}-{int(now().timestamp())}")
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
         "updated": lt(a.updated_at), "institution_id": a.institution_id, "lat": a.lat, "lng": a.lng,
         "warnings": [w for w in (a.warnings or "").split("\n") if w], "need_fields": a.need_fields or ""}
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
    return storage.response(d.key, d.orig_name, d.mime or "application/octet-stream")


class ReviewIn(BaseModel):
    action: str                                            # approve | reject | need_info
    notes: str = Field(default="", max_length=600)
    internal: str = Field(default="", max_length=2000)
    fields: list[str] = []                                 # عند need_info: الحقول المطلوب تعديلها (فارغ = أي حقل)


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
        e_, _w = check_db(db, {"email": a.email, "name": "", "type": a.type}, a.ref)           # بريد مدير لمؤسسة أخرى
        if e_:
            raise HTTPException(409, e_[0])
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
        a.need_fields = ",".join(k for k in b.fields if k in EDITABLE) if b.action == "need_info" else ""
        db.commit()
        enqueue(db, a.email, f"بخصوص طلب مؤسستك {a.ref}: {STATUS_AR[a.status]}",
                mail_html("تحديث على طلبك", [("الرقم المرجعي", a.ref, True), ("الحالة", STATUS_AR[a.status]), ("الملاحظة", a.review_notes)],
                          "افتح صفحة المتابعة لتعديل المطلوب أو إضافة وثائق؛ بعدها يعود طلبك للمراجعة.", level="verify" if b.action == "need_info" else "danger"))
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
    brand_logo_kb: int = Field(default=1000, ge=50, le=10240)       # أقصى حجم لشعار المؤسسة (KB)
    brand_banner_kb: int = Field(default=2500, ge=50, le=10240)     # أقصى حجم لبنر المؤسسة (KB)


@router.put("/api/super/inst/policy")
def put_policy(b: PolicyIn, request: Request, db: Session = Depends(get_db), me=S):
    types = [x.strip().lower().lstrip(".") for x in b.inst_doc_types.split(",") if x.strip()]
    if not types or any(t not in ("pdf", "jpg", "jpeg", "png", "webp") for t in types):
        raise HTTPException(422, "الأنواع المسموحة: pdf, jpg, png, webp")
    for k, v in (("inst_doc_types", ",".join(types)), ("inst_doc_max_mb", b.inst_doc_max_mb), ("inst_doc_max_count", b.inst_doc_max_count),
                 ("inst_reg_open", "1" if b.inst_reg_open else "0"), ("brand_logo_kb", b.brand_logo_kb), ("brand_banner_kb", b.brand_banner_kb)):
        set_setting(db, k, v, owner=None)
    log(db, "platform_settings", "info", me, "institutions", "سياسة تسجيل المؤسسات", request, owner=None)
    return {"ok": True}
