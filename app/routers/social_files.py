"""رفع الفيديو والمستندات في محادثات التواصل (v10.9.14): رفع مجزّأ قابل للاستكمال، فحص حقيقي للمحتوى، حدود تتحكم بها الإدارة.

التدفق: POST /api/social/uploads (إنشاء الجلسة + فحص الامتداد والحجم والصلاحيات) ← PUT .../{i} لكل جزء (يمكن استئنافه بعد الانقطاع
عبر GET .../{token}) ← POST .../thumb (غلاف اختياري للفيديو) ← POST .../finish (التجميع والفحص ثم نشر الرسالة).
لا تظهر الرسالة للطرف الآخر قبل نجاح الإنهاء كاملاً (الفحص قبل الإتاحة). المعرّف client_id يمنع التكرار عند إعادة المحاولة.
صدق: لا تحويل/ضغط فيديو على الخادم هنا (يلزم ffmpeg)، ولا فحص برمجيات ضارة بمحرك (يلزم ClamAV): الفحص بنيوي (النوع الحقيقي،
منع التنفيذي، فحص الأرشيف) فقط."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import filetype, storage
from .. import social_rules as R
from ..core import STAFF, current, get_db, rate, setting
from ..database import SocAttach, SocAttachMeta, SocMsg, SocUpload, User, now
from ..social_ext import media_ok
from .social import _atts, _can_post, _chat_for, _gate, _int, _msg, _post_message

router = APIRouter()
MB = 1024 * 1024
TTL = timedelta(hours=24)


def _own(db, token, me, allow_done=False):
    u = db.query(SocUpload).filter(SocUpload.token == token, SocUpload.user_id == me.id).first()
    if not u or (u.status != "uploading" and not (allow_done and u.status == "done")):
        raise HTTPException(404, "جلسة الرفع غير موجودة أو منتهية")
    return u


def _part(u, i):
    return f"upl_{u.token}_{i}"


def _drop_parts(u):
    for i in range(u.total or 0):
        try:
            storage.delete(_part(u, i))
        except Exception:                                       # noqa: BLE001
            pass
    if u.thumb and u.status != "done":
        try:
            storage.delete(u.thumb)
        except Exception:                                       # noqa: BLE001
            pass


def _received(u):
    return sorted({int(x) for x in (u.parts or "").split(",") if x.strip().isdigit()})


class UpIn(BaseModel):
    chat_id: int
    kind: str = Field(max_length=6)
    name: str = Field(min_length=1, max_length=300)
    size: int = Field(ge=1)
    chunk: int = Field(ge=262144, le=2097152)
    dur: int = Field(default=0, ge=0, le=86400)
    caption: str = Field(default="", max_length=4000)
    client_id: str = Field(default="", max_length=40)


@router.post("/api/social/uploads")
def up_create(b: UpIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, b.chat_id)
    _can_post(db, me, c, m)
    kind = b.kind if b.kind in ("video", "file") else ""
    if not kind:
        raise HTTPException(422, "نوع غير مدعوم")
    if not media_ok(db, c, m.role if m else "", me.role in STAFF, "media"):
        raise HTTPException(403, "إرسال الوسائط والملفات في هذه المجموعة للمشرفين فقط")
    if setting(db, "social_video" if kind == "video" else "social_files") != "1":
        raise HTTPException(403, "رفع الفيديو معطّل" if kind == "video" else "إرسال الملفات معطّل")
    name = R.clean_filename(b.name)
    ext = R.ext_of(name)
    if kind == "video":
        if ext not in R.VIDEO_EXTS:
            raise HTTPException(415, "صيغة الفيديو غير مدعومة (المسموح: mp4 وmov وwebm)")
        cap = _int(db, "social_video_mb", 1, 100, 25)
    else:
        if ext in R.DANGEROUS_EXTS:
            raise HTTPException(415, "هذا النوع من الملفات ممنوع لأسباب أمنية")
        allowed = R.parse_doc_types(setting(db, "social_file_types"))
        if ext not in allowed:
            raise HTTPException(415, "نوع الملف غير مسموح (المسموح: " + "، ".join(allowed) + ")")
        cap = _int(db, "social_file_mb", 1, 100, 10)
    if b.size > cap * MB:
        raise HTTPException(413, f"الحجم أكبر من المسموح ({cap} م.ب)")
    if kind == "video" and b.dur and b.dur > _int(db, "social_video_sec", 10, 3600, 300):
        raise HTTPException(413, f"مدة الفيديو أطول من المسموح ({_int(db, 'social_video_sec', 10, 3600, 300)} ثانية)")
    cl = (b.client_id or "")[:40]
    if cl:                                                      # إعادة المحاولة بنفس المعرّف: نستأنف الجلسة نفسها أو نعيد الرسالة المنشورة
        old = db.query(SocUpload).filter(SocUpload.user_id == me.id, SocUpload.client_id == cl, SocUpload.chat_id == c.id).first()
        if old:
            if old.status == "done":
                msg = db.get(SocMsg, old.msg_id)
                return {"done": True, "message": _msg(msg, {me.id: me}, me.id, _atts(db, [msg]).get(msg.id))} if msg else {"done": False}
            return {"token": old.token, "total": old.total, "chunk": old.chunk, "received": _received(old), "done": False}
    rate(f"upc:{me.id}", 20, 3600, "جلسات رفع كثيرة؛ حاول لاحقاً")
    for old in db.query(SocUpload).filter(SocUpload.user_id == me.id, SocUpload.status == "uploading", SocUpload.created_at < now() - TTL).all():
        _drop_parts(old)                                        # تنظيف الجلسات المنتهية
        db.delete(old)
    if db.query(SocUpload).filter(SocUpload.user_id == me.id, SocUpload.status == "uploading").count() >= 4:
        raise HTTPException(429, "لديك عمليات رفع غير مكتملة كثيرة؛ أكملها أو ألغها أولاً")
    total = -(-b.size // b.chunk)
    u = SocUpload(token=secrets.token_hex(16), user_id=me.id, chat_id=c.id, kind=kind, name=name, size=b.size, total=total, chunk=b.chunk, dur=b.dur,
                  caption=R.clean_msg(b.caption, _int(db, "social_msg_max", 100, 4000, 1000)) if b.caption else "", client_id=cl)
    db.add(u)
    db.commit()
    return {"token": u.token, "total": total, "chunk": u.chunk, "received": [], "done": False}


@router.get("/api/social/uploads/{token}")
def up_status(token: str, db: Session = Depends(get_db), me: User = Depends(current)):
    u = _own(db, token, me, allow_done=True)
    return {"status": u.status, "total": u.total, "received": _received(u), "size": u.size}


@router.put("/api/social/uploads/{token}/{i}")
async def up_put(token: str, i: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    u = _own(db, token, me)
    if i < 0 or i >= u.total:
        raise HTTPException(422, "رقم الجزء غير صحيح")
    want = R.chunk_expected(u.size, u.chunk, u.total, i)
    try:
        declared = int(request.headers.get("content-length") or 0)
    except ValueError:
        declared = 0
    if declared and declared > want:
        raise HTTPException(413, "الجزء أكبر من المتوقع")
    data = await request.body()
    if len(data) != want:
        raise HTTPException(422, "حجم الجزء غير صحيح")
    rate(f"upp:{me.id}", 1200, 600, "رفع سريع جداً؛ انتظر قليلاً")
    storage.save(_part(u, i), data)
    got = set(_received(u))
    got.add(i)
    u.parts = ",".join(str(x) for x in sorted(got))
    db.commit()
    return {"ok": True, "received": len(got), "total": u.total}


@router.post("/api/social/uploads/{token}/thumb")
async def up_thumb(token: str, file: UploadFile = File(...), db: Session = Depends(get_db), me: User = Depends(current)):
    u = _own(db, token, me)
    if u.kind != "video":
        raise HTTPException(422, "الغلاف للفيديو فقط")
    data = await file.read(300 * 1024 + 1)
    if not data or len(data) > 300 * 1024:
        raise HTTPException(413, "حجم الغلاف غير مناسب (حتى 300 ك.ب)")
    if filetype.sniff(data) not in R.IMG_EXTS:
        raise HTTPException(415, "الغلاف يجب أن يكون صورة jpg/png/webp")
    nm = f"soc_th_{u.token}"
    storage.save(nm, data)
    u.thumb = nm
    db.commit()
    return {"ok": True}


@router.delete("/api/social/uploads/{token}")
def up_cancel(token: str, db: Session = Depends(get_db), me: User = Depends(current)):
    u = db.query(SocUpload).filter(SocUpload.token == token, SocUpload.user_id == me.id, SocUpload.status == "uploading").first()
    if u:
        _drop_parts(u)
        db.delete(u)
        db.commit()
    return {"ok": True}


@router.post("/api/social/uploads/{token}/finish")
def up_finish(token: str, db: Session = Depends(get_db), me: User = Depends(current)):
    u = _own(db, token, me, allow_done=True)
    if u.status == "done":                                      # إعادة طلب بعد نجاح سابق: نفس الرسالة (لا تكرار)
        msg = db.get(SocMsg, u.msg_id)
        if msg:
            return {"ok": True, "dup": True, "message": _msg(msg, {me.id: me}, me.id, _atts(db, [msg]).get(msg.id))}
        raise HTTPException(404, "الرسالة غير موجودة")
    _gate(db, me)
    c, m = _chat_for(db, me, u.chat_id)
    _can_post(db, me, c, m)
    rate(f"upf:{me.id}", 20, 600, "طلبات إنهاء كثيرة")
    buf, missing = bytearray(), []
    for i in range(u.total):
        d = storage.read(_part(u, i))
        if d is None or len(d) != R.chunk_expected(u.size, u.chunk, u.total, i):
            missing.append(i)
        elif not missing:
            buf += d
    if missing:
        return JSONResponse(status_code=409, content={"detail": "أجزاء ناقصة، أعد رفعها", "missing": missing})
    data = bytes(buf)
    if len(data) != u.size:
        raise HTTPException(422, "حجم الملف بعد التجميع لا يطابق المعلن")
    if u.kind == "video":
        ext = R.sniff_video(data)
        if ext not in R.VIDEO_EXTS or R.ext_of(u.name) not in R.VIDEO_EXTS:
            _fail(db, u)
            raise HTTPException(415, "الملف ليس فيديو مدعوماً (mp4 وmov وwebm فقط)")
        sec = _int(db, "social_video_sec", 10, 3600, 300)
        dur = R.clamp_dur(u.dur, sec)
    else:
        allowed = R.parse_doc_types(setting(db, "social_file_types"))
        ok, ext, why = R.classify_doc(u.name, data, allowed, filetype.sniff(data))
        if not ok:
            _fail(db, u)
            raise HTTPException(415, why)
        dur = 0
    key = f"soc_{c.owner_id}_{c.id}_{secrets.token_hex(10)}.{ext}"
    storage.save(key, data)
    at = SocAttach(chat_id=c.id, kind=u.kind, name=key, mime=ext, size=len(data), dur=dur)
    cp = u.caption or ""
    if cp and c.kind == "group" and not c.allow_links and me.role == "student" and R.has_link(cp):
        raise HTTPException(422, "الروابط غير مسموحة في هذه المجموعة")
    try:
        msg = _post_message(db, me, c, m, cp, (u.client_id or "")[:40], at)
        db.add(SocAttachMeta(attach_id=at.id, orig_name=R.clean_filename(u.name), ext=ext, thumb_name=u.thumb or "", quality="orig", status="ready"))
        u.status, u.msg_id = "done", msg.id
        db.commit()
    except Exception:                                           # noqa: BLE001  فشل الحفظ: لا نترك ملفاً يتيماً
        db.rollback()
        try:
            storage.delete(key)
        except Exception:                                       # noqa: BLE001
            pass
        raise
    for i in range(u.total):
        try:
            storage.delete(_part(u, i))
        except Exception:                                       # noqa: BLE001
            pass
    return {"ok": True, "message": _msg(msg, {me.id: me}, me.id, _atts(db, [msg]).get(msg.id))}


def _fail(db, u):
    _drop_parts(u)
    db.delete(u)
    db.commit()
