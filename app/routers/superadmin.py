"""لوحة مدير النظام (أنت): المعيدون والدكاترة، الإعلانات، إعدادات المنصة، الاشتراكات بلا إعلانات."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from .. import ads as ADS
from .. import backup as BK
from .. import cache
from .. import config as C
from ..mailer import provider
from ..core import get_db, log, lt, set_setting, setting, super_only
from ..database import engine
from ..database import (Attempt, Attendance, Batch, Comment, Event, Grant, LabSession, Link, Material, Outbox, Quiz,
                        Subject, User, now)
from pathlib import Path

router = APIRouter(prefix="/api/super")
S = Depends(super_only)
OWNED = (Attempt, Attendance, Comment, Grant, Link, Material, Quiz, LabSession, Subject, Batch, Event)


@router.get("/overview")
def overview(db: Session = Depends(get_db), _=S):
    users = db.query(User.role, User.status, func.count(User.id)).group_by(User.role, User.status).all()
    n = lambda role, st=None: sum(c for r, s, c in users if r == role and (st is None or s == st))      # noqa: E731
    day = now() - timedelta(days=1)
    return {"teachers": n("teacher") + n("admin"), "teachers_active": n("teacher", "active") + n("admin", "active"),
            "teachers_pending": n("teacher", "pending"), "students": n("student"),
            "logins_24h": db.query(Event).filter(Event.kind == "login", Event.at > day).count(),
            "quizzes_24h": db.query(Event).filter(Event.kind == "quiz_submit", Event.at > day).count(),
            "high_24h": db.query(Event).filter(Event.severity == "high", Event.at > day).count(),
            "mail_pending": db.query(Outbox).filter(Outbox.sent_at == None, Outbox.tries < 8).count(),     # noqa: E711
            "mail_failed": db.query(Outbox).filter(Outbox.sent_at == None, Outbox.tries >= 8).count(),      # noqa: E711
            "ads_on": ADS.load(db)["enabled"], "mail": provider(),
            "version": C.VERSION, "warnings": C.warnings()}


@router.get("/teachers")
def teachers(status: str = "", q: str = "", db: Session = Depends(get_db), _=S):
    query = db.query(User).filter(User.role.in_(("teacher", "admin")))
    if status:
        query = query.filter(User.status == status)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.filter((User.username.ilike(like)) | (User.email.ilike(like)) | (User.name.ilike(like)))
    sc = dict(db.query(User.owner_id, func.count(User.id)).filter(User.role == "student").group_by(User.owner_id).all())
    qc = dict(db.query(Quiz.owner_id, func.count(Quiz.id)).group_by(Quiz.owner_id).all())
    return [{"id": u.id, "name": u.name, "username": u.username, "email": u.email, "kind": u.kind or ("المعيد الأصل" if u.role == "admin" else ""),
             "institution": u.institution, "status": u.status, "primary": u.role == "admin", "created": lt(u.created_at),
             "last_login": lt(u.last_login), "students": sc.get(u.id, 0), "quizzes": qc.get(u.id, 0),
             "ad_free": lt(u.ad_free_until, "%Y-%m-%d") if u.ad_free_until and u.ad_free_until > now() else ""}
            for u in query.order_by(User.id.desc()).limit(500)]


class StatusIn(BaseModel):
    status: str


@router.put("/teachers/{uid}/status")
def set_status(uid: int, b: StatusIn, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u or u.role not in ("teacher", "admin") or b.status not in ("active", "suspended"):
        raise HTTPException(404, "غير موجود")
    if u.role == "admin" and b.status == "suspended":
        raise HTTPException(422, "لا يمكن إيقاف المعيد الأصل")
    u.status = b.status
    if b.status == "suspended":
        u.token = ""
    u.verify_hash, u.verify_exp = "", None
    db.commit()
    log(db, "teacher_status", "warn", me, target=u.username, detail=b.status, request=request, owner=None)
    return {"ok": True}


@router.delete("/teachers/{uid}")
def delete_teacher(uid: int, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u or u.role != "teacher":
        raise HTTPException(404, "غير موجود أو لا يمكن حذفه (المعيد الأصل محمي)")
    for m in db.query(Material).filter(Material.owner_id == uid, Material.kind == "file"):
        (C.UPLOAD_DIR / Path(m.url).name).unlink(missing_ok=True)
    for model in OWNED:
        db.query(model).filter(model.owner_id == uid).delete(synchronize_session=False)
    db.query(User).filter(User.owner_id == uid).delete(synchronize_session=False)      # الطلاب وحساب المعيد نفسه
    db.commit()
    log(db, "teacher_delete", "high", me, target=u.username, detail="حُذفت كل بياناته", request=request, owner=None)
    return {"ok": True}


@router.get("/users")
def find_users(q: str = "", db: Session = Depends(get_db), _=S):
    if len(q.strip()) < 2:
        return []
    like = f"%{q.strip().lower()}%"
    rows = db.query(User).filter((User.username.ilike(like)) | (User.email.ilike(like)) | (User.name.ilike(like))).limit(30).all()
    return [{"id": u.id, "name": u.name, "username": u.username, "role": u.role, "email": u.email,
             "ad_free": lt(u.ad_free_until, "%Y-%m-%d") if u.ad_free_until and u.ad_free_until > now() else ""} for u in rows]


class AdFreeIn(BaseModel):
    days: int = 30          # 0 = إلغاء الاشتراك


@router.post("/users/{uid}/adfree")
def adfree(uid: int, b: AdFreeIn, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "غير موجود")
    if b.days <= 0:
        u.ad_free_until = None
    else:
        base = u.ad_free_until if u.ad_free_until and u.ad_free_until > now() else now()
        u.ad_free_until = base + timedelta(days=min(b.days, 3650))
    db.commit()
    log(db, "adfree_grant", "info", me, target=u.username, detail=f"{b.days} يوم", request=request, owner=None)
    return {"ok": True, "until": lt(u.ad_free_until, "%Y-%m-%d") if u.ad_free_until else ""}


@router.get("/ads")
def get_ads(db: Session = Depends(get_db), _=S):
    return {"config": ADS.load(db), "slots": {k: {"label": v[0], "page": v[1]} for k, v in ADS.SLOTS.items()},
            "moments": ADS.MOMENTS}


@router.put("/ads")
def put_ads(b: dict, request: Request, db: Session = Depends(get_db), me=S):
    cfg = ADS.save(db, b)
    log(db, "ads_change", "warn", me, detail="تحديث إعدادات الإعلانات", request=request, owner=None)
    return {"ok": True, "config": cfg}


PLATFORM = ("reg_open", "max_students", "max_upload_mb", "tz_offset", "max_login_fails", "lockout_minutes", "block_shared_device")


@router.get("/platform")
def get_platform(db: Session = Depends(get_db), _=S):
    return {k: setting(db, k, None) for k in PLATFORM}


@router.put("/platform")
def put_platform(b: dict, request: Request, db: Session = Depends(get_db), me=S):
    ch = []
    for k, v in b.items():
        if k in PLATFORM:
            set_setting(db, k, v, None)
            ch.append(k)
    log(db, "platform_settings", "warn", me, detail=", ".join(ch), request=request, owner=None)
    return {"ok": True}


@router.get("/events")
def events(limit: int = 100, severity: str = "", db: Session = Depends(get_db), _=S):
    q = db.query(Event).order_by(Event.id.desc())
    if severity:
        q = q.filter(Event.severity == severity)
    return [{"at": lt(e.at, "%Y-%m-%d %H:%M:%S"), "severity": e.severity, "actor": e.actor_name, "kind": e.kind, "target": e.target,
             "detail": e.detail, "ip": e.ip, "owner": e.owner_id} for e in q.limit(min(limit, 300))]


# ───────── النسخ الاحتياطي (مدير النظام فقط)
@router.get("/backups")
def backups(db: Session = Depends(get_db), _=S):
    return BK.status(db)


@router.post("/backups/run")
def backups_run(request: Request, db: Session = Depends(get_db), me=S):
    if BK._state["running"]:
        raise HTTPException(409, "نسخة قيد التنفيذ الآن")
    log(db, "platform_settings", "info", me, "backup", "تشغيل نسخة احتياطية يدوية", request)
    BK.run_async(manual=True)
    return {"ok": True}


@router.get("/system")
def system(db: Session = Depends(get_db), _=S):
    """حالة البنية: قاعدة البيانات، الكاش، العامل، الاتصالات."""
    pool = getattr(engine.pool, "status", lambda: "")()
    return {"db": engine.dialect.name, "pool": pool, "cache": cache.backend(), "worker": C.RUN_WORKER,
            "version": C.VERSION, "mode": C.MODE, "warnings": C.warnings()}
