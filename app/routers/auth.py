import secrets
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import (KIND_AR, PERMS, STATUS_AR, client, current, enqueue, get_db, log, lt, mail_html,
                    perms_of, secs, setting, ua_short)
from ..database import Batch, User, now
from ..security import hash_pw, verify_pw
from .quizzes import DEFAULT_OPTS

router = APIRouter()


class LoginIn(BaseModel):
    username: str
    password: str
    device_id: str = ""


@router.get("/api/config")
def config():
    return {"mode": C.MODE, "name": C.SITE_NAME}


@router.post("/api/login")
def login(b: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip, ua = client(request)
    uname = b.username.strip().lower()
    u = db.query(User).filter_by(username=uname).first()
    if u and u.locked_until and u.locked_until > now():
        log(db, "login_fail", "warn", u, target=uname, detail="محاولة دخول أثناء القفل المؤقت", request=request)
        raise HTTPException(423, f"الحساب مقفل مؤقتاً. حاول بعد {secs(u.locked_until) // 60 + 1} دقيقة")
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
    if u.status != "active" and u.role != "admin":
        log(db, "login_fail", "warn", u, target=uname, detail="حساب موقوف", request=request)
        raise HTTPException(403, "الحساب موقوف، تواصل مع المعيد")
    if u.role == "student":
        if not b.device_id:
            raise HTTPException(400, "تعذّر تعريف الجهاز")
        other = db.query(User).filter(User.device_id == b.device_id, User.id != u.id, User.role == "student").first()
        if other:
            log(db, "device_shared", "high", u, target=uname, detail=f"الجهاز مرتبط بحساب آخر: {other.username}", request=request)
            if setting(db, "block_shared_device") == "1":
                raise HTTPException(403, "هذا الجهاز مرتبط بحساب طالب آخر. تم إبلاغ المعيد.")
        if u.device_id and u.device_id != b.device_id:
            log(db, "device_mismatch", "high", u, target=uname, detail="محاولة دخول من جهاز غير المسجّل", request=request)
            raise HTTPException(403, "هذا الحساب مقيّد بجهاز آخر. اطلب من المعيد إعادة ضبط الجهاز.")
        u.device_id = u.device_id or b.device_id
    replaced, prev_ip, prev_ua = bool(u.token), u.last_ip, u.last_ua
    u.token = secrets.token_urlsafe(24)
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
    return {"token": u.token, "role": u.role, "name": u.name or u.username}


@router.post("/api/logout")
def logout(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    u.token = ""
    db.commit()
    log(db, "logout", "info", u, request=request)
    return {"ok": True}


@router.get("/api/me")
def me(u: User = Depends(current), db: Session = Depends(get_db)):
    b = db.get(Batch, u.batch_id) if u.batch_id else None
    return {"id": u.id, "name": u.name or u.username, "username": u.username, "role": u.role,
            "batch": b.name if b else "", "perms": perms_of(db, u), "mode": C.MODE}


@router.get("/api/meta")
def meta(_=Depends(current)):
    return {"perms": PERMS, "kinds": KIND_AR, "status": STATUS_AR, "quiz_defaults": DEFAULT_OPTS}


class PwIn(BaseModel):
    old: str
    new: str


@router.post("/api/change-password")
def change_pw(b: PwIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    if not verify_pw(b.old, u.pw_hash):
        raise HTTPException(403, "كلمة السر الحالية غير صحيحة")
    if len(b.new) < 6:
        raise HTTPException(422, "كلمة السر الجديدة قصيرة (6 أحرف على الأقل)")
    u.pw_hash, u.temp_pw = hash_pw(b.new), ""
    db.commit()
    log(db, "password_change", "info", u, request=request)
    return {"ok": True}
