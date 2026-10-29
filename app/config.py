import os
from pathlib import Path
from dotenv import load_dotenv
from .netutil import clean_secret, normalize_url, url_problem

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

VERSION = "3.0"
SITE_NAME = "Transparent TA"
MODE = os.getenv("APP_MODE", "local").strip().lower()          # local | cloud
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
LOCAL_URL = os.getenv("LOCAL_URL", "http://192.168.137.1:8000").strip()
HOTSPOT_SSID = os.getenv("HOTSPOT_SSID", "")
REQUIRE_ATT = os.getenv("REQUIRE_ATTENDANCE_FOR_QUIZ", "1").strip() in ("1", "true", "True")

SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = clean_secret(os.getenv("SMTP_PASS", ""))
SMTP_FROM = os.getenv("SMTP_FROM", "").strip()
BREVO_API_KEY = clean_secret(os.getenv("BREVO_API_KEY", ""))   # بريد عبر HTTPS (يعمل على Render المجاني)
MAIL_FROM_EMAIL = os.getenv("MAIL_FROM_EMAIL", "").strip()
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", SITE_NAME).strip()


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
    if MODE == "cloud" and not SUPER_PASS:
        w.append("SUPER_PASS غير مضبوط: لن يوجد حساب «مدير النظام» (لوحة /super للتسجيل والإعلانات). ضع SUPER_USER و SUPER_PASS")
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
    has_brevo = bool(BREVO_API_KEY and MAIL_FROM_EMAIL)
    has_smtp = bool(SMTP_HOST and SMTP_USER and SMTP_PASS)
    if not has_brevo and not has_smtp:
        w.append("البريد غير مضبوط: لن تُرسل أي رسالة (ضع BREVO_API_KEY+MAIL_FROM_EMAIL أو إعدادات SMTP)")
    elif MODE == "cloud" and not has_brevo:
        w.append("البريد على الاستضافة عبر SMTP لن يعمل: Render المجاني يحجب المنافذ 25/465/587. استخدم BREVO_API_KEY")
    return w
