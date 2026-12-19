"""حسابات الطالب: توثيق البريد، وتذكّر الجهاز والدخول بنقرة واحدة، وإدارة الأجهزة المتذكَّرة."""
import secrets
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .. import accounts_rules as AR
from .. import config as C
from ..core import client, current, enqueue, get_db, log, lt, mail_html, rate, setting, tenant_of, token_hash, ua_short
from ..database import RememberToken, StudentEmail, User, now

router = APIRouter()
COOKIE = "tta_rm"


def _student(u: User):
    if u.role != "student":
        raise HTTPException(403, "هذه الميزة للطلاب فقط")


def _base(request) -> str:
    from ..core import public_base
    return public_base(request)


def student_by_vemail(db, email: str):
    r = db.query(StudentEmail).filter(StudentEmail.vemail == email).first()
    u = db.get(User, r.user_id) if r else None
    return u if u and u.role == "student" else None


def email_taken(db, email: str, except_uid: int) -> bool:
    """البريد مستخدم لدى حساب غير طالب (معيد/إدارة) أو موثّق لدى طالب آخر؟ يُفحص بجلسة غير مقيّدة بمعيد
    لأن التفرد على مستوى المنصة. لا يُكشف الجواب للمستخدم أبداً."""
    from ..database import SessionLocal
    g = SessionLocal()
    try:
        if g.query(User.id).filter(User.email == email, User.role != "student").first():
            return True
        return g.query(StudentEmail.id).filter(StudentEmail.vemail == email, StudentEmail.user_id != except_uid).first() is not None
    finally:
        g.close()


def revoke_all(db, user_id: int, why: str = "") -> int:
    n = db.query(RememberToken).filter(RememberToken.user_id == user_id, RememberToken.revoked == 0).update({"revoked": 1})
    db.commit()
    return n


# ─────────────── توثيق البريد ───────────────
class EmailIn(BaseModel):
    email: str = Field(max_length=190)


class CodeIn(BaseModel):
    code: str = Field(max_length=10)


def _rec(db, u):
    return db.query(StudentEmail).filter(StudentEmail.user_id == u.id).first()


