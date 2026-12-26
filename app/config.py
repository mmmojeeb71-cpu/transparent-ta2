import os
from pathlib import Path
from dotenv import load_dotenv
from .netutil import clean_secret, normalize_url, url_problem

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

VERSION = "10.9.18"
BILLING_SECRETS = os.getenv("BILLING_WEBHOOK_SECRETS", "").strip()          # JSON: {"generic":"...","stripe":"whsec_..."} — لا تُخزَّن في القاعدة
TENANT_STRICT = os.getenv("TENANT_STRICT", "1").strip() != "0"     # يمنع كتابة أي سجل يخص مستأجراً آخر من جلسة مستأجر (دفاع في العمق)
SITE_NAME = "Transparent TA"
MODE = os.getenv("APP_MODE", "local").strip().lower()          # local | cloud
TRUSTED_PROXIES = int(os.getenv("TRUSTED_PROXIES", "1") or 0)  # عدد الوكلاء الموثوقين أمام التطبيق (Render/Cloudflare=1؛ 0 = تجاهل X-Forwarded-For)
SESSION_DAYS = float(os.getenv("SESSION_DAYS", "90") or 0)     # مدة الجلسة المنزلقة بالأيام من آخر ظهور (0 = بلا انتهاء)
(BASE / "data").mkdir(exist_ok=True)
UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

_db = os.getenv("DATABASE_URL", "").strip().strip("'\"")
if _db.startswith("postgres://"):
    _db = _db.replace("postgres://", "postgresql://", 1)
DATABASE_URL = _db or f"sqlite:///{BASE / 'data' / ('local.db' if MODE == 'local' else 'cloud.db')}"

ADMIN_USER = os.getenv("ADMIN_USER", "admin").strip().lower()
ADMIN_PASS = os.getenv("ADMIN_PASS", "ChangeMe123")
ADMIN_EMAIL = (os.getenv("ADMIN_EMAIL") or os.getenv("RECIPIENT_EMAIL") or "").strip().lower()
ALERT_RECIPIENT = (os.getenv("RECIPIENT_EMAIL") or "").strip().lower()      # بريد استقبال التنبيهات الأمنية
NOTIFY = os.getenv("EMAIL_NOTIFICATIONS_ENABLED", "True").strip().lower() in ("1", "true", "yes", "on")
# مدير النظام الكامل (حساب منفصل عن المعيد الأصل): يُنشأ على الاستضافة فقط عند ضبط SUPER_PASS
SUPER_USER = os.getenv("SUPER_USER", "owner").strip().lower()
SUPER_PASS = os.getenv("SUPER_PASS", "")
SUPER_EMAIL = (os.getenv("SUPER_EMAIL") or os.getenv("ADMIN_EMAIL") or "").strip().lower()
# مفتاح داخلي لاشتقاق رموز التحضير المتغيّرة (يُشتق من أسرارك إن لم يُضبط)
APP_SECRET = clean_secret(os.getenv("APP_SECRET", "")) or (os.getenv("SYNC_API_KEY", "") + "|" + os.getenv("ADMIN_PASS", "") + "|ttA")
SYNC_API_KEY = clean_secret(os.getenv("SYNC_API_KEY", "change-me"))
CLOUD_URL = normalize_url(os.getenv("CLOUD_URL", ""))
SITE_URL = normalize_url(os.getenv("SITE_URL", ""))
# تكامل الإرسال الرسمي للإضافة الجماعية (المفاتيح على الخادم فقط، لا في قاعدة البيانات ولا في الواجهة)
WA_TOKEN = clean_secret(os.getenv("WA_TOKEN", ""))                  # WhatsApp Business Platform (Cloud API): رمز الوصول الدائم
WA_PHONE_ID = os.getenv("WA_PHONE_ID", "").strip()                  # معرّف رقم الهاتف في Meta
TG_BOT_TOKEN = clean_secret(os.getenv("TG_BOT_TOKEN", ""))          # رمز بوت تيليجرام من @BotFather
TG_BOT_USERNAME = os.getenv("TG_BOT_USERNAME", "").strip().lstrip("@")
CONTENT_DATE = os.getenv("CONTENT_DATE", "2026-11-22")                      # تاريخ آخر تحديث فعلي للمحتوى في خريطة الموقع (لا تاريخ اليوم)
LOCAL_URL = os.getenv("LOCAL_URL", "http://192.168.137.1:8000").strip()
HOTSPOT_SSID = os.getenv("HOTSPOT_SSID", "")
REQUIRE_ATT = os.getenv("REQUIRE_ATTENDANCE_FOR_QUIZ", "1").strip() in ("1", "true", "True")

