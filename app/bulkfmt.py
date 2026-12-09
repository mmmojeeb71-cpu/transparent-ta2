"""مولّدات ملفات بيانات دخول الطلاب: PDF / XLSX / CSV / TXT / DOCX + ملف مستقل لكل طالب + ZIP.
لا تلمس قاعدة البيانات: تستلم بيانات جاهزة (rows) وتُرجع bytes.

PDF عربي: reportlab لا يشكّل الحروف العربية ولا يرتّب الاتجاهات، فنفعل ذلك هنا (ويُفضَّل
arabic_reshaper و python-bidi إن وُجدا). الخط: DejaVu Sans المرفق في app/assets/fonts.
حقول الاعتماد (اسم المستخدم/كلمة السر/الرابط) تُرسم LTR كما هي بلا أي معالجة اتجاه كي لا تنعكس أبداً."""
from __future__ import annotations

import csv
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
    "ar": {"title": "بيانات دخول الطلاب", "no": "م", "name": "الاسم", "user": "اسم المستخدم", "pw": "كلمة المرور", "group": "المجموعة",
           "date": "التاريخ", "teacher": "المعيد", "url": "رابط الدخول", "conf": "سرّي: سلّم لكل طالب بياناته وحده، ولا تنشر هذا الملف.",
           "steps": ["افتح رابط الدخول من المتصفح.", "أدخل اسم المستخدم وكلمة المرور كما هما.", "غيّر كلمة المرور عند طلب المنصة ذلك."],
           "card": "بطاقة دخول", "scan": "امسح للوصول إلى صفحة الدخول", "total": "العدد", "must": "سيُطلب منك تغيير كلمة المرور عند أول دخول."},
    "en": {"title": "Student login credentials", "no": "#", "name": "Name", "user": "Username", "pw": "Password", "group": "Group",
           "date": "Date", "teacher": "Instructor", "url": "Login URL", "conf": "Confidential: hand each student only their own details; do not publish this file.",
           "steps": ["Open the login link in your browser.", "Enter the username and password exactly as shown.", "Change your password when asked."],
           "card": "Login card", "scan": "Scan to open the login page", "total": "Total", "must": "You will be asked to change your password at first login."},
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


# ───────────────────────── CSV / TXT / XLSX / DOCX
def _cell(x):
    x = "" if x is None else str(x)
    return "'" + x if x[:1] in ("=", "+", "-", "@", "\t", "\r") else x


def to_csv(meta: dict, rows: list[dict], lang="ar") -> bytes:
    t = _t(lang)
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow([t["no"], t["name"], t["user"], t["pw"], t["group"], t["url"]])
    for r in rows:
        w.writerow([r["seq"], _cell(r["name"]), r["username"], r["password"], _cell(meta.get("group", "")), meta["url"]])
    return ("﻿" + b.getvalue()).encode("utf-8")


def to_txt(meta: dict, rows: list[dict], lang="ar") -> bytes:
    t = _t(lang)
    out = [t["title"], f'{t["group"]}: {meta.get("group", "") or "-"}', f'{t["date"]}: {meta["date"]}', f'{t["url"]}: {meta["url"]}', "=" * 48]
    for r in rows:
        out += [f'{r["seq"]}. {r["name"]}', f'   {t["user"]}: {r["username"]}', f'   {t["pw"]}: {r["password"]}', ""]
    out += ["-" * 48, t["conf"]]
    return ("\n".join(out) + "\n").encode("utf-8")


def to_xlsx(meta: dict, rows: list[dict], lang="ar") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    t = _t(lang)
    wb = Workbook()
    ws = wb.active
    ws.title = safe_name(t["title"], "Students", 28)
    ws.sheet_view.rightToLeft = lang == "ar"
    ws.append([t["no"], t["name"], t["user"], t["pw"], t["group"], t["url"]])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="5B2FC9")
        c.alignment = Alignment(horizontal="center", vertical="center")
    for r in rows:
        ws.append([r["seq"], _cell(r["name"]), _cell(r["username"]), _cell(r["password"]), _cell(meta.get("group", "")), meta["url"]])
    for col, wd in zip("ABCDEF", (6, 34, 22, 20, 22, 34)):
        ws.column_dimensions[col].width = wd
    ws.freeze_panes = "A2"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def _rtl_par(p, on):
    if not on:
        return
    from docx.oxml import OxmlElement
    ppr = p._p.get_or_add_pPr()
    ppr.append(OxmlElement("w:bidi"))
    for r in p.runs:
        rpr = r._r.get_or_add_rPr()
        rpr.append(OxmlElement("w:rtl"))


