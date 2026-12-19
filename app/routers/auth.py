import hashlib
import re
import secrets
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from .. import config as C
from ..core import (KIND_AR, PERMS, STATUS_AR, client, current, enqueue, get_db, log, lt, mail_html,
                    perms_of, rate, secs, setting, tenant_of, token_hash, ua_short)
from ..database import Batch, Setting, User, now
from ..gender import gender_of
from ..security import burn, hash_pw, needs_rehash, verify_pw
from .quizzes import DEFAULT_OPTS

router = APIRouter()


class LoginIn(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=256)
    device_id: str = Field(default="", max_length=128)
    fp: str = Field(default="", max_length=128)
    remember: bool = False


def home_of(u: User) -> str:
    """الصفحة التي يُوجَّه إليها المستخدم بعد الدخول."""
    if u.role == "super":
        return "/super"
    if u.role == "oversight":
        return "/national"
    if u.institution_id and u.role != "student":
        return "/org"
    return "/student" if u.role == "student" else "/admin"


@router.get("/api/config")
def config(db: Session = Depends(get_db)):
    return {"mode": C.MODE, "name": C.SITE_NAME, "register": C.MODE == "cloud" and setting(db, "reg_open", None) != "0"}


@router.post("/api/login")
def login(b: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip, ua = client(request)
    rate(f"login:{ip}", 40, 300, "محاولات دخول كثيرة من نفس الشبكة، انتظر دقائق")
    uname = b.username.strip().lower()
    if "@" in uname:                                       # دخول الطالب ببريده الموثّق (يبقى الدخول باسم المستخدم كما هو)
        from .accounts import student_by_vemail
        su = student_by_vemail(db, uname[:190])
        uname = su.username if su else uname
    rate(f"loginu:{uname}", 30, 600, "محاولات دخول كثيرة لهذا الحساب، انتظر دقائق")      # حد لكل اسم مستخدم مهما تعدّدت العناوين
    u = db.query(User).filter_by(username=uname).first()
    if u and u.locked_until and u.locked_until > now():
        log(db, "login_fail", "warn", u, target=uname, detail="محاولة دخول أثناء القفل المؤقت", request=request)
        raise HTTPException(423, f"الحساب مقفل مؤقتاً. حاول بعد {secs(u.locked_until) // 60 + 1} دقيقة")
    if not u:
        burn(b.password)                                   # توحيد زمن الرد بين المستخدم الموجود وغير الموجود
    if not u or not verify_pw(b.password, u.pw_hash):
        if u:
            u.fail_count = (u.fail_count or 0) + 1
            if u.fail_count >= int(setting(db, "max_login_fails") or 5):
                u.fail_count = 0
                u.locked_until = now() + timedelta(minutes=int(setting(db, "lockout_minutes") or 10))
                db.commit()
                log(db, "account_locked", "high", u, target=uname, detail="تجاوز عدد محاولات الدخول الفاشلة", request=request)
            db.commit()
        log(db, "login_fail", "warn", u, target=uname, detail="كلمة سر خاطئة" if u else "اسم مستخدم غير موجود", request=request)
        raise HTTPException(401, "اسم المستخدم أو كلمة السر غير صحيحة")
    if u.status == "invited":
        raise HTTPException(403, "فعّل حسابك من رابط الدعوة المرسل إلى بريدك")
    if u.status == "pending":
        raise HTTPException(403, "لم يُؤكَّد بريدك بعد. افتح رسالة التفعيل في بريدك (أو اطلب إرسالها من جديد من الصفحة الترحيبية).")
    if u.status != "active" and u.role not in ("admin", "super"):
        log(db, "login_fail", "warn", u, target=uname, detail="حساب موقوف", request=request)
        raise HTTPException(403, "الحساب موقوف، تواصل مع المعيد" if u.role == "student" else "الحساب موقوف، تواصل مع مدير المنصة")
    from ..core import inst_id_for, inst_suspended
    _iid = inst_id_for(db, u)
    if _iid and inst_suspended(db, _iid):
        raise HTTPException(403, "المؤسسة موقوفة. تواصل مع إدارة المنصة")
    db.tenant = tenant_of(u)
    if u.role == "student":
        if not b.device_id:
            raise HTTPException(400, "تعذّر تعريف الجهاز")
        other = db.query(User).filter(User.device_id == b.device_id, User.id != u.id, User.role == "student").first()
        if other:
            log(db, "device_shared", "high", u, target=uname, detail=f"هذا المتصفح/الجهاز رُبط سابقاً بحساب: {other.username} ({other.name or '-'}). لفكّ الارتباط: الطلاب ← زر إعادة ضبط الجهاز أمام ذلك الحساب", request=request)
            if setting(db, "block_shared_device") == "1":
                ou = other.username or ""
                hint = (ou[:2] + "***" + ou[-2:]) if len(ou) > 5 else "***"
                raise HTTPException(403, f"هذا المتصفح/الجهاز رُبط سابقاً بحساب طالب آخر ({hint}) وليس بحسابك. حسابك نفسه غير مرتبط بأي جهاز. اطلب من المعيد إعادة ضبط جهاز الحساب ({hint}) أو ادخل من جهازك الشخصي.")
        multi = setting(db, "multi_device") == "1"       # سياسة المعيد: السماح بأكثر من جهاز للطالب (الافتراضي: جهاز واحد)
        if u.device_id and u.device_id != b.device_id and not multi:
            log(db, "device_mismatch", "high", u, target=uname, detail="محاولة دخول من جهاز غير المسجّل", request=request)
            raise HTTPException(403, "هذا الحساب مقيّد بجهاز آخر. اطلب من المعيد إعادة ضبط الجهاز.")
        u.device_id = u.device_id or b.device_id
        fp = re.sub(r"[^0-9a-f]", "", b.fp.lower())[:64]
        if fp:
            if u.fp and u.fp != fp and not multi:
                log(db, "fp_mismatch", "warn", u, target=uname, detail="تغيّرت بصمة الجهاز مع بقاء المعرّف نفسه", request=request)
            u.fp = u.fp or fp
            twin = db.query(User).filter(User.fp == fp, User.id != u.id, User.role == "student").first()
            if twin:
                log(db, "fp_shared", "warn", u, target=uname, detail=f"بصمة الجهاز مطابقة لحساب: {twin.username}", request=request)
    replaced, prev_ip, prev_ua = bool(u.token), u.last_ip, u.last_ua
    raw_token = secrets.token_urlsafe(32)
    u.token = token_hash(raw_token)                        # لا نخزّن الرمز نفسه: تسريب القاعدة لا يعني جلسات صالحة
    if needs_rehash(u.pw_hash):
        u.pw_hash = hash_pw(b.password)                    # ترقية تلقائية لصيغة التجزئة الأقوى
    u.fail_count, u.locked_until, u.last_login, u.last_ip, u.last_ua = 0, None, now(), ip, ua_short(ua)
    db.commit()
    if replaced:
        log(db, "session_replaced", "info", u, detail="جلسة سابقة أُنهيت بتسجيل دخول جديد", request=request)
    if prev_ip and prev_ip != ip and C.MODE == "cloud":
        log(db, "login_new_ip", "warn", u, detail=f"من {prev_ip} إلى {ip}", request=request)
    log(db, "login", "info", u, detail=ua_short(ua), request=request)
    mode = setting(db, "login_alerts_mode")                      # always | new_context | off
    changed = (not prev_ip) or prev_ip != ip or prev_ua != ua_short(ua)
    if u.email and (mode == "always" or (mode == "new_context" and changed)):
        enqueue(db, u.email, f"تنبيه أمني: تسجيل دخول إلى {C.SITE_NAME}",
                mail_html("تم تسجيل الدخول إلى حسابك", [
                    ("الوقت", lt(now(), "%Y-%m-%d %H:%M:%S")), ("عنوان IP", ip or "—"),
                    ("المتصفح / الجهاز", ua_short(ua)), ("النسخة", "محلية (داخل المعمل)" if C.MODE == "local" else "سحابية (الموقع)")],
                    "إن لم تكن أنت من سجّل الدخول فأبلغ المعيد فوراً.", level="verify"))
    rem = False
    if b.remember and u.role == "student":
        from .accounts import issue_remember
        rem = issue_remember(db, request, response, u, b.device_id)
    return {"token": raw_token, "role": u.role, "name": u.name or u.username, "home": home_of(u), "remember": rem}


@router.post("/api/logout")
def logout(request: Request, response: Response, forget: int = 0, u: User = Depends(current), db: Session = Depends(get_db)):
    u.token = ""
    db.commit()
    if forget and u.role == "student":                       # بحسب اختيار الطالب: انسَ هذا الجهاز أيضاً
        from .accounts import COOKIE, AR
        raw = request.cookies.get(COOKIE, "")
        if raw:
            from ..database import RememberToken
            db.query(RememberToken).filter(RememberToken.user_id == u.id, RememberToken.token_hash == AR.tok_hash(raw)).update({"revoked": 1})
            db.commit()
        response.delete_cookie(COOKIE, path="/api")
    log(db, "logout", "info", u, request=request)
    return {"ok": True}


@router.get("/api/me")
def me(u: User = Depends(current), db: Session = Depends(get_db)):
    b = db.get(Batch, u.batch_id) if u.batch_id else None
    return {"id": u.id, "name": u.name or u.username, "username": u.username, "role": u.role,
            "batch": b.name if b else "", "perms": perms_of(db, u), "mode": C.MODE, "kind": u.kind,
            "email": u.email,
            "init_pw": (u.temp_pw or "") if u.role == "teacher" else "",      # كلمة سر مولَّدة لحساب أُنشئ عبر مزوّد خارجي (تُعرض له ليغيّرها)
            "institution_id": u.institution_id, "inst_role": u.inst_role, "home": home_of(u), "must_change": bool(u.must_change),
            "gender": gender_of(db, u.id) if u.role == "student" else "",
            "multi_device": u.role == "student" and setting(db, "multi_device") == "1",
            "g": gender_of(db, u.id) if (u.role == "student" and setting(db, "gender_theme") == "1") else ""}


@router.get("/api/meta")
def meta(_=Depends(current)):
    return {"perms": PERMS, "kinds": KIND_AR, "status": STATUS_AR, "quiz_defaults": DEFAULT_OPTS}


class PwIn(BaseModel):
    old: str
    new: str


@router.post("/api/change-password")
def change_pw(b: PwIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"chpw:{u.id}", 10, 600, "محاولات كثيرة لتغيير كلمة السر، انتظر دقائق")
    if len(b.old) > 256 or len(b.new) > 256:
        raise HTTPException(422, "كلمة السر طويلة جداً")
    if not verify_pw(b.old, u.pw_hash):
        raise HTTPException(403, "كلمة السر الحالية غير صحيحة")
    if len(b.new) < 8:
        raise HTTPException(422, "كلمة السر الجديدة قصيرة (8 أحرف على الأقل)")
    u.pw_hash, u.temp_pw, u.must_change = hash_pw(b.new), "", 0
    db.commit()
    from .accounts import revoke_all
    revoke_all(db, u.id)                                     # تغيير كلمة السر يُبطل كل الأجهزة المتذكَّرة
    log(db, "password_change", "info", u, request=request)
    return {"ok": True}


# ───────────── تسجيل معيد / دكتور جديد (سحابي فقط) ─────────────
USER_RE = re.compile(r"^[a-z0-9_.]{3,32}$")
MAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s]{2,}$")


