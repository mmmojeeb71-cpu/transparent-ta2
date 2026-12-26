"""المرحلة 3 من التواصل (v10.9.15): تعديل الرسالة، التفاعلات، البحث داخل المحادثة، القفز لرسالة، الوسائط المشتركة، معلومات المحادثة،
وتفضيلات المستخدم (تثبيت/أرشفة/خلفية شخصية). كل البيانات في جداول جديدة. الصلاحيات تمرّ دائماً عبر _chat_for (نفس رد 404 لغير المسموح).
ملاحظة صدق: «آخر ظهور» لم يُنفَّذ هنا (يحتاج إعدادات خصوصية المرحلة 5)."""
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import social_rules as R
from ..core import current, get_db, log, rate, setting
from ..database import Profile, SocAttach, SocChatPref, SocMember, SocMsg, SocMsgExt, SocReact, User, now
from ..social_ext import EMOJIS, decorate
from .social import BG_OK, STAFF, _atts, _card, _chat_for, _gate, _int, _iso, _msg, _my_bg, _users

router = APIRouter()
URL_RE = re.compile(r"https?://[^\s<>\"']{3,300}", re.I)


class EditIn(BaseModel):
    body: str = Field(min_length=1, max_length=6000)


@router.put("/api/social/messages/{mid}")
def edit_msg(mid: int, b: EditIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    msg = db.get(SocMsg, mid)
    if not msg:
        raise HTTPException(404, "الرسالة غير موجودة")
    c, m = _chat_for(db, me, msg.chat_id)
    mins = _int(db, "social_edit_min", 0, 1440, 15)
    if msg.sender_id != me.id or msg.deleted:
        raise HTTPException(403, "لا يمكنك تعديل هذه الرسالة")
    if not mins:
        raise HTTPException(403, "تعديل الرسائل معطّل")
    if msg.created_at and now() - msg.created_at > timedelta(minutes=mins):
        raise HTTPException(403, f"انتهت مهلة التعديل ({mins} دقيقة)")
    if (msg.body or "").startswith("⟦mat:") or db.query(SocAttach.id).filter(SocAttach.msg_id == msg.id).first():
        raise HTTPException(422, "لا يمكن تعديل رسالة فيها مرفق أو مادة محوّلة")
    if c.disabled:
        raise HTTPException(403, "المحادثة معطّلة")
    rate(f"se:{me.id}", 20, 60, "تعدّل بسرعة كبيرة؛ انتظر قليلاً")
    body = R.clean_msg(b.body, _int(db, "social_msg_max", 100, 4000, 1000))
    if not body:
        raise HTTPException(422, "الرسالة فارغة")
    if c.kind == "group" and not c.allow_links and me.role not in STAFF and not R.can_manage(m.role if m else "") and R.has_link(body):
        raise HTTPException(422, "الروابط غير مسموحة في هذه المجموعة")
    msg.body = body
    e = db.query(SocMsgExt).filter(SocMsgExt.msg_id == msg.id).first()
    if not e:
        e = SocMsgExt(msg_id=msg.id, chat_id=c.id, reply_to=0)
        db.add(e)
    e.edited_at = now()
    db.commit()
    log(db, "social_msg_edit", "info", me, target=f"chat {c.id}", detail="تعديل رسالة", request=request)
    return {"ok": True, "message": decorate(db, [_msg(msg, {me.id: me}, me.id, _atts(db, [msg]).get(msg.id))], me.id)[0]}


class ReactIn(BaseModel):
    emoji: str = Field(max_length=8)


@router.post("/api/social/messages/{mid}/react")
def react(mid: int, b: ReactIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if b.emoji not in EMOJIS:
        raise HTTPException(422, "تفاعل غير مدعوم")
    msg = db.get(SocMsg, mid)
    if not msg or msg.deleted:
        raise HTTPException(404, "الرسالة غير موجودة")
    c, m = _chat_for(db, me, msg.chat_id)
    if c.disabled and me.role not in STAFF:
        raise HTTPException(404, "المحادثة غير موجودة")
    rate(f"sr:{me.id}", 60, 60, "تتفاعل بسرعة كبيرة؛ انتظر قليلاً")
    r = db.query(SocReact).filter(SocReact.msg_id == mid, SocReact.user_id == me.id).first()
    if r and r.emoji == b.emoji:
        db.delete(r)                                            # نفس التفاعل مرة ثانية = إزالة
    elif r:
        r.emoji = b.emoji
    else:
        db.add(SocReact(msg_id=mid, chat_id=c.id, user_id=me.id, emoji=b.emoji))
    db.commit()
    cnt = dict(db.query(SocReact.emoji, func.count(SocReact.id)).filter(SocReact.msg_id == mid).group_by(SocReact.emoji).all())
    mine = db.query(SocReact.emoji).filter(SocReact.msg_id == mid, SocReact.user_id == me.id).scalar() or ""
    return {"ok": True, "react": cnt, "my_react": mine}


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("/api/social/chats/{cid}/search")
def chat_search(cid: int, q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    q = (q or "").strip()[:60]
    if len(q) < 2:
        return {"items": [], "q": q}
    rate(f"scs:{me.id}", 60, 60, "بحث كثير؛ انتظر قليلاً")
    rows = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.deleted == 0, SocMsg.body.like(_like(q), escape="\\"), ~SocMsg.body.like("⟦mat:%")).order_by(SocMsg.id.desc()).limit(30).all()
    users, _ = _users(db, [r.sender_id for r in rows])
    return {"q": q, "items": [{"id": r.id, "name": _msg(r, users, me.id)["name"], "mine": r.sender_id == me.id, "at": _iso(r.created_at), "body": (r.body or "")[:160]} for r in rows]}


@router.get("/api/social/chats/{cid}/around/{mid}")
def around(cid: int, mid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    """نافذة رسائل حول رسالة معيّنة (للقفز من نتيجة بحث/ردّ/تثبيت لرسالة قديمة غير محمّلة)."""
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    tgt = db.get(SocMsg, mid)
    if not tgt or tgt.chat_id != c.id:
        raise HTTPException(404, "الرسالة غير موجودة")
    a = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.id <= mid).order_by(SocMsg.id.desc()).limit(21).all()
    z = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.id > mid).order_by(SocMsg.id).limit(20).all()
    rows = list(reversed(a)) + z
    users, _ = _users(db, [r.sender_id for r in rows])
    at = _atts(db, rows)
    items = decorate(db, [_msg(r, users, me.id, at.get(r.id)) for r in rows], me.id)
    first = db.query(func.min(SocMsg.id)).filter(SocMsg.chat_id == c.id).scalar() or 0
    return {"items": items, "more": bool(rows) and rows[0].id > first, "target": mid}


def _links(body):
    return [u.rstrip(".,;:!?)،") for u in URL_RE.findall(body or "")][:5]


@router.get("/api/social/chats/{cid}/shared")
def shared(cid: int, tab: str = "media", before: int = 0, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    if tab not in ("media", "files", "audio", "links"):
        raise HTTPException(422, "تبويب غير صحيح")
    lim = 30
    if tab == "links":
        q = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.deleted == 0, SocMsg.body.like("%http%"), ~SocMsg.body.like("⟦mat:%"))
        if before:
            q = q.filter(SocMsg.id < before)
        rows = q.order_by(SocMsg.id.desc()).limit(lim * 2).all()
        users, _ = _users(db, [r.sender_id for r in rows])
        out = [{"id": r.id, "at": _iso(r.created_at), "name": _msg(r, users, me.id)["name"], "links": ls} for r in rows for ls in [_links(r.body)] if ls][:lim]
        return {"tab": tab, "items": out, "more": len(rows) >= lim * 2}
    kinds = {"media": ("image", "video"), "files": ("file",), "audio": ("audio",)}[tab]
    q = db.query(SocAttach, SocMsg).join(SocMsg, SocMsg.id == SocAttach.msg_id).filter(SocAttach.chat_id == c.id, SocAttach.kind.in_(kinds), SocMsg.deleted == 0)
    if before:
        q = q.filter(SocMsg.id < before)
    rows = q.order_by(SocMsg.id.desc()).limit(lim + 1).all()
    more = len(rows) > lim
    rows = rows[:lim]
    users, _ = _users(db, [r[1].sender_id for r in rows])
    atts = _atts(db, [r[1] for r in rows])
    out = []
    for a, msg in rows:
        d = _msg(msg, users, me.id, atts.get(msg.id))
        out.append({"id": msg.id, "at": d["at"], "name": d["name"], "att": d.get("att")})
    return {"tab": tab, "items": out, "more": more}


@router.get("/api/social/chats/{cid}/info")
def info(cid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    """معلومات المحادثة من الرأس: الطرف الآخر (فردي) أو الوصف والأعضاء (مجموعة)، مع عدّادات الوسائط المشتركة."""
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    def n_att(kinds):
        return db.query(func.count(SocAttach.id)).join(SocMsg, SocMsg.id == SocAttach.msg_id).filter(SocAttach.chat_id == c.id, SocAttach.kind.in_(kinds), SocMsg.deleted == 0).scalar() or 0
    d = {"id": c.id, "kind": c.kind, "title": c.title if c.kind != "community" else "المجتمع", "counts": {"media": n_att(("image", "video")), "files": n_att(("file",)), "audio": n_att(("audio",)),
         "links": db.query(func.count(SocMsg.id)).filter(SocMsg.chat_id == c.id, SocMsg.deleted == 0, SocMsg.body.like("%http%"), ~SocMsg.body.like("⟦mat:%")).scalar() or 0},
         "my_bg": _my_bg(db, me.id, c.id), "bgs": [b for b in BG_OK if b]}
    pf = db.query(SocChatPref).filter(SocChatPref.user_id == me.id, SocChatPref.chat_id == c.id).first()
    d["pinned"] = bool(pf and pf.pinned); d["archived"] = bool(pf and pf.archived)
    if c.kind == "dm":
        p = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id).first()
        if p:
            us, ps = _users(db, [p.user_id])
            u = us.get(p.user_id)
            if u:
                d["peer"] = _card(u, ps.get(p.user_id), {"bio": (ps[p.user_id].bio if p.user_id in ps else "") or ""})
    elif c.kind == "group":
        d["descr"] = c.descr or ""
        rows = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.banned == 0, SocMember.role != "pending").order_by(SocMember.id).limit(60).all()
        d["members_total"] = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.banned == 0, SocMember.role != "pending").scalar() or 0
        us, ps = _users(db, [r.user_id for r in rows])
        d["members"] = [_card(us[r.user_id], ps.get(r.user_id), {"role": r.role}) for r in rows if r.user_id in us]
    return d


