import os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import username_rules as U
t = datetime(2026, 12, 18); F = []
def ok(n, c): F.append(bool(c)); print(("PASS " if c else "FAIL ") + n)
ok("أول تغيير مسموح", U.check(0, None, t, "ali", "ali2")[0])
ok("صيغة خاطئة: عربي/قصير/مسافة/أحرف كبيرة تُطبَّع", not U.check(0, None, t, "a", "علي")[0] and not U.check(0, None, t, "a", "ab")[0] and not U.check(0, None, t, "a", "a b c")[0] and U.check(0, None, t, "a", "ABC123")[0])
ok("نفس الاسم مرفوض", not U.check(0, None, t, "ali", " ALI ")[0])
ok("محجوز مرفوض", not U.check(0, None, t, "ali", "admin")[0])
ok("قبل 14 يوماً مرفوض مع عدد الأيام", (lambda r: (not r[0]) and "14" in r[1])(U.check(1, t, t, "abc1", "abc2")) and not U.check(1, t - timedelta(days=13, hours=23), t, "abc1", "abc2")[0])
ok("بعد 14 يوماً مسموح", U.check(1, t - timedelta(days=14), t, "abc1", "abc2")[0])
ok("الثالث مرفوض مهما طال الزمن", not U.check(2, t - timedelta(days=400), t, "abc2", "abc3")[0])
s = U.status(1, t - timedelta(days=3), t)
ok("status: متبقٍ 1 وموعد قادم بعد 11 يوماً", s["left"] == 1 and s["next_at"] == t + timedelta(days=11))
ok("status: لا موعد حين لا شيء متبقٍ", U.status(2, t, t)["next_at"] is None and U.status(2, t, t)["left"] == 0)
n = sum(F); print(f"{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
