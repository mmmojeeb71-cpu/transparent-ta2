"""بنرات متعددة + فيديو ترويجي لكل معيد (v10.9.0). الحدود يضبطها مدير المنصة وتُفرض هنا في الخادم.
العزل: كل الاستعلامات عبر db (مقيّدة بمستأجر المعيد)، وملفات التخزين لا تُخدم إلا بأسماء تخص المستأجر نفسه."""
import json
import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import storage
from ..banner_rules import (anim_of, clamp_int, is_live, over_limit, parse_dt, parse_range, quota_state, reorder, video_kind_ok,
                            video_link, window_ok)
from ..core import admin_only, current, get_db, log, rate, setting
from ..database import Banner, PromoVideo, Setting, UserPref
from ..engage_rules import link_ok
from ..filetype import sniff

router = APIRouter()
IMG = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
VID = {"mp4": "video/mp4", "webm": "video/webm"}
MAX_IMG = 1_500_000
MB = 1024 * 1024


def _t(db):
    t = getattr(db, "tenant", None)
    if t is None or t == -1:
        raise HTTPException(403, "غير متاح لهذا الحساب")
    return t


def limits(db) -> dict:
    return {
        "max": clamp_int(setting(db, "banner_max"), 1, 20, 5), "secs": clamp_int(setting(db, "banner_secs"), 2, 30, 6),
        "auto": setting(db, "banner_auto") != "0", "anim": anim_of(setting(db, "banner_anim")),
        "promo": setting(db, "promo_enabled") != "0", "promo_mb": clamp_int(setting(db, "promo_max_mb"), 1, 500, 30),
        "promo_sec": clamp_int(setting(db, "promo_max_sec"), 5, 600, 90), "quota_mb": clamp_int(setting(db, "storage_quota_mb"), 10, 20000, 500),
    }


def used_bytes(db) -> int:
    a = db.query(func.coalesce(func.sum(Banner.size), 0)).scalar() or 0
    b = db.query(func.coalesce(func.sum(PromoVideo.size), 0)).scalar() or 0
    return int(a) + int(b)


def _migrate_legacy(db):
    """بانر النظام القديم (إعداد واحد) ينتقل مرة واحدة إلى جدول البنرات دون حذف صورته."""
    t = _t(db)
    if db.query(Banner).count():
        return
    r = db.get(Setting, f"t{t}:banner")
    try:
        d = json.loads(r.value) if r and r.value else {}
    except ValueError:
        d = {}
    n = d.get("name", "")
    if not n or not n.startswith(f"banner_{t}_"):
        return
    db.add(Banner(title="", image=n, alt=d.get("alt", ""), link=d.get("link", ""), status="published", sort_order=1, size=len(storage.read(n) or b"")))
    r.value = ""
    db.commit()


def _row(b: Banner, now=None) -> dict:
    return {"id": b.id, "title": b.title, "descr": b.descr, "alt": b.alt, "link": b.link, "status": b.status, "order": b.sort_order,
            "start": b.start_at.strftime("%Y-%m-%dT%H:%M") if b.start_at else "", "end": b.end_at.strftime("%Y-%m-%dT%H:%M") if b.end_at else "",
            "size": b.size, "v": int((b.updated_at or datetime.utcnow()).timestamp()),
            "live": is_live(b.status, b.start_at, b.end_at, now or datetime.utcnow())}


def _text(s, n):
    return re.sub(r"[\x00-\x1f]", "", (s or "")).strip()[:n]


def _fields(title, descr, alt, link, start, end, status):
    link = (link or "").strip()
    if link and not link_ok(link):
        raise HTTPException(422, "الرابط غير صالح (http/https أو مسار داخلي)")
    try:
        s, e = parse_dt(start), parse_dt(end)
    except ValueError:
        raise HTTPException(422, "تاريخ غير صالح")
    if not window_ok(s, e):
        raise HTTPException(422, "تاريخ النهاية يجب أن يكون بعد البداية")
    if status not in ("published", "paused", "draft"):
        raise HTTPException(422, "حالة غير صالحة")
    return dict(title=_text(title, 120), descr=_text(descr, 300), alt=_text(alt, 120), link=link, start_at=s, end_at=e, status=status)


def _check_quota(db, add_bytes, freed=0):
    q = limits(db)["quota_mb"] * MB
    if used_bytes(db) - freed + add_bytes > q:
        raise HTTPException(413, f"تجاوزت حصة التخزين المخصّصة ({limits(db)['quota_mb']}MB). احذف بنراً أو فيديو ثم أعد المحاولة")


