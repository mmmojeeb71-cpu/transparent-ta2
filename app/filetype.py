"""التعرّف التلقائي على نوع الملف من محتواه (لا من امتداده المُدّعى) وتصحيح اسمه. وحدة نقية بلا اعتماديات."""
import io
import mimetypes
import re
import zipfile

_OFFICE_ZIP = {"docx", "pptx", "xlsx", "odt", "odp", "ods", "zip", "apk", "epub"}
_LEGACY = {"doc", "ppt", "xls", "msg"}


def sniff(data: bytes) -> str:
    """يعيد امتداداً بلا نقطة ('' = غير معروف)."""
    h = data[:16]
    if h.startswith(b"%PDF"):
        return "pdf"
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if h.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if h[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if h[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if h.startswith(b"PK\x03\x04") or h.startswith(b"PK\x05\x06"):
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except Exception:                                   # noqa: BLE001  (ملف مقتطع/كبير: نعامله zip)
            return "zip"
        if any(n.startswith("word/") for n in names):
            return "docx"
        if any(n.startswith("ppt/") for n in names):
            return "pptx"
        if any(n.startswith("xl/") for n in names):
            return "xlsx"
        if "mimetype" in names:
            m = zipfile.ZipFile(io.BytesIO(data)).read("mimetype")[:60]
            return {b"application/vnd.oasis.opendocument.text": "odt", b"application/vnd.oasis.opendocument.presentation": "odp",
                    b"application/vnd.oasis.opendocument.spreadsheet": "ods", b"application/epub+zip": "epub"}.get(m, "zip")
        return "zip"
    if h.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "ole"
    if h.startswith(b"Rar!"):
        return "rar"
    if h.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if h[4:8] == b"ftyp":
        return "mp4"
    if h.startswith(b"ID3") or h[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    if h.startswith(b"OggS"):
        return "ogg"
    if h.startswith(b"\x1aE\xdf\xa3"):
        return "webm"                                        # EBML: تسجيلات الصوت من MediaRecorder في كروم/فايرفوكس
    if h.startswith(b"{\\rtf"):
        return "rtf"
    return ""


def _text_like(data: bytes) -> bool:
    s = data[:4096]
    if not s or b"\x00" in s:
        return False
    try:
        s.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def fix_name(name: str, data: bytes) -> str:
    """اسم ملف بامتداد صحيح: يُبقي الامتداد المُدّعى إن كان متوافقاً مع المحتوى، ويصحّحه أو يضيفه إن لم يكن."""
    name = (name or "").strip() or "file"
    m = re.search(r"\.([A-Za-z0-9]{1,8})$", name)
    ext = m.group(1).lower() if m else ""
    base = name[:m.start()] if m else name
    kind = sniff(data)
    if not kind:
        if ext:
            return name
        return name + ".txt" if _text_like(data) else name
    if kind == "ole":
        return name if ext in _LEGACY else base + ".doc"
    if kind in _OFFICE_ZIP and ext in _OFFICE_ZIP and (kind == "zip" or ext == kind or ext in ("zip", "apk", "epub", "odt", "odp", "ods")):
        return name
    if kind == "jpg" and ext in ("jpg", "jpeg"):
        return name
    if kind == "mp4" and ext in ("mp4", "m4a", "m4v", "mov", "3gp"):
        return name
    if kind == "mp3" and ext == "mp3":
        return name
    if ext == kind:
        return name
    return base + "." + kind


def mime_of(name: str, data: bytes = b"") -> str:
    mt = mimetypes.guess_type(name)[0]
    if not mt:
        return "application/octet-stream"
    if mt.startswith("text/"):
        mt += "; charset=utf-8"
    return mt