# الدخول الاجتماعي (يُفعَّل كل مزوّد بوجود معرّفه وسرّه؛ راجع docs/SOCIAL_LOGIN.md)
OAUTH_GOOGLE_ID = os.getenv("OAUTH_GOOGLE_ID", "").strip()
OAUTH_GOOGLE_SECRET = clean_secret(os.getenv("OAUTH_GOOGLE_SECRET", ""))
OAUTH_GITHUB_ID = os.getenv("OAUTH_GITHUB_ID", "").strip()
OAUTH_GITHUB_SECRET = clean_secret(os.getenv("OAUTH_GITHUB_SECRET", ""))
OAUTH_MICROSOFT_ID = os.getenv("OAUTH_MICROSOFT_ID", "").strip()
OAUTH_MICROSOFT_SECRET = clean_secret(os.getenv("OAUTH_MICROSOFT_SECRET", ""))
OAUTH_APPLE_ID = os.getenv("OAUTH_APPLE_ID", "").strip()          # Services ID
OAUTH_APPLE_TEAM = os.getenv("OAUTH_APPLE_TEAM", "").strip()
OAUTH_APPLE_KEYID = os.getenv("OAUTH_APPLE_KEYID", "").strip()
OAUTH_APPLE_KEY = clean_secret(os.getenv("OAUTH_APPLE_KEY", ""))   # محتوى ملف .p8 (استبدل أسطره الجديدة بـ \n)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = clean_secret(os.getenv("SMTP_PASS", ""))
SMTP_FROM = os.getenv("SMTP_FROM", "").strip()
BREVO_API_KEY = clean_secret(os.getenv("BREVO_API_KEY", ""))   # بريد عبر HTTPS (يعمل على Render المجاني)
MAIL_FROM_EMAIL = os.getenv("MAIL_FROM_EMAIL", "").strip()
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", SITE_NAME).strip()

# ───────── التوسع (v6): كلها اختيارية؛ بدونها يعمل النظام كما كان على عملية واحدة
REDIS_URL = os.getenv("REDIS_URL", "").strip()                   # كاش وحدود معدل مشتركة بين الخوادم
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10") or 10)
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "20") or 20)
UPLOADS_S3 = os.getenv("UPLOADS_S3", "").strip()                    # JSON: {"endpoint","bucket","key","secret","region","prefix"} لتخزين الملفات خارج الخادم
RUN_WORKER = os.getenv("RUN_WORKER", "1").strip() in ("1", "true", "True")   # 0 على خوادم الويب عند تشغيل عامل مستقل

# ───────── النسخ الاحتياطي المتعدد (v6)
BACKUP_ENABLED = os.getenv("BACKUP_ENABLED", "1").strip() in ("1", "true", "True")
BACKUP_EVERY_HOURS = float(os.getenv("BACKUP_EVERY_HOURS", "24") or 24)
BACKUP_PASSPHRASE = clean_secret(os.getenv("BACKUP_PASSPHRASE", ""))
BACKUP_DIRS = [d.strip() for d in os.getenv("BACKUP_DIRS", "").split(",") if d.strip()]     # مجلدات إضافية (قرص خارجي/مثبّت)
BACKUP_S3 = os.getenv("BACKUP_S3", "").strip()                    # JSON: قائمة وجهات متوافقة مع S3 (R2/B2/Wasabi/AWS)
BACKUP_INCLUDE_UPLOADS = os.getenv("BACKUP_INCLUDE_UPLOADS", "1").strip() in ("1", "true", "True")
BACKUP_KEEP_DAILY = int(os.getenv("BACKUP_KEEP_DAILY", "7") or 7)
BACKUP_KEEP_WEEKLY = int(os.getenv("BACKUP_KEEP_WEEKLY", "4") or 4)
BACKUP_KEEP_MONTHLY = int(os.getenv("BACKUP_KEEP_MONTHLY", "6") or 6)


