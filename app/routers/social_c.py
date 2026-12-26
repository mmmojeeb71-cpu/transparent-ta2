"""المرحلة 4ب من التواصل (v10.9.17): القنوات والقصص. جداول جديدة فقط.
القناة = مجموعة مُعلَّمة (SocChannel): النشر للمشرفين، والمشتركون يقرؤون ويتفاعلون، وقائمة المشتركين مخفية عنهم؛ ينشئها المعيد فقط.
القصص: معطّلة افتراضياً (social_stories=0) وتنتهي تلقائياً؛ يراها أصدقاء صاحبها (بنفس قواعد الجنس والحظر) وقصص المعيد يراها طلابه.
خصوصية: المعيد لا يشاهد قصص الطلاب إلا إن وُجد بلاغ مفتوح على صاحبها، ويستطيع حذفها. التبليغ عن القصة يتم عبر بلاغ «مستخدم» الموجود."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import filetype, storage
from .. import social_rules as R
from ..core import STAFF, current, get_db, log, rate, setting
from ..database import Friendship, SocChannel, SocChat, SocChatMeta, SocMember, SocReport, SocStory, SocStoryView, User, UserBlock, now
from ..gender import gender_of, gmap, sep_on
from .social import _card, _gate, _glog, _int, _iso, _users

router = APIRouter()
BGS = ("p1", "p2", "p3", "p4", "p5", "p6")


# ───────────── القنوات
class ChanIn(BaseModel):
    name: str = ""
    descr: str = Field(default="", max_length=400)
    privacy: str = "public"
    gender: str = "x"


@router.post("/api/social/channels")
def channel_create(b: ChanIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    if me.role not in STAFF:
        raise HTTPException(403, "إنشاء القنوات للمعيد فقط")
    rate(f"sch:{me.id}", 10, 3600)
    name, err = R.valid_group_name(b.name)
    if err:
        raise HTTPException(422, err)
    gg = b.gender if b.gender in R.GROUP_GENDERS else "x"
    c = SocChat(kind="group", title=name, descr=R.clean_text(b.descr, 300), privacy=R.choice(b.privacy, ("public", "invite"), "public"), send_perm="mods", allow_links=1, created_by=me.id)
    db.add(c)
    db.flush()
    db.add(SocMember(chat_id=c.id, user_id=me.id, role="owner"))
    db.add(SocChatMeta(chat_id=c.id, gender=gg))
    db.add(SocChannel(chat_id=c.id))
    _glog(db, c, me, "create", detail="قناة")
    db.commit()
    log(db, "social_channel_create", "info", me, target=name, request=request)
    return {"ok": True, "id": c.id, "gender": gg}


# ───────────── القصص
def _on(db):
    if setting(db, "social_stories") != "1":
        raise HTTPException(403, "القصص غير مفعّلة")


def _hours(db):
    return _int(db, "social_story_hours", 1, 72, 24)


def _friend_ids(db, me_id):
    rows = db.query(Friendship).filter(Friendship.status == "accepted", (Friendship.a_id == me_id) | (Friendship.b_id == me_id)).all()
    return {r.b_id if r.a_id == me_id else r.a_id for r in rows}


def _blocked_ids(db, me_id):
    rows = db.query(UserBlock).filter((UserBlock.user_id == me_id) | (UserBlock.blocked_id == me_id)).all()
    return {r.blocked_id if r.user_id == me_id else r.user_id for r in rows}


def _purge(db):
    """حذف مادي لعدد محدود من القصص المنتهية (وصورها) عند كل قائمة؛ لا يعتمد على مهمة خلفية."""
    old = db.query(SocStory).filter(SocStory.expires_at < now() - timedelta(hours=1)).limit(20).all()
    for s in old:
        if s.name:
            try:
                storage.delete(s.name)
            except Exception:                                   # noqa: BLE001
                pass
        db.query(SocStoryView).filter(SocStoryView.story_id == s.id).delete()
        db.delete(s)
    if old:
        db.commit()


def _can_view(db, me, s):
    """هل يحق لـ me مشاهدة القصة؟ (القصة غير منتهية مفترضة)"""
    if s.user_id == me.id:
        return True
    if me.role in STAFF:                                        # المعيد: فقط عند وجود بلاغ مفتوح على صاحبها
        return bool(db.query(SocReport.id).filter(SocReport.kind == "user", SocReport.ref_id == s.user_id, SocReport.status == "open").first())
    owner = db.get(User, s.user_id)
    if not owner or owner.status != "active":
        return False
    if owner.id in _blocked_ids(db, me.id):
        return False
    if owner.role in STAFF:
        return True
    if owner.id not in _friend_ids(db, me.id):
        return False
    return R.side_ok(sep_on(db), gender_of(db, me.id), gender_of(db, owner.id))


def _item(s, viewed=False, views=None):
    d = {"id": s.id, "kind": s.kind, "body": s.body, "bg": s.bg, "at": _iso(s.created_at), "expires": _iso(s.expires_at), "viewed": viewed}
    if views is not None:
        d["views"] = views
    return d


@router.get("/api/social/stories")
def stories(db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    _purge(db)
    q = db.query(SocStory).filter(SocStory.expires_at > now())
    mine = q.filter(SocStory.user_id == me.id).order_by(SocStory.id).all()
    seen = {v for (v,) in db.query(SocStoryView.story_id).filter(SocStoryView.viewer_id == me.id).all()}
    out = []
    mv = {}
    if mine:
        mv = dict(db.query(SocStoryView.story_id, func.count(SocStoryView.id)).filter(SocStoryView.story_id.in_([s.id for s in mine])).group_by(SocStoryView.story_id).all())
    me_card = {"id": me.id, "name": me.name or me.username, "avatar": False, "v": 0}
    out.append({"user": me_card, "mine": True, "unseen": 0, "items": [_item(s, True, int(mv.get(s.id, 0))) for s in mine]})
    if me.role in STAFF:
        return {"items": out, "hours": _hours(db)}
    owners = _friend_ids(db, me.id)
    owners |= {u for (u,) in db.query(User.id).filter(User.role.in_(STAFF), User.status == "active").all()}
    owners -= _blocked_ids(db, me.id)
    owners.discard(me.id)
    if owners:
        mg, gm, sep = gender_of(db, me.id), gmap(db, owners), sep_on(db)
        staff_ids = {u for (u,) in db.query(User.id).filter(User.id.in_(list(owners)), User.role.in_(STAFF)).all()}
        rows = q.filter(SocStory.user_id.in_(list(owners))).order_by(SocStory.id).all()
        rows = [s for s in rows if s.user_id in staff_ids or R.side_ok(sep, mg, gm.get(s.user_id, ""))]
        us, ps = _users(db, list({s.user_id for s in rows}))
        by = {}
        for s in rows:
            by.setdefault(s.user_id, []).append(s)
        for uid, arr in by.items():
            if uid not in us:
                continue
            un = sum(1 for s in arr if s.id not in seen)
            out.append({"user": _card(us[uid], ps.get(uid), {"staff": uid in staff_ids}), "mine": False, "unseen": un, "items": [_item(s, s.id in seen) for s in arr]})
        out[1:] = sorted(out[1:], key=lambda g: (g["unseen"] == 0, -max(i["id"] for i in g["items"])))
    return {"items": out, "hours": _hours(db)}


class TextIn(BaseModel):
    body: str = Field(min_length=1, max_length=400)
    bg: str = "p1"


def _new(db, me, **kw):
    n = db.query(func.count(SocStory.id)).filter(SocStory.user_id == me.id, SocStory.expires_at > now()).scalar() or 0
    if n >= 15:
        raise HTTPException(409, "وصلت للحد الأقصى من القصص الفعّالة (15)")
    s = SocStory(user_id=me.id, expires_at=now() + timedelta(hours=_hours(db)), **kw)
    db.add(s)
    db.commit()
    return s


@router.post("/api/social/stories/text")
def story_text(b: TextIn, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    rate(f"sst:{me.id}", 20, 86400, "وصلت للحد اليومي من القصص")
    body = R.clean_msg(b.body, 400)
    if not body:
        raise HTTPException(422, "النص فارغ")
    s = _new(db, me, kind="text", body=body, bg=b.bg if b.bg in BGS else "p1")
    log(db, "social_story_new", "info", me, target=f"story {s.id}", detail="نص", request=request)
    return {"ok": True, "item": _item(s, True, 0)}


@router.post("/api/social/stories/image")
async def story_image(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    rate(f"ssi:{me.id}", 20, 86400, "وصلت للحد اليومي من القصص")
    cap = _int(db, "social_media_kb", 200, 10000, 2500) * 1024
    data = await file.read(cap + 1)
    if not data:
        raise HTTPException(422, "الملف فارغ")
    if len(data) > cap:
        raise HTTPException(413, f"الحجم أكبر من المسموح ({cap // 1024} ك.ب)")
    ext = filetype.sniff(data)
    got, _mime = R.attach_kind(ext, "image")
    if got != "image":
        raise HTTPException(415, "نوع الملف غير مدعوم (صور jpg/png/webp فقط)")
    name = f"story_{me.id}_{secrets.token_hex(10)}.{ext}"
    storage.save(name, data)
    try:
        s = _new(db, me, kind="image", name=name, size=len(data), body=R.clean_msg((request.query_params.get("caption") or ""), 200))
    except Exception:                                           # noqa: BLE001
        db.rollback()
        try:
            storage.delete(name)
        except Exception:                                       # noqa: BLE001
            pass
        raise
    log(db, "social_story_new", "info", me, target=f"story {s.id}", detail="صورة", request=request)
    return {"ok": True, "item": _item(s, True, 0)}


def _get(db, me, sid):
    s = db.get(SocStory, sid)
    if not s or s.expires_at <= now() or not _can_view(db, me, s):
        raise HTTPException(404, "القصة غير موجودة")
    return s


@router.get("/api/social/stories/{sid}/media")
def story_media(sid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    s = _get(db, me, sid)
    if s.kind != "image" or not s.name:
        raise HTTPException(404, "القصة غير موجودة")
    data = storage.read(s.name)
    if data is None:
        raise HTTPException(404, "القصة غير موجودة")
    ext = s.name.rsplit(".", 1)[-1]
    return Response(content=data, media_type={"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(ext, "application/octet-stream"),
                    headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})


@router.post("/api/social/stories/{sid}/view")
def story_view(sid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    s = _get(db, me, sid)
    if s.user_id != me.id and me.role not in STAFF:
        if not db.query(SocStoryView.id).filter(SocStoryView.story_id == s.id, SocStoryView.viewer_id == me.id).first():
            db.add(SocStoryView(story_id=s.id, viewer_id=me.id))
            try:
                db.commit()
            except Exception:                                   # noqa: BLE001  سباق: سُجّلت مسبقاً
                db.rollback()
    return {"ok": True}


@router.get("/api/social/stories/{sid}/viewers")
def story_viewers(sid: int, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    _on(db)
    s = db.get(SocStory, sid)
    if not s or s.user_id != me.id:
        raise HTTPException(404, "القصة غير موجودة")
    vs = db.query(SocStoryView).filter(SocStoryView.story_id == s.id).order_by(SocStoryView.id.desc()).limit(200).all()
    us, ps = _users(db, [v.viewer_id for v in vs])
    return {"items": [dict(_card(us[v.viewer_id], ps.get(v.viewer_id)), at=_iso(v.at)) for v in vs if v.viewer_id in us]}


@router.delete("/api/social/stories/{sid}")
def story_delete(sid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    _gate(db, me)
    s = db.get(SocStory, sid)
    if not s or not (s.user_id == me.id or me.role in STAFF):
        raise HTTPException(404, "القصة غير موجودة")
    if s.name:
        try:
            storage.delete(s.name)
        except Exception:                                       # noqa: BLE001
            pass
    db.query(SocStoryView).filter(SocStoryView.story_id == s.id).delete()
    db.delete(s)
    db.commit()
    log(db, "social_story_delete", "info", me, target=f"story {sid}", detail="مالك" if s.user_id == me.id else "إشراف", request=request)
    return {"ok": True}
