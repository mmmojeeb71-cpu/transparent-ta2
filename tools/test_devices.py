"""v10.9.8: مصفوفة أجهزة: كل الصفحات الرئيسية على أحجام شاشات من 320px إلى 1920px (+أفقي): لا تمرير أفقي، لا أخطاء JS،
أزرار الشريط العلوي داخل الشاشة وغير متراكبة (تنزيلات/جرس/تواصل/حساب)، ونافذة التواصل ملء الشاشة.
ملاحظة صدق: المتصفح هنا Chromium حديث فقط؛ لا WebKit/Firefox ولا Android WebView قديم. البدائل القديمة تُفحص بأداة compat_fallbacks --check."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
VP = [(320, 568, 1), (360, 640, 1), (375, 667, 1), (390, 844, 1), (414, 896, 1), (480, 800, 0), (568, 320, 1), (768, 1024, 1), (820, 1180, 1), (1024, 768, 0), (1280, 800, 0), (1440, 900, 0), (1920, 1080, 0)]
AUTH = (("student", "/student"), ("admin", "/admin"), ("super", "/super"))
PUB = ("/", "/login", "/support")
def inter(a, b): return not (a["x"] + a["width"] <= b["x"] + 0.5 or b["x"] + b["width"] <= a["x"] + 0.5 or a["y"] + a["height"] <= b["y"] + 0.5 or b["y"] + b["height"] <= a["y"] + 0.5)
import json
from urllib.parse import urlparse
def social(ctx, who):
    def h(route):
        p = urlparse(route.request.url).path
        if not p.startswith("/api/social/"): return route.fallback()
        if p == "/api/social/config":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"role": "student" if who == "student" else "staff", "enabled": True, "community": True, "sep": False, "gender": "", "teacher": {"mode": "open"}}))
        route.fulfill(status=200, content_type="application/json", body="[]")
    ctx.route("**/api/social/**", h)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info if not ok else "")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob in VP:
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            for who, path in AUTH:
                c = b.new_context(locale="ar-SA", **o); c._as = who
                c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
                A.mock(c, True); social(c, who)
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + path); pg.wait_for_timeout(1700)
                t = f"({who},{w}x{h})"
                ov = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                check("لا تمرير أفقي " + t, ov <= 1, ov)
                ids = ["#tb-dl", "#tb-bell", "#tb-sc", "#tb-um"]
                bx = {i: pg.locator(i).bounding_box() for i in ids if pg.locator(i).count() and pg.locator(i).is_visible()}
                check("أزرار الشريط ظاهرة (تنزيلات/جرس/حساب) " + t, all(k in bx for k in ("#tb-dl", "#tb-bell", "#tb-um")), list(bx))
                inside = all(v["x"] >= -0.5 and v["x"] + v["width"] <= w + 0.5 for v in bx.values())
                check("الأزرار داخل الشاشة " + t, inside, bx)
                ks = list(bx)
                ok = all(not inter(bx[ks[i]], bx[ks[j]]) for i in range(len(ks)) for j in range(i + 1, len(ks)))
                check("الأزرار غير متراكبة " + t, ok, bx)
                ai = pg.locator(".ai-btn")
                if ai.count() and ai.is_visible():
                    a_ = ai.bounding_box(); check("زر المساعد لا يغطي أزرار الشريط " + t, all(not inter(a_, v) for v in bx.values()), a_)
                if who == "student" and pg.locator("#tb-sc").count() and pg.locator("#tb-sc").is_visible():
                    pg.locator("#tb-sc").click(); pg.wait_for_timeout(700)
                    d = pg.locator(".sc-d")
                    if d.count():
                        r = d.bounding_box(); check("نافذة التواصل ملء الشاشة " + t, abs(r["width"] - w) <= 1 and abs(r["height"] - h) <= 1, r)
                    else: check("نافذة التواصل تفتح " + t, False)
                c.close()
            for path in PUB:
                c = b.new_context(locale="ar-SA", **o); A.mock(c, True) if False else None
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
                pg.goto(base + path); pg.wait_for_timeout(900)
                ov = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                check(f"لا تمرير أفقي ({path},{w}x{h})", ov <= 1, ov); c.close()
        b.close()
    errs = [e for e in errs if "ViewTransition" not in e]
    check("لا أخطاء JS", not errs, errs[:3]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
