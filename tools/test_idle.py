"""اختبار منطق انتهاء الجلسة بالخمول (_idle_expired) بمستخرج الدالة من core.py مع بدائل، لعدم توفر sqlalchemy.
تشغيل:  python3 tools/test_idle.py"""
import pathlib, re, sys, time
from datetime import datetime, timedelta, timezone

src = (pathlib.Path(__file__).resolve().parents[1] / "app" / "core.py").read_text(encoding="utf8")
code = re.search(r"def _idle_expired.*?(?=\n\n\n_SEEN: dict = \{\})", src, re.S).group(0)
nowf = lambda: datetime.now(timezone.utc).replace(tzinfo=None)


def mk(mins, seen_age, at_age):
    class R: pass
    class Q:
        def filter(self, *a): return self
        def first(self):
            r = R(); r.at = nowf() - timedelta(minutes=at_age); return r
    class DB:
        c = 0
        def query(self, *a): return Q()
        def commit(self): DB.c += 1
        def rollback(self): pass
    class F:
        def __eq__(s, o): return True
    class UserSeen: user_id = F()
    class U: id = 1; token = "t"
    g = dict(setting=lambda db, k, owner=None: str(mins), time=time, SEEN_EVERY=300, timedelta=timedelta, now=nowf,
             UserSeen=UserSeen, Session=object, User=object, _SEEN={})
    if seen_age is not None: g["_SEEN"][1] = time.time() - seen_age
    exec(code, g)
    u = U(); r = g["_idle_expired"](DB(), u); return r, u.token, DB.c

cases = [("معطّل", mk(0, None, 999), (False, "t", 0)), ("خامل فوق الحد", mk(30, None, 40), (True, "", 1)),
         ("نشط", mk(30, None, 10), (False, "t", 0)), ("حديث في الذاكرة", mk(30, 100, 999), (False, "t", 0)),
         ("حد أدنى 10 (5 يُتجاهل)", mk(5, None, 999), (False, "t", 0)), ("قيمة نصية خاطئة", mk("x", None, 999), (False, "t", 0))]
bad = 0
for n, got, want in cases:
    ok = got == want; bad += not ok; print("PASS" if ok else "FAIL", n, got)
print(f"{len(cases)-bad}/{len(cases)}"); sys.exit(bad)
