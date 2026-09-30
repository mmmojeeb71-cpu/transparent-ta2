"""النواة المشتركة: الجلسات، الصلاحيات، الإعدادات، سجل التدقيق، التنبيهات."""
import json, re, threading, time
from datetime import timedelta

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from . import config as C
from .database import (AuditLog, Notification, PermissionGrant, SessionLocal, Setting, User, now)
from .mailer import send_async


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ───────────────────────── أدوات عامة ─────────────────────────
def client_ip(request: Request | None) -> str:
    if request is None:
        return ""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "")[:64]


def client_ua(request: Request | None) -> str:
    return (request.headers.get("user-agent", "") if request else "")[:250]


def parse_ua(ua: str) -> str:
    b = "متصفح غير معروف"
    for key, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if key in ua:
            b = name
            break
    os_ = next((n for k, n in (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"),
                               ("Mac OS", "macOS"), ("Linux", "Linux")) if k in ua), "نظام غير معروف")
    return f"{b} على {os_}"


def local_dt(dt):
    return dt + timedelta(hours=C.TZ_OFFSET_HOURS) if dt else None


def fmt_dt(dt, fmt="%Y-%m-%d %H:%M"):
    return local_dt(dt).strftime(fmt) if dt else ""


# ───────────────────────── الإعدادات القابلة للتعديل من لوحة المعيد ─────────────────────────
# key: (default, type, group, label)
SETTING_DEFS = {
    # الأمان والاحتيال
    "max_failed_logins": (5, "int", "الأمان والاحتيال", "عدد محاولات الدخول الفاشلة قبل قفل الحساب (0 = بدون قفل)"),
    "lockout_minutes": (10, "int", "الأمان والاحتيال", "مدة قفل الحساب بالدقائق"),
    "allow_shared_device": (0, "bool", "الأمان والاحتيال", "السماح بربط نفس الجهاز بأكثر من حساب (غير مستحسن)"),
    "notify_levels": ("warning,critical", "str", "الأمان والاحتيال", "مستويات الأحداث التي تُنشئ تنبيهاً للمعيد (info,warning,critical)"),
    "email_critical": (1, "bool", "الأمان والاحتيال", "إرسال بريد فوري للمعيد عند الأحداث الحرجة"),
    "alert_email": ("", "str", "الأمان والاحتيال", "بريد استلام التنبيهات (اتركه فارغاً لاستخدام بريد المعيد)"),
    "login_email": (1, "bool", "الأمان والاحتيال", "إرسال إيميل تنبيه للمستخدم عند كل تسجيل دخول ناجح"),
    "notify_new_ip": (0, "bool", "الأمان والاحتيال", "تنبيه المعيد عند دخول طالب من عنوان IP مختلف عن آخر مرة"),
    "fast_submit_pct": (15, "int", "الأمان والاحتيال", "اعتبار التسليم مشبوهاً إذا تم في أقل من هذه النسبة % من زمن الكويز (0 = تعطيل)"),
    "similar_wrong_min": (4, "int", "الأمان والاحتيال", "أقل عدد إجابات خاطئة متطابقة بين طالبين للاشتباه بالغش"),
    # التحضير
    "default_att_minutes": (10, "int", "التحضير", "مدة بوابة التحضير الافتراضية (دقائق)"),
    "default_att_mode": ("both", "choice:local,online,both", "التحضير", "طريقة التحضير الافتراضية (local محلي / online عبر الإنترنت / both الاثنان)"),
    "default_late_after": (0, "int", "التحضير", "بعد كم دقيقة من فتح البوابة يُسجَّل الطالب متأخراً (0 = بدون تأخر)"),
    "att_low_threshold": (75, "int", "التحضير", "نسبة الحضور % التي يُعتبر الطالب تحتها معرَّضاً للحرمان"),
    "require_att_for_quiz": (1 if C.REQUIRE_ATT else 0, "bool", "التحضير", "اشتراط تسجيل الحضور قبل دخول الكويز"),
    # الكويزات
    "default_quiz_minutes": (5, "int", "الكويزات", "مدة الكويز الافتراضية (دقائق)"),
    "default_pass_percent": (60, "int", "الكويزات", "نسبة النجاح الافتراضية %"),
    "default_max_leaves": (3, "int", "الكويزات", "عدد مرات مغادرة صفحة الكويز قبل التسليم التلقائي (0 = بدون حد)"),
    "default_show_result": ("now", "choice:now,after,never", "الكويزات", "عرض النتيجة للطالب: now فوراً / after بعد إيقاف الكويز / never لا تُعرض"),
    "quiz_result_email": (1, "bool", "الكويزات", "إرسال نتيجة الكويز للطالب بالإيميل فور التسليم"),
    # المواد
    "max_upload_mb": (50, "int", "المواد", "أقصى حجم للملف المرفوع (ميغابايت)"),
    "allowed_ext": ("pdf,doc,docx,ppt,pptx,xls,xlsx,zip,rar,7z,png,jpg,jpeg,txt,md,py,java,c,cpp,ipynb,csv,mp4,mp3",
                    "str", "المواد", "الامتدادات المسموح برفعها (مفصولة بفاصلة)"),
    "need_approval": (1, "bool", "المواد", "اشتراط موافقة المعيد على ما يرفعه غيره (المندوب/الطلاب)"),
    # المزامنة
    "auto_sync": (1, "bool", "المزامنة", "رفع التحضير والنتائج للسحابة تلقائياً فور حدوثها (يُخزَّن محلياً دائماً)"),
    "sync_interval": (20, "int", "المزامنة", "أقصى فاصل بين محاولات المزامنة بالثواني"),
    # التقارير
    "org_name": (C.ORG_NAME, "str", "التقارير", "اسم الجهة/المقرر في ترويسة التقارير"),
    "report_footer": ("", "str", "التقارير", "نص تذييل التقارير"),
}
_cache = {"at": 0.0, "data": {}}
_clock = threading.Lock()


