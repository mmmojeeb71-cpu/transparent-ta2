"""المرحلة 4أ من التواصل (v10.9.16): روابط دعوة للمجموعات، صلاحيات تفصيلية (تقييدية فقط)، كتم بمدة، إعدادات الإشعارات لكل نوع، بحث شامل في الرسائل.
كل الجداول جديدة. الانضمام برابط دعوة يمرّ بنفس فحوص الجنس والعدد والحظر كالانضمام العادي. لا قنوات ولا قصص هنا (مرحلة 4ب)."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import social_rules as R
from ..core import STAFF, current, get_db, log, rate
from ..database import SocPrivacy, SocChat, SocGroupPerm, SocInvite, SocMember, SocMsg, SocMuteUntil, SocNotifPref, User, now
from ..gender import gender_of, sep_on
from ..social_ext import group_perm, privacy_of
from .social import _chat_for, _gate, _glog, _group, _hidden_chats, _int, _iso, _member, _meta_g, _student_only, _users

router = APIRouter()


# ───────────── صلاحيات المجموعة التفصيلية
class PermIn(BaseModel):
    media: str = Field(default="all", max_length=5)
    voice: str = Field(default="all", max_length=5)
    invite: str = Field(default="mods", max_length=5)


@router.get("/api/social/groups/{gid}/perms")
def perms_get(gid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid)
    return group_perm(db, c.id)


@router.put("/api/social/groups/{gid}/perms")
def perms_put(gid: int, b: PermIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    if b.media not in ("all", "mods") or b.voice not in ("all", "mods") or b.invite not in ("all", "mods"):
        raise HTTPException(422, "قيمة غير صحيحة")
    r = db.query(SocGroupPerm).filter(SocGroupPerm.chat_id == c.id).first()
    if not r:
        r = SocGroupPerm(chat_id=c.id)
        db.add(r)
    r.media, r.voice, r.invite = b.media, b.voice, b.invite
    _glog(db, c, me, "perms", detail=f"وسائط={b.media} صوت={b.voice} دعوة={b.invite}")
    db.commit()
    log(db, "social_group_perms", "info", me, target=c.title, detail=f"{b.media}/{b.voice}/{b.invite}", request=request)
    return {"ok": True, **group_perm(db, c.id)}


# ───────────── روابط الدعوة
class InvIn(BaseModel):
    hours: int = Field(default=168, ge=0, le=720)           # 0 = بلا انتهاء
    max_uses: int = Field(default=0, ge=0, le=500)


def _live(i):
    return not i.revoked and (not i.expires_at or i.expires_at > now()) and (not i.max_uses or i.uses < i.max_uses)


def _inv_dict(i):
    return {"id": i.id, "token": i.token, "path": f"/student?invite={i.token}", "expires": _iso(i.expires_at) if i.expires_at else "", "max_uses": i.max_uses, "uses": i.uses, "live": _live(i), "at": _iso(i.created_at)}


@router.post("/api/social/groups/{gid}/invites")
def inv_create(gid: int, b: InvIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid)
    can = me.role in STAFF or R.can_manage(m.role if m else "") or (group_perm(db, c.id)["invite"] == "all" and m and m.role == "member")
    if not can or c.disabled:
        raise HTTPException(403, "لا تملك صلاحية إنشاء رابط دعوة")
    rate(f"sinv:{me.id}", 20, 3600, "روابط كثيرة؛ حاول لاحقاً")
    live = [i for i in db.query(SocInvite).filter(SocInvite.chat_id == c.id, SocInvite.revoked == 0).all() if _live(i)]
    if len(live) >= 5:
        raise HTTPException(409, "لديك 5 روابط فعّالة؛ أبطل رابطاً قبل إنشاء جديد")
    i = SocInvite(token=secrets.token_urlsafe(18), chat_id=c.id, created_by=me.id, expires_at=(now() + timedelta(hours=b.hours)) if b.hours else None, max_uses=b.max_uses)
    db.add(i)
    _glog(db, c, me, "invite_new")
    db.commit()
    log(db, "social_invite_create", "info", me, target=c.title, request=request)
    return {"ok": True, "invite": _inv_dict(i)}


@router.get("/api/social/groups/{gid}/invites")
def inv_list(gid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    rows = db.query(SocInvite).filter(SocInvite.chat_id == c.id, SocInvite.revoked == 0).order_by(SocInvite.id.desc()).limit(30).all()
    return {"items": [_inv_dict(i) for i in rows]}


@router.delete("/api/social/groups/{gid}/invites/{iid}")
def inv_revoke(gid: int, iid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid)
    i = db.get(SocInvite, iid)
    if not i or i.chat_id != c.id:
        raise HTTPException(404, "الرابط غير موجود")
    if not (me.role in STAFF or R.can_manage(m.role if m else "") or i.created_by == me.id):
        raise HTTPException(403, "لا تملك صلاحية إبطال هذا الرابط")
    i.revoked = 1
    _glog(db, c, me, "invite_revoke")
    db.commit()
    log(db, "social_invite_revoke", "info", me, target=c.title, request=request)
    return {"ok": True}


def _inv_group(db, me, token):
    """يتحقق من الرابط وظهور المجموعة لهذا الطالب (نفس قواعد الانضمام العادي). رد 404 موحّد دون تسريب."""
    _student_only(me)
    i = db.query(SocInvite).filter(SocInvite.token == (token or "")[:40]).first()
    bad = HTTPException(404, "الرابط غير صالح أو منتهٍ")
    if not i or not _live(i):
        raise bad
    c = db.get(SocChat, i.chat_id)
    if not c or c.kind != "group" or c.disabled:
        raise bad
    gg, mg = _meta_g(db, c.id), gender_of(db, me.id)
    if not R.group_gender_ok(gg, mg) or (sep_on(db) and not mg):
        raise bad
    if R.mixed_hidden(sep_on(db), bool(db.query(User.id).filter(User.id == c.created_by, User.role.in_(STAFF)).first()), gg):
        raise bad
    m = _member(db, c.id, me.id)
    if m and m.banned:
        raise bad
    return i, c, m


def _count(db, c):
    return db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0


@router.get("/api/social/invites/{token}")
def inv_preview(token: str, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"sinp:{me.id}", 60, 600, "محاولات كثيرة")
    i, c, m = _inv_group(db, me, token)
    n = _count(db, c)
    st = "member" if m and m.role != "pending" else "full" if n >= _int(db, "social_group_members", 2, 500, 40) else "none"
    return {"title": c.title, "descr": c.descr or "", "members": n, "state": st, "chat_id": c.id if st == "member" else 0}


@router.post("/api/social/invites/{token}/join")
def inv_join(token: str, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"sinj:{me.id}", 20, 3600, "محاولات كثيرة؛ حاول لاحقاً")
    i, c, m = _inv_group(db, me, token)
    if m and m.role != "pending":
        return {"ok": True, "state": "member", "chat_id": c.id}
    if _count(db, c) >= _int(db, "social_group_members", 2, 500, 40):
        raise HTTPException(409, "المجموعة مكتملة العدد")
    ok = db.query(SocInvite).filter(SocInvite.id == i.id, SocInvite.revoked == 0, or_(SocInvite.max_uses == 0, SocInvite.uses < SocInvite.max_uses)).update({SocInvite.uses: SocInvite.uses + 1}, synchronize_session=False)
    if not ok:
        raise HTTPException(404, "الرابط غير صالح أو منتهٍ")
    if m:
        m.role = "member"                                       # كان طلبه معلّقاً: الدعوة تغني عن الموافقة
    else:
        db.add(SocMember(chat_id=c.id, user_id=me.id, role="member"))
    _glog(db, c, me, "join", detail="رابط دعوة")
    db.commit()
    log(db, "social_invite_join", "info", me, target=c.title, request=request)
    return {"ok": True, "state": "member", "chat_id": c.id}


# ───────────── كتم بمدة
class MuteForIn(BaseModel):
    hours: int = Field(default=0, ge=-1, le=720)            # -1 إلغاء الكتم، 0 دائم، غير ذلك ساعات


@router.post("/api/social/chats/{cid}/mute_for")
def mute_for(cid: int, b: MuteForIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    if not m:
        raise HTTPException(404, "المحادثة غير موجودة")
    row = db.query(SocMuteUntil).filter(SocMuteUntil.user_id == me.id, SocMuteUntil.chat_id == c.id).first()
    until = None
    if b.hours == -1:
        m.muted = 0
        if row:
            db.delete(row)
    else:
        m.muted = 1
        until = (now() + timedelta(hours=b.hours)) if b.hours else None
        if row:
            row.until = until
        else:
            db.add(SocMuteUntil(user_id=me.id, chat_id=c.id, until=until))
    db.commit()
    return {"ok": True, "muted": bool(m.muted), "until": _iso(until) if until else ""}


# ───────────── إعدادات الإشعارات لكل نوع
class NotifIn(BaseModel):
    dm: int = 1
    group: int = 1
    teacher: int = 1
    req: int = 1


@router.get("/api/social/notif-prefs")
def notif_get(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    r = db.query(SocNotifPref).filter(SocNotifPref.user_id == me.id).first()
    return {"dm": r.dm if r else 1, "group": r.group if r else 1, "teacher": r.teacher if r else 1, "req": r.req if r else 1}


@router.put("/api/social/notif-prefs")
def notif_put(b: NotifIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    r = db.query(SocNotifPref).filter(SocNotifPref.user_id == me.id).first()
    if not r:
        r = SocNotifPref(user_id=me.id)
        db.add(r)
    r.dm, r.group, r.teacher, r.req = (1 if b.dm else 0), (1 if b.group else 0), (1 if b.teacher else 0), (1 if b.req else 0)
    db.commit()
    return {"ok": True, "dm": r.dm, "group": r.group, "teacher": r.teacher, "req": r.req}


# ───────────── بحث شامل في رسائل محادثاتي فقط
def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("/api/social/gsearch")
def gsearch(q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    q = (q or "").strip()[:60]
    if len(q) < 2:
        return {"items": [], "q": q}
    rate(f"sgs:{me.id}", 40, 60, "بحث كثير؛ انتظر قليلاً")
    hid = _hidden_chats(db, me)
    ms = db.query(SocMember).filter(SocMember.user_id == me.id, SocMember.banned == 0, SocMember.role != "pending").all()
    ids = [x.chat_id for x in ms if x.chat_id not in hid]
    if not ids:
        return {"items": [], "q": q}
    cs = {c.id: c for c in db.query(SocChat).filter(SocChat.id.in_(ids), SocChat.disabled == 0).all()}
    rows = db.query(SocMsg).filter(SocMsg.chat_id.in_(list(cs) or [0]), SocMsg.deleted == 0, SocMsg.body.like(_like(q), escape="\\"), ~SocMsg.body.like("⟦mat:%")).order_by(SocMsg.id.desc()).limit(25).all()
    dm_ids = [r.chat_id for r in rows if cs[r.chat_id].kind == "dm"]
    peers = {}
    if dm_ids:
        for p in db.query(SocMember).filter(SocMember.chat_id.in_(set(dm_ids)), SocMember.user_id != me.id).all():
            peers[p.chat_id] = p.user_id
    us, _ = _users(db, list(peers.values()) + [r.sender_id for r in rows])
    out = []
    for r in rows:
        c = cs[r.chat_id]
        title = c.title if c.kind == "group" else "المعيد" if c.kind == "teacher" else (us[peers[c.id]].name or us[peers[c.id]].username) if peers.get(c.id) in us else "محادثة خاصة"
        u = us.get(r.sender_id)
        out.append({"id": r.id, "chat_id": c.id, "kind": c.kind, "title": title, "who": "أنت" if r.sender_id == me.id else ((u.name or u.username) if u else ""), "body": (r.body or "")[:160], "at": _iso(r.created_at)})
    return {"q": q, "items": out}


# ───────────── خصوصية التواصل (آخر ظهور / إيصالات القراءة)
class PrivIn(BaseModel):
    last_seen: str = Field(default="peers", max_length=6)
    receipts: int = 1


@router.get("/api/social/privacy")
def privacy_get(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    return privacy_of(db, me.id)


@router.put("/api/social/privacy")
def privacy_put(b: PrivIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if b.last_seen not in ("peers", "none"):
        raise HTTPException(422, "قيمة غير صحيحة")
    r = db.query(SocPrivacy).filter(SocPrivacy.user_id == me.id).first()
    if not r:
        r = SocPrivacy(user_id=me.id)
        db.add(r)
    r.last_seen, r.receipts = b.last_seen, 1 if b.receipts else 0
    db.commit()
    return {"ok": True, "last_seen": r.last_seen, "receipts": r.receipts}
