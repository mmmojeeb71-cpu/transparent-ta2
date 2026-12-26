"""النواة: الجلسة، الأدوار والصلاحيات، سجل التدقيق والتنبيهات، الإعدادات، طابور البريد، تحديد المعدل."""
import hashlib
import ipaddress
import time
import uuid
from datetime import timedelta
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from . import config as C
from .database import Event, Grant, Outbox, SessionLocal, Setting, User, UserSeen, now

STAFF = ("admin", "teacher")          # admin = المعيد الأصل (لابتوب + سحابة) ، teacher = معيد/دكتور سحابي
PERMS = {
    "students.manage": "إدارة الطلاب والدفعات",
    "attendance.manage": "إدارة التحضير",
    "quiz.manage": "إدارة الكويزات",
    "materials.upload": "رفع المواد والملفات والروابط",
    "materials.download": "تنزيل الملفات",
    "comments.moderate": "حذف التعليقات",
    "reports.view": "عرض التقارير",
    "reports.export": "تصدير التقارير",
    "deputy.full": "منوب بصلاحية كاملة (كل صلاحيات الإدارة التشغيلية)",
}
STATUS_AR = {"present": "حاضر", "late": "متأخر", "absent": "غائب", "excused": "معتذر"}
KIND_AR = {
    "material_forward": "إعادة توجيه مادة لزميل",
    "telegram_link": "ربط تيليجرام", "telegram_unlink": "فك ربط تيليجرام", "telegram_webhook": "ضبط webhook تيليجرام",
    "attendance_extend": "تمديد وقت التحضير", "subject_add": "إضافة مادة", "subject_delete": "حذف مادة", "link_add": "إضافة رابط", "link_delete": "حذف رابط",
    "quiz_options": "تعديل خيارات كويز", "quiz_delete": "حذف كويز", "batch_add": "إضافة دفعة", "batch_delete": "حذف دفعة", "credentials_send": "إرسال بيانات الدخول",
    "mail_retry": "إعادة إرسال البريد", "support_reply": "رد على تذكرة", "support_status": "تغيير حالة تذكرة", "profile_update": "تعديل الملف الشخصي", "avatar_delete": "حذف صورة الملف",
    "ai_test": "اختبار الذكاء الاصطناعي", "ai_test_vision": "اختبار تحليل الصور", "username_change": "تغيير اسم المستخدم", "username_change_denied": "محاولة تغيير اسم مستخدم مرفوضة",
    "social_gender_set": "تحديد جنس الطلاب", "social_group_bulk_add": "إضافة جماعية لمجموعة",
    "backup_create": "إنشاء نسخة احتياطية", "backup_restore": "استعادة نسخة احتياطية", "backup_restore_start": "بدء استعادة نسخة", "backup_delete": "حذف نسخة احتياطية",
    "system_restore": "استعادة كاملة للنظام", "system_restore_start": "بدء استعادة كاملة للنظام", "backup_download": "تنزيل نسخة احتياطية",
    "org_unit": "تعديل هيكل المؤسسة", "org_user": "إدارة مستخدمي المؤسسة", "org_grant": "تفويض صلاحية",
    "inst_apply": "طلب تسجيل مؤسسة", "inst_review": "مراجعة طلب مؤسسة", "inst_status": "تغيير حالة مؤسسة", "inst_activate": "تفعيل مدير مؤسسة",
    "inst_doc_view": "عرض وثيقة مؤسسة", "support_ticket": "تذكرة دعم",
    "login": "تسجيل دخول", "login_fail": "محاولة دخول فاشلة", "account_locked": "قفل حساب مؤقت",
    "device_mismatch": "دخول من جهاز غير مسجّل", "device_shared": "جهاز مشترك بين حسابين",
    "login_new_ip": "دخول من IP جديد", "session_replaced": "استبدال جلسة سابقة", "logout": "تسجيل خروج",
    "attendance_mark": "تسجيل حضور", "attendance_denied": "تحضير مرفوض", "attendance_same_ip": "تحضير من IP طالب آخر",
    "attendance_open": "فتح التحضير", "attendance_close": "إغلاق التحضير", "attendance_manual": "تعديل حضور يدوي",
    "attendance_code_fail": "رمز تحضير خاطئ", "fp_shared": "بصمة جهاز مشابهة لحساب آخر", "fp_mismatch": "تغيّر بصمة الجهاز",
    "quiz_start": "بدء كويز", "quiz_stop": "إيقاف كويز", "quiz_submit": "تسليم كويز", "quiz_violation": "مخالفة أثناء الكويز",
    "multi_tab": "تعدد تبويبات في الكويز", "late_submit": "تسليم متأخر", "quiz_create": "إنشاء كويز",
    "quiz_reset": "إعادة محاولة كويز", "permission_denied": "محاولة بلا صلاحية",
    "quiz_gap": "انقطاع اتصال أثناء الكويز", "quiz_risk_high": "كويز بدرجة خطر عالية", "late_answer": "إجابة بعد انتهاء وقت السؤال",
    "quiz_blocked_key": "محاولة نسخ/اختصار محظور", "quiz_invalidate": "إبطال محاولة كويز",
    "student_add": "إضافة طلاب", "student_edit": "تعديل طالب", "student_delete": "حذف طالب",
    "device_reset": "إعادة ضبط جهاز", "password_reset": "كلمة سر جديدة", "password_change": "تغيير كلمة السر",
    "grant_add": "منح صلاحية", "grant_revoke": "سحب صلاحية", "material_add": "إضافة مادة",
    "material_delete": "حذف مادة", "student_email_sent": "إرسال رمز توثيق بريد", "student_email_verified": "توثيق بريد طالب", "student_email_fail": "رمز بريد خاطئ", "login_remembered": "دخول بنقرة واحدة", "remember_set": "حفظ جهاز", "remember_revoked": "إلغاء جهاز متذكَّر", "password_reset_student": "استعادة كلمة سر طالب", "link_click": "نقر رابط خارجي", "video_open": "فتح فيديو", "material_like": "إعجاب بمادة", "app_waitlist": "تسجيل بريد لإشعار التطبيق", "notif_open": "فتح إشعار", "app_mirrors_set": "تعديل روابط الخوادم الاحتياطية", "events_export": "تصدير سجل الأحداث", "events_purge": "حذف أحداث قديمة حسب مدة الاحتفاظ", "ai_all_failed": "فشل كل نماذج الذكاء الاصطناعي", "ai_models_set": "تعديل نماذج الذكاء الاصطناعي", "ai_model_test": "اختبار نموذج", "app_settings": "تعديل حالة تطبيق الجوال", "app_notify": "إشعار قائمة انتظار التطبيق", "material_download": "تنزيل ملف", "comment_add": "تعليق",
    "comment_delete": "حذف تعليق", "settings_change": "تغيير الإعدادات", "sync_ok": "مزامنة ناجحة",
    "sync_failed": "فشل المزامنة", "export": "تصدير تقرير", "email_failed": "فشل إرسال بريد",
    "session_create": "إنشاء محاضرة", "session_delete": "حذف محاضرة",
    "register": "طلب تسجيل معيد/دكتور", "email_verified": "تأكيد بريد حساب جديد", "teacher_status": "تغيير حالة معيد/دكتور",
    "teacher_delete": "حذف حساب معيد/دكتور",
    "platform_settings": "تغيير إعدادات المنصة",
}
# إعدادات على مستوى كل معيد (باقي الإعدادات عامة للمنصة). المعيد يرى ويعدّل هذه فقط.
TENANT_KEYS = ("login_alerts_mode", "alert_email_enabled", "alert_recipient", "alert_min_severity", "comments_enabled", "likes_enabled", "email_verify_mode", "multi_device", "profiles_visible",
               "inactive_days", "social_enabled", "social_dm", "social_group_create", "social_max_groups", "social_group_members", "social_msg_per_min", "social_req_per_hour",
               "social_msg_max", "social_community", "social_community_post", "social_teacher_chat", "social_teacher_hours",
               "event_retention_days", "social_gender_mode", "gender_theme", "social_images", "social_voice", "social_voice_sec", "social_media_kb", "social_img_batch", "social_files", "social_stories", "social_story_hours", "social_edit_min", "social_pin_max", "social_video", "social_file_mb", "social_video_mb", "social_video_sec", "social_file_types", "social_forward")
