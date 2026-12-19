import re, time, uuid
from urllib.parse import urlparse
from pathlib import Path
from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from .. import storage
from ..core import STAFF, current, get_db, has_perm, log, lt, need, rate, setting
from ..database import Batch, Comment, Link, Material, MaterialLike, Subject, User

router = APIRouter()
UP = Depends(need("materials.upload"))
BLOCKED_EXT = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".js", ".vbs", ".ps1", ".sh", ".html", ".htm", ".svg", ".php", ".jar", ".dll"}


def _all(db, u):
    return has_perm(db, u, "materials.upload")


_HTTP = re.compile(r"^https?://[^\s<>\"']{3,500}$", re.I)


def _yt_ok(url):
    return bool(_HTTP.match((url or "").strip())) and bool(re.search(r"(?:v=|youtu\.be/|embed/|shorts/)[\w-]{11}", url))


# ── المواد الدراسية (Subjects)
@router.get("/api/subjects")
def subjects(u: User = Depends(current), db: Session = Depends(get_db)):
    on = {x.id: (x.name or x.username) for x in db.query(User).filter(User.role.in_(STAFF))}
    bn = {b.id: b.name for b in db.query(Batch)}
    return [{"id": s.id, "name": s.name, "code": s.code, "owner": on.get(s.owner_id, ""), "batch_id": s.batch_id,
             "batch": bn.get(s.batch_id, "كل الدفعات"), "description": s.description}
            for s in db.query(Subject).order_by(Subject.name) if _all(db, u) or not s.batch_id or s.batch_id == u.batch_id]


class SubjectIn(BaseModel):
    name: str
    code: str = ""
    batch_id: int | None = None
    description: str = ""


@router.post("/api/subjects")
def add_subject(b: SubjectIn, request: Request, db: Session = Depends(get_db), me=UP):
    if not b.name.strip():
        raise HTTPException(422, "اسم المادة مطلوب")
    db.add(Subject(name=b.name.strip(), code=b.code.strip(), batch_id=b.batch_id or None,
                   description=b.description))
    db.commit()
    log(db, "subject_add", "info", me, target=b.name.strip()[:100], request=request)
    return {"ok": True}


@router.delete("/api/subjects/{sid}")
def del_subject(sid: int, request: Request, db: Session = Depends(get_db), me=UP):
    s = db.get(Subject, sid)
    if s:
        nm = s.name
        db.query(Material).filter_by(subject_id=sid).update({"subject_id": None})
        db.delete(s)
        db.commit()
        log(db, "subject_delete", "warn", me, target=nm[:100], request=request)
    return {"ok": True}


# ── المواد والملفات
def can_download(db, u, m):
    if m.kind != "file":
        return False
    return u.role in STAFF or m.uploader_id == u.id or (bool(m.downloadable) and has_perm(db, u, "materials.download"))


def reorder_seq(all_ids: list, ids: list) -> list:
    """يضع ids بترتيبها الجديد في نفس المواضع التي كانت تشغلها داخل all_ids، وتبقى بقية العناصر في أماكنها."""
    pos = {x: i for i, x in enumerate(all_ids)}
    slots = sorted(pos[i] for i in ids)
    seq = list(all_ids)
    for slot, mid in zip(slots, ids):
        seq[slot] = mid
    return seq


def _ordered(db):
    """الترتيب اليدوي أولاً (sort_order > 0 تصاعدياً)، وما بلا ترتيب (0) يأتي قبله الأحدث أولاً كما كان."""
    from sqlalchemy import func
    return db.query(Material).order_by(func.coalesce(Material.sort_order, 0).asc(), Material.id.desc()).all()


@router.post("/api/materials/order")
def order_materials(request: Request, body: dict, db: Session = Depends(get_db), me=UP):
    """إعادة ترتيب المواد: body = {ids: [..]} بالترتيب الجديد المطلوب لهذه المواد. تُوضع في نفس المواضع التي كانت تشغلها
    (فتبقى المواد غير المذكورة في أماكنها)، ثم يُعاد ترقيم القائمة كلها 1..n."""
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > 5000 or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise HTTPException(422, "قائمة غير صالحة")
    ids = list(dict.fromkeys(ids))
    allm = _ordered(db)
    pos = {m.id: i for i, m in enumerate(allm)}
    if any(i not in pos for i in ids):
        raise HTTPException(404, "مادة غير موجودة")
    byid = {m.id: m for m in allm}
    if me.role not in STAFF and any(byid[i].uploader_id != me.id for i in ids):
        raise HTTPException(403, "يمكنك ترتيب موادك أنت فقط")
    seq = reorder_seq([m.id for m in allm], ids)
    for n, mid in enumerate(seq, 1):
        if byid[mid].sort_order != n:
            byid[mid].sort_order = n
    db.commit()
    log(db, "material_reorder", "info", me, target=f"{len(ids)} مادة", request=request)
    return {"ok": True}


