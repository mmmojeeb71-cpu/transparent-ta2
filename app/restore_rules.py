"""منطق نقي (بلا قاعدة بيانات) للاستعادة القسرية: كشف صيغة الملف، استخراج آمن، قراءة الصفوف، وإصلاح القيم.
يقبل: نسخة مشفّرة .ttabak، أو tar.gz/tar/zip يحوي tables/*.jsonl(.gz)، أو ملف جدول وحيد؛ بأي اسم ملف."""
from __future__ import annotations

import gzip
import json
import shutil
import tarfile
import zipfile
from datetime import datetime
from pathlib import Path

MAGIC = b"TTABAK1\n"
MAX_ERRS_PER_TABLE = 5


def sniff(path: Path) -> str:
    """يحدّد الصيغة من محتوى الملف لا من اسمه: ttabak | zip | gzip | tar | json | unknown."""
    with open(path, "rb") as f:
        h = f.read(512)
    if h.startswith(MAGIC):
        return "ttabak"
    if h[:4] == b"PK\x03\x04":
        return "zip"
    if h[:2] == b"\x1f\x8b":
        return "gzip"
    if len(h) > 262 and h[257:262] == b"ustar":
        return "tar"
    if h.lstrip()[:1] in (b"{", b"["):
        return "json"
    return "unknown"


def passphrases(given: str | None, env_pass: str | None, app_secret: str | None) -> list:
    """عبارات السر المُجرَّبة بالترتيب (بلا تكرار): ما كتبه المدير ثم الحالية ثم المشتقة من APP_SECRET."""
    out = []
    for p in (given, env_pass, ("derived:" + app_secret) if app_secret else None, app_secret):
        p = (p or "").strip()
        if p and p not in out:
            out.append(p)
    return out


def table_name_of(fn: str) -> str | None:
    n = Path(fn).name
    for suf in (".jsonl.gz", ".ndjson.gz", ".json.gz", ".jsonl", ".ndjson", ".json"):
        if n.lower().endswith(suf):
            return n[: -len(suf)]
    return None


def find_tables(root: Path) -> dict:
    """يبحث في الشجرة عن ملفات الجداول (أي عمق) ويرجع {اسم الجدول: المسار}. manifest.json لا يُحسب جدولاً."""
    found = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name == "manifest.json":
            continue
        t = table_name_of(p.name)
        if t and t.isidentifier():
            found.setdefault(t, p)
    return found


def _safe_member(name: str) -> bool:
    n = name.replace("\\", "/")
    return not (n.startswith("/") or ".." in n.split("/"))


def extract_any(path: Path, dest: Path, decrypt, phrases: list) -> dict:
    """يفتح الملف أياً كانت صيغته إلى dest ويرجع {format, tables:{اسم:مسار}, uploads: مسار|None, note}.
    decrypt(src, dst, passphrase) يُمرَّر من الخارج لفك .ttabak. يرمي ValueError برسالة محددة."""
    dest.mkdir(parents=True, exist_ok=True)
    fmt = sniff(path)
    work = path
    note = ""
    if fmt == "ttabak":
        last = None
        dec = dest / "_dec.bin"
        ok = False
        for ph in phrases or [""]:
            try:
                decrypt(path, dec, ph)
                ok = True
                note = "فُكّ التشفير"
                break
            except Exception as e:                                   # noqa: BLE001
                last = e
        if not ok:
            raise ValueError("تعذّر فك التشفير بكل عبارات السر المجرَّبة (" + str(len(phrases)) + "). أدخل عبارة السر القديمة "
                             "(BACKUP_PASSPHRASE أو APP_SECRET في الاستضافة السابقة). التفاصيل: " + str(last))
        work = dec
        fmt = sniff(work)
    x = dest / "x"
    x.mkdir(exist_ok=True)
    if fmt == "zip":
        with zipfile.ZipFile(work) as z:
            for m in z.infolist():
                if _safe_member(m.filename):
                    z.extract(m, x)
    elif fmt in ("gzip", "tar"):
        try:
            with tarfile.open(work, "r:*") as tf:
                for m in tf.getmembers():
                    if _safe_member(m.name) and (m.isfile() or m.isdir()):
                        tf.extract(m, x, filter="data")
        except tarfile.TarError:
            t = table_name_of(path.name.replace(".gz", "") + ".gz") or table_name_of(path.name)
            if fmt == "gzip" and t:                                  # ملف جدول وحيد مضغوط
                shutil.copyfile(work, x / (t + ".jsonl.gz"))
            else:
                raise ValueError("الملف مضغوط لكنه ليس أرشيفاً ولا ملف جدول مفهوماً")
    elif fmt == "json":
        t = table_name_of(path.name) or "table"
        shutil.copyfile(work, x / (t + ".json"))
    else:
        raise ValueError("صيغة الملف غير معروفة (ليس نسخة Transparent TA ولا أرشيفاً مدعوماً)")
    tables = find_tables(x)
    if not tables:
        raise ValueError("لم أجد داخل الملف أي جداول (tables/*.jsonl.gz)")
    ups = next((p for p in x.rglob("uploads") if p.is_dir()), None)
    return {"format": fmt, "tables": tables, "uploads": ups, "note": note}


