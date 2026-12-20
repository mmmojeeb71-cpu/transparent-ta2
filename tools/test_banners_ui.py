"""v10.9.0: شريط البنرات المتعددة للطالب (تبديل/مؤشرات/إيقاف/لوحة المفاتيح/تقليل الحركة) + الفيديو الترويجي + إدارة المعيد."""
import base64, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
LOG = []; ST = {"n": 3, "promo": True}
def items(n): return [{"id": i + 1, "title": f"بانر {i+1}", "descr": "وصف" if i == 0 else "", "alt": f"صورة {i+1}", "link": "https://example.org/x" if i == 0 else "", "v": 1} for i in range(n)]
ADMIN = {"items": [{"id": i, "title": f"بانر {i}", "descr": "", "alt": "", "link": "", "status": "published", "order": i, "start": "", "end": "", "size": 90000, "v": 1, "live": True} for i in (1, 2, 3)],
         "limits": {"max": 3, "secs": 2, "auto": True, "anim": "fade", "promo": True, "promo_mb": 30, "promo_sec": 90, "quota_mb": 500}, "used": 300000, "quota": 524288000, "quota_state": "ok"}

def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/banners": return j({"items": items(ST["n"]), "secs": 2, "auto": True, "anim": "fade"})
        if re.match(r"/api/banners/\d+/image$", p): return route.fulfill(status=200, content_type="image/png", body=PNG)
        if p == "/api/promo": return j({"enabled": ST["promo"], "item": {"id": 1, "kind": "youtube", "title": "تعريف بالمادة", "ref": "dQw4w9WgXcQ", "dur": 60, "has_cover": False, "status": "published", "v": 1}} if ST["promo"] else {"enabled": False, "item": None})
        if p == "/api/admin/banners": return j(ADMIN)
        if p == "/api/admin/promo": return j({"item": None, "limits": ADMIN["limits"], "used": 0, "quota": 1})
        if p == "/api/admin/banners-order": LOG.append(("order", json.loads(r.post_data))); return j({"ok": True})
        if re.match(r"/api/admin/banners/\d+$", p) and r.method == "DELETE": LOG.append(("del", p)); return j({"ok": True})
        if p == "/api/admin/announce/status": return j({"students": 5, "with_push": 1, "push_status": "x", "push_enabled": True})
        if p == "/api/batches": return j([])
        return route.fallback()
    ctx.route("**/api/**", h)

