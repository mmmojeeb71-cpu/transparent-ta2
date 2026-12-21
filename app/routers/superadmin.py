"""لوحة مدير النظام (أنت): المعيدون والدكاترة، إعدادات المنصة، الاشتراكات بلا إعلانات."""
from datetime import timedelta
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from .. import storage, backup as BK
from .. import cache
from .. import config as C
from ..mailer import provider
from ..bulk_students import BULK_KEYS
from ..core import get_db, log, lt, set_setting, setting, super_only
from ..database import engine, SessionLocal, Setting
import json
import re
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
            "mail": provider(), "storage": storage.status(),
            "version": C.VERSION, "warnings": C.warnings()}


@router.post("/storage/test")
def storage_test(request: Request, db: Session = Depends(get_db), me=S):
    """اختبار فعلي لكل مزوّدي التخزين الآن (كتابة ← قراءة ← حذف) وترحيل ما على القرص المحلي إلى النشط."""
    import threading
    st = storage.status(retest=True)
    threading.Thread(target=storage.migrate_local, daemon=True).start()
    log(db, "storage_test", "info", me, detail="النشط: " + st["active_label"], request=request)
    return st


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
             "multi_device": (db.get(Setting, f"t{u.id}:multi_device").value if db.get(Setting, f"t{u.id}:multi_device") else "0") == "1"}
            for u in query.order_by(User.id.desc()).limit(500)]


class StatusIn(BaseModel):
    status: str


class MultiIn(BaseModel):
    allow: bool


