import re, uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config as C
from ..core import S, audit, current, fmt_dt, get_db, need, user_perms
from ..database import Batch, Material, User

router = APIRouter()


def _yt(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([\w-]{11})", url)
    return f"https://www.youtube.com/embed/{m.group(1)}" if m else ""


def _path(m: Material) -> Path:
    return C.UPLOAD_DIR / Path(m.url).name


@router.get("/api/materials")
def materials(u: User = Depends(current), db: Session = Depends(get_db)):
    perms = user_perms(db, u)
    approver = "materials.approve" in perms
    bn = {b.id: b.name for b in db.query(Batch)}
    out = []
    for m in db.query(Material).order_by(Material.id.desc()):
        mine = m.uploaded_by == (u.name or u.username)
        if m.status == "pending" and not (approver or mine):
            continue
        if m.batch_id and m.batch_id != u.batch_id and not approver:
            continue
        can_dl = m.kind == "file" and "materials.download" in perms and (m.allow_download != 0 or approver) and m.status == "approved"
        out.append({"id": m.id, "title": m.title, "kind": m.kind, "description": m.description, "by": m.uploaded_by, "status": m.status,
                    "url": m.url if m.kind != "file" else "", "date": fmt_dt(m.created_at, "%Y-%m-%d"), "size_kb": round((m.size or 0) / 1024),
                    "batch": bn.get(m.batch_id, "الكل"), "batch_id": m.batch_id, "downloads": m.downloads or 0, "allow_download": m.allow_download != 0,
                    "filename": m.filename, "can_download": can_dl,
                    "can_delete": "materials.delete" in perms or (mine and m.status == "pending")})
    return out


@router.post("/api/admin/materials")
async def add_material(request: Request, title: str = Form(...), kind: str = Form(...), url: str = Form(""), description: str = Form(""),
                       batch_id: int = Form(0), allow_download: int = Form(1), file: UploadFile | None = File(None),
                       u: User = Depends(need("materials.upload")), db: Session = Depends(get_db)):
    perms = user_perms(db, u)
    size, stored, fname = 0, "", ""
    if kind == "file":
        if not file or not file.filename:
            raise HTTPException(422, "اختر ملفاً")
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        allowed = {x.strip().lower() for x in str(S(db, "allowed_ext")).split(",") if x.strip()}
        if ext not in allowed:
            audit(db, "upload_rejected", "warning", u, target=file.filename, detail=f"امتداد غير مسموح: {ext or 'بدون'}", request=request)
            raise HTTPException(422, f"نوع الملف غير مسموح (.{ext}). المسموح: {', '.join(sorted(allowed))}")
        data = await file.read()
        size, limit = len(data), S(db, "max_upload_mb") * 1024 * 1024
        if limit and size > limit:
            audit(db, "upload_rejected", "warning", u, target=file.filename, detail=f"الحجم {size // 1024 // 1024}MB يتجاوز الحد", request=request)
            raise HTTPException(413, f"الملف أكبر من الحد المسموح ({S(db, 'max_upload_mb')} ميغابايت)")
        fname = re.sub(r"[^\w.\- ]", "_", file.filename, flags=re.U)[:120]
        stored = f"{uuid.uuid4().hex[:12]}_{re.sub(r'[^A-Za-z0-9._-]', '_', file.filename)[-60:]}"
        (C.UPLOAD_DIR / stored).write_bytes(data)
        url = stored
    elif kind == "youtube":
        url = _yt(url)
        if not url:
            raise HTTPException(422, "رابط يوتيوب غير صالح")
    elif kind == "link":
        if not url.startswith("http"):
            raise HTTPException(422, "الرابط يجب أن يبدأ بـ http")
    else:
        raise HTTPException(422, "نوع غير صحيح")
    pending = bool(S(db, "need_approval")) and "materials.approve" not in perms
    m = Material(title=title.strip() or "مادة", kind=kind, url=url, description=description[:500], uploaded_by=u.name or u.username,
                 status="pending" if pending else "approved", allow_download=1 if allow_download else 0, batch_id=batch_id or None,
                 size=size, filename=fname)
    db.add(m)
    db.commit()
    audit(db, "material_pending" if pending else "material_added", "warning" if pending else "info", u, target=m.title,
          detail=f"{kind} — {size // 1024} KB", request=request, notify=True if pending else None, dedupe=f"matpend:{u.id}")
    return {"ok": True, "pending": pending}


@router.get("/api/materials/{mid}/download")
def download(mid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    m = db.get(Material, mid)
    perms = user_perms(db, u)
    if not m or m.kind != "file" or not _path(m).exists():
        raise HTTPException(404, "الملف غير موجود")
    approver = "materials.approve" in perms
    if m.status != "approved" and not approver and m.uploaded_by != (u.name or u.username):
        raise HTTPException(404, "الملف غير موجود")
    if "materials.download" not in perms or (m.allow_download == 0 and not approver) or (m.batch_id and m.batch_id != u.batch_id and not approver):
        audit(db, "perm_denied", "warning", u, target=m.title, detail="محاولة تنزيل ملف غير مسموح", request=request)
        raise HTTPException(403, "ليست لديك صلاحية تنزيل هذا الملف")
    m.downloads = (m.downloads or 0) + 1
    db.commit()
    audit(db, "material_download", "info", u, target=m.title, request=request)
    return FileResponse(_path(m), filename=m.filename or _path(m).name)


class MatOpts(BaseModel):
    title: str | None = None
    description: str | None = None
    allow_download: bool | None = None
    batch_id: int | None = None
    clear_batch: bool = False


@router.put("/api/admin/materials/{mid}")
def edit_material(mid: int, b: MatOpts, request: Request, u: User = Depends(need("materials.approve")), db: Session = Depends(get_db)):
    m = db.get(Material, mid)
    if not m:
        raise HTTPException(404, "غير موجودة")
    if b.title:
        m.title = b.title.strip()
    if b.description is not None:
        m.description = b.description[:500]
    if b.allow_download is not None:
        m.allow_download = 1 if b.allow_download else 0
    if b.clear_batch or b.batch_id is not None:
        m.batch_id = None if b.clear_batch else b.batch_id
    db.commit()
    audit(db, "material_updated", "info", u, target=m.title, request=request)
    return {"ok": True}


@router.post("/api/admin/materials/{mid}/{action}")
def review(mid: int, action: str, request: Request, u: User = Depends(need("materials.approve")), db: Session = Depends(get_db)):
    m = db.get(Material, mid)
    if not m or action not in ("approve", "reject"):
        raise HTTPException(404, "غير موجودة")
    if action == "approve":
        m.status = "approved"
        db.commit()
        audit(db, "material_approved", "info", u, target=m.title, detail=f"رفعها {m.uploaded_by}", request=request)
    else:
        if m.kind == "file":
            _path(m).unlink(missing_ok=True)
        db.delete(m)
        db.commit()
        audit(db, "material_rejected", "info", u, target=m.title, detail=f"رفعها {m.uploaded_by}", request=request)
    return {"ok": True}


@router.delete("/api/admin/materials/{mid}")
def del_material(mid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    m = db.get(Material, mid)
    if not m:
        return {"ok": True}
    perms = user_perms(db, u)
    own_pending = m.status == "pending" and m.uploaded_by == (u.name or u.username)
    if "materials.delete" not in perms and not own_pending:
        audit(db, "perm_denied", "warning", u, target="materials.delete", detail=m.title, request=request)
        raise HTTPException(403, "ليست لديك صلاحية حذف المواد")
    if m.kind == "file":
        _path(m).unlink(missing_ok=True)
    db.delete(m)
    db.commit()
    audit(db, "material_deleted", "warning", u, target=m.title, request=request, notify=False)
    return {"ok": True}