class RegIn(BaseModel):
    kind: str = "معيد"                 # معيد | دكتور
    name: str
    username: str
    email: str
    password: str
    institution: str = ""
    website: str = ""                  # فخّ للروبوتات (حقل مخفي): يجب أن يبقى فارغاً


_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:\d{1,5})?$")


def _base(request: Request) -> str:
    """أصل الروابط المرسلة بالبريد (SITE_URL أولاً، وإلا Host بعد تحقق صارم) — مصدر واحد مشترك."""
    from ..core import public_base
    return public_base(request)


def _vhash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _send_verify(db, u: User, request: Request):
    tok = secrets.token_urlsafe(32)
    u.verify_hash, u.verify_exp = _vhash(tok), now() + __import__("datetime").timedelta(hours=24)
    db.commit()
    url = f"{_base(request)}/verify?t={tok}"
    enqueue(db, u.email, f"فعّل حسابك في {C.SITE_NAME}",
            mail_html("أكّد بريدك لتفعيل الحساب", [("الاسم", u.name), ("اسم المستخدم", u.username, True), ("النوع", u.kind)],
                      "الرابط صالح 24 ساعة. إن لم تطلب هذا الحساب فتجاهل الرسالة وسيُحذف الطلب تلقائياً.", level="verify",
                      intro="شكراً لتسجيلك. اضغط الزر التالي لتأكيد بريدك وتفعيل حسابك مباشرة.", button=("تأكيد البريد وتفعيل الحساب", url)))


