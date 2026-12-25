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
    if (s or "").startswith("\u27e6mat:"):                 # مادة محوّلة: لا نعرض العلامة الداخلية
        s = "📎 مادة محوّلة " + re.sub(r"^\u27e6mat:\d+\u27e7\s*", "", s)
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


# ───────── الجنس وفصل الرؤية (v10.4.1)
GENDERS = ("m", "f")
GROUP_GENDERS = ("m", "f", "x")                           # x = مختلطة
GENDER_AR = {"m": "ذكر", "f": "أنثى"}
GROUP_GENDER_AR = {"m": "مجموعة شباب", "f": "مجموعة بنات", "x": "مجموعة مختلطة"}
SEP_MODES = ("all", "separate")


def norm_gender(v) -> str:
    return v if v in GENDERS else ""


def side_ok(sep: bool, ga: str, gb: str) -> bool:
    """هل يحق لطالبين التواصل/الرؤية المتبادلة؟ بلا فصل: نعم. مع الفصل: جنسان محددان ومتطابقان فقط (غير المحدد معزول)."""
    if not sep:
        return True
    return ga in GENDERS and ga == gb


def group_gender_ok(gg: str, ug: str) -> bool:
    """مجموعة الشباب للذكور فقط، والبنات للإناث فقط (دائماً، بصرف النظر عن وضع الفصل)؛ المختلطة للجميع."""
    return gg not in GENDERS or ug == gg


def group_type_for_student(sep: bool, want: str, my_g: str):
    """نوع المجموعة التي يُنشئها طالب: (النوع، سبب المنع). مع الفصل: من جنسه فقط. بدونه: مختلطة أو من جنسه."""
    want = want if want in GROUP_GENDERS else ""
    if sep:
        if my_g not in GENDERS:
            return None, "لم يحدد معيدك جنسك بعد"
        if want and want != my_g:
            return None, "في وضع الفصل تنشئ مجموعات من جنسك فقط"
        return my_g, ""
    if not want or want == "x":
        return "x", ""
    if my_g != want:
        return None, "لا يمكنك إنشاء مجموعة لجنس غير جنسك"
    return want, ""


def community_gender(sep: bool, my_g: str):
    """أي مجتمع يدخله الطالب: مشترك (x) بلا فصل، وإلا مجتمع جنسه؛ None = لا مجتمع له (جنسه غير محدد)."""
    if not sep:
        return "x"
    return my_g if my_g in GENDERS else None


def mixed_hidden(sep: bool, creator_is_staff: bool, gg: str) -> bool:
    """مع الفصل لا تُعرض للطلاب مجموعة مختلطة إلا من أنشأها المعيد عمداً."""
    return sep and gg not in GENDERS and not creator_is_staff


# ───────── المرفقات (صور/صوت)
IMG_EXTS = ("jpg", "png", "webp")
AUDIO_EXTS = ("webm", "ogg", "mp4", "mp3", "wav")
MIME_OF = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "webm": "audio/webm", "ogg": "audio/ogg", "mp4": "audio/mp4", "mp3": "audio/mpeg", "wav": "audio/wav"}


def attach_kind(sniffed_ext: str, claimed: str):
    """نوع المرفق من الفحص الحقيقي للملف لا من ادّعاء العميل: (kind، mime) أو (None، None) إن لم يطابق الادّعاء أو لم يكن مسموحاً."""
    if claimed == "image" and sniffed_ext in IMG_EXTS:
        return "image", MIME_OF[sniffed_ext]
    if claimed == "audio" and sniffed_ext in AUDIO_EXTS:
        return "audio", MIME_OF[sniffed_ext]
    return None, None


def clamp_dur(v, max_sec: int) -> int:
    return clamp(v, 0, max(1, max_sec), 0)


# ───────────────────────── v10.9.14: المستندات والفيديو في المحادثة (قواعد صرفة قابلة للاختبار)
import re as _re
import zipfile as _zip
import io as _io

SAFE_DOC_EXTS = ("pdf", "doc", "docx", "xls", "xlsx", "csv", "ppt", "pptx", "txt", "rtf", "zip", "odt", "ods", "odp")
DEFAULT_DOC_EXTS = "pdf,doc,docx,xls,xlsx,csv,ppt,pptx,txt,rtf,zip"
VIDEO_EXTS = ("mp4", "mov", "webm")
DANGEROUS_EXTS = frozenset("exe msi bat cmd com scr pif sh bash zsh ps1 psm1 vbs vbe js jse mjs wsf wsh jar apk aab xapk ipa dll so dylib sys html htm xhtml svg php phtml asp aspx jsp py rb pl lnk reg hta iso dmg app deb rpm cpl swf".split())
MIME_BY_EXT = {
    "pdf": "application/pdf", "doc": "application/msword", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv",
    "ppt": "application/vnd.ms-powerpoint", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain", "rtf": "application/rtf", "zip": "application/zip", "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet", "odp": "application/vnd.oasis.opendocument.presentation",
    "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
}
_BAD_CHARS = _re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069\u200e\u200f/\\:*?\"<>|]")


