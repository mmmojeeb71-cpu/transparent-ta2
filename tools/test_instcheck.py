"""اختبار قواعد الفحص المسبق لطلب المؤسسة (نقي بلا قاعدة بيانات):  python3 tools/test_instcheck.py"""
import re
from pathlib import Path

src = (Path(__file__).resolve().parent.parent / "app" / "institutions.py").read_text(encoding="utf-8")
a, b = src.index("DISPOSABLE = "), src.index("def check_db")
ns = {"re": re, "MAIL_RE": re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")}
exec(src[a:b], ns)
cr = ns["check_rules"]
ok = dict(name="مدرسة الفجر الأساسية", contact_name="أحمد علي", email="head@fajr.edu.ye", phone="+967771234567", website="https://fajr.edu.ye",
          expected_students=400, expected_staff=30, country="اليمن", lat=15.36, lng=44.19)
n = 0
def t(name, cond):
    global n; assert cond, "فشل: " + name; n += 1; print("✓", name)
e, w = cr(ok); t("طلب سليم بلا أخطاء ولا تحذيرات", not e and not w)
e, w = cr({**ok, "email": "x@mailinator.com"}); t("بريد مؤقت مرفوض", len(e) == 1)
e, w = cr({**ok, "email": "head@gmail.com"}); t("بريد مجاني تحذير فقط", not e and len(w) == 1)
e, w = cr({**ok, "name": "aaaa"}); t("اسم عبثي مرفوض", len(e) == 1)
e, w = cr({**ok, "name": "123"}); t("اسم أرقام مرفوض", len(e) == 1)
e, w = cr({**ok, "phone": "111111"}); t("هاتف مكرر الأرقام مرفوض", len(e) == 1)
e, w = cr({**ok, "website": "not a site"}); t("موقع غير صالح مرفوض", len(e) == 1)
e, w = cr({**ok, "lat": 40, "lng": 10}); t("موقع خارج اليمن تحذير", not e and len(w) == 1)
e, w = cr({**ok, "expected_staff": 900}); t("موظفون أكثر من الطلاب تحذير", not e and len(w) == 1)
e, w = cr({**ok, "email": "noreply@fajr.edu.ye"}); t("بريد noreply مرفوض", len(e) == 1)
e, w = cr({"phone": "12"}); t("فحص جزئي للحقل المعدَّل فقط", len(e) == 1)
print(f"✓ {n} فحصاً نجح")
