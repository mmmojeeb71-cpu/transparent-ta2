import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config as C
from ..core import (ADMIN_TABS, PERMS, S, alert_recipient, audit, client_ip, client_ua, current, fmt_dt, get_db, parse_ua, user_perms)
from ..database import User, now
from ..mailer import send_async
from ..security import hash_pw, verify_pw

router = APIRouter()


@router.get("/api/config")
def config():
    return {"mode": C.MODE, "name": C.SITE_NAME, "version": C.VERSION}


class LoginIn(BaseModel):
    username: str
    password: str
    device_id: str = ""


def me_payload(db: Session, u: User) -> dict:
    perms = sorted(user_perms(db, u))
    return {"id": u.id, "name": u.name or u.username, "username": u.username, "role": u.role, "email": u.email,
            "batch_id": u.batch_id, "perms": perms, "manager": u.role == "admin" or bool(set(perms) & ADMIN_TABS)}


@router.post("/api/login")
def login(b: LoginIn, request: Request, db: Session = Depends(get_db)):
    un, ip = b.username.strip().lower(), client_ip(request)
    u = db.query(User).filter_by(username=un).first()
    if u and u.locked_until and u.locked_until > now():
        mins = int((u.locked_until - now()).total_seconds() // 60) + 1
        audit(db, "login_locked_attempt", "warning", u, detail="محاولة دخول أثناء قفل الحساب", request=request)
        raise HTTPException(429, f"الحساب مقفل مؤقتاً بسبب محاولات فاشلة. حاول بعد {mins} دقيقة")
    if not u or not verify_pw(b.password, u.pw_hash):
        if u:
            u.failed_logins = (u.failed_logins or 0) + 1
            mx = S(db, "max_failed_logins")
            if mx and u.failed_logins >= mx:
                u.locked_until, u.failed_logins = now() + timedelta(minutes=S(db, "lockout_minutes")), 0
                db.commit()
                audit(db, "login_lockout", "critical", u, detail=f"قُفل الحساب {S(db, 'lockout_minutes')} دقيقة بعد {mx} محاولات فاشلة", request=request)
            else:
                db.commit()
                audit(db, "login_fail", "warning", u, detail=f"كلمة سر خاطئة ({u.failed_logins})", request=request)
        else:
            audit(db, "login_unknown_user", "warning", None, target=un[:60], detail="اسم مستخدم غير موجود", request=request, dedupe=f"unk:{ip}")
        raise HTTPException(401, "اسم المستخدم أو كلمة السر غير صحيحة")
    if u.active == 0:
        audit(db, "login_disabled", "warning", u, detail="الحساب معطّل", request=request)
        raise HTTPException(403, "هذا الحساب معطّل. تواصل مع المعيد.")
    if u.role != "admin":
        if not b.device_id:
            raise HTTPException(400, "تعذّر تعريف الجهاز")
        if u.device_id and u.device_id != b.device_id:
            audit(db, "device_mismatch", "critical", u, detail="حاول الدخول من جهاز غير الجهاز المربوط بحسابه", request=request)
            raise HTTPException(403, "هذا الحساب مقيّد بجهاز آخر. اطلب من المعيد إعادة ضبط الجهاز.")
        if not u.device_id:
            other = db.query(User).filter(User.device_id == b.device_id, User.id != u.id).first()
            if other and not S(db, "allow_shared_device"):
                audit(db, "device_shared", "critical", u, detail=f"هذا الجهاز مربوط مسبقاً بحساب «{other.name or other.username}» — اشتباه بتحضير عن زميل",
                      request=request)
                raise HTTPException(403, "هذا الجهاز مستخدم مع حساب آخر. كل طالب يستخدم جهازه الشخصي فقط.")
            u.device_id = b.device_id
    prev_ip = u.last_ip
    u.token, u.failed_logins, u.locked_until = secrets.token_urlsafe(24), 0, None
    u.last_login, u.last_ip, u.last_ua = now(), ip, client_ua(request)
    db.commit()
    audit(db, "login_ok", "info", u, detail=parse_ua(u.last_ua), request=request)
    if prev_ip and prev_ip != ip and u.role != "admin" and S(db, "notify_new_ip"):
        audit(db, "login_new_ip", "warning", u, detail=f"آخر IP كان {prev_ip} والآن {ip}", request=request)
    if S(db, "login_email"):
        to = alert_recipient(db) if u.role == "admin" else u.email
        html = (f'<div dir="rtl" style="font-family:Tahoma,Arial;line-height:1.9"><h2>تنبيه تسجيل دخول</h2>'
                f'<p>تم تسجيل الدخول إلى حسابك <b>{u.username}</b> في {C.SITE_NAME}</p>'
                f'<p>الوقت: <b>{fmt_dt(now(), "%Y-%m-%d %H:%M:%S")}</b><br>عنوان IP: <b dir="ltr">{ip}</b><br>الجهاز/المتصفح: <b>{parse_ua(u.last_ua)}</b></p>'
                f'<p style="color:#a00">إن لم تكن أنت، أبلغ المعيد فوراً.</p></div>')
        send_async(to, f"تنبيه: تسجيل دخول إلى {C.SITE_NAME}", html)
    return {"token": u.token, **me_payload(db, u)}


@router.get("/api/me")
def me(u: User = Depends(current), db: Session = Depends(get_db)):
    return {**me_payload(db, u), "perm_labels": {k: v[0] for k, v in PERMS.items()}}


@router.post("/api/logout")
def logout(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    u.token = ""
    db.commit()
    audit(db, "logout", "info", u, request=request)
    return {"ok": True}


class PwIn(BaseModel):
    old: str
    new: str


@router.post("/api/change-password")
def change_pw(b: PwIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    if not verify_pw(b.old, u.pw_hash):
        audit(db, "login_fail", "warning", u, detail="كلمة السر الحالية خاطئة عند تغيير كلمة السر", request=request)
        raise HTTPException(400, "كلمة السر الحالية غير صحيحة")
    if len(b.new) < 8:
        raise HTTPException(422, "كلمة السر الجديدة يجب ألا تقل عن 8 أحرف")
    u.pw_hash, u.temp_pw = hash_pw(b.new), ""
    db.commit()
    audit(db, "password_changed", "info", u, request=request)
    return {"ok": True}
