"""أدوات نقية (بدون مكتبات خارجية): تنظيف الروابط والأسرار وشرح الأخطاء الشبكية بالعربية."""
import re
import socket
import urllib.error

PLACEHOLDERS = ("your-app", "your_app", "yourapp", "example.com", "xxxx", "<", "اسم-موقعك", "اسم_موقعك")


def clean_secret(s: str) -> str:
    """يزيل المسافات والاقتباسات (كلمة سر تطبيق Gmail تُعرض بمسافات: abcd efgh ijkl mnop)."""
    return re.sub(r"\s+", "", (s or "").strip().strip("'\""))


def normalize_url(u: str) -> str:
    """يصلح الأخطاء الشائعة: http// بدل http://، غياب https، شرطة أخيرة، مسارات زائدة مثل /admin."""
    u = (u or "").strip().strip("'\"").strip()
    if not u:
        return ""
    u = re.sub(r"^(https?):?/{0,2}", lambda m: m.group(1) + "://", u, flags=re.I)
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u.lstrip("/")
    m = re.match(r"^(https?://[^/\s?#]+)", u, re.I)
    if not m:
        return ""
    base = m.group(1)
    scheme, host = base.split("://", 1)
    return f"{scheme.lower()}://{host.lower()}"


def url_problem(u: str, want_https: bool = True) -> str:
    """ترجع نصاً عربياً يصف المشكلة، أو '' إن كان الرابط يبدو سليماً."""
    if not u:
        return "الرابط غير مضبوط"
    low = u.lower()
    if any(p in low for p in PLACEHOLDERS):
        return "الرابط ما زال قيمة تجريبية (your-app…). ضع رابط خدمتك الحقيقي من لوحة Render"
    host = low.split("://", 1)[-1]
    if host.startswith(("localhost", "127.", "192.168.", "10.")):
        return "الرابط يشير إلى جهاز محلي وليس إلى الاستضافة"
    if want_https and not low.startswith("https://"):
        return "يجب أن يبدأ الرابط بـ https://"
    if "." not in host:
        return "اسم النطاق غير صالح"
    return ""


def explain_exc(e: Exception, url: str = "") -> str:
    """رسالة عربية مفهومة لأخطاء الاتصال بالاستضافة."""
    if isinstance(e, urllib.error.HTTPError):
        c = e.code
        if c == 404:
            return ("404: العنوان غير موجود. إما أن CLOUD_URL غير صحيح (أو تجريبي)، أو أن الخدمة على Render "
                    "ليست هذا الكود، أو أنها لم تُنشر بنجاح بعد")
        if c == 401:
            return "401: مفتاح SYNC_API_KEY مختلف بين اللابتوب والاستضافة"
        if c == 403:
            return "403: الاستضافة ليست بوضع cloud. اضبط APP_MODE=cloud على Render"
        if c == 503:
            return "503: الخدمة نائمة أو قيد التشغيل أو SYNC_API_KEY غير مضبوط على الاستضافة. أعد المحاولة بعد دقيقة"
        if c in (502, 504):
            return f"{c}: الخدمة على Render نائمة أو متوقفة. افتح الموقع في المتصفح وانتظر دقيقة ثم أعد المحاولة"
        return f"HTTP {c}: {e.reason}"
    if isinstance(e, urllib.error.URLError):
        r = getattr(e, "reason", e)
        if isinstance(r, socket.gaierror):
            return "تعذّر العثور على النطاق (DNS): تحقق من CLOUD_URL ومن اتصال الإنترنت"
        if isinstance(r, (socket.timeout, TimeoutError)):
            return "انتهت مهلة الاتصال: الخدمة نائمة أو الإنترنت بطيء. افتح الموقع ثم أعد المحاولة"
        return f"تعذّر الاتصال: {r}"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "انتهت مهلة الاتصال: الخدمة نائمة أو الإنترنت بطيء"
    if isinstance(e, socket.gaierror):
        return "تعذّر العثور على النطاق (DNS): تحقق من الرابط ومن الإنترنت"
    return str(e)[:200]
