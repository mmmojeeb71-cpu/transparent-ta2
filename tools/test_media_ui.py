"""v10.9.13: أذونات الميكروفون داخل التطبيق (شرح/طلب/رفض دائم/إعدادات)، مسار التسجيل، تجهيز الصور (ترتيب/تعليقات/جودة/فشل وإعادة/حد الدفعة)، المسودة."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
PNG = G.PNG
def field(buf, name):
    m = re.search(rb'name="' + name.encode() + rb'"\r\n\r\n(.*?)\r\n--', buf, re.S); return m.group(1).decode("utf-8", "ignore") if m else None
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        def mk(app, batch=10, kb=2500, mic=("denied", "granted")):
            o = {"viewport": {"width": 390, "height": 800}, "is_mobile": True, "has_touch": True}
            c = b.new_context(locale="ar-SA", permissions=["microphone"], user_agent=("Mozilla/5.0 (Linux; Android 13) TTAApp" if app else None), **o); c._as = "student"
            init = "if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}"
            if app: init += "window.__h={calls:[],st:%s,req:%s};window.flutter_inappwebview={callHandler:function(n){__h.calls.push(n);if(n==='micStatus')return Promise.resolve(__h.st);if(n==='micRequest'){__h.st=__h.req;return Promise.resolve(__h.req)}return Promise.resolve(n==='notifState'?'on':null)}};" % (json.dumps(mic[0]), json.dumps(mic[1]))
            c.add_init_script(init)
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"atts": [], "msgs": [], "fail_at": set(), "n": 0}
            def cfg(route):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=True, voice_sec=5, media_kb=kb, img_batch=batch)
                route.fulfill(status=200, content_type="application/json", body=json.dumps(d, ensure_ascii=False))
            def att(route):
                st["n"] += 1; buf = route.request.post_data_buffer or b""; st["atts"].append({"cap": field(buf, "caption"), "cid": field(buf, "client_id"), "kind": field(buf, "kind")})
                if st["n"] in st["fail_at"]: return route.fulfill(status=500, content_type="application/json", body=json.dumps({"detail": "خطأ مؤقت في الخادم"}))
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "message": {"id": 100 + st["n"], "sender": 1, "name": "أنا", "body": field(buf, "caption") or "", "deleted": False, "at": "2026-12-16T10:05:00Z", "mine": True, "att": {"id": 900 + st["n"], "kind": field(buf, "kind"), "dur": 2, "size": 10}}}, ensure_ascii=False))
            def msg(route):
                if route.request.method != "POST": return route.fallback()
                body = json.loads(route.request.post_data); st["msgs"].append(body["body"]); st["n"] += 100
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "message": {"id": 300 + len(st["msgs"]), "sender": 1, "name": "أنا", "body": body["body"], "deleted": False, "at": "2026-12-16T10:06:00Z", "mine": True}}, ensure_ascii=False))
            c.route("**/api/social/config", cfg); c.route(re.compile(r".*/api/social/chats/\d+/attach$"), att); c.route(re.compile(r".*/api/social/chats/\d+/messages$"), msg)
            return c, st
        def chat(c):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(250); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900); return pg
        F = lambda n, buf=PNG: {"name": n, "mimeType": "image/png", "buffer": buf}
        # ───── الميكروفون داخل التطبيق
        c, st = mk(True, mic=("denied", "granted")); pg = chat(c)
        pg.locator(".sc-mic").click(); pg.wait_for_timeout(400)
        ck("داخل التطبيق: يُشرح سبب الميكروفون قبل الطلب ولا طلب بعد", pg.locator(".sc-perm").is_visible() and "الميكروفون مطلوب" in pg.locator(".sc-perm").inner_text() and "micRequest" not in pg.evaluate("__h.calls"))
        pg.locator(".sc-perm .btn.pri").click(); pg.wait_for_timeout(900)
        ck("بعد الموافقة: يُطلب الإذن ثم يبدأ التسجيل", "micRequest" in pg.evaluate("__h.calls") and pg.locator(".sc-rec .sc-rstop").is_visible() and pg.locator(".sc-rdot").is_visible())
        pg.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(700)
        ck("مغادرة الشاشة أثناء التسجيل توقفه وتنقله للمعاينة (الميكروفون يتحرر)", pg.locator(".sc-rsend").is_visible() and pg.locator(".sc-rstop").count() == 0)
        pg.evaluate("Object.defineProperty(document,'hidden',{value:false,configurable:true})")
        pg.locator(".sc-ragain").click(); pg.wait_for_timeout(900)
        ck("إعادة التسجيل تبدأ تسجيلاً جديداً بلا شرح ثانٍ", pg.locator(".sc-rstop").is_visible() and pg.locator(".sc-perm").count() == 0)
        pg.wait_for_timeout(1200); pg.locator(".sc-rstop").click(); pg.wait_for_timeout(500)
        pg.locator(".sc-rsend").click(); pg.wait_for_timeout(1000)
        ck("الإرسال بعد المراجعة فقط", [a["kind"] for a in st["atts"]] == ["audio"] and pg.locator(".sc-m.mine .sc-au").count() >= 1)
        c.close()
        c, st = mk(True, mic=("denied", "permanent")); pg = chat(c)
        pg.locator(".sc-mic").click(); pg.wait_for_timeout(300); pg.locator(".sc-perm .btn.pri").click(); pg.wait_for_timeout(700)
        ck("رفض دائم بعد الطلب: شرح التفعيل وزر الإعدادات", pg.locator(".sc-perm").is_visible() and "إعدادات التطبيق" in pg.locator(".sc-perm").inner_text() and pg.locator(".sc-rec").count() == 0)
        pg.locator(".sc-perm .btn.pri").click(); pg.wait_for_timeout(300)
        ck("زر الإعدادات يستدعي openSettings", "openSettings" in pg.evaluate("__h.calls") and pg.locator(".sc-comp textarea").is_visible())
        pg.locator(".sc-mic").click(); pg.wait_for_timeout(300)
        ck("الحالة الدائمة: يظهر مسار الإعدادات مباشرة دون طلب جديد", "إعدادات التطبيق" in pg.locator(".sc-perm").inner_text() and pg.evaluate("__h.calls.filter(x=>x==='micRequest').length") == 1)
        pg.locator(".sc-perm .btn:not(.pri)").click(); pg.wait_for_timeout(200)
        pg.fill(".sc-pill textarea", "ما زال النص يعمل"); pg.locator(".sc-pill textarea").dispatch_event("input")
        ck("رفض الميكروفون لا يعطّل بقية المحادثة", pg.locator(".sc-comp > .sc-send").is_visible() and pg.locator(".sc-prep").count() == 0)
        c.close()
        c, st = mk(True, mic=("denied", "granted")); pg = chat(c)
        pg.locator(".sc-mic").click(); pg.wait_for_timeout(300); pg.locator(".sc-perm .btn:not(.pri)").click(); pg.wait_for_timeout(300)
        ck("«ليس الآن» لا يطلب الإذن ولا يسجل", "micRequest" not in pg.evaluate("__h.calls") and pg.locator(".sc-rec").count() == 0)
        c.close()
        c, st = mk(False); pg = chat(c); pg.locator(".sc-mic").click(); pg.wait_for_timeout(600)
        ck("المتصفح العادي: بلا حوار شرح ويبدأ التسجيل", pg.locator(".sc-perm").count() == 0 and pg.locator(".sc-rstop").is_visible()); c.close()
        # ───── تجهيز الصور
        c, st = mk(False); pg = chat(c)
        pg.fill(".sc-pill textarea", "تعليقي العام")
        pg.locator(".sc-comp input[type=file]").set_input_files([F("a.png"), F("b.png"), F("c.png")]); pg.wait_for_timeout(700)
        ck("ثلاث صور في شاشة التجهيز وتعليق عام معبّأ من الحقل", pg.locator(".sc-ppx").count() == 3 and pg.locator(".sc-ppt").input_value() == "تعليقي العام" and not st["atts"])
        ck("أهداف اللمس ≥ 40 وبلا تمرير أفقي", all(bb["height"] >= 39.5 for bb in [pg.locator(".sc-ppt2 .sc-hb").nth(i).bounding_box() for i in range(3)]) and pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        pg.locator(".sc-ppx").nth(0).locator("input[type=text]").fill("الأولى"); pg.locator(".sc-ppx").nth(1).locator("input[type=text]").fill("الثانية")
        pg.locator(".sc-ppx").nth(0).locator("[aria-label='تأخير الصورة']").click(); pg.wait_for_timeout(200)
        caps = pg.eval_on_selector_all(".sc-ppx input[type=text]", "x=>x.map(e=>e.value)")
        ck("إعادة الترتيب تنقل الصورة مع وصفها", caps == ["الثانية", "الأولى", ""], caps)
        pg.locator(".sc-ppx").nth(2).locator("[aria-label='حذف الصورة']").click(); pg.wait_for_timeout(200)
        ck("حذف صورة", pg.locator(".sc-ppx").count() == 2)
        pg.wait_for_timeout(500)
        ck("تقدير الحجم يظهر للخيارين", "(" in pg.locator("[data-e=orig]").inner_text() and "≈" in pg.locator("[data-e=cmp]").inner_text())
        st["fail_at"] = {102}                                   # تفشل الصورة الثانية عند أول محاولة (العدّاد يبدأ بعد رسالة التعليق العام +100)
        st["n"] = 0
        pg.locator(".sc-ppf .btn.pri").click(); pg.wait_for_timeout(1800)
        ck("التعليق العام يُرسل نصاً أولاً لأن للأولى وصفاً خاصاً", st["msgs"] == ["تعليقي العام"])
        ck("الرفع بالترتيب مع الوصف", [a["cap"] for a in st["atts"]][:1] == ["الثانية"], st["atts"])
        c.close()
        c, st = mk(False); pg = chat(c)
        pg.locator(".sc-comp input[type=file]").set_input_files([F("a.png"), F("b.png")]); pg.wait_for_timeout(700)
        st["fail_at"] = {2}; pg.locator(".sc-ppf .btn.pri").click(); pg.wait_for_timeout(1800)
        ck("فشلت الثانية فقط: تبقى الشاشة مع رسالة السبب وزر إعادة الفاشلة", pg.locator(".sc-ppx.ok").count() == 1 and pg.locator(".sc-ppx.fail").count() == 1 and "خطأ مؤقت" in pg.locator(".sc-ppx.fail").inner_text() and "إعادة محاولة الفاشلة (1)" in pg.locator(".sc-ppf .btn.pri").inner_text())
        first_fail = st["atts"][1]["cid"]; pg.locator(".sc-ppf .btn.pri").click(); pg.wait_for_timeout(1500)
        ck("إعادة المحاولة ترفع الفاشلة وحدها بنفس المعرّف (لا تكرار)", len(st["atts"]) == 3 and st["atts"][2]["cid"] == first_fail and pg.locator(".sc-prep").count() == 0)
        ck("بعد النجاح: رسالتا صورة فقط في المحادثة", pg.locator(".sc-m.mine .sc-img").count() == 2, pg.locator(".sc-m.mine .sc-img").count()); c.close()
        c, st = mk(False, batch=2); pg = chat(c)
        pg.locator(".sc-comp input[type=file]").set_input_files([F("a.png"), F("b.png"), F("c.png")]); pg.wait_for_timeout(600)
        ck("حد الدفعة من الإدارة: صورتان فقط ورسالة", pg.locator(".sc-ppx").count() == 2 and "الحد الأقصى 2" in pg.locator("body").inner_text()); c.close()
        c, st = mk(False, kb=200); pg = chat(c)
        pg.locator(".sc-comp input[type=file]").set_input_files([F("big.png", PNG + b"0" * 300000)]); pg.wait_for_timeout(600)
        pg.locator("input[name=pq][value=orig]").check(); pg.locator(".sc-ppf .btn.pri").click(); pg.wait_for_timeout(900)
        ck("الجودة الأصلية لا تضغط وتُبلغ بتجاوز الحد بدل الرفع", not st["atts"] and "أكبر من الحد" in pg.locator(".sc-ppx.fail").inner_text()); c.close()
        # ───── المسودة
        c, st = mk(False); pg = chat(c); pg.fill(".sc-pill textarea", "مسودة لم تُرسل"); pg.locator(".sc-pill textarea").dispatch_event("input"); pg.wait_for_timeout(200)
        pg.reload(); pg.wait_for_timeout(1500); pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(250); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
        ck("المسودة تُستعاد بعد إعادة التحميل", pg.locator(".sc-pill textarea").input_value() == "مسودة لم تُرسل")
        pg.locator(".sc-pill textarea").press("Enter"); pg.wait_for_timeout(500)
        ck("وتُحذف بعد الإرسال", pg.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('tta_dr_')).length") == 0); c.close()
        b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
