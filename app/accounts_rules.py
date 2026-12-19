"""قواعد صرفة لبريد الطالب وتذكّر الجهاز (بلا قاعدة بيانات) — قابلة للاختبار."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

MAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s]{2,}$")
CODE_TTL_MIN = 15
COOLDOWN_S = 60
MAX_ATTEMPTS = 5
MAX_SENDS_PER_HOUR = 5
REMEMBER_DAYS = 30
MODES = ("code", "link", "both")


def norm_email(e: str) -> str:
    return (e or "").strip().lower()[:190]


def valid_email(e: str) -> bool:
    return bool(MAIL_RE.match(e)) and ".." not in e and not e.endswith(".")


def new_code() -> str:
    return f"{secrets.randbelow(10000):04d}"


def code_hash(secret: str, user_id: int, code: str) -> str:
    """رمز من 4 أرقام: يُجزَّأ بـ HMAC مرتبطاً بالحساب (فضاؤه صغير، لذا الحماية الفعلية هي حد المحاولات)."""
    return hmac.new(secret.encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def tok_hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def mode_of(v: str) -> str:
    return v if v in MODES else "code"


def cooldown_left(sent_at, now: datetime) -> int:
    if not sent_at:
        return 0
    return max(0, int(COOLDOWN_S - (now - sent_at).total_seconds()))


def code_ok(stored_hash: str, secret: str, user_id: int, code: str) -> bool:
    c = re.sub(r"\D", "", code or "")
    return len(c) == 4 and bool(stored_hash) and hmac.compare_digest(stored_hash, code_hash(secret, user_id, c))


def attempt_state(attempts: int, exp, now: datetime) -> str:
    """valid | locked | expired"""
    if exp is None or exp < now:
        return "expired"
    if attempts >= MAX_ATTEMPTS:
        return "locked"
    return "valid"


def mask_email(e: str) -> str:
    if "@" not in e:
        return ""
    a, d = e.split("@", 1)
    return (a[:2] + "***" if len(a) > 2 else a[:1] + "***") + "@" + d


def remember_expiry(now: datetime) -> datetime:
    return now + timedelta(days=REMEMBER_DAYS)


def status_of(user_email: str, pending: str, vemail) -> str:
    """none | pending | verified | needs_update"""
    if vemail:
        return "pending" if pending and pending != vemail else "verified"
    if pending:
        return "pending"
    return "needs_update" if user_email else "none"
