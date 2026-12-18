"""الملف الشخصي: صورة + نبذة قصيرة لكل مستخدم، ودليل الزملاء (يفعّله المعيد، ويستطيع كل مستخدم إخفاء ملفه).
العزل: كل الاستعلامات داخل مستأجر المعيد تلقائياً. بريد/هاتف/سجلات الحضور لا تظهر أبداً لغير صاحبها."""
import secrets

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import storage
from ..core import STAFF, current, get_db, log, rate, setting
from ..database import Batch, Friendship, GenderRec, Profile, User, now
from ..gender import gender_of, sep_on
from ..social_rules import side_ok
from ..profile_rules import check_avatar, clean_bio, match_query

router = APIRouter()
MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def _prof(db, uid, create=False):
    p = db.query(Profile).filter(Profile.user_id == uid).first()
    if not p and create:
        p = Profile(user_id=uid)
        db.add(p)
        db.flush()
    return p


def _open(db, me) -> bool:
    return setting(db, "profiles_visible") == "1"


def _card(db, u, p, batches=None, full=True):
    b = (batches or {}).get(u.batch_id, "") if u.role == "student" else ""
    return {"id": u.id, "name": u.name or u.username, "username": u.username,
            "role": "student" if u.role == "student" else "staff", "kind": u.kind or "", "batch": b,
            "bio": (p.bio if p else "") or "", "avatar": bool(p and p.avatar), "v": int(p.updated_at.timestamp()) if p and p.updated_at else 0}


@router.get("/api/profile/me")
def my_profile(db: Session = Depends(get_db), me: User = Depends(current)):
    p = _prof(db, me.id)
    c = _card(db, me, p, {b.id: b.name for b in db.query(Batch).all()})
    c.update(hidden=bool(p and p.hidden), directory_open=_open(db, me), can_search=me.role in STAFF or _open(db, me))
    return c


class ProfIn(BaseModel):
    bio: str = ""
    hidden: bool = False


@router.put("/api/profile/me")
def save_profile(b: ProfIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    rate(f"prof:{me.id}", 20, 60, "محاولات كثيرة")
    p = _prof(db, me.id, True)
    p.bio, p.hidden, p.updated_at = clean_bio(b.bio), 1 if b.hidden else 0, now()
    db.commit()
    return {"ok": True, "bio": p.bio, "hidden": bool(p.hidden)}


@router.post("/api/profile/me/avatar")
async def upload_avatar(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), me: User = Depends(current)):
    rate(f"avt:{me.id}", 8, 300, "محاولات رفع كثيرة، انتظر قليلاً")
    data = await file.read(700_000)
    ext, err = check_avatar(data)
    if err:
        raise HTTPException(422, err)
    p = _prof(db, me.id, True)
    old = p.avatar
    name = f"avatar_{me.id}_{secrets.token_hex(6)}.{ext}"
    storage.save(name, data)
    p.avatar, p.updated_at = name, now()
    db.commit()
    if old:
        try:
            storage.delete(old)
        except Exception:                                    # noqa: BLE001
            pass
    log(db, "profile_avatar", "info", me, target=me.username, detail="تحديث صورة", request=request)
    return {"ok": True}


@router.delete("/api/profile/me/avatar")
def del_avatar(db: Session = Depends(get_db), me: User = Depends(current)):
    p = _prof(db, me.id)
    if p and p.avatar:
        old, p.avatar, p.updated_at = p.avatar, "", now()
        db.commit()
        try:
            storage.delete(old)
        except Exception:                                    # noqa: BLE001
            pass
    return {"ok": True}


def _can_view(db, me, target, p) -> bool:
    if target.id == me.id or me.role in STAFF or me.role == "super":
        return True
    if target.status != "active":
        return False
    if target.role in STAFF:                                   # صورة معيدي (ضمن نطاقي فقط، فـ db.get مقيّد بالمستأجر)
        return setting(db, "social_enabled") == "1" or _open(db, me)
    if me.role == "student" and target.role == "student" and not side_ok(sep_on(db), gender_of(db, me.id), gender_of(db, target.id)):
        return False                                           # الفصل بالجنس: لا يُرى ملف الجنس الآخر
    fr = db.query(Friendship.id).filter(Friendship.pair == f"{min(me.id, target.id)}-{max(me.id, target.id)}", Friendship.status == "accepted").first()
    if fr:                                                     # الأصدقاء يرون صور بعضهم حتى لو أخفى أحدهم ملفه من البحث
        return True
    if not (_open(db, me) or setting(db, "social_enabled") == "1") or (p and p.hidden):
        return False
    return True


@router.get("/api/profile/search")
def search(q: str = "", db: Session = Depends(get_db), me: User = Depends(current)):
    if not (me.role in STAFF or _open(db, me)):
        raise HTTPException(403, "لم يفعّل معيدك دليل الملفات الشخصية")
    rate(f"psr:{me.id}", 40, 60, "عمليات بحث كثيرة، انتظر قليلاً")
    q = match_query(q)
    if len(q) < 2:
        return {"items": [], "hint": "اكتب حرفين على الأقل من الاسم أو اسم المستخدم"}
    like = "%" + q.replace("%", "").replace("_", "") + "%"
    qry = db.query(User).filter(User.id != me.id, User.status == "active", or_(User.name.ilike(like), User.username.ilike(like)))
    if me.role == "student" and sep_on(db):                    # فصل تام: الطلاب من نفس الجنس فقط (المعيدون يبقون ظاهرين)
        mg = gender_of(db, me.id)
        same = db.query(GenderRec.user_id).filter(GenderRec.gender == (mg or "-"))
        qry = qry.filter(or_(User.role != "student", User.id.in_(same)))
    rows = qry.order_by(User.name).limit(40).all()                  # الاستعلام مقيّد تلقائياً بمستأجر المعيد
    hid = {p.user_id for p in db.query(Profile).filter(Profile.hidden == 1).all()} if me.role not in STAFF else set()
    ps = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_([r.id for r in rows] or [0])).all()}
    bs = {b.id: b.name for b in db.query(Batch).all()}
    items = [_card(db, u, ps.get(u.id), bs) for u in rows if u.role in ("student",) + STAFF and u.id not in hid]
    return {"items": items[:20], "hint": ""}


def _target(db, me, uid):
    t = db.get(User, uid)                                         # db.get مقيّد بمستأجر المعيد
    if not t or t.status == "deleted":
        raise HTTPException(404, "الملف غير موجود")
    p = _prof(db, uid)
    if not _can_view(db, me, t, p):
        raise HTTPException(404, "الملف غير موجود")               # نفس الرد للمخفي وغير الموجود (لا تسريب)
    return t, p


@router.get("/api/profile/{uid}")
def view(uid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    t, p = _target(db, me, uid)
    return _card(db, t, p, {b.id: b.name for b in db.query(Batch).all()})


@router.get("/api/profile/{uid}/avatar")
def avatar(uid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    t, p = _target(db, me, uid)
    if not p or not p.avatar:
        raise HTTPException(404, "لا توجد صورة")
    data = storage.read(p.avatar)
    if data is None:
        raise HTTPException(404, "لا توجد صورة")
    ext = p.avatar.rsplit(".", 1)[-1]
    return Response(data, media_type=MIME.get(ext, "image/jpeg"), headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})
