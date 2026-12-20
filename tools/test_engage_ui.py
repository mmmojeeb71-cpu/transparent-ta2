"""اختبار واجهة: قائمة الإشعارات المنسدلة + بانر الطالب + تبويب إعلانات المعيد (بانر/إشعار جماعي) + زر إشعارات الجوال.
الخادم وهمي (FastAPI غير متوفر هنا)؛ تسليم Web Push الحقيقي لا يمكن اختباره بدون متصفح/مفاتيح حقيقية."""
import io, json, os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/eng-shots"; os.makedirs(OUT, exist_ok=True)
buf = io.BytesIO(); Image.new("RGB", (1600, 500), (110, 60, 210)).save(buf, "JPEG"); BANNER = buf.getvalue()
Image.new("RGB", (1200, 400), (200, 80, 60)).save(f"{OUT}/b.png")
LOG = []
NOTES = [{"id": i, "kind": k, "title": t, "body": b, "url": u, "at": "قبل ساعة", "read": r} for i, (k, t, b, u, r) in enumerate([
    ("material", "ملف جديد: محاضرة الشبكات 3", "الشبكات", "/student#mat", False), ("announce", "تأجيل محاضرة الغد", "إلى الأحد القادم", "/student", False),
    ("quiz", "كويز جديد", "", "", True)], 1)]