@router.get("/api/register/check")
def reg_check(request: Request, u: str = "", e: str = "", db: Session = Depends(get_db)):
    """فحص فوري لاسم المستخدم/البريد أثناء الكتابة مع سبب الرفض واقتراح بديل متاح. محدود المعدل."""
    ip, _ = client(request)
    rate(f"regchk:{ip}", 90, 600, "طلبات فحص كثيرة، انتظر قليلاً")
    out = {}
    uname, email = u.strip().lower()[:64], e.strip().lower()[:190]
    if uname:
        reason = ""
        if not USER_RE.match(uname):
            reason = "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو ." if len(uname) < 3 or len(uname) > 32 or not re.match(r"^[a-z0-9_.]*$", uname) else "اسم المستخدم غير صالح"
        elif uname in (C.ADMIN_USER, C.SUPER_USER) or uname in ("admin", "root", "owner", "super", "system"):
            reason = "اسم المستخدم محجوز، اختر غيره"
        else:
            old = db.query(User).filter(User.username == uname).first()
            if old and not (email and old.status == "pending" and old.role == "teacher" and old.email == email):
                reason = "اسم المستخدم مستخدم من حساب آخر"
        out["u"] = {"ok": not reason, "reason": reason}
        if reason:
            base = re.sub(r"[^a-z0-9_.]", "", uname)[:26].strip("._") or "user"
            for _ in range(12):
                cand = (base + str(secrets.randbelow(900) + 100))[:32]
                if not db.query(User).filter(User.username == cand).first() and cand not in ("admin", "root"):
                    out["u"]["suggest"] = cand
                    break
    if email:
        reason = ""
        if not MAIL_RE.match(email):
            reason = "البريد الإلكتروني غير صالح، مثال: name@example.com"
        elif db.query(User).filter(User.email == email, User.role.in_(("teacher", "admin")), User.status != "pending").first():
            reason = "هذا البريد مسجّل مسبقاً، جرّب تسجيل الدخول أو استعادة كلمة السر"
        out["e"] = {"ok": not reason, "reason": reason}
    return out


