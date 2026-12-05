"""هوية المؤسسة: شعار وبنر وألوان وبيانات الترويسة التي تُطبع مع التقارير.
الصور تُقبل بتوقيع الملف الحقيقي (png/jpg/webp فقط — لا SVG لمنع الشيفرات)، وتُخزَّن بمفاتيح عشوائية.
الشعار والبنر عامان (يظهران لكل من يرى المؤسسة)، ولا يعدّلهما إلا المالك أو المدير."""
from __future__ import annotations

import json
import re
import secrets

from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import storage
from .core import get_db, log, rate
from .database import Institution, User
from .org import org_user, _inst

router = APIRouter()
SIGS = {"png": (b"\x89PNG\r\n\x1a\n", "image/png"), "jpg": (b"\xff\xd8\xff", "image/jpeg")}
LIMIT = {"logo": 1_000_000, "banner": 2_500_000}          # افتراضي؛ الحدّ الفعلي من إعدادات المنصة (brand_*_kb)


def limit(db, kind: str) -> int:
    """أقصى حجم للصورة بالبايت، يحدده مدير المنصة من «سياسة وثائق التسجيل»."""
    from .institutions import pol
    try:
        return max(50, min(int(pol(db, f"brand_{kind}_kb")), 10240)) * 1024
    except (TypeError, ValueError):
        return LIMIT[kind]

DEF = {"color": "", "tagline": "", "phone": "", "email": "", "print_footer": "", "show_banner": 1, "show_logo": 1}
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def sniff(data: bytes):
    for _, (sig, mime) in SIGS.items():
        if data.startswith(sig):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def get_brand(i: Institution) -> dict:
    try:
        b = {**DEF, **json.loads(i.brand or "{}")}
    except ValueError:
        b = dict(DEF)
    v = lambda k: (getattr(i, k) or "")[:6]                                   # noqa: E731
    b["logo"] = f"/api/brand/{i.id}/logo?v={v('logo_key')}" if i.logo_key else ""
    b["banner"] = f"/api/brand/{i.id}/banner?v={v('banner_key')}" if i.banner_key else ""
    b["name"] = i.display_name or i.name
    b["full_name"] = i.name
    b["city"], b["country"], b["address"], b["website"] = i.city, i.country, i.address, i.website
    b["lat"], b["lng"] = i.lat, i.lng
    return b


@router.get("/api/brand/{iid}/{kind}")
def brand_file(iid: int, kind: str, db: Session = Depends(get_db)):
    if kind not in LIMIT:
        raise HTTPException(404, "غير موجود")
    i = db.get(Institution, iid)
    key = (i.logo_key if kind == "logo" else i.banner_key) if i else ""
    data = storage.read(key) if key else None
    if not data or not sniff(data):
        raise HTTPException(404, "غير موجود")
    return Response(data, media_type=sniff(data), headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"})


def _admin(u: User):
    if u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "تعديل الهوية للمالك أو المدير فقط")


@router.get("/api/org/branding")
def branding(u: User = Depends(org_user), db: Session = Depends(get_db)):
    b = get_brand(_inst(db, u))
    b["limits"] = {"logo_kb": limit(db, "logo") // 1024, "banner_kb": limit(db, "banner") // 1024}
    return b


@router.post("/api/org/branding/{kind}")
async def upload(kind: str, request: Request, file: UploadFile = File(...), u: User = Depends(org_user), db: Session = Depends(get_db)):
    _admin(u)
    if kind not in LIMIT:
        raise HTTPException(404, "غير موجود")
    rate(f"brand:{u.id}", 20, 3600, "رفع كثير — حاول لاحقاً")
    cap = limit(db, kind)
    data = await file.read(cap + 1)
    if len(data) > cap:
        raise HTTPException(413, f"حجم الصورة أكبر من المسموح ({cap // 1024} KB لـ{'الشعار' if kind == 'logo' else 'البنر'}). صغّر الصورة أو اضغطها ثم أعد الرفع")
    if not sniff(data):
        raise HTTPException(422, "الصيغ المسموحة: PNG أو JPG أو WEBP")
    i = _inst(db, u)
    old = i.logo_key if kind == "logo" else i.banner_key
    key = f"brand-{kind}-{secrets.token_hex(12)}"
    try:
        await run_in_threadpool(storage.save, key, data)
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(502, "تعذّر حفظ الصورة في مزوّد التخزين: " + str(e)[:160])
    if kind == "logo":
        i.logo_key = key
    else:
        i.banner_key = key
    db.commit()
    if old:
        await run_in_threadpool(storage.delete, old)
    log(db, "inst_brand", "info", u, kind, "رفع " + ("الشعار" if kind == "logo" else "البنر"), request)
    return get_brand(i)


@router.delete("/api/org/branding/{kind}")
def remove(kind: str, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _admin(u)
    if kind not in LIMIT:
        raise HTTPException(404, "غير موجود")
    i = _inst(db, u)
    old = i.logo_key if kind == "logo" else i.banner_key
    if kind == "logo":
        i.logo_key = ""
    else:
        i.banner_key = ""
    db.commit()
    if old:
        storage.delete(old)
    return get_brand(i)


class BrandIn(BaseModel):
    color: str = Field(default="", max_length=7)
    tagline: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=120)
    print_footer: str = Field(default="", max_length=200)
    show_banner: bool = True
    show_logo: bool = True
    display_name: str = Field(default="", max_length=120)
    website: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=250)
    lat: float | None = None
    lng: float | None = None


@router.put("/api/org/branding")
def save(b: BrandIn, request: Request, u: User = Depends(org_user), db: Session = Depends(get_db)):
    _admin(u)
    if b.color and not COLOR.match(b.color):
        raise HTTPException(422, "اللون يجب أن يكون بصيغة #RRGGBB")
    i = _inst(db, u)
    i.brand = json.dumps({"color": b.color, "tagline": b.tagline.strip(), "phone": b.phone.strip(), "email": b.email.strip(),
                          "print_footer": b.print_footer.strip(), "show_banner": int(b.show_banner), "show_logo": int(b.show_logo)}, ensure_ascii=False)
    if b.display_name.strip():
        i.display_name = b.display_name.strip()
    i.website, i.address = b.website.strip(), b.address.strip()
    if b.lat is not None and b.lng is not None and -90 <= b.lat <= 90 and -180 <= b.lng <= 180:
        i.lat, i.lng = round(b.lat, 6), round(b.lng, 6)
    db.commit()
    log(db, "inst_brand", "info", u, "settings", "تعديل هوية المؤسسة", request)
    return get_brand(i)
