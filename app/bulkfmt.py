"""مولّدات ملفات بيانات دخول الطلاب: PDF / XLSX / CSV / TXT / DOCX + ملف مستقل لكل طالب + ZIP.
لا تلمس قاعدة البيانات: تستلم بيانات جاهزة (rows) وتُرجع bytes.

PDF عربي: reportlab لا يشكّل الحروف العربية ولا يرتّب الاتجاهات، فنفعل ذلك هنا (ويُفضَّل
arabic_reshaper و python-bidi إن وُجدا). الخط: DejaVu Sans المرفق في app/assets/fonts.
حقول الاعتماد (اسم المستخدم/كلمة السر/الرابط) تُرسم LTR كما هي بلا أي معالجة اتجاه كي لا تنعكس أبداً."""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import re
import unicodedata as U
import zipfile
from pathlib import Path

FONTS = Path(__file__).resolve().parent / "assets" / "fonts"
FORMATS = ("pdf", "xlsx", "csv", "txt", "docx")
MIME = {"pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "txt": "text/plain; charset=utf-8",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "zip": "application/zip"}

L10N = {
    "ar": {"title": "بيانات دخول الطلاب", "no": "م", "name": "الاسم", "user": "اسم المستخدم", "pw": "كلمة المرور", "group": "الدفعة",
           "date": "التاريخ", "teacher": "المُصدِر", "url": "رابط الدخول", "conf": "سرّي: سلّم لكل طالب بياناته وحده، ولا تنشر هذا الملف.",
           "steps": ["افتح رابط الدخول من المتصفح.", "أدخل اسم المستخدم وكلمة المرور كما هما.", "غيّر كلمة المرور عند طلب المنصة ذلك."],
           "card": "بطاقة دخول", "scan": "امسح للوصول إلى صفحة الدخول", "total": "العدد", "must": "سيُطلب منك تغيير كلمة المرور عند أول دخول.",
           "sig": "التوقيع الرقمي", "vscan": "امسح للتحقق من صحة البطاقة", "vnote": "كل بطاقة موقّعة رقمياً من مُصدِرها. لا تقبل بطاقة لا يطابق توقيعها صفحة التحقق.",
           "page": "صفحة", "of": "من", "copy": "اضغط «نسخ» أو حدّد القيمة وانسخها كما هي", "sheet": "بيانات الدخول", "brand": "المعيد الشفاف"},
    "en": {"title": "Student login credentials", "no": "#", "name": "Name", "user": "Username", "pw": "Password", "group": "Batch",
           "date": "Date", "teacher": "Issued by", "url": "Login URL", "conf": "Confidential: hand each student only their own details; do not publish this file.",
           "steps": ["Open the login link in your browser.", "Enter the username and password exactly as shown.", "Change your password when asked."],
           "card": "Login card", "scan": "Scan to open the login page", "total": "Total", "must": "You will be asked to change your password at first login.",
           "sig": "Digital signature", "vscan": "Scan to verify this card", "vnote": "Every card is digitally signed by its issuer. Reject any card whose signature does not match the verification page.",
           "page": "Page", "of": "of", "copy": "Press Copy, or select a value and copy it exactly as shown", "sheet": "Credentials", "brand": "Transparent TA"},
}


# ───────────────────────── تشكيل العربية + ترتيب الاتجاهات (للـ PDF فقط)
_FORMS: dict[int, dict[str, str]] = {}
_LIGS: dict[int, dict[str, str]] = {}
for _cp in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFF00)):
    _d = U.decomposition(chr(_cp))
    if not _d.startswith("<"):
        continue
    _tag, *_rest = _d.split()
    _tag = _tag.strip("<>")
    if _tag not in ("isolated", "initial", "medial", "final"):
        continue
    _cps = [int(x, 16) for x in _rest]
    if len(_cps) == 1:
        _FORMS.setdefault(_cps[0], {})[_tag] = chr(_cp)
    elif len(_cps) == 2 and _cps[0] == 0x644 and _cps[1] in (0x622, 0x623, 0x625, 0x627):
        _LIGS.setdefault(_cps[1], {})[_tag] = chr(_cp)
_MARKS = re.compile("[ً-ٰٟۖ-ۭ​-‏‪-‮⁦-⁩﻿]")
_MIRROR = str.maketrans("()[]{}<>", ")(][}{><")


def _arabic_shape(s: str, has) -> str:
    n, out, i = len(s), [], 0
    dual = lambda c: c == "ـ" or "initial" in _FORMS.get(ord(c), {})
    accepts = lambda c: c == "ـ" or "final" in _FORMS.get(ord(c), {})
    pick = lambda c, tag: (lambda f: f if f and has(ord(f)) else c)(_FORMS.get(ord(c), {}).get(tag))
    while i < n:
        c = s[i]
        if ord(c) not in _FORMS and c != "ـ":
            out.append(c)
            i += 1
            continue
        pj = i > 0 and dual(s[i - 1]) and accepts(c)
        if c == "ل" and i + 1 < n and ord(s[i + 1]) in _LIGS:
            lig = _LIGS[ord(s[i + 1])]
            f = lig.get("final" if pj else "isolated")
            if f and has(ord(f)):
                out.append(f)
                i += 2
                continue
        nj = dual(c) and i + 1 < n and accepts(s[i + 1])
        out.append(c if c == "ـ" else pick(c, "medial" if pj and nj else "final" if pj else "initial" if nj else "isolated"))
        i += 1
    return "".join(out)


def _kind(c: str) -> str:
    b = U.bidirectional(c)
    if b in ("R", "AL"):
        return "R"
    if b == "L":
        return "L"
    if b in ("EN", "AN"):
        return "D"
    return "N"