@router.get("/api/materials")
def materials(subject_id: int = 0, u: User = Depends(current), db: Session = Depends(get_db)):
    subs = {s.id: s for s in db.query(Subject)}
    up = {x.id: (x.name or x.username) for x in db.query(User)}
    cc = {}
    for c in db.query(Comment):
        cc[c.material_id] = cc.get(c.material_id, 0) + 1
    lk, mine_lk = {}, set()
    for l in db.query(MaterialLike):
        lk[l.material_id] = lk.get(l.material_id, 0) + 1
        if l.user_id == u.id:
            mine_lk.add(l.material_id)
    likes_on = setting(db, "likes_enabled") == "1"
    out = []
    for m in _ordered(db):
        s = subs.get(m.subject_id)
        if subject_id and m.subject_id != subject_id:
            continue
        if s and s.batch_id and s.batch_id != u.batch_id and not _all(db, u):
            continue
        out.append({"id": m.id, "title": m.title, "kind": m.kind, "url": m.url if m.kind != "file" else "",
                    "subject_id": m.subject_id, "subject": s.name if s else "", "size": m.size,
                    "filename": (m.filename or "") if m.kind == "file" else "",
                    "can_download": can_download(db, u, m), "downloads": m.downloads, "uploader": up.get(m.uploader_id, ""),
                    "comments": cc.get(m.id, 0), "date": lt(m.created_at, "%Y-%m-%d"),
                    "mine": m.uploader_id == u.id or u.role in STAFF,
                    "ext": _ext(m), "domain": _domain(m), "yt": _ytid(m), "likes_on": likes_on,
                    "likes": lk.get(m.id, 0) if likes_on else 0, "liked": m.id in mine_lk})
    return out


def _ext(m):
    if m.kind != "file":
        return ""
    e = Path(m.filename or "").suffix.lower().lstrip(".")
    return e[:6].upper()


def _domain(m):
    if m.kind != "link":
        return ""
    try:
        return (urlparse(m.url).hostname or "").replace("www.", "")[:80]
    except ValueError:
        return ""


def _ytid(m):
    if m.kind != "youtube":
        return ""
    x = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([\w-]{11})", m.url or "")
    return x.group(1) if x else ""


def _visible(db, u, mid):
    """المادة مرئية للمستخدم؟ (نفس قاعدة /api/materials: دفعة المادة أو صلاحية الرفع)"""
    m = db.get(Material, mid)
    if not m:
        raise HTTPException(404, "غير موجود")
    s = db.get(Subject, m.subject_id) if m.subject_id else None
    if s and s.batch_id and s.batch_id != u.batch_id and not _all(db, u):
        raise HTTPException(404, "غير موجود")
    return m


_EV = {}


class EvIn(BaseModel):
    ev: str