@router.put("/teachers/{uid}/multi-device")
def set_multi_device(uid: int, b: MultiIn, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u or u.role not in ("teacher", "admin"):
        raise HTTPException(404, "غير موجود")
    set_setting(db, "multi_device", "1" if b.allow else "0", owner=u.id)
    log(db, "teacher_multi_device", "warn", me, target=u.username, detail="سماح" if b.allow else "منع", request=request, owner=None)
    return {"ok": True, "allow": b.allow}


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
    """حذف حساب معيد/دكتور/عضو مؤسسة.
    - مالك مستأجر (معيد/دكتور/مالك مؤسسة): تُحذف كل بيانات مستأجره (طلاب، محاضرات، مواد، هيكل المؤسسة...) ثم حسابه.
    - عضو داخل مؤسسة (owner_id لمالك آخر): يُحذف حسابه وعضوياته وصلاحياته فقط، وتبقى بيانات المؤسسة."""
    from sqlalchemy import inspect as sa_inspect
    from ..database import Base, Institution, OrgGrant, OrgUnit, UserUnit
    u = db.get(User, uid)
    if not u or u.role != "teacher":
        raise HTTPException(404, "غير موجود أو لا يمكن حذفه (المعيد الأصل محمي)")
    uname = u.username                                         # قبل الحذف: بعده تفشل قراءة الكائن
    member = u.owner_id not in (None, uid)
    if member:
        for model in (UserUnit, OrgGrant):
            db.query(model).filter(model.user_id == uid).delete(synchronize_session=False)
        for model in (Attempt, Attendance, Comment, Grant):
            db.query(model).filter(model.user_id == uid).delete(synchronize_session=False)
    else:
        for m in db.query(Material).filter(Material.owner_id == uid, Material.kind == "file"):
            try:
                storage.delete(m.url)
            except Exception:                                  # noqa: BLE001  فشل حذف ملف لا يمنع حذف الحساب
                pass
        for mp in Base.registry.mappers:                       # كل جداول المستأجر (تشمل الدردشة والمؤسسة وغيرها) لا قائمة ناقصة
            cls = mp.class_
            if cls is User or "owner_id" not in sa_inspect(cls).columns:
                continue
            db.query(cls).filter(cls.owner_id == uid).delete(synchronize_session=False)
        inst_ids = [i.id for i in db.query(Institution).filter(Institution.admin_user_id == uid)]
        for iid in inst_ids:
            for model in (OrgUnit, UserUnit, OrgGrant):
                db.query(model).filter(model.institution_id == iid).delete(synchronize_session=False)
            db.query(User).filter(User.institution_id == iid, User.id != uid).delete(synchronize_session=False)
            db.query(Institution).filter(Institution.id == iid).delete(synchronize_session=False)
        db.query(User).filter(User.owner_id == uid, User.id != uid).delete(synchronize_session=False)   # طلابه
    db.query(User).filter(User.id == uid).delete(synchronize_session=False)                              # الحساب نفسه صراحةً
    db.commit()
    db.expire_all()
    if db.get(User, uid) is not None:                          # لا نقول «حُذف» إلا إن حُذف فعلاً
        raise HTTPException(500, "تعذّر حذف الحساب؛ لم يُحذف شيء. راجع سجل الأحداث")
    log(db, "teacher_delete", "high", me, target=uname, detail="حُذف حساب عضو مؤسسة" if member else "حُذفت كل بياناته", request=request, owner=None)
    return {"ok": True}


@router.get("/users")
def find_users(q: str = "", db: Session = Depends(get_db), _=S):
    if len(q.strip()) < 2:
        return []
    like = f"%{q.strip().lower()}%"
    rows = db.query(User).filter((User.username.ilike(like)) | (User.email.ilike(like)) | (User.name.ilike(like))).limit(30).all()
    return [{"id": u.id, "name": u.name, "username": u.username, "role": u.role, "email": u.email} for u in rows]


PLATFORM = ("reg_open", "max_students", "max_upload_mb", "tz_offset", "max_login_fails", "lockout_minutes", "block_shared_device", "theme_mode", "theme_default", "banner_max", "banner_secs", "banner_auto", "banner_anim", "promo_enabled", "promo_max_mb", "promo_max_sec", "storage_quota_mb", "idle_timeout_min", "telegram_enabled") + BULK_KEYS


@router.get("/platform")
def get_platform(db: Session = Depends(get_db), _=S):
    return {k: setting(db, k, None) for k in PLATFORM}


def _bulk_check(b: dict):
    """تحقق من إعدادات الإضافة الجماعية قبل حفظها."""
    def rng(k, lo, hi):
        if k in b:
            try:
                ok = lo <= int(b[k]) <= hi
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise HTTPException(422, f"قيمة غير صالحة: {k} ({lo}–{hi})")
    rng("bulk_max", 1, 2000); rng("bulk_ttl_min", 5, 1440); rng("bulk_link_min", 5, 1440); rng("bulk_pw_len", 8, 20); rng("bulk_daily_send", 1, 2000)
    for k in ("bulk_enabled", "bulk_force_change", "wa_enabled", "tg_enabled"):
        if k in b and str(b[k]) not in ("0", "1"):
            raise HTTPException(422, f"قيمة غير صالحة: {k}")
    sets = {"bulk_formats": {"pdf", "xlsx", "csv", "txt", "docx"}, "bulk_roles": {"admin", "teacher", "student"}, "bulk_modes": {"auto", "name", "prefix", "manual"}}
    for k, allowed in sets.items():
        if k in b and not (set(x.strip() for x in str(b[k]).split(",") if x.strip()) <= allowed and str(b[k]).strip()):
            raise HTTPException(422, f"قيمة غير صالحة: {k}")
    for k in ("wa_tpl_link", "wa_tpl_cred"):
        if k in b and not re.fullmatch(r"[a-z0-9_]{0,60}", str(b[k])):
            raise HTTPException(422, "اسم القالب: أحرف لاتينية صغيرة وأرقام و _ فقط")
    if "wa_lang" in b and not re.fullmatch(r"[a-z]{2}(_[A-Z]{2})?", str(b["wa_lang"])):
        raise HTTPException(422, "رمز لغة القالب غير صالح (مثال: ar أو en_US)")


@router.put("/platform")
def put_platform(b: dict, request: Request, db: Session = Depends(get_db), me=S):
    ch = []
    if b.get("theme_mode") not in (None, "both", "light", "dark") or b.get("theme_default") not in (None, "light", "dark"):
        raise HTTPException(422, "قيم المظهر غير صالحة")
    _bulk_check(b)
    for k, lo, hi in (("banner_max", 1, 20), ("banner_secs", 2, 30), ("promo_max_mb", 1, 500), ("promo_max_sec", 5, 600), ("storage_quota_mb", 10, 20000)):
        if k in b:
            try:
                ok = lo <= int(b[k]) <= hi
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise HTTPException(422, f"قيمة غير صالحة: {k} ({lo}–{hi})")
    if b.get("banner_anim") not in (None, "fade", "slide", "none"):
        raise HTTPException(422, "حركة البنر غير صالحة")
    for k in ("banner_auto", "promo_enabled", "telegram_enabled"):
        if k in b and str(b[k]) not in ("0", "1"):
            raise HTTPException(422, f"قيمة غير صالحة: {k}")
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


class BkConf(BaseModel):
    bk_enabled: bool | None = None
    bk_every: float | None = None
    bk_daily: int | None = None
    bk_weekly: int | None = None
    bk_monthly: int | None = None
    bk_uploads: bool | None = None
    bk_hour: int | None = None


@router.post("/backups/settings")
def backups_settings(b: BkConf, request: Request, db: Session = Depends(get_db), me=S):
    BK.save_conf(db, {k: v for k, v in b.model_dump().items() if v is not None})
    log(db, "platform_settings", "info", me, "backup", "تعديل جدولة النسخ الاحتياطي", request)
    return BK.conf(db)


class BkRestore(BaseModel):
    name: str
    password: str
    confirm: str
    uploads: bool = True


@router.post("/backups/restore")
def backups_restore(b: BkRestore, request: Request, db: Session = Depends(get_db), me=S):
    """استعادة كاملة للنظام من نسخة مسجّلة: تحقق ← نسخة أمان ← استبدال في معاملة واحدة."""
    from ..database import BackupLog
    from ..security import verify_pw
    from ..core import rate
    rate(f"sysrestore:{me.id}", 3, 3600, "محاولات استعادة كثيرة")
    if not verify_pw(b.password, me.pw_hash):
        raise HTTPException(403, "كلمة المرور غير صحيحة")
    if b.confirm.strip() != "استعادة كاملة":
        raise HTTPException(400, "اكتب «استعادة كاملة» للتأكيد")
    row = db.query(BackupLog).filter(BackupLog.name == b.name, BackupLog.ok == 1).first()
    if not row:
        raise HTTPException(404, "النسخة غير موجودة")
    log(db, "system_restore_start", "high", me, b.name, "بدء استعادة كاملة", request)
    res = BK.restore_full(b.name, b.uploads)
    try:
        with SessionLocal() as d2:                                    # قد تكون الجلسة الحالية قد أُبطلت بالاستعادة
            d2.add(Event(uid=__import__("uuid").uuid4().hex, severity="high", kind="system_restore", actor_id=me.id, actor_name=me.name or me.username,
                         target=b.name, detail=str(res.get("detail"))[:900], node=C.MODE))
            d2.commit()
    except Exception:                                                # noqa: BLE001
        pass
    if not res.get("ok"):
        raise HTTPException(500, res.get("detail", "فشلت الاستعادة"))
    return res


class BkForce(BaseModel):
    name: str = ""
    password: str
    confirm: str
    passphrase: str = ""
    uploads: bool = True
    skip_safety: bool = False
    wipe: bool = True


def _force_guard(me, password, confirm, request, db, what):
    from ..security import verify_pw
    from ..core import rate
    rate(f"sysrestore:{me.id}", 6, 3600, "محاولات استعادة كثيرة")
    if not verify_pw(password, me.pw_hash):
        raise HTTPException(403, "كلمة المرور غير صحيحة")
    if confirm.strip() != "استعادة كاملة":
        raise HTTPException(400, "اكتب «استعادة كاملة» للتأكيد")
    log(db, "system_restore_start", "high", me, what[:120], "بدء استعادة قسرية", request)


@router.post("/backups/restore/force")
def backups_restore_force(b: BkForce, request: Request, db: Session = Depends(get_db), me=S):
    """استعادة قسرية لنسخة مسجّلة (أو بالاسم من أي وجهة): تعمل في الخلفية؛ الواجهة تتابع التقدّم برمز المهمة."""
    name = (b.name or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "اسم النسخة غير صالح")
    _force_guard(me, b.password, b.confirm, request, db, name)
    r = BK.restore_force_start(name=name, passphrase=b.passphrase.strip() or None, uploads=b.uploads, skip_safety=b.skip_safety, wipe=b.wipe)
    if not r.get("ok"):
        raise HTTPException(409, r.get("detail", "تعذّر البدء"))
    return r


@router.post("/backups/restore/upload")
async def backups_restore_upload(request: Request, db: Session = Depends(get_db), me=S,
                                 file: UploadFile = File(...), password: str = Form(...), confirm: str = Form(...),
                                 passphrase: str = Form(""), uploads: str = Form("1"), skip_safety: str = Form("0"), wipe: str = Form("1")):
    """استعادة قسرية من ملف يرفعه المدير (أي اسم، أي صيغة مدعومة). يُكتب على القرص بالتدفق ثم يُحذف بعد الانتهاء."""
    _force_guard(me, password, confirm, request, db, "upload")
    BK.UPLOAD_TMP.mkdir(parents=True, exist_ok=True)
    dst = BK.UPLOAD_TMP / ("u_" + __import__("secrets").token_hex(8))
    n, cap = 0, 1024 * 1024 * 1024
    with open(dst, "wb") as o:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            n += len(chunk)
            if n > cap:
                o.close()
                dst.unlink(missing_ok=True)
                raise HTTPException(413, "الملف أكبر من 1 غيغابايت")
            o.write(chunk)
    if n == 0:
        dst.unlink(missing_ok=True)
        raise HTTPException(400, "الملف فارغ")
    r = BK.restore_force_start(upload=dst, passphrase=passphrase.strip() or None, uploads=uploads == "1", skip_safety=skip_safety == "1", wipe=wipe == "1")
    if not r.get("ok"):
        dst.unlink(missing_ok=True)
        raise HTTPException(409, r.get("detail", "تعذّر البدء"))
    return r


@router.get("/backups/restore/status")
def backups_restore_status(job: str = ""):
    """تقدّم الاستعادة. بلا تسجيل دخول عمداً: الاستعادة قد تستبدل جدول الحسابات فتُبطل جلسة المدير؛ الرمز عشوائي 128 بت
    ولا تُرجَع إلا أسماء جداول وأعداد."""
    return BK.job_public(job)


@router.get("/backups/download/{name}")
def backups_download(name: str, request: Request, db: Session = Depends(get_db), me=S):
    """تنزيل ملف نسخة (مشفّر) لحفظه خارج الخادم."""
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask
    import shutil
    from ..database import BackupLog
    if not db.query(BackupLog).filter(BackupLog.name == name, BackupLog.ok == 1).first():
        raise HTTPException(404, "غير موجودة")
    try:
        p = BK.fetch(name)
    except FileNotFoundError:
        raise HTTPException(404, "الملف غير موجود في أي وجهة")
    log(db, "backup_download", "high", me, name, "", request)
    return FileResponse(p, filename=name, media_type="application/octet-stream", background=BackgroundTask(shutil.rmtree, p.parent, True))


@router.get("/backups/policy")
def backups_policy(db: Session = Depends(get_db), _=S):
    from .. import tenant_backup as TB
    from ..database import Institution, TenantBackup
    ov = []
    for r in db.query(Setting).filter(Setting.key.like("bk_ov_%")).all():
        kind, ident = r.key[len("bk_ov_"):].split(":", 1)
        nm = ""
        if kind == "user":
            u = db.get(User, int(ident))
            nm = (u.name or u.username) if u else "؟"
        else:
            i = db.get(Institution, int(ident))
            nm = i.name if i else "؟"
        ov.append({"kind": kind, "id": int(ident), "name": nm, "policy": json.loads(r.value or "{}")})
    agg = db.query(TenantBackup.owner_id, func.count(TenantBackup.id), func.coalesce(func.sum(TenantBackup.size), 0)).filter(
        TenantBackup.status == "ok").group_by(TenantBackup.owner_id).order_by(func.sum(TenantBackup.size).desc()).limit(30).all()
    top = []
    for oid, n, sz in agg:
        u = db.get(User, oid)
        top.append({"owner": oid, "name": (u.name or u.username) if u else "؟", "count": n, "size": int(sz or 0)})
    return {"user": TB.policy(db, "user", None), "inst": TB.policy(db, "inst", None), "overrides": ov, "top": top, "defaults": TB.POL_DEF}


class PolIn(BaseModel):
    kind: str
    ident: int | None = None
    policy: dict | None = None


@router.post("/backups/policy")
def backups_policy_set(b: PolIn, request: Request, db: Session = Depends(get_db), me=S):
    """يضبط السياسة العامة (ident فارغ) أو استثناءً لمعيد/مؤسسة؛ policy=null يزيل الاستثناء."""
    from .. import tenant_backup as TB
    if b.kind not in ("user", "inst"):
        raise HTTPException(400, "نوع غير صحيح")
    if b.ident is None:
        TB._setj(db, f"bk_pol_{b.kind}", TB.clean_policy(b.policy or {}))
    else:
        if b.kind == "user" and not db.get(User, b.ident):
            raise HTTPException(404, "الحساب غير موجود")
        TB._setj(db, f"bk_ov_{b.kind}:{b.ident}", TB.clean_policy(b.policy) if b.policy else None)
    log(db, "platform_settings", "info", me, "backup_policy", f"{b.kind}:{b.ident}", request)
    return {"ok": True}


@router.get("/system")
def system(db: Session = Depends(get_db), _=S):
    """حالة البنية: قاعدة البيانات، الكاش، العامل، الاتصالات."""
    pool = getattr(engine.pool, "status", lambda: "")()
    from ..main import SLOW
    slow = sorted(([k, v[0], round(v[1] / v[0]), round(v[2])] for k, v in SLOW.items()), key=lambda x: -x[1] * x[2])[:15]
    return {"slow": slow, "db": engine.dialect.name, "pool": pool, "cache": cache.backend(), "worker": C.RUN_WORKER,
            "version": C.VERSION, "mode": C.MODE, "warnings": C.warnings()}
