"""v10.9.7: اللغة في قائمة الحساب، والجرس غير مغطّى بمبدّل اللغة العائم، وزر المساعد لا يتراكب."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
def inter(a, b): return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for who, path in (("student", "/student"), ("admin", "/admin")):
            for w, h, mob in ((1366, 800, False), (360, 740, True), (768, 900, True)):
                o = {"viewport": {"width": w, "height": h}}
                if mob: o.update(is_mobile=True, has_touch=True)
                c = b.new_context(locale="ar-SA", **o); c._as = who
                c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
                A.mock(c, True)
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + path); pg.wait_for_timeout(1500)
                t = f"({who},{w})"
                check("مبدّل اللغة العائم مخفي " + t, pg.locator(".lang-float .lang-sel").count() == 0 or not pg.locator(".lang-float .lang-sel").is_visible())
                bell = pg.locator("#tb-bell").bounding_box(); ai = pg.locator(".ai-btn").bounding_box()
                check("زر المساعد لا يغطي الجرس " + t, bell and ai and not inter(bell, ai), (bell, ai))
                check("الجرس ضمن الشاشة وبحجم لمس 44 " + t, bell["x"] >= 0 and bell["x"] + bell["width"] <= w and bell["width"] >= 40)
                if mob:
                    dock = pg.locator(".dock, nav.bottom, #dock, [class*=dock]").first
                    if dock.count() and dock.is_visible():
                        d = dock.bounding_box(); check("زر المساعد لا يتراكب مع الشريط السفلي " + t, not inter(ai, d), (ai, d))
                pg.keyboard.press("Escape")
                pg.locator("#tb-um").click(); pg.wait_for_timeout(200)
                it = pg.locator('#tb-menu [data-a="lang"]')
                check("عنصر «اللغة» في قائمة الحساب " + t, it.count() == 1 and it.is_visible() and it.inner_text().strip() == "اللغة")
                it.click(); pg.wait_for_timeout(300)
                opts = pg.locator("dialog [data-l]")
                check("خيارات اللغات مع تحديد الحالية " + t, opts.count() >= 2 and pg.locator('dialog [data-l][aria-checked="true"]').get_attribute("data-l") == "ar")
                pg.keyboard.press("Escape"); c.close()
        b.close()
    errs = [e for e in errs if "ViewTransition" not in e]
    check("لا أخطاء JS", not errs, errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