def _cast(v, typ):
    if typ == "bool":
        return 1 if str(v).strip().lower() in ("1", "true", "yes", "on", "نعم") else 0
    if typ == "int":
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return 0
    return str(v if v is not None else "")


def all_settings(db: Session) -> dict:
    with _clock:
        if time.time() - _cache["at"] < 4 and _cache["data"]:
            return dict(_cache["data"])
    stored = {s.key: s.value for s in db.query(Setting)}
    out = {}
    for k, (d, typ, *_r) in SETTING_DEFS.items():
        out[k] = _cast(stored[k], typ.split(":")[0]) if k in stored else d
    with _clock:
        _cache["at"], _cache["data"] = time.time(), out
    return dict(out)


def S(db: Session, key: str):
    return all_settings(db)[key]


def save_settings(db: Session, values: dict) -> list:
    changed = []
    cur = all_settings(db)
    for k, v in values.items():
        if k not in SETTING_DEFS:
            continue
        typ = SETTING_DEFS[k][1]
        nv = _cast(v, typ.split(":")[0])
        if typ.startswith("choice:") and str(nv) not in typ[7:].split(","):
            continue
        if nv == cur.get(k):
            continue
        row = db.get(Setting, k) or Setting(key=k)
        row.value = str(nv)
        db.merge(row)
        changed.append(f"{k}: {cur.get(k)} ← {nv}")
    db.commit()
    with _clock:
        _cache["at"] = 0
    return changed


# ───────────────────────── الصلاحيات ─────────────────────────
PERMS = {
    "students.view": ("عرض قائمة الطلاب وبياناتهم", "الطلاب"),
    "students.manage": ("إضافة/تعديل/حذف الطلاب وإعادة ضبط الأجهزة وكلمات السر", "الطلاب"),
    "batches.manage": ("إدارة الدفعات", "الطلاب"),
    "attendance.view": ("عرض التحضير المباشر وسجلاته", "التحضير"),
    "attendance.manage": ("فتح/إغلاق بوابة التحضير وتعديل الحضور يدوياً", "التحضير"),
    "quiz.view": ("عرض الكويزات ونتائجها التفصيلية", "الكويزات"),
    "quiz.create": ("إنشاء الكويزات وتعديل إعداداتها", "الكويزات"),
    "quiz.control": ("بدء/إيقاف الكويزات وإعادة فتح محاولة طالب", "الكويزات"),
    "materials.download": ("تنزيل الملفات والمواد", "المواد"),
    "materials.upload": ("رفع الملفات والمواد", "المواد"),
    "materials.approve": ("الموافقة على المواد المرفوعة وتعديل خياراتها", "المواد"),
    "materials.delete": ("حذف المواد", "المواد"),
    "reports.view": ("عرض التقارير ولوحة المعلومات", "التقارير"),
    "reports.export": ("تصدير التقارير (PDF/Excel/CSV...)", "التقارير"),
    "backup.export": ("تصدير نسخة احتياطية كاملة لكل البيانات", "التقارير"),
    "audit.view": ("عرض سجل الأمان والتدقيق", "الأمان"),
    "notifications.view": ("عرض تنبيهات الاحتيال والأمان", "الأمان"),
    "sync.manage": ("إدارة المزامنة مع السحابة", "النظام"),
    "settings.manage": ("تعديل إعدادات النظام", "النظام"),
    "permissions.manage": ("منح وسحب الصلاحيات", "النظام"),
}
ADMIN_ONLY = {"settings.manage", "permissions.manage"}      # لا يمكن منحها لأحد
ADMIN_TABS = {p for p in PERMS if p != "materials.download"}  # ما يفتح لوحة الإدارة