def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob in ((1366, 800, False), (360, 740, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            for rm in ("no-preference", "reduce"):
                c = b.new_context(locale="ar-SA", reduced_motion=rm, **o); c._as = "student"
                c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
                A.mock(c, True); mount(c)
                c.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda r: r.fulfill(status=200, content_type="text/html", body="<p>ok</p>"))
                ST.update(n=3, promo=True)
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(2200)
                t = f"({w},{rm})"
                check("شريط بثلاث شرائح بمؤشرات " + t, pg.locator(".bslide").count() == 3 and pg.locator(".bdots button").count() == 3)
                check("شريحة واحدة ظاهرة فقط " + t, pg.locator(".bslide.on").count() == 1 and pg.locator('.bslide[aria-hidden="true"]').count() == 2)
                check("الشريحة المخفية بلا روابط قابلة للتركيز " + t, pg.evaluate("[...document.querySelectorAll('.bslide:not(.on) a')].every(a=>a.tabIndex===-1)"))
                check("نص بديل للصورة " + t, pg.locator(".bslide img").first.get_attribute("alt") == "صورة 1")
                check("العنوان والوصف نص آمن " + t, "بانر 1" in pg.locator(".bslide figcaption").first.text_content())
                check("أسهم ومؤشرات بأسماء وصولية " + t, pg.locator(".bnav[aria-label]").count() == 2 and pg.locator(".bdots button[aria-label]").count() == 3)
                if rm == "reduce":
                    pg.wait_for_timeout(2600)
                    check("تقليل الحركة: لا تبديل تلقائي ولا زر إيقاف " + t, pg.locator(".bslide.on").get_attribute("aria-label") == "1 من 3" and pg.locator(".bpp").is_hidden())
                else:
                    pg.wait_for_timeout(2600)
                    check("تبديل تلقائي بعد المدة " + t, pg.locator(".bslide.on").get_attribute("aria-label") != "1 من 3")
                    pg.locator(".bpp").click(); a = pg.locator(".bslide.on").get_attribute("aria-label"); pg.mouse.move(0, 0); pg.wait_for_timeout(2600)
                    check("زر الإيقاف يوقف التبديل " + t, pg.locator(".bslide.on").get_attribute("aria-label") == a)
                pg.locator(".bdots button").nth(2).click(); pg.wait_for_timeout(200)
                check("المؤشر ينقل للشريحة " + t, pg.locator(".bslide.on").get_attribute("aria-label") == "3 من 3" and pg.locator('.bdots button[aria-current="true"]').count() == 1)
                pg.locator(".bnext").click(); pg.wait_for_timeout(200)
                check("السهم التالي يلتف للأولى " + t, pg.locator(".bslide.on").get_attribute("aria-label") == "1 من 3")
                pg.locator(".bcar").focus(); pg.keyboard.press("ArrowLeft"); pg.wait_for_timeout(200)
                check("أسهم لوحة المفاتيح " + t, pg.locator(".bslide.on").get_attribute("aria-label") in ("2 من 3",))
                lnk = pg.locator(".bslide a").first
                check("رابط خارجي آمن " + t, lnk.get_attribute("rel") == "noopener noreferrer" and lnk.get_attribute("target") == "_blank")
                ov = pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                check("لا تمرير أفقي " + t, ov)
                # الفيديو: لا تشغيل تلقائي
                check("غلاف الفيديو بلا iframe قبل النقر " + t, pg.locator(".promo iframe").count() == 0 and pg.locator(".ppost").count() == 1)
                pg.locator(".ppost").click(); pg.wait_for_timeout(400)
                src = pg.locator(".promo iframe").get_attribute("src") if pg.locator(".promo iframe").count() else ""
                check("النقر يحمّل يوتيوب بدون كوكيز " + t, src.startswith("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"), src)
                pg.close()
                if rm == "no-preference":
                    ST.update(n=1, promo=False)
                    pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
                    check("بانر واحد: بلا أسهم ولا مؤشرات ولا فيديو " + t, pg.locator(".bslide").count() == 1 and pg.locator(".bnav").count() == 0 and pg.locator(".promo").count() == 0)
                    ST.update(n=0)
                    pg.reload(); pg.wait_for_timeout(1500)
                    check("بلا بنرات لا يظهر شيء " + t, pg.locator(".bcar").count() == 0)
                    pg.close()
                c.close()
        # إدارة المعيد
        c = b.new_context(locale="ar-SA", viewport={"width": 1366, "height": 800}); c._as = "admin"
        c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
        A.mock(c, True); mount(c)
        pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1500); pg.evaluate("go('ann')"); pg.wait_for_timeout(1500)
        check("قائمة البنرات الثلاثة مع المتبقي صفر وزر الإضافة معطّل", pg.locator(".bn-row").count() == 3 and pg.locator('[data-a="bnew"]').is_disabled())
        check("شريط حصة التخزين", pg.locator(".bar").count() == 1)
        check("زر التقديم الأول معطّل والتأخير الأخير معطّل", pg.locator('[data-a="bup"]').first.is_disabled() and pg.locator('[data-a="bdn"]').last.is_disabled())
        pg.locator('[data-a="bdn"]').first.click(); pg.wait_for_timeout(500)
        o = [x for x in LOG if x[0] == "order"]
        check("إعادة الترتيب ترسل الترتيب الجديد", o and o[0][1]["ids"] == [2, 1, 3], o)
        pg.locator('[data-a="bedit"]').first.click(); pg.wait_for_timeout(300)
        check("نموذج التعديل فيه التواريخ والحالة", all(pg.locator(s).count() == 1 for s in ("#bst", "#ben", "#bsx", "#bfile")))
        pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
        pg.locator('[data-a="pmset"]').click(); pg.wait_for_timeout(300)
        check("نموذج الفيديو: ملف أو رابط وغلاف", all(pg.locator(s).count() == 1 for s in ("#pf", "#pu", "#pc")))
        pg.close(); c.close(); b.close()
    real = [e for e in errs if "ViewTransition" not in e]
    check("بلا أخطاء صفحة", not real, real[:2])
    print(f"{sum(res)}/{len(res)}"); srv.shutdown()
    return all(res)

if __name__ == "__main__":
    sys.exit(0 if run() else 1)
