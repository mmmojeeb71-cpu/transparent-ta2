import csv, io, re
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import (PERMS, STAFF, admin_only, csv_safe, current, enqueue, get_db, log, lt, need, setting, username_taken)
from ..emailtpl import render
from ..database import Attempt, Attendance, Batch, Comment, Grant, User, UserSeen, now
from ..activity import activity
from ..security import gen_password, hash_pw

router = APIRouter()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
S = Depends(need("students.manage"))


# ── الدفعات
@router.get("/api/batches")
def batches(db: Session = Depends(get_db), _=Depends(current)):
    return [{"id": b.id, "name": b.name} for b in db.query(Batch).order_by(Batch.name)]


class NameIn(BaseModel):
    name: str


@router.post("/api/admin/batches")
def add_batch(b: NameIn, request: Request, db: Session = Depends(get_db), me=S):
    n = b.name.strip()
    if not n or db.query(Batch).filter_by(name=n).first():
        raise HTTPException(422, "اسم الدفعة فارغ أو مكرر")
    db.add(Batch(name=n))
    db.commit()
    log(db, "batch_add", "info", me, target=n[:100], request=request)
    return {"ok": True}


@router.delete("/api/admin/batches/{bid}")
def del_batch(bid: int, request: Request, db: Session = Depends(get_db), me=S):
    b = db.get(Batch, bid)
    nm = b.name if b else ""
    nu = db.query(User).filter_by(batch_id=bid).update({"batch_id": None})
    db.query(Batch).filter_by(id=bid).delete()
    db.commit()
    if b:
        log(db, "batch_delete", "warn", me, target=nm[:100], detail=f"أُزيلت الدفعة عن {nu} طالب", request=request)
    return {"ok": True}


# ── الطلاب
@router.get("/api/admin/students")
def students(batch_id: int = 0, status: str = "", q: str = "", act: str = "", db: Session = Depends(get_db), _=S):
    query = db.query(User).filter_by(role="student")
    if batch_id:
        query = query.filter(User.batch_id == batch_id)
    if status:
        query = query.filter(User.status == status)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.filter((User.username.ilike(like)) | (User.email.ilike(like)) | (User.name.ilike(like)))
    bn = {b.id: b.name for b in db.query(Batch)}
    cnt = {}
    for a in db.query(Attendance).filter(Attendance.status.in_(["present", "late"])):
        cnt[a.user_id] = cnt.get(a.user_id, 0) + 1
    seen = {r.user_id: r.at for r in db.query(UserSeen).all()}
    try:
        days = max(1, min(365, int(setting(db, "inactive_days") or 14)))
    except ValueError:
        days = 14
    t = now(); out = []
    for u in query.order_by(User.id):
        ls = max([x for x in (seen.get(u.id), u.last_login) if x], default=None)        # آخر ظهور = الأحدث بين النشاط وآخر دخول
        a = activity(u.status, ls, days, t)
        if act and a != act:
            continue
        out.append({"id": u.id, "username": u.username, "email": u.email, "name": u.name, "batch_id": u.batch_id,
                    "batch": bn.get(u.batch_id, ""), "status": u.status, "bound": bool(u.device_id), "pending": bool(u.temp_pw),
                    "last_login": lt(u.last_login), "last_ip": u.last_ip, "present": cnt.get(u.id, 0),
                    "last_seen": lt(ls), "activity": a, "online": bool(ls and (t - ls).total_seconds() < 300), "inactive_days": days})
    return out



class EmailsIn(BaseModel):
    emails: list[str]
    batch_id: int | None = None


