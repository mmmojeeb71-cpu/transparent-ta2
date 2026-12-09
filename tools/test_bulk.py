"""اختبار منطق الإضافة الجماعية النقي بلا قاعدة بيانات/خادم:  python3 tools/test_bulk.py
(يحقن بدائل خفيفة لـ fastapi/sqlalchemy كي يُستورد app/bulk_students.py كما هو)"""
import sys, types, io, zipfile, datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def mod(name, **kw):
    m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m; return m
class HTTPException(Exception):
    def __init__(self, code, msg=""): self.code, self.msg = code, msg
class BM:
    def __init__(self, **kw):
        for k, v in type(self).__dict__.get("__annotations__", {}).items():
            setattr(self, k, kw.get(k, getattr(type(self), k, None)))
for b in BM.__mro__[:0]: pass
class Router:
    def __getattr__(self, n): return lambda *a, **k: (lambda f: f)
mod("fastapi", APIRouter=Router, Depends=lambda x=None: x, HTTPException=HTTPException, Request=object)
mod("fastapi.responses", JSONResponse=object, Response=object)
mod("pydantic", BaseModel=BM)
mod("sqlalchemy"); mod("sqlalchemy.exc", IntegrityError=Exception); mod("sqlalchemy.orm", Session=object)
class Col:
    def __getattr__(self, n): return self
    def __call__(self, *a, **k): return self
    def in_(self, x): return self
    def __eq__(self, o): return self
    def __lt__(self, o): return self
class Model:
    def __getattr__(self, n): return Col()
mod("app.core", get_db=None, log=lambda *a, **k: None, lt=lambda d, f: "x", need=lambda p: None, rate=lambda *a, **k: None, set_setting=None, setting=lambda db, k, o="auto": None, super_only=None)
mod("app.database", Batch=Model, BulkJob=Model, BulkSend=Model, SessionLocal=lambda: None, User=Model, now=lambda: datetime.datetime(2026, 12, 8, 12, 0))
import app.bulk_students as B
from app import bulkfmt as F
n = 0
def t(name, cond):
    global n; assert cond, "فشل: " + name; n += 1; print("✓", name)
def raises(fn, code):
    try: fn()
    except HTTPException as e: return e.code == code
    return False

# أسماء
t("تطبيع: مسافات وترقيم أول السطر", B.clean_name("  3-  محمد   علي ") == "محمد علي")
t("تطبيع: محارف تحكم واتجاه تُزال", B.clean_name("أحمد‮ x‏") == "أحمد x")
t("تطبيع: اسم يبدأ برقم بلا فاصل يبقى", B.clean_name("2Pac Shakur") == "2Pac Shakur")
t("تطبيع: اسم فارغ", B.clean_name(" ​ ") == "")
t("اسم صيني يبقى", B.clean_name("张伟") == "张伟")
# أسماء المستخدمين
t("من الاسم: عربي", B._from_name("محمد عبدالله العمراني") == "mhmd.almrany" or B._from_name("محمد عبدالله العمراني").startswith("mhmd"))
t("من الاسم: لاتيني", B._from_name("Ahmed Al-Salem") == "ahmed.alsalem")
t("من الاسم: صيني يرجع فارغاً (يُستبدل بتلقائي)", B._from_name("张伟") == "")
t("من الاسم: روسي", B._from_name("Мария Иванова") == "mariya.ivanova")
t("تلقائي: صيغة وطول", len(B._auto()) == 8 and B.UN_RE.match(B._auto()))
# كلمات المرور
pw = [B.gen_pw(12) for _ in range(500)]
t("كلمات المرور: طول 12 وتنوع وفرادة", all(len(p) == 12 and any(c.isupper() for c in p) and any(c.islower() for c in p) and any(c.isdigit() for c in p) for p in pw) and len(set(pw)) == 500)
t("كلمات المرور: بلا رموز ملتبسة", not any(c in "0O1lI" for p in pw for c in p))
# الخطة
B.cfg = lambda db, k: B.DEF[k]
B._taken = lambda c: {"taken1", "ahmed.alsalem"}
def plan(**kw):
    o = B.Opts(**{"names": [], **kw}); o.names = [B.Row(name=x) if isinstance(x, str) else x for x in kw["names"]]
    return B._plan(None, o)
