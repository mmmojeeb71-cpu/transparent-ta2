"""التواصل الاجتماعي للطلاب (v10.4): بحث الزملاء، طلبات الصداقة، المحادثات الخاصة، المجموعات، المجتمع، ومحادثة المعيد.
العزل: كل الاستعلامات داخل مستأجر المعيد تلقائياً (db.tenant). لا يقرأ محادثة إلا أطرافها؛ والمعيد لا يصل لرسائل الطلاب الخاصة
والمجموعات إلا عبر بلاغ (ويُسجَّل الاطلاع). النص والصور والتسجيل الصوتي والروابط، مع فصل الجنس الاختياري. الإعدادات كلها من لوحة المعيد (TENANT_KEYS)."""
import secrets
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..core import STAFF, current, get_db, log, rate, setting
from ..database import (Batch, Friendship, GenderRec, Profile, SocAttach, SocAttachMeta, SocChat, SocChatMeta, SocChatStyle, SocLog, SocChatPref, SocMember, SocMsg, SocMsgExt, SocMuteUntil, SocPref, SocReport, SocSaved, User, UserBlock, now)
from ..notify import notify_many
from .. import filetype, push, storage
from ..gender import gender_of, gmap, sep_on
from .. import social_rules as R
from ..social_ext import channel_ids, decorate, expire_mutes, media_ok, notif_ok, presence_for, privacy_of, receipts_on

router = APIRouter()


# ───────────────────────── مساعدات
def _iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ") if d else ""


def _nm(u):
    return (u.name or u.username) if u else "حساب محذوف"


def _int(db, key, lo, hi, default):
    return R.clamp(setting(db, key), lo, hi, default)


def _gate(db, me: User):
    """الطالب يحتاج تفعيل المعيد للميزة؛ المعيد دائماً مسموح (للإشراف). غير ذلك مرفوض."""
    if me.status != "active" or me.role not in ("student",) + STAFF:
        raise HTTPException(403, "غير مسموح")
    if me.role == "student" and setting(db, "social_enabled") != "1":
        raise HTTPException(403, "لم يفعّل معيدك ميزة التواصل بعد")


def _student_only(me: User):
    if me.role != "student":
        raise HTTPException(403, "هذا الإجراء للطلاب")


def _tenant(db, me):
    return getattr(db, "tenant", None) or me.owner_id


def _blocked(db, a: int, b: int) -> bool:
    return db.query(UserBlock.id).filter(or_((UserBlock.user_id == a) & (UserBlock.blocked_id == b),
                                             (UserBlock.user_id == b) & (UserBlock.blocked_id == a))).first() is not None


def _friend_row(db, a: int, b: int):
    return db.query(Friendship).filter(Friendship.pair == R.pair_key(a, b)).first()


def _are_friends(db, a: int, b: int) -> bool:
    f = _friend_row(db, a, b)
    return bool(f and f.status == "accepted")


def _pref(db, uid: int):
    return db.query(SocPref).filter(SocPref.user_id == uid).first()


def _member(db, cid: int, uid: int):
    return db.query(SocMember).filter(SocMember.chat_id == cid, SocMember.user_id == uid).first()


def _metas(db, ids) -> dict:
    ids = list({int(i) for i in ids if i})
    return {c: g for c, g in db.query(SocChatMeta.chat_id, SocChatMeta.gender).filter(SocChatMeta.chat_id.in_(ids)).all()} if ids else {}


def _meta_g(db, cid: int) -> str:
    """جنس المجموعة/المجتمع: m شباب • f بنات • x مختلطة (لا سجل = مختلطة)."""
    return _metas(db, [cid]).get(cid) or "x"


def _chat_visible(db, me: User, c, peer_g=None) -> bool:
    """فصل الرؤية للطالب (يُطبَّق في الخادم): محادثة خاصة مع الجنس الآخر، أو مجموعة/مجتمع لجنس غيره = غير مرئية (404)."""
    if me.role != "student":
        return True
    sep, mg = sep_on(db), gender_of(db, me.id)
    if c.kind == "dm":
        if peer_g is None:
            p = db.query(SocMember.user_id).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id).scalar()
            peer_g = gender_of(db, p) if p else ""
        return R.side_ok(sep, mg, peer_g)
    if c.kind == "group":
        return R.group_gender_ok(_meta_g(db, c.id), mg)
    if c.kind == "community":
        return R.community_gender(sep, mg) == _meta_g(db, c.id)
    return True


def _hidden_chats(db, me: User) -> set:
    """معرفات محادثات الطالب المخفية بسبب الفصل (لإخفائها من القوائم والعدّادات)."""
    if me.role != "student":
        return set()
    sep, mg = sep_on(db), gender_of(db, me.id)
    ids = [m.chat_id for m in db.query(SocMember).filter(SocMember.user_id == me.id).all()]
    if not ids:
        return set()
    cs = db.query(SocChat).filter(SocChat.id.in_(ids)).all()
    metas = _metas(db, [c.id for c in cs if c.kind == "group"])
    dms = [c.id for c in cs if c.kind == "dm"]
    peers = {m.chat_id: m.user_id for m in db.query(SocMember).filter(SocMember.chat_id.in_(dms or [0]), SocMember.user_id != me.id).all()} if dms else {}
    pg = gmap(db, peers.values())
    out = set()
    for c in cs:
        if c.kind == "dm" and not R.side_ok(sep, mg, pg.get(peers.get(c.id), "")):
            out.add(c.id)
        elif c.kind == "group" and not R.group_gender_ok(metas.get(c.id) or "x", mg):
            out.add(c.id)
    return out


def _ping(db, me, uids, title, body, url, dedupe="", push_it=True, kind=""):
    """إشعار داخل المنصة + دفع للجوال (يفشل بصمت ولا يعطّل العملية). kind يحترم إعدادات الإشعارات لكل نوع."""
    try:
        ids = notify_many(db, _tenant(db, me), notif_ok(db, [u for u in uids if u and u != me.id], kind), title, body, "social", url, dedupe)
        db.commit()
        if push_it and ids:
            push.push_users(ids, title, body, url, "soc")
    except Exception:                                           # noqa: BLE001
        db.rollback()


def _tz_minutes(db) -> int:
    try:
        tz = float(setting(db, "tz_offset") or 3)
    except ValueError:
        tz = 3.0
    t = datetime.utcnow() + timedelta(hours=tz)
    return t.hour * 60 + t.minute


def _teacher_gate(db):
    return R.teacher_gate(R.choice(setting(db, "social_teacher_chat"), R.TEACHER_MODES, "closed"), setting(db, "social_teacher_hours"), _tz_minutes(db))


def _card(u, pf=None, extra=None):
    d = {"id": u.id, "name": _nm(u), "username": u.username if u else "", "avatar": bool(pf and pf.avatar), "v": int(pf.updated_at.timestamp()) if pf and pf.updated_at else 0}
    if extra:
        d.update(extra)
    return d


def _users(db, ids):
    ids = list({int(i) for i in ids if i})
    if not ids:
        return {}, {}
    us = {u.id: u for u in db.query(User).filter(User.id.in_(ids)).all()}
    ps = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_(ids)).all()}
    return us, ps


def _get_or_create_chat(db, kind, pair, **kw):
    c = db.query(SocChat).filter(SocChat.pair == pair).first() if pair else None
    if c:
        return c, False
    c = SocChat(kind=kind, pair=pair, **kw)
    db.add(c)
    try:
        db.flush()
    except Exception:                                           # noqa: BLE001   سباق إنشاء متزامن: نقرأ ما أنشأه الطرف الآخر
        db.rollback()
        c = db.query(SocChat).filter(SocChat.pair == pair).first()
        if not c:
            raise
        return c, False
    return c, True


def _chat_for(db, me: User, cid: int):
    """يعيد (chat, member|None). نفس الرد 404 لغير الموجود وغير المسموح (لا تسريب)."""
    c = db.get(SocChat, cid)
    if not c:
        raise HTTPException(404, "المحادثة غير موجودة")
    staff = me.role in STAFF
    if c.kind == "community":
        if not staff and (setting(db, "social_community") != "1" or not _chat_visible(db, me, c)):
            raise HTTPException(404, "المحادثة غير موجودة")
        return c, None
    if c.kind == "teacher":
        if staff:
            return c, None
        m = _member(db, c.id, me.id)
        if not m:
            raise HTTPException(404, "المحادثة غير موجودة")
        return c, m
    m = _member(db, c.id, me.id)
    if not m or m.banned or m.role == "pending" or (c.disabled and not staff) or not _chat_visible(db, me, c):
        raise HTTPException(404, "المحادثة غير موجودة")
    return c, m


def _msg(m, users, me_id, att=None):
    u = users.get(m.sender_id)
    d = {"id": m.id, "sender": m.sender_id, "name": _nm(u), "body": "" if m.deleted else m.body, "deleted": bool(m.deleted),
         "at": _iso(m.created_at), "mine": m.sender_id == me_id}
    if att and not m.deleted:
        d["att"] = {"id": att.id, "kind": att.kind, "dur": att.dur, "size": att.size}
        mt = getattr(att, "_meta", None)
        if att.kind in ("file", "video"):
            d["att"].update(fn=(mt.orig_name if mt else "") or "ملف", ext=(mt.ext if mt else att.mime) or "", thumb=bool(mt and mt.thumb_name))
    return d


def _atts(db, msgs) -> dict:
    ids = [m.id for m in msgs if m]
    rows = db.query(SocAttach).filter(SocAttach.msg_id.in_(ids)).all() if ids else []
    ext_ids = [a.id for a in rows if a.kind in ("file", "video")]
    if ext_ids:                                                 # بيانات الملف/الفيديو (الاسم الأصلي، الامتداد، الغلاف)
        mm = {x.attach_id: x for x in db.query(SocAttachMeta).filter(SocAttachMeta.attach_id.in_(ext_ids)).all()}
        for a in rows:
            a._meta = mm.get(a.id)
    return {a.msg_id: a for a in rows}


