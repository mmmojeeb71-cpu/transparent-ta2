"""التواصل مع الطلاب: بانر الصفحة الرئيسية للطالب • إعلان/إشعار جماعي من المعيد • اشتراكات إشعارات الجوال.
العزل: كل شيء داخل مستأجر المعيد (db.tenant). صورة البانر لا تُخدَّم إلا إذا كان اسمها يخص مستأجر الطالب نفسه."""
import json
import re
import secrets

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import fcm, push, storage
from ..core import admin_only, current, get_db, log, rate
from ..database import FcmToken, PushSub, Setting, User
from ..engage_rules import internal_ok, link_ok
from ..filetype import sniff
from ..notify import notify_many

router = APIRouter()
MAX_BANNER = 1_500_000
MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def _key(db):
    t = getattr(db, "tenant", None)
    if t is None or t == -1:
        raise HTTPException(403, "غير متاح لهذا الحساب")
    return t, f"t{t}:banner"


def _get(db):
    t, k = _key(db)
    r = db.get(Setting, k)
    try:
        d = json.loads(r.value) if r and r.value else {}
    except ValueError:
        d = {}
    return t, k, d


@router.get("/api/banner")
def banner(db: Session = Depends(get_db), u: User = Depends(current)):
    try:
        _, _, d = _get(db)
    except HTTPException:
        return {"has": False}
    if not d.get("name"):
        return {"has": False}
    return {"has": True, "alt": d.get("alt", ""), "link": d.get("link", ""), "v": d.get("v", 0)}


@router.get("/api/banner/image")
def banner_image(db: Session = Depends(get_db), u: User = Depends(current)):
    t, _, d = _get(db)
    n = d.get("name", "")
    if not n or not n.startswith(f"banner_{t}_"):              # لا نخدم أي ملف آخر من التخزين مهما كانت القيمة
        raise HTTPException(404, "لا يوجد بانر")
    data = storage.read(n)
    if data is None:
        raise HTTPException(404, "لا يوجد بانر")
    return Response(data, media_type=MIME.get(n.rsplit(".", 1)[-1], "image/jpeg"), headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.post("/api/admin/banner")
async def set_banner(request: Request, file: UploadFile = File(...), alt: str = Form(""), link: str = Form(""),
                     db: Session = Depends(get_db), me: User = Depends(admin_only)):
    rate(f"bnr:{me.id}", 10, 600, "محاولات كثيرة")
    t, k, d = _get(db)
    data = await file.read(MAX_BANNER + 1)
    if len(data) > MAX_BANNER:
        raise HTTPException(413, "الصورة كبيرة؛ الحد الأقصى 1.5MB (تُصغَّر تلقائياً من المتصفح)")
    ext = sniff(data)
    if ext not in MIME:
        raise HTTPException(422, "الصورة يجب أن تكون JPG أو PNG أو WEBP")
    link = link.strip()
    if link and not link_ok(link):
        raise HTTPException(422, "الرابط غير صالح (http/https أو مسار داخلي)")
    name = f"banner_{t}_{secrets.token_hex(6)}.{ext}"
    storage.save(name, data)
    old = d.get("name")
    val = json.dumps({"name": name, "alt": re.sub(r"[\x00-\x1f]", "", alt)[:120], "link": link, "v": int(d.get("v", 0)) + 1}, ensure_ascii=False)
    r = db.get(Setting, k)
    if r:
        r.value = val
    else:
        db.add(Setting(key=k, value=val))
    db.commit()
    if old:
        try:
            storage.delete(old)
        except Exception:                                    # noqa: BLE001
            pass
    log(db, "banner_set", "info", me, target=me.username, detail="تحديث بانر الطلاب", request=request)
    return {"ok": True}


@router.delete("/api/admin/banner")
def del_banner(request: Request, db: Session = Depends(get_db), me: User = Depends(admin_only)):
    t, k, d = _get(db)
    r = db.get(Setting, k)
    if r:
        r.value = ""
        db.commit()
    if d.get("name"):
        try:
            storage.delete(d["name"])
        except Exception:                                    # noqa: BLE001
            pass
    log(db, "banner_del", "info", me, target=me.username, detail="حذف بانر الطلاب", request=request)
    return {"ok": True}


# ───────── إعلان جماعي
class AnnIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    body: str = Field(default="", max_length=300)
    url: str = ""
    batch_id: int = 0


def students_of(db, batch_id=0):
    q = db.query(User.id).filter(User.role == "student", User.status == "active")        # مقيّد تلقائياً بطلاب هذا المعيد
    if batch_id:
        q = q.filter(User.batch_id == batch_id)
    return [r[0] for r in q.all()]


@router.post("/api/admin/announce")
def announce(b: AnnIn, request: Request, db: Session = Depends(get_db), me: User = Depends(admin_only)):
    rate(f"ann:{me.id}", 10, 3600, "أرسلت إعلانات كثيرة، انتظر قليلاً")
    url = b.url.strip()
    if url and not internal_ok(url):
        raise HTTPException(422, "الرابط يجب أن يكون مساراً داخلياً مثل /student#mat")
    ids = students_of(db, b.batch_id)
    if not ids:
        raise HTTPException(422, "لا يوجد طلاب نشطون لإرسال الإشعار لهم")
    tid = getattr(db, "tenant", None)
    sent = notify_many(db, tid, ids, b.title.strip(), b.body.strip(), "announce", url or "/student", dedupe="ann-" + secrets.token_hex(5))
    db.commit()
    pushed = push.push_users(sent, b.title.strip(), b.body.strip(), url or "/student", tag="announce")
    log(db, "announce", "info", me, target=f"{len(sent)} طالب", detail=b.title.strip()[:80], request=request)
    return {"ok": True, "count": len(sent), "push": pushed, "push_status": push.status_text()}


@router.get("/api/admin/announce/status")
def ann_status(db: Session = Depends(get_db), me: User = Depends(admin_only)):
    ids = students_of(db)
    subs = db.query(PushSub.user_id).filter(PushSub.user_id.in_(ids or [0])).distinct().count() if ids else 0
    return {"students": len(ids), "with_push": subs, "push_status": push.status_text(), "push_enabled": push.vapid()["enabled"]}


# ───────── اشتراكات الجوال
class SubIn(BaseModel):
    endpoint: str = Field(max_length=600)
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=80)


