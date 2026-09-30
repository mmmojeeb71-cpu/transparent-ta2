import csv, io, re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config as C
from ..core import ADMIN_ONLY, PERMS, SETTING_DEFS, all_settings, admin_only, audit, get_db, need, save_settings, user_perms
from ..database import Attempt, Attendance, Batch, PermissionGrant, User, now
from ..mailer import send_mail
from ..reports import att_stats
from ..security import gen_password, hash_pw
from .. import syncer

router = APIRouter()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ───────────────────────── الدفعات ─────────────────────────
class BatchIn(BaseModel):
    name: str
    note: str = ""


@router.get("/api/admin/batches")
def batches(db: Session = Depends(get_db), _=Depends(need("students.view", "batches.manage", "attendance.view", "reports.view", "materials.upload"))):
    cnt = {}
    for u in db.query(User).filter(User.role != "admin"):
        cnt[u.batch_id] = cnt.get(u.batch_id, 0) + 1
    return [{"id": b.id, "name": b.name, "note": b.note, "students": cnt.get(b.id, 0)} for b in db.query(Batch).order_by(Batch.name)]


@router.post("/api/admin/batches")
def add_batch(b: BatchIn, request: Request, db: Session = Depends(get_db), me=Depends(need("batches.manage"))):
    name = b.name.strip()
    if not name or db.query(Batch).filter_by(name=name).first():
        raise HTTPException(422, "اسم الدفعة فارغ أو مكرر")
    row = Batch(name=name, note=b.note.strip())
    db.add(row)
    db.commit()
    audit(db, "batch_changed", "info", me, target=name, detail="إنشاء دفعة", request=request)
    syncer.enqueue(db, "batch")
    return {"id": row.id}


@router.put("/api/admin/batches/{bid}")
def edit_batch(bid: int, b: BatchIn, request: Request, db: Session = Depends(get_db), me=Depends(need("batches.manage"))):
    row = db.get(Batch, bid)
    if not row:
        raise HTTPException(404, "غير موجودة")
    row.name, row.note = b.name.strip() or row.name, b.note.strip()
    db.commit()
    audit(db, "batch_changed", "info", me, target=row.name, detail="تعديل دفعة", request=request)
    return {"ok": True}


@router.delete("/api/admin/batches/{bid}")
def del_batch(bid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("batches.manage"))):
    row = db.get(Batch, bid)
    if row:
        db.query(User).filter_by(batch_id=bid).update({"batch_id": None})
        db.query(PermissionGrant).filter_by(target_type="batch", target_id=bid).delete()
        db.delete(row)
        db.commit()
        audit(db, "batch_changed", "warning", me, target=row.name, detail="حذف دفعة", request=request)
    return {"ok": True}


# ───────────────────────── الطلاب ─────────────────────────
@router.get("/api/admin/students")
def students(batch_id: int | None = None, db: Session = Depends(get_db), _=Depends(need("students.view", "students.manage", "attendance.view", "attendance.manage", "reports.view"))):
    ctx, stats = att_stats(db)
    bn = {b.id: b.name for b in db.query(Batch)}
    q = db.query(User).filter(User.role != "admin")
    if batch_id:
        q = q.filter(User.batch_id == batch_id)
    out = []
    for u in q.order_by(User.id):
        s = stats.get(u.id) or ctx.stat(u)
        out.append({"id": u.id, "username": u.username, "email": u.email, "name": u.name, "role": u.role, "batch_id": u.batch_id,
                    "batch": bn.get(u.batch_id, ""), "active": u.active != 0, "bound": bool(u.device_id), "pending": bool(u.temp_pw),
                    "present": s["present"] + s["late"], "total": s["total"], "pct": s["pct"],
                    "last_login": u.last_login.isoformat() if u.last_login else None, "last_ip": u.last_ip, "locked": bool(u.locked_until and u.locked_until > now())})
    return out


class EmailsIn(BaseModel):
    emails: list[str]
    batch_id: int | None = None
    role: str = "student"