@router.post("/api/register")
def register(b: RegIn, request: Request, db: Session = Depends(get_db)):
    if C.MODE != "cloud":
        raise HTTPException(403, "التسجيل متاح على الموقع السحابي فقط")
    if setting(db, "reg_open", None) == "0":
        raise HTTPException(403, "التسجيل مغلق حالياً")
    ip, _ = client(request)
    rate(f"reg:{ip}", 5, 3600, "طلبات تسجيل كثيرة من نفس الشبكة، حاول لاحقاً")
    if b.website:                                          # روبوت: نُرجع نجاحاً شكلياً بلا أي أثر
        return {"ok": True}
    kind = b.kind if b.kind in ("معيد", "دكتور") else "معيد"
    name, uname, email = b.name.strip()[:120], b.username.strip().lower(), b.email.strip().lower()
    if len(name) < 3:
        raise HTTPException(422, "اكتب الاسم الكامل")
    if not USER_RE.match(uname):
        raise HTTPException(422, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو .")
    if uname in (C.ADMIN_USER, C.SUPER_USER) or uname in ("admin", "root", "owner", "super", "system"):
        raise HTTPException(409, "اسم المستخدم محجوز، اختر غيره")
    if not MAIL_RE.match(email):
        raise HTTPException(422, "البريد الإلكتروني غير صالح")
    if len(b.password) < 8 or len(b.password) > 256 or b.password.lower() == uname:
        raise HTTPException(422, "كلمة السر 8 أحرف على الأقل")
    rate(f"regmail:{email}", 3, 3600, "تم إرسال طلبات كثيرة لهذا البريد")
    old = db.query(User).filter(User.username == uname).first()
    if old and not (old.status == "pending" and old.role == "teacher" and old.email == email):
        raise HTTPException(409, "اسم المستخدم مستخدم، اختر غيره")
    if not old and db.query(User).filter(User.email == email, User.role.in_(("teacher", "admin"))).first():
        raise HTTPException(409, "هذا البريد مسجّل مسبقاً")
    from .accounts import email_taken
    if not old and email_taken(db, email, 0) and not db.query(User).filter(User.email == email, User.role.in_(("teacher", "admin"))).first():
        raise HTTPException(409, "هذا البريد مسجّل مسبقاً")      # بريد طالب موثّق لا يُنشئ حساب معيد/دكتور (§13/§14)
    if old:                                                # طلب سابق لم يُؤكَّد: نحدّثه ونعيد إرسال الرسالة
        old.name, old.kind, old.institution, old.pw_hash = name, kind, b.institution.strip()[:160], hash_pw(b.password)
        u = old
    else:
        u = User(username=uname, email=email, name=name, kind=kind, institution=b.institution.strip()[:160],
                 role="teacher", status="pending", pw_hash=hash_pw(b.password), created_ip=ip)
        db.add(u)
        db.flush()
        u.owner_id = u.id                                  # كل معيد «مستأجر» يملك بياناته
    db.commit()
    _send_verify(db, u, request)
    log(db, "register", "info", u, target=uname, detail=f"{kind} — {email}", request=request)
    return {"ok": True}


class ResendIn(BaseModel):
    email: str


@router.post("/api/register/resend")
def resend(b: ResendIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"resend:{ip}", 5, 3600)
    email = b.email.strip().lower()[:190]
    rate(f"resendm:{email}", 3, 3600)
    u = db.query(User).filter(User.email == email, User.status == "pending", User.role == "teacher").first()
    if u:
        _send_verify(db, u, request)
    return {"ok": True}                                    # نفس الرد دائماً كي لا نكشف البريدات المسجلة


class VerifyIn(BaseModel):
    token: str


@router.post("/api/verify")
def verify(b: VerifyIn, request: Request, db: Session = Depends(get_db)):
    """التأكيد يتم بطلب POST من صفحة /verify (وليس بمجرد فتح الرابط) كي لا تفعّل برامج فحص البريد الحساب تلقائياً."""
    ip, _ = client(request)
    rate(f"verify:{ip}", 20, 600)
    tk = b.token.strip()
    h = _vhash(tk)
    u = db.query(User).filter(User.verify_hash == h).first() if 20 < len(tk) <= 128 else None
    if not u:
        from .accounts import verify_link
        if verify_link(db, tk, request):                     # رابط توثيق بريد طالب
            return {"ok": True, "username": ""}
    if not u or not u.verify_exp or u.verify_exp < now():
        raise HTTPException(400, "الرابط غير صالح أو انتهت صلاحيته. اطلب رسالة تفعيل جديدة.")
    if u.status != "pending":                              # الرابط لتفعيل حساب معلّق فقط؛ لا يعيد تفعيل حساب موقوف
        raise HTTPException(400, "الرابط غير صالح أو انتهت صلاحيته. اطلب رسالة تفعيل جديدة.")
    u.status, u.verify_hash, u.verify_exp = "active", "", None
    db.commit()
    log(db, "email_verified", "info", u, target=u.username, request=request)
    enqueue(db, u.email, f"تم تفعيل حسابك في {C.SITE_NAME}",
            mail_html("حسابك جاهز", [("اسم المستخدم", u.username, True), ("النوع", u.kind)],
                      "سجّل الدخول من الصفحة الرئيسية. يمكنك إضافة طلابك ودفعاتك وبدء التحضير والكويزات مباشرة.",
                      button=("الدخول إلى حسابي", _base(request) + "/login")))
    return {"ok": True, "username": u.username}


# ───────────── نسيت كلمة السر: للمعيدين والدكاترة وأعضاء المؤسسات فقط (لا طلاب ولا مدراء المنصة)
class ForgotIn(BaseModel):
    email: str = Field(max_length=190)


@router.post("/api/password/forgot")
def forgot(b: ForgotIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"fgt:{ip}", 6, 3600, "طلبات كثيرة من نفس الشبكة، حاول لاحقاً")
    email = b.email.strip().lower()[:190]
    rate(f"fgtm:{email}", 3, 3600, "طُلبت استعادة كثيرة لهذا البريد، حاول بعد ساعة")
    if MAIL_RE.match(email):
        u = db.query(User).filter(User.email == email, User.role == "teacher", User.status == "active").first()
        if not u:
            from .accounts import student_by_vemail
            su = student_by_vemail(db, email)                # طالب لديه بريد موثّق فقط؛ الاسم وحده ليس إثبات ملكية
            u = su if su and su.status == "active" else None
        if u:
            tok = secrets.token_urlsafe(32)
            u.reset_hash, u.reset_exp = _vhash(tok), now() + timedelta(hours=1)
            db.commit()
            enqueue(db, u.email, f"استعادة كلمة السر — {C.SITE_NAME}",
                    mail_html("استعادة كلمة السر", [("اسم المستخدم", u.username, True)],
                              "الرابط صالح ساعة واحدة ويُستعمل مرة واحدة. إن لم تطلب ذلك فتجاهل الرسالة؛ كلمة سرك لم تتغيّر.", level="verify",
                              intro="وصلنا طلب لاستعادة كلمة سر حسابك. اضغط الزر لاختيار كلمة سر جديدة.",
                              button=("اختيار كلمة سر جديدة", f"{_base(request)}/reset?t={tok}")))
            log(db, "password_forgot", "info", u, target=u.username, request=request)
    return {"ok": True}                                    # الرد نفسه دائماً كي لا نكشف البريدات المسجّلة


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=256)


