"""النواة: الجلسة، الصلاحيات، سجل التدقيق والتنبيهات، الإعدادات، طابور البريد."""
import time
import uuid
from datetime import timedelta
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from . import config as C
from .database import Event, Grant, Outbox, SessionLocal, Setting, User, now

PERMS = {
    "students.manage": "إدارة الطلاب والدفعات",
    "attendance.manage": "إدارة التحضير",
    "quiz.manage": "إدارة الكويزات",
    "materials.upload": "رفع المواد والملفات والروابط",
    "materials.download": "تنزيل الملفات",
    "comments.moderate": "حذف التعليقات",
    "reports.view": "عرض التقارير",
    "reports.export": "تصدير التقارير",
}
STATUS_AR = {"present": "حاضر", "late": "متأخر", "absent": "غائب", "excused": "معتذر"}
KIND_AR = {
    "login": "تسجيل دخول", "login_fail": "محاولة دخول فاشلة", "account_locked": "قفل حساب مؤقت",
    "device_mismatch": "دخول من جهاز غير مسجّل", "device_shared": "جهاز مشترك بين حسابين",
    "login_new_ip": "دخول من IP جديد", "session_replaced": "استبدال جلسة سابقة", "logout": "تسجيل خروج",
    "attendance_mark": "تسجيل حضور", "attendance_denied": "تحضير مرفوض", "attendance_same_ip": "تحضير من IP طالب آخر",
    "attendance_open": "فتح التحضير", "attendance_close": "إغلاق التحضير", "attendance_manual": "تعديل حضور يدوي",
    "quiz_start": "بدء كويز", "quiz_stop": "إيقاف كويز", "quiz_submit": "تسليم كويز", "quiz_violation": "مخالفة أثناء الكويز",
    "multi_tab": "تعدد تبويبات في الكويز", "late_submit": "تسليم متأخر", "quiz_create": "إنشاء كويز",
    "quiz_reset": "إعادة محاولة كويز", "permission_denied": "محاولة بلا صلاحية",
    "student_add": "إضافة طلاب", "student_edit": "تعديل طالب", "student_delete": "حذف طالب",
    "device_reset": "إعادة ضبط جهاز", "password_reset": "كلمة سر جديدة", "password_change": "تغيير كلمة السر",
    "grant_add": "منح صلاحية", "grant_revoke": "سحب صلاحية", "material_add": "إضافة مادة",
    "material_delete": "حذف مادة", "material_download": "تنزيل ملف", "comment_add": "تعليق",
    "comment_delete": "حذف تعليق", "settings_change": "تغيير الإعدادات", "sync_ok": "مزامنة ناجحة",
    "sync_failed": "فشل المزامنة", "export": "تصدير تقرير", "email_failed": "فشل إرسال بريد",
    "session_create": "إنشاء محاضرة", "session_delete": "حذف محاضرة",
}
DEFAULTS = {
    "login_alerts_mode": "always", "alert_email_enabled": "1", "alert_recipient": "", "alert_min_severity": "high", "max_login_fails": "5",
    "lockout_minutes": "10", "block_shared_device": "1", "same_ip_check": "1", "auto_sync": "1",
    "comments_enabled": "1", "tz_offset": "3",
}
SEV = {"info": 0, "warn": 1, "high": 2}
_ALERT_SEEN: dict = {}          # منع تكرار نفس التنبيه بالإيميل خلال 10 دقائق
_TZ = {"v": 3.0}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def setting(db, key):
    r = db.get(Setting, key)
    return r.value if r is not None else DEFAULTS.get(key, "")


def set_setting(db, key, val):
    r = db.get(Setting, key)
    if r:
        r.value = str(val)
    else:
        db.add(Setting(key=key, value=str(val)))
    if key == "tz_offset":
        try:
            _TZ["v"] = float(val)
        except ValueError:
            pass
    db.commit()


def lt(dt, f="%Y-%m-%d %H:%M"):
    return (dt + timedelta(hours=_TZ["v"])).strftime(f) if dt else ""


def secs(dt) -> int:
    return max(0, int((dt - now()).total_seconds())) if dt else 0


