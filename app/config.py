import os
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

SITE_NAME = "Transparent TA"
VERSION = "2.0"
MODE = os.getenv("APP_MODE", "local").lower()          # local | cloud
(BASE / "data").mkdir(exist_ok=True)
UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
FONT_DIR = Path(__file__).resolve().parent / "fonts"

_db = os.getenv("DATABASE_URL", "").strip()
if _db.startswith("postgres://"):
    _db = _db.replace("postgres://", "postgresql://", 1)
DATABASE_URL = _db or f"sqlite:///{BASE / 'data' / ('local.db' if MODE == 'local' else 'cloud.db')}"

ADMIN_USER = os.getenv("ADMIN_USER", "admin").lower()
ADMIN_PASS = os.getenv("ADMIN_PASS", "ChangeMe123")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip()
ADMIN_ALERT_EMAIL = os.getenv("ADMIN_ALERT_EMAIL", "").strip()     # يستلم تنبيهات الاحتيال والأمان
SYNC_API_KEY = os.getenv("SYNC_API_KEY", "change-me")
CLOUD_URL = os.getenv("CLOUD_URL", "").rstrip("/")
SITE_URL = os.getenv("SITE_URL", "")
LOCAL_URL = os.getenv("LOCAL_URL", "http://192.168.137.1:8000")
HOTSPOT_SSID = os.getenv("HOTSPOT_SSID", "")
REQUIRE_ATT = os.getenv("REQUIRE_ATTENDANCE_FOR_QUIZ", "1") == "1"
TZ_OFFSET_HOURS = float(os.getenv("TZ_OFFSET_HOURS", "3") or 3)     # فرق التوقيت عن UTC للعرض في التقارير
ORG_NAME = os.getenv("ORG_NAME", "")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
