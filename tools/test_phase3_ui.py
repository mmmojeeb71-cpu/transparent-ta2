"""v10.9.15: ردّ، تعديل (ضمن المهلة فقط)، تفاعلات، بحث داخل المحادثة والقفز لرسالة غير محمّلة، شاشة معلومات المحادثة (وسائط/ملفات/روابط)،
تثبيت/أرشفة/خلفية شخصية. الخادم مُحاكى."""
import json, os, re, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
NOW = datetime.now(timezone.utc)
def iso(mins): return (NOW - timedelta(minutes=mins)).strftime("%Y-%m-%dT%H:%M:%SZ")
def M(i, body, mine=False, mins=1, **k):
    d = {"id": i, "sender": 1 if mine else 22, "name": "أنا" if mine else "علي أحمد", "body": body, "deleted": False, "at": iso(mins), "mine": mine}; d.update(k); return d
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk():
            c = b.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="ar-SA"); c._as = "student"
            c.add_init_script("if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}")
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"sent": [], "put": [], "react": [], "pref": [], "msgs": [
                M(1, "مرحباً بالجميع", mins=300), M(2, "هذه رسالتي القابلة للتعديل", mine=True, mins=2), M(3, "رسالتي القديمة", mine=True, mins=60),
                M(4, "رسالة فيها مرفق", mine=True, mins=1, att={"id": 70, "kind": "file", "size": 1000, "fn": "a.pdf", "ext": "pdf"}), M(5, "شاهد https://example.com/x", mins=1)], "chats_extra": {}}
            ST = st
            def cfg(r):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=False, files=False, video=False, edit_min=15, pin_max=3, max_msg=1000)
                r.fulfill(status=200, content_type="application/json", body=json.dumps(d, ensure_ascii=False))
            def j(r, x, s=200): r.fulfill(status=s, content_type="application/json", body=json.dumps(x, ensure_ascii=False))
            def chats(r):
                base_items = [{"id": 7, "kind": "dm", "title": "علي أحمد", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "x", "at": "", "mine": True}, "at": "2026-12-16T10:01:00Z", "peer": {"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0}, "pinned": ST["chats_extra"].get(7, {}).get("pinned", False), "archived": ST["chats_extra"].get(7, {}).get("archived", False)},
                              {"id": 8, "kind": "dm", "title": "منى", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "y", "at": "", "mine": False}, "at": "2026-12-17T10:01:00Z", "peer": {"id": 30, "name": "منى", "username": "mona", "avatar": False, "v": 0}, "pinned": False, "archived": ST["chats_extra"].get(8, {}).get("archived", True)}]
                base_items.sort(key=lambda x: 0 if x["pinned"] else 1); j(r, {"items": base_items})
            def msgs(r):
                u = urlparse(r.request.url)
                if r.request.method != "GET": return r.fallback()
                q = parse_qs(u.query); after = int(q.get("after", ["0"])[0])
                j(r, {"items": [x for x in ST["msgs"] if x["id"] > after], "more": False, "peer_read": 0, "role": "member", "chat": {"id": 7, "kind": "dm", "status": "", "disabled": False, "title": "", "gender": "", "descr": "", "bg": "", "my_bg": ST.get("my_bg", "")}})
            def send(r):
                body = json.loads(r.request.post_data); ST["sent"].append(body)
                m = M(100 + len(ST["sent"]), body["body"], mine=True)
                if body.get("reply_to"):
                    t = next(x for x in ST["msgs"] if x["id"] == body["reply_to"]); m["reply"] = {"id": t["id"], "name": t["name"], "body": t["body"], "deleted": False}
                ST["msgs"].append(m); j(r, {"ok": True, "message": m})
            def edit(r):
                mid = int(r.request.url.rsplit("/", 1)[1]); body = json.loads(r.request.post_data); ST["put"].append((mid, body))
                m = next(x for x in ST["msgs"] if x["id"] == mid); m["body"] = body["body"]; m["edited"] = True; j(r, {"ok": True, "message": m})
            def react(r):
                mid = int(re.search(r"/messages/(\d+)/react", r.request.url).group(1)); e = json.loads(r.request.post_data)["emoji"]; ST["react"].append((mid, e))
                m = next(x for x in ST["msgs"] if x["id"] == mid)
                if m.get("my_react") == e: m["react"] = {}; m["my_react"] = ""
                else: m["react"] = {e: 1}; m["my_react"] = e
                j(r, {"ok": True, "react": m["react"], "my_react": m["my_react"]})
            def search(r):
                q = parse_qs(urlparse(r.request.url).query).get("q", [""])[0]
                j(r, {"q": q, "items": [{"id": 1, "name": "علي أحمد", "mine": False, "at": iso(300), "body": "مرحباً بالجميع"}] if "مرح" in q else []})
            def around(r):
                j(r, {"items": [M(1, "مرحباً بالجميع", mins=300), M(2, "تالية", mins=299)], "more": False, "target": 1})
            def shared(r):
                tab = parse_qs(urlparse(r.request.url).query).get("tab", ["media"])[0]
                if tab == "media": j(r, {"tab": tab, "items": [{"id": 3, "at": iso(5), "name": "x", "att": {"id": 71, "kind": "image", "size": 10}}], "more": False})
                elif tab == "files": j(r, {"tab": tab, "items": [{"id": 4, "at": iso(5), "name": "x", "att": {"id": 70, "kind": "file", "size": 1000, "fn": "تقرير.pdf", "ext": "pdf"}}], "more": False})
                elif tab == "links": j(r, {"tab": tab, "items": [{"id": 5, "at": iso(5), "name": "x", "links": ["https://example.com/x", "javascript:alert(1)"]}], "more": False})
                else: j(r, {"tab": tab, "items": [], "more": False})
            def info(r):
                j(r, {"id": 7, "kind": "dm", "title": "علي أحمد", "counts": {"media": 1, "files": 1, "audio": 0, "links": 1}, "my_bg": ST.get("my_bg", ""), "bgs": ["mint", "sky", "night"], "pinned": ST["chats_extra"].get(7, {}).get("pinned", False), "archived": False,
                          "peer": {"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0, "bio": "أحب الشبكات"}})
            def pref(r):
                cid = int(re.search(r"/chats/(\d+)/pref", r.request.url).group(1)); body = json.loads(r.request.post_data); ST["pref"].append((cid, body))
                e = ST["chats_extra"].setdefault(cid, {})
                if "pinned" in body: e["pinned"] = bool(body["pinned"])
                if "archived" in body: e["archived"] = bool(body["archived"])
                if "bg" in body: ST["my_bg"] = body["bg"]
                j(r, {"ok": True, "pinned": e.get("pinned", False), "archived": e.get("archived", False), "bg": ST.get("my_bg", "")})
            def media(r):
                r.fulfill(status=200, content_type="image/png", body=G.PNG)
            c.route("**/api/social/config", cfg); c.route("**/api/social/chats", chats); c.route(re.compile(r".*/api/social/chats/7/messages(\?.*)?$"), lambda r: msgs(r) if r.request.method == "GET" else send(r))
            c.route(re.compile(r".*/api/social/messages/\d+$"), lambda r: edit(r) if r.request.method == "PUT" else r.fallback()); c.route(re.compile(r".*/api/social/messages/\d+/react$"), react)
            c.route(re.compile(r".*/api/social/chats/7/search.*"), search); c.route(re.compile(r".*/api/social/chats/7/around/\d+$"), around); c.route(re.compile(r".*/api/social/chats/7/shared.*"), shared)
            c.route(re.compile(r".*/api/social/chats/7/info$"), info); c.route(re.compile(r".*/api/social/chats/\d+/pref$"), pref); c.route(re.compile(r".*/api/social/media/\d+.*"), media)
            return c, st
        def hub(c):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); return pg
        def chat(c):
            pg = hub(c); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900); return pg
        # ── ردّ
        c, st = mk(); pg = chat(c)
        pg.locator(".sc-m[data-id='5'] .sc-lr").click(); pg.wait_for_timeout(200)
        ck("شريط الردّ يظهر باسم المرسل ونص الرسالة", pg.locator(".sc-rpb").is_visible() and "علي أحمد" in pg.locator(".sc-rpb").inner_text() and "example.com" in pg.locator(".sc-rpb").inner_text())
        pg.fill(".sc-pill textarea", "ردّي"); pg.locator(".sc-pill textarea").press("Enter"); pg.wait_for_timeout(700)
        ck("الإرسال يحمل reply_to ويُغلق الشريط ويظهر اقتباس", st["sent"] and st["sent"][-1]["reply_to"] == 5 and not pg.locator(".sc-rpb").is_visible() and pg.locator(".sc-m.mine .sc-rq").count() == 1, st["sent"])
        pg.locator(".sc-m.mine .sc-rq").click(); pg.wait_for_timeout(300)
        ck("الضغط على الاقتباس ينتقل للرسالة الأصلية (تمييز)", pg.locator(".sc-m[data-id='5'].hl").count() == 1)
        pg.locator(".sc-m[data-id='5'] .sc-lr").click(); pg.locator(".sc-rpb .sc-hb").click()
        ck("إلغاء الردّ", not pg.locator(".sc-rpb").is_visible())
        # ── تعديل
        ck("زر التعديل ضمن المهلة فقط ولرسالتي النصية فقط", pg.locator(".sc-m[data-id='2'] .sc-le").count() == 1 and pg.locator(".sc-m[data-id='3'] .sc-le").count() == 0 and pg.locator(".sc-m[data-id='4'] .sc-le").count() == 0 and pg.locator(".sc-m[data-id='5'] .sc-le").count() == 0)
        pg.locator(".sc-m[data-id='2'] .sc-le").click(); pg.wait_for_timeout(200)
        ck("وضع التعديل يعبّئ النص ويعرض شريط «تعديل الرسالة»", pg.locator(".sc-pill textarea").input_value() == "هذه رسالتي القابلة للتعديل" and "تعديل الرسالة" in pg.locator(".sc-rpb").inner_text())
        pg.fill(".sc-pill textarea", "نص معدّل"); pg.locator(".sc-pill textarea").press("Enter"); pg.wait_for_timeout(600)
        ck("PUT بالنص الجديد وتظهر «معدّلة» ولا رسالة جديدة", st["put"] == [(2, {"body": "نص معدّل"})] and "معدّلة" in pg.locator(".sc-m[data-id='2']").inner_text() and "نص معدّل" in pg.locator(".sc-m[data-id='2']").inner_text() and len(st["sent"]) == 1)
        ck("بعد التعديل: الحقل فارغ والشريط مغلق", pg.locator(".sc-pill textarea").input_value() == "" and not pg.locator(".sc-rpb").is_visible())
        # ── تفاعلات
        pg.locator(".sc-m[data-id='1'] .sc-lx").click(); pg.wait_for_timeout(150)
        ck("قائمة التفاعلات ست خيارات", pg.locator(".sc-rpe").count() == 6)
        pg.locator(".sc-rpe").first.click(); pg.wait_for_timeout(400)
        ck("التفاعل يُرسل ويظهر عدّاد مظلّل", st["react"] == [(1, "👍")] and pg.locator(".sc-m[data-id='1'] .sc-rc.me").count() == 1)
        pg.locator(".sc-m[data-id='1'] .sc-rc").click(); pg.wait_for_timeout(400)
        ck("الضغط على نفس التفاعل يزيله", pg.locator(".sc-m[data-id='1'] .sc-rc").count() == 0 and len(st["react"]) == 2)
        # ── بحث
        pg.locator(".sc-hs").click(); pg.wait_for_timeout(200); pg.fill(".sc-sbar input", "م"); pg.wait_for_timeout(500)
        ck("أقل من حرفين: لا طلب بحث", pg.locator(".sc-sr").count() == 0)
        pg.fill(".sc-sbar input", "مرح"); pg.wait_for_timeout(900)
        ck("نتيجة البحث تظهر", pg.locator(".sc-sr").count() == 1 and "مرحباً" in pg.locator(".sc-sr").inner_text())
        pg.evaluate("document.querySelector('.sc-m[data-id=\"1\"]').remove()")
        pg.locator(".sc-sr").click(); pg.wait_for_timeout(800)
        ck("القفز لرسالة غير محمّلة يجلب نافذة حولها ويميّزها", pg.locator(".sc-m[data-id='1'].hl").count() == 1 and not pg.locator(".sc-sbar").count())
        # ── معلومات المحادثة
        pg.locator(".sc-tcol").click(); pg.wait_for_timeout(800)
        ck("شاشة المعلومات: الاسم والنبذة وعدّادات التبويبات", pg.locator(".sc-inf").is_visible() and "أحب الشبكات" in pg.locator(".sc-inf").inner_text() and pg.locator(".sc-itb").count() == 4 and "الوسائط" in pg.locator(".sc-itb").first.inner_text())
        ck("تبويب الوسائط يعرض شبكة صور", pg.locator(".sc-ig .sc-it").count() == 1)
        pg.locator(".sc-itb[data-k=files]").click(); pg.wait_for_timeout(400)
        ck("تبويب الملفات يعرض بطاقة مستند", pg.locator(".sc-ifl .sc-doc").count() == 1 and "تقرير.pdf" in pg.locator(".sc-ifl").inner_text())
        pg.locator(".sc-itb[data-k=links]").click(); pg.wait_for_timeout(400)
        ck("الروابط: http(s) فقط روابط حقيقية بـ noopener وjavascript: نص فقط", pg.locator(".sc-ifl a.sc-il").count() == 1 and "noopener" in pg.locator("a.sc-il").get_attribute("rel") and pg.locator("span.sc-il").count() == 1)
        pg.locator(".sc-ifg .sc-sw[data-k=night]").click(); pg.wait_for_timeout(400)
        ck("الخلفية الشخصية تُحفظ وتُطبّق", ("7", ) and (7, {"bg": "night"}) in st["pref"] and pg.locator(".sc-msgs").get_attribute("data-bg") == "night")
        pg.locator(".sc-ifp .btn").first.click(); pg.wait_for_timeout(400)
        ck("زر التثبيت يرسل pinned=1", (7, {"pinned": 1}) in st["pref"])
        ck("بلا تمرير أفقي", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")); c.close()
        # ── القائمة: مثبّتة/مؤرشفة
        c, st = mk(); pg = hub(c)
        ck("المؤرشفة لا تظهر في «الكل»", pg.locator(".sc-row").count() == 1 and "علي أحمد" in pg.locator(".sc-row").first.inner_text())
        pg.locator(".sc-chip", has_text="المؤرشفة").click(); pg.wait_for_timeout(300)
        ck("مرشّح «المؤرشفة» يعرضها", pg.locator(".sc-row").count() == 1 and "منى" in pg.locator(".sc-row").first.inner_text())
        pg.locator(".sc-chip", has_text="الكل").click(); pg.wait_for_timeout(300)
        pg.locator(".sc-row").first.dispatch_event("contextmenu"); pg.wait_for_timeout(300)
        ck("قائمة الصف: تثبيت وأرشفة", pg.locator(".sc-rm .btn").count() == 3)
        pg.locator(".sc-rm .btn", has_text="تثبيت").click(); pg.wait_for_timeout(700)
        ck("التثبيت يُرسل ويظهر 📌 على الصف", (7, {"pinned": 1}) in st["pref"] and pg.locator(".sc-row .sc-pn").count() == 1)
        c.close()
        b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
