"""v10.7: تبويبات المواد (الجميع/الملفات/الفيديوهات/الروابط) لكل مادة، شارات الأنواع، أغلفة الفيديو، تسجيل الأحداث، الإعجاب — بخادم وهمي."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/mat-shots"; os.makedirs(OUT, exist_ok=True)
LOG = []
def M(i, t, k, subj, **kw):
    d = {"id": i, "title": t, "kind": k, "url": "", "subject_id": 1 if subj == "الشبكات" else 2, "subject": subj, "size": 0, "filename": "", "can_download": True, "downloads": 0,
         "uploader": "د. أحمد", "comments": 0, "date": "2026-12-18", "mine": False, "ext": "", "domain": "", "yt": "", "likes_on": True, "likes": 0, "liked": False}
    d.update(kw); return d
MATS = [M(1, "محاضرة 1", "file", "الشبكات", filename="lec1.pdf", ext="PDF", size=2048000),
        M(2, "شرائح", "file", "الشبكات", filename="s.pptx", ext="PPTX", size=900),
        M(3, "شرح الشبكات", "youtube", "الشبكات", url="https://youtu.be/dQw4w9WgXcQ", yt="dQw4w9WgXcQ", likes=3),
        M(4, "موقع مفيد", "link", "الشبكات", url="https://example.org/x", domain="example.org"),
        M(5, "ملف قواعد", "file", "قواعد البيانات", filename="db.zip", ext="ZIP", size=5000)]


def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/subjects": return j([{"id": 1, "name": "الشبكات", "code": "N1", "owner": "أحمد"}, {"id": 2, "name": "قواعد البيانات", "code": "D1", "owner": "أحمد"}])
        if p == "/api/materials": return j(MATS)
        if re.match(r"/api/materials/\d+/event$", p): LOG.append(("event", p, json.loads(r.post_data))); return j({"ok": True})
        if re.match(r"/api/materials/\d+/like$", p):
            LOG.append(("like", p)); return j({"ok": True, "liked": True, "likes": 4})
        return route.fallback()
    ctx.route("**/api/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); mount(c)
            c.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda r: r.fulfill(status=200, content_type="text/html", body="<p>ok</p>"))
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student#mat"); pg.wait_for_timeout(2000)
            if pg.locator(".mtab").count() == 0: pg.evaluate("go('mat')"); pg.wait_for_timeout(1200)
            sec = pg.locator(".mgroup").first
            tabs = sec.locator(".mtab").all_inner_texts()
            check(f"أربعة تبويبات بعدّادات ({w})", [t.split()[0] for t in tabs] == ["الجميع", "الملفات", "الفيديوهات", "الروابط"] and [t.split()[1] for t in tabs] == ["4", "2", "1", "1"], tabs)
            check(f"الجميع يعرض كل الأنواع (الحالي) ({w})", sec.locator(".mcard").count() == 4)
            sec.locator(".mtab", has_text="الملفات").click(); pg.wait_for_timeout(300)
            sec = pg.locator(".mgroup").first
            check(f"الملفات فقط مع شارة زرقاء بنوع الملف ({w})", sec.locator(".mcard").count() == 2 and sec.locator(".ext-b").all_inner_texts() == ["PDF", "PPTX"], sec.locator(".ext-b").all_inner_texts())
            col = pg.evaluate("getComputedStyle(document.querySelector('.ext-b')).backgroundColor")
            check(f"الشارة زرقاء ({w})", col == "rgb(29, 95, 209)", col)
            check(f"حجم الملف معروض ({w})", "ك.ب" in sec.inner_text() or "م.ب" in sec.inner_text())
            check(f"التبويب مستقل لكل مادة (الثانية ما زالت «الجميع») ({w})", pg.locator(".mgroup").nth(1).locator(".mtab[aria-selected=true]").inner_text().startswith("الجميع"))
            pg.locator(".mgroup").first.locator(".mtab", has_text="الفيديوهات").click(); pg.wait_for_timeout(400)
            sec = pg.locator(".mgroup").first
            check(f"الفيديوهات: غلاف كسول + علامة تشغيل ({w})", sec.locator(".vthumb img[loading=lazy]").count() == 1 and sec.locator(".vplay").count() == 1 and sec.locator("iframe").count() == 0)
            check(f"لا يُحمّل مشغّل قبل الضغط ({w})", pg.locator("iframe").count() == 0)
            LOG.clear(); sec.locator(".vthumb").click(); pg.wait_for_timeout(500)
            check(f"الضغط يفتح المشغّل ويسجّل video_open ({w})", pg.locator("iframe.yt").count() == 1 and any(x[2] == {"ev": "video_open"} for x in LOG), LOG)
            sec.locator(".mc-act .like").click(); pg.wait_for_timeout(400)
            check(f"الإعجاب يتحدث بقيمة الخادم ({w})", "4" in sec.locator(".like").inner_text() and sec.locator(".like.on").count() == 1 and sec.locator(".like").get_attribute("aria-pressed") == "true")
            pg.locator(".mgroup").first.locator(".mtab", has_text="الروابط").click(); pg.wait_for_timeout(300)
            sec = pg.locator(".mgroup").first
            check(f"الروابط: النطاق وتحذير الموقع الخارجي ({w})", "example.org" in sec.inner_text() and "موقع خارجي" in sec.inner_text())
            LOG.clear(); sec.locator('button[data-a="olink"]').click(); pg.wait_for_timeout(500)
            check(f"فتح الرابط يسجّل link_click ({w})", any(x[2] == {"ev": "link_click"} for x in LOG), LOG)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            sec.locator(".mtab", has_text="الجميع").focus(); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(300)
            check(f"التنقل بالأسهم بين التبويبات ({w})", pg.locator(".mgroup").first.locator(".mtab[aria-selected=true]").count() == 1)
            pg.locator(".mgroup").nth(1).locator(".mtab", has_text="الفيديوهات").click(); pg.wait_for_timeout(300)
            check(f"حالة فارغة واضحة ({w})", "لا فيديوهات" in pg.locator(".mgroup").nth(1).inner_text())
            tb = pg.locator(".mtab").first.bounding_box(); check(f"هدف لمس التبويب ≥ 44 ({w})", tb["height"] >= 43.5, tb)
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            if w == 390:
                pg.locator(".mgroup").first.locator(".mtab", has_text="الفيديوهات").click(); pg.wait_for_timeout(300); pg.screenshot(path=f"{OUT}/mat-video-390.png")
                pg.locator(".mgroup").first.locator(".mtab", has_text="الملفات").click(); pg.wait_for_timeout(300); pg.screenshot(path=f"{OUT}/mat-files-390.png")
            c.close()
        b.close()
    srv.shutdown()
    print(f"\nالنتيجة: {sum(res)}/{len(res)} • أخطاء صفحة: {len(errs)} {errs[:3]}")
    sys.exit(0 if all(res) and not errs else 1)


if __name__ == "__main__":
    run()