@router.get("/api/push/key")
def push_key(u: User = Depends(current)):
    v = push.vapid()
    return {"enabled": v["enabled"], "key": v["public"] if v["enabled"] else "", "fcm": fcm.enabled()}


@router.post("/api/push/subscribe")
def subscribe(b: SubIn, request: Request, db: Session = Depends(get_db), u: User = Depends(current)):
    if not push.vapid()["enabled"]:
        raise HTTPException(503, "إشعارات الجوال غير مفعّلة على الخادم")
    if not b.endpoint.startswith("https://"):
        raise HTTPException(422, "اشتراك غير صالح")
    rate(f"psub:{u.id}", 10, 600, "محاولات كثيرة")
    s = db.query(PushSub).filter(PushSub.endpoint == b.endpoint).first()
    if s:
        s.user_id, s.p256dh, s.auth, s.owner_id = u.id, b.p256dh, b.auth, getattr(db, "tenant", None)
    else:
        db.add(PushSub(user_id=u.id, endpoint=b.endpoint, p256dh=b.p256dh, auth=b.auth, ua=(request.headers.get("user-agent") or "")[:160]))
    db.flush()
    mine = db.query(PushSub).filter(PushSub.user_id == u.id).order_by(PushSub.id.desc()).all()
    for old in mine[5:]:                                      # حد 5 أجهزة لكل مستخدم
        db.delete(old)
    db.commit()
    return {"ok": True}


class UnsubIn(BaseModel):
    endpoint: str = Field(max_length=600)


@router.post("/api/push/unsubscribe")
def unsubscribe(b: UnsubIn, db: Session = Depends(get_db), u: User = Depends(current)):
    db.query(PushSub).filter(PushSub.endpoint == b.endpoint, PushSub.user_id == u.id).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}


# ───────── رموز FCM (تطبيق الجوال)
class FcmIn(BaseModel):
    token: str = Field(min_length=20, max_length=400)
    platform: str = Field(default="", max_length=16)


@router.post("/api/fcm/register")
def fcm_register(b: FcmIn, db: Session = Depends(get_db), u: User = Depends(current)):
    """يربط رمز الجهاز بالمستخدم الحالي فقط (إعادة التسجيل بحساب آخر تنقل الرمز إليه)."""
    if not fcm.enabled():
        raise HTTPException(503, "إشعارات التطبيق (FCM) غير مفعّلة على الخادم")
    if not re.fullmatch(r"[A-Za-z0-9:_\-\.]{20,400}", b.token):
        raise HTTPException(422, "رمز جهاز غير صالح")
    rate(f"fcm:{u.id}", 20, 600, "محاولات كثيرة")
    t = db.query(FcmToken).filter(FcmToken.token == b.token).first()
    if t:
        t.user_id, t.platform, t.owner_id = u.id, b.platform[:16], getattr(db, "tenant", None)
    else:
        db.add(FcmToken(user_id=u.id, token=b.token, platform=b.platform[:16]))
    db.flush()
    mine = db.query(FcmToken).filter(FcmToken.user_id == u.id).order_by(FcmToken.id.desc()).all()
    for old in mine[5:]:                                      # حد 5 أجهزة لكل مستخدم
        db.delete(old)
    db.commit()
    return {"ok": True}


@router.post("/api/fcm/unregister")
def fcm_unregister(b: FcmIn, db: Session = Depends(get_db), u: User = Depends(current)):
    db.query(FcmToken).filter(FcmToken.token == b.token, FcmToken.user_id == u.id).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}