class PrefIn(BaseModel):
    pinned: int = -1
    archived: int = -1
    bg: str = Field(default="~", max_length=16)


@router.post("/api/social/chats/{cid}/pref")
def chat_pref(cid: int, b: PrefIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    if not m and c.kind != "community":
        raise HTTPException(403, "غير متاح لهذه المحادثة")
    pf = db.query(SocChatPref).filter(SocChatPref.user_id == me.id, SocChatPref.chat_id == c.id).first()
    if not pf:
        pf = SocChatPref(user_id=me.id, chat_id=c.id, pinned=0, archived=0, bg="")
        db.add(pf)
    if b.pinned in (0, 1):
        if b.pinned and not pf.pinned:
            mx = _int(db, "social_pin_max", 1, 10, 3)
            if (db.query(func.count(SocChatPref.id)).filter(SocChatPref.user_id == me.id, SocChatPref.pinned == 1).scalar() or 0) >= mx:
                raise HTTPException(422, f"الحد الأقصى للمحادثات المثبّتة {mx}")
        pf.pinned = b.pinned
        pf.pinned_at = now() if b.pinned else None
        if b.pinned:
            pf.archived = 0                                     # المثبّتة لا تكون مؤرشفة
    if b.archived in (0, 1):
        pf.archived = b.archived
        if b.archived:
            pf.pinned = 0
    if b.bg != "~":
        if b.bg not in BG_OK:
            raise HTTPException(422, "خلفية غير معروفة")
        pf.bg = b.bg
    db.commit()
    return {"ok": True, "pinned": bool(pf.pinned), "archived": bool(pf.archived), "bg": pf.bg or ""}