DEFAULTS = {
    "event_retention_days": "0", "login_alerts_mode": "always", "alert_email_enabled": "1", "alert_recipient": "", "alert_min_severity": "high",
    "max_login_fails": "5", "lockout_minutes": "10", "block_shared_device": "1", "same_ip_check": "1", "auto_sync": "1",
    "comments_enabled": "1", "likes_enabled": "1", "email_verify_mode": "code", "multi_device": "0", "profiles_visible": "0",
    "inactive_days": "14", "social_enabled": "0", "social_dm": "1", "social_group_create": "teachers", "social_max_groups": "3", "social_group_members": "40", "social_msg_per_min": "20",
    "social_req_per_hour": "15", "social_msg_max": "1000", "social_community": "0", "social_community_post": "1", "social_teacher_chat": "closed", "social_teacher_hours": "",
    "social_gender_mode": "all", "gender_theme": "1", "social_images": "1", "social_voice": "1", "social_voice_sec": "120", "social_media_kb": "2500", "social_img_batch": "10", "social_files": "1", "social_stories": "0", "social_story_hours": "24", "social_edit_min": "15", "social_pin_max": "3", "social_video": "1", "social_file_mb": "10", "social_video_mb": "25", "social_video_sec": "300", "social_file_types": "pdf,doc,docx,xls,xlsx,csv,ppt,pptx,txt,rtf,zip", "social_forward": "1", "tz_offset": "3",
    "reg_open": "1", "max_students": "500", "max_upload_mb": "25",
    "app_mirrors": "https://transparent-ta2.onrender.com\nhttps://transparent-ta2-zl69.onrender.com", "app_mode": "maintenance", "app_url": "", "banner_max": "5", "banner_secs": "6", "banner_auto": "1", "banner_anim": "fade", "promo_enabled": "1", "promo_max_mb": "30", "promo_max_sec": "90", "storage_quota_mb": "500", "idle_timeout_min": "0", "telegram_enabled": "1",
}
SEV = {"info": 0, "warn": 1, "high": 2}
_ALERT_SEEN: dict = {}          # منع تكرار نفس التنبيه بالإيميل خلال 10 دقائق
_TZ = {"v": 3.0}
_RL: dict = {}                  # تحديد المعدل (لكل عملية)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def is_staff(u) -> bool:
    return u is not None and u.role in STAFF