def to_docx(meta: dict, rows: list[dict], lang="ar") -> bytes:
    import docx
    t = _t(lang)
    rtl = lang == "ar"
    d = docx.Document()
    d.add_heading(t["title"], 1)
    for k, v in ((t["group"], meta.get("group", "") or "-"), (t["date"], meta["date"]), (t["url"], meta["url"])):
        p = d.add_paragraph(f"{k}: {v}")
        _rtl_par(p, rtl)
    tb = d.add_table(rows=1, cols=4)
    tb.style = "Table Grid"
    for c, h in zip(tb.rows[0].cells, (t["no"], t["name"], t["user"], t["pw"])):
        c.text = h
        for p in c.paragraphs:
            for r in p.runs:
                r.bold = True
            _rtl_par(p, rtl)
    for r in rows:
        cells = tb.add_row().cells
        for c, v in zip(cells, (str(r["seq"]), r["name"], r["username"], r["password"])):
            c.text = v
            for p in c.paragraphs:
                _rtl_par(p, rtl and c is cells[1])
    p = d.add_paragraph(t["conf"])
    _rtl_par(p, rtl)
    bio = io.BytesIO()
    d.save(bio)
    return bio.getvalue()


def to_docx_single(meta: dict, r: dict, lang="ar") -> bytes:
    return to_docx(meta, [r], lang)


# ───────────────────────── PDF
_FONT_READY: dict = {}