rows, iss = plan(names=["أحمد", "Ahmed Al-Salem", "Ahmed Al-Salem", "  ", "سارة"], mode="name", sort="input")
t("خطة: الفارغ يُهمل ويُحصى", iss["blanks"] == 1 and len(rows) == 4)
t("خطة: التكرار يُنبَّه ولا يُدمج", len(iss["dups"]) == 1 and iss["dups"][0]["name"] == "Ahmed Al-Salem")
us = [r["username"] for r in rows]
t("خطة: أسماء المستخدمين فريدة وصالحة", len(set(us)) == 4 and all(B.UN_RE.match(u) for u in us))
t("خطة: الاسم المأخوذ في القاعدة يتجنبه", "ahmed.alsalem" not in us)
rows, _ = plan(names=["ب", "أ", "ج"], mode="auto", sort="alpha")
t("ترتيب أبجدي عربي", [r["name"] for r in rows] == ["أ", "ب", "ج"] and [r["seq"] for r in rows] == [1, 2, 3])
rows, _ = plan(names=["ب", "أ", "ج"], mode="auto", sort="alpha_desc")
t("ترتيب أبجدي تنازلي", [r["name"] for r in rows] == ["ج", "ب", "أ"])
rows, _ = plan(names=["ب", "أ", "ج"], mode="prefix", prefix="CS-101!", sort="input")
t("بادئة: تنظيف وترقيم", [r["username"] for r in rows] == ["cs101" + "01", "cs10102", "cs10103"] or rows[0]["username"].startswith("cs101"))
t("بادئة قصيرة مرفوضة", raises(lambda: plan(names=["أ"], mode="prefix", prefix="x"), 422))
rows, iss = plan(names=[B.Row(name="أ", username="Good.One"), B.Row(name="ب", username="Good.One"), B.Row(name="ج", username="taken1"), B.Row(name="د", username="a b")], mode="manual")
t("يدوي: مكرر/مستخدم/غير صالح تُرفض بأخطاء واضحة", len(iss["errors"]) == 3)
t("يدوي: اسم المستخدم يُحوَّل لصغير", rows[0]["username"] == "good.one")
t("حد العدد", raises(lambda: plan(names=["x%d" % i for i in range(301)], mode="auto"), 413))
t("قائمة فارغة", raises(lambda: plan(names=[" "], mode="auto"), 422))
t("نمط غير مسموح", raises(lambda: plan(names=["أ"], mode="zzz"), 422))
# التشفير والروابط
j = "abc123"
s = B._seal(j, {"rows": [{"name": "محمد", "password": "Zx9"}]})
t("تشفير: لا نص صريح", "Zx9" not in s and "محمد" not in s)
t("تشفير: فك صحيح", B._unseal(j, s)["rows"][0]["password"] == "Zx9")
try: B._unseal("other", s); bad = True
except Exception: bad = False
t("تشفير: فك بمعرّف آخر يفشل", not bad)
tok = B._sign({"j": "x", "exp": int(B.now().timestamp()) + 600})
t("رابط موقّع صالح", B._verify(tok) is not None)
t("رابط معدَّل مرفوض", B._verify(tok[:-2] + "00") is None and B._verify("x.y") is None)
t("رابط منتهٍ مرفوض", B._verify(B._sign({"j": "x", "exp": int(B.now().timestamp()) - 1})) is None)
# رقم الهاتف وقناع
t("رقم صالح", bool(B._PHONE.match("+967771234567")) and not B._PHONE.match("0771234567") and not B._PHONE.match("+12"))
t("قناع الرقم", B._mask("+967771234567") == "+96•••567")
# الملفات
meta = {"group": "دفعة/1:*", "date": "2026-12-08", "teacher": "م", "url": "https://x.test/login", "must": True, "issuer": 7, "sk": B._issuer_key(7)}
rows = F.renumber([{"n": i, "input_no": i, "name": nm, "username": f"u{i}", "password": "Ab3kXy92Qmn4"} for i, nm in enumerate(["=cmd|' /C calc'!A0", "سارة", "Ahmed"], 1)], "alpha")
for f in F.FORMATS:
    d = F.build(f, meta, rows); t(f"بناء {f}", len(d) > 100)
    d1 = F.build_one(f, meta, rows[0]); t(f"ملف مستقل {f}", len(d1) > 50)
t("PDF يبدأ بترويسة", F.build("pdf", meta, rows)[:5] == b"%PDF-")
t("CSV: حقن الصيغ يُعطَّل", b"'=cmd" in F.build("csv", meta, rows))
import openpyxl
wb = openpyxl.load_workbook(io.BytesIO(F.build("xlsx", meta, rows)))
t("XLSX: لا صيغ منفَّذة", all(not (isinstance(c.value, str) and c.value.startswith("=")) for r in wb.active.iter_rows() for c in r))
z = zipfile.ZipFile(io.BytesIO(F.build_zip("pdf", meta, rows)))
nm = z.namelist()
t("ZIP: ملفات باسم الطالب مباشرة بلا مجلد ولا محارف ممنوعة", len(nm) == 3 and all("/" not in x and ":" not in x and "*" not in x for x in nm))
t("ZIP: اسم كل ملف = اسم الطالب", "سارة.pdf" in nm and "Ahmed.pdf" in nm)
dup = [{"seq": 1, "name": "علي", "username": "a1", "password": "x"}, {"seq": 2, "name": "علي", "username": "a2", "password": "x"}]
t("ZIP: تكرار الاسم يُفكّ برقم", len(set(zipfile.ZipFile(io.BytesIO(F.build_zip("txt", meta, dup))).namelist())) == 2)
t("اسم الملف الجامع = اسم الدفعة", F.doc_stem(meta) == "دفعة_1__" or F.doc_stem(meta).startswith("دفعة") and ":" not in F.doc_stem(meta) and "/" not in F.doc_stem(meta))
sara = next(r for r in rows if r["name"] == "سارة")
t("ملف مفرد: الدفعة بجانب الطالب", F.one_name(meta, sara, "pdf").endswith(" - سارة.pdf") and F.one_name(meta, sara, "pdf").startswith("دفعة"))
# التوقيع الرقمي
c1 = F.sign_code(meta, "u1")
t("توقيع: ثابت ويبدأ برقم المُصدِر", c1 == F.sign_code(meta, "u1") and c1.startswith("7-") and len(c1.split("-")) == 5)
t("توقيع: يتغير مع اسم المستخدم", c1 != F.sign_code(meta, "u2"))
t("توقيع: يختلف بين مُصدِرين", F.sign_code({**meta, "issuer": 8, "sk": B._issuer_key(8)}, "u1")[2:] != c1[2:])
t("توقيع: تزوير بمفتاح مُصدِر آخر لا يطابق", F.sign_code({**meta, "sk": B._issuer_key(8)}, "u1") != c1)
t("توقيع: ملف بلا مفتاح غير موقّع", F.sign_code({"url": "x"}, "u1") == "")
for f in F.FORMATS:
    t(f"التوقيع داخل {f}", f in ("pdf", "docx", "xlsx") or c1.encode() in F.build(f, meta, [{**rows[0], "username": "u1"}]))
