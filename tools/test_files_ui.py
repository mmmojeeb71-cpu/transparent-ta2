"""v10.9.14: واجهة الفيديو والمستندات: قائمة الإرفاق، رفض الامتداد الخطر/الحجم، رفع مجزّأ، فشل جزء ثم استئناف (يُرسل الناقص فقط)،
تعطيل خيارات الضغط بصدق، الإلغاء، بطاقات العرض. الخادم مُحاكى (لا يُختبر الخادم الحقيقي هنا)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
CH = 262144
def msg(i, att, body=""):
    return {"id": i, "sender": 1, "name": "أنا", "body": body, "deleted": False, "at": "2026-12-25T10:06:00", "mine": True, "att": att}
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(file_mb=10, files=True, video=True, fail_chunk=None, done_first=False):
            c = b.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="ar-SA"); c._as = "student"
            c.add_init_script("if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}")
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"puts": [], "creates": [], "finish": 0, "thumb": 0, "dels": 0, "fails": 0, "kind": "file", "recv": []}
            def cfg(r):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=False, files=files, video=video, file_mb=file_mb, video_mb=25, video_sec=300,
                                      file_types=["pdf", "docx", "zip"], chunk=CH, video_transcode=False)
                r.fulfill(status=200, content_type="application/json", body=json.dumps(d, ensure_ascii=False))
            def create(r):
                body = json.loads(r.request.post_data); st["creates"].append(body); st["kind"] = body["kind"]
                tot = -(-body["size"] // body["chunk"])
                if done_first: return r.fulfill(status=200, content_type="application/json", body=json.dumps({"done": True, "message": msg(501, {"id": 9, "kind": "file", "size": 10, "fn": "old.pdf", "ext": "pdf"})}))
                r.fulfill(status=200, content_type="application/json", body=json.dumps({"token": "tk1", "total": tot, "chunk": body["chunk"], "received": list(st["recv"]), "done": False}))
            def put(r):
                i = int(r.request.url.rsplit("/", 1)[1]); st["puts"].append(i)
                if fail_chunk is not None and i == fail_chunk and st["fails"] < 3:
                    st["fails"] += 1; return r.fulfill(status=500, content_type="application/json", body=json.dumps({"detail": "خطأ مؤقت"}))
                st["recv"].append(i); r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
            def fin(r):
                st["finish"] += 1
                a = {"id": 77, "kind": st["kind"], "size": 600000, "fn": "تقرير.pdf", "ext": "pdf"} if st["kind"] == "file" else {"id": 78, "kind": "video", "size": 600000, "dur": 12, "thumb": False}
                r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "message": msg(600 + st["finish"], a)}))
            def thumb(r): st["thumb"] += 1; r.fulfill(status=200, content_type="application/json", body="{}")
            def dele(r): st["dels"] += 1; r.fulfill(status=200, content_type="application/json", body="{}")
            def route(r):
                u = r.request.url; m = r.request.method
                if u.endswith("/api/social/uploads") and m == "POST": return create(r)
                if u.endswith("/finish"): return fin(r)
                if u.endswith("/thumb"): return thumb(r)
                if m == "PUT": return put(r)
                if m == "DELETE": return dele(r)
                r.fallback()
            c.route("**/api/social/config", cfg); c.route(re.compile(r".*/api/social/uploads.*"), route)
            return c, st
        def chat(c):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(250); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900); return pg
        def pick(pg, item, name, size, mime="application/octet-stream"):
            pg.locator(".sc-tool").first.click(); pg.wait_for_timeout(200)
            with pg.expect_file_chooser() as fc: pg.locator(".sc-ami[data-t=%s]" % item).click()
            fc.value.set_files({"name": name, "mimeType": mime, "buffer": b"%PDF-1.4\n" + b"x" * (size - 9)}); pg.wait_for_timeout(500)
        # 1) القائمة
        c, st = mk(); pg = chat(c); pg.locator(".sc-tool").first.click(); pg.wait_for_timeout(200)
        ck("قائمة الإرفاق: صورة وفيديو ومستند", [x.get_attribute("data-t") for x in pg.locator(".sc-ami").all()] == ["img", "vid", "doc"])
        c.close()
        c, st = mk(files=False, video=False); pg = chat(c)
        ck("بلا فيديو/مستندات مفعّلة: لا قائمة (سلوك الصور كما هو)", pg.locator(".sc-am").count() == 0 and pg.locator(".sc-comp input[type=file]").count() == 1); c.close()
        # 2) رفض الامتداد الخطر والحجم والنوع غير المسموح
        c, st = mk(file_mb=1); pg = chat(c)
        pick(pg, "doc", "virus.exe", 1000)
        ck("exe مرفوض فوراً بلا شاشة تجهيز ولا طلب للخادم", pg.locator(".sc-prep").count() == 0 and not st["creates"] and "غير مسموح" in pg.locator(".toast, #toast, [role=status]").last.inner_text())
        pick(pg, "doc", "page.html", 1000)
        ck("html مرفوض", pg.locator(".sc-prep").count() == 0 and not st["creates"])
        pick(pg, "doc", "data.csv", 1000)
        ck("امتداد خارج قائمة الإدارة مرفوض", pg.locator(".sc-prep").count() == 0 and not st["creates"])
        pick(pg, "doc", "big.pdf", 1500000)
        ck("حجم أكبر من الحد: رسالة واضحة بلا رفع", pg.locator(".sc-prep").count() == 0 and not st["creates"] and "يتجاوز" in pg.locator(".toast, #toast, [role=status]").last.inner_text())
        c.close()
        # 3) رفع مجزّأ + فشل جزء + استئناف
        c, st = mk(fail_chunk=1); pg = chat(c)
        pick(pg, "doc", "تقرير.pdf", 600000, "application/pdf")
        ck("شاشة تجهيز المستند: الاسم والامتداد والحجم", pg.locator(".sc-pfn").inner_text() == "تقرير.pdf" and pg.locator(".sc-pfe").inner_text() == "PDF" and pg.locator(".sc-prep").is_visible())
        pg.fill(".sc-prep textarea", "ملفي"); pg.locator(".sc-prep .btn.pri").click(); pg.wait_for_timeout(5500)
        ck("فشل الجزء 1 ثلاث مرات: يتوقف مع رسالة واضحة وزر استئناف", st["puts"] == [0, 1, 1, 1] and "استئناف" in pg.locator(".sc-prep .btn.pri").inner_text() and "تم حفظ ما رُفع" in pg.locator(".sc-ppi").inner_text(), (st["puts"], pg.locator(".sc-ppi").inner_text()))
        ck("لم تظهر رسالة قبل اكتمال الرفع", pg.locator(".sc-m.mine .sc-doc").count() == 0 and st["finish"] == 0)
        pg.locator(".sc-prep .btn.pri").click(); pg.wait_for_timeout(1500)
        ck("الاستئناف يرسل الجزء 1 و2 فقط (لا يعيد الجزء 0)", st["puts"] == [0, 1, 1, 1, 1, 2], st["puts"])
        ck("نفس client_id في الجلستين (لا تكرار)", len(st["creates"]) == 2 and st["creates"][0]["client_id"] == st["creates"][1]["client_id"] and st["creates"][0]["caption"] == "ملفي")
        ck("بعد الإنهاء: بطاقة مستند بامتداد واسم، وتُغلق الشاشة", st["finish"] == 1 and pg.locator(".sc-m.mine .sc-doc .sc-dx").first.inner_text() == "PDF" and "تقرير.pdf" in pg.locator(".sc-doc").first.inner_text() and pg.locator(".sc-prep").count() == 0)
        ck("بلا تمرير أفقي", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")); c.close()
        # 4) الفيديو: الجودة بصدق + إلغاء
        c, st = mk(); pg = chat(c)
        pick(pg, "vid", "clip.mp4", 400000, "video/mp4"); pg.wait_for_timeout(1500)
        ck("خيارات ضغط الفيديو معطّلة والأصلية فقط مفعّلة مع شرح السبب", pg.locator("input[name=vq]:not([disabled])").count() == 1 and pg.locator("input[name=vq][value=orig]").is_checked() and "ffmpeg" in pg.locator(".sc-pfx").inner_text())
        pg.locator(".sc-prep .btn:not(.pri)").last.click(); pg.wait_for_timeout(300)
        ck("الإلغاء قبل البدء يغلق دون طلب", pg.locator(".sc-prep").count() == 0 and not st["creates"])
        pick(pg, "vid", "clip.mp4", 400000, "video/mp4"); pg.wait_for_timeout(1200); pg.locator(".sc-prep .btn.pri").click(); pg.wait_for_timeout(1500)
        ck("رفع فيديو يُنهي ويعرض بطاقة فيديو بزر تشغيل بلا تشغيل تلقائي", st["kind"] == "video" and st["finish"] == 1 and pg.locator(".sc-vid .sc-vp").count() == 1 and pg.locator(".sc-vid video").count() == 0, st)
        pick(pg, "vid", "bad.avi", 1000)
        ck("صيغة فيديو غير مدعومة مرفوضة", pg.locator(".sc-prep").count() == 0)
        c.close()
        # 5) إلغاء أثناء الإيقاف يحذف الجلسة
        c, st = mk(fail_chunk=0); pg = chat(c)
        pick(pg, "doc", "a.pdf", 600000, "application/pdf"); pg.locator(".sc-prep .btn.pri").click(); pg.wait_for_timeout(4500)
        pg.locator(".sc-prep .btn:not(.pri)").last.click(); pg.wait_for_timeout(500)
        if pg.locator(".sc-ov .btn.pri, .modal .btn.pri").count() and pg.locator(".sc-prep").count(): pg.locator(".modal .btn.pri, .sc-ov:not(.sc-prep) .btn.pri").last.click(); pg.wait_for_timeout(500)
        ck("الإلغاء بعد الفشل يحذف الجلسة من الخادم ويغلق", st["dels"] == 1 and pg.locator(".sc-prep").count() == 0, st)
        c.close()
        # 6) رسالة سبق إتمامها (client_id): بلا رفع أجزاء
        c, st = mk(done_first=True); pg = chat(c)
        pick(pg, "doc", "old.pdf", 100000, "application/pdf"); pg.locator(".sc-prep .btn.pri").click(); pg.wait_for_timeout(1200)
        ck("جلسة مكتملة سابقاً: لا PUT ولا تكرار", not st["puts"] and pg.locator(".sc-doc").count() == 1)
        c.close()
        b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