def _bidi_visual(s: str) -> str:
    """ترتيب مرئي مبسّط لفقرة RTL: كتل العربية تُعكس، وكتل اللاتينية/الأرقام تبقى كما هي، ثم تُعكس الكتل."""
    k = [_kind(c) for c in s]
    # W7: رقم بعد حرف لاتيني يصير لاتينياً
    last = "R"
    for i, t in enumerate(k):
        if t in ("R", "L"):
            last = t
        elif t == "D" and last == "L":
            k[i] = "L"
    # فواصل بين رقمين (12.5) تبقى جزءاً من الرقم
    for i in range(1, len(s) - 1):
        if k[i] == "N" and s[i] in ".,:/" and k[i - 1] in ("D", "L") and k[i + 1] in ("D", "L") and k[i - 1] == k[i + 1]:
            k[i] = k[i - 1]
    # حلّ المحايد: بين لاتينيين = لاتيني، غير ذلك = اتجاه الفقرة (RTL)
    res = k[:]
    i, n = 0, len(k)
    while i < n:
        if k[i] != "N":
            i += 1
            continue
        j = i
        while j < n and k[j] == "N":
            j += 1
        a = k[i - 1] if i > 0 else "R"
        b = k[j] if j < n else "R"
        d = "L" if (a == "L" and b == "L") else "R"
        for x in range(i, j):
            res[x] = d
        i = j
    runs, cur, ct = [], "", None
    for c, t in zip(s, res):
        t = "L" if t in ("L", "D") else "R"
        if t != ct and cur:
            runs.append((ct, cur))
            cur = ""
        ct = t
        cur += c
    if cur:
        runs.append((ct, cur))
    return "".join((r[::-1].translate(_MIRROR) if t == "R" else r) for t, r in reversed(runs))


def visual(s: str, has=lambda cp: True) -> str:
    """نص جاهز للرسم يساراً-إلى-اليمين في reportlab."""
    s = _MARKS.sub("", s or "")
    try:                                                          # الأفضل إن توفرت المكتبتان
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(s))
    except Exception:
        return _bidi_visual(_arabic_shape(s, has))


# ───────────────────────── مساعدات
def safe_name(s: str, default: str = "x", cap: int = 60) -> str:
    s = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", U.normalize("NFKC", s or "")).strip(" ._") or default
    return s[:cap]


