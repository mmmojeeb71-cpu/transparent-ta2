"""غرف الدردشة داخل المؤسسة: غرفة اجتماع الموظفين والإدارة، غرفة أولياء الأمور، وغرف مخصصة.
العزل: كل غرفة/رسالة تحمل owner_id (مستأجر المؤسسة) وinstitution_id؛ والوصول بالدور (وبالوحدة اختيارياً). النص يُعرض كنص خام فقط
(الواجهة تحوّل الروابط http/https إلى أزرار تُفتح داخل المنصة أو خارجها)."""
from __future__ import annotations

import re
import secrets

from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import cache, storage
from .core import get_db, log, lt, rate
from .database import ChatMessage, ChatRead, ChatRoom, OrgUnit, User, UserUnit, now
from .org import RANK, ROLE_AR, _in_scope, org_user

router = APIRouter(prefix="/api/chat")
STAFF_ROLES = ("owner", "admin", "dept_head", "staff", "teacher")
DEFAULTS = {"staff": ("غرفة اجتماع الموظفين والإدارة", STAFF_ROLES),
            "guardians": ("غرفة أولياء الأمور", STAFF_ROLES + ("guardian",))}
MAX_CUSTOM = 30


def _ensure(db, u: User):
    have = {r.slug for r in db.query(ChatRoom).filter(ChatRoom.institution_id == u.institution_id, ChatRoom.slug.in_(list(DEFAULTS)))}
    for slug, (name, roles) in DEFAULTS.items():
        if slug in have:
            continue
        db.add(ChatRoom(owner_id=u.owner_id, institution_id=u.institution_id, slug=slug, kind=slug, name=name, roles=",".join(roles), created_by=u.id))
        try:
            db.commit()
        except IntegrityError:                                       # أنشأها طلب متزامن
            db.rollback()


def _unit_ok(db, u: User, room: ChatRoom) -> bool:
    if not room.unit_id or u.inst_role in ("owner", "admin"):
        return True
    ru = db.get(OrgUnit, room.unit_id)
    if not ru:
        return False
    mine = [m.unit_id for m in db.query(UserUnit).filter(UserUnit.institution_id == u.institution_id, UserUnit.user_id == u.id)]
    for x in db.query(OrgUnit).filter(OrgUnit.institution_id == u.institution_id, OrgUnit.id.in_(mine or [0])):
        if x.path.startswith(ru.path) or ru.path.startswith(x.path):
            return True
    return False


def _room(db, u: User, rid: int) -> ChatRoom:
    r = db.get(ChatRoom, rid)
    if (not r or r.institution_id != u.institution_id or r.owner_id != u.owner_id or r.archived
            or u.inst_role not in r.roles.split(",") or not _unit_ok(db, u, r)):
        raise HTTPException(404, "الغرفة غير موجودة")
    return r


def _manager(u: User):
    """إنشاء الغرف وتعديل إعداداتها وأرشفتها: لإدارة المؤسسة (المالك/المدير) فقط."""
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "إدارة الغرف وإعداداتها لإدارة المؤسسة فقط")


@router.get("/rooms")
def rooms(u: User = Depends(org_user), db: Session = Depends(get_db)):
    _ensure(db, u)
    out = []
    reads = {r.room_id: r.last_id for r in db.query(ChatRead).filter(ChatRead.user_id == u.id)}
    for r in db.query(ChatRoom).filter(ChatRoom.institution_id == u.institution_id, ChatRoom.archived == 0).order_by(ChatRoom.id):
        if u.inst_role not in r.roles.split(",") or not _unit_ok(db, u, r):
            continue
        last = db.query(func.max(ChatMessage.id)).filter(ChatMessage.room_id == r.id).scalar() or 0
        un = 0
        if last > reads.get(r.id, 0):
            un = db.query(func.count(ChatMessage.id)).filter(ChatMessage.room_id == r.id, ChatMessage.id > reads.get(r.id, 0),
                                                              ChatMessage.user_id != u.id, ChatMessage.deleted == 0).scalar() or 0
        out.append({"id": r.id, "name": r.name, "kind": r.kind, "unread": min(un, 99), "last": last,
                    "roles": [ROLE_AR.get(x, x) for x in r.roles.split(",")], "role_keys": r.roles.split(","), "unit_id": r.unit_id})
    return {"rows": out, "can_manage": u.inst_role in ("owner", "admin")}


class RoomIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    roles: list[str] = Field(min_length=1)
    unit_id: int | None = None