async def _read_img(file: UploadFile):
    data = await file.read(MAX_IMG + 1)
    if len(data) > MAX_IMG:
        raise HTTPException(413, "الصورة كبيرة؛ الحد الأقصى 1.5MB (تُصغَّر تلقائياً من المتصفح)")
    ext = sniff(data)
    if ext not in IMG:
        raise HTTPException(422, "الصورة يجب أن تكون JPG أو PNG أو WEBP")
    return data, ext


# ───────── إدارة البنرات
@router.get("/api/admin/banners")
def list_banners(db: Session = Depends(get_db), me=Depends(admin_only)):
    _migrate_legacy(db)
    L = limits(db)
    rows = db.query(Banner).order_by(Banner.sort_order, Banner.id).all()
    u = used_bytes(db)
    return {"items": [_row(b) for b in rows], "limits": L, "used": u, "quota": L["quota_mb"] * MB, "quota_state": quota_state(u, L["quota_mb"])}


@router.post("/api/admin/banners")
async def add_banner(request: Request, file: UploadFile = File(...), title: str = Form(""), descr: str = Form(""), alt: str = Form(""),
                     link: str = Form(""), start: str = Form(""), end: str = Form(""), status: str = Form("published"),
                     db: Session = Depends(get_db), me=Depends(admin_only)):
    rate(f"bnr:{me.id}", 20, 600, "محاولات كثيرة")
    t = _t(db)
    _migrate_legacy(db)
    L = limits(db)
    if over_limit(db.query(Banner).count(), L["max"]):
        raise HTTPException(409, f"بلغت الحد الأقصى للبنرات ({L['max']}) الذي حدّده مدير المنصة")
    f = _fields(title, descr, alt, link, start, end, status)
    data, ext = await _read_img(file)
    _check_quota(db, len(data))
    name = f"banner_{t}_{secrets.token_hex(6)}.{ext}"
    storage.save(name, data)
    mx = db.query(func.coalesce(func.max(Banner.sort_order), 0)).scalar() or 0
    b = Banner(image=name, size=len(data), sort_order=mx + 1, **f)
    db.add(b)
    db.commit()
    log(db, "banner_set", "info", me, target=me.username, detail=f"إضافة بانر #{b.id}", request=request)
    return {"ok": True, "id": b.id}


@router.post("/api/admin/banners/{bid}")
async def edit_banner(bid: int, request: Request, file: UploadFile | None = File(None), title: str = Form(""), descr: str = Form(""),
                      alt: str = Form(""), link: str = Form(""), start: str = Form(""), end: str = Form(""), status: str = Form("published"),
                      db: Session = Depends(get_db), me=Depends(admin_only)):
    rate(f"bnr:{me.id}", 30, 600, "محاولات كثيرة")
    t = _t(db)
    b = db.get(Banner, bid)
    if not b:
        raise HTTPException(404, "البانر غير موجود")
    f = _fields(title, descr, alt, link, start, end, status)
    old = None
    if file is not None and file.filename:
        data, ext = await _read_img(file)
        _check_quota(db, len(data), b.size or 0)
        name = f"banner_{t}_{secrets.token_hex(6)}.{ext}"
        storage.save(name, data)
        old, b.image, b.size = b.image, name, len(data)
    for k, v in f.items():
        setattr(b, k, v)
    b.updated_at = datetime.utcnow()
    db.commit()
    if old:
        try:
            storage.delete(old)
        except Exception:                                                # noqa: BLE001
            pass
    log(db, "banner_set", "info", me, target=me.username, detail=f"تعديل بانر #{b.id}", request=request)
    return {"ok": True}


class OrderIn(BaseModel):
    ids: list[int]


