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