@router.post("/api/admin/students")
def add_students(b: EmailsIn, request: Request, db: Session = Depends(get_db), me=S):
    """إضافة طلاب بالبريد. البريد يتكرر بحرية بين المعيدين/الدكاترة/المؤسسات المختلفين (الفريد هو اسم المستخدم فقط)؛
    وإن كان الطالب موجوداً أصلاً عند هذا المعيد فلا يُكرَّر بل يُخبَر باسم مستخدمه. كل صف يحصل على نتيجة واضحة."""
    made, skipped, existing, renamed = 0, [], [], []
    from ..billing import check_limit
    wanted = len([x for x in b.emails if x.strip()])
    if wanted > 2000:
        raise HTTPException(413, "الحد الأقصى 2000 سطر في الدفعة الواحدة، قسّمها إلى أكثر من دفعة")
    check_limit(db, me, "students", wanted)
    cap = int(setting(db, "max_students") or 500)
    have = db.query(User).filter_by(role="student").count()
    for raw in b.emails:
        row = raw.strip()
        parts = [p.strip() for p in re.split(r"[,;\t]", raw) if p.strip()]
        email = next((p for p in parts if "@" in p), "").lower()
        name = next((p for p in parts if "@" not in p), "")
        if not EMAIL_RE.match(email):
            skipped.append(f"{row} — البريد غير صالح (مثال صحيح: name@example.com)")
            continue
        old = db.query(User).filter_by(email=email, role="student").first()      # مقيَّد بطلاب هذا المعيد فقط (TenantSession)
        if old:
            existing.append({"email": email, "username": old.username})
            continue
        if have + made >= cap:
            skipped.append(f"{row} — بلغتَ الحد الأقصى لعدد الطلاب ({cap}). احذف طلاباً غير فعّالين أو ارفع الحد من الإعدادات")
            continue
        base = re.sub(r"[^a-z0-9._]", "", email.split("@")[0]) or "student"
        un, n = base, 1
        while username_taken(un) or un in (C.ADMIN_USER, C.SUPER_USER):
            n += 1
            un = f"{base}{n}"
        if un != base:
            renamed.append({"email": email, "username": un})
        pw = gen_password()
        db.add(User(username=un, email=email, name=name or base, role="student", pw_hash=hash_pw(pw),
                    temp_pw=pw, batch_id=b.batch_id or None))
        db.flush()
        made += 1
    db.commit()
    log(db, "student_add", "info", me, detail=f"أُضيف {made}، موجود مسبقاً {len(existing)}، تخطّي {len(skipped)}", request=request)
    return {"created": made, "existing": existing, "renamed": renamed, "skipped": skipped}


class EditIn(BaseModel):
    name: str
    email: str = ""
    batch_id: int | None = None
    status: str = "active"


@router.put("/api/admin/students/{uid}")
def edit_student(uid: int, b: EditIn, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u or u.role != "student" or b.status not in ("active", "suspended"):
        raise HTTPException(404, "غير موجود")
    old = f"{u.name}|{u.email}|{u.batch_id}|{u.status}"
    u.name, u.email, u.batch_id, u.status = b.name.strip() or u.name, b.email.strip().lower(), b.batch_id or None, b.status
    if b.status == "suspended":
        u.token = ""
    db.commit()
    log(db, "student_edit", "info", me, target=u.username, detail=f"قبل: {old}", request=request)
    return {"ok": True}


@router.post("/api/admin/students/{uid}/reset-device")
def reset_device(uid: int, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "غير موجود")
    u.device_id, u.fp, u.token = "", "", ""
    db.commit()
    log(db, "device_reset", "warn", me, target=u.username, request=request)
    return {"ok": True}


class SendIn(BaseModel):
    send: bool = False


@router.post("/api/admin/students/{uid}/reset-password")
def reset_password(uid: int, b: SendIn, request: Request, db: Session = Depends(get_db), me=S):
    u = db.get(User, uid)
    if not u or u.role != "student":
        raise HTTPException(404, "غير موجود")
    pw = gen_password()
    u.pw_hash, u.token, u.temp_pw = hash_pw(pw), "", ""
    db.commit()
    if b.send and u.email:
        _queue_credentials(db, u, pw)
    log(db, "password_reset", "warn", me, target=u.username, request=request)
    return {"password": pw, "username": u.username}


class BulkIn(BaseModel):
    ids: list[int]
    action: str                       # suspend | activate | delete | set_batch
    batch_id: int | None = None


@router.post("/api/admin/students/bulk")
def bulk(b: BulkIn, request: Request, db: Session = Depends(get_db), me=S):
    users = db.query(User).filter(User.id.in_(b.ids), User.role == "student").all()
    for u in users:
        if b.action == "suspend":
            u.status, u.token = "suspended", ""
        elif b.action == "activate":
            u.status = "active"
        elif b.action == "set_batch":
            u.batch_id = b.batch_id or None
        elif b.action == "delete":
            if me.role not in STAFF:
                raise HTTPException(403, "الحذف للمعيد فقط")
            db.query(Attendance).filter_by(user_id=u.id).delete()
            db.query(Attempt).filter_by(user_id=u.id).delete()
            db.query(Comment).filter_by(user_id=u.id).delete()
            db.query(Grant).filter_by(user_id=u.id).delete()
            db.delete(u)
    db.commit()
    log(db, "student_delete" if b.action == "delete" else "student_edit", "warn" if b.action == "delete" else "info",
        me, detail=f"{b.action} على {len(users)} طالب", request=request)
    return {"ok": True, "count": len(users)}


def _queue_credentials(db, u, pw):
    codes = [("اسم المستخدم", u.username), ("كلمة السر", pw)]
    if C.SITE_URL:
        codes.append(("رابط المنصّة (من أي مكان)", C.SITE_URL))
    owner = db.get(User, u.owner_id) if u.owner_id else None
    if owner is not None and owner.role == "admin":              # شبكة المعمل المحلية تخص المعيد الأصل فقط
        if C.HOTSPOT_SSID:
            codes.append(("شبكة المعمل (Wi-Fi)", C.HOTSPOT_SSID))
        if C.LOCAL_URL:
            codes.append(("رابط المعمل (داخل الشبكة)", C.LOCAL_URL))
    html = render(f"مرحباً {u.name or u.username}، هذه بيانات دخولك", preheader="بيانات الدخول إلى منصّة المعمل",
                  intro="تم إنشاء حسابك في منصّة <b>Transparent TA</b>. استخدم البيانات التالية لتسجيل الدخول:",
                  codes=codes, button=("فتح المنصّة", C.SITE_URL) if C.SITE_URL else None,
                  note="يُربط حسابك بأول جهاز تسجّل منه الدخول، فاستخدم هاتفك الشخصي دائماً. غيّر كلمة السر بعد أول دخول من قائمة «كلمة السر».",
                  level="info")
    enqueue(db, u.email, f"بيانات دخولك إلى {C.SITE_NAME}", html)


@router.post("/api/admin/send-credentials")
def send_credentials(request: Request, db: Session = Depends(get_db), me=S):
    n = 0
    for u in db.query(User).filter(User.role == "student", User.temp_pw != ""):
        if u.email:
            _queue_credentials(db, u, u.temp_pw)
            u.temp_pw = ""
            n += 1
    db.commit()
    log(db, "credentials_send", "info", me, target=f"{n} طالب", request=request)
    return {"queued": n}


@router.get("/api/admin/credentials")
def credentials_json(db: Session = Depends(get_db), _=S):
    return [{"id": u.id, "username": u.username, "password": u.temp_pw, "email": u.email, "name": u.name}
            for u in db.query(User).filter(User.role == "student", User.temp_pw != "").order_by(User.id)]


@router.get("/api/admin/credentials.csv")
def credentials_csv(db: Session = Depends(get_db), _=S):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["username", "password", "email", "name"])
    for u in db.query(User).filter(User.role == "student", User.temp_pw != ""):
        w.writerow([csv_safe(v) for v in (u.username, u.temp_pw, u.email, u.name)])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8")


