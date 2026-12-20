"""روابط الخوادم الاحتياطية (mirrors): تحقق وتنظيف نقي. كلها https بلا مستخدم/منفذ غريب/مسار/استعلام؛ حد 10."""
import re
from urllib.parse import urlsplit

MAX_MIRRORS = 10
_HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


def norm_url(u: str):
    """يرجع (الأصل المنظَّف أو None، سبب الرفض)."""
    u = (u or "").strip()
    if not u:
        return None, "فارغ"
    if "://" not in u:
        u = "https://" + u
    try:
        p = urlsplit(u)
        port = p.port
    except ValueError:
        return None, "رابط غير صالح"
    if p.scheme != "https":
        return None, "يجب أن يبدأ بـ https://"
    if p.username or p.password:
        return None, "لا يُسمح ببيانات دخول داخل الرابط"
    if p.query or p.fragment or p.path not in ("", "/"):
        return None, "ضع عنوان الموقع فقط بلا مسار (مثل https://example.onrender.com)"
    host = (p.hostname or "").lower()
    if not _HOST.match(host):
        return None, "اسم النطاق غير صالح"
    if port not in (None, 443):
        return None, "المنفذ غير مدعوم"
    return "https://" + host, ""


def parse_mirrors(text: str):
    """نص بسطر لكل رابط (أو فواصل) ← (قائمة نظيفة بلا تكرار بالترتيب، قائمة أخطاء [(السطر، السبب)])."""
    out, errs = [], []
    for raw in re.split(r"[\n,;\s]+", text or ""):
        if not raw.strip():
            continue
        n, why = norm_url(raw)
        if n is None:
            errs.append((raw[:80], why))
        elif n not in out:
            out.append(n)
    if len(out) > MAX_MIRRORS:
        errs.append(("", f"الحد الأقصى {MAX_MIRRORS} روابط"))
        out = out[:MAX_MIRRORS]
    return out, errs