@router.post("/api/password/reset")
def reset_pw(b: ResetIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"rst:{ip}", 15, 600)
    tk = b.token.strip()
    u = db.query(User).filter(User.reset_hash == _vhash(tk)).first() if 20 < len(tk) <= 128 else None
    if not u or not u.reset_exp or u.reset_exp < now() or u.role not in ("teacher", "student") or u.status != "active":
        raise HTTPException(400, "الرابط غير صالح أو انتهت صلاحيته. اطلب رابطاً جديداً.")
    if len(b.password) < 8:
        raise HTTPException(422, "كلمة السر 8 أحرف على الأقل")
    if b.password.lower() == u.username:
        raise HTTPException(422, "كلمة السر لا يجب أن تطابق اسم المستخدم")
    u.pw_hash, u.temp_pw, u.reset_hash, u.reset_exp = hash_pw(b.password), "", "", None
    u.token, u.fail_count, u.locked_until, u.must_change = "", 0, None, 0      # تُنهى كل الجلسات القائمة
    db.commit()
    from .accounts import revoke_all
    revoke_all(db, u.id)                                     # وكل الأجهزة المتذكَّرة
    log(db, "password_reset_student" if u.role == "student" else "password_reset_self", "warn", u, target=u.username, request=request)
    if u.email:
        enqueue(db, u.email, f"تم تغيير كلمة سر حسابك — {C.SITE_NAME}",
                mail_html("تم تغيير كلمة السر", [("اسم المستخدم", u.username, True)],
                          "إن لم تكن أنت فاستعد حسابك فوراً من «نسيت كلمة السر» وراجع أمان بريدك.", level="verify"))
    return {"ok": True}