def client(request: Request):
    ip = request.client.host if request.client else ""
    if C.MODE == "cloud":
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            ip = xff.split(",")[0].strip()
    return ip, request.headers.get("user-agent", "")[:250]


def ua_short(ua: str) -> str:
    b = next((n for k, n in (("Edg", "Edge"), ("OPR", "Opera"), ("Chrome", "Chrome"), ("Firefox", "Firefox"),
                             ("Safari", "Safari")) if k in ua), "متصفح")
    o = next((n for k, n in (("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iOS"), ("Windows", "Windows"),
                             ("Mac OS", "macOS"), ("Linux", "Linux")) if k in ua), "")
    return f"{b} / {o}" if o else b


def mail_html(title, rows, note="", level="info", **kw):
    from .emailtpl import render
    return render(title, rows=rows, note=note, level=level, **kw)


def enqueue(db, to, subject, html):
    if to:
        db.add(Outbox(to_addr=to, subject=subject[:250], html=html))
        db.commit()


def log(db, kind, severity="info", actor=None, target="", detail="", request=None, ip="", ua=""):
    if request is not None:
        ip, ua = client(request)
    ev = Event(uid=uuid.uuid4().hex, severity=severity, kind=kind, actor_id=actor.id if actor else None,
               actor_name=((actor.name or actor.username) if actor else ""), target=str(target)[:200],
               detail=str(detail)[:1000], ip=ip, ua=ua_short(ua) if ua else "", node=C.MODE)
    db.add(ev)
    db.commit()
    if SEV[severity] >= SEV.get(setting(db, "alert_min_severity"), 2) and setting(db, "alert_email_enabled") == "1":
        key, nowt = (kind, actor.id if actor else target), time.time()
        if nowt - _ALERT_SEEN.get(key, 0) > 600:
            adm = db.query(User).filter_by(role="admin").first()
            to = setting(db, "alert_recipient") or (adm.email if adm else "")
            if to:
                _ALERT_SEEN[key] = nowt
                enqueue(db, to, f"[تنبيه أمني] {KIND_AR.get(kind, kind)}",
                        mail_html(KIND_AR.get(kind, kind), [
                            ("المستخدم", ev.actor_name or "—"), ("الهدف", ev.target or "—"), ("التفاصيل", ev.detail or "—"),
                            ("عنوان IP", ip or "—"), ("الجهاز", ev.ua or "—"), ("الوقت", lt(ev.at, "%Y-%m-%d %H:%M:%S")),
                            ("النسخة", "محلية" if C.MODE == "local" else "سحابية")],
                            "تنبيه تلقائي من نظام المراقبة. تكرار التنبيه نفسه يُدمج لمدة 10 دقائق.", level="danger" if severity == "high" else "verify"))
    return ev


def has_perm(db, u: User, perm: str) -> bool:
    if u.role == "admin":
        return True
    for g in db.query(Grant).filter(Grant.perm == perm):
        if g.expires_at and g.expires_at < now():
            continue
        if g.user_id == u.id or (g.batch_id and g.batch_id == u.batch_id) or (g.user_id is None and g.batch_id is None):
            return True
    return False


def perms_of(db, u: User):
    return [p for p in PERMS if has_perm(db, u, p)]


def current(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    t = authorization.replace("Bearer ", "").strip()
    u = db.query(User).filter(User.token == t).first() if t else None
    if not u:
        raise HTTPException(401, "انتهت الجلسة، سجّل الدخول من جديد")
    if u.status != "active" and u.role != "admin":
        raise HTTPException(403, "الحساب موقوف، تواصل مع المعيد")
    return u


def need(perm: str):
    def dep(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
        if not has_perm(db, u, perm):
            log(db, "permission_denied", "warn", u, target=perm, detail=request.url.path, request=request)
            raise HTTPException(403, "لا تملك صلاحية هذا الإجراء")
        return u
    return dep


def admin_only(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
    if u.role != "admin":
        log(db, "permission_denied", "high", u, target="admin", detail=request.url.path, request=request)
        raise HTTPException(403, "هذا الإجراء للمعيد فقط")
    return u
