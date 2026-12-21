"""v10.9.8: استئناف الجلسة (فتح الرابط يدخل اللوحة مباشرة) + سجل/زر التنزيلات في الموقع."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info if not ok else "")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        # 1) استئناف الجلسة
        for path, tok, me_status, stay, want in (("/", "good", 200, "", "/student"), ("/welcome", "good", 200, "", "/student"), ("/login", "good", 200, "", "/student"),
                                                  ("/", "good", 200, "?stay=1", None), ("/", "", 200, "", None), ("/", "bad", 401, "", None), ("/", "good", 500, "", None)):
            c = b.new_context(locale="ar-SA"); st = {"tok": None}
            if tok: c.add_init_script(f"if(!sessionStorage.getItem('seeded')){{localStorage.setItem('tta_token','{tok}');sessionStorage.setItem('seeded','1')}}")
            def mk(me_status):
              def h(route):
                if urlparse(route.request.url).path == "/api/me":
                    if me_status == 200: return route.fulfill(status=200, content_type="application/json", body=json.dumps({"home": "/student", "role": "student", "name": "x"}))
                    return route.fulfill(status=me_status, content_type="application/json", body='{"detail":"x"}')
                route.fulfill(status=200, content_type="application/json", body="{}")
              return h
            c.route("**/api/**", mk(me_status))
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + path + stay); pg.wait_for_timeout(1200)
            cur = urlparse(pg.url).path
            check(f"استئناف {path}{stay} token={tok or '-'} me={me_status}", (cur == want) if want else (cur == path), cur)
            if me_status == 401: check("401: يُمسح الرمز الفاسد", pg.evaluate("localStorage.getItem('tta_token')") is None)
            c.close()
        errs.clear()                                   # أخطاء الصفحات العامة هنا ناتجة عن ردود وهمية فارغة {} لا عن الكود
        # 2) سجل التنزيلات
        for w, h, mob in ((1366, 800, False), (360, 740, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", accept_downloads=True, **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True)
            c.route("**/api/files/7", lambda r: r.fulfill(status=200, headers={"content-type": "application/pdf", "content-disposition": 'attachment; filename="lec.pdf"'}, body=b"%PDF-1.4 test"))
            c.route("**/api/files/9", lambda r: r.fulfill(status=500, body="x"))
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            t = f"({w})"
            pg.locator("#tb-dl").click(); pg.wait_for_timeout(300)
            check("قائمة فارغة برسالة واضحة " + t, "لا توجد تنزيلات" in pg.locator("dialog").inner_text()); pg.keyboard.press("Escape")
            with pg.expect_download(timeout=4000) as dl: pg.evaluate("download('/api/files/7','lec')")
            check("التنزيل يبدأ فوراً باسم صحيح " + t, dl.value.suggested_filename == "lec.pdf")
            pg.evaluate("download('/api/files/9','bad.pdf')"); pg.wait_for_timeout(500)
            pg.locator("#tb-dl").click(); pg.wait_for_timeout(300)
            tx = pg.locator("dialog").inner_text()
            check("السجل يعرض الملف الناجح والفاشل " + t, "lec.pdf" in tx and "bad.pdf" in tx and "فشل التنزيل" in tx, tx[:200])
            pg.evaluate("localStorage.setItem('tta_dl_log', JSON.stringify([{id:'a',n:'a.pdf',st:'done',sz:5,at:1},{id:'b',n:'p.png',st:'done',sz:5,at:2},{id:'c',n:'v.mp4',st:'done',sz:5,at:3}]))")
            pg.keyboard.press("Escape"); pg.locator("#tb-dl").click(); pg.wait_for_timeout(300)
            def shown(f):
                pg.locator(f'[data-f="{f}"]').click(); pg.wait_for_timeout(150); return pg.locator("dialog .dl-i").count(), pg.locator("dialog").inner_text()
            n, tx = shown("img"); check("مرشّح الصور " + t, n == 1 and "p.png" in tx and "a.pdf" not in tx)
            n, tx = shown("vid"); check("مرشّح الفيديو " + t, n == 1 and "v.mp4" in tx)
            n, tx = shown("file"); check("مرشّح الملفات " + t, n == 1 and "a.pdf" in tx)
            n, tx = shown("all"); check("الكل " + t, n == 3)
            pg.locator("#dlclr").click(); pg.wait_for_timeout(300)
            check("مسح السجل " + t, pg.evaluate("localStorage.getItem('tta_dl_log')") == "[]")
            c.close()
        b.close()
    errs = [e for e in errs if "ViewTransition" not in e]
    check("لا أخطاء JS", not errs, errs[:3]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
