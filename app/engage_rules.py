"""قواعد روابط الإعلانات (نقية). الرابط الداخلي لا يبدأ بـ // أبداً (يمنع التحويل لموقع خارجي) والخارجي http(s) فقط."""
import re

EXT = re.compile(r"^https?://[^\s<>\"']{3,300}$")
INT = re.compile(r"^/(?!/)[A-Za-z0-9_\-/#?=&.]{0,120}$")


def internal_ok(u: str) -> bool:
    return bool(INT.match(u or ""))


def link_ok(u: str) -> bool:
    return bool(EXT.match(u or "") or INT.match(u or ""))