@router.post("/api/admin/banners-order")
def order_banners(b: OrderIn, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    rows = db.query(Banner).all()
    new = reorder([r.id for r in rows], b.ids)
    pos = {i: n + 1 for n, i in enumerate(new)}
    for r in rows:
        r.sort_order = pos[r.id]
    db.commit()
    log(db, "banner_set", "info", me, target=me.username, detail="إعادة ترتيب البنرات", request=request)
    return {"ok": True}


@router.delete("/api/admin/banners/{bid}")
def del_banner_row(bid: int, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    b = db.get(Banner, bid)
    if not b:
        raise HTTPException(404, "البانر غير موجود")
    n = b.image
    db.delete(b)
    db.commit()
    if n:
        try:
            storage.delete(n)
        except Exception:                                                # noqa: BLE001
            pass
    log(db, "banner_del", "info", me, target=me.username, detail=f"حذف بانر #{bid}", request=request)
    return {"ok": True}


# ───────── للطلاب
@router.get("/api/banners")
def live_banners(db: Session = Depends(get_db), u=Depends(current)):
    try:
        _t(db)
    except HTTPException:
        return {"items": [], "secs": 6, "auto": True, "anim": "fade"}
    _migrate_legacy(db)
    L, now = limits(db), datetime.utcnow()
    rows = [b for b in db.query(Banner).order_by(Banner.sort_order, Banner.id).all() if is_live(b.status, b.start_at, b.end_at, now)][: L["max"]]
    return {"items": [{"id": b.id, "title": b.title, "descr": b.descr, "alt": b.alt or b.title, "link": b.link, "v": int((b.updated_at or now).timestamp())} for b in rows],
            "secs": L["secs"], "auto": L["auto"], "anim": L["anim"]}


@router.get("/api/banners/{bid}/image")
def banner_img(bid: int, db: Session = Depends(get_db), u=Depends(current)):
    t = _t(db)
    b = db.get(Banner, bid)
    if not b or not b.image.startswith(f"banner_{t}_"):
        raise HTTPException(404, "لا يوجد بانر")
    if getattr(u, "role", "") == "student" and not is_live(b.status, b.start_at, b.end_at, datetime.utcnow()):
        raise HTTPException(404, "لا يوجد بانر")
    data = storage.read(b.image)
    if data is None:
        raise HTTPException(404, "لا يوجد بانر")
    return Response(data, media_type=IMG.get(b.image.rsplit(".", 1)[-1], "image/jpeg"), headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


# ───────── الفيديو الترويجي
def _promo(db):
    _t(db)
    return db.query(PromoVideo).order_by(PromoVideo.id.desc()).first()


def _promo_row(p, admin=False):
    if not p:
        return None
    d = {"id": p.id, "kind": p.kind, "title": p.title, "ref": p.ref, "dur": p.dur, "has_cover": bool(p.cover), "status": p.status,
         "v": int(p.created_at.timestamp()) if p.created_at else 0}
    if admin:
        d.update(url=p.url, size=p.size, ext=p.ext)
    return d


@router.get("/api/promo")
def promo(db: Session = Depends(get_db), u=Depends(current)):
    try:
        p = _promo(db)
    except HTTPException:
        return {"enabled": False, "item": None}
    ok = limits(db)["promo"] and p and p.status == "published"
    return {"enabled": bool(ok), "item": _promo_row(p) if ok else None}


def _own_file(db, n):
    return bool(n) and n.startswith(f"promo_{_t(db)}_")


@router.get("/api/promo/file")
def promo_file(request: Request, db: Session = Depends(get_db), u=Depends(current)):
    p = _promo(db)
    if not p or p.kind != "upload" or not _own_file(db, p.file) or (getattr(u, "role", "") == "student" and (p.status != "published" or not limits(db)["promo"])):
        raise HTTPException(404, "لا يوجد فيديو")
    data = storage.read(p.file)
    if data is None:
        raise HTTPException(404, "لا يوجد فيديو")
    mime, size = VID.get(p.ext, "video/mp4"), len(data)
    h = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"}
    rg = parse_range(request.headers.get("range", ""), size)
    if rg == "bad":
        return Response(status_code=416, headers={**h, "Content-Range": f"bytes */{size}"})
    if rg:
        a, b = rg
        return Response(data[a:b + 1], status_code=206, media_type=mime, headers={**h, "Content-Range": f"bytes {a}-{b}/{size}"})
    return Response(data, media_type=mime, headers=h)


@router.get("/api/promo/cover")
def promo_cover(db: Session = Depends(get_db), u=Depends(current)):
    p = _promo(db)
    if not p or not p.cover or not p.cover.startswith(f"promo_{_t(db)}_"):
        raise HTTPException(404, "لا يوجد غلاف")
    data = storage.read(p.cover)
    if data is None:
        raise HTTPException(404, "لا يوجد غلاف")
    return Response(data, media_type=IMG.get(p.cover.rsplit(".", 1)[-1], "image/jpeg"), headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.get("/api/admin/promo")
def promo_admin(db: Session = Depends(get_db), me=Depends(admin_only)):
    p = _promo(db)
    L = limits(db)
    return {"item": _promo_row(p, True), "limits": L, "used": used_bytes(db), "quota": L["quota_mb"] * MB}


def _drop_files(*names):
    for n in names:
        if n:
            try:
                storage.delete(n)
            except Exception:                                            # noqa: BLE001
                pass


@router.post("/api/admin/promo")
async def promo_set(request: Request, title: str = Form(""), url: str = Form(""), dur: str = Form("0"), status: str = Form("published"),
                    file: UploadFile | None = File(None), cover: UploadFile | None = File(None),
                    db: Session = Depends(get_db), me=Depends(admin_only)):
    rate(f"promo:{me.id}", 6, 600, "محاولات كثيرة")
    t = _t(db)
    L = limits(db)
    if not L["promo"]:
        raise HTTPException(403, "الفيديو الترويجي معطّل من مدير المنصة")
    if status not in ("published", "paused"):
        raise HTTPException(422, "حالة غير صالحة")
    old = db.query(PromoVideo).order_by(PromoVideo.id.desc()).first()
    has_file = file is not None and bool(file.filename)
    fields = dict(title=_text(title, 120), status=status, dur=clamp_int(dur, 0, 36000, 0))
    drop = []
    if has_file:
        cap = L["promo_mb"] * MB
        buf, n = bytearray(), 0
        while True:
            c = await file.read(1 * MB)
            if not c:
                break
            n += len(c)
            if n > cap:
                raise HTTPException(413, f"الفيديو أكبر من الحد المسموح ({L['promo_mb']}MB)")
            buf += c
        ext = sniff(bytes(buf[:4096]))
        claimed = (file.filename or "").rsplit(".", 1)[-1]
        if not video_kind_ok(ext, claimed):
            raise HTTPException(422, "الملف يجب أن يكون فيديو MP4 أو WEBM حقيقياً")
        if fields["dur"] > L["promo_sec"]:
            raise HTTPException(413, f"مدة الفيديو أطول من الحد المسموح ({L['promo_sec']} ثانية)")
        _check_quota(db, len(buf), (old.size or 0) if old else 0)
        name = f"promo_{t}_{secrets.token_hex(6)}.{ext}"
        storage.save(name, bytes(buf))
        fields.update(kind="upload", file=name, ext=ext, size=len(buf), url="", ref="")
        if old:
            drop += [old.file]
    elif url.strip():
        vl = video_link(url)
        if not vl:
            raise HTTPException(422, "الرابط يجب أن يكون لفيديو YouTube أو Vimeo")
        fields.update(kind=vl[0], ref=vl[1], url=url.strip()[:600], file="", ext="", size=0)
        if old:
            drop += [old.file]
    elif not old:
        raise HTTPException(422, "ارفع ملف فيديو أو ضع رابط YouTube/Vimeo")
    if cover is not None and cover.filename:
        data, ext = await _read_img(cover)
        _check_quota(db, len(data))
        cn = f"promo_{t}_{secrets.token_hex(6)}.{ext}"
        storage.save(cn, data)
        fields["cover"] = cn
        if old:
            drop.append(old.cover)
    p = old or PromoVideo()
    for k, v in fields.items():
        setattr(p, k, v)
    if not old:
        db.add(p)
    db.commit()
    _drop_files(*drop)
    log(db, "banner_set", "info", me, target=me.username, detail="تحديث الفيديو الترويجي", request=request)
    return {"ok": True}


@router.delete("/api/admin/promo")
def promo_del(request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    p = _promo(db)
    if not p:
        return {"ok": True}
    f, c = p.file, p.cover
    db.delete(p)
    db.commit()
    _drop_files(f, c)
    log(db, "banner_del", "info", me, target=me.username, detail="حذف الفيديو الترويجي", request=request)
    return {"ok": True}


# ───────── تفضيل قالب عرض المواد (لكل حساب، يُحفظ في الخادم)
class PrefIn(BaseModel):
    mat_tpl: str


@router.get("/api/account/prefs")
def prefs_get(db: Session = Depends(get_db), u=Depends(current)):
    r = db.query(UserPref).filter(UserPref.user_id == u.id).first()
    return {"mat_tpl": r.mat_tpl if r and r.mat_tpl in ("cards", "list") else "cards"}


@router.put("/api/account/prefs")
def prefs_put(b: PrefIn, db: Session = Depends(get_db), u=Depends(current)):
    if b.mat_tpl not in ("cards", "list"):
        raise HTTPException(422, "قالب غير معروف")
    rate(f"pref:{u.id}", 30, 600, "محاولات كثيرة")
    r = db.query(UserPref).filter(UserPref.user_id == u.id).first()
    if r:
        r.mat_tpl, r.updated_at = b.mat_tpl, datetime.utcnow()
    else:
        db.add(UserPref(user_id=u.id, mat_tpl=b.mat_tpl))
    db.commit()
    return {"ok": True, "mat_tpl": b.mat_tpl}
