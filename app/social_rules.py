"""قواعد التواصل الاجتماعي (نقية بلا اعتماديات): الصداقة، الرسائل، المجموعات، محادثة المعيد.
كل قرار هنا قابل للاختبار منفرداً؛ الراوتر يستدعيها ثم يطبّق النتيجة على قاعدة البيانات."""
import re

MSG_MAX = 1000
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]")      # محارف تحكم وانعكاس اتجاه خادعة
LINK = re.compile(r"(https?://|www\.|[a-z0-9-]+\.(com|net|org|io|me|ly|app|co|info|xyz|ye)\b)", re.I)

TEACHER_STATUSES = ("new", "replying", "answered", "closed")
TEACHER_STATUS_AR = {"new": "جديدة", "replying": "قيد الرد", "answered": "تم الرد", "closed": "مغلقة"}
GROUP_PRIVACY = ("public", "invite", "private")          # عامة: انضمام مباشر • بالدعوة: ظاهرة وبطلب موافقة • خاصة: مخفية وبإضافة من المشرف
GROUP_ROLES = ("owner", "mod", "member")
REPORT_KINDS = ("message", "user", "group")
CREATE_MODES = ("none", "teachers", "students")
TEACHER_MODES = ("open", "closed", "hours")


def pair_key(a, b) -> str:
    lo, hi = sorted((int(a), int(b)))
    return f"{lo}-{hi}"


def clamp(v, lo: int, hi: int, default: int) -> int:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def choice(v, allowed, default):
    v = (v or "").strip().lower() if isinstance(v, str) else v
    return v if v in allowed else default


def clean_msg(s, maxlen: int = MSG_MAX) -> str:
    s = CTRL.sub("", s or "")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:max(1, maxlen)]


def clean_text(s, maxlen: int) -> str:
    return re.sub(r"\s+", " ", CTRL.sub("", s or "")).strip()[:maxlen]


def valid_group_name(s):
    """يعيد (الاسم المنظَّف، None) أو (None، سبب)."""
    n = clean_text(s, 40)
    if len(n) < 3:
        return None, "اسم المجموعة قصير (3 أحرف على الأقل)"
    return n, None


def has_link(s: str) -> bool:
    return bool(LINK.search(s or ""))


def request_decision(row_status, requested_by_me: bool, age_s: float, cooldown: int = 86400) -> str:
    """قرار طلب صداقة جديد حسب السجل السابق بين الطرفين.
    create | reopen | accept (طلب متبادل: ندمجه بقبول) | err:<سبب>"""
    if row_status is None:
        return "create"
    if row_status == "accepted":
        return "err:أنتما صديقان بالفعل"
    if row_status == "pending":
        return "err:طلبك ما زال قيد الانتظار" if requested_by_me else "accept"
    if row_status == "declined" and requested_by_me and age_s < cooldown:
        return "err:لا يمكن إعادة إرسال الطلب قبل مرور 24 ساعة على رفضه"
    return "reopen"                                                     # declined (من الجهة الأخرى/بعد المهلة) أو canceled


def friend_action_ok(status: str, actor_is_receiver: bool, actor_is_sender: bool, action: str) -> bool:
    """accept/decline للمستلم فقط وهو معلّق؛ cancel للمرسل فقط وهو معلّق."""
    if status != "pending":
        return False
    if action in ("accept", "decline"):
        return actor_is_receiver
    if action == "cancel":
        return actor_is_sender
    return False


def _mins(t: str):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", t or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h < 24 and mi < 60 else None


def parse_hours(spec: str):
    """«09:00-12:00,16:00-20:00» ← [(540,720),(960,1200)]. تُتجاهل الأجزاء غير الصالحة."""
    out = []
    for part in (spec or "").split(","):
        a, _, b = part.partition("-")
        x, y = _mins(a), _mins(b)
        if x is not None and y is not None and x != y:
            out.append((x, y))
    return out


def in_hours(spec: str, minutes_now: int) -> bool:
    """هل الآن ضمن أوقات التواصل؟ بلا أوقات صالحة = مغلق (الأحوط). يدعم عبور منتصف الليل (22:00-02:00)."""
    for x, y in parse_hours(spec):
        if (x < y and x <= minutes_now < y) or (x > y and (minutes_now >= x or minutes_now < y)):
            return True
    return False


def teacher_gate(mode: str, hours_spec: str, minutes_now: int):
    """هل يستطيع الطالب مراسلة المعيد الآن؟ يعيد (مسموح، سبب عند المنع)."""
    if mode == "open":
        return True, ""
    if mode == "hours":
        if in_hours(hours_spec, minutes_now):
            return True, ""
        return False, "التواصل مع المعيد متاح في أوقات محددة فقط" + (f": {hours_spec}" if parse_hours(hours_spec) else "")
    return False, "التواصل الخاص مع المعيد مغلق حالياً"


def next_teacher_status(cur: str, sender_is_staff: bool) -> str:
    """رسالة الطالب تعيد المحادثة «جديدة» (حتى لو كانت مغلقة)، ورد المعيد يجعلها «تم الرد»."""
    return "answered" if sender_is_staff else "new"


def can_create_group(mode: str, is_staff: bool, owned: int, max_owned: int):
    if is_staff:
        return True, ""
    if mode != "students":
        return False, "إنشاء المجموعات غير متاح للطلاب حالياً"
    if owned >= max_owned:
        return False, f"بلغت الحد الأقصى لمجموعاتك ({max_owned})"
    return True, ""


def can_send_group(send_perm: str, role: str, is_staff: bool) -> bool:
    return send_perm != "mods" or role in ("owner", "mod") or is_staff


def can_manage(role: str) -> bool:
    return role in ("owner", "mod")


def role_change_ok(actor_role: str, target_role: str, new_role: str) -> bool:
    """المالك وحده يرقّي/يخفّض المشرفين، ولا يُمسّ المالك."""
    if target_role == "owner" or new_role not in ("mod", "member"):
        return False
    return actor_role == "owner"


def remove_ok(actor_role: str, target_role: str) -> bool:
    """المشرف يزيل الأعضاء فقط؛ المالك يزيل الأعضاء والمشرفين؛ لا أحد يزيل المالك."""
    if target_role == "owner":
        return False
    if actor_role == "owner":
        return True
    return actor_role == "mod" and target_role == "member"


def delete_msg_ok(is_sender: bool, role: str, kind: str, is_staff: bool) -> bool:
    if is_sender:
        return True
    if kind == "group":
        return role in ("owner", "mod")
    if kind in ("community", "teacher"):
        return is_staff
    return False                                                         # المحادثة الخاصة بين صديقين: صاحب الرسالة فقط


def preview(s: str, n: int = 60) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"