def setting(db, key, owner="auto"):
    """قراءة إعداد. إعدادات المعيد (TENANT_KEYS) تُقرأ من نطاقه أولاً ثم من القيمة العامة."""
    if owner == "auto":
        owner = getattr(db, "tenant", None)
    if owner and key in TENANT_KEYS:
        r = db.get(Setting, f"t{owner}:{key}")
        if r is not None:
            return r.value
        if key == "alert_recipient" and owner != primary_id(db):
            return ""                                          # بريد تنبيهات المنصة خاص بالمعيد الأصل؛ لا يظهر لمعيد جديد ولا تُرسل إليه تنبيهاته
    r = db.get(Setting, key)
    return r.value if r is not None else DEFAULTS.get(key, "")


def set_setting(db, key, val, owner="auto"):
    if owner == "auto":
        owner = getattr(db, "tenant", None)
    k = f"t{owner}:{key}" if (owner and key in TENANT_KEYS) else key
    r = db.get(Setting, k)
    if r:
        r.value = str(val)
    else:
        db.add(Setting(key=k, value=str(val)))
    if key == "tz_offset":
        try:
            _TZ["v"] = float(val)
        except ValueError:
            pass
    db.commit()


def rate(key: str, limit: int, window: int, msg: str = "محاولات كثيرة، حاول بعد قليل"):
    from . import cache                                    # Redis إن وُجد (مشترك بين الخوادم) وإلا ذاكرة العملية
    if not cache.hit(key, limit, window):
        raise HTTPException(429, msg)


def lt(dt, f="%Y-%m-%d %H:%M"):
    return (dt + timedelta(hours=_TZ["v"])).strftime(f) if dt else ""


def secs(dt) -> int:
    return max(0, int((dt - now()).total_seconds())) if dt else 0