# ── الصلاحيات الممنوحة (للمعيد فقط)
@router.get("/api/admin/grants")
def grants(db: Session = Depends(get_db), _=Depends(admin_only)):
    bn = {b.id: b.name for b in db.query(Batch)}
    un = {u.id: (u.name or u.username) for u in db.query(User)}
    return [{"id": g.id, "perm": g.perm, "label": PERMS.get(g.perm, g.perm),
             "scope": "user" if g.user_id else "batch" if g.batch_id else "all",
             "who": un.get(g.user_id, "") if g.user_id else bn.get(g.batch_id, "") if g.batch_id else "كل الطلاب",
             "expires": lt(g.expires_at) if g.expires_at else "دائمة", "note": g.note, "date": lt(g.created_at)}
            for g in db.query(Grant).order_by(Grant.id.desc())]


class GrantIn(BaseModel):
    perm: str
    scope: str                        # user | batch | all
    user_id: int | None = None
    batch_id: int | None = None
    hours: float = 0
    note: str = ""


@router.post("/api/admin/grants")
def add_grant(b: GrantIn, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    if b.perm not in PERMS or b.scope not in ("user", "batch", "all"):
        raise HTTPException(422, "بيانات غير صالحة")
    if (b.scope == "user" and not b.user_id) or (b.scope == "batch" and not b.batch_id):
        raise HTTPException(422, "اختر الشخص أو الدفعة")
    if b.perm == "deputy.full" and b.scope != "user":
        raise HTTPException(422, "المنوب بصلاحية كاملة يُمنح لشخص محدد فقط")
    if b.user_id and b.scope == "user":
        tu = db.get(User, b.user_id)
        if not tu or tu.role != "student":
            raise HTTPException(404, "الطالب غير موجود")
    g = Grant(perm=b.perm, user_id=b.user_id if b.scope == "user" else None,
              batch_id=b.batch_id if b.scope == "batch" else None, note=b.note,
              expires_at=now() + timedelta(hours=b.hours) if b.hours > 0 else None)
    db.add(g)
    db.commit()
    log(db, "grant_add", "warn", me, target=b.perm, detail=f"{b.scope} {b.user_id or b.batch_id or ''} {b.note}", request=request)
    return {"ok": True}


@router.delete("/api/admin/grants/{gid}")
def del_grant(gid: int, request: Request, db: Session = Depends(get_db), me=Depends(admin_only)):
    g = db.get(Grant, gid)
    if g:
        log(db, "grant_revoke", "warn", me, target=g.perm, request=request)
        db.delete(g)
        db.commit()
    return {"ok": True}