def warnings_scale() -> list[str]:
    w = []
    if MODE == "cloud" and not REDIS_URL:
        w.append("REDIS_URL غير مضبوط: حدود المعدل والكاش محلية لكل عملية. مطلوب عند تشغيل أكثر من عملية/خادم")
    ext = (os.getenv("SUPABASE_URL") and (os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SECRET_KEY"))) or UPLOADS_S3 or os.getenv("S3_BUCKET")
    if MODE == "cloud" and not ext:
        w.append("لا يوجد مزوّد تخزين خارجي: صور المؤسسات والملفات المرفوعة على قرص الخادم وستُحذف عند إعادة بناء الاستضافة. اضبط SUPABASE_URL و SUPABASE_SERVICE_KEY (docs/STORAGE.md)")
    return w


def warnings() -> list[str]:
    """مشاكل إعداد واضحة تُعرض في لوحة المعيد وفي سجل التشغيل."""
    w = []
    if MODE not in ("local", "cloud"):
        w.append(f"APP_MODE='{MODE}' غير صالح: يجب أن يكون local أو cloud")
    if SYNC_API_KEY in ("", "change-me") or len(SYNC_API_KEY) < 16:
        w.append("SYNC_API_KEY غير مضبوط أو قصير (استخدم 24 حرفاً عشوائياً على الأقل، ونفسه في اللابتوب والاستضافة)")
    weak = len(ADMIN_PASS) < 10 or ADMIN_PASS.lower() in ("changeme123", "123456", "12345678", "admin", "admin123", "password")
    if weak and MODE == "cloud":
        w.append("ADMIN_PASS على الاستضافة ضعيفة (أقل من 10 أحرف أو شائعة) — الموقع علني على الإنترنت، استخدم كلمة سر قوية")
    if MODE == "cloud" and not clean_secret(os.getenv("APP_SECRET", "")):
        w.append("APP_SECRET غير مضبوط على الاستضافة: رموز التحضير ومفتاح تشفير النسخ يُشتقان من قيم افتراضية/قابلة للتخمين. ضع APP_SECRET عشوائياً (32 حرفاً+) قبل الإطلاق")
    if MODE == "cloud" and TRUSTED_PROXIES < 1:
        w.append("TRUSTED_PROXIES=0 على الاستضافة: كل الطلبات ستُحتسب من عنوان الوكيل نفسه فيتشارك الجميع حدود المعدل")
    if MODE == "cloud" and not SITE_URL:
        w.append("SITE_URL غير مضبوط: روابط البريد ستُبنى من ترويسة Host الواردة. اضبطه لمنع حقن المضيف")
    if MODE == "cloud" and not SUPER_PASS:
        w.append("SUPER_PASS غير مضبوط: لن يوجد حساب «مدير النظام» (لوحة /super لإدارة المنصة). ضع SUPER_USER و SUPER_PASS")
    elif MODE == "cloud" and (len(SUPER_PASS) < 12):
        w.append("SUPER_PASS قصيرة: استخدم 12 حرفاً على الأقل لحساب مدير النظام")
    if MODE == "local":
        p = url_problem(CLOUD_URL)
        if p:
            w.append(f"CLOUD_URL: {p} — المزامنة لن تعمل حتى يُصحَّح")
    if MODE == "cloud" and DATABASE_URL.startswith("sqlite"):
        w.append("DATABASE_URL فارغ على الاستضافة: ستُمسح البيانات عند كل إعادة تشغيل. ضع رابط Neon")
    if SITE_URL and url_problem(SITE_URL, want_https=(MODE == "cloud")):
        w.append(f"SITE_URL: {url_problem(SITE_URL, want_https=False)}")
    if BACKUP_ENABLED and not BACKUP_PASSPHRASE:
        w.append("BACKUP_PASSPHRASE غير مضبوط: النسخ الاحتياطية ستُشفَّر بمفتاح مشتق من APP_SECRET؛ ضع عبارة سر مستقلة واحفظها خارج الخادم وإلا تستحيل الاستعادة عند ضياعها")
    if BACKUP_ENABLED and MODE == "cloud" and not BACKUP_S3 and not BACKUP_DIRS:
        w.append("النسخ الاحتياطي على قرص الخادم فقط (يضيع مع الخادم المجاني): أضف وجهة خارجية BACKUP_S3 (Cloudflare R2 مجاني حتى 10GB)")
    has_brevo = bool(BREVO_API_KEY and MAIL_FROM_EMAIL)
    has_smtp = bool(SMTP_HOST and SMTP_USER and SMTP_PASS)
    if not has_brevo and not has_smtp:
        w.append("البريد غير مضبوط: لن تُرسل أي رسالة (ضع BREVO_API_KEY+MAIL_FROM_EMAIL أو إعدادات SMTP)")
    elif MODE == "cloud" and not has_brevo:
        w.append("البريد على الاستضافة عبر SMTP لن يعمل: Render المجاني يحجب المنافذ 25/465/587. استخدم BREVO_API_KEY")
    return w

