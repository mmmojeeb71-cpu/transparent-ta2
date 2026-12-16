"""إشعارات داخل المنصة. dedupe يمنع التكرار عند إعادة المحاولة."""
from .database import Notification, User


def notify(db, user_id: int, title: str, body: str = "", kind: str = "info", url: str = "", dedupe: str = ""):
    if not user_id:
        return None
    if dedupe and db.query(Notification).filter(Notification.user_id == user_id, Notification.dedupe == dedupe).first():
        return None
    u = db.get(User, user_id)
    n = Notification(user_id=user_id, owner_id=(u.owner_id if u else None), kind=kind,
                     title=title[:160], body=body[:500], url=url[:200], dedupe=dedupe[:80])
    db.add(n)
    return n


def notify_many(db, owner_id, user_ids, title: str, body: str = "", kind: str = "info", url: str = "", dedupe: str = "") -> list:
    """إشعار جماعي سريع (إدراج دفعي). يعيد أرقام من أُرسل لهم؛ على المستدعي db.commit() ثم push.push_users(ids, ...) لإشعار الجوال."""
    ids = list(dict.fromkeys(int(i) for i in user_ids if i))
    if dedupe and ids:
        have = {r[0] for r in db.query(Notification.user_id).filter(Notification.dedupe == dedupe, Notification.user_id.in_(ids)).all()}
        ids = [i for i in ids if i not in have]
    for i in ids:
        db.add(Notification(user_id=i, owner_id=owner_id, kind=kind, title=title[:160], body=body[:500], url=url[:200], dedupe=dedupe[:80]))
    return ids