def clean_filename(name, limit: int = 120) -> str:
    """اسم ملف آمن للعرض والتنزيل: بلا مسارات ولا محارف تحكم ولا محارف قلب الاتجاه (تُستعمل لتزييف الامتداد)."""
    n = _BAD_CHARS.sub("_", str(name or "")).strip(" .")
    n = _re.sub(r"\s+", " ", n)
    if len(n) > limit:
        base, dot, ext = n.rpartition(".")
        n = (base[: max(1, limit - len(ext) - 1)] + "." + ext) if dot and len(ext) <= 8 else n[:limit]
    return n or "file"


def ext_of(name) -> str:
    m = _re.search(r"\.([A-Za-z0-9]{1,8})$", str(name or ""))
    return m.group(1).lower() if m else ""


def parse_doc_types(csv) -> list:
    """قائمة الامتدادات المسموحة من إعداد الإدارة، مقطوعة بقائمة آمنة ثابتة (لا يمكن إدراج exe/apk/js... مهما كان الإعداد)."""
    want = [x.strip().lower().lstrip(".") for x in str(csv or "").split(",") if x.strip()]
    out = [x for x in dict.fromkeys(want) if x in SAFE_DOC_EXTS]
    return out or DEFAULT_DOC_EXTS.split(",")


def is_executable_head(data: bytes) -> bool:
    h = data[:4]
    return h[:2] == b"MZ" or h == b"\x7fELF" or data[:2] == b"#!" or h in (b"\xca\xfe\xba\xbe", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe") or data[:4] == b"dex\n"


def looks_text(data: bytes) -> bool:
    head = data[:8192]
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):          # UTF-16 بعلامة BOM
        return True
    if b"\x00" in head:
        return False
    bad = sum(1 for b in head if b < 9 or (13 < b < 32 and b != 27))
    return bad <= max(1, len(head) // 100)


def zip_check(data: bytes):
    """فحص الأرشيف: لا ملفات تنفيذية بداخله، ولا قنبلة ضغط. يعيد (ok، سبب)."""
    try:
        zf = _zip.ZipFile(_io.BytesIO(data))
        infos = zf.infolist()
    except Exception:                                       # noqa: BLE001
        return False, "أرشيف تالف"
    total = 0
    for i in infos:
        total += i.file_size
        if ext_of(i.filename) in DANGEROUS_EXTS or i.filename.endswith(("classes.dex", "AndroidManifest.xml")):
            return False, "الأرشيف يحتوي ملفات غير مسموحة (تنفيذية/نصوص برمجية)"
        if i.filename.startswith(("/", "..")) or "/../" in i.filename:
            return False, "مسارات غير آمنة داخل الأرشيف"
    if total > 300 * 1024 * 1024 or (len(data) and total / len(data) > 300):
        return False, "الأرشيف مشبوه (نسبة ضغط مبالغ فيها)"
    return True, ""


def sniff_video(data: bytes) -> str:
    """نوع الفيديو من المحتوى الفعلي: mp4/mov (حاوية ftyp) أو webm (EBML). '' = غير مدعوم."""
    if data[4:8] == b"ftyp":
        return "mov" if data[8:12] == b"qt  " else "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    return ""


def classify_doc(name: str, data: bytes, allowed, sniffed: str):
    """يقرر قبول مستند: (ok، امتداد، سبب_الرفض). الامتداد يجب أن يكون ضمن المسموح ومطابقاً للمحتوى الفعلي، ولا ملفات تنفيذية."""
    ext = ext_of(name)
    if ext in DANGEROUS_EXTS or is_executable_head(data):
        return False, ext, "ملف تنفيذي أو برمجي ممنوع لأسباب أمنية"
    if ext not in allowed:
        return False, ext, "نوع الملف غير مسموح (المسموح: " + "، ".join(allowed) + ")"
    if not data:
        return False, ext, "الملف فارغ"
    ok = False
    if ext in ("txt", "csv"):
        ok = looks_text(data)
    elif ext == "rtf":
        ok = data[:5] == b"{\\rtf"
    elif ext in ("doc", "xls", "ppt"):
        ok = sniffed == "ole"
    elif ext == "zip":
        ok = sniffed == "zip"
    else:
        ok = sniffed == ext
    if not ok:
        return False, ext, "محتوى الملف لا يطابق امتداده (." + ext + ")"
    if ext in ("zip",) or sniffed in ("zip", "docx", "xlsx", "pptx", "odt", "ods", "odp"):
        zok, why = zip_check(data)
        if not zok:
            return False, ext, why
    return True, ext, ""


def parse_range(header, size: int):
    """ترويسة Range (bytes=a-b | a- | -n) ← (بداية، نهاية) شاملة، أو None إن لم تكن صالحة/وحيدة."""
    m = _re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", str(header or ""))
    if not m or (not m.group(1) and not m.group(2)) or size <= 0:
        return None
    if not m.group(1):
        n = int(m.group(2))
        return (max(0, size - n), size - 1) if n > 0 else None
    a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else size - 1
    b = min(b, size - 1)
    return (a, b) if a <= b and a < size else None


def chunk_expected(size: int, chunk: int, total: int, i: int) -> int:
    return chunk if i < total - 1 else size - (total - 1) * chunk