# ───────────────────────── الإعداد والعدّادات
@router.get("/api/social/config")
def config(db: Session = Depends(get_db), me: User = Depends(current)):
    if me.status != "active" or me.role not in ("student",) + STAFF:
        raise HTTPException(403, "غير مسموح")
    on = setting(db, "social_enabled") == "1"
    if me.role == "student" and not on:
        return {"enabled": False}
    ok, why = _teacher_gate(db)
    pr = _pref(db, me.id)
    cmode = R.choice(setting(db, "social_group_create"), R.CREATE_MODES, "teachers")
    return {"enabled": on, "role": "student" if me.role == "student" else "staff", "dm": setting(db, "social_dm") == "1",
            "community": setting(db, "social_community") == "1", "community_post": setting(db, "social_community_post") == "1",
            "can_create_group": me.role in STAFF or cmode == "students",
            "teacher": {"mode": R.choice(setting(db, "social_teacher_chat"), R.TEACHER_MODES, "closed"), "open_now": ok, "reason": why,
                        "hours": setting(db, "social_teacher_hours")},
            "gender": gender_of(db, me.id) if me.role == "student" else "", "sep": sep_on(db),
            "images": setting(db, "social_images") == "1", "voice": setting(db, "social_voice") == "1",
            "voice_sec": _int(db, "social_voice_sec", 10, 600, 120), "media_kb": _int(db, "social_media_kb", 200, 10000, 2500), "img_batch": _int(db, "social_img_batch", 1, 30, 10),
            "files": setting(db, "social_files") == "1", "video": setting(db, "social_video") == "1", "file_mb": _int(db, "social_file_mb", 1, 100, 10),
            "video_mb": _int(db, "social_video_mb", 1, 100, 25), "video_sec": _int(db, "social_video_sec", 10, 3600, 300), "file_types": R.parse_doc_types(setting(db, "social_file_types")),
            "video_transcode": False, "chunk": 1048576, "edit_min": _int(db, "social_edit_min", 0, 1440, 15), "stories": setting(db, "social_stories") == "1", "story_hours": _int(db, "social_story_hours", 1, 72, 24), "pin_max": _int(db, "social_pin_max", 1, 10, 3),
            "max_msg": _int(db, "social_msg_max", 100, 4000, 1000), "max_members": _int(db, "social_group_members", 2, 500, 40),
            "prefs": {"req_from": pr.req_from if pr else "all", "msg_from": pr.msg_from if pr else "friends"}, "privacy": privacy_of(db, me.id)}


class PrefIn(BaseModel):
    req_from: str = "all"
    msg_from: str = "friends"


@router.put("/api/social/prefs")
def set_prefs(b: PrefIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rate(f"spf:{me.id}", 20, 60)
    pr = _pref(db, me.id)
    if not pr:
        pr = SocPref(user_id=me.id)
        db.add(pr)
    pr.req_from, pr.msg_from = R.choice(b.req_from, ("all", "none"), "all"), R.choice(b.msg_from, ("friends", "none"), "friends")
    db.commit()
    return {"ok": True, "req_from": pr.req_from, "msg_from": pr.msg_from}


@router.get("/api/social/unread")
def unread(db: Session = Depends(get_db), me: User = Depends(current)):
    """عدّاد خفيف للنقطة الحمراء (يُستدعى بالاستطلاع الدوري)."""
    if me.status != "active" or me.role not in ("student",) + STAFF:
        return {"n": 0, "requests": 0}
    if me.role == "student" and setting(db, "social_enabled") != "1":
        return {"n": 0, "requests": 0}
    if me.role in STAFF:
        n = (db.query(func.count(SocMsg.id)).join(SocChat, SocChat.id == SocMsg.chat_id)
             .filter(SocChat.kind == "teacher", SocChat.archived == 0, SocMsg.sender_id == SocChat.created_by, SocMsg.deleted == 0, SocMsg.id > SocChat.staff_read_id).scalar() or 0)
        rep = db.query(func.count(SocReport.id)).filter(SocReport.status == "open").scalar() or 0
        return {"n": int(n), "requests": 0, "reports": int(rep)}
    expire_mutes(db, [me.id])
    hid = _hidden_chats(db, me)
    n = (db.query(func.count(SocMsg.id)).join(SocMember, (SocMember.chat_id == SocMsg.chat_id) & (SocMember.user_id == me.id))
         .filter(SocMember.banned == 0, SocMember.muted == 0, SocMember.role != "pending", SocMsg.sender_id != me.id, SocMsg.deleted == 0, SocMsg.id > SocMember.last_read_id,
                 ~SocMsg.chat_id.in_(list(hid) or [0])).scalar() or 0)
    rq = db.query(func.count(Friendship.id)).filter(Friendship.b_id == me.id, Friendship.status == "pending").scalar() or 0
    return {"n": int(n), "requests": int(rq)}


# ───────────────────────── البحث والصداقة
@router.get("/api/social/search")
def search(q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rate(f"ssr:{me.id}", 40, 60, "عمليات بحث كثيرة، انتظر قليلاً")
    q = R.clean_text(q, 40).lower()
    if len(q) < 2:
        return {"items": [], "hint": "اكتب حرفين على الأقل من الاسم أو اسم المستخدم"}
    like = "%" + q.replace("%", "").replace("_", "") + "%"
    qry = db.query(User).filter(User.role == "student", User.id != me.id, User.status == "active", or_(User.name.ilike(like), User.username.ilike(like)))
    if sep_on(db):                                              # فصل تام: نفس الجنس فقط، ومن لم يُحدَّد جنسه (أو جنسي) خارج البحث
        mg = gender_of(db, me.id)
        if not mg:
            return {"items": [], "hint": "لم يحدد المعيد جنسك بعد؛ سيظهر البحث بعد تحديده"}
        qry = qry.filter(User.id.in_(db.query(GenderRec.user_id).filter(GenderRec.gender == mg)))
    rows = qry.order_by(User.name).limit(40).all()                # كل المطابقين (حتى لو واحداً)؛ الاسم قد يتكرر فنعرض اسم المستخدم للتمييز                    # كل المطابقين (حتى لو واحداً)؛ الاسم قد يتكرر فنعرض اسم المستخدم للتمييز
    ids = [r.id for r in rows]
    hidden = {p.user_id for p in db.query(Profile).filter(Profile.hidden == 1, Profile.user_id.in_(ids or [0])).all()}
    blocked = {r[0] if r[1] == me.id else r[1] for r in db.query(UserBlock.user_id, UserBlock.blocked_id)
               .filter(or_((UserBlock.user_id == me.id) & UserBlock.blocked_id.in_(ids or [0]), (UserBlock.blocked_id == me.id) & UserBlock.user_id.in_(ids or [0]))).all()}
    fr = {(f.b_id if f.a_id == me.id else f.a_id): f for f in db.query(Friendship).filter(or_(Friendship.a_id == me.id, Friendship.b_id == me.id)).all()}
    prefs = {p.user_id: p for p in db.query(SocPref).filter(SocPref.user_id.in_(ids or [0])).all()}
    ps = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_(ids or [0])).all()}
    bs = {b.id: b.name for b in db.query(Batch).all()}
    items = []
    for u in rows:
        if u.id in hidden or u.id in blocked:
            continue
        f = fr.get(u.id)
        st = "none" if not f else ("friend" if f.status == "accepted" else ("sent" if f.status == "pending" and f.a_id == me.id else ("received" if f.status == "pending" else "none")))
        can = st == "none" and (prefs.get(u.id).req_from if prefs.get(u.id) else "all") != "none"
        p = ps.get(u.id)
        items.append(_card(u, p, {"batch": bs.get(u.batch_id, ""), "bio": (p.bio if p else "") or "", "rel": st, "can_request": can}))
    return {"items": items[:20], "hint": ""}


class UidIn(BaseModel):
    user_id: int


