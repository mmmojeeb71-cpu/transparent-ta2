import hashlib, hmac, os, secrets

_ALPHA = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
_LEGACY_ITER = 120_000
ITER = max(_LEGACY_ITER, int(os.getenv("PBKDF2_ITER", "210000") or 210000))
MAX_PW = 256                                   # سقف طول كلمة السر (يمنع استنزاف المعالج بكلمات ضخمة)


def _dk(p: str, salt: str, it: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", p[:MAX_PW].encode(), salt.encode(), it).hex()


def hash_pw(p: str, salt: str | None = None, it: int | None = None) -> str:
    """الصيغة الجديدة: p2$<تكرارات>$<ملح>$<ناتج>. الصيغة القديمة <ملح>$<ناتج> (120 ألف) ما زالت تُقبل ثم تُرقّى عند الدخول."""
    salt = salt or secrets.token_hex(16)
    it = it or ITER
    return f"p2${it}${salt}${_dk(p, salt, it)}"


def verify_pw(p: str, stored: str) -> bool:
    try:
        if stored.startswith("p2$"):
            _, it, salt, h = stored.split("$", 3)
            return hmac.compare_digest(_dk(p, salt, int(it)), h)
        salt, h = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(_dk(p, salt, _LEGACY_ITER), h)


def needs_rehash(stored: str) -> bool:
    try:
        return not stored.startswith("p2$") or int(stored.split("$", 2)[1]) < ITER
    except (ValueError, IndexError, AttributeError):
        return True


_DUMMY = hash_pw("x" * 12, "0" * 32)


def burn(p: str) -> None:
    """يستهلك زمن تحقق كامل حين لا يوجد المستخدم، كي لا يُكشف وجود الاسم بقياس زمن الرد."""
    verify_pw(p, _DUMMY)


def gen_password(n: int = 8) -> str:
    return "".join(secrets.choice(_ALPHA) for _ in range(n))