def client(request: Request):
    """عنوان العميل. خلف وكيل موثوق (عدد C.TRUSTED_PROXIES) نأخذ العنصر الذي أضافه آخر وكيل موثوق من اليمين،
    لا العنصر الأول (الأول يكتبه المهاجم بحرية فيتجاوز تحديد المعدل والقفل وفحص IP المشترك)."""
    ip = request.client.host if request.client else ""
    if C.MODE == "cloud" and C.TRUSTED_PROXIES > 0:
        parts = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
        if parts:
            cand = parts[max(0, len(parts) - C.TRUSTED_PROXIES)]
            try:
                ip = str(ipaddress.ip_address(cand))
            except ValueError:
                pass
    return ip[:45], request.headers.get("user-agent", "")[:250]


def tenant_of(u):
    """نطاق بيانات المستخدم. حساب الإشراف أو أي حساب بلا مالك (غير مدير النظام) لا يرى أي بيانات مستأجر (-1)،
    وليس None (= بلا قيد) كي لا يتحوّل نقص owner_id إلى صلاحية شاملة."""
    if u.role == "super":
        return None
    if u.role == "oversight" or u.owner_id is None:
        return -1
    return u.owner_id


def token_hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def ua_short(ua: str) -> str:
    b = next((n for k, n in (("Edg", "Edge"), ("OPR", "Opera"), ("Chrome", "Chrome"), ("Firefox", "Firefox"),
                             ("Safari", "Safari")) if k in ua), "متصفح")
    o = next((n for k, n in (("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iOS"), ("Windows", "Windows"),
                             ("Mac OS", "macOS"), ("Linux", "Linux")) if k in ua), "")
    return f"{b} / {o}" if o else b


def mail_html(title, rows, note="", level="info", **kw):
    from .emailtpl import render
    return render(title, rows=rows, note=note, level=level, **kw)


def enqueue(db, to, subject, html, dedupe_s: int = 120):
    """يضيف رسالة للطابور. نفس (المستلم، العنوان) خلال dedupe_s ثانية لا تُكرَّر (يمنع الضغط المزدوج والإرسال المتكرر)."""
    if not to:
        return
    if dedupe_s and db.query(Outbox.id).filter(Outbox.to_addr == to, Outbox.subject == subject[:250],
                                                Outbox.created_at > now() - timedelta(seconds=dedupe_s)).first():
        return
    db.add(Outbox(to_addr=to, subject=subject[:250], html=html))
    db.commit()


def log(db, kind, severity="info", actor=None, target="", detail="", request=None, ip="", ua="", owner="auto"):
    if request is not None:
        ip, ua = client(request)
    if owner == "auto":
        owner = actor.owner_id if actor is not None else None
    ev = Event(uid=uuid.uuid4().hex, severity=severity, kind=kind, actor_id=actor.id if actor else None, owner_id=owner,
               actor_name=((actor.name or actor.username) if actor else ""), target=str(target)[:200],
               detail=str(detail)[:1000], ip=ip, ua=ua_short(ua) if ua else "", node=C.MODE)
    db.add(ev)
    db.commit()
    if owner and SEV[severity] >= SEV.get(setting(db, "alert_min_severity", owner), 2) and setting(db, "alert_email_enabled", owner) == "1":
        key, nowt = (kind, owner, actor.id if actor else target), time.time()
        if nowt - _ALERT_SEEN.get(key, 0) > 600:
            adm = db.get(User, owner)
            to = setting(db, "alert_recipient", owner) or (adm.email if adm else "")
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
    if u.role in STAFF or u.role == "super":
        return True
    for g in db.query(Grant).filter(Grant.perm.in_((perm, "deputy.full"))):          # مقيّدة تلقائياً بمعيد هذا الطالب
        if g.expires_at and g.expires_at < now():
            continue
        if g.user_id == u.id or (g.batch_id and g.batch_id == u.batch_id) or (g.user_id is None and g.batch_id is None):
            return True
    return False


def perms_of(db, u: User):
    return [p for p in PERMS if has_perm(db, u, p)]



def inst_id_for(db, u) -> int:
    """المؤسسة التي يتبعها المستخدم: مباشرةً، أو عبر مالك بياناته (طلاب أُنشئوا بأدوات المعيد داخل مؤسسة). 0 = مستقل."""
    if u.institution_id:
        return u.institution_id
    if not u.owner_id or u.role == "super":
        return 0
    from . import cache
    from .database import Institution
    v = cache.get(f"instown:{u.owner_id}")
    if v is None:
        i = db.query(Institution.id).filter(Institution.admin_user_id == u.owner_id).first()
        v = i[0] if i else 0
        cache.put(f"instown:{u.owner_id}", v, 60)
    return v


