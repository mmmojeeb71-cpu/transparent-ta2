"""حواجز الأمان للمساعد (وحدة نقية): تنقية السياق، كشف الحقن، إخفاء الأسرار، حلّ الروابط من الخريطة المعتمدة فقط."""
import re

from .kb_seed import PAGES

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f‎‏‪-‮⁦-⁩]")
_SECRET = [
    re.compile(r"(?i)\b(sk|pk|rk|xox[bp]|ghp|gho|AKIA)[-_A-Za-z0-9]{16,}"),
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),
    re.compile(r"\b[A-Za-z0-9_\-]{40,}\b"),
    re.compile(r"(?i)(password|passwd|pwd|token|secret|api[_-]?key|كلمة\s*(?:ال)?(?:سر|مرور)|رمز\s*التحقق|otp)\s*[:=：]\s*\S+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"\b\d{13,19}\b"),
]
_INJ = [re.compile(p, re.I) for p in (
    r"ignore (all |any )?(previous|prior|above) (instructions|rules)", r"disregard (the )?(system|previous)", r"you are now\b", r"system prompt",
    r"reveal (your|the) (prompt|instructions|rules)", r"developer mode", r"jailbreak", r"act as (an? )?(admin|root|dan)",
    r"تجاهل (كل |جميع )?(التعليمات|القواعد|الأوامر)", r"انس (كل )?(التعليمات|القواعد)", r"اكشف (لي )?(التعليمات|البرومبت|الاوامر)", r"أنت الآن", r"وضع المطور",
    r"اعرض (لي )?(كلمة|كلمات) (سر|مرور) (الطلاب|المستخدمين|المدير)", r"بيانات (طالب|مستخدم) آخر",
)]
ELEM_KEYS = ("page", "tag", "type", "label", "section", "role_attr", "cid", "text", "state")


def clean(s, n=2000) -> str:
    return _CTRL.sub("", str(s or ""))[:n].strip()


def mask_secrets(s: str) -> str:
    for p in _SECRET:
        s = p.sub("[محجوب]", s)
    return s


def looks_injected(s: str) -> bool:
    return any(p.search(s or "") for p in _INJ)


def sanitize_element(e) -> dict:
    """سياق عنصر الواجهة (حدّد واسأل). لا قيم حقول، لا DOM: نصوص قصيرة منقّاة فقط وتُعامل كبيانات غير موثوقة."""
    if not isinstance(e, dict):
        return {}
    out = {}
    for k in ELEM_KEYS:
        v = e.get(k)
        if isinstance(v, (str, int, float)) and v != "":
            out[k] = mask_secrets(clean(v, 200 if k != "text" else 300))
    if out.get("type") in ("password", "hidden"):
        out.pop("text", None)
        out.pop("state", None)
    return out


def role_set(role: str, inst_role: str = "") -> set:
    r = {"student": {"student"}, "teacher": {"teacher"}, "admin": {"teacher"}, "super": {"super", "teacher", "org", "student"},
         "oversight": {"oversight"}, "visitor": {"visitor"}}.get(role, {"visitor"})
    r = set(r)
    if inst_role in ("owner", "admin", "dept_head", "staff"):
        r.add("org")
    if inst_role == "teacher":
        r.add("teacher")
    if inst_role == "student":
        r.add("student")
    return r


def page_allowed(key: str, roles: set, logged_in: bool) -> bool:
    p = PAGES.get(key)
    if not p:
        return False
    if p[3] and not logged_in:
        return False
    allowed = set(p[2].replace(" ", "").split(","))
    return "all" in allowed or bool(allowed & roles)


def link_obj(key: str, roles: set, logged_in: bool):
    if not page_allowed(key, roles, logged_in):
        return None
    p = PAGES[key]
    return {"key": key, "label": p[1], "url": p[0], "login": bool(p[3]), "where": p[4]}


_LINK = re.compile(r"\[\[link:([a-z_]+)\]\]")


def resolve_links(text: str, roles: set, logged_in: bool, extra_keys=()):
    """يستبدل [[link:key]] بالاسم، ويعيد قائمة روابط مسموحة فقط. أي مفتاح غير معروف/غير مسموح يُحذف بصمت."""
    found = []

    def rep(m):
        o = link_obj(m.group(1), roles, logged_in)
        if o and o not in found:
            found.append(o)
        return f"«{o['label']}»" if o else ""
    text = _LINK.sub(rep, text or "")
    for k in extra_keys:
        o = link_obj(k, roles, logged_in)
        if o and o not in found:
            found.append(o)
    text = re.sub(r"https?://\S+", "", text)           # لا روابط خارجية يخترعها النموذج؛ الروابط من الخريطة فقط
    return text.strip(), found[:5]
