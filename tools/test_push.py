"""منطق الإشعارات والإعلانات النقي: حالة VAPID، تعقيم الحمولة، قواعد الروابط (منع //evil)."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
F = []
def ok(n, c): F.append(bool(c)); print(("PASS " if c else "FAIL ") + n)
for k in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"): os.environ.pop(k, None)
from app import push
from app.engage_rules import internal_ok, link_ok
ok("بلا مفاتيح: غير مفعّل ويذكر الناقص", not push.vapid()["enabled"] and "VAPID_PUBLIC_KEY" in push.status_text())
ok("push_users بلا تفعيل يعيد False ولا يرمي", push.push_users([1, 2], "t") is False)
os.environ["VAPID_PUBLIC_KEY"], os.environ["VAPID_PRIVATE_KEY"] = "pub", "prv"
sys.modules["pywebpush"] = types.SimpleNamespace(webpush=lambda **k: None, WebPushException=Exception)
ok("مع المفاتيح والمكتبة: مفعّل", push.vapid()["enabled"] and push.status_text() == "مفعّل")
got = {}
class T:                                                   # يلتقط الحمولة بدل تشغيل خيط حقيقي
    def __init__(self, target, daemon): self.t = target
    def start(self): self.t()
push.threading.Thread = T; push._send_all = lambda ids, payload: got.update(ids=ids, p=payload)
ok("يعيد True ويزيل التكرار والفارغ", push.push_users([3, 3, 0, 4], "ع" * 200, "ب" * 400, "//evil.com") is True and got["ids"] == [3, 4])
ok("الحمولة مقصوصة والرابط الخارجي ممنوع", len(got["p"]["title"]) == 80 and len(got["p"]["body"]) == 180 and got["p"]["url"] == "/student")
push.push_users([1], "x", "", "/student#mat"); ok("الرابط الداخلي يمر", got["p"]["url"] == "/student#mat")
for u, e in (("/student#mat", True), ("/student", True), ("//evil.com", False), ("https://x.com", False), ("javascript:alert(1)", False), ("/a b", False), ("", False)):
    ok(f"internal_ok({u!r}) = {e}", internal_ok(u) is e)
for u, e in (("https://example.com/a?b=1", True), ("http://x.io", True), ("/student", True), ("//evil.com", False), ("javascript:alert(1)", False), ("data:text/html,x", False), ("ftp://x.com", False), ("https://a b", False)):
    ok(f"link_ok({u!r}) = {e}", link_ok(u) is e)
n = sum(F); print(f"\n{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
