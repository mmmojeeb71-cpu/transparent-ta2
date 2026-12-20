"""الإشعارات الداخلية + تذاكر الدعم (قسما 13 و18 من وثيقة المتطلبات).
الصلاحيات على الخادم: المستخدم يرى إشعاراته وتذاكره فقط؛ مدير النظام (super) يرى كل التذاكر ويرد ويغلق."""
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core import current, get_db, lt, log, rate
from ..database import Notification, SupportReply, SupportTicket, User, now
from ..notify import notify

router = APIRouter()
CATS = ("bug", "account", "quiz", "attendance", "billing", "other")
PRIOS = ("low", "normal", "high")
STATUSES = ("new", "open", "waiting", "solved", "closed")


# ───────── الإشعارات
@router.get("/api/notifications")
def my_notifications(unread: int = 0, limit: int = 30, offset: int = 0, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.query(Notification).filter(Notification.user_id == u.id)
    if unread:
        q = q.filter(Notification.read_at == None)                                  # noqa: E711
    rows = q.order_by(Notification.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    cnt = db.query(Notification).filter(Notification.user_id == u.id, Notification.read_at == None).count()  # noqa: E711
    return {"unread": cnt, "rows": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "url": n.url,
                                     "at": lt(n.created_at), "read": bool(n.read_at)} for n in rows]}


class IdsIn(BaseModel):
    ids: list[int] = []


@router.post("/api/notifications/read")
def mark_read(b: IdsIn, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.query(Notification).filter(Notification.user_id == u.id, Notification.read_at == None)  # noqa: E711
    if len(b.ids) == 1:                                    # فتح إشعار واحد (لا «تعليم الكل»): يُسجَّل نوعه فقط لا نصّه
        n1 = db.get(Notification, b.ids[0])
        if n1 and n1.user_id == u.id and n1.read_at is None:
            log(db, "notif_open", "info", u, target=str(getattr(n1, "kind", "") or "")[:40], detail="")
    if b.ids:
        q = q.filter(Notification.id.in_(b.ids[:200]))
    q.update({"read_at": now()}, synchronize_session=False)
    db.commit()
    return {"ok": True}


# ───────── تذاكر الدعم
class TicketIn(BaseModel):
    subject: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=5, max_length=4000)
    category: str = "other"
    priority: str = "normal"


class ReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    internal: bool = False


class StatusIn(BaseModel):
    status: str


class RateIn(BaseModel):
    rating: int = Field(ge=1, le=5)


def _tdict(t: SupportTicket):
    return {"id": t.id, "ref": t.ref, "subject": t.subject, "category": t.category, "priority": t.priority,
            "status": t.status, "rating": t.rating, "user": t.user_name, "created": lt(t.created_at), "updated": lt(t.updated_at)}


def _get_ticket(db, u: User, ref: str) -> SupportTicket:
    t = db.query(SupportTicket).filter(SupportTicket.ref == ref).first()
    if not t or (u.role != "super" and t.user_id != u.id):         # لا نكشف وجود تذكرة غيرك
        raise HTTPException(404, "التذكرة غير موجودة")
    return t


@router.post("/api/support/tickets")
def create_ticket(b: TicketIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"ticket:{u.id}", 5, 3600, "عدد التذاكر كبير، حاول لاحقاً")
    t = SupportTicket(ref="TTA-" + secrets.token_hex(3).upper(), user_id=u.id, user_name=u.name or u.username, subject=b.subject.strip(),
                      category=b.category if b.category in CATS else "other", priority=b.priority if b.priority in PRIOS else "normal")
    db.add(t)
    db.flush()
    db.add(SupportReply(ticket_id=t.id, author_id=u.id, author_name=t.user_name, is_staff=0, body=b.body.strip()))
    db.commit()
    for sup in db.query(User).filter(User.role == "super").all():
        notify(db, sup.id, "تذكرة دعم جديدة " + t.ref, t.subject, "support", "/super", dedupe="tk-new-" + t.ref)
    log(db, "support_ticket", "info", u, t.ref, t.subject, request)
    db.commit()
    return _tdict(t)


@router.get("/api/support/tickets")
def list_tickets(status: str = "", limit: int = 30, offset: int = 0, u: User = Depends(current), db: Session = Depends(get_db)):
    q = db.query(SupportTicket)
    if u.role != "super":
        q = q.filter(SupportTicket.user_id == u.id)
    if status in STATUSES:
        q = q.filter(SupportTicket.status == status)
    total = q.count()
    rows = q.order_by(SupportTicket.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    return {"total": total, "rows": [_tdict(t) for t in rows]}


@router.get("/api/support/tickets/{ref}")
def ticket(ref: str, u: User = Depends(current), db: Session = Depends(get_db)):
    t = _get_ticket(db, u, ref)
    q = db.query(SupportReply).filter(SupportReply.ticket_id == t.id)
    if u.role != "super":
        q = q.filter(SupportReply.is_internal == 0)                  # الردود الداخلية لا تظهر لصاحب التذكرة
    return {**_tdict(t), "replies": [{"id": r.id, "author": r.author_name, "staff": bool(r.is_staff), "internal": bool(r.is_internal),
                                      "body": r.body, "at": lt(r.created_at)} for r in q.order_by(SupportReply.id).all()]}


@router.post("/api/support/tickets/{ref}/reply")
def reply(ref: str, b: ReplyIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"tkreply:{u.id}", 20, 3600, "ردود كثيرة، حاول لاحقاً")
    t = _get_ticket(db, u, ref)
    if t.status == "closed":
        raise HTTPException(400, "التذكرة مغلقة، افتح تذكرة جديدة")
    staff = u.role == "super"
    db.add(SupportReply(ticket_id=t.id, author_id=u.id, author_name=(u.name or u.username), is_staff=1 if staff else 0,
                        is_internal=1 if (staff and b.internal) else 0, body=b.body.strip()))
    t.updated_at = now()
    if staff:
        t.status = "waiting" if not b.internal else t.status
        if not b.internal:
            notify(db, t.user_id, "رد جديد على تذكرتك " + t.ref, t.subject, "support", dedupe=f"tk-reply-{t.ref}-{int(now().timestamp())}")
    elif t.status in ("waiting", "solved"):
        t.status = "open"
    db.commit()
    log(db, "support_reply", "info", u, target=t.ref, detail="داخلي" if (staff and b.internal) else "", request=request)
    return {"ok": True}


@router.put("/api/support/tickets/{ref}/status")
def set_status(ref: str, b: StatusIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    t = _get_ticket(db, u, ref)
    if b.status not in STATUSES:
        raise HTTPException(400, "حالة غير صالحة")
    if u.role != "super" and b.status != "closed":                  # صاحب التذكرة يستطيع الإغلاق فقط
        raise HTTPException(403, "غير مسموح")
    t.status, t.updated_at = b.status, now()
    if u.role == "super":
        notify(db, t.user_id, f"تحديث حالة التذكرة {t.ref}", t.status, "support", dedupe=f"tk-st-{t.ref}-{t.status}")
    db.commit()
    log(db, "support_status", "info", u, target=t.ref, detail=t.status, request=request)
    return _tdict(t)


@router.post("/api/support/tickets/{ref}/rate")
def rate_ticket(ref: str, b: RateIn, u: User = Depends(current), db: Session = Depends(get_db)):
    t = _get_ticket(db, u, ref)
    if t.user_id != u.id or t.status not in ("solved", "closed"):
        raise HTTPException(400, "يمكن التقييم بعد حلّ التذكرة فقط")
    t.rating = b.rating
    db.commit()
    return {"ok": True}
