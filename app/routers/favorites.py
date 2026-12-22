"""المفضلة للطالب (ملف/فيديو/رابط من المواد) + إعادة توجيهها لزميل من نفس الجنس في المحادثة الخاصة.
الأمان: المفضلة لصاحبها فقط • لا تُعرض إلا المواد المرئية للمستخدم الآن (نفس قاعدة /api/materials) • إعادة التوجيه تمرّ بقواعد المحادثة الخاصة
نفسها (التواصل مفعّل، صداقة، عدم حظر، تفضيلات الاستقبال) + نفس الجنس دائماً + إعداد المعيد social_forward + المادة مرئية للمستلم."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core import STAFF, current, get_db, log, rate, setting
from ..database import Material, MaterialFav, Subject, User, now
from ..gender import gender_of
from .. import social_rules as R

router = APIRouter()
MAX_FAVS = 500
MARK = "⟦mat:"                                            # علامة بداية رسالة المادة المحوّلة (تُرسم كبطاقة؛ التفاصيل تُجلب من الخادم لا من النص)


def _card(db, m, subs):
    from .lms import _domain, _ext, _ytid, can_download
    s = subs.get(m.subject_id)
    return {"id": m.id, "title": m.title, "kind": m.kind, "url": m.url if m.kind != "file" else "", "subject": s.name if s else "",
            "ext": _ext(m), "domain": _domain(m), "yt": _ytid(m), "size": m.size, "date": m.created_at.strftime("%Y-%m-%d") if m.created_at else ""}


def _vis(db, u, mid):
    from .lms import _visible
    return _visible(db, u, mid)


@router.get("/api/favorites/ids")
def fav_ids(u: User = Depends(current), db: Session = Depends(get_db)):
    return {"ids": [r.material_id for r in db.query(MaterialFav).filter(MaterialFav.user_id == u.id).all()]}


@router.get("/api/favorites")
def fav_list(u: User = Depends(current), db: Session = Depends(get_db)):
    subs = {s.id: s for s in db.query(Subject)}
    out = []
    for f in db.query(MaterialFav).filter(MaterialFav.user_id == u.id).order_by(MaterialFav.id.desc()).limit(MAX_FAVS).all():
        try:
            m = _vis(db, u, f.material_id)
        except HTTPException:
            continue                                              # حُذفت المادة أو لم تعد مرئية: تُخفى (لا تُعرض بياناتها)
        c = _card(db, m, subs)
        from .lms import can_download
        c["can_download"] = can_download(db, u, m)
        c["saved"] = f.created_at.strftime("%Y-%m-%d") if f.created_at else ""
        out.append(c)
    return out


@router.post("/api/favorites/{mid}")
def fav_add(mid: int, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"fav:{u.id}", 60, 60)
    _vis(db, u, mid)
    if db.query(MaterialFav).filter(MaterialFav.user_id == u.id, MaterialFav.material_id == mid).first():
        return {"ok": True, "saved": True}
    if db.query(MaterialFav).filter(MaterialFav.user_id == u.id).count() >= MAX_FAVS:
        raise HTTPException(422, f"وصلت الحد الأقصى للمفضلة ({MAX_FAVS}). احذف بعض العناصر أولاً")
    db.add(MaterialFav(user_id=u.id, material_id=mid))
    db.commit()
    return {"ok": True, "saved": True}


@router.delete("/api/favorites/{mid}")
def fav_del(mid: int, u: User = Depends(current), db: Session = Depends(get_db)):
    db.query(MaterialFav).filter(MaterialFav.user_id == u.id, MaterialFav.material_id == mid).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "saved": False}


@router.get("/api/favorites/card/{mid}")
def fav_card(mid: int, u: User = Depends(current), db: Session = Depends(get_db)):
    """بيانات بطاقة المادة المحوّلة كما تراها أنت (مرئية لك أم لا). لا نثق بنص الرسالة."""
    m = _vis(db, u, mid)
    return _card(db, m, {s.id: s for s in db.query(Subject)})


@router.get("/api/favorites/targets")
def targets(u: User = Depends(current), db: Session = Depends(get_db)):
    """الزملاء الذين يمكن إعادة التوجيه إليهم: أصدقاء مقبولون، طلاب نشطون، غير محظورين، ومن نفس جنسك (المحدَّد)."""
    from . import social as S
    from ..database import Friendship
    from sqlalchemy import or_
    S._gate(db, u)
    S._student_only(u)
    if setting(db, "social_forward") != "1" or setting(db, "social_dm") != "1":
        return {"enabled": False, "rows": []}
    mg = gender_of(db, u.id)
    if mg not in R.GENDERS:
        return {"enabled": True, "rows": [], "why": "حدّد جنسك في الحساب أولاً"}
    rows = db.query(Friendship).filter(or_(Friendship.a_id == u.id, Friendship.b_id == u.id), Friendship.status == "accepted").all()
    ids = [(f.b_id if f.a_id == u.id else f.a_id) for f in rows]
    users, ps = S._users(db, ids)
    out = []
    for i in ids:
        t = users.get(i)
        if not t or t.role != "student" or t.status != "active" or S._blocked(db, u.id, i) or gender_of(db, i) != mg:
            continue
        out.append(S._card(t, ps.get(i)))
    out.sort(key=lambda c: c["name"])
    return {"enabled": True, "rows": out}


class FwdIn(BaseModel):
    to: int
    note: str = Field(default="", max_length=300)


@router.post("/api/favorites/{mid}/forward")
def forward(mid: int, b: FwdIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    from . import social as S
    S._gate(db, u)
    S._student_only(u)
    if setting(db, "social_forward") != "1":
        raise HTTPException(403, "لم يفعّل معيدك إعادة التوجيه للزملاء")
    rate(f"fwd:{u.id}", 20, 600, "إعادة توجيه كثيرة، حاول بعد قليل")
    m = _vis(db, u, mid)
    t = db.get(User, b.to)
    if not t or t.role != "student" or t.status != "active" or t.id == u.id:
        raise HTTPException(404, "الزميل غير موجود")
    ga, gb = gender_of(db, u.id), gender_of(db, t.id)
    if ga not in R.GENDERS or ga != gb:
        raise HTTPException(403, "إعادة التوجيه متاحة بين الطلاب من نفس الجنس فقط (وبعد تحديد الجنس في الحساب)")
    try:
        _vis(db, t, mid)
    except HTTPException:
        raise HTTPException(422, "هذه المادة غير متاحة لزميلك (دفعة أخرى)")
    dm = S.open_dm(t.id, db, u)                                    # يتحقق: تفعيل الخاص، الحظر، الصداقة، الفصل بين الجنسين
    c, mem = S._chat_for(db, u, dm["chat_id"])
    S._can_post(db, u, c, mem)                                     # تفضيلات استقبال الزميل
    body = f"{MARK}{m.id}⟧"
    note = R.clean_msg(b.note or "", 300)
    if note:
        body += "\n" + note
    msg = S._post_message(db, u, c, mem, body, "")
    log(db, "material_forward", "info", u, target=str(m.id), detail="إلى زميل", request=request)
    return {"ok": True, "chat_id": c.id, "msg_id": msg.id}
