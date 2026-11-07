"""غرف الدردشة داخل المؤسسة: غرفة اجتماع الموظفين والإدارة، غرفة أولياء الأمور، وغرف مخصصة.
العزل: كل غرفة/رسالة تحمل owner_id (مستأجر المؤسسة) وinstitution_id؛ والوصول بالدور (وبالوحدة اختيارياً). النص يُعرض كنص خام فقط
(الواجهة تحوّل الروابط http/https إلى أزرار تُفتح داخل المنصة أو خارجها)."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import cache
from .core import get_db, lt, rate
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
    if RANK[u.inst_role] < RANK["dept_head"]:
        raise HTTPException(403, "إدارة الغرف للمدير ومديري الأقسام")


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
                    "roles": [ROLE_AR.get(x, x) for x in r.roles.split(",")], "unit_id": r.unit_id})
    return {"rows": out, "can_manage": RANK[u.inst_role] >= RANK["dept_head"]}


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


@router.delete("/rooms/{rid}")
def room_archive(rid: int, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _manager(u)
    r = _room(db, u, rid)
    if r.kind != "custom":
        raise HTTPException(400, "الغرف الأساسية لا تُحذف")
    if r.created_by != u.id and u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "لا تملك حذف هذه الغرفة")
    r.archived = 1
    db.commit()
    return {"ok": True}


def _msg(m: ChatMessage, names: dict, uid: int, mgr: bool):
    n = names.get(m.user_id, ("محذوف", ""))
    return {"id": m.id, "user_id": m.user_id, "name": n[0], "role": n[1], "body": "" if m.deleted else m.body, "deleted": bool(m.deleted),
            "at": lt(m.created_at), "mine": m.user_id == uid, "can_del": (not m.deleted) and (m.user_id == uid or mgr)}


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
    m.deleted, m.body = 1, ""
    db.commit()
    return {"ok": True}
