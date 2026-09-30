import hashlib, hmac, secrets

_ALPHA = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_pw(p: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 120_000).hex()
    return f"{salt}${h}"


def verify_pw(p: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_pw(p, salt), stored)


def gen_password(n: int = 8) -> str:
    return "".join(secrets.choice(_ALPHA) for _ in range(n))
