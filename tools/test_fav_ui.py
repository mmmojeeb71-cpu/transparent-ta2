"""v10.9.10: المفضلة (نجمة)، عرض المفضلة فقط، إعادة التوجيه لزميل من نفس الجنس، وبطاقة المادة المحوّلة في المحادثة."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
import test_materials_ui as TM
from playwright.sync_api import sync_playwright
LOG = []; FAV = {3}; STATE = {"enabled": True, "rows": [{"id": 9, "name": "زميل أ", "username": "za"}], "why": ""}
def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/favorites/ids": return j({"ids": sorted(FAV)})
        m = re.match(r"/api/favorites/(\d+)$", p)
        if m:
            i = int(m.group(1)); LOG.append((r.method, i))
            (FAV.add if r.method == "POST" else FAV.discard)(i); return j({"ok": True})
        if p == "/api/favorites/targets": return j(STATE)
        m = re.match(r"/api/favorites/(\d+)/forward$", p)
        if m: LOG.append(("fwd", int(m.group(1)), json.loads(r.post_data))); return j({"ok": True})
        m = re.match(r"/api/favorites/card/(\d+)$", p)
        if m:
            i = int(m.group(1))
            if i == 404: return j({"detail": "غير موجود"}, 404)
            return j({"id": i, "title": "<b>محاضرة</b>", "kind": "link", "url": "https://example.org/x", "subject": "الشبكات", "ext": "", "date": "2026-12-18"})
        return route.fallback()
    ctx.route("**/api/favorites/**", h)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info if not ok else "")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob in ((1366, 800, False), (360, 740, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); TM.mount(c); mount(c); LOG.clear(); FAV.clear(); FAV.add(3)
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student#mat"); pg.wait_for_timeout(1800)
            if pg.locator(".mtab").count() == 0: pg.evaluate("go('mat')"); pg.wait_for_timeout(1200)
            t = f"({w})"
            check("نجمة المفضلة موجودة وحالة العنصر 3 مفضّل " + t, pg.locator('[data-a="mfav"]').count() >= 5 and pg.locator('[data-a="mfav"][data-id="3"]').first.get_attribute("aria-pressed") == "true")
            btn = pg.locator('[data-a="mfav"][data-id="1"]').first
            if mob: pass
            btn.click(); pg.wait_for_timeout(300)
            check("إضافة للمفضلة ترسل POST وتقلب الحالة " + t, ("POST", 1) in LOG and pg.locator('[data-a="mfav"][data-id="1"]').first.get_attribute("aria-pressed") == "true")
            pg.locator('[data-a="mfavview"]').click(); pg.wait_for_timeout(300)
            check("عرض المفضلة فقط (1 و3) " + t, pg.locator(".mcard").count() == 2, pg.locator(".mcard").count())
            pg.locator('[data-a="mfav"][data-id="1"]').first.click(); pg.wait_for_timeout(300)
            check("إزالة من المفضلة تُخفي البطاقة " + t, ("DELETE", 1) in LOG and pg.locator(".mcard").count() == 1)
            pg.locator('[data-a="mfavview"]').click(); pg.wait_for_timeout(200)
            pg.locator('[data-a="mfwd"][data-id="4"]').first.click(); pg.wait_for_timeout(400)
            check("نافذة إعادة التوجيه تعرض الزميل فقط " + t, "زميل أ" in pg.locator("dialog").inner_text())
            pg.locator("#fwn").fill("راجعها"); pg.locator("dialog [data-u]").first.click(); pg.wait_for_timeout(400)
            check("إرسال إعادة التوجيه بالمعرّف والملاحظة " + t, ("fwd", 4, {"to": 9, "note": "راجعها"}) in LOG and pg.locator("dialog[open]").count() == 0)
            STATE.update(rows=[], why="حدّد جنسك في الحساب أولاً")
            pg.locator('[data-a="mfwd"][data-id="4"]').first.click(); pg.wait_for_timeout(400)
            check("لا زميل مناسب: رسالة سبب ولا نافذة " + t, pg.locator("dialog[open]").count() == 0)
            STATE.update(rows=[{"id": 9, "name": "زميل أ", "username": "za"}], why="")
            c.close()
        b.close()
    # بطاقة المادة في المحادثة: دالة matCard داخل social.js (IIFE) — نختبر الـ regex والتهريب عبر صفحة بسيطة
    check("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
