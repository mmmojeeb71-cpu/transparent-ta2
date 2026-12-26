"""إضافات الرسائل (ردّ/تعديل/تفاعلات) كطبقة تزيين فوق _msg دون تعديل جداول قائمة. وحدة صغيرة بلا استيراد من routers (تفادي الدوران)."""
from .database import SocMsg, SocMsgExt, SocReact, User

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