@router.post("/rooms")
def room_create(b: RoomIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _manager(u)
    if db.query(func.count(ChatRoom.id)).filter(ChatRoom.institution_id == u.institution_id, ChatRoom.kind == "custom", ChatRoom.archived == 0).scalar() >= MAX_CUSTOM:
        raise HTTPException(409, f"الحد الأقصى {MAX_CUSTOM} غرفة مخصصة")
    roles = [x for x in dict.fromkeys(b.roles) if x in RANK and RANK[x] <= RANK[u.inst_role] or x in ("owner", "admin")]
    roles = list(dict.fromkeys(["owner", "admin"] + [x for x in roles if x in RANK]))
    if b.unit_id:
        un = db.get(OrgUnit, b.unit_id)
        if not un or un.institution_id != u.institution_id:
            raise HTTPException(404, "الوحدة غير موجودة")
    r = ChatRoom(owner_id=u.owner_id, institution_id=u.institution_id, slug="c-" + secrets.token_hex(4), kind="custom", name=b.name.strip(),
                 roles=",".join(roles), unit_id=b.unit_id, created_by=u.id)
    db.add(r)
    db.commit()
    return {"id": r.id}


@router.put("/rooms/{rid}")
def room_update(rid: int, b: RoomIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """تعديل إعدادات الغرفة (الاسم، الأدوار، الوحدة): لإدارة المؤسسة فقط. الغرف الأساسية: الاسم فقط."""
    _manager(u)
    r = _room(db, u, rid)
    r.name = b.name.strip()
    if r.kind == "custom":
        roles = list(dict.fromkeys(["owner", "admin"] + [x for x in b.roles if x in RANK]))
        if b.unit_id:
            un = db.get(OrgUnit, b.unit_id)
            if not un or un.institution_id != u.institution_id:
                raise HTTPException(404, "الوحدة غير موجودة")
        r.roles, r.unit_id = ",".join(roles), b.unit_id or None
    db.commit()
    log(db, "org_unit", "info", u, target=r.name, detail="تعديل إعدادات غرفة دردشة", request=request, owner=u.owner_id)
    db.commit()
    return {"ok": True}


@router.delete("/rooms/{rid}")
def room_archive(rid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _manager(u)
    r = _room(db, u, rid)
    if r.kind != "custom":
        raise HTTPException(400, "الغرف الأساسية لا تُحذف")
    r.archived = 1
    db.commit()
    return {"ok": True}


def _msg(m: ChatMessage, names: dict, uid: int, mgr: bool):
    n = names.get(m.user_id, ("محذوف", ""))
    return {"id": m.id, "user_id": m.user_id, "name": n[0], "role": n[1], "body": "" if m.deleted else m.body, "deleted": bool(m.deleted),
            "at": lt(m.created_at), "mine": m.user_id == uid, "can_del": (not m.deleted) and (m.user_id == uid or mgr),
            "kind": "text" if m.deleted else (m.kind or "text"), "att": None if (m.deleted or not m.att_key) else {"name": m.att_name, "mime": m.att_mime, "size": m.att_size}}


@router.get("/rooms/{rid}/messages")
def messages(rid: int, after: int = 0, before: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    r = _room(db, u, rid)
    if after and cache.backend() == "redis":
        last = cache.get(f"chatlast:{rid}")
        if last is not None and after >= last:
            return {"rows": []}                                      # لا جديد: بلا استعلام قاعدة (يخفّف الاستعلام الدوري)
    q = db.query(ChatMessage).filter(ChatMessage.room_id == r.id)
    if after:
        rows = q.filter(ChatMessage.id > after).order_by(ChatMessage.id).limit(100).all()
    else:
        if before:
            q = q.filter(ChatMessage.id < before)
        rows = list(reversed(q.order_by(ChatMessage.id.desc()).limit(40).all()))
    ids = {m.user_id for m in rows}
    names = {x.id: (x.name or x.username, ROLE_AR.get(x.inst_role, "")) for x in db.query(User).filter(User.id.in_(ids or [0]))}
    mgr = u.inst_role in ("owner", "admin")
    if rows:
        rd = db.query(ChatRead).filter(ChatRead.room_id == r.id, ChatRead.user_id == u.id).first()
        top = max(m.id for m in rows)
        if not rd:
            db.add(ChatRead(room_id=r.id, user_id=u.id, last_id=top))
        elif top > rd.last_id:
            rd.last_id = top
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    return {"rows": [_msg(m, names, u.id, mgr) for m in rows], "more": (not after) and len(rows) >= 40}


class MsgIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/rooms/{rid}/messages")
def send(rid: int, b: MsgIn, u: User = Depends(org_user), db: Session = Depends(get_db)):
    r = _room(db, u, rid)
    rate(f"chat:{u.id}", 20, 60, "رسائل كثيرة بسرعة، انتظر قليلاً")
    body = b.body.strip()
    if not body:
        raise HTTPException(422, "الرسالة فارغة")
    m = ChatMessage(owner_id=u.owner_id, institution_id=u.institution_id, room_id=r.id, user_id=u.id, body=body)
    db.add(m)
    db.commit()
    cache.put(f"chatlast:{r.id}", m.id, 3600)
    return {"id": m.id}


@router.delete("/messages/{mid}")
def delete(mid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    m = db.get(ChatMessage, mid)
    if not m:
        raise HTTPException(404, "غير موجودة")
    _room(db, u, m.room_id)
    if m.user_id != u.id and u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "لا تملك الحذف")
    key = m.att_key
    m.deleted, m.body, m.att_key = 1, "", ""
    db.commit()
    if key:
        try:
            storage.delete(key)
        except Exception:                                   # noqa: BLE001
            pass
    return {"ok": True}


# ═════════ ملفات وصور وتسجيلات صوتية داخل الغرفة
IMG = {"png": ("image/png", 8), "jpg": ("image/jpeg", 8), "webp": ("image/webp", 8), "gif": ("image/gif", 8)}
VOICE_MAX_MB, FILE_MAX_MB = 5, 10
OFFICE = {"docx", "xlsx", "pptx"}
TEXTX = {"txt", "csv"}


def sniff(data: bytes, filename: str, as_voice: bool) -> tuple[str, str, str] | None:
    """يحدد (النوع image|file|voice، الامتداد، MIME) من البصمة الثنائية لا من الامتداد وحده. None = غير مسموح."""
    ext = re.sub(r"[^a-z0-9]", "", filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    h = data[:16]
    if as_voice:
        if h[:4] == b"\x1aE\xdf\xa3":
            return "voice", "webm", "audio/webm"
        if h[:4] == b"OggS":
            return "voice", "ogg", "audio/ogg"
        if h[4:8] == b"ftyp":
            return "voice", "m4a", "audio/mp4"
        if h[:3] == b"ID3" or h[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
            return "voice", "mp3", "audio/mpeg"
        if h[:4] == b"RIFF" and h[8:12] == b"WAVE":
            return "voice", "wav", "audio/wav"
        return None
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return "image", "png", "image/png"
    if h[:3] == b"\xff\xd8\xff":
        return "image", "jpg", "image/jpeg"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return "image", "webp", "image/webp"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return "image", "gif", "image/gif"
    if h[:5] == b"%PDF-":
        return "file", "pdf", "application/pdf"
    if h[:4] == b"PK\x03\x04" and ext in OFFICE:
        return "file", ext, "application/vnd.openxmlformats-officedocument"
    if ext in TEXTX and b"\x00" not in data[:4096]:
        try:
            data[:4096].decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "file", ext, "text/plain" if ext == "txt" else "text/csv"
    return None


@router.post("/rooms/{rid}/upload")
async def upload(rid: int, request: Request, file: UploadFile = File(...), voice: str = Form(""), caption: str = Form(""),
                 u: User = Depends(org_user), db: Session = Depends(get_db)):
    r = _room(db, u, rid)
    rate(f"chatup:{u.id}", 10, 60, "رفع ملفات كثيرة بسرعة، انتظر قليلاً")
    cap = (VOICE_MAX_MB if voice == "1" else FILE_MAX_MB) * 1048576
    data = await file.read(cap + 1)
    if not data:
        raise HTTPException(422, "الملف فارغ")
    if len(data) > cap:
        raise HTTPException(413, f"الحد الأقصى {cap // 1048576}MB")
    k = sniff(data, file.filename or "", voice == "1")
    if not k:
        raise HTTPException(422, "النوع غير مسموح. المسموح: صور (png/jpg/webp/gif)، PDF، Word/Excel/PowerPoint، txt/csv، وتسجيل صوتي")
    kind, ext, mime = k
    key = f"chat-{secrets.token_hex(16)}.{ext}"
    try:
        await run_in_threadpool(storage.save, key, data)
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(502, "تعذّر حفظ الملف في مزوّد التخزين: " + str(e)[:160])
    name = "تسجيل صوتي" if kind == "voice" else re.sub(r"[^\w.\- ]", "_", file.filename or ("ملف." + ext))[:120]
    m = ChatMessage(owner_id=u.owner_id, institution_id=u.institution_id, room_id=r.id, user_id=u.id, body=caption.strip()[:500], kind=kind,
                    att_key=key, att_name=name, att_mime=mime, att_size=len(data))
    db.add(m)
    db.commit()
    cache.put(f"chatlast:{r.id}", m.id, 3600)
    return {"id": m.id}


@router.get("/messages/{mid}/file")
def message_file(mid: int, dl: int = 0, u: User = Depends(org_user), db: Session = Depends(get_db)):
    """يُقدَّم المرفق لمن يحق له دخول الغرفة فقط (نفس فحص الدور/الوحدة/المستأجر)."""
    m = db.get(ChatMessage, mid)
    if not m or m.deleted or not m.att_key:
        raise HTTPException(404, "غير موجود")
    _room(db, u, m.room_id)
    inline = m.kind in ("image", "voice") and not dl
    return storage.response(m.att_key, m.att_name, m.att_mime or "application/octet-stream", inline=inline)
