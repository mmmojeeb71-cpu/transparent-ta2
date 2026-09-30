"""تحويل أي مصدر أسئلة (JSON / CSV / TXT / DOCX / PDF / نص ملصوق) إلى صيغة موحدة:
[{"q": str, "type": "mcq"|"tf", "options": [..], "answer": index}]"""
import csv, io, json, re

TF = ["صح", "خطأ"]
LET = {c: i for i, c in enumerate("abcdefghij")}
LET.update({"أ": 0, "ب": 1, "ج": 2, "د": 3, "هـ": 4})


def _answer_index(ans, opts, is_tf):
    if isinstance(ans, bool):
        return 0 if ans else 1
    a = str(ans).strip()
    low = a.lower().rstrip(".)")
    if low in ("true", "t", "صح", "صحيح", "صواب"):
        return 0 if is_tf else _match(a, opts)
    if low in ("false", "f", "خطأ", "خطا", "غلط"):
        return 1 if is_tf else _match(a, opts)
    if low in LET and len(low) == 1:
        return LET[low]
    if a.isdigit():
        return int(a) - 1                       # الأرقام تبدأ من 1
    return _match(a, opts)


def _match(a, opts):
    for i, o in enumerate(opts):
        if o.strip().lower() == a.lower():
            return i
    raise ValueError(f"تعذّر تحديد الإجابة الصحيحة: {a}")


def _make(q, opts, ans):
    q = str(q).strip()
    opts = [str(o).strip() for o in opts if str(o).strip()]
    is_tf = len(opts) < 2
    if is_tf:
        opts = TF[:]
    idx = _answer_index(ans, opts, is_tf)
    if not q or not 0 <= idx < len(opts):
        raise ValueError(f"سؤال غير صالح: {q[:40]}")
    return {"q": q, "type": "tf" if is_tf else "mcq", "options": opts, "answer": idx}


def _from_json(data):
    if isinstance(data, dict):
        data = data.get("questions", [])
    out = []
    for d in data:
        opts = d.get("options") or d.get("choices") or []
        out.append(_make(d.get("q") or d.get("question"), opts, d.get("answer", d.get("correct"))))
    return out


def _from_csv(text):
    rows = list(csv.reader(io.StringIO(text)))
    out = []
    for r in rows:
        if len(r) < 3 or r[0].strip().lower() in ("question", "السؤال"):
            continue
        out.append(_make(r[0], r[1:-1], r[-1]))
    return out


_OPT = re.compile(r"^\(?([A-Ja-jأبجد])\s*[\)\.\-:]\s*(.+)$")
_ANS = re.compile(r"^(?:answer|ans|correct|الإجابة|الاجابة|الجواب)\s*[:：\-]\s*(.+)$", re.I)
_QPRE = re.compile(r"^(?:q(?:uestion)?|س|السؤال)?\s*\d*\s*[:\)\.\-]\s*", re.I)


def _from_text(text):
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        q, opts, ans = [], [], None
        for l in lines:
            m = _ANS.match(l)
            if m:
                ans = m.group(1).strip()
                continue
            m = _OPT.match(l)
            if m and q:
                opts.append(m.group(2))
            elif not opts:
                q.append(l)
        if ans is None:
            raise ValueError(f"لا توجد إجابة للسؤال: {' '.join(q)[:40]}")
        out.append(_make(_QPRE.sub("", " ".join(q), count=1), opts, ans))
    return out


def parse_questions(text: str):
    text = text.strip().lstrip("\ufeff")
    if not text:
        raise ValueError("النص فارغ")
    if text[0] in "[{":
        return _from_json(json.loads(text))
    first = text.splitlines()[0]
    if first.count(",") >= 3 and not re.match(r"^\s*(q|س|\d)", first, re.I):
        return _from_csv(text)
    return _from_text(text)


def extract_text(filename: str, raw: bytes) -> str:
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "docx":
        import docx
        return "\n".join(p.text for p in docx.Document(io.BytesIO(raw)).paragraphs)
    if ext == "pdf":
        from pypdf import PdfReader
        return "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
    for enc in ("utf-8-sig", "cp1256", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")