def _rows_sorted(rows: list[dict], sort: str) -> list[dict]:
    def key_alpha(r):
        t = U.normalize("NFKD", r["name"]).casefold()
        t = _MARKS.sub("", t)
        t = re.sub("[آأإ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
        return t
    if sort == "alpha":
        return sorted(rows, key=key_alpha)
    if sort == "alpha_desc":
        return sorted(rows, key=key_alpha, reverse=True)
    if sort == "username":
        return sorted(rows, key=lambda r: r["username"])
    return sorted(rows, key=lambda r: r.get("input_no", r["n"]))      # ترتيب الإدخال الأصلي (الافتراضي)


def renumber(rows: list[dict], sort: str) -> list[dict]:
    """يعيد ترتيب الصفوف ويُرقّمها تسلسلياً بحسب الترتيب المختار (الرقم التسلسلي يتبع ترتيب الملف)."""
    return [{**r, "seq": i} for i, r in enumerate(_rows_sorted(rows, sort), 1)]


def _t(lang):
    return L10N.get(lang) or L10N["ar"]


# ───────────────────────── التوقيع الرقمي (HMAC بمفتاح مشتق خاص بكل مُصدِر)
def sign_code(meta: dict, username: str) -> str:
    """رمز توقيع يربط (المُصدِر + اسم المستخدم). يُحسب بمفتاح خاص بالمُصدِر (meta['sk'] بصيغة hex).
    الصيغة: <رقم المُصدِر>-XXXX-XXXX-XXXX-XXXX. بلا مفتاح يُرجع نصاً فارغاً (ملف غير موقّع)."""
    if not meta.get("sk") or not meta.get("issuer"):
        return ""
    mac = hmac.new(bytes.fromhex(meta["sk"]), f'{meta["issuer"]}|{username}'.encode(), hashlib.sha256).hexdigest()[:16].upper()
    return f'{meta["issuer"]}-' + "-".join(mac[i:i + 4] for i in range(0, 16, 4))


def verify_url(meta: dict, r: dict) -> str:
    from urllib.parse import quote
    base = meta["url"].rsplit("/login", 1)[0]
    return f'{base}/doc-verify?u={quote(r["username"])}&c={sign_code(meta, r["username"])}'


def _sig(meta, r):
    return sign_code(meta, r["username"])


# ───────────────────────── أسماء الملفات
def doc_stem(meta: dict) -> str:
    """اسم الملف الجامع/الـZIP: اسم الدفعة نفسه."""
    return safe_name(meta.get("group") or "", "") or safe_name(f'students_{meta["date"]}', "students", 70)


def one_name(meta: dict, r: dict, fmt: str, with_group: bool = True) -> str:
    """ملف طالب مفرد: «الدفعة - الطالب.pdf»؛ داخل الـZIP اسم الطالب وحده."""
    n = safe_name(r["name"], f'student_{r["seq"]:03d}', 50)
    g = safe_name(meta.get("group") or "", "", 40)
    return f"{g} - {n}.{fmt}" if (g and with_group) else f"{n}.{fmt}"


# ───────────────────────── CSV / TXT
def _cell(x):
    x = "" if x is None else str(x)
    return "'" + x if x[:1] in ("=", "+", "-", "@", "\t", "\r") else x


def to_csv(meta: dict, rows: list[dict], lang="ar") -> bytes:
    t = _t(lang)
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow([t["no"], t["name"], t["user"], t["pw"], t["group"], t["date"], t["url"], t["teacher"], t["sig"]])
    for r in rows:
        w.writerow([r["seq"], _cell(r["name"]), r["username"], r["password"], _cell(meta.get("group", "")), meta["date"], meta["url"], _cell(meta.get("teacher", "")), _sig(meta, r)])
    return ("﻿" + b.getvalue()).encode("utf-8")


def to_txt(meta: dict, rows: list[dict], lang="ar") -> bytes:
    t = _t(lang)
    bar = "=" * 56
    out = [bar, f' {t["title"]}', bar,
           f'{t["group"]:<14}: {meta.get("group", "") or "-"}', f'{t["date"]:<14}: {meta["date"]}',
           f'{t["teacher"]:<14}: {meta.get("teacher", "") or "-"}', f'{t["url"]:<14}: {meta["url"]}', f'{t["total"]:<14}: {len(rows)}', bar, ""]
    for r in rows:
        out += [f'[{r["seq"]:03d}] {r["name"]}', f'      {t["user"]:<14}: {r["username"]}', f'      {t["pw"]:<14}: {r["password"]}']
        if _sig(meta, r):
            out.append(f'      {t["sig"]:<14}: {_sig(meta, r)}')
        out.append("")
    out += ["-" * 56, t["conf"], t["vnote"]]
    return ("\n".join(out) + "\n").encode("utf-8")


# ───────────────────────── XLSX
def to_xlsx(meta: dict, rows: list[dict], lang="ar") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    t = _t(lang)
    wb = Workbook()
    ws = wb.active
    ws.title = safe_name(t["sheet"], "Students", 28)
    ws.sheet_view.rightToLeft = lang == "ar"
    ws.sheet_view.showGridLines = False
    thin = Side(style="thin", color="D9D4EC")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    NC = 8
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NC)
    ws["A1"] = t["title"]
    ws["A1"].font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="3B1D8A")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34
    info = [(t["group"], meta.get("group", "") or "-"), (t["date"], meta["date"]), (t["teacher"], meta.get("teacher", "") or "-"), (t["total"], len(rows))]
    for i, (k, v) in enumerate(info):
        col = 1 + i * 2
        a, b = ws.cell(row=2, column=col, value=k), ws.cell(row=2, column=col + 1, value=_cell(v) if isinstance(v, str) else v)
        a.font, b.font = Font(bold=True, color="5B2FC9"), Font(bold=True)
        for c in (a, b):
            c.fill = PatternFill("solid", fgColor="F3F0FC")
            c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 22
    ws.cell(row=3, column=1, value=t["url"]).font = Font(color="666666", size=9)
    ws.merge_cells(start_row=3, start_column=2, end_row=3, end_column=4)
    u = ws.cell(row=3, column=2, value=meta["url"])
    u.hyperlink = meta["url"]
    u.font = Font(color="0563C1", underline="single", size=9)
    HR = 5
    heads = [t["no"], t["name"], t["user"], t["pw"], t["group"], t["date"], t["url"], t["sig"]]
    for j, h in enumerate(heads, 1):
        c = ws.cell(row=HR, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFF", size=11)
        c.fill = PatternFill("solid", fgColor="5B2FC9")
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = box
    ws.row_dimensions[HR].height = 26
    mono = Font(name="Consolas", bold=True, size=11)
    for i, r in enumerate(rows):
        rr = HR + 1 + i
        vals = [r["seq"], _cell(r["name"]), _cell(r["username"]), _cell(r["password"]), _cell(meta.get("group", "")), meta["date"], meta["url"], _sig(meta, r)]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=rr, column=j, value=v)
            c.border = box
            c.alignment = Alignment(horizontal="center" if j in (1, 3, 4, 6, 8) else ("right" if lang == "ar" else "left"), vertical="center")
            if j in (3, 4):
                c.font = mono
                c.number_format = "@"
            elif j == 8:
                c.font = Font(name="Consolas", size=9, color="555555")
            if i % 2:
                c.fill = PatternFill("solid", fgColor="F7F5FD")
        ws.row_dimensions[rr].height = 22
    for col, wd in zip("ABCDEFGH", (6, 34, 22, 20, 24, 13, 44, 32)):
        ws.column_dimensions[col].width = wd
    ws.freeze_panes = ws.cell(row=HR + 1, column=1)
    ws.auto_filter.ref = f"A{HR}:H{HR + max(len(rows), 1)}"
    end = HR + len(rows) + 2
    ws.merge_cells(start_row=end, start_column=1, end_row=end, end_column=NC)
    ws.cell(row=end, column=1, value=t["conf"] + "  ·  " + t["vnote"]).font = Font(size=9, color="B00020", italic=True)
    ws.cell(row=end, column=1).alignment = Alignment(wrap_text=True, vertical="center", horizontal="right" if lang == "ar" else "left")
    ws.row_dimensions[end].height = 30
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{HR}:{HR}"
    ws.oddFooter.center.text = "&P / &N"
    ws.oddFooter.right.text = t["conf"]
    wb.properties.title = t["title"]
    wb.properties.creator = "Transparent TA"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ───────────────────────── DOCX
def _rtl_par(p, on):
    if not on:
        return
    from docx.oxml import OxmlElement
    ppr = p._p.get_or_add_pPr()
    ppr.append(OxmlElement("w:bidi"))
    for r in p.runs:
        rpr = r._r.get_or_add_rPr()
        rpr.append(OxmlElement("w:rtl"))