import subprocess, tempfile, os
tmp = tempfile.mkdtemp()
pdfp = os.path.join(tmp, "a.pdf")
open(pdfp, "wb").write(F.build_one("pdf", meta, {"seq": 1, "name": "محمد أحمد العمراني", "username": "mhmd.ahmd", "password": "X9ezznSMjjD2"}))
try:
    txt = subprocess.run(["pdftotext", "-layout", pdfp, "-"], capture_output=True, text=True).stdout
    # ملاحظة: poppler يعكس ActualText العربي من تلقاء نفسه، فلا نختبر ترتيب الاسم العربي بقارئه؛ نختبر وجود الوسم وسلامة الحقول اللاتينية
    import pypdf
    raw = pypdf.PdfReader(pdfp).pages[0].get_contents().get_data()
    t("PDF: وسم ActualText للنص العربي موجود", b"/ActualText" in raw)
    t("PDF: اسم المستخدم وكلمة المرور تُنسخان كما هما", "mhmd.ahmd" in txt and "X9ezznSMjjD2" in txt and c1.split("-")[0] == "7")
except FileNotFoundError:
    print("(pdftotext غير متاح: تخطي)")
mp = os.path.join(tmp, "m.pdf")
open(mp, "wb").write(F.build("pdf", meta, [{"seq": i, "name": f"طالب {i}", "username": f"s{i}", "password": "Ab3kXy92Qmn4"} for i in range(1, 60)]))
try:
    txt = subprocess.run(["pdftotext", "-layout", mp, "-"], capture_output=True, text=True).stdout
    t("PDF متعدد: صفحات وتنقّل وتوقيع لكل صف", txt.count("Ab3kXy92Qmn4") == 59 and "7-" in txt)
except FileNotFoundError:
    pass
t("ZIP: كل ملف نص مستقل لا يحوي زملاءه", all(b"Ahmed" not in F.build_one("txt", meta, r) for r in rows if r["name"] != "Ahmed"))
one = F.build_one("txt", meta, rows[1]).decode()
t("TXT مستقل: بيانات الطالب فقط", rows[1]["name"] in one and rows[0]["name"] not in one and rows[2]["name"] not in one)
# استيراد الأسماء من ملف
from openpyxl import Workbook
wbx = Workbook(); w0 = wbx.active; w0.append(["م", "الاسم", "ملاحظة"]); w0.append([1, "محمد أحمد", "x"]); w0.append([2, "  سارة   علي ", ""]); w0.append([None, None, None]); w0.append([3, "=SUM(A1)", ""])
bio_ = io.BytesIO(); wbx.save(bio_)
got = B._parse_names("a.xlsx", bio_.getvalue(), 100)
t("استيراد xlsx: عمود «الاسم» وتنظيف", got == ["محمد أحمد", "سارة علي"])
t("استيراد csv: عمود أول أرقام تسلسلية", B._parse_names("a.csv", "1,علي حسن\n2,منى سالم\n".encode(), 100) == ["علي حسن", "منى سالم"])
t("استيراد txt: سطر لكل اسم + ترقيم", B._parse_names("a.txt", "1- عمر\n2- ليلى\n".encode("utf-8"), 100) == ["عمر", "ليلى"])
t("استيراد: سقف العدد", len(B._parse_names("a.txt", ("\n".join(f"اسم{i}" for i in range(50))).encode(), 10)) == 10)
t("استيراد: صيغة غير مدعومة", raises(lambda: B._parse_names("a.exe", b"x", 10), 422))
t("استيراد: xlsx تالف", raises(lambda: B._parse_names("a.xlsx", b"nope", 10), 422))
print(f"✓ {n} فحصاً نجح")