@router.get("/api/student/email")
def email_status(u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    r = _rec(db, u)
    st = AR.status_of(u.email or "", r.email if r else "", r.vemail if r else None)
    return {"status": st, "email": AR.mask_email((r.vemail if r and r.vemail else "") or (u.email or "")), "pending": AR.mask_email(r.email) if r and r.email and r.email != r.vemail else "",
            "mode": AR.mode_of(setting(db, "email_verify_mode")), "cooldown": AR.cooldown_left(r.sent_at if r else None, now())}


@router.post("/api/student/email")
def email_start(b: EmailIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    ip, _ = client(request)
    rate(f"stm:{u.id}", AR.MAX_SENDS_PER_HOUR, 3600, "طلبات كثيرة، حاول بعد ساعة")
    rate(f"stmip:{ip}", 20, 3600, "طلبات كثيرة من نفس الشبكة")
    e = AR.norm_email(b.email)
    if not AR.valid_email(e):
        raise HTTPException(422, "البريد الإلكتروني غير صالح، مثال: name@example.com")
    r = _rec(db, u)
    left = AR.cooldown_left(r.sent_at if r else None, now())
    if left:
        raise HTTPException(429, f"انتظر {left} ثانية قبل إعادة الإرسال")
    if email_taken(db, e, u.id):                           # رد موحّد: لا نكشف ارتباط البريد بحساب آخر (منع تعداد الحسابات)
        log(db, "student_email_fail", "warn", u, target=u.username, detail="بريد مرتبط بحساب آخر (لم يُرسل شيء)", request=request)
        if r:
            r.sent_at = now()
        else:
            db.add(StudentEmail(user_id=u.id, email="", sent_at=now()))
        db.commit()
        return {"ok": True, "mode": AR.mode_of(setting(db, "email_verify_mode")), "cooldown": AR.COOLDOWN_S}
    mode = AR.mode_of(setting(db, "email_verify_mode"))
    code, tok = AR.new_code(), secrets.token_urlsafe(32)
    if not r:
        r = StudentEmail(user_id=u.id)
        db.add(r)
    r.email, r.attempts, r.sent_at, r.exp = e, 0, now(), now() + timedelta(minutes=AR.CODE_TTL_MIN)
    r.code_hash = AR.code_hash(C.APP_SECRET, u.id, code) if mode in ("code", "both") else ""
    r.link_hash = AR.tok_hash(tok) if mode in ("link", "both") else ""
    db.commit()
    rows, note, btn = [("اسم المستخدم", u.username, True)], f"صالح {AR.CODE_TTL_MIN} دقيقة ويُستعمل مرة واحدة. إن لم تطلب ذلك فتجاهل الرسالة.", None
    if mode in ("code", "both"):
        rows.insert(0, ("رمز التحقق", code, True))
    if mode in ("link", "both"):
        btn = ("تأكيد البريد", f"{_base(request)}/verify?t={tok}")
    kw = {"button": btn} if btn else {}
    enqueue(db, e, f"توثيق بريدك في {C.SITE_NAME}", mail_html("توثيق البريد الإلكتروني", rows, note, level="verify",
            intro="طلب أحدهم ربط هذا البريد بحساب طالب. استعمل الرمز أو الزر أدناه لتأكيد ملكيتك للبريد.", **kw), dedupe_s=0)
    log(db, "student_email_sent", "info", u, target=u.username, detail=AR.mask_email(e), request=request)
    return {"ok": True, "mode": mode, "cooldown": AR.COOLDOWN_S}


def _commit_verified(db, u: User, r: StudentEmail, request):
    """يثبّت البريد بعد نجاح التحقق (معاملة واحدة) ويُخطر القديم والجديد."""
    old = r.vemail or u.email or ""
    new = r.email
    r.vemail, r.verified_at, r.code_hash, r.link_hash, r.exp, r.attempts = new, now(), "", "", None, 0
    u.email = new
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "تعذّر توثيق البريد، جرّب بريداً آخر")
    log(db, "student_email_verified", "info", u, target=u.username, detail=AR.mask_email(new), request=request)
    if old and old != new:
        enqueue(db, old, f"تم تغيير بريد حسابك — {C.SITE_NAME}", mail_html("تغيير البريد الإلكتروني", [("اسم المستخدم", u.username, True), ("البريد الجديد", AR.mask_email(new))],
                "إن لم تكن أنت فتواصل مع المعيد فوراً.", level="verify"), dedupe_s=0)
    enqueue(db, new, f"تم توثيق بريدك — {C.SITE_NAME}", mail_html("بريدك موثّق", [("اسم المستخدم", u.username, True)],
            "يمكنك الآن الدخول بالبريد أو بحساب Google المطابق، واستعادة كلمة السر عبره."), dedupe_s=0)


@router.post("/api/student/email/verify")
def email_verify(b: CodeIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    rate(f"stv:{u.id}", 20, 600, "محاولات كثيرة، انتظر قليلاً")
    r = _rec(db, u)
    if not r or not r.email or not r.code_hash:
        raise HTTPException(400, "لا يوجد رمز نشط. اطلب رمزاً جديداً.")
    st = AR.attempt_state(r.attempts or 0, r.exp, now())
    if st != "valid":
        r.code_hash = ""
        db.commit()
        raise HTTPException(400, "انتهت صلاحية الرمز أو استُنفدت المحاولات. اطلب رمزاً جديداً.")
    if not AR.code_ok(r.code_hash, C.APP_SECRET, u.id, b.code):
        r.attempts = (r.attempts or 0) + 1
        db.commit()
        log(db, "student_email_fail", "warn", u, target=u.username, detail=f"رمز خاطئ ({r.attempts}/{AR.MAX_ATTEMPTS})", request=request)
        raise HTTPException(400, f"الرمز غير صحيح. المحاولات المتبقية: {max(0, AR.MAX_ATTEMPTS - r.attempts)}")
    _commit_verified(db, u, r, request)
    return {"ok": True}


def verify_link(db, token: str, request):
    """يُستدعى من /api/verify (صفحة الرابط العامة): يؤكد بريد طالب عبر رابط لمرة واحدة. يرجع True/False."""
    r = db.query(StudentEmail).filter(StudentEmail.link_hash == AR.tok_hash(token)).first() if 20 < len(token) <= 128 else None
    if not r or r.exp is None or r.exp < now():
        return False
    u = db.get(User, r.user_id)
    if not u or u.role != "student" or u.status != "active" or not r.email:
        return False
    db.tenant = tenant_of(u)
    _commit_verified(db, u, r, request)
    return True


# ─────────────── تذكّر الجهاز ───────────────
def _secure() -> bool:
    return C.MODE == "cloud"


def issue_remember(db, request, response: Response, u: User, device_id: str) -> bool:
    """يُنشئ رمز تذكّر (Cookie HttpOnly) إن سمح المعيد بتعدد الأجهزة. يرجع True عند الإنشاء."""
    if u.role != "student" or setting(db, "multi_device") != "1" or not device_id:
        return False
    ip, ua = client(request)
    raw = secrets.token_urlsafe(32)
    db.add(RememberToken(user_id=u.id, token_hash=AR.tok_hash(raw), device_id=device_id[:64], label=ua_short(ua)[:120], last_ip=ip,
                         last_used=now(), expires_at=AR.remember_expiry(now())))
    db.commit()
    response.set_cookie(COOKIE, raw, max_age=AR.REMEMBER_DAYS * 86400, httponly=True, secure=_secure(), samesite="lax", path="/api")
    log(db, "remember_set", "info", u, target=u.username, detail=ua_short(ua), request=request)
    return True


def _row(db, request):
    raw = request.cookies.get(COOKIE, "")
    if not (20 < len(raw) <= 128):
        return None, None
    r = db.query(RememberToken).filter(RememberToken.token_hash == AR.tok_hash(raw)).first()
    if not r or r.revoked or not r.expires_at or r.expires_at < now():
        return None, None
    u = db.get(User, r.user_id)
    if not u or u.role != "student" or u.status != "active":
        return None, None
    db.tenant = tenant_of(u)
    if setting(db, "multi_device") != "1":                 # أُلغي تعدد الأجهزة: لا يُعمل بالتذكر
        return None, None
    return r, u


@router.get("/api/login/remembered")
def remembered_info(request: Request, db: Session = Depends(get_db)):
    r, u = _row(db, request)
    return {"ok": bool(u), "name": (u.name or u.username) if u else "", "username": u.username if u else ""}


class RemIn(BaseModel):
    device_id: str = Field(default="", max_length=128)


@router.post("/api/login/remembered")
def remembered_login(b: RemIn, request: Request, response: Response, db: Session = Depends(get_db)):
    from .auth import home_of
    ip, ua = client(request)
    rate(f"rml:{ip}", 30, 600, "محاولات كثيرة، انتظر دقائق")
    r, u = _row(db, request)
    if not u or not b.device_id or r.device_id != b.device_id[:64]:
        response.delete_cookie(COOKIE, path="/api")
        raise HTTPException(401, "انتهى حفظ هذا الجهاز، سجّل الدخول بكلمة السر")
    if u.locked_until and u.locked_until > now():
        raise HTTPException(423, "الحساب مقفل مؤقتاً")
    raw = secrets.token_urlsafe(32)                        # تدوير الرمز عند كل استعمال
    r.token_hash, r.last_used, r.last_ip, r.expires_at = AR.tok_hash(raw), now(), ip, AR.remember_expiry(now())
    prev_ip = u.last_ip
    sess = secrets.token_urlsafe(32)
    u.token = token_hash(sess)
    u.fail_count, u.last_login, u.last_ip, u.last_ua = 0, now(), ip, ua_short(ua)
    db.commit()
    response.set_cookie(COOKIE, raw, max_age=AR.REMEMBER_DAYS * 86400, httponly=True, secure=_secure(), samesite="lax", path="/api")
    if prev_ip and prev_ip != ip and C.MODE == "cloud":
        log(db, "login_new_ip", "warn", u, detail=f"دخول متذكَّر من {prev_ip} إلى {ip}", request=request)
    log(db, "login_remembered", "info", u, detail=ua_short(ua), request=request)
    return {"token": sess, "role": u.role, "name": u.name or u.username, "home": home_of(u)}


@router.get("/api/account/devices")
def devices(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    cur = AR.tok_hash(request.cookies.get(COOKIE, "")) if request.cookies.get(COOKIE) else ""
    rows = db.query(RememberToken).filter(RememberToken.user_id == u.id, RememberToken.revoked == 0, RememberToken.expires_at > now()).order_by(RememberToken.id.desc()).limit(50).all()
    return {"items": [{"id": x.id, "label": x.label or "جهاز", "created": lt(x.created_at, "%Y-%m-%d"), "last_used": lt(x.last_used, "%Y-%m-%d %H:%M") if x.last_used else "", "current": x.token_hash == cur} for x in rows],
            "allowed": setting(db, "multi_device") == "1"}


@router.delete("/api/account/devices/{did}")
def device_revoke(did: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    x = db.query(RememberToken).filter(RememberToken.id == did, RememberToken.user_id == u.id).first()
    if not x:
        raise HTTPException(404, "غير موجود")
    x.revoked = 1
    db.commit()
    log(db, "remember_revoked", "info", u, target=u.username, detail=x.label, request=request)
    return {"ok": True}


@router.delete("/api/account/devices")
def devices_revoke_all(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _student(u)
    n = revoke_all(db, u.id)
    log(db, "remember_revoked", "info", u, target=u.username, detail=f"كل الأجهزة ({n})", request=request)
    return {"ok": True, "n": n}
