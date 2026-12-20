"""v10.9.1: زر تنزيل التطبيق (صيانة + تسجيل بريد / جاهز يفتح الرابط) وبطاقة مدير المنصة."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
LOG = []; ST = {"ready": False}
def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/app/status": return j({"ready": ST["ready"], "url": "/app" if ST["ready"] else ""})
        if p == "/api/app/notify": LOG.append(json.loads(r.post_data)); return j({"detail": "البريد الإلكتروني غير صالح"}, 422) if "@" not in LOG[-1]["email"] else j({"ok": True})
        if p == "/api/super/app" and r.method == "GET": return j({"mode": "maintenance", "url": "", "mirrors": "https://transparent-ta2.onrender.com\nhttps://transparent-ta2-zl69.onrender.com", "total": 2, "pending": 2, "items": [{"id": 1, "email": "a@x.com", "at": "2026-12-20 10:00", "notified": False}, {"id": 2, "email": "<b>b</b>@x.com", "at": "2026-12-20 11:00", "notified": False}]})
        if p == "/api/super/app/mirrors": LOG.append(("mirrors", json.loads(r.post_data))); return j({"ok": True, "mirrors": ["https://a.example.com"]})
        if p == "/api/super/app": LOG.append(("save", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/super/platform": return j({})
        if p == "/api/super/bulk/status": return j({})
        return route.fallback()
    ctx.route("**/api/**", h)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for who, path in (("student", "/student"), ("admin", "/admin"), ("super", "/super")):
            for w, h, mob in ((1366, 800, False), (360, 740, True)):
                o = {"viewport": {"width": w, "height": h}}
                if mob: o.update(is_mobile=True, has_touch=True)
                c = b.new_context(locale="ar-SA", **o); c._as = who
                c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
                A.mock(c, True); mount(c); ST["ready"] = False; LOG.clear()
                c.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda r: r.fulfill(status=200, content_type="text/html", body="<p>ok</p>"))
                c.route("https://up.example.com/api/app/health", lambda r: r.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body='{"ok":true,"v":"10.9.3"}'))
                c.route("https://down.example.com/api/app/health", lambda r: r.fulfill(status=503, content_type="text/plain", headers={"access-control-allow-origin": "*"}, body="This service has been suspended."))
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + path); pg.wait_for_timeout(1800)
                t = f"({who},{w})"
                def opener():
                    if mob: pg.locator("#tb-um").click(); pg.wait_for_timeout(200); pg.locator('#tb-menu [data-a="getapp"]').click()
                    else: pg.locator("#tb-app").click()
                btn = pg.locator("#tb-app") if not mob else pg.locator('#tb-menu [data-a="getapp"]')
                check("زر تنزيل التطبيق متاح (شريط أو قائمة الحساب) " + t, btn.count() == 1 and (mob or (btn.is_visible() and btn.bounding_box()["width"] >= 36 and btn.get_attribute("aria-label") == "تنزيل التطبيق")))
                opener(); pg.wait_for_timeout(500)
                check("رسالة تحت الصيانة وحقل البريد " + t, "تحت الصيانة" in pg.locator("dialog").inner_text() and pg.locator("#apem").count() == 1)
                pg.fill("#apem", "bad"); pg.locator("#apgo").click(); pg.wait_for_timeout(400)
                check("بريد غير صالح: رسالة خطأ ويبقى الزر " + t, "غير صالح" in pg.locator("#apmsg").inner_text() and pg.locator("#apgo").is_visible())
                pg.fill("#apem", "me@example.com"); pg.locator("#apgo").click(); pg.wait_for_timeout(400)
                check("النجاح لا يظهر إلا بعد رد الخادم " + t, "تم تسجيل بريدك" in pg.locator("#apmsg").inner_text() and LOG[-1]["email"] == "me@example.com")
                pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
                ST["ready"] = True
                with c.expect_page(timeout=3000) as np:
                    opener()
                check("عند الجاهزية يفتح صفحة التنزيل " + t, "/app" in np.value.url)
                np.value.close()
                if who == "super" and not mob:
                    pg.evaluate("go('pf')"); pg.wait_for_timeout(1500)
                    check("بطاقة مدير المنصة تعرض المنتظرين نصاً آمناً " + t, pg.locator("#apl li").count() == 2 and "<b>" in pg.locator("#apl li").nth(1).inner_text() and pg.locator("#apl b").count() == 0)
                    check("حقل الروابط الاحتياطية مملوء بالرابطين " + t, pg.locator("#ap_mr").input_value().count("onrender.com") == 2)
                    pg.fill("#ap_mr", "https://a.example.com"); pg.locator('[data-a="apmsave"]').click(); pg.wait_for_timeout(500)
                    check("حفظ الروابط يرسل النص ويعيد الصيغة المنظّفة " + t, any(x[0] == "mirrors" and "a.example.com" in x[1]["text"] for x in LOG if isinstance(x, tuple)) and pg.locator("#ap_mr").input_value() == "https://a.example.com")
                    pg.fill("#ap_mr", "https://up.example.com\nhttps://down.example.com\nhttp://skip.example.com"); pg.locator('[data-a="apmtest"]').click(); pg.wait_for_timeout(1500)
                    tt = pg.locator("#ap_mt").inner_text()
                    check("اختبار الروابط: يعمل/لا يعمل، ويتجاهل http " + t, "up.example.com — ✅" in tt and "down.example.com — ❌" in tt and "skip.example.com" not in tt, tt)
                    pg.locator("#ap_m").select_option("ready"); pg.locator('[data-a="apsave"]').click(); pg.wait_for_timeout(500)
                    check("حفظ الحالة يرسل الوضع " + t, any(x[0] == "save" and x[1]["mode"] == "ready" for x in LOG if isinstance(x, tuple)))
                check("لا تمرير أفقي " + t, pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                pg.close(); c.close()
        b.close()
    real = [e for e in errs if "ViewTransition" not in e]
    check("بلا أخطاء صفحة", not real, real[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
