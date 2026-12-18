"""قواعد تغيير اسم المستخدم (نقية): مرتان كحد أقصى بينهما 14 يوماً على الأقل، بنفس صيغة التسجيل."""
import re
from datetime import timedelta

USER_RE = re.compile(r"^[a-z0-9_.]{3,32}$")
MAX_CHANGES = 2
GAP_DAYS = 14
RESERVED = {"admin", "root", "super", "support", "system", "administrator", "null", "none"}


def normalize(v) -> str:
    return str(v or "").strip().lower()


def status(count: int, last_at, ref) -> dict:
    """used/left وأقرب موعد للتغيير القادم (None = الآن). المنطق وحده، بلا قاعدة بيانات."""
    left = max(0, MAX_CHANGES - int(count))
    nxt = None
    if left and last_at and ref < last_at + timedelta(days=GAP_DAYS):
        nxt = last_at + timedelta(days=GAP_DAYS)
    return {"used": int(count), "left": left, "next_at": nxt}


def check(count: int, last_at, ref, old: str, new: str):
    """(ok, رسالة). لا يفحص تفرّد الاسم (هذا في الخادم)."""
    new, old = normalize(new), normalize(old)
    if not USER_RE.match(new):
        return False, "اسم المستخدم: 3–32 حرفاً إنجليزياً صغيراً أو أرقاماً أو _ أو ."
    if new == old:
        return False, "هذا هو اسم المستخدم الحالي"
    if new in RESERVED:
        return False, "اسم المستخدم هذا محجوز"
    s = status(count, last_at, ref)
    if not s["left"]:
        return False, f"استنفدت مرات التغيير ({MAX_CHANGES}). تواصل مع المعيد إن احتجت تغييراً إضافياً"
    if s["next_at"]:
        d = max(1, -(-int((s["next_at"] - ref).total_seconds()) // 86400))
        return False, f"يمكنك التغيير مجدداً بعد {d} يوم (الفاصل {GAP_DAYS} يوماً بين التغييرين)"
    return True, ""
