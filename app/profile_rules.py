"""قواعد الملف الشخصي (نقية، بلا اعتماديات)."""
import re

from .filetype import sniff

MAX_BIO = 200
MAX_AVATAR = 600_000
AVATAR_TYPES = {"jpg", "png", "webp"}


def clean_bio(s: str) -> str:
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f‪-‮⁦-⁩]", "", s or "")   # محارف تحكم وانعكاس اتجاه خادعة
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:MAX_BIO]


def check_avatar(data: bytes):
    """يعيد (ext, None) أو (None, سبب الرفض بالعربية). المحتوى الفعلي هو الحَكَم لا الامتداد."""
    if not data:
        return None, "الملف فارغ"
    if len(data) > MAX_AVATAR:
        return None, "الصورة كبيرة؛ الحد الأقصى 600KB (تُصغَّر تلقائياً من المتصفح)"
    k = sniff(data)
    if k not in AVATAR_TYPES:
        return None, "الصورة يجب أن تكون JPG أو PNG أو WEBP"
    return k, None


def match_query(q: str) -> str:
    q = re.sub(r"\s+", " ", (q or "").strip().lower())
    return q[:40]