def read_rows(path: Path):
    """يقرأ صفوف جدول: JSONL (مضغوط أو لا) أو مصفوفة JSON. يتجاوز الأسطر الفارغة؛ سطر تالف يُعاد كـ ValueError لكل سطر."""
    op = gzip.open if path.name.lower().endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as g:
        first = g.read(1)
        while first and first.isspace():
            first = g.read(1)
        g.seek(0)
        if first == "[":
            for r in json.load(g):
                if isinstance(r, dict):
                    yield r
            return
        for line in g:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError as e:
                yield ValueError(str(e))
                continue
            if isinstance(r, dict):
                yield r


def decode(v):
    if isinstance(v, dict):
        if "$dt" in v:
            return datetime.fromisoformat(v["$dt"])
        if "$b" in v:
            return bytes.fromhex(v["$b"])
    return v


DEFAULTS = {"int": 0, "float": 0.0, "bool": False, "str": "", "dt": None, "bytes": b"", "other": None}


def coerce(kind: str, v):
    """يحوّل قيمة لتلائم نوع العمود؛ إن تعذّر يرجع None (فيُعامَل كقيمة مفقودة)."""
    if v is None:
        return None
    try:
        if kind == "int":
            return int(v) if not isinstance(v, bool) else int(v)
        if kind == "float":
            return float(v)
        if kind == "bool":
            if isinstance(v, str):
                return v.strip().lower() in ("1", "true", "t", "yes", "y")
            return bool(v)
        if kind == "str":
            return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
        if kind == "dt":
            if isinstance(v, datetime):
                return v
            return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return v


def fix_row(row: dict, cols: dict) -> tuple:
    """cols = {اسم العمود: (النوع, يقبل NULL, له قيمة افتراضية، مفتاح أساسي)}.
    يحذف الأعمدة الغريبة، يحوّل الأنواع، ويملأ الأعمدة الإلزامية المفقودة بقيم افتراضية آمنة.
    يرجع (الصف المصحّح، قائمة الحقول التي عُدّلت). لا يخترع مفتاحاً أساسياً مفقوداً."""
    out, changed = {}, []
    for k, v in row.items():
        if k not in cols:
            continue
        kind = cols[k][0]
        v = decode(v)
        nv = coerce(kind, v) if v is not None else None
        if v is not None and nv is None:
            changed.append(k)
        out[k] = nv
    for k, (kind, nullable, has_def, is_pk) in cols.items():
        if out.get(k) is None and not nullable and not has_def and not is_pk:
            out[k] = DEFAULTS.get(kind)
            if out[k] is None and kind == "dt":
                out[k] = datetime.utcnow()
            changed.append(k)
    return out, changed