def _fonts():
    if _FONT_READY:
        return _FONT_READY["has"]
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    reg = TTFont("TTA", str(FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(reg)
    pdfmetrics.registerFont(TTFont("TTA-B", str(FONTS / "DejaVuSans-Bold.ttf")))
    cm = reg.face.charToGlyph
    _FONT_READY["has"] = lambda cp: cp in cm
    return _FONT_READY["has"]


def _clean(s: str, has) -> str:
    return "".join(c if (has(ord(c)) or c in " \n") else "?" for c in s)


def _draw_rtl(c, x_right, y, text, font, size, has, maxw=None):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    v = visual(_clean(text, has), has)
    while maxw and stringWidth(v, font, size) > maxw and size > 6:
        size -= 0.5
    c.setFont(font, size)
    c.drawRightString(x_right, y, v)


def _draw_ltr(c, x_left, y, text, font, size, maxw=None):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    while maxw and stringWidth(text, font, size) > maxw and size > 6:
        size -= 0.5
    c.setFont(font, size)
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


def to_pdf(meta: dict, rows: list[dict], lang="ar") -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    has = _fonts()
    t = _t(lang)
    W, H = A4
    bio = io.BytesIO()
    c = canvas.Canvas(bio, pagesize=A4)
    c.setTitle(t["title"])
    c.setAuthor("Transparent TA")
    M = 36
    # أعمدة (من اليمين): م، الاسم، اسم المستخدم، كلمة المرور
    cols = [("no", 28), ("name", 205), ("user", 150), ("pw", 130)]
    tw = sum(w for _, w in cols)
    x0 = (W + tw) / 2

    def head(page):
        y = H - M
        _draw_rtl(c, W - M, y, t["title"], "TTA-B", 17, has)
        y -= 20
        line = f'{t["group"]}: {meta.get("group") or "-"}   |   {t["date"]}: {meta["date"]}   |   {t["total"]}: {len(rows)}'
        _draw_rtl(c, W - M, y, line, "TTA", 9.5, has)
        y -= 14
        _draw_rtl(c, W - M, y, f'{t["teacher"]}: {meta.get("teacher") or "-"}', "TTA", 9.5, has)
        y -= 14
        _draw_ltr(c, M, y + 14, f"page {page}", "TTA", 8)
        y -= 6
        c.setFillColorRGB(0.357, 0.184, 0.788)
        c.rect(x0 - tw, y - 20, tw, 22, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        x = x0
        for k, wd in cols:
            _draw_rtl(c, x - 6, y - 14, t[k], "TTA-B", 10, has)
            x -= wd
        c.setFillGray(0)
        return y - 22

    page, y = 1, head(1)
    for i, r in enumerate(rows):
        if y < M + 60:
            c.setFont("TTA", 8)
            c.showPage()
            page += 1
            y = head(page)
        rh = 24
        if i % 2 == 0:
            c.setFillGray(0.95)
            c.rect(x0 - tw, y - rh + 5, tw, rh, stroke=0, fill=1)
            c.setFillGray(0)
        x = x0
        for k, wd in cols:
            if k == "no":
                _draw_ltr(c, x - wd + 6, y - 9, str(r["seq"]), "TTA", 10)
            elif k == "name":
                _draw_rtl(c, x - 6, y - 9, r["name"], "TTA", 11, has, wd - 12)
            elif k == "user":
                _draw_ltr(c, x - wd + 6, y - 9, r["username"], "TTA-B", 10, wd - 12)
            else:
                _draw_ltr(c, x - wd + 6, y - 9, r["password"], "TTA-B", 10.5, wd - 12)
            x -= wd
        y -= rh
    y -= 6
    _draw_ltr(c, M, y - 4, meta["url"], "TTA", 9, 300)
    _draw_rtl(c, W - M, y - 18, t["conf"], "TTA", 9, has)
    c.showPage()
    c.save()
    return bio.getvalue()


def to_pdf_single(meta: dict, r: dict, lang="ar") -> bytes:
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas
    has = _fonts()
    t = _t(lang)
    W, H = A5
    bio = io.BytesIO()
    c = canvas.Canvas(bio, pagesize=A5)
    c.setTitle(f'{t["card"]} {r["seq"]:03d}')
    c.setAuthor("Transparent TA")
    M = 30
    c.setFillColorRGB(0.357, 0.184, 0.788)
    c.rect(0, H - 70, W, 70, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    _draw_rtl(c, W - M, H - 38, t["card"], "TTA-B", 18, has)
    _draw_rtl(c, W - M, H - 56, f'{meta.get("group") or ""}', "TTA", 10, has, W - 2 * M)
    c.setFillGray(0)
    y = H - 110
    _draw_rtl(c, W - M, y, t["name"], "TTA", 9, has)
    _draw_rtl(c, W - M, y - 22, r["name"], "TTA-B", 17, has, W - 2 * M)
    y -= 62
    for lab, val in ((t["user"], r["username"]), (t["pw"], r["password"])):
        c.setFillGray(0.4)
        _draw_rtl(c, W - M, y, lab, "TTA", 9, has)
        c.setFillGray(0.96)
        c.roundRect(M, y - 38, W - 2 * M, 30, 6, stroke=0, fill=1)
        c.setFillGray(0)
        _draw_ltr(c, M + 12, y - 28, val, "TTA-B", 15, W - 2 * M - 24)
        y -= 62
    c.setFillGray(0.4)
    _draw_rtl(c, W - M, y + 4, t["url"], "TTA", 9, has)
    _draw_ltr(c, M, y - 10, meta["url"], "TTA-B", 9.5, W - 2 * M)
    c.setFillGray(0)
    y -= 36
    for i, s in enumerate(t["steps"], 1):
        _draw_rtl(c, W - M, y, f"{i}. {s}", "TTA", 9.5, has, W - 2 * M - 80)
        y -= 15
    if meta.get("must"):
        _draw_rtl(c, W - M, y - 2, t["must"], "TTA-B", 9, has, W - 2 * M - 80)
    _qr(c, meta["url"], M, 36, 64)
    c.setFillGray(0.45)
    _draw_rtl(c, W - M, 36, t["conf"], "TTA", 8, has, W - 2 * M - 80)
    c.showPage()
    c.save()
    return bio.getvalue()


BUILD = {"pdf": to_pdf, "xlsx": to_xlsx, "csv": to_csv, "txt": to_txt, "docx": to_docx}
BUILD_ONE = {"pdf": to_pdf_single, "xlsx": to_xlsx, "csv": to_csv, "txt": to_txt, "docx": to_docx_single}


def one_name(r: dict, fmt: str) -> str:
    return f'Student_{r["seq"]:03d}_Login.{fmt}'


def build(fmt: str, meta: dict, rows: list[dict], lang="ar") -> bytes:
    return BUILD[fmt](meta, rows, lang)


def build_one(fmt: str, meta: dict, r: dict, lang="ar") -> bytes:
    if fmt in ("csv", "txt", "xlsx"):
        return BUILD_ONE[fmt](meta, [r], lang)
    return BUILD_ONE[fmt](meta, r, lang)


def build_zip(fmt: str, meta: dict, rows: list[dict], lang="ar") -> bytes:
    folder = safe_name(f'{meta.get("group") or "students"}_{meta["date"]}', "students", 80)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for r in rows:
            z.writestr(f"{folder}/{one_name(r, fmt)}", build_one(fmt, meta, r, lang))
    return bio.getvalue()
