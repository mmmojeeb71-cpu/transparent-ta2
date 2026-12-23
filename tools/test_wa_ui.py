"""v10.9.12: واجهة التواصل بنمط الدردشات — قائمة بشرائح وبحث، تبويبات سفلية، زر عائم، قائمة ⋮، عرض فوري من الذاكرة، محادثة بفواصل أيام ومحرر كبسولة."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob, theme, g in ((1366, 800, False, "light", "m"), (390, 800, True, "light", "m"), (320, 640, True, "light", "f"), (390, 800, True, "dark", "m")):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = "student"
            c.add_init_script(f"localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','{theme}');")
            G.ST.update(g=g, sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            hits = {"chats": 0, "delay": 0}
            def counter(route):
                if route.request.url.endswith("/api/social/chats"):
                    hits["chats"] += 1
                    if hits["delay"]: time.sleep(hits["delay"] / 1000)
                route.fallback()
            c.route("**/api/social/chats", counter)
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            t = f"({w},{theme},{g})"
            pg.evaluate("TTA_SOCIAL.open('hub')"); pg.wait_for_timeout(800)
            ck("الشريط السفلي 4 أقسام والعلوي مخفي " + t, pg.locator(".sc-nav .sc-sec").count() == 4 and not pg.locator(".sc-tabs").is_visible())
            ck("لا تمرير أفقي في القائمة " + t, pg.evaluate("document.documentElement.scrollWidth <= innerWidth") and pg.evaluate("(()=>{const b=document.querySelector('.sc-b');return b.scrollWidth<=b.clientWidth+1})()"))
            rows = pg.locator(".sc-row").count()
            n0 = hits["chats"]; pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(200)
            ck("تبديل القسم فوري بلا طلب شبكة " + t, hits["chats"] == n0 and pg.locator(".sc-row .pf-rt b").first.inner_text().strip() == "فريق البنات")
            pg.locator(".sc-sec", has_text="الخاص").click(); pg.wait_for_timeout(150)
            pg.fill(".sc-hsearch input", "هدى"); pg.wait_for_timeout(150)
            ck("البحث يصفّي فورياً " + t, pg.locator(".sc-row").count() == 1 and "هدى" in pg.locator(".sc-row").first.inner_text())
            pg.fill(".sc-hsearch input", "zzz"); pg.wait_for_timeout(100); ck("بحث بلا نتائج يعرض رسالة " + t, pg.locator(".sc-row").count() == 0 and "لا نتائج" in pg.locator(".sc-hl").inner_text())
            pg.fill(".sc-hsearch input", ""); pg.wait_for_timeout(100)
            ck("شريحة غير المقروء بعدّاد " + t, "1" in pg.locator(".sc-chip", has_text="غير المقروء").inner_text())
            ck("شارة غير مقروء بالصف + بالشريط " + t, pg.locator(".sc-row .sc-badge").first.inner_text().strip() == "2" and pg.locator(".sc-nb:visible").count() >= 1)
            ck("الوقت المختصر ظاهر " + t, pg.locator(".sc-tm").first.inner_text().strip() != "")
            # عرض فوري من الذاكرة عند إعادة الفتح رغم بطء الشبكة
            pg.locator(".pf-x").click(); pg.wait_for_timeout(200); hits["delay"] = 1500
            pg.evaluate("TTA_SOCIAL.open('hub')"); pg.wait_for_timeout(250)
            ck("إعادة الفتح: الصفوف فوراً من الذاكرة " + t, pg.locator(".sc-row").count() == rows and rows >= 1, pg.locator(".sc-row").count()); hits["delay"] = 0; pg.wait_for_timeout(1800)
            # الزر العائم والقائمة
            ck("زر عائم موجود " + t, pg.locator(".sc-fab").count() == 1 and pg.locator(".sc-fab").bounding_box()["width"] >= 44)
            pg.locator(".sc-fab").click(); pg.wait_for_timeout(600)
            ck("الزر العائم يفتح الأصدقاء مع رجوع " + t, pg.locator(".sc-hd b").inner_text().strip() == "الأصدقاء" and pg.locator(".sc-hback").is_visible() and not pg.locator(".sc-nav").is_visible())
            pg.locator(".sc-hback").click(); pg.wait_for_timeout(400)
            ck("الرجوع يعيد القائمة والتبويبات " + t, pg.locator(".sc-nav").is_visible() and pg.locator(".sc-row").count() >= 1)
            pg.locator(".sc-kebab").click(); pg.wait_for_timeout(150)
            ck("قائمة ⋮ بعناصرها " + t, pg.locator(".sc-kmenu").is_visible() and pg.locator(".sc-mi").count() >= 3)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
            ck("Escape يغلق القائمة فقط " + t, not pg.locator(".sc-kmenu").is_visible() and pg.locator(".sc-d").is_visible())
            # المحادثة
            pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
            ck("المحادثة: رأس بصورة وعنوان وفاصل يوم " + t, pg.locator(".sc-avw .pf-av").count() == 1 and pg.locator(".sc-ttl").inner_text().strip() != "" and pg.locator(".sc-day").count() >= 1)
            ck("المحرر: كبسولة + زر دائري ≥ 48 " + t, pg.locator(".sc-pill textarea").count() == 1 and pg.locator(".sc-comp > .sc-send, .sc-comp > .sc-mic").first.bounding_box()["height"] >= 47.5)
            ck("لا تمرير أفقي في المحادثة " + t, pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            if pg.locator(".sc-mic").count():
                ck("بلا نص: ميكروفون ظاهر والإرسال مخفي " + t, pg.locator(".sc-mic").is_visible() and not pg.locator(".sc-comp > .sc-send").is_visible())
                pg.fill(".sc-pill textarea", "مرحبا"); pg.locator(".sc-pill textarea").dispatch_event("input"); pg.wait_for_timeout(100)
                ck("مع نص: الإرسال ظاهر والميكروفون مخفي " + t, pg.locator(".sc-comp > .sc-send").is_visible() and not pg.locator(".sc-mic").is_visible())
            pg.locator(".sc-back").click(); pg.wait_for_timeout(400)
            ck("رجوع من المحادثة إلى القائمة بتبويباتها " + t, pg.locator(".sc-nav").is_visible() and pg.locator(".sc-hd").is_visible())
            c.close()
        b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