def _shade(cell, fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def _run(p, text, size=11, bold=False, color=None, font=None, rtl=False):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    r = p.add_run(text)
    r.font.size, r.font.bold = Pt(size), bold
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if font:
        r.font.name = font
        rf = r._r.get_or_add_rPr().get_or_add_rFonts()
        rf.set(qn("w:cs"), font)
    rpr = r._r.get_or_add_rPr()
    sz = OxmlElement("w:szCs")                    # الخط المعقّد (العربية) يقرأ szCs/bCs لا sz/b
    sz.set(qn("w:val"), str(int(size * 2)))
    rpr.append(sz)
    if bold:
        rpr.append(OxmlElement("w:bCs"))
    if rtl:
        rpr.append(OxmlElement("w:rtl"))
    return r


def _docx_base(lang):
    import docx
    from docx.shared import Cm
    d = docx.Document()
    s = d.sections[0]
    s.left_margin = s.right_margin = Cm(1.8)
    s.top_margin = s.bottom_margin = Cm(1.6)
    d.styles["Normal"].font.name = "Arial"
    return d


def _par(d_or_cell, text="", align=None, rtl=False, **kw):
    from docx.enum.text import WD_ALIGN_PARAGRAPH as A
    p = d_or_cell.add_paragraph()
    if text:
        _run(p, text, rtl=rtl, **kw)
    if rtl:
        from docx.oxml import OxmlElement
        p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
    if align:
        p.alignment = {"c": A.CENTER, "l": A.LEFT, "r": A.RIGHT}[align]
    return p


def to_docx(meta: dict, rows: list[dict], lang="ar") -> bytes:
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.shared import Cm
    t = _t(lang)
    rtl = lang == "ar"
    d = _docx_base(lang)
    _par(d, t["title"], "c", rtl, size=20, bold=True, color="3B1D8A")
    info = d.add_table(rows=2, cols=4)
    info.style = "Table Grid"
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    pairs = [(t["group"], meta.get("group", "") or "-"), (t["date"], meta["date"]), (t["teacher"], meta.get("teacher", "") or "-"), (t["total"], str(len(rows)))]
    for i, (k, v) in enumerate(pairs):
        a, b = info.rows[i // 2].cells[(i % 2) * 2], info.rows[i // 2].cells[(i % 2) * 2 + 1]
        _shade(a, "F3F0FC")
        a.paragraphs[0].text = ""
        _run(a.paragraphs[0], k, 10, True, "5B2FC9", rtl=rtl)
        _run(b.paragraphs[0], v, 10, True, rtl=rtl)
        _rtl_par(a.paragraphs[0], False)
        for c in (a, b):
            if rtl:
                from docx.oxml import OxmlElement
                c.paragraphs[0]._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
    _par(d, "")
    tb = d.add_table(rows=1, cols=5)
    tb.style = "Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    heads = (t["no"], t["name"], t["user"], t["pw"], t["sig"])
    widths = (Cm(1.0), Cm(5.2), Cm(3.4), Cm(3.2), Cm(4.4))
    for c, h, w in zip(tb.rows[0].cells, heads, widths):
        c.width = w
        _shade(c, "5B2FC9")
        c.paragraphs[0].text = ""
        _run(c.paragraphs[0], h, 10, True, "FFFFFF", rtl=rtl)
        c.paragraphs[0].alignment = 1
    for i, r in enumerate(rows):
        cells = tb.add_row().cells
        vals = (str(r["seq"]), r["name"], r["username"], r["password"], _sig(meta, r))
        for j, (c, v, w) in enumerate(zip(cells, vals, widths)):
            c.width = w
            if i % 2:
                _shade(c, "F7F5FD")
            c.paragraphs[0].text = ""
            if j in (2, 3):
                _run(c.paragraphs[0], v, 11, True, font="Consolas")
                c.paragraphs[0].alignment = 1
            elif j == 4:
                _run(c.paragraphs[0], v, 8, False, "555555", font="Consolas")
                c.paragraphs[0].alignment = 1
            elif j == 1:
                _run(c.paragraphs[0], v, 11, False, rtl=rtl)
                if rtl:
                    from docx.oxml import OxmlElement
                    c.paragraphs[0]._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
            else:
                _run(c.paragraphs[0], v, 10)
                c.paragraphs[0].alignment = 1
    _par(d, "")
    _par(d, f'{t["url"]}: {meta["url"]}', "r" if rtl else "l", rtl, size=9, color="0563C1")
    _par(d, t["conf"], "r" if rtl else "l", rtl, size=9, color="B00020")
    _par(d, t["vnote"], "r" if rtl else "l", rtl, size=8, color="555555")
    d.core_properties.title, d.core_properties.author = t["title"], "Transparent TA"
    bio = io.BytesIO()
    d.save(bio)
    return bio.getvalue()


def to_docx_single(meta: dict, r: dict, lang="ar") -> bytes:
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.shared import Cm
    t = _t(lang)
    rtl = lang == "ar"
    d = _docx_base(lang)
    _par(d, t["brand"], "c", rtl, size=11, bold=True, color="5B2FC9")
    _par(d, t["card"], "c", rtl, size=22, bold=True, color="3B1D8A")
    _par(d, f'{t["group"]}: {meta.get("group", "") or "-"}   ·   {t["date"]}: {meta["date"]}', "c", rtl, size=10, color="555555")
    _par(d, "")
    _par(d, r["name"], "c", rtl, size=20, bold=True)
    tb = d.add_table(rows=2, cols=2)
    tb.style = "Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row, (lab, val) in zip(tb.rows, ((t["user"], r["username"]), (t["pw"], r["password"]))):
        a, b = row.cells
        a.width, b.width = Cm(4.5), Cm(11)
        _shade(a, "F3F0FC")
        a.paragraphs[0].text = ""
        b.paragraphs[0].text = ""
        _run(a.paragraphs[0], lab, 11, True, "5B2FC9", rtl=rtl)
        if rtl:
            from docx.oxml import OxmlElement
            a.paragraphs[0]._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        _run(b.paragraphs[0], val, 16, True, font="Consolas")
        b.paragraphs[0].alignment = 1
    _par(d, "")
    _par(d, f'{t["url"]}: {meta["url"]}', "c", False, size=10, color="0563C1")
    for i, s in enumerate(t["steps"], 1):
        _par(d, f"{i}. {s}", "r" if rtl else "l", rtl, size=10)
    if meta.get("must"):
        _par(d, t["must"], "r" if rtl else "l", rtl, size=10, bold=True, color="B00020")
    _par(d, "")
    sg = _sig(meta, r)
    if sg:
        _par(d, t["sig"], "c", rtl, size=10, bold=True, color="3B1D8A")
        _par(d, sg, "c", False, size=12, bold=True, color="3B1D8A", font="Consolas")
        _par(d, f'{t["teacher"]}: {meta.get("teacher", "") or "-"}', "c", rtl, size=9, color="555555")
        _par(d, verify_url(meta, r), "c", False, size=8, color="0563C1")
        _par(d, t["vnote"], "c", rtl, size=8, color="555555")
    _par(d, t["conf"], "c", rtl, size=8, color="B00020")
    d.core_properties.title, d.core_properties.author = f'{t["card"]} - {r["name"]}', "Transparent TA"
    bio = io.BytesIO()
    d.save(bio)
    return bio.getvalue()


# ───────────────────────── PDF
_FONT_READY: dict = {}
BR = (0.357, 0.184, 0.788)       # #5B2FC9
DK = (0.231, 0.114, 0.541)       # #3B1D8A


def _fonts():
    if _FONT_READY:
        return _FONT_READY["has"]
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    reg = TTFont("TTA", str(FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(reg)
    pdfmetrics.registerFont(TTFont("TTA-B", str(FONTS / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("TTA-M", str(FONTS / "DejaVuSansMono.ttf")))
    pdfmetrics.registerFont(TTFont("TTA-MB", str(FONTS / "DejaVuSansMono-Bold.ttf")))
    cm = reg.face.charToGlyph
    _FONT_READY["has"] = lambda cp: cp in cm
    return _FONT_READY["has"]


def _clean(s: str, has) -> str:
    return "".join(c if (has(ord(c)) or c in " \n") else "?" for c in s)


def _actual(c, text, fn):
    """يحيط الرسم بـ ActualText كي يُنسخ النص العربي بترتيبه المنطقي السليم لا بأشكاله المرسومة."""
    hx = ("﻿" + text).encode("utf-16-be").hex().upper()
    c._code.append(f"/Span <</ActualText <{hx}>>> BDC")
    fn()
    c._code.append("EMC")


def _draw_rtl(c, x_right, y, text, font, size, has, maxw=None):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    clean = _clean(text, has)
    v = visual(clean, has)
    while maxw and stringWidth(v, font, size) > maxw and size > 6:
        size -= 0.5
    c.setFont(font, size)
    _actual(c, clean, lambda: c.drawRightString(x_right, y, v))


def _draw_ltr(c, x_left, y, text, font, size, maxw=None, center=None):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    while maxw and stringWidth(text, font, size) > maxw and size > 6:
        size -= 0.5
    c.setFont(font, size)
    if center is not None:
        c.drawCentredString(center, y, text)
    else:
        c.drawString(x_left, y, text)


def _qr(c, url, x, y, size):
    try:
        from reportlab.graphics import renderPDF
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing
        w = qr.QrCodeWidget(url)
        b = w.getBounds()
        d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        d.add(w)
        renderPDF.draw(d, c, x, y)
    except Exception:
        pass


def _band(c, W, H, h, t, has, sub=None):
    c.setFillColorRGB(*DK)
    c.rect(0, H - h, W, h, stroke=0, fill=1)
    c.setFillColorRGB(*BR)
    c.rect(0, H - h, W, 4, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    _draw_ltr(c, 34, H - h / 2 - 4, "Transparent TA", "TTA-B", 11)
    return c


def to_pdf(meta: dict, rows: list[dict], lang="ar") -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    has = _fonts()
    t = _t(lang)
    W, H = A4
    M = 34
    bio = io.BytesIO()
    c = canvas.Canvas(bio, pagesize=A4)
    c.setTitle(f'{meta.get("group") or t["title"]}')
    c.setAuthor(meta.get("teacher") or "Transparent TA")
    c.setSubject(t["title"])
    cols = [("no", 26), ("name", 140), ("user", 112), ("pw", 104), ("sig", W - 2 * M - 26 - 140 - 112 - 104)]
    tw = W - 2 * M
    x0 = W - M
    RH, TOP = 26, H - 64 - 14 - 40 - 12 - 24      # بداية الصفوف بعد الشريط والبيانات ورأس الجدول
    rpp = max(1, int((TOP - (M + 34)) // RH))
    pages = max(1, -(-len(rows) // rpp))

    def head(page):
        _band(c, W, H, 64, t, has)
        c.setFillColorRGB(1, 1, 1)
        _draw_rtl(c, W - M, H - 30, t["title"], "TTA-B", 20, has)
        _draw_rtl(c, W - M, H - 50, meta.get("group") or "", "TTA", 11, has, 300)
        # بطاقة البيانات
        y = H - 64 - 14
        c.setFillColorRGB(0.953, 0.941, 0.988)
        c.setStrokeColorRGB(0.85, 0.83, 0.93)
        c.roundRect(M, y - 40, tw, 40, 6, stroke=1, fill=1)
        items = [(t["group"], meta.get("group") or "-"), (t["date"], meta["date"]), (t["teacher"], meta.get("teacher") or "-"), (t["total"], str(len(rows)))]
        cw = tw / 4
        for i, (k, v) in enumerate(items):
            xr = x0 - i * cw - 10
            c.setFillColorRGB(*BR)
            _draw_rtl(c, xr, y - 15, k, "TTA", 8.5, has)
            c.setFillGray(0.1)
            _draw_rtl(c, xr, y - 31, v, "TTA-B", 10.5, has, cw - 16)
        # رأس الجدول
        yh = y - 40 - 12
        c.setFillColorRGB(*BR)
        c.rect(M, yh - 24, tw, 24, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        x = x0
        for k, wd in cols:
            _draw_rtl(c, x - 8, yh - 16, t[k], "TTA-B", 10, has, wd - 12)
            x -= wd
        c.setFillGray(0)
        # تذييل
        c.setStrokeGray(0.8)
        c.line(M, M + 26, W - M, M + 26)
        c.setFillGray(0.35)
        _draw_rtl(c, W - M, M + 14, t["conf"], "TTA", 8, has)
        _draw_rtl(c, W - M, M + 3, t["vnote"], "TTA", 7.5, has)
        _draw_ltr(c, M, M + 14, f'{page} / {pages}', "TTA-B", 9)
        c.setFillGray(0)
        return yh - 24

    page, y = 1, head(1)
    for i, r in enumerate(rows):
        if i and i % rpp == 0:
            c.showPage()
            page += 1
            y = head(page)
        if i % 2 == 0:
            c.setFillColorRGB(0.973, 0.965, 0.992)
            c.rect(M, y - RH, tw, RH, stroke=0, fill=1)
        c.setStrokeColorRGB(0.88, 0.86, 0.95)
        c.line(M, y - RH, W - M, y - RH)
        c.setFillGray(0)
        x = x0
        by = y - RH / 2 - 3.5
        for k, wd in cols:
            if k == "no":
                _draw_ltr(c, 0, by, str(r["seq"]), "TTA", 9.5, center=x - wd / 2)
            elif k == "name":
                _draw_rtl(c, x - 8, by, r["name"], "TTA", 10.5, has, wd - 14)
            elif k == "user":
                _draw_ltr(c, x - wd + 8, by, r["username"], "TTA-MB", 10, wd - 14)
            elif k == "pw":
                _draw_ltr(c, x - wd + 8, by, r["password"], "TTA-MB", 10.5, wd - 14)
            else:
                c.setFillGray(0.4)
                _draw_ltr(c, x - wd + 6, by, _sig(meta, r), "TTA-M", 7, wd - 10)
                c.setFillGray(0)
            x -= wd
        y -= RH
    c.setFillColorRGB(*BR)
    _draw_ltr(c, M, y - 16, meta["url"], "TTA-B", 9, 360)
    c.linkURL(meta["url"], (M, y - 20, M + 300, y - 6), relative=0)
    c.showPage()
    c.save()
    return bio.getvalue()


def _rtl_center(c, cx, y, text, font, size, has):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    clean = _clean(text, has)
    v = visual(clean, has)
    c.setFont(font, size)
    w = stringWidth(v, font, size)
    _actual(c, clean, lambda: c.drawString(cx - w / 2, y, v))


def _grad_band(c, W, y0, h, c1, c2, steps=36):
    """تدرّج أفقي-رأسي ناعم بمستطيلات متراصّة (يعمل في كل عارضات PDF)."""
    for k in range(steps):
        f = k / (steps - 1)
        c.setFillColorRGB(*(c1[n] + (c2[n] - c1[n]) * f for n in range(3)))
        c.rect(0, y0 + h - (k + 1) * h / steps, W, h / steps + 0.6, stroke=0, fill=1)


def _card_field(c, has, M, W, y, label, val, mono=True, size=15, copy_label=None, widgets=None, wname=None):
    """حقل بطاقة أنيق: بطاقة بيضاء بشريط جانبي، التسمية فوق القيمة، وزر «نسخ» على الطرف المقابل.
    القيمة مرسومة نصاً حقيقياً، وفوقها حقل نموذج شفاف للقراءة فقط (نقرة ثم Ctrl+C) وزر نسخ بإجراء JavaScript
    تدعمه عارضات Acrobat/Foxit؛ في متصفحات PDF يُحدّد الزر الحقل فقط، فالنسخ اليدوي هو الضمان."""
    h = 54
    c.setFillColorRGB(0.86, 0.84, 0.95)
    c.roundRect(M + 1.5, y - h - 1.5, W - 2 * M, h, 10, stroke=0, fill=1)        # ظل خفيف
    c.setFillColorRGB(1, 1, 1)
    c.setStrokeColorRGB(0.85, 0.82, 0.95)
    c.roundRect(M, y - h, W - 2 * M, h, 10, stroke=1, fill=1)
    c.setFillColorRGB(*BR)
    c.roundRect(W - M - 5, y - h + 8, 5, h - 16, 2.5, stroke=0, fill=1)            # شريط الحدّ
    c.setFillColorRGB(0.42, 0.38, 0.6)
    _draw_rtl(c, W - M - 16, y - 16, label, "TTA-B", 8.5, has)
    c.setFillGray(0.07)
    bw = 58 if copy_label else 0
    maxw = W - 2 * M - 40 - bw - 16
    if mono:
        _draw_ltr(c, M + bw + 14, y - 41, val, "TTA-MB", size, maxw)
    else:
        _draw_rtl(c, W - M - 16, y - 41, val, "TTA-B", size + 1, has, W - 2 * M - 40)
    if copy_label:
        bx, by, bh = M + 9, y - h / 2 - 11, 22
        c.setFillColorRGB(0.937, 0.918, 0.988)
        c.setStrokeColorRGB(*BR)
        c.setLineWidth(0.8)
        c.roundRect(bx, by, 48, bh, 11, stroke=1, fill=1)
        c.setLineWidth(1)
        c.setStrokeColorRGB(*BR)                                                   # أيقونة نسخ: ورقتان
        c.setFillColorRGB(1, 1, 1)
        c.roundRect(bx + 7, by + 6, 6.5, 8.5, 1.5, stroke=1, fill=1)
        c.roundRect(bx + 10, by + 8.5, 6.5, 8.5, 1.5, stroke=1, fill=1)
        c.setFillColorRGB(*BR)
        _draw_rtl(c, bx + 44, by + 7, copy_label, "TTA-B", 8, has)
        if widgets is not None and wname:
            widgets.append({"name": wname, "value": val, "field": (M + bw + 10, y - h + 6, W - M - 26, y - 6), "btn": (bx, by, bx + 48, by + bh)})


def _inject_widgets(pdf: bytes, widgets: list) -> bytes:
    """يضيف حقول نموذج شفافة (قيمة قابلة للتحديد والنسخ) وأزرار «نسخ» بإجراء JavaScript. أي فشل → نعيد PDF كما هو."""
    if not widgets:
        return pdf
    try:
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, StreamObject, TextStringObject
        w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
        page = w.pages[0]
        font = w._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                               NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
        annots = page.get("/Annots")
        annots = ArrayObject(annots.get_object()) if annots is not None else ArrayObject()
        fields = ArrayObject()

        def rect(r):
            return ArrayObject([FloatObject(x) for x in r])

        def empty_ap(r):
            st = StreamObject()
            st.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                       NameObject("/BBox"): rect((0, 0, r[2] - r[0], r[3] - r[1]))})
            st.set_data(b"")
            return w._add_object(st)

        for wd in widgets:
            r = wd["field"]
            fld = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"), NameObject("/FT"): NameObject("/Tx"),
                NameObject("/T"): TextStringObject(wd["name"]), NameObject("/V"): TextStringObject(wd["value"]), NameObject("/DV"): TextStringObject(wd["value"]),
                NameObject("/Ff"): NumberObject(1), NameObject("/F"): NumberObject(4), NameObject("/Rect"): rect(r),
                NameObject("/DA"): TextStringObject("/Helv 12 Tf 0 g"), NameObject("/TU"): TextStringObject(wd["value"]),
                NameObject("/AP"): DictionaryObject({NameObject("/N"): empty_ap(r)}), NameObject("/P"): page.indirect_reference})
            fr = w._add_object(fld)
            js = ('var f=this.getField("%s");try{f.setFocus();app.execMenuItem("SelectAll");app.execMenuItem("Copy");}catch(e){}' % wd["name"])
            b = wd["btn"]
            btn = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"), NameObject("/FT"): NameObject("/Btn"),
                NameObject("/T"): TextStringObject(wd["name"] + "_copy"), NameObject("/Ff"): NumberObject(65536), NameObject("/F"): NumberObject(4),
                NameObject("/Rect"): rect(b), NameObject("/TU"): TextStringObject("Copy"),
                NameObject("/AP"): DictionaryObject({NameObject("/N"): empty_ap(b)}), NameObject("/P"): page.indirect_reference,
                NameObject("/A"): DictionaryObject({NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject(js)})})
            br = w._add_object(btn)
            annots.append(fr); annots.append(br); fields.append(fr); fields.append(br)
        page[NameObject("/Annots")] = annots
        w._root_object[NameObject("/AcroForm")] = DictionaryObject({
            NameObject("/Fields"): fields, NameObject("/DA"): TextStringObject("/Helv 0 Tf 0 g"),
            NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): font})})})
        out = io.BytesIO()
        w.write(out)
        return out.getvalue()
    except Exception:
        return pdf


def to_pdf_single(meta: dict, r: dict, lang="ar") -> bytes:
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas
    has = _fonts()
    t = _t(lang)
    copy_lbl = "نسخ" if lang == "ar" else "Copy"
    W, H = A5
    bio = io.BytesIO()
    c = canvas.Canvas(bio, pagesize=A5)
    c.setTitle(f'{meta.get("group") or t["card"]} - {r["name"]}')
    c.setAuthor(meta.get("teacher") or "Transparent TA")
    c.setSubject(f'{t["sig"]}: {_sig(meta, r)}')
    M = 28
    widgets: list = []
    # خلفية الصفحة
    c.setFillColorRGB(0.965, 0.957, 0.992)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    # ترويسة متدرّجة بدوائر زخرفية شفافة
    HB = 150
    _grad_band(c, W, H - HB, HB, (0.231, 0.114, 0.541), (0.357, 0.184, 0.788))
    c.saveState()
    c.setFillAlpha(0.10)
    c.setFillColorRGB(1, 1, 1)
    c.circle(W - 34, H - 18, 78, stroke=0, fill=1)
    c.circle(40, H - HB + 6, 58, stroke=0, fill=1)
    c.setFillAlpha(0.14)
    c.setFillColorRGB(0.94, 0.54, 0.82)
    c.circle(W * 0.52, H - HB - 8, 40, stroke=0, fill=1)
    c.restoreState()
    c.setFillColorRGB(0.973, 0.965, 0.992)
    c.roundRect(-20, H - HB - 26, W + 40, 44, 22, stroke=0, fill=1)                   # حافة منحنية بين الترويسة والجسم
    # الشعار
    try:
        logo = Path(__file__).resolve().parent.parent / "static" / "img" / "icon-192.png"
        c.setFillColorRGB(1, 1, 1)
        c.circle(M + 24, H - 52, 25, stroke=0, fill=1)
        c.drawImage(str(logo), M + 7, H - 69, 34, 34, mask="auto", preserveAspectRatio=True)
    except Exception:
        pass
    c.setFillColorRGB(1, 1, 1)
    _draw_ltr(c, M + 58, H - 46, "Transparent TA", "TTA-B", 12)
    c.setFillColorRGB(0.82, 0.78, 0.97)
    _draw_ltr(c, M + 58, H - 60, meta["date"], "TTA", 8.5)
    c.setFillColorRGB(1, 1, 1)
    _draw_rtl(c, W - M, H - 52, t["card"], "TTA-B", 26, has)
    _draw_rtl(c, W - M, H - 74, meta.get("group") or "", "TTA", 11, has, W - 2 * M - 150)
    # اسم الطالب: بطاقة عائمة على الترويسة
    ny = H - 104
    c.setFillColorRGB(0.8, 0.77, 0.93)
    c.roundRect(M + 2, ny - 38, W - 2 * M, 44, 12, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.roundRect(M, ny - 36, W - 2 * M, 44, 12, stroke=0, fill=1)
    c.setFillColorRGB(0.42, 0.38, 0.6)
    _draw_rtl(c, W - M - 14, ny - 8, t["name"], "TTA-B", 8, has)
    c.setFillColorRGB(*DK)
    _draw_rtl(c, W - M - 14, ny - 27, r["name"], "TTA-B", 16, has, W - 2 * M - 30)
    y = ny - 54
    c.setFillColorRGB(0.45, 0.42, 0.62)
    _draw_rtl(c, W - M, y, t["copy"], "TTA", 8, has)
    y -= 12
    _card_field(c, has, M, W, y, t["user"], r["username"], copy_label=copy_lbl, widgets=widgets, wname="tta_username")
    y -= 66
    _card_field(c, has, M, W, y, t["pw"], r["password"], copy_label=copy_lbl, widgets=widgets, wname="tta_password")
    y -= 76
    # رابط الدخول
    c.setFillColorRGB(*BR)
    _draw_rtl(c, W - M, y, t["url"], "TTA-B", 9, has)
    c.setFillColorRGB(0.02, 0.38, 0.76)
    _draw_ltr(c, M, y - 14, meta["url"], "TTA-B", 10, W - 2 * M)
    c.linkURL(meta["url"], (M, y - 18, W - M, y - 4), relative=0)
    y -= 36
    # الخطوات بدوائر مرقّمة
    for i, s in enumerate(t["steps"], 1):
        c.setFillColorRGB(*BR)
        c.circle(W - M - 7, y + 3, 7, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        _draw_ltr(c, 0, y + 0.2, str(i), "TTA-B", 8, center=W - M - 7)
        c.setFillGray(0.18)
        _draw_rtl(c, W - M - 20, y, s, "TTA", 9.5, has, W - 2 * M - 26)
        y -= 20
    if meta.get("must"):
        c.setFillColorRGB(1, 0.94, 0.94)
        c.setStrokeColorRGB(0.93, 0.7, 0.72)
        c.roundRect(M, y - 8, W - 2 * M, 20, 8, stroke=1, fill=1)
        c.setFillColorRGB(0.69, 0, 0.13)
        _draw_rtl(c, W - M - 10, y - 1.5, t["must"], "TTA-B", 9, has, W - 2 * M - 20)
        y -= 22
    # لوحة التوقيع والتحقق
    sg = _sig(meta, r)
    top = 124
    if sg:
        c.setFillColorRGB(1, 1, 1)
        c.setStrokeColorRGB(0.85, 0.82, 0.95)
        c.roundRect(M, 34, W - 2 * M, top - 34, 10, stroke=1, fill=1)
        c.setFillColorRGB(0.973, 0.965, 0.992)
        c.roundRect(M + 8, 42, 76, 74, 8, stroke=0, fill=1)
        _qr(c, verify_url(meta, r), M + 13, 46, 66)
        c.linkURL(verify_url(meta, r), (M + 13, 46, M + 79, 112), relative=0)
        xr = W - M - 12
        c.setFillColorRGB(*DK)
        _draw_rtl(c, xr, top - 20, t["sig"], "TTA-B", 10.5, has)
        c.setFillGray(0.05)
        _draw_ltr(c, M + 96, top - 40, sg, "TTA-MB", 10, W - 2 * M - 108)
        c.setFillGray(0.32)
        _draw_rtl(c, xr, top - 58, f'{t["teacher"]}: {meta.get("teacher") or "-"}', "TTA", 8.5, has, W - 2 * M - 108)
        _draw_rtl(c, xr, top - 71, t["vscan"], "TTA", 8, has, W - 2 * M - 108)
    c.setFillGray(0.45)
    _draw_rtl(c, W - M, 20, t["conf"], "TTA", 7.5, has, W - 2 * M)
    c.showPage()
    c.save()
    return _inject_widgets(bio.getvalue(), widgets)


BUILD = {"pdf": to_pdf, "xlsx": to_xlsx, "csv": to_csv, "txt": to_txt, "docx": to_docx}
BUILD_ONE = {"pdf": to_pdf_single, "xlsx": to_xlsx, "csv": to_csv, "txt": to_txt, "docx": to_docx_single}


def build(fmt: str, meta: dict, rows: list[dict], lang="ar") -> bytes:
    return BUILD[fmt](meta, rows, lang)


def build_one(fmt: str, meta: dict, r: dict, lang="ar") -> bytes:
    if fmt in ("csv", "txt", "xlsx"):
        return BUILD_ONE[fmt](meta, [r], lang)
    return BUILD_ONE[fmt](meta, r, lang)


def build_zip(fmt: str, meta: dict, rows: list[dict], lang="ar") -> bytes:
    """ملف لكل طالب باسمه داخل الأرشيف (مباشرة بلا مجلد). تُفكّ تعارضات الأسماء المكررة برقم الطالب."""
    bio = io.BytesIO()
    used: set = set()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for r in rows:
            nm = one_name(meta, r, fmt, with_group=False)
            if nm.casefold() in used:
                nm = nm[: -(len(fmt) + 1)] + f' ({r["seq"]:03d}).{fmt}'
            used.add(nm.casefold())
            z.writestr(nm, build_one(fmt, meta, r, lang))
    return bio.getvalue()
