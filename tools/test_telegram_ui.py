"""v10.9.6: نافذة «ربط تيليجرام» في قائمة الحساب (واجهة بخادم وهمي)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
LOG = []; ST = {}
def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/telegram/status": return j(ST)
        if p == "/api/telegram/link" and r.method == "POST": LOG.append("link"); return j({"url": ST.get("url", "https://t.me/MyBot?start=Labc"), "minutes": 10})
        if p == "/api/telegram/link" and r.method == "DELETE": LOG.append("unlink"); return j({"ok": True})
        return route.fallback()
    ctx.route("**/api/**", h)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for who, path in (("student", "/student"), ("admin", "/admin")):
            for w, h, mob in ((1366, 800, False), (360, 740, True)):
                o = {"viewport": {"width": w, "height": h}}
                if mob: o.update(is_mobile=True, has_touch=True)
                c = b.new_context(locale="ar-SA", **o); c._as = who
                c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
                A.mock(c, True); mount(c); LOG.clear()
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + path); pg.wait_for_timeout(1500)
                t = f"({who},{w})"
                def open_():
                    pg.keyboard.press("Escape")
                    if pg.locator("#tb-menu").is_hidden(): pg.locator("#tb-um").click(); pg.wait_for_timeout(200)
                    pg.locator('#tb-menu [data-a="tg"]').click(); pg.wait_for_timeout(500)
                ST.clear(); ST.update(available=False, linkable=True, bot="", linked=False, since="")
                open_(); check("غير مفعّل: لا نافذة " + t, pg.locator("dialog[open]").count() == 0)
                ST.clear(); ST.update(available=True, linkable=True, bot="MyBot", linked=False, since="", url="https://t.me/MyBot?start=Labc")
                open_(); d = pg.locator("dialog")
                check("نافذة الربط وزر ربط وبلا زر فك " + t, "ربط تيليجرام" in d.inner_text() and pg.locator("#tggo").count() == 1 and pg.locator("#tgun").count() == 0)
                pg.locator("#tggo").click(); pg.wait_for_timeout(400)
                a = pg.locator("#tgmsg a")
                check("رابط t.me آمن بعد رد الخادم " + t, a.count() == 1 and a.get_attribute("href").startswith("https://t.me/") and "noopener" in a.get_attribute("rel") and LOG == ["link"])
                pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
                ST.update(linked=True, since="2026-12-21", url="javascript:alert(1)")
                open_()
                check("مرتبط: يظهر التاريخ وزر فك الربط " + t, "2026-12-21" in pg.locator("dialog").inner_text() and pg.locator("#tgun").count() == 1)
                pg.locator("#tggo").click(); pg.wait_for_timeout(400)
                check("رابط غير https://t.me يُرفض " + t, pg.locator("#tgmsg a").count() == 0 and "غير صالح" in pg.locator("#tgmsg").inner_text())
                pg.locator("#tgun").click(); pg.wait_for_timeout(400)
                check("فك الربط يرسل DELETE ويغلق " + t, LOG[-1] == "unlink" and pg.locator("dialog[open]").count() == 0)
                ST.update(linkable=False)
                open_(); check("غير قابل للربط: لا نافذة " + t, pg.locator("dialog[open]").count() == 0)
                c.close()
        b.close()
    errs = [e for e in errs if "ViewTransition" not in e]
    check("لا أخطاء JS", not errs, errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