@router.post("/api/materials/{mid}/event")
def material_event(mid: int, b: EvIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    """يسجّل نقر رابط خارجي أو فتح فيديو فقط (لا ندّعي معرفة ما بعد المغادرة). النطاق فقط دون الرابط الكامل. تُهمل التكرارات خلال 30 ثانية."""
    if b.ev not in ("link_click", "video_open"):
        raise HTTPException(422, "حدث غير معروف")
    rate(f"mev:{u.id}", 60, 60)
    m = _visible(db, u, mid)
    if (b.ev == "link_click") != (m.kind == "link") and not (b.ev == "video_open" and m.kind == "youtube"):
        raise HTTPException(422, "حدث لا يناسب نوع المادة")
    k, t = (u.id, mid, b.ev), time.time()
    if t - _EV.get(k, 0) < 30:
        return {"ok": True, "dup": True}
    _EV[k] = t
    if len(_EV) > 5000:
        _EV.clear()
    log(db, b.ev, "info", u, target=m.title, detail=_domain(m) or "youtube", request=request)
    return {"ok": True}


@router.post("/api/materials/{mid}/like")
def material_like(mid: int, u: User = Depends(current), db: Session = Depends(get_db)):
    if setting(db, "likes_enabled") != "1":
        raise HTTPException(403, "الإعجابات متوقفة حالياً")
    rate(f"mlk:{u.id}", 40, 60, "عمليات كثيرة، انتظر قليلاً")
    _visible(db, u, mid)
    ex = db.query(MaterialLike).filter_by(user_id=u.id, material_id=mid).first()
    if ex:
        db.delete(ex)
        liked = False
    else:
        db.add(MaterialLike(user_id=u.id, material_id=mid))
        liked = True
    try:
        db.commit()
    except Exception:                                          # سباق نقرتين: القيد الفريد يمنع التكرار
        db.rollback()
        liked = bool(db.query(MaterialLike).filter_by(user_id=u.id, material_id=mid).first())
    n = db.query(MaterialLike).filter_by(material_id=mid).count()
    return {"ok": True, "liked": liked, "likes": n}


def _announce_material(db, m, me):
    """إشعار تلقائي لكل طلاب المعيد (داخل المنصة + جوال) عند رفع ملف أو رابط؛ فشله لا يُفشل الرفع."""
    try:
        from ..notify import notify_many
        from ..push import push_users
        s = db.get(Subject, m.subject_id) if m.subject_id else None
        q = db.query(User.id).filter(User.role == "student", User.status == "active", User.id != me.id)
        if s and s.batch_id:
            q = q.filter(User.batch_id == s.batch_id)
        ids = [r[0] for r in q.all()]
        title = ("ملف جديد: " if m.kind == "file" else "رابط جديد: ") + m.title[:100]
        body = (s.name if s else "المواد التعليمية")[:100]
        sent = notify_many(db, getattr(db, "tenant", None), ids, title, body, "material", "/student#mat", dedupe=f"mat-{m.id}")
        db.commit()
        push_users(sent, title, body, "/student#mat", tag=f"mat-{m.id}")
    except Exception:                                        # noqa: BLE001
        db.rollback()


@router.post("/api/materials")
async def add_material(request: Request, title: str = Form(...), kind: str = Form(...), url: str = Form(""),
                       subject_id: int = Form(0), downloadable: int = Form(1),
                       file: UploadFile | None = File(None), db: Session = Depends(get_db), me=UP):
    rate(f"upl:{me.id}", 30, 600, "رفع كثير في وقت قصير")
    m = Material(title=title.strip(), kind=kind, subject_id=subject_id or None, downloadable=downloadable, uploader_id=me.id)
    if kind == "file":
        if not file or not file.filename:
            raise HTTPException(422, "اختر ملفاً")
        if Path(file.filename).suffix.lower() in BLOCKED_EXT:
            raise HTTPException(422, "هذا النوع من الملفات غير مسموح (ملفات تنفيذية أو صفحات ويب)")
        max_mb = int(setting(db, "max_upload_mb") or 25)
        data = await file.read(max_mb * 1024 * 1024 + 1)
        if len(data) > max_mb * 1024 * 1024:
            raise HTTPException(413, f"الحد الأقصى {max_mb} ميجابايت")
        from ..filetype import fix_name
        fname = fix_name(Path(file.filename).name, data)       # تعرّف تلقائي على النوع الحقيقي وتصحيح الامتداد
        if Path(fname).suffix.lower() in BLOCKED_EXT:
            raise HTTPException(422, "هذا النوع من الملفات غير مسموح (ملفات تنفيذية أو صفحات ويب)")
        name = f"{uuid.uuid4().hex[:12]}_{re.sub(r'[^A-Za-z0-9._-]', '_', fname)}"
        try:
            await run_in_threadpool(storage.save, name, data)
        except Exception as e:                               # noqa: BLE001
            raise HTTPException(502, "تعذّر حفظ الملف في مزوّد التخزين: " + str(e)[:160])
        m.url, m.filename, m.size = name, fname[:200], len(data)
    elif kind == "youtube":
        if not _yt_ok(url):
            raise HTTPException(422, "رابط يوتيوب غير صالح")
        m.url = url.strip()
    elif kind == "link" and _HTTP.match(url.strip()):
        m.url = url.strip()
    else:
        raise HTTPException(422, "نوع أو رابط غير صالح")
    db.add(m)
    db.commit()
    log(db, "material_add", "info", me, target=m.title, detail=kind, request=request)
    _announce_material(db, m, me)
    return {"ok": True}


@router.delete("/api/materials/{mid}")
def del_material(mid: int, request: Request, db: Session = Depends(get_db), me: User = Depends(current)):
    m = db.get(Material, mid)
    if not m:
        return {"ok": True}
    if not (me.role in STAFF or (m.uploader_id == me.id and has_perm(db, me, "materials.upload"))):
        raise HTTPException(403, "لا تملك صلاحية الحذف")
    if m.kind == "file":
        storage.delete(m.url)
    db.query(Comment).filter_by(material_id=mid).delete()
    log(db, "material_delete", "warn", me, target=m.title, request=request)
    db.delete(m)
    db.commit()
    return {"ok": True}


@router.get("/api/files/{mid}")
def download(mid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    m = db.get(Material, mid)
    if not m or m.kind != "file":
        raise HTTPException(404, "غير موجود")
    if not can_download(db, u, m):
        log(db, "permission_denied", "warn", u, target="materials.download", detail=m.title, request=request)
        raise HTTPException(403, "التنزيل غير مسموح لك. اطلب الصلاحية من المعيد.")
    if not storage.exists(m.url):
        raise HTTPException(404, "الملف غير موجود على الخادم (قد يكون حُذف عند إعادة تشغيل الاستضافة)")
    m.downloads += 1
    db.commit()
    log(db, "material_download", "info", u, target=m.title, request=request)
    from ..filetype import fix_name, mime_of
    fn = m.filename or m.url
    head = storage.read(m.url)                                 # يصحّح أيضاً الملفات المرفوعة سابقاً بلا امتداد/بامتداد خاطئ
    if head is not None:
        fn2 = fix_name(m.filename or (m.title or "file"), head)
        if fn2 != fn:
            fn = fn2
            m.filename = fn2[:200]
            db.commit()
    return storage.response(m.url, fn, mime_of(fn))


# ── التعليقات
class TextIn(BaseModel):
    text: str


@router.get("/api/materials/{mid}/comments")
def comments(mid: int, u: User = Depends(current), db: Session = Depends(get_db)):
    un = {x.id: (x.name or x.username) for x in db.query(User)}
    mod = has_perm(db, u, "comments.moderate")
    return [{"id": c.id, "user": un.get(c.user_id, "—"), "text": c.text, "date": lt(c.created_at),
             "can_delete": mod or c.user_id == u.id}
            for c in db.query(Comment).filter_by(material_id=mid).order_by(Comment.id)]


@router.post("/api/materials/{mid}/comments")
def add_comment(mid: int, b: TextIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"cmt:{u.id}", 12, 60, "تعليقات كثيرة، انتظر قليلاً")
    if setting(db, "comments_enabled") != "1":
        raise HTTPException(403, "التعليقات معطّلة حالياً")
    t = b.text.strip()
    if not t or len(t) > 1000 or not db.get(Material, mid):
        raise HTTPException(422, "تعليق غير صالح")
    db.add(Comment(material_id=mid, user_id=u.id, text=t))
    db.commit()
    log(db, "comment_add", "info", u, target=mid, detail=t[:80], request=request)
    return {"ok": True}


@router.delete("/api/comments/{cid}")
def del_comment(cid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    c = db.get(Comment, cid)
    if c and (c.user_id == u.id or has_perm(db, u, "comments.moderate")):
        log(db, "comment_delete", "info", u, target=cid, detail=c.text[:80], request=request)
        db.delete(c)
        db.commit()
    return {"ok": True}


# ── روابط التواصل (Discord / Telegram ...)
@router.get("/api/links")
def links(u: User = Depends(current), db: Session = Depends(get_db)):
    sn = {s.id: s.name for s in db.query(Subject)}
    bn = {b.id: b.name for b in db.query(Batch)}
    return [{"id": l.id, "platform": l.platform, "title": l.title, "url": l.url, "subject": sn.get(l.subject_id, ""),
             "batch": bn.get(l.batch_id, "")} for l in db.query(Link).order_by(Link.id.desc())
            if _all(db, u) or not l.batch_id or l.batch_id == u.batch_id]


class LinkIn(BaseModel):
    platform: str = "other"
    title: str
    url: str
    subject_id: int | None = None
    batch_id: int | None = None


@router.post("/api/links")
def add_link(b: LinkIn, request: Request, db: Session = Depends(get_db), me=UP):
    if not _HTTP.match(b.url.strip()) or not b.title.strip():
        raise HTTPException(422, "العنوان والرابط (يبدأ بـ http) مطلوبان")
    db.add(Link(platform=b.platform, title=b.title.strip(), url=b.url.strip(),
                subject_id=b.subject_id or None, batch_id=b.batch_id or None))
    db.commit()
    log(db, "link_add", "info", me, target=b.title.strip()[:100], detail=b.url.strip()[:300], request=request)
    return {"ok": True}


@router.delete("/api/links/{lid}")
def del_link(lid: int, request: Request, db: Session = Depends(get_db), me=UP):
    n = db.query(Link).filter_by(id=lid).delete()
    db.commit()
    if n:
        log(db, "link_delete", "warn", me, target=f"رابط {lid}", request=request)
    return {"ok": True}