@router.post("/api/admin/students")
def add_students(b: EmailsIn, request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    made, skipped = 0, []
    role = b.role if b.role in ("student", "delegate") else "student"
    for raw in b.emails:
        parts = [p.strip() for p in re.split(r"[,;\t]", raw) if p.strip()]
        email = next((p for p in parts if "@" in p), "").lower()
        name = next((p for p in parts if "@" not in p), "")
        if not EMAIL_RE.match(email) or db.query(User).filter_by(email=email).first():
            skipped.append(raw.strip())
            continue
        base = re.sub(r"[^a-z0-9._]", "", email.split("@")[0]) or "student"
        un, n = base, 1
        while db.query(User).filter_by(username=un).first():
            n += 1
            un = f"{base}{n}"
        pw = gen_password()
        db.add(User(username=un, email=email, name=name or base, role=role, pw_hash=hash_pw(pw), temp_pw=pw, batch_id=b.batch_id))
        db.flush()
        made += 1
    db.commit()
    audit(db, "student_added", "info", me, detail=f"أُضيف {made} وتُخطي {len(skipped)}", request=request)
    syncer.enqueue(db, "students")
    return {"created": made, "skipped": skipped}


class StudentEdit(BaseModel):
    name: str | None = None
    email: str | None = None
    batch_id: int | None = None
    clear_batch: bool = False
    role: str | None = None
    active: bool | None = None
    note: str | None = None


@router.put("/api/admin/students/{uid}")
def edit_student(uid: int, b: StudentEdit, request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    u = db.get(User, uid)
    if not u or u.role == "admin":
        raise HTTPException(404, "غير موجود")
    ch = []
    if b.name is not None:
        u.name = b.name.strip() or u.name
        ch.append("الاسم")
    if b.email is not None:
        if b.email and not EMAIL_RE.match(b.email):
            raise HTTPException(422, "إيميل غير صالح")
        u.email = b.email.strip().lower()
        ch.append("الإيميل")
    if b.clear_batch or b.batch_id is not None:
        u.batch_id = None if b.clear_batch else b.batch_id
        ch.append("الدفعة")
    if b.role in ("student", "delegate"):
        u.role = b.role
        ch.append(f"الدور ← {b.role}")
    if b.active is not None:
        u.active = 1 if b.active else 0
        if not b.active:
            u.token = ""
        ch.append("تفعيل" if b.active else "تعطيل")
    if b.note is not None:
        u.note = b.note[:300]
    db.commit()
    audit(db, "student_updated", "warning" if b.role or b.active is False else "info", me, target=u.username, detail="، ".join(ch), request=request)
    syncer.enqueue(db, "students")
    return {"ok": True}


@router.post("/api/admin/students/{uid}/reset-device")
def reset_device(uid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "غير موجود")
    u.device_id, u.token, u.failed_logins, u.locked_until = "", "", 0, None
    db.commit()
    audit(db, "device_reset", "warning", me, target=u.username, detail="إعادة ضبط الجهاز وفك القفل", request=request, notify=False)
    return {"ok": True}


@router.post("/api/admin/students/{uid}/reset-password")
def reset_password(uid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    u = db.get(User, uid)
    if not u or u.role == "admin":
        raise HTTPException(404, "غير موجود")
    pw = gen_password()
    u.pw_hash, u.temp_pw, u.token = hash_pw(pw), pw, ""
    db.commit()
    audit(db, "password_reset", "warning", me, target=u.username, request=request, notify=False)
    syncer.enqueue(db, "students")
    return {"ok": True, "password": pw}


@router.delete("/api/admin/students/{uid}")
def del_student(uid: int, request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    u = db.get(User, uid)
    if u and u.role != "admin":
        db.query(Attendance).filter_by(user_id=uid).delete()
        db.query(Attempt).filter_by(user_id=uid).delete()
        db.query(PermissionGrant).filter_by(target_type="user", target_id=uid).delete()
        db.delete(u)
        db.commit()
        audit(db, "student_deleted", "warning", me, target=u.username, detail="حذف الطالب وسجلّه", request=request)
    return {"ok": True}


@router.get("/api/admin/credentials.csv")
def credentials_csv(request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["username", "password", "email", "name"])
    for u in db.query(User).filter(User.role != "admin", User.temp_pw != ""):
        w.writerow([u.username, u.temp_pw, u.email, u.name])
    audit(db, "credentials_csv", "warning", me, request=request)
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8")


@router.post("/api/admin/send-credentials")
def send_credentials(request: Request, db: Session = Depends(get_db), me=Depends(need("students.manage"))):
    sent, failed = 0, []
    for u in db.query(User).filter(User.role != "admin", User.temp_pw != ""):
        html = f"""<div dir="rtl" style="font-family:Tahoma,Arial;line-height:1.9">
        <h2>مرحباً {u.name} 👋</h2><p>هذه بيانات دخولك إلى نظام <b>{C.SITE_NAME}</b>:</p>
        <p>اسم المستخدم: <b>{u.username}</b><br>كلمة السر: <b>{u.temp_pw}</b></p>
        {f'<p>الموقع (من أي مكان): <a href="{C.SITE_URL}">{C.SITE_URL}</a></p>' if C.SITE_URL else ''}
        <p>داخل المعمل: اتصل بشبكة <b>{C.HOTSPOT_SSID or 'شبكة المعمل'}</b> ثم افتح <b>{C.LOCAL_URL}</b></p>
        <p style="color:#a00">الحساب يُربط بأول جهاز تسجّل منه الدخول، فاستخدم هاتفك الشخصي دائماً. يمكنك تغيير كلمة السر بعد الدخول.</p></div>"""
        try:
            send_mail(u.email, f"بيانات دخولك إلى {C.SITE_NAME}", html)
            u.temp_pw = ""
            db.commit()
            sent += 1
        except Exception as e:                                   # noqa: BLE001
            failed.append({"email": u.email, "error": str(e)[:120]})
            if "غير مضبوطة" in str(e):
                break
    audit(db, "credentials_sent", "info", me, detail=f"أُرسل {sent} وفشل {len(failed)}", request=request)
    return {"sent": sent, "failed": failed}


# ───────────────────────── الصلاحيات ─────────────────────────
@router.get("/api/admin/permissions")
def perms_list(db: Session = Depends(get_db), _=Depends(admin_only)):
    bn = {b.id: b.name for b in db.query(Batch)}
    un = {u.id: (u.name or u.username) for u in db.query(User)}
    grants = []
    for g in db.query(PermissionGrant).order_by(PermissionGrant.id.desc()):
        tgt = {"user": un.get(g.target_id, "؟"), "batch": bn.get(g.target_id, "؟"), "role": {"student": "كل الطلاب", "delegate": "كل المناديب"}.get(g.target_role, g.target_role), "all": "الجميع"}[g.target_type]
        grants.append({"id": g.id, "target_type": g.target_type, "target_id": g.target_id, "target_role": g.target_role, "target": tgt,
                       "perm": g.perm, "perm_label": PERMS.get(g.perm, (g.perm,))[0], "active": bool(g.active), "note": g.note, "by": g.granted_by,
                       "expires_at": g.expires_at.isoformat() if g.expires_at else None, "created_at": g.created_at.isoformat()})
    return {"catalog": [{"key": k, "label": v[0], "group": v[1], "locked": k in ADMIN_ONLY} for k, v in PERMS.items()], "grants": grants}


class GrantIn(BaseModel):
    target_type: str                      # user | batch | role | all
    target_id: int | None = None
    target_role: str = ""
    perms: list[str]
    days: int = 0                         # 0 = بدون انتهاء
    note: str = ""


@router.post("/api/admin/permissions")
def grant(b: GrantIn, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    if b.target_type not in ("user", "batch", "role", "all"):
        raise HTTPException(422, "نوع الهدف غير صحيح")
    if b.target_type in ("user", "batch") and not b.target_id:
        raise HTTPException(422, "حدد الشخص أو الدفعة")
    if b.target_type == "role" and b.target_role not in ("student", "delegate"):
        raise HTTPException(422, "حدد الدور")
    if b.target_type == "user" and (not db.get(User, b.target_id) or db.get(User, b.target_id).role == "admin"):
        raise HTTPException(422, "مستخدم غير صالح")
    perms = [p for p in b.perms if p in PERMS and p not in ADMIN_ONLY]
    if not perms:
        raise HTTPException(422, "اختر صلاحية واحدة على الأقل")
    made = 0
    for p in perms:
        dup = db.query(PermissionGrant).filter_by(target_type=b.target_type, target_id=b.target_id if b.target_type in ("user", "batch") else None,
                                                 target_role=b.target_role if b.target_type == "role" else "", perm=p, active=1).first()
        if dup:
            continue
        db.add(PermissionGrant(target_type=b.target_type, target_id=b.target_id if b.target_type in ("user", "batch") else None,
                               target_role=b.target_role if b.target_type == "role" else "", perm=p, note=b.note[:300],
                               granted_by=me.name or me.username, expires_at=now() + timedelta(days=b.days) if b.days > 0 else None))
        made += 1
    db.commit()
    audit(db, "perm_granted", "warning", me, target=f"{b.target_type}:{b.target_id or b.target_role or 'all'}", detail="، ".join(perms), request=request, notify=False)
    return {"granted": made}


@router.delete("/api/admin/permissions/{gid}")
def revoke(gid: int, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    g = db.get(PermissionGrant, gid)
    if g:
        db.delete(g)
        db.commit()
        audit(db, "perm_revoked", "warning", me, target=f"{g.target_type}:{g.target_id or g.target_role or 'all'}", detail=g.perm, request=request, notify=False)
    return {"ok": True}


@router.get("/api/admin/permissions/effective/{uid}")
def effective(uid: int, db: Session = Depends(get_db), _=Depends(admin_only)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "غير موجود")
    return {"perms": [{"key": p, "label": PERMS[p][0]} for p in sorted(user_perms(db, u))]}


# ───────────────────────── الإعدادات ─────────────────────────
@router.get("/api/admin/settings")
def get_settings(db: Session = Depends(get_db), _=Depends(admin_only)):
    cur = all_settings(db)
    return [{"key": k, "value": cur[k], "type": d[1], "group": d[2], "label": d[3]} for k, d in SETTING_DEFS.items()]


@router.put("/api/admin/settings")
def put_settings(b: dict, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    changed = save_settings(db, b)
    if changed:
        audit(db, "settings_changed", "warning", me, detail="؛ ".join(changed)[:900], request=request, notify=False)
    return {"changed": len(changed)}
