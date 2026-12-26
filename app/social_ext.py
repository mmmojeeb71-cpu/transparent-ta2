"""إضافات الرسائل (ردّ/تعديل/تفاعلات) كطبقة تزيين فوق _msg دون تعديل جداول قائمة. وحدة صغيرة بلا استيراد من routers (تفادي الدوران)."""
from .database import SocPrivacy, UserSeen, SocChannel, SocGroupPerm, SocMember, SocMsg, SocMsgExt, SocMuteUntil, SocNotifPref, SocReact, User, now

EMOJIS = ("👍", "❤️", "😂", "😮", "😢", "🙏")


def decorate(db, items, me_id):
    """يضيف لكل رسالة: reply {id,name,body,kind} و edited و react {emoji:count} و my_react. استعلامات مجمّعة (لا N+1)."""
    ids = [i["id"] for i in items if i.get("id")]
    if not ids:
        return items
    ext = {e.msg_id: e for e in db.query(SocMsgExt).filter(SocMsgExt.msg_id.in_(ids)).all()}
    tids = [e.reply_to for e in ext.values() if e.reply_to]
    tg = {}
    if tids:
        for m in db.query(SocMsg).filter(SocMsg.id.in_(tids)).all():
            tg[m.id] = m
    cnt, mine = {}, {}
    for r in db.query(SocReact).filter(SocReact.msg_id.in_(ids)).all():
        cnt.setdefault(r.msg_id, {})
        cnt[r.msg_id][r.emoji] = cnt[r.msg_id].get(r.emoji, 0) + 1
        if r.user_id == me_id:
            mine[r.msg_id] = r.emoji
    names = {}
    for i in items:
        names[i["sender"]] = i["name"]
    miss = [t.sender_id for t in tg.values() if t.sender_id not in names]
    if miss:
        for u in db.query(User).filter(User.id.in_(miss)).all():
            names[u.id] = u.name or u.username
    for it in items:
        e = ext.get(it["id"])
        if e:
            if e.edited_at and not it.get("deleted"):
                it["edited"] = True
            t = tg.get(e.reply_to) if e.reply_to else None
            if t is not None and not it.get("deleted"):
                it["reply"] = {"id": t.id, "name": names.get(t.sender_id, ""), "deleted": bool(t.deleted), "body": "" if t.deleted else (t.body or "")[:120]}
        if not it.get("deleted"):
            if it["id"] in cnt:
                it["react"] = cnt[it["id"]]
            if it["id"] in mine:
                it["my_react"] = mine[it["id"]]
    return items


def group_perm(db, chat_id):
    r = db.query(SocGroupPerm).filter(SocGroupPerm.chat_id == chat_id).first()
    return {"media": r.media if r else "all", "voice": r.voice if r else "all", "invite": r.invite if r else "mods"}


def media_ok(db, c, role, staff, kind):
    """قيد تقييدي فقط: في المجموعة يمنع العضو العادي من إرسال الوسائط/الصوت إن قيّدها المشرف. المشرفون والمعيد غير مقيّدين."""
    if c.kind != "group" or staff or role in ("owner", "mod"):
        return True
    p = group_perm(db, c.id)
    return p["voice" if kind == "audio" else "media"] == "all"


def expire_mutes(db, uids):
    """يلغي الكتم المنتهي لهؤلاء المستخدمين (استعلام واحد)."""
    uids = [u for u in set(uids) if u]
    if not uids:
        return
    rows = db.query(SocMuteUntil).filter(SocMuteUntil.user_id.in_(uids), SocMuteUntil.until != None, SocMuteUntil.until < now()).all()  # noqa: E711
    if not rows:
        return
    for r in rows:
        for m in db.query(SocMember).filter(SocMember.chat_id == r.chat_id, SocMember.user_id == r.user_id).all():
            m.muted = 0
        db.delete(r)
    db.commit()


def notif_ok(db, uids, kind):
    """يصفّي المستخدمين الذين عطّلوا هذا النوع من إشعارات التواصل (kind: dm|group|teacher|req)."""
    uids = [u for u in uids if u]
    if not uids or kind not in ("dm", "group", "teacher", "req"):
        return uids
    off = {r.user_id for r in db.query(SocNotifPref).filter(SocNotifPref.user_id.in_(uids)).all() if getattr(r, kind) == 0}
    return [u for u in uids if u not in off]


def channel_ids(db, ids):
    """مجموعة معرّفات المحادثات التي هي قنوات ضمن ids."""
    ids = [i for i in ids if i]
    if not ids:
        return set()
    return {c for (c,) in db.query(SocChannel.chat_id).filter(SocChannel.chat_id.in_(ids)).all()}


ONLINE_SECS = 6 * 60          # touch_seen يحدّث كل ≥5 دقائق، فنعدّ «متصل» ضمن ست دقائق


def privacy_of(db, uid):
    r = db.query(SocPrivacy).filter(SocPrivacy.user_id == uid).first()
    return {"last_seen": r.last_seen if r and r.last_seen in ("peers", "none") else "peers", "receipts": 0 if (r and r.receipts == 0) else 1}


def receipts_on(db, a, b):
    """إيصالات القراءة تبادلية: إن أوقفها أحد الطرفين لا يرى أيٌّ منهما علامة القراءة."""
    return privacy_of(db, a)["receipts"] == 1 and privacy_of(db, b)["receipts"] == 1


def presence_for(db, me_id, peer_id):
    """حالة الظهور للطرف الآخر في محادثة خاصة؛ مخفية إن أخفاها أحدنا (تبادلياً)."""
    if privacy_of(db, me_id)["last_seen"] == "none" or privacy_of(db, peer_id)["last_seen"] == "none":
        return {"hidden": True}
    r = db.query(UserSeen).filter(UserSeen.user_id == peer_id).first()
    if not r or not r.at:
        return {"hidden": False, "at": "", "online": False}
    return {"hidden": False, "at": r.at.strftime("%Y-%m-%dT%H:%M:%SZ"), "online": (now() - r.at).total_seconds() < ONLINE_SECS}
