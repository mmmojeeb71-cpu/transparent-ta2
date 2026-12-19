"""قواعد صرفة للبنرات المتعددة والفيديو الإعلاني (بلا قاعدة بيانات) — قابلة للاختبار."""
import re
from datetime import datetime

ANIMS = ("fade", "slide", "none")
STATUSES = ("published", "paused", "draft")
VIDEO_EXT = ("mp4", "webm")
_YT = re.compile(r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:[^#]*&)?v=|embed/|shorts/)|youtu\.be/)([\w-]{11})(?:[?&#/].*)?$", re.I)
_VM = re.compile(r"^https?://(?:www\.)?vimeo\.com/(?:video/)?(\d{6,12})(?:[/?#].*)?$", re.I)


def clamp_int(v, lo, hi, default):
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def anim_of(v: str) -> str:
    return v if v in ANIMS else "fade"


def parse_dt(s: str):
    """'' أو None → None؛ غير صالح → ValueError. يقبل YYYY-MM-DD أو YYYY-MM-DDTHH:MM."""
    s = (s or "").strip()
    if not s:
        return None
    for f in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    raise ValueError("تاريخ غير صالح")


def window_ok(start, end) -> bool:
    return not (start and end and end <= start)


def is_live(status: str, start, end, now: datetime) -> bool:
    """يُعرض للطلاب فقط إن كان منشوراً وضمن فترته (لا مسودة ولا متوقف ولا منتهٍ ولا لم يبدأ)."""
    if status != "published":
        return False
    if start and now < start:
        return False
    if end and now >= end:
        return False
    return True


def over_limit(count: int, limit: int) -> bool:
    return count >= max(0, limit)


def reorder(ids_now: list, wanted: list) -> list:
    """ترتيب جديد صالح: يحتفظ بالمعرفات الموجودة فقط بلا تكرار، ويلحق المتبقي في آخره بترتيبه."""
    seen, out = set(), []
    for i in wanted:
        if i in ids_now and i not in seen:
            seen.add(i); out.append(i)
    return out + [i for i in ids_now if i not in seen]


def video_link(url: str):
    """('youtube'|'vimeo', id) أو None."""
    url = (url or "").strip()
    m = _YT.match(url)
    if m:
        return "youtube", m.group(1)
    m = _VM.match(url)
    if m:
        return "vimeo", m.group(1)
    return None


def video_kind_ok(sniffed: str, claimed_ext: str) -> bool:
    """النوع الحقيقي من محتوى الملف يجب أن يكون mp4/webm ويطابق الامتداد المعلن (مع قبول m4v/mov لـ mp4)."""
    if sniffed not in VIDEO_EXT:
        return False
    e = (claimed_ext or "").lower().lstrip(".")
    return e == sniffed or (sniffed == "mp4" and e in ("m4v", "mov"))


def parse_range(header: str, size: int):
    """'bytes=a-b' → (start, end) شامل، أو None إن لم يوجد، أو 'bad' إن كان غير مرضٍ."""
    if not header:
        return None
    m = re.match(r"^bytes=(\d*)-(\d*)$", header.strip())
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return "bad"
    a, b = m.group(1), m.group(2)
    if a == "":
        n = int(b)
        if n <= 0:
            return "bad"
        return max(0, size - n), size - 1
    s = int(a)
    e = int(b) if b else size - 1
    if s >= size or e < s:
        return "bad"
    return s, min(e, size - 1)


def quota_state(used_bytes: int, quota_mb: int) -> str:
    """ok | near (≥ 80٪) | full (≥ 100٪)."""
    q = max(1, quota_mb) * 1024 * 1024
    r = used_bytes / q
    return "full" if r >= 1 else "near" if r >= 0.8 else "ok"
