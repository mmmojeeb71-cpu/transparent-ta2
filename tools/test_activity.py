import os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.activity import activity as A
t = datetime(2026, 12, 18); F = []
def ok(n, c): F.append(bool(c)); print(("PASS " if c else "FAIL ") + n)
ok("موقوف = معطّل ولو ظهر الآن", A("suspended", t, 14, t) == "disabled")
ok("لم يدخل قط", A("active", None, 14, t) == "never")
ok("ضمن المدة = نشط (الحد الدقيق شامل)", A("active", t - timedelta(days=14), 14, t) == "active" and A("active", t, 14, t) == "active")
ok("بعد المدة = غير نشط", A("active", t - timedelta(days=14, seconds=1), 14, t) == "inactive")
ok("المدة قابلة للتغيير", A("active", t - timedelta(days=5), 3, t) == "inactive" and A("active", t - timedelta(days=5), 7, t) == "active")
n = sum(F); print(f"{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