def grant_matches(g: PermissionGrant, u: User) -> bool:
    if not g.active or (g.expires_at and g.expires_at < now()):
        return False
    if g.target_type == "all":
        return True
    if g.target_type == "user":
        return g.target_id == u.id
    if g.target_type == "batch":
        return u.batch_id is not None and g.target_id == u.batch_id
    if g.target_type == "role":
        return g.target_role == u.role
    return False


def user_perms(db: Session, u: User) -> set:
    if u.role == "admin":
        return set(PERMS)
    return {g.perm for g in db.query(PermissionGrant).filter(PermissionGrant.active == 1)
            if g.perm in PERMS and g.perm not in ADMIN_ONLY and grant_matches(g, u)}


def seed_permissions(db: Session):
    """قيم ابتدائية معقولة تُزرع مرة واحدة ويعدّلها المعيد بحرية."""
    if db.get(Setting, "_perms_seeded"):
        return
    seeds = [("role", "student", "materials.download"),
             ("role", "delegate", "materials.download"), ("role", "delegate", "materials.upload"),
             ("role", "delegate", "attendance.view"), ("role", "delegate", "students.view")]
    for tt, role, perm in seeds:
        db.add(PermissionGrant(target_type=tt, target_role=role, perm=perm, granted_by="system",
                               note="صلاحية افتراضية"))
    db.add(Setting(key="_perms_seeded", value="1"))
    db.commit()