def extra(ctx, has_banner=True, push_on=False):
    def h(route):
        r = route.request; u = urlparse(r.url); p = u.path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/notifications": return j({"unread": 2, "rows": NOTES})
        if p == "/api/notifications/read": LOG.append(("read", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/banners": return j({"items": [{"id": 1, "title": "", "descr": "", "alt": "موعد الاختبار", "link": "", "v": 1}] if has_banner else [], "secs": 6, "auto": True, "anim": "fade"})
        if p == "/api/banners/1/image": return route.fulfill(status=200, content_type="image/jpeg", body=BANNER)
        if p == "/api/promo": return j({"enabled": False, "item": None})
        if p == "/api/admin/promo": return j({"item": None, "limits": {"promo": True, "promo_mb": 30, "promo_sec": 90}, "used": 0, "quota": 1})
        if p == "/api/admin/banners" and r.method == "GET": return j({"items": [], "limits": {"max": 5, "secs": 6, "auto": True, "anim": "fade", "promo": True, "promo_mb": 30, "promo_sec": 90, "quota_mb": 500}, "used": 0, "quota": 524288000, "quota_state": "ok"})
        if p == "/api/admin/banners": LOG.append(("banner", r.method, len(r.post_data_buffer or b""))); return j({"ok": True, "id": 1})
        if p == "/api/banner": return j({"has": True, "alt": "موعد الاختبار", "link": "", "v": 1} if has_banner else {"has": False})
        if p == "/api/banner/image": return route.fulfill(status=200, content_type="image/jpeg", body=BANNER)
        if p == "/api/admin/banner": LOG.append(("banner", r.method, len(r.post_data_buffer or b""))); return j({"ok": True})
        if p == "/api/admin/announce/status": return j({"students": 12, "with_push": 3, "push_status": "غير مفعّل — ينقص: VAPID_PUBLIC_KEY", "push_enabled": False})
        if p == "/api/admin/announce": LOG.append(("announce", json.loads(r.post_data))); return j({"ok": True, "count": 12, "push": False, "push_status": "x"})
        if p == "/api/push/key": return j({"enabled": False, "key": ""})
        if p == "/api/batches": return j([{"id": 1, "name": "الدفعة 1"}])
        route.fallback()
    ctx.route("**/api/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(w, h, who, mob=False, **kw):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = who
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); extra(c, **kw); return c
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            c = mk(w, h, "student", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1200)
            bn = pg.locator(".bslide img"); check(f"البانر يظهر بعرض كامل ({w})", bn.count() == 1 and bn.is_visible())
            main = pg.locator("#view").bounding_box(); bb = bn.bounding_box()
            check(f"عرض البانر = عرض المحتوى ({w})", abs(bb["width"] - main["width"]) < 4, f"{bb['width']} vs {main['width']}")
            check(f"alt للبانر ({w})", bn.get_attribute("alt") == "موعد الاختبار")
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w == 390: pg.screenshot(path=f"{OUT}/student-390.png")
            pg.locator("#tb-bell").click(); pg.wait_for_timeout(500)
            nd = pg.locator("#tb-nd"); check(f"القائمة المنسدلة تفتح بدل صفحة ({w})", nd.is_visible() and pg.url.endswith("/student") or "#" in pg.url)
            check(f"عرض الإشعارات الثلاثة مع غير المقروء ({w})", pg.locator(".nd-i").count() == 3 and pg.locator(".nd-i.un").count() == 2)
            bx = nd.bounding_box(); check(f"القائمة داخل الشاشة ({w})", bx["x"] >= 0 and bx["x"] + bx["width"] <= w + 1 and bx["y"] + bx["height"] <= h + 1, f"{bx}")
            check(f"رابط «عرض الكل» للصفحة الكاملة ({w})", pg.locator(".nd-all").get_attribute("href") == "/support")
            if w == 1366: pg.screenshot(path=f"{OUT}/bell-1366.png")
            if w == 390: pg.screenshot(path=f"{OUT}/bell-390.png")
            LOG.clear(); pg.locator(".nd-a").click(); pg.wait_for_timeout(300)
            check(f"تعليم الكل كمقروء ({w})", ("read", {"ids": []}) in LOG)
            pg.keyboard.press("Escape"); check(f"Esc يغلق ({w})", not nd.is_visible())
            pg.locator("#tb-bell").click(); pg.wait_for_timeout(300); pg.mouse.click(5, h - 5); pg.wait_for_timeout(200)
            check(f"النقر خارجها يغلقها ({w})", not nd.is_visible())
            pg.close(); c.close()
        c = mk(1366, 800, "student", has_banner=False); pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1000)
        check("بلا صورة: لا يظهر شيء", pg.locator(".bcar").count() == 0 and pg.locator("#bnr").inner_text() == "")
        pg.close(); c.close()
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            c = mk(w, h, "admin", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1200); pg.evaluate("go('ann')"); pg.wait_for_timeout(1200)
            check(f"تبويب إعلانات الطلاب يُفتح ({w})", pg.locator("h1", has_text="إعلانات الطلاب").count() == 1)
            check(f"يُبلغ بأن إشعار الجوال غير مفعّل بصدق ({w})", "غير مفعّلة على الخادم" in pg.locator("#view").inner_text())
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            LOG.clear(); pg.locator("[data-a=bnew]").click(); pg.wait_for_timeout(300); pg.set_input_files("#bfile", f"{OUT}/b.png"); pg.fill("#balt", "اختبار"); pg.locator("#bgo").click(); pg.wait_for_timeout(900)
            check(f"رفع البانر مضغوطاً ({w})", any(x[0] == "banner" and x[1] == "POST" and 1000 < x[2] < 400000 for x in LOG), f"{LOG}")
            pg.fill("#atl", "تأجيل المحاضرة"); pg.locator("[data-a=asend]").click(); pg.wait_for_timeout(500)
            pg.locator(".modal [data-a=ok], .modal .btn.pri, #dlg-ok").first.click() if pg.locator(".modal").count() else None; pg.wait_for_timeout(700)
            check(f"إرسال إشعار جماعي ({w})", any(x[0] == "announce" and x[1]["title"] == "تأجيل المحاضرة" for x in LOG) and "أُرسل إلى 12" in pg.locator("#amsg2").inner_text(), f"{LOG}")
            if w == 390: pg.screenshot(path=f"{OUT}/admin-ann-390.png", full_page=True)
            if w == 1366: pg.screenshot(path=f"{OUT}/admin-ann-1366.png", full_page=True)
            pg.close(); c.close()
        check("لا أخطاء JS", not errs, errs); b.close()
    srv.shutdown(); n = sum(res); print(f"\n{n}/{len(res)} passed"); sys.exit(0 if n == len(res) else 1)


run()