def inst_suspended(db, iid: int) -> bool:
    """حالة المؤسسة مخزَّنة 30 ثانية في الكاش (لا استعلام لكل طلب)."""
    from . import cache
    from .database import Institution
    st = cache.get(f"inststat:{iid}")
    if st is None:
        i = db.get(Institution, iid)
        st = i.status if i else "suspended"
        cache.put(f"inststat:{iid}", st, 30)
    return st != "active"


def current(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    t = authorization.replace("Bearer ", "", 1).strip()
    u = None
    if t and 16 < len(t) <= 128:
        u = db.query(User).filter(User.token == token_hash(t)).first()
        if not u and len(t) < 40:                                # جلسات قديمة مخزّنة بنص صريح قبل التشفير (تنتهي عند أول دخول جديد)
            u = db.query(User).filter(User.token == t).first()
    if u and u.last_login and C.SESSION_DAYS > 0 and u.last_login < now() - timedelta(days=C.SESSION_DAYS):
        # جلسة منزلقة: لا تنتهي ما دام المستخدم يظهر خلال المدة نفسها (آخر ظهور) — كتطبيقات المراسلة؛ تنتهي بالخمول الطويل فقط
        try:
            _s = db.query(UserSeen.at).filter(UserSeen.user_id == u.id).first()
            if not (_s and _s[0] and _s[0] >= now() - timedelta(days=C.SESSION_DAYS)):
                u = None
        except Exception:                                         # noqa: BLE001
            db.rollback()
            u = None
    if u and _idle_expired(db, u):
        u = None                                                  # خمول أطول من الحد الذي ضبطه مدير النظام (0 = معطّل)
    if not u:
        raise HTTPException(401, "انتهت الجلسة، سجّل الدخول من جديد")
    if u.status != "active" and u.role not in ("admin", "super"):
        raise HTTPException(403, "الحساب موقوف، تواصل مع المعيد")
    _iid = inst_id_for(db, u)
    if _iid and inst_suspended(db, _iid):
        raise HTTPException(403, "المؤسسة موقوفة. تواصل مع إدارة المنصة")
    db.tenant = tenant_of(u)                                 # حساب الإشراف لا يرى أي بيانات مستأجر عبر المسارات العامة
    # من هنا فصاعداً: كل استعلام مقيّد ببيانات هذا المعيد (مدير النظام: بلا قيد)
    touch_seen(db, u)
    return u


def _idle_expired(db: Session, u: User) -> bool:
    """انتهاء الجلسة بالخمول. يُفحص فقط حين يحين تحديث «آخر ظهور» (كل SEEN_EVERY ثانية) فلا يضيف استعلاماً لكل طلب.
    أي خطأ في القراءة يُعدّ «غير منتهية» كي لا يُطرد مستخدم بسبب عطل وصفي."""
    try:
        mins = int(setting(db, "idle_timeout_min", owner=None) or 0)
    except (TypeError, ValueError):
        return False
    if mins < 10 or time.time() - _SEEN.get(u.id, 0) < SEEN_EVERY:
        return False
    try:
        r = db.query(UserSeen).filter(UserSeen.user_id == u.id).first()
        if r and r.at and r.at < now() - timedelta(minutes=mins):
            u.token = ""                                          # تُنهى الجلسة فعلياً؛ الدخول من جديد يصدر رمزاً جديداً
            db.commit()
            return True
    except Exception:
        db.rollback()
    return False


_SEEN: dict = {}
SEEN_EVERY = 300                                              # ثوانٍ بين تحديثين لآخر ظهور نفس المستخدم (الذاكرة لكل عملية)


def touch_seen(db: Session, u: User) -> None:
    """يسجّل «آخر ظهور». لا يُفشل الطلب أبداً: أي خطأ في الكتابة يُتجاهل (الميزة وصفية فقط)."""
    t = time.time()
    if t - _SEEN.get(u.id, 0) < SEEN_EVERY:
        return
    if len(_SEEN) > 50000:
        _SEEN.clear()
    _SEEN[u.id] = t
    try:
        r = db.query(UserSeen).filter(UserSeen.user_id == u.id).first()
        if r:
            r.at = now()
        else:
            db.add(UserSeen(user_id=u.id, at=now()))
        db.commit()
    except Exception:                                         # noqa: BLE001
        try:
            db.rollback()
        except Exception:                                     # noqa: BLE001
            pass


def need(perm: str):
    def dep(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
        if not has_perm(db, u, perm):
            log(db, "permission_denied", "warn", u, target=perm, detail=request.url.path, request=request)
            raise HTTPException(403, "لا تملك صلاحية هذا الإجراء")
        return u
    return dep


def admin_only(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
    """المعيد/الدكتور صاحب الحساب (وليس الطالب المفوَّض)."""
    if u.role not in STAFF:
        log(db, "permission_denied", "high", u, target="admin", detail=request.url.path, request=request)
        raise HTTPException(403, "هذا الإجراء للمعيد فقط")
    if u.institution_id and u.inst_role not in ("owner", "admin"):
        raise HTTPException(403, "أدوات الإدارة العامة للمؤسسة لمالك المؤسسة ومديرها فقط؛ استخدم بوابة المؤسسة")
    return u


def primary_only(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
    """المعيد الأصل فقط (المزامنة مع اللابتوب والتشخيص العام)."""
    if u.role != "admin":
        raise HTTPException(403, "هذا الإجراء للمعيد الأصل فقط")
    return u


def super_only(request: Request, u: User = Depends(current), db: Session = Depends(get_db)) -> User:
    if u.role != "super":
        log(db, "permission_denied", "high", u, target="super", detail=request.url.path, request=request)
        raise HTTPException(403, "هذا الإجراء لمدير النظام فقط")
    return u


def username_taken(username: str) -> bool:
    """اسم المستخدم فريد على مستوى المنصة كلها (يُفحص بجلسة غير مقيّدة بمعيد)."""
    a = SessionLocal()
    try:
        return a.query(User.id).filter(User.username == username).first() is not None
    finally:
        a.close()


def taken_msg(username: str) -> str:
    """رسالة واضحة لاسم مستخدم مأخوذ مع اقتراح بديل متاح (الاسم فريد على مستوى المنصة كلها؛ البريد يمكن أن يتكرر)."""
    base = username.strip().lower()[:28] or "user"
    for i in range(2, 60):
        cand = f"{base}{i}"
        if not username_taken(cand):
            return f"اسم المستخدم «{username}» مستخدم لدى حساب آخر في المنصة (الأسماء فريدة، أما البريد فيمكن تكراره). جرّب مثلاً: {cand}"
    return f"اسم المستخدم «{username}» مستخدم، اختر اسماً آخر"


def primary_id(db) -> int | None:
    """رقم حساب المعيد الأصل (صاحب بيانات اللابتوب المتزامنة)."""
    a = SessionLocal()
    try:
        r = a.query(User.id).filter(User.role == "admin").order_by(User.id).first()
        return r[0] if r else None
    finally:
        a.close()


_HOST_RE = __import__("re").compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:\d{1,5})?$")


def public_base(request: Request) -> str:
    """أصل الروابط العامة/البريدية: SITE_URL إن ضُبط، وإلا ترويسة Host بعد التحقق الصارم (يمنع حقن المضيف)."""
    if C.SITE_URL:
        h = (request.headers.get("host") or "").strip().lower()
        if h and h != C.SITE_URL.split("://", 1)[-1] and not globals().get("_warned_site"):
            globals()["_warned_site"] = True
            print(f"[تحذير] SITE_URL={C.SITE_URL} يختلف عن النطاق الذي يزوره المستخدمون ({h}): روابط البريد ستفتح على SITE_URL. صحّحه في إعدادات الاستضافة إن كان خاطئاً")
        return C.SITE_URL
    proto = "https" if (C.MODE == "cloud" or request.headers.get("x-forwarded-proto") == "https") else request.url.scheme
    host = (request.headers.get("host") or request.url.netloc).strip().lower()
    if not _HOST_RE.match(host):
        raise HTTPException(400, "تعذّر تحديد عنوان الموقع")
    return f"{proto}://{host}"


def csv_safe(x):
    """يمنع حقن الصيغ في Excel/CSV: نص يبدأ بـ = + - @ أو Tab/CR يُسبق بفاصلة عليا."""
    if isinstance(x, str) and x[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + x
    return x