# ───────────────────────── الجلسة والحماية ─────────────────────────
def current(request: Request, authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    t = authorization.replace("Bearer ", "").strip()
    u = db.query(User).filter(User.token == t).first() if t else None
    if not u or u.active == 0:
        raise HTTPException(401, "انتهت الجلسة، سجّل الدخول من جديد")
    return u


def admin_only(u: User = Depends(current)) -> User:
    if u.role != "admin":
        raise HTTPException(403, "هذا الإجراء للمعيد فقط")
    return u


def need(*perms: str):
    """يسمح بالمرور إذا امتلك المستخدم أياً من الصلاحيات المذكورة."""
    def dep(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
        if not (set(perms) & user_perms(db, u)):
            audit(db, "perm_denied", "warning", u, target=",".join(perms), detail=f"{request.method} {request.url.path}",
                  request=request)
            raise HTTPException(403, "ليست لديك صلاحية لهذا الإجراء")
        return u
    return dep


# ───────────────────────── سجل التدقيق والتنبيهات ─────────────────────────
KIND_LABELS = {
    "login_ok": "تسجيل دخول", "login_fail": "محاولة دخول فاشلة", "login_unknown_user": "محاولة دخول باسم غير موجود",
    "login_lockout": "تم قفل حساب بعد محاولات فاشلة", "login_locked_attempt": "محاولة دخول لحساب مقفل",
    "login_disabled": "محاولة دخول لحساب معطّل", "login_new_ip": "دخول من عنوان IP جديد",
    "device_mismatch": "محاولة دخول من جهاز غير مربوط بالحساب", "device_shared": "محاولة ربط جهاز مستخدم في حساب آخر",
    "logout": "تسجيل خروج", "password_changed": "تغيير كلمة السر", "password_reset": "إعادة تعيين كلمة سر",
    "perm_denied": "محاولة تنفيذ إجراء بدون صلاحية", "perm_granted": "منح صلاحية", "perm_revoked": "سحب صلاحية",
    "settings_changed": "تغيير إعدادات النظام",
    "student_added": "إضافة طلاب", "student_updated": "تعديل بيانات طالب", "student_deleted": "حذف طالب",
    "device_reset": "إعادة ضبط جهاز طالب", "batch_changed": "تغيير في الدفعات",
    "session_created": "إنشاء محاضرة", "session_deleted": "حذف محاضرة",
    "att_gate": "فتح/إغلاق بوابة التحضير", "att_marked": "تسجيل حضور", "att_manual": "تعديل حضور يدوي",
    "att_wrong_channel": "محاولة تحضير بطريقة غير مسموحة", "att_closed_attempt": "محاولة تحضير والبوابة مغلقة",
    "quiz_created": "إنشاء كويز", "quiz_updated": "تعديل كويز", "quiz_deleted": "حذف كويز",
    "quiz_started": "بدء كويز", "quiz_stopped": "إيقاف كويز", "quiz_reopen": "إعادة فتح محاولة طالب",
    "quiz_begin": "دخول طالب للكويز", "quiz_submit": "تسليم كويز", "quiz_leave": "مغادرة صفحة الكويز",
    "quiz_multi_tab": "فتح الكويز في أكثر من تبويب", "quiz_stale_tab": "تسليم من تبويب غير صالح",
    "quiz_late_submit": "تسليم متأخر عن الوقت", "quiz_fast_submit": "تسليم سريع بشكل مشبوه",
    "quiz_autosubmit": "تسليم تلقائي بسبب المخالفات", "quiz_client_event": "حدث مشبوه أثناء الكويز",
    "quiz_similarity": "تشابه مشبوه بين إجابات طلاب",
    "material_added": "رفع مادة", "material_pending": "مادة بانتظار الموافقة", "material_approved": "قبول مادة",
    "material_rejected": "رفض مادة", "material_deleted": "حذف مادة", "material_download": "تنزيل ملف",
    "material_updated": "تعديل خيارات مادة", "upload_rejected": "رفع ملف مرفوض",
    "report_export": "تصدير تقرير", "backup_export": "تصدير نسخة احتياطية",
    "sync_ok": "مزامنة ناجحة", "sync_fail": "فشلت المزامنة مع السحابة", "sync_pull": "استلام بيانات من السحابة",
    "credentials_sent": "إرسال بيانات الدخول", "credentials_csv": "تنزيل ملف كلمات السر",
    "email_fail": "فشل إرسال بريد",
}


def _who(actor):
    return (actor.name or actor.username) if actor else ""


def audit(db: Session, kind: str, level: str = "info", actor: User | None = None, target="", detail="",
          request: Request | None = None, notify: bool | None = None, title: str | None = None,
          dedupe: str | None = None):
    """يسجّل الحدث دائماً، وينشئ تنبيهاً للمعيد حسب مستواه (وبريداً فورياً للحرجة)."""
    try:
        row = AuditLog(level=level, kind=kind, actor_id=actor.id if actor else None, actor_name=_who(actor),
                       target=str(target)[:200], detail=str(detail)[:1000], ip=client_ip(request), ua=client_ua(request))
        db.add(row)
        db.commit()
        levels = {x.strip() for x in str(S(db, "notify_levels")).split(",") if x.strip()}
        if notify is True or (notify is None and level in levels):
            key = dedupe or f"{kind}:{actor.id if actor else row.ip}"
            body = " — ".join(x for x in (_who(actor), str(target), str(detail)) if x)
            notify_admin(db, level, kind, title or KIND_LABELS.get(kind, kind), body, row.id, key)
        return row
    except Exception as e:                                       # noqa: BLE001
        db.rollback()
        print("[audit] خطأ:", e)


def alert_recipient(db: Session) -> str:
    to = str(S(db, "alert_email")).strip() or C.ADMIN_ALERT_EMAIL or C.ADMIN_EMAIL
    if not to:
        a = db.query(User).filter_by(role="admin").first()
        to = (a.email if a else "") or C.SMTP_USER
    return to


def notify_admin(db: Session, level, kind, title, body, audit_id, key):
    recent = db.query(Notification).filter(Notification.dedupe_key == key, Notification.read == 0,
                                           Notification.at > now() - timedelta(minutes=10)).first()
    if recent:                                                   # نفس الحدث يتكرر: نزيد العدّاد بدل إغراق المعيد
        recent.count = (recent.count or 1) + 1
        recent.at, recent.body, recent.audit_id = now(), str(body)[:1000], audit_id
        db.commit()
        return
    db.add(Notification(level=level, kind=kind, title=title[:200], body=str(body)[:1000], dedupe_key=key, audit_id=audit_id))
    db.commit()
    if level == "critical" and S(db, "email_critical"):
        to = alert_recipient(db)
        html = (f'<div dir="rtl" style="font-family:Tahoma,Arial;line-height:1.9"><h2 style="color:#b00">⚠ {title}</h2>'
                f'<p>{body}</p><p style="color:#666">{fmt_dt(now(), "%Y-%m-%d %H:%M:%S")} — {C.SITE_NAME}</p></div>')
        send_async(to, f"[تنبيه أمني] {title}", html)