@router.post("/api/social/friends/request")
def friend_request(b: UidIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rate(f"sfr:{me.id}", _int(db, "social_req_per_hour", 1, 200, 15), 3600, "أرسلت طلبات كثيرة؛ حاول لاحقاً")
    t = db.get(User, b.user_id)
    if not t or t.id == me.id or t.role != "student" or t.status != "active" or _blocked(db, me.id, t.id):
        raise HTTPException(404, "المستخدم غير موجود")                # نفس الرد للحظر وعدم الوجود
    if not R.side_ok(sep_on(db), gender_of(db, me.id), gender_of(db, t.id)):
        raise HTTPException(404, "المستخدم غير موجود")                # الفصل بالجنس: لا تسريب بوجوده
    pr = _pref(db, t.id)
    if pr and pr.req_from == "none":
        raise HTTPException(403, "هذا الزميل لا يستقبل طلبات صداقة")
    f = _friend_row(db, me.id, t.id)
    age = (datetime.utcnow() - f.updated_at).total_seconds() if f and f.updated_at else 1e9
    d = R.request_decision(f.status if f else None, bool(f and f.a_id == me.id), age)
    if d.startswith("err:"):
        raise HTTPException(409, d[4:])
    if d == "create":
        f = Friendship(pair=R.pair_key(me.id, t.id), a_id=me.id, b_id=t.id, status="pending")
        db.add(f)
        try:
            db.flush()
        except Exception:                                       # noqa: BLE001  سباق: طلب متزامن
            db.rollback()
            raise HTTPException(409, "الطلب موجود بالفعل")
    elif d == "reopen":
        f.a_id, f.b_id, f.status, f.updated_at = me.id, t.id, "pending", now()
    else:                                                       # accept: الطرف الآخر أرسل لي طلباً سابقاً ← نقبله
        f.status, f.updated_at = "accepted", now()
    db.commit()
    log(db, "social_friend_" + ("accept" if d == "accept" else "request"), "info", me, target=t.username, request=request)
    if d == "accept":
        _ping(db, me, [t.id], "قبل طلب صداقتك", f"{_nm(me)} أصبح صديقك", "/student?soc=friends", f"fa{f.pair}:{int(time.time() // 3600)}", kind="req")
        return {"ok": True, "status": "accepted"}
    _ping(db, me, [t.id], "طلب صداقة جديد", f"{_nm(me)} يريد أن يصبح صديقك", "/student?soc=friends", f"fr{f.pair}:{int(time.time() // 3600)}", kind="req")
    return {"ok": True, "status": "pending"}


@router.get("/api/social/friends")
def friends(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rows = db.query(Friendship).filter(or_(Friendship.a_id == me.id, Friendship.b_id == me.id), Friendship.status.in_(("pending", "accepted"))).all()
    users, ps = _users(db, [x for f in rows for x in (f.a_id, f.b_id)])
    sep, mg = sep_on(db), gender_of(db, me.id)
    gm = gmap(db, users.keys()) if sep else {}
    out = {"friends": [], "incoming": [], "outgoing": [], "blocked": []}
    for f in rows:
        other = f.b_id if f.a_id == me.id else f.a_id
        u = users.get(other)
        if not u or u.status != "active" or not R.side_ok(sep, mg, gm.get(other, "")):
            continue
        c = _card(u, ps.get(other), {"since": _iso(f.updated_at)})
        if f.status == "accepted":
            out["friends"].append(c)
        elif f.b_id == me.id:
            out["incoming"].append(c)
        else:
            out["outgoing"].append(c)
    bl = db.query(UserBlock).filter(UserBlock.user_id == me.id).all()
    bu, bp = _users(db, [x.blocked_id for x in bl])
    out["blocked"] = [_card(bu[x.blocked_id], bp.get(x.blocked_id)) for x in bl if x.blocked_id in bu]
    out["friends"].sort(key=lambda c: c["name"])
    return out


def _friend_act(db, me, other_id: int, action: str, request):
    f = _friend_row(db, me.id, other_id)
    if not f or not R.friend_action_ok(f.status, f.b_id == me.id, f.a_id == me.id, action):
        raise HTTPException(404, "الطلب غير موجود أو لم يعد قابلاً لهذا الإجراء")
    f.status, f.updated_at = {"accept": "accepted", "decline": "declined", "cancel": "canceled"}[action], now()
    db.commit()
    log(db, "social_friend_" + action, "info", me, target=str(other_id), request=request)
    if action == "accept":
        _ping(db, me, [other_id], "قبل طلب صداقتك", f"{_nm(me)} أصبح صديقك", "/student?soc=friends", f"fa{f.pair}:{int(time.time() // 3600)}", kind="req")
    return {"ok": True, "status": f.status}


@router.post("/api/social/friends/{uid}/accept")
def f_accept(uid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    return _friend_act(db, me, uid, "accept", request)


@router.post("/api/social/friends/{uid}/decline")
def f_decline(uid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    return _friend_act(db, me, uid, "decline", request)


@router.post("/api/social/friends/{uid}/cancel")
def f_cancel(uid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    return _friend_act(db, me, uid, "cancel", request)


@router.delete("/api/social/friends/{uid}")
def unfriend(uid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    f = _friend_row(db, me.id, uid)
    if not f or f.status != "accepted":
        raise HTTPException(404, "ليس في أصدقائك")
    f.status, f.updated_at = "canceled", now()
    db.commit()
    log(db, "social_unfriend", "info", me, target=str(uid), request=request)
    return {"ok": True}


@router.post("/api/social/block")
def block(b: UidIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rate(f"sbl:{me.id}", 30, 3600)
    t = db.get(User, b.user_id)
    if not t or t.id == me.id or t.role != "student":
        raise HTTPException(404, "المستخدم غير موجود")
    if not db.query(UserBlock.id).filter(UserBlock.user_id == me.id, UserBlock.blocked_id == t.id).first():
        db.add(UserBlock(user_id=me.id, blocked_id=t.id))
    f = _friend_row(db, me.id, t.id)
    if f and f.status in ("accepted", "pending"):
        f.status, f.updated_at = "canceled", now()
    db.commit()
    log(db, "social_block", "info", me, target=t.username, request=request)
    return {"ok": True}


@router.delete("/api/social/block/{uid}")
def unblock(uid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    db.query(UserBlock).filter(UserBlock.user_id == me.id, UserBlock.blocked_id == uid).delete()
    db.commit()
    log(db, "social_unblock", "info", me, target=str(uid), request=request)
    return {"ok": True}


# ───────────────────────── المحادثات: القائمة والرسائل
@router.get("/api/social/chats")
def chats(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    expire_mutes(db, [me.id])
    ms = db.query(SocMember).filter(SocMember.user_id == me.id, SocMember.banned == 0, SocMember.role != "pending").all()
    hid = _hidden_chats(db, me)
    mm = {m.chat_id: m for m in ms if m.chat_id not in hid}
    cs = db.query(SocChat).filter(SocChat.id.in_(list(mm) or [0]), SocChat.disabled == 0).all() if mm else []
    ids = [c.id for c in cs]
    last = {}
    if ids:
        mx = db.query(func.max(SocMsg.id)).filter(SocMsg.chat_id.in_(ids)).group_by(SocMsg.chat_id).all()
        last = {m.chat_id: m for m in db.query(SocMsg).filter(SocMsg.id.in_([r[0] for r in mx] or [0])).all()}
    unread = {}
    if ids:
        unread = dict(db.query(SocMsg.chat_id, func.count(SocMsg.id)).join(SocMember, (SocMember.chat_id == SocMsg.chat_id) & (SocMember.user_id == me.id))
                      .filter(SocMsg.chat_id.in_(ids), SocMsg.sender_id != me.id, SocMsg.deleted == 0, SocMsg.id > SocMember.last_read_id).group_by(SocMsg.chat_id).all())
    peers = {}
    dms = [c for c in cs if c.kind == "dm"]
    if dms:
        for m in db.query(SocMember).filter(SocMember.chat_id.in_([c.id for c in dms]), SocMember.user_id != me.id).all():
            peers[m.chat_id] = m.user_id
    users, ps = _users(db, list(peers.values()) + [c.created_by for c in cs if c.kind == "teacher"])
    metas = _metas(db, [c.id for c in cs if c.kind in ("group", "community")])
    chset = channel_ids(db, ids)
    prefs = {p.chat_id: p for p in db.query(SocChatPref).filter(SocChatPref.user_id == me.id, SocChatPref.chat_id.in_(ids or [0])).all()}
    out = []
    for c in cs:
        l = last.get(c.id)
        d = {"id": c.id, "kind": c.kind, "unread": int(unread.get(c.id, 0)), "muted": bool(mm[c.id].muted), "role": mm[c.id].role, "status": c.status if c.kind == "teacher" else "",
             "last": ({"body": R.preview("" if l.deleted else l.body), "at": _iso(l.created_at), "mine": l.sender_id == me.id} if l else None), "at": _iso(c.last_at)}
        if c.kind == "dm":
            pid = peers.get(c.id)
            d.update(title=_nm(users.get(pid)), peer=_card(users[pid], ps.get(pid)) if pid in users else None)
        elif c.kind == "teacher":
            d.update(title="المعيد")
        else:
            d.update(title=c.title, privacy=c.privacy, gender=metas.get(c.id, "x"))
        d["channel"] = c.id in chset
        pf = prefs.get(c.id)
        d["pinned"] = bool(pf and pf.pinned)
        d["archived"] = bool(pf and pf.archived)
        out.append(d)
    out.sort(key=lambda x: x["at"], reverse=True)
    out.sort(key=lambda x: 0 if x["pinned"] else 1)                # المثبّتة أولاً (الترتيب الزمني ثابت داخل كل مجموعة)
    return {"items": out}


@router.post("/api/social/dm/{uid}")
def open_dm(uid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    if setting(db, "social_dm") != "1":
        raise HTTPException(403, "المحادثات الخاصة معطّلة")
    t = db.get(User, uid)
    if not t or t.role != "student" or t.status != "active" or t.id == me.id or _blocked(db, me.id, t.id):
        raise HTTPException(404, "المستخدم غير موجود")
    if not R.side_ok(sep_on(db), gender_of(db, me.id), gender_of(db, t.id)):
        raise HTTPException(404, "المستخدم غير موجود")
    if not _are_friends(db, me.id, t.id):
        raise HTTPException(403, "المحادثة الخاصة تُفتح بعد قبول طلب الصداقة")
    c, new = _get_or_create_chat(db, "dm", "dm:" + R.pair_key(me.id, t.id), created_by=me.id)
    if new:
        db.add(SocMember(chat_id=c.id, user_id=me.id, role="member"))
        db.add(SocMember(chat_id=c.id, user_id=t.id, role="member"))
    db.commit()
    return {"chat_id": c.id}


def _can_post(db, me, c, m):
    """هل يستطيع me الكتابة الآن في c؟ يرفع HTTPException بسبب مفهوم."""
    staff = me.role in STAFF
    if c.kind == "dm":
        peer = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id).first()
        if setting(db, "social_dm") != "1":
            raise HTTPException(403, "المحادثات الخاصة معطّلة")
        if not peer or _blocked(db, me.id, peer.user_id) or not _are_friends(db, me.id, peer.user_id):
            raise HTTPException(403, "لا يمكن المراسلة: لستما صديقين أو تم الحظر")
        if not R.side_ok(sep_on(db), gender_of(db, me.id), gender_of(db, peer.user_id)):
            raise HTTPException(403, "المراسلة متاحة بين الطلاب من نفس الجنس فقط")
        pr = _pref(db, peer.user_id)
        if pr and pr.msg_from == "none":
            raise HTTPException(403, "هذا الزميل لا يستقبل رسائل")
    elif c.kind == "group":
        if not R.can_send_group(c.send_perm, m.role if m else "", staff):
            raise HTTPException(403, "الكتابة في هذه المجموعة للمشرفين فقط")
    elif c.kind == "community":
        if setting(db, "social_community") != "1" and not staff:
            raise HTTPException(403, "المجتمع مغلق")
        if not staff and setting(db, "social_community_post") != "1":
            raise HTTPException(403, "النشر في المجتمع للمعيد فقط حالياً")
    elif c.kind == "teacher" and not staff:
        ok, why = _teacher_gate(db)
        if not ok:
            raise HTTPException(403, why)


class MsgIn(BaseModel):
    body: str = Field(default="", max_length=6000)
    client_id: str = Field(default="", max_length=40)
    reply_to: int = Field(default=0, ge=0)


@router.get("/api/social/chats/{cid}/messages")
def messages(cid: int, after: int = 0, before: int = 0, limit: int = 40, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    limit = max(1, min(limit, 100))
    q = db.query(SocMsg).filter(SocMsg.chat_id == c.id)
    if after > 0:
        rows = q.filter(SocMsg.id > after).order_by(SocMsg.id).limit(limit).all()
        more = False
    else:
        if before > 0:
            q = q.filter(SocMsg.id < before)
        rows = q.order_by(SocMsg.id.desc()).limit(limit + 1).all()
        more = len(rows) > limit
        rows = list(reversed(rows[:limit]))
    users, _ = _users(db, [r.sender_id for r in rows])
    peer_read = 0
    presence = None
    if c.kind in ("dm",):
        p = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id).first()
        peer_read = p.last_read_id if p else 0
        if p and not receipts_on(db, me.id, p.user_id):
            peer_read = 0                                       # إيصالات القراءة موقوفة عند أحد الطرفين
        if p and not after and not before:
            presence = presence_for(db, me.id, p.user_id)
    elif c.kind == "teacher":
        peer_read = c.staff_read_id if me.role == "student" else (db.query(SocMember.last_read_id).filter(SocMember.chat_id == c.id).scalar() or 0)
    info = {"id": c.id, "kind": c.kind, "status": c.status if c.kind == "teacher" else "", "disabled": bool(c.disabled), "title": c.title,
            "gender": _meta_g(db, c.id) if c.kind in ("group", "community") else "",
            "descr": c.descr if c.kind == "group" else "", "bg": _bg(db, c.id) if c.kind == "group" else "",
            "my_bg": _my_bg(db, me.id, c.id)}
    if c.kind == "community":
        info["title"] = "المجتمع"
    at = _atts(db, rows)
    items = [_msg(r, users, me.id, at.get(r.id)) for r in rows]
    sv = {x for (x,) in db.query(SocSaved.msg_id).filter(SocSaved.user_id == me.id, SocSaved.msg_id.in_([r.id for r in rows] or [0])).all()}
    for it in items:
        it["saved"] = it["id"] in sv
    decorate(db, items, me.id)
    out = {"items": items, "more": more, "peer_read": peer_read, "chat": info, "role": m.role if m else ""}
    if presence is not None:
        out["presence"] = presence
    return out


def _post_message(db, me, c, m, body: str, cl: str, att=None):
    """يحفظ الرسالة (ومرفقها) ويرسل الإشعارات. مشتركة بين النص والصورة/الصوت. يفترض تحقق الصلاحيات قبلها."""
    staff = me.role in STAFF
    msg = SocMsg(chat_id=c.id, sender_id=me.id, body=body, client_id=cl)
    db.add(msg)
    c.last_at = now()
    if c.kind == "teacher":
        c.status = R.next_teacher_status(c.status, staff)
        if c.archived and not staff:
            c.archived = 0
    db.flush()
    if att is not None:
        att.msg_id = msg.id
        db.add(att)
    if m:                                                       # كاتب الرسالة قرأ حتى رسالته
        m.last_read_id = max(m.last_read_id or 0, msg.id)
    elif c.kind == "teacher" and staff:
        c.staff_read_id = max(c.staff_read_id or 0, msg.id)
    db.commit()
    bucket = int(time.time() // 300)
    prev = "📎 مادة محوّلة إليك" if body.startswith("⟦mat:") else R.preview(body, 80) if body else ({"audio": "🎤 رسالة صوتية", "video": "🎬 فيديو", "file": "📄 ملف"}.get(att.kind if att is not None else "", "🖼 صورة"))
    if c.kind == "dm":
        peer = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id).first()
        if peer:
            expire_mutes(db, [peer.user_id])
        if peer and not peer.muted:
            _ping(db, me, [peer.user_id], f"رسالة من {_nm(me)}", prev, f"/student?soc={c.id}", f"sc{c.id}:{bucket}", kind="dm")
    elif c.kind == "teacher":
        if staff:
            sm = db.query(SocMember).filter(SocMember.chat_id == c.id).first()
            if sm:
                expire_mutes(db, [sm.user_id])
            if sm and not sm.muted:
                _ping(db, me, [sm.user_id], "ردّ المعيد على رسالتك", prev, f"/student?soc={c.id}", f"sc{c.id}:{bucket}", kind="teacher")
        else:
            _ping(db, me, [c.owner_id], f"رسالة من الطالب {_nm(me)}", prev, "/admin#soc", f"sc{c.id}:{bucket}", kind="teacher")
    return msg


@router.post("/api/social/chats/{cid}/messages")
def send(cid: int, b: MsgIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    staff = me.role in STAFF
    _can_post(db, me, c, m)
    rate(f"sm:{me.id}", _int(db, "social_msg_per_min", 1, 120, 20), 60, "ترسل بسرعة كبيرة؛ انتظر قليلاً")
    body = R.clean_msg(b.body, _int(db, "social_msg_max", 100, 4000, 1000))
    if not body:
        raise HTTPException(422, "الرسالة فارغة")
    if c.kind == "group" and not c.allow_links and not staff and not R.can_manage(m.role if m else "") and R.has_link(body):
        raise HTTPException(422, "الروابط غير مسموحة في هذه المجموعة")
    cl = (b.client_id or "")[:40]
    if cl:
        dup = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.sender_id == me.id, SocMsg.client_id == cl).first()
        if dup:                                                 # إعادة إرسال نفس الرسالة: نرجع الأصلية ولا نكرر
            return {"ok": True, "message": decorate(db, [_msg(dup, {me.id: me}, me.id, _atts(db, [dup]).get(dup.id))], me.id)[0], "dup": True}
    rt = 0
    if b.reply_to:
        tgt = db.get(SocMsg, b.reply_to)
        if not tgt or tgt.chat_id != c.id or tgt.deleted:
            raise HTTPException(422, "الرسالة المردود عليها غير متاحة")
        rt = tgt.id
    msg = _post_message(db, me, c, m, body, cl)
    if rt:
        db.add(SocMsgExt(msg_id=msg.id, chat_id=c.id, reply_to=rt))
        db.commit()
    return {"ok": True, "message": decorate(db, [_msg(msg, {me.id: me}, me.id)], me.id)[0]}


@router.post("/api/social/chats/{cid}/attach")
async def attach(cid: int, request: Request, file: UploadFile = File(...), kind: str = Form("image"), dur: int = Form(0), caption: str = Form(""),
                 client_id: str = Form(""), db: Session = Depends(get_db), me: User = Depends(current)):
    """إرسال صورة أو تسجيل صوتي. نوع الملف يُفحص من محتواه الفعلي لا من اسمه/ادّعاء المتصفح."""
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    staff = me.role in STAFF
    _can_post(db, me, c, m)
    kind = "audio" if kind == "audio" else "image"
    if not media_ok(db, c, m.role if m else "", staff, kind):
        raise HTTPException(403, "إرسال الصوت في هذه المجموعة للمشرفين فقط" if kind == "audio" else "إرسال الوسائط في هذه المجموعة للمشرفين فقط")
    if setting(db, "social_voice" if kind == "audio" else "social_images") != "1":
        raise HTTPException(403, "إرسال الصوت معطّل" if kind == "audio" else "إرسال الصور معطّل")
    rate(f"sat:{me.id}", 6, 60, "ترسل ملفات بسرعة كبيرة؛ انتظر قليلاً")
    cap = _int(db, "social_media_kb", 200, 10000, 2500) * 1024
    data = await file.read(cap + 1)
    if not data:
        raise HTTPException(422, "الملف فارغ")
    if len(data) > cap:
        raise HTTPException(413, f"الحجم أكبر من المسموح ({cap // 1024} ك.ب)")
    ext = filetype.sniff(data)
    got, mime = R.attach_kind(ext, kind)
    if got != kind:
        raise HTTPException(415, "نوع الملف غير مدعوم" + (" (صور jpg/png/webp فقط)" if kind == "image" else " (صوت webm/ogg/mp4/mp3/wav فقط)"))
    maxs = _int(db, "social_voice_sec", 10, 600, 120)
    seconds = R.clamp_dur(dur, maxs) if kind == "audio" else 0
    cp = R.clean_msg(caption, _int(db, "social_msg_max", 100, 4000, 1000)) if caption else ""
    if cp and c.kind == "group" and not c.allow_links and not staff and not R.can_manage(m.role if m else "") and R.has_link(cp):
        raise HTTPException(422, "الروابط غير مسموحة في هذه المجموعة")
    cl = (client_id or "")[:40]
    if cl:
        dup = db.query(SocMsg).filter(SocMsg.chat_id == c.id, SocMsg.sender_id == me.id, SocMsg.client_id == cl).first()
        if dup:
            return {"ok": True, "message": _msg(dup, {me.id: me}, me.id, _atts(db, [dup]).get(dup.id)), "dup": True}
    name = f"soc_{c.owner_id}_{c.id}_{secrets.token_hex(10)}.{ext}"
    storage.save(name, data)
    at = SocAttach(chat_id=c.id, kind=kind, name=name, mime=mime, size=len(data), dur=seconds)
    try:
        msg = _post_message(db, me, c, m, cp, cl, at)
    except Exception:                                           # noqa: BLE001  فشل الحفظ: لا نترك ملفاً يتيماً
        db.rollback()
        try:
            storage.delete(name)
        except Exception:                                       # noqa: BLE001
            pass
        raise
    return {"ok": True, "message": _msg(msg, {me.id: me}, me.id, at)}


@router.get("/api/social/media/{aid}")
def media(aid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    a = db.get(SocAttach, aid)
    msg = db.get(SocMsg, a.msg_id) if a else None
    if not a or not msg or msg.deleted:
        raise HTTPException(404, "الملف غير موجود")
    c = db.get(SocChat, a.chat_id)
    if me.role in STAFF:                                        # المشرف: محادثات المعيد/المجتمع، أو بلاغ مفتوح على هذه الرسالة فقط
        okv = c and c.kind in ("teacher", "community")
        if not okv:
            okv = bool(db.query(SocReport.id).filter(SocReport.kind == "message", SocReport.ref_id == msg.id, SocReport.status == "open").first())
        if not okv:
            raise HTTPException(404, "الملف غير موجود")
    else:
        _chat_for(db, me, a.chat_id)                            # عضوية + الفصل بالجنس + الحظر، وإلا 404
    if a.kind in ("file", "video"):
        return _media_ext(request, a, db)
    r = storage.response(a.name, a.name, a.mime, inline=True)
    try:
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Cache-Control"] = "private, max-age=3600"
    except Exception:                                           # noqa: BLE001
        pass
    return r


def _media_ext(request: Request, a, db):
    """تقديم ملف/فيديو: المستند دائماً تنزيل (attachment) بنوع ثابت من القائمة الآمنة، والفيديو يُبثّ مع دعم Range. الغلاف عبر ?thumb=1."""
    from fastapi.responses import Response
    mt = db.query(SocAttachMeta).filter(SocAttachMeta.attach_id == a.id).first()
    hdr = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600", "Content-Security-Policy": "default-src 'none'; sandbox"}
    if request.query_params.get("thumb") == "1":
        if not mt or not mt.thumb_name:
            raise HTTPException(404, "لا غلاف")
        r = storage.response(mt.thumb_name, "thumb.jpg", "image/jpeg", inline=True)
        r.headers.update(hdr)
        return r
    mime = R.MIME_BY_EXT.get(a.mime, "application/octet-stream")
    if a.kind == "file":
        r = storage.response(a.name, (mt.orig_name if mt else "") or ("file." + a.mime), mime, inline=False)
        try:
            r.headers.update({"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})
        except Exception:                                       # noqa: BLE001
            pass
        return r
    data = storage.read(a.name)
    if data is None:
        raise HTTPException(404, "الملف غير موجود في التخزين")
    rg = R.parse_range(request.headers.get("range"), len(data))
    if rg:
        part = data[rg[0]: rg[1] + 1]
        return Response(part, status_code=206, media_type=mime, headers={**hdr, "Content-Range": f"bytes {rg[0]}-{rg[1]}/{len(data)}", "Accept-Ranges": "bytes"})
    return Response(data, media_type=mime, headers={**hdr, "Accept-Ranges": "bytes"})


class ReadIn(BaseModel):
    upto: int = 0


@router.post("/api/social/chats/{cid}/read")
def mark_read(cid: int, b: ReadIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    top = db.query(func.max(SocMsg.id)).filter(SocMsg.chat_id == c.id).scalar() or 0
    upto = max(0, min(int(b.upto or 0), top))
    if m:
        m.last_read_id = max(m.last_read_id or 0, upto)
    elif c.kind == "teacher" and me.role in STAFF:
        c.staff_read_id = max(c.staff_read_id or 0, upto)
    db.commit()
    return {"ok": True}


@router.delete("/api/social/messages/{mid}")
def del_msg(mid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    msg = db.get(SocMsg, mid)
    if not msg:
        raise HTTPException(404, "الرسالة غير موجودة")
    c, m = _chat_for(db, me, msg.chat_id)
    if not R.delete_msg_ok(msg.sender_id == me.id, m.role if m else "", c.kind, me.role in STAFF):
        raise HTTPException(403, "لا تملك صلاحية حذف هذه الرسالة")
    reported = db.query(SocReport.id).filter(SocReport.kind == "message", SocReport.ref_id == msg.id, SocReport.status == "open").first()
    msg.deleted = 1
    if not reported:
        msg.body = ""                                           # لا نحتفظ بمحتوى محذوف إلا إن كان عليه بلاغ مفتوح
        at = db.query(SocAttach).filter(SocAttach.msg_id == msg.id).first()
        if at:                                                  # المرفق يُحذف مع الرسالة (ما لم يكن عليه بلاغ)
            try:
                storage.delete(at.name)
            except Exception:                                   # noqa: BLE001
                pass
            mt = db.query(SocAttachMeta).filter(SocAttachMeta.attach_id == at.id).first()
            if mt:
                if mt.thumb_name:
                    try:
                        storage.delete(mt.thumb_name)
                    except Exception:                           # noqa: BLE001
                        pass
                db.delete(mt)
            db.delete(at)
    if c.pinned_id == msg.id:
        c.pinned_id = 0
    db.commit()
    if c.kind == "group":
        db.add(SocLog(chat_id=c.id, actor_id=me.id, action="del_msg", target_id=msg.sender_id))
        db.commit()
    log(db, "social_msg_delete", "info", me, target=f"chat {c.id}", detail="مرسل" if msg.sender_id == me.id else "إشراف", request=request)
    return {"ok": True}


# ───────────────────────── البلاغات
class ReportIn(BaseModel):
    kind: str
    ref_id: int
    reason: str = Field(default="", max_length=400)


@router.post("/api/social/report")
def report(b: ReportIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"srp:{me.id}", 10, 3600, "بلاغات كثيرة؛ حاول لاحقاً")
    kind = R.choice(b.kind, R.REPORT_KINDS, "")
    if not kind:
        raise HTTPException(422, "نوع البلاغ غير صحيح")
    chat_id = None
    if kind == "message":
        msg = db.get(SocMsg, b.ref_id)
        if not msg:
            raise HTTPException(404, "الرسالة غير موجودة")
        c, _m = _chat_for(db, me, msg.chat_id)                  # لا يبلّغ إلا من يقرأ المحادثة فعلاً
        chat_id = c.id
        if msg.sender_id == me.id:
            raise HTTPException(422, "لا يمكنك الإبلاغ عن رسالتك")
    elif kind == "group":
        c, _m = _chat_for(db, me, b.ref_id)
        chat_id = c.id
    else:
        t = db.get(User, b.ref_id)
        if not t or t.id == me.id:
            raise HTTPException(404, "المستخدم غير موجود")
    if db.query(SocReport.id).filter(SocReport.reporter_id == me.id, SocReport.kind == kind, SocReport.ref_id == b.ref_id, SocReport.status == "open").first():
        return {"ok": True, "dup": True}
    db.add(SocReport(kind=kind, ref_id=b.ref_id, chat_id=chat_id, reporter_id=me.id, reason=R.clean_text(b.reason, 300)))
    db.commit()
    log(db, "social_report", "warn", me, target=f"{kind}:{b.ref_id}", request=request)
    return {"ok": True}


# ───────────────────────── المجموعات
class GroupIn(BaseModel):
    name: str = ""
    descr: str = Field(default="", max_length=400)
    privacy: str = "public"
    send_perm: str = "all"
    allow_links: bool = True
    gender: str = ""            # نوع المجموعة عند الإنشاء: f بنات • m شباب • x مختلطة (لا يتغير بعد الإنشاء)


def _group(db, me, gid: int, manage=False):
    c, m = _chat_for(db, me, gid)
    if c.kind != "group":
        raise HTTPException(404, "المجموعة غير موجودة")
    if manage and not R.can_manage(m.role if m else ""):
        raise HTTPException(403, "للمشرفين فقط")
    return c, m


def _glog(db, c, me, action, target=None, detail=""):
    db.add(SocLog(chat_id=c.id, actor_id=me.id, action=action, target_id=target, detail=detail[:200]))


@router.post("/api/social/groups")
def group_create(b: GroupIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"sgc:{me.id}", 10, 3600)
    mode = R.choice(setting(db, "social_group_create"), R.CREATE_MODES, "teachers")
    owned = db.query(func.count(SocChat.id)).filter(SocChat.kind == "group", SocChat.created_by == me.id).scalar() or 0
    ok, why = R.can_create_group(mode, me.role in STAFF, int(owned), _int(db, "social_max_groups", 1, 50, 3))
    if not ok:
        raise HTTPException(403, why)
    name, err = R.valid_group_name(b.name)
    if err:
        raise HTTPException(422, err)
    if me.role in STAFF:                                        # المعيد: كل الأنواع متاحة (بنات/شباب/مختلطة)
        gg = b.gender if b.gender in R.GROUP_GENDERS else "x"
    else:
        gg, why = R.group_type_for_student(sep_on(db), b.gender, gender_of(db, me.id))
        if not gg:
            raise HTTPException(403, why)
    c = SocChat(kind="group", title=name, descr=R.clean_text(b.descr, 300), privacy=R.choice(b.privacy, R.GROUP_PRIVACY, "public"),
                send_perm=R.choice(b.send_perm, ("all", "mods"), "all"), allow_links=1 if b.allow_links else 0, created_by=me.id)
    db.add(c)
    db.flush()
    db.add(SocMember(chat_id=c.id, user_id=me.id, role="owner"))
    db.add(SocChatMeta(chat_id=c.id, gender=gg))
    _glog(db, c, me, "create", detail=R.GROUP_GENDER_AR.get(gg, ""))
    db.commit()
    log(db, "social_group_create", "info", me, target=name, detail=R.GROUP_GENDER_AR.get(gg, ""), request=request)
    return {"ok": True, "id": c.id, "gender": gg}


@router.get("/api/social/groups/discover")
def group_discover(q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    qq = db.query(SocChat).filter(SocChat.kind == "group", SocChat.disabled == 0, SocChat.privacy.in_(("public", "invite")))
    q = R.clean_text(q, 40)
    if q:
        qq = qq.filter(SocChat.title.ilike("%" + q.replace("%", "").replace("_", "") + "%"))
    cs = qq.order_by(SocChat.last_at.desc()).limit(40).all()
    ids = [c.id for c in cs]
    cnt = dict(db.query(SocMember.chat_id, func.count(SocMember.id)).filter(SocMember.chat_id.in_(ids or [0]), SocMember.role != "pending", SocMember.banned == 0).group_by(SocMember.chat_id).all())
    mine = {m.chat_id: m for m in db.query(SocMember).filter(SocMember.user_id == me.id, SocMember.chat_id.in_(ids or [0])).all()}
    metas = _metas(db, ids)
    sep, mg = sep_on(db), gender_of(db, me.id)
    staffers = {u for (u,) in db.query(User.id).filter(User.id.in_([c.created_by for c in cs] or [0]), User.role.in_(STAFF)).all()}
    chs = channel_ids(db, ids)
    out = []
    for c in cs:
        m = mine.get(c.id)
        gg = metas.get(c.id) or "x"
        if (m and m.banned) or not R.group_gender_ok(gg, mg) or R.mixed_hidden(sep, c.created_by in staffers, gg):
            continue
        if sep and not mg:                                      # في وضع الفصل: جنس غير محدد = لا مجموعات
            continue
        out.append({"id": c.id, "title": c.title, "descr": c.descr, "privacy": c.privacy, "gender": gg, "members": int(cnt.get(c.id, 0)), "channel": c.id in chs,
                    "state": "pending" if m and m.role == "pending" else ("member" if m else "none")})
    return {"items": out}


@router.post("/api/social/groups/{gid}/join")
def group_join(gid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    rate(f"sgj:{me.id}", 20, 3600)
    c = db.get(SocChat, gid)
    if not c or c.kind != "group" or c.disabled or c.privacy == "private":
        raise HTTPException(404, "المجموعة غير موجودة")
    gg, mg = _meta_g(db, c.id), gender_of(db, me.id)
    if not R.group_gender_ok(gg, mg) or (sep_on(db) and not mg):
        raise HTTPException(404, "المجموعة غير موجودة")
    if R.mixed_hidden(sep_on(db), bool(db.query(User.id).filter(User.id == c.created_by, User.role.in_(STAFF)).first()), gg):
        raise HTTPException(404, "المجموعة غير موجودة")
    m = _member(db, c.id, me.id)
    if m and m.banned:
        raise HTTPException(404, "المجموعة غير موجودة")
    if m:
        return {"ok": True, "state": "pending" if m.role == "pending" else "member"}
    if c.privacy == "public":
        n = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0
        if n >= _int(db, "social_group_members", 2, 500, 40):
            raise HTTPException(409, "المجموعة مكتملة العدد")
        db.add(SocMember(chat_id=c.id, user_id=me.id, role="member"))
        _glog(db, c, me, "join")
        st = "member"
    else:
        db.add(SocMember(chat_id=c.id, user_id=me.id, role="pending"))
        st = "pending"
    db.commit()
    log(db, "social_group_join", "info", me, target=c.title, detail=st, request=request)
    return {"ok": True, "state": st}


@router.post("/api/social/groups/{gid}/leave")
def group_leave(gid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid)
    if m.role == "owner":
        others = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id != me.id, SocMember.role.in_(("mod", "member")), SocMember.banned == 0).order_by(SocMember.role.desc(), SocMember.id).first()
        if others:                                              # ينتقل الملك لأقدم مشرف/عضو بدل ترك مجموعة بلا مالك
            others.role = "owner"
            _glog(db, c, me, "transfer", others.user_id)
        else:
            c.disabled = 1
    db.delete(m)
    _glog(db, c, me, "leave")
    db.commit()
    log(db, "social_group_leave", "info", me, target=c.title, request=request)
    return {"ok": True}


@router.get("/api/social/groups/{gid}")
def group_info(gid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid)
    ms = db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.banned == 0).all()
    users, ps = _users(db, [x.user_id for x in ms])
    mgr = R.can_manage(m.role)
    is_ch = bool(channel_ids(db, [c.id]))
    members = sorted([_card(users[x.user_id], ps.get(x.user_id), {"role": x.role}) for x in ms if x.role != "pending" and x.user_id in users], key=lambda d: ({"owner": 0, "mod": 1}.get(d["role"], 2), d["name"]))
    pin = db.get(SocMsg, c.pinned_id) if c.pinned_id else None
    return {"id": c.id, "gender": _meta_g(db, c.id), "title": c.title, "descr": c.descr, "bg": _bg(db, c.id), "privacy": c.privacy, "send_perm": c.send_perm, "allow_links": bool(c.allow_links), "role": m.role, "muted": bool(m.muted),
            "channel": is_ch, "subscribers": len(members), "members": members if (mgr or not is_ch) else [], "pending": [_card(users[x.user_id], ps.get(x.user_id)) for x in ms if x.role == "pending" and x.user_id in users] if mgr else [],
            "pinned": ({"id": pin.id, "body": pin.body} if pin and not pin.deleted else None), "max_members": _int(db, "social_group_members", 2, 500, 40)}


@router.put("/api/social/groups/{gid}")
def group_edit(gid: int, b: GroupIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    name, err = R.valid_group_name(b.name or c.title)
    if err:
        raise HTTPException(422, err)
    c.title, c.descr, c.privacy = name, R.clean_text(b.descr, 300), R.choice(b.privacy, R.GROUP_PRIVACY, c.privacy)
    c.send_perm, c.allow_links = R.choice(b.send_perm, ("all", "mods"), c.send_perm), 1 if b.allow_links else 0
    if channel_ids(db, [c.id]):
        c.send_perm = "mods"                                    # القناة: النشر للمشرفين دائماً
    _glog(db, c, me, "edit")
    db.commit()
    return {"ok": True}


class MemberIn(BaseModel):
    user_id: int = 0
    ban: bool = False
    role: str = "member"
    ok: bool = True


@router.post("/api/social/groups/{gid}/members")
def group_add(gid: int, b: UidIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    t = db.get(User, b.user_id)
    if not t or t.role != "student" or t.status != "active" or _blocked(db, me.id, t.id):
        raise HTTPException(404, "المستخدم غير موجود")
    if me.role == "student" and not _are_friends(db, me.id, t.id):
        raise HTTPException(403, "يمكنك إضافة أصدقائك فقط")
    if not R.group_gender_ok(_meta_g(db, c.id), gender_of(db, t.id)):
        raise HTTPException(403, "جنس هذا الطالب لا يطابق نوع المجموعة")
    ex = _member(db, c.id, t.id)
    if ex and ex.banned:
        raise HTTPException(403, "هذا العضو محظور من المجموعة")
    n = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0
    if n >= _int(db, "social_group_members", 2, 500, 40) and not (ex and ex.role != "pending"):
        raise HTTPException(409, "المجموعة مكتملة العدد")
    if ex:
        if ex.role == "pending":
            ex.role = "member"
    else:
        db.add(SocMember(chat_id=c.id, user_id=t.id, role="member"))
    _glog(db, c, me, "add", t.id)
    db.commit()
    log(db, "social_group_add", "info", me, target=t.username, detail=c.title, request=request)
    _ping(db, me, [t.id], "أُضفت إلى مجموعة", c.title, f"/student?soc={c.id}", f"ga{c.id}:{t.id}", kind="group")
    return {"ok": True}


@router.post("/api/social/groups/{gid}/members/{uid}/approve")
def group_approve(gid: int, uid: int, b: MemberIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    t = _member(db, c.id, uid)
    if not t or t.role != "pending":
        raise HTTPException(404, "لا يوجد طلب انضمام")
    if b.ok:
        n = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0
        if n >= _int(db, "social_group_members", 2, 500, 40):
            raise HTTPException(409, "المجموعة مكتملة العدد")
        t.role = "member"
        _glog(db, c, me, "approve", uid)
    else:
        db.delete(t)
        _glog(db, c, me, "reject", uid)
    db.commit()
    if b.ok:
        _ping(db, me, [uid], "قُبل طلب انضمامك", c.title, f"/student?soc={c.id}", f"gj{c.id}:{uid}", kind="group")
    return {"ok": True}


@router.delete("/api/social/groups/{gid}/members/{uid}")
def group_remove(gid: int, uid: int, request: Request, ban: bool = False, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    t = _member(db, c.id, uid)
    if not t or uid == me.id or not R.remove_ok(m.role, t.role if t.role != "pending" else "member"):
        raise HTTPException(403, "لا يمكن إزالة هذا العضو")
    if ban:
        t.banned, t.role = 1, "member"
    else:
        db.delete(t)
    _glog(db, c, me, "ban" if ban else "remove", uid)
    db.commit()
    log(db, "social_group_remove", "info", me, target=str(uid), detail=("حظر • " if ban else "") + c.title, request=request)
    return {"ok": True}


@router.post("/api/social/groups/{gid}/members/{uid}/role")
def group_role(gid: int, uid: int, b: MemberIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    t = _member(db, c.id, uid)
    if not t or t.role == "pending" or not R.role_change_ok(m.role, t.role, b.role):
        raise HTTPException(403, "لا يمكن تغيير هذا الدور")
    t.role = b.role
    _glog(db, c, me, "role", uid, b.role)
    db.commit()
    return {"ok": True}


class PinIn(BaseModel):
    msg_id: int = 0


@router.post("/api/social/groups/{gid}/pin")
def group_pin(gid: int, b: PinIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    if b.msg_id:
        msg = db.get(SocMsg, b.msg_id)
        if not msg or msg.chat_id != c.id or msg.deleted:
            raise HTTPException(404, "الرسالة غير موجودة")
    c.pinned_id = b.msg_id or 0
    _glog(db, c, me, "pin" if b.msg_id else "unpin", None)
    db.commit()
    return {"ok": True}


class MuteIn(BaseModel):
    muted: bool = True


@router.post("/api/social/chats/{cid}/mute")
def chat_mute(cid: int, b: MuteIn, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _chat_for(db, me, cid)
    if not m:
        raise HTTPException(404, "المحادثة غير موجودة")
    m.muted = 1 if b.muted else 0
    for r in db.query(SocMuteUntil).filter(SocMuteUntil.user_id == me.id, SocMuteUntil.chat_id == c.id).all():
        db.delete(r)                                            # أي تبديل يدوي يلغي المدة المجدولة
    db.commit()
    return {"ok": True, "muted": bool(m.muted)}


@router.get("/api/social/groups/{gid}/log")
def group_log(gid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    rows = db.query(SocLog).filter(SocLog.chat_id == c.id).order_by(SocLog.id.desc()).limit(60).all()
    users, _ = _users(db, [x for r in rows for x in (r.actor_id, r.target_id)])
    return {"items": [{"at": _iso(r.at), "action": r.action, "actor": _nm(users.get(r.actor_id)), "target": _nm(users.get(r.target_id)) if r.target_id else "", "detail": r.detail} for r in rows]}


# ───────────────────────── المجتمع المفتوح
class CommIn(BaseModel):
    g: str = ""            # للمعيد فقط: أي مجتمع يفتح (m/f/x)


@router.post("/api/social/community/open")
def community_open(b: CommIn = None, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if setting(db, "social_community") != "1" and me.role not in STAFF:
        raise HTTPException(403, "المجتمع غير مفعّل")
    t = _tenant(db, me)
    if me.role in STAFF:
        g = b.g if b and b.g in R.GROUP_GENDERS else "x"
    else:
        g = R.community_gender(sep_on(db), gender_of(db, me.id))
        if g is None:
            raise HTTPException(403, "لم يحدد المعيد جنسك بعد؛ سيفتح المجتمع بعد تحديده")
    c, new = _get_or_create_chat(db, "community", f"c:{t}" if g == "x" else f"c:{t}:{g}", title="المجتمع", created_by=t)
    if new or not db.query(SocChatMeta.id).filter(SocChatMeta.chat_id == c.id).first():
        db.add(SocChatMeta(chat_id=c.id, gender=g))
    db.commit()
    return {"chat_id": c.id, "gender": g, "can_post": me.role in STAFF or setting(db, "social_community_post") == "1"}


# ───────────────────────── محادثة المعيد الخاصة
@router.post("/api/social/teacher/open")
def teacher_open(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _student_only(me)
    ok, why = _teacher_gate(db)
    c = db.query(SocChat).filter(SocChat.pair == f"t:{me.id}").first()
    if not c:
        if not ok:
            raise HTTPException(403, why)
        c, new = _get_or_create_chat(db, "teacher", f"t:{me.id}", created_by=me.id, status="new")
        if new:
            db.add(SocMember(chat_id=c.id, user_id=me.id, role="member"))
        db.commit()
    return {"chat_id": c.id, "can_send": ok, "reason": why}


@router.get("/api/social/teacher/inbox")
def teacher_inbox(status: str = "", archived: int = 0, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if me.role not in STAFF:
        raise HTTPException(403, "للمعيد فقط")
    q = db.query(SocChat).filter(SocChat.kind == "teacher", SocChat.archived == (1 if archived else 0))
    if status in R.TEACHER_STATUSES:
        q = q.filter(SocChat.status == status)
    cs = q.order_by(SocChat.last_at.desc()).limit(100).all()
    ids = [c.id for c in cs]
    last, unread = {}, {}
    if ids:
        mx = db.query(func.max(SocMsg.id)).filter(SocMsg.chat_id.in_(ids)).group_by(SocMsg.chat_id).all()
        last = {m.chat_id: m for m in db.query(SocMsg).filter(SocMsg.id.in_([r[0] for r in mx] or [0])).all()}
        unread = dict(db.query(SocMsg.chat_id, func.count(SocMsg.id)).join(SocChat, SocChat.id == SocMsg.chat_id)
                      .filter(SocMsg.chat_id.in_(ids), SocMsg.sender_id == SocChat.created_by, SocMsg.deleted == 0, SocMsg.id > SocChat.staff_read_id).group_by(SocMsg.chat_id).all())
    users, ps = _users(db, [c.created_by for c in cs])
    bs = {b.id: b.name for b in db.query(Batch).all()}
    out = []
    for c in cs:
        u, l = users.get(c.created_by), last.get(c.id)
        out.append({"id": c.id, "status": c.status, "status_ar": R.TEACHER_STATUS_AR.get(c.status, c.status), "unread": int(unread.get(c.id, 0)), "at": _iso(c.last_at),
                    "student": _card(u, ps.get(c.created_by), {"batch": bs.get(u.batch_id, "") if u else ""}), "last": R.preview("" if not l or l.deleted else l.body)})
    return {"items": out, "statuses": R.TEACHER_STATUS_AR}


class StatusIn(BaseModel):
    status: str = ""
    archived: int = -1


@router.post("/api/social/teacher/{cid}/status")
def teacher_status(cid: int, b: StatusIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if me.role not in STAFF:
        raise HTTPException(403, "للمعيد فقط")
    c = db.get(SocChat, cid)
    if not c or c.kind != "teacher":
        raise HTTPException(404, "المحادثة غير موجودة")
    if b.status:
        if b.status not in R.TEACHER_STATUSES:
            raise HTTPException(422, "حالة غير صحيحة")
        c.status = b.status
    if b.archived in (0, 1):
        c.archived = b.archived
    db.commit()
    log(db, "social_teacher_status", "info", me, target=f"chat {c.id}", detail=f"{c.status} / أرشفة={c.archived}", request=request)
    return {"ok": True, "status": c.status, "archived": c.archived}


# ───────────────────────── الإشراف (المعيد)
def _staff(db, me):
    _gate(db, me)
    if me.role not in STAFF:
        raise HTTPException(403, "للمعيد فقط")


@router.get("/api/social/admin/reports")
def admin_reports(status: str = "open", db: Session = Depends(get_db), me: User = Depends(current)):
    _staff(db, me)
    q = db.query(SocReport)
    if status in ("open", "resolved", "dismissed"):
        q = q.filter(SocReport.status == status)
    rows = q.order_by(SocReport.id.desc()).limit(60).all()
    msgs = {m.id: m for m in db.query(SocMsg).filter(SocMsg.id.in_([r.ref_id for r in rows if r.kind == "message"] or [0])).all()}
    chats = {c.id: c for c in db.query(SocChat).filter(SocChat.id.in_([r.chat_id for r in rows if r.chat_id] or [0])).all()}
    users, _ = _users(db, [r.reporter_id for r in rows if r] + [m.sender_id for m in msgs.values()] + [r.ref_id for r in rows if r.kind == "user"])
    out = []
    for r in rows:
        d = {"id": r.id, "kind": r.kind, "status": r.status, "reason": r.reason, "at": _iso(r.created_at), "reporter": _nm(users.get(r.reporter_id)), "chat_id": r.chat_id,
             "chat": (chats[r.chat_id].title or chats[r.chat_id].kind) if r.chat_id in chats else ""}
        if r.kind == "message":
            m = msgs.get(r.ref_id)
            d.update(sender=_nm(users.get(m.sender_id)) if m else "", text=(m.body if m and not m.deleted else "(محذوفة)"), msg_id=r.ref_id)   # المحتوى المُبلَّغ عنه فقط
        elif r.kind == "user":
            d.update(sender=_nm(users.get(r.ref_id)))
        out.append(d)
    if out:
        log(db, "social_report_view", "info", me, target=f"{len(out)} بلاغ", detail="اطلاع المعيد على المحتوى المبلَّغ عنه", request=None)
    return {"items": out}


class ActIn(BaseModel):
    action: str = "dismiss"


@router.post("/api/social/admin/reports/{rid}")
def admin_report_act(rid: int, b: ActIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _staff(db, me)
    r = db.get(SocReport, rid)
    if not r or r.status != "open":
        raise HTTPException(404, "البلاغ غير موجود أو معالَج")
    a = R.choice(b.action, ("dismiss", "resolve", "delete_message", "disable_group"), "dismiss")
    if a == "delete_message" and r.kind == "message":
        m = db.get(SocMsg, r.ref_id)
        if m:
            m.deleted, m.body = 1, ""
    if a == "disable_group" and r.chat_id:
        c = db.get(SocChat, r.chat_id)
        if c and c.kind == "group":
            c.disabled = 1
    r.status, r.handled_by = ("dismissed" if a == "dismiss" else "resolved"), me.id
    db.commit()
    log(db, "social_report_" + a, "info", me, target=f"{r.kind}:{r.ref_id}", request=request)
    return {"ok": True}


@router.get("/api/social/admin/groups")
def admin_groups(db: Session = Depends(get_db), me: User = Depends(current)):
    """بيانات وصفية فقط (بلا رسائل): الاسم والعدد والمالك والحالة."""
    _staff(db, me)
    cs = db.query(SocChat).filter(SocChat.kind == "group").order_by(SocChat.id.desc()).limit(100).all()
    cnt = dict(db.query(SocMember.chat_id, func.count(SocMember.id)).filter(SocMember.chat_id.in_([c.id for c in cs] or [0]), SocMember.role != "pending").group_by(SocMember.chat_id).all())
    users, _ = _users(db, [c.created_by for c in cs])
    return {"items": [{"id": c.id, "title": c.title, "privacy": c.privacy, "members": int(cnt.get(c.id, 0)), "owner": _nm(users.get(c.created_by)), "disabled": bool(c.disabled)} for c in cs]}


class DisIn(BaseModel):
    disabled: bool = True


@router.post("/api/social/admin/groups/{gid}/disable")
def admin_group_disable(gid: int, b: DisIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _staff(db, me)
    c = db.get(SocChat, gid)
    if not c or c.kind != "group":
        raise HTTPException(404, "المجموعة غير موجودة")
    c.disabled = 1 if b.disabled else 0
    db.commit()
    log(db, "social_group_disable", "warn", me, target=c.title, detail="تعطيل" if c.disabled else "تفعيل", request=request)
    return {"ok": True, "disabled": bool(c.disabled)}


@router.get("/api/social/admin/stats")
def admin_stats(db: Session = Depends(get_db), me: User = Depends(current)):
    _staff(db, me)
    return {"friends": db.query(func.count(Friendship.id)).filter(Friendship.status == "accepted").scalar() or 0,
            "groups": db.query(func.count(SocChat.id)).filter(SocChat.kind == "group").scalar() or 0,
            "messages_7d": db.query(func.count(SocMsg.id)).filter(SocMsg.created_at > datetime.utcnow() - timedelta(days=7)).scalar() or 0,
            "open_reports": db.query(func.count(SocReport.id)).filter(SocReport.status == "open").scalar() or 0}


# ───────────────────────── الجنس والفصل (للمعيد)
@router.get("/api/social/admin/gender")
def admin_gender(q: str = "", batch_id: int = 0, g: str = "", page: int = 1, db: Session = Depends(get_db), me: User = Depends(current)):
    """قائمة الطلاب مع جنسهم. g: unset|m|f لتصفية. الصفحة 100 طالباً. معزولة لكل معيد تلقائياً."""
    _staff(db, me)
    qq = db.query(User).filter(User.role == "student", User.status == "active")
    if batch_id > 0:
        qq = qq.filter(User.batch_id == batch_id)
    q = R.clean_text(q, 40)
    if q:
        like = "%" + q.replace("%", "").replace("_", "") + "%"
        qq = qq.filter(or_(User.name.ilike(like), User.username.ilike(like)))
    if g in ("m", "f"):
        qq = qq.filter(User.id.in_(db.query(GenderRec.user_id).filter(GenderRec.gender == g)))
    elif g == "unset":
        qq = qq.filter(~User.id.in_(db.query(GenderRec.user_id).filter(GenderRec.gender.in_(("m", "f")))))
    total = qq.count()
    page = max(1, min(int(page or 1), 10000))
    rows = qq.order_by(User.name, User.id).offset((page - 1) * 100).limit(100).all()
    gm = gmap(db, [u.id for u in rows])
    bs = {b.id: b.name for b in db.query(Batch).all()}
    allst = db.query(func.count(User.id)).filter(User.role == "student", User.status == "active").scalar() or 0
    nm = db.query(func.count(GenderRec.id)).filter(GenderRec.gender == "m").scalar() or 0
    nf = db.query(func.count(GenderRec.id)).filter(GenderRec.gender == "f").scalar() or 0
    return {"items": [{"id": u.id, "name": u.name, "username": u.username, "batch": bs.get(u.batch_id, ""), "gender": gm.get(u.id, "")} for u in rows],
            "total": total, "page": page, "counts": {"m": int(nm), "f": int(nf), "unset": max(0, int(allst) - int(nm) - int(nf)), "all": int(allst)}}


class GenderIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=500)
    gender: str = ""            # m | f | "" (إزالة)


@router.put("/api/social/admin/gender")
def admin_gender_set(b: GenderIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _staff(db, me)
    rate(f"sgs:{me.id}", 60, 60)
    g = b.gender if b.gender in ("m", "f") else ""
    ids = list({int(i) for i in b.user_ids if i})[:500]
    if not ids:
        raise HTTPException(422, "اختر طالباً واحداً على الأقل")
    valid = [u for (u,) in db.query(User.id).filter(User.id.in_(ids), User.role == "student").all()]   # مقيّد بطلاب هذا المعيد
    have = {r.user_id: r for r in db.query(GenderRec).filter(GenderRec.user_id.in_(valid or [0])).all()}
    for uid in valid:
        r = have.get(uid)
        if g:
            if r:
                r.gender, r.set_by, r.updated_at = g, me.id, now()
            else:
                db.add(GenderRec(user_id=uid, gender=g, set_by=me.id, updated_at=now()))
        elif r:
            db.delete(r)
    db.commit()
    log(db, "social_gender_set", "info", me, target=f"{len(valid)} طالب", detail={"m": "ذكور", "f": "إناث"}.get(g, "إزالة"), request=request)
    return {"ok": True, "n": len(valid)}


class BulkIn(BaseModel):
    batch_id: int = 0
    gender: str = ""            # m|f لتصفية الدفعة بالجنس
    user_ids: list[int] = Field(default_factory=list, max_length=500)


@router.post("/api/social/groups/{gid}/members/bulk")
def group_bulk_add(gid: int, b: BulkIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    """إضافة جماعية (للمعيد): دفعة كاملة و/أو جنس معيّن و/أو طلاب محددين. تُتخطّى غير المطابقين لنوع المجموعة، وتُحترم سعة المجموعة."""
    _staff(db, me)
    c, m = _group(db, me, gid, manage=True)
    gg = _meta_g(db, c.id)
    qq = db.query(User.id).filter(User.role == "student", User.status == "active")
    if b.user_ids:
        qq = qq.filter(User.id.in_(list({int(i) for i in b.user_ids})[:500]))
    elif b.batch_id > 0:
        qq = qq.filter(User.batch_id == b.batch_id)
    else:
        raise HTTPException(422, "اختر دفعة أو طلاباً")
    want = b.gender if b.gender in ("m", "f") else (gg if gg in ("m", "f") else "")
    if want:
        qq = qq.filter(User.id.in_(db.query(GenderRec.user_id).filter(GenderRec.gender == want)))
    ids = [u for (u,) in qq.all()]
    ex = {x.user_id: x for x in db.query(SocMember).filter(SocMember.chat_id == c.id).all()}
    cap = _int(db, "social_group_members", 2, 500, 40)
    n = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0
    gm = gmap(db, ids)
    added, skipped = [], 0
    for uid in ids:
        x = ex.get(uid)
        if (x and x.banned) or not R.group_gender_ok(gg, gm.get(uid, "")) or (x and x.role != "pending"):
            skipped += 1
            continue
        if n >= cap:
            skipped += 1
            continue
        if x:
            x.role = "member"
        else:
            db.add(SocMember(chat_id=c.id, user_id=uid, role="member"))
        added.append(uid)
        n += 1
    _glog(db, c, me, "bulk_add", detail=f"{len(added)}")
    db.commit()
    log(db, "social_group_bulk_add", "info", me, target=c.title, detail=f"أُضيف {len(added)} وتُخطّي {skipped}", request=request)
    if added:
        _ping(db, me, added, "أُضفت إلى مجموعة", c.title, f"/student?soc={c.id}", f"ga{c.id}:{int(time.time() // 3600)}", kind="group")
    return {"ok": True, "added": len(added), "skipped": skipped, "full": n >= cap}



# ───────── خلفية المجموعة + قائمة المرشّحين للإضافة (v10.6) ─────────
BG_OK = ("", "mint", "sky", "sand", "rose", "dusk", "night", "dots", "waves")


def _my_bg(db, uid: int, chat_id: int) -> str:
    r = db.query(SocChatPref.bg).filter(SocChatPref.user_id == uid, SocChatPref.chat_id == chat_id).first()
    return r[0] if r and r[0] in BG_OK else ""


def _bg(db, chat_id: int) -> str:
    r = db.query(SocChatStyle).filter(SocChatStyle.chat_id == chat_id).first()
    return r.bg if r and r.bg in BG_OK else ""


class StyleIn(BaseModel):
    bg: str = ""


@router.put("/api/social/groups/{gid}/style")
def group_style(gid: int, b: StyleIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    if b.bg not in BG_OK:
        raise HTTPException(422, "خلفية غير معروفة")
    r = db.query(SocChatStyle).filter(SocChatStyle.chat_id == c.id).first()
    if r:
        r.bg = b.bg
    else:
        db.add(SocChatStyle(chat_id=c.id, bg=b.bg))
    _glog(db, c, me, "style", detail=b.bg)
    db.commit()
    return {"ok": True, "bg": b.bg}


@router.get("/api/social/groups/{gid}/candidates")
def group_candidates(gid: int, q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    """من يمكن إضافته: المعيد = طلاب مؤسسته • الطالب = أصدقاؤه فقط؛ مع احترام نوع المجموعة، وعلامة لمن هو عضو."""
    _gate(db, me)
    c, m = _group(db, me, gid, manage=True)
    gg = _meta_g(db, c.id)
    q = (q or "").strip()[:40]
    if me.role in STAFF:
        qq = db.query(User).filter(User.role == "student", User.status == "active")
        if q:
            like = f"%{q}%"
            qq = qq.filter(or_(User.name.ilike(like), User.username.ilike(like)))
        us = qq.order_by(User.name).limit(400).all()
        ids = [u.id for u in us]
    else:
        _student_only(me)
        rows = db.query(Friendship).filter(or_(Friendship.a_id == me.id, Friendship.b_id == me.id), Friendship.status == "accepted").all()
        ids = [f.b_id if f.a_id == me.id else f.a_id for f in rows]
        us = [u for u in db.query(User).filter(User.id.in_(ids or [0]), User.status == "active", User.role == "student").all() if not _blocked(db, me.id, u.id)]
        if q:
            ql = q.lower()
            us = [u for u in us if ql in (u.name or "").lower() or ql in (u.username or "").lower()]
        ids = [u.id for u in us]
    ps = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_(ids or [0])).all()}
    gm = gmap(db, ids)
    st = {x.user_id: x for x in db.query(SocMember).filter(SocMember.chat_id == c.id, SocMember.user_id.in_(ids or [0])).all()}
    out = []
    for u in us:
        g = gm.get(u.id, "")
        if not R.group_gender_ok(gg, g):
            continue
        x = st.get(u.id)
        out.append(_card(u, ps.get(u.id), {"g": g or "x", "member": bool(x and x.role != "pending" and not x.banned), "banned": bool(x and x.banned)}))
    out.sort(key=lambda d: d["name"])
    return {"items": out[:300], "gender": gg}


class ManyIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=100)


@router.post("/api/social/groups/{gid}/members/many")
def group_add_many(gid: int, b: ManyIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"sgm:{me.id}", 20, 3600, "تجاوزت الحد المسموح لعمليات الإضافة، حاول لاحقاً")
    c, m = _group(db, me, gid, manage=True)
    gg = _meta_g(db, c.id)
    ids = list({int(i) for i in b.user_ids})[:100]
    if not ids:
        raise HTTPException(422, "لم تحدد أحداً")
    us = {u.id: u for u in db.query(User).filter(User.id.in_(ids), User.role == "student", User.status == "active").all()}
    friends_ok = set()
    if me.role not in STAFF:
        _student_only(me)
        fr = db.query(Friendship).filter(or_(Friendship.a_id == me.id, Friendship.b_id == me.id), Friendship.status == "accepted").all()
        friends_ok = {f.b_id if f.a_id == me.id else f.a_id for f in fr}
    gm = gmap(db, list(us))
    ex = {x.user_id: x for x in db.query(SocMember).filter(SocMember.chat_id == c.id).all()}
    cap = _int(db, "social_group_members", 2, 500, 40)
    n = db.query(func.count(SocMember.id)).filter(SocMember.chat_id == c.id, SocMember.role != "pending", SocMember.banned == 0).scalar() or 0
    added, skipped = [], {}
    for uid in ids:
        u, x = us.get(uid), ex.get(uid)
        why = ""
        if not u or _blocked(db, me.id, uid):
            why = "غير موجود"
        elif me.role not in STAFF and uid not in friends_ok:
            why = "ليس صديقاً"
        elif not R.group_gender_ok(gg, gm.get(uid, "")):
            why = "نوع المجموعة"
        elif x and x.banned:
            why = "محظور"
        elif x and x.role != "pending":
            why = "عضو بالفعل"
        elif n >= cap:
            why = "اكتملت السعة"
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        if x:
            x.role = "member"
        else:
            db.add(SocMember(chat_id=c.id, user_id=uid, role="member"))
        added.append(uid)
        n += 1
    _glog(db, c, me, "add_many", detail=f"{len(added)}")
    db.commit()
    log(db, "social_group_bulk_add", "info", me, target=c.title, detail=f"أُضيف {len(added)} وتُخطّي {sum(skipped.values())}", request=request)
    if added:
        _ping(db, me, added, "أُضفت إلى مجموعة", c.title, f"/student?soc={c.id}", f"ga{c.id}:{int(time.time() // 3600)}", kind="group")
    return {"ok": True, "added": len(added), "skipped": skipped}



# ───────── المحفوظات والمنشن (v10.6) ─────────
import re as _re


def _my_chat_ids(db, me):
    ms = db.query(SocMember.chat_id).filter(SocMember.user_id == me.id, SocMember.banned == 0, SocMember.role != "pending").all()
    hid = _hidden_chats(db, me)
    return [c for (c,) in ms if c not in hid]


def _row_out(db, me, msgs):
    cs = {c.id: c for c in db.query(SocChat).filter(SocChat.id.in_(list({m.chat_id for m in msgs}) or [0]), SocChat.disabled == 0).all()}
    users, _ = _users(db, [m.sender_id for m in msgs])
    out = []
    for m in msgs:
        c = cs.get(m.chat_id)
        if not c or m.deleted:
            continue
        t = "المجتمع" if c.kind == "community" else ("المعيد" if c.kind == "teacher" else ("محادثة خاصة" if c.kind == "dm" else c.title))
        out.append({"id": m.id, "chat_id": c.id, "kind": c.kind, "title": t, "name": _nm(users.get(m.sender_id)), "body": R.preview(m.body, 140) if m.body else "📎 مرفق", "at": _iso(m.created_at)})
    return out


@router.post("/api/social/saved/{mid}")
def saved_toggle(mid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    rate(f"ssv:{me.id}", 60, 60)
    msg = db.get(SocMsg, mid)
    if not msg or msg.deleted:
        raise HTTPException(404, "الرسالة غير موجودة")
    _chat_for(db, me, msg.chat_id)                              # 404 إن لم يكن له حق الوصول لمحادثتها
    ex = db.query(SocSaved).filter(SocSaved.user_id == me.id, SocSaved.msg_id == mid).first()
    if ex:
        db.delete(ex)
        db.commit()
        return {"ok": True, "saved": False}
    if (db.query(func.count(SocSaved.id)).filter(SocSaved.user_id == me.id).scalar() or 0) >= 500:
        raise HTTPException(409, "وصلت إلى الحد الأقصى للمحفوظات (500)")
    db.add(SocSaved(user_id=me.id, msg_id=mid))
    db.commit()
    return {"ok": True, "saved": True}


@router.get("/api/social/saved")
def saved_list(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    mine = set(_my_chat_ids(db, me)) if me.role == "student" else None
    ids = [x for (x,) in db.query(SocSaved.msg_id).filter(SocSaved.user_id == me.id).order_by(SocSaved.id.desc()).limit(200).all()]
    msgs = db.query(SocMsg).filter(SocMsg.id.in_(ids or [0])).all() if ids else []
    msgs = [m for m in msgs if mine is None or m.chat_id in mine]    # يختفي المحفوظ إذا غادر المحادثة
    msgs.sort(key=lambda m: ids.index(m.id))
    return {"items": _row_out(db, me, msgs)}


@router.get("/api/social/mentions")
def mentions(db: Session = Depends(get_db), me: User = Depends(current)):
    """الرسائل التي ذُكر فيها @اسم_المستخدم في محادثات أنا عضو فيها (آخر 30 يوماً)."""
    _gate(db, me)
    _student_only(me)
    ids = _my_chat_ids(db, me)
    if not ids or not me.username:
        return {"items": []}
    since = now() - timedelta(days=30)
    cand = db.query(SocMsg).filter(SocMsg.chat_id.in_(ids), SocMsg.deleted == 0, SocMsg.sender_id != me.id, SocMsg.created_at >= since,
                                   SocMsg.body.ilike(f"%@{me.username}%")).order_by(SocMsg.id.desc()).limit(150).all()
    pat = _re.compile(r"(?<![\w.])@" + _re.escape(me.username) + r"(?!\w)(?!\.\w)", _re.I)
    return {"items": _row_out(db, me, [m for m in cand if pat.search(m.body or "")][:50])}
