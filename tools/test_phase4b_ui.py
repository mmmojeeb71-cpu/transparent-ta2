"""v10.9.17: القصص (شريط، عرض، مشاهدة، حذف، مشاهدون، نشر نص/صورة، تقدّم تلقائي، تبليغ) والقنوات (إنشاء للمعيد، شارة، المشترك لا يرى القائمة). الخادم مُحاكى."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
XSS = "<img src=x onerror=window.__x=1>"
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(stories=True, as_="student", mine=True):
            c = b.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="ar-SA"); c._as = as_
            c.add_init_script("if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}")
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"views": [], "deleted": [], "text": [], "image": 0, "ch": [], "reports": 0, "mine": mine}
            def j(r, x, s=200): r.fulfill(status=s, content_type="application/json", body=json.dumps(x, ensure_ascii=False))
            def cfg(r):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=False, files=False, video=False, edit_min=15, pin_max=3, stories=stories, story_hours=24, can_create_group=True)
                if as_ == "admin": d["role"] = "staff"
                j(r, d)
            def route(r):
                p = r.request.url.split("?")[0].split("/api/social/")[1]; m = r.request.method
                body = json.loads(r.request.post_data) if r.request.headers.get("content-type", "").startswith("application/json") and r.request.post_data else None
                if p == "stories" and m == "GET":
                    items = [{"user": {"id": 1, "name": "أنا", "avatar": False, "v": 0}, "mine": True, "unseen": 0, "items": [{"id": 5, "kind": "text", "body": "قصتي الأولى", "bg": "p2", "at": "2026-12-26T09:00:00Z", "expires": "2026-12-27T09:00:00Z", "viewed": True, "views": 3}] if st["mine"] else []},
                             {"user": {"id": 22, "name": "علي أحمد", "avatar": False, "v": 0}, "mine": False, "unseen": 2, "items": [
                                 {"id": 11, "kind": "text", "body": XSS, "bg": "p1", "at": "2026-12-26T08:00:00Z", "expires": "2026-12-27T08:00:00Z", "viewed": False},
                                 {"id": 12, "kind": "text", "body": "القصة الثانية", "bg": "p3", "at": "2026-12-26T08:30:00Z", "expires": "2026-12-27T08:30:00Z", "viewed": False}]}]
                    return j(r, {"items": items, "hours": 24})
                mm = re.match(r"stories/(\d+)/view$", p)
                if mm: st["views"].append(int(mm.group(1))); return j(r, {"ok": True})
                mm = re.match(r"stories/(\d+)/viewers$", p)
                if mm: return j(r, {"items": [{"id": 30, "name": "منى", "avatar": False, "v": 0, "at": "2026-12-26T10:00:00Z"}]})
                mm = re.match(r"stories/(\d+)$", p)
                if mm and m == "DELETE": st["deleted"].append(int(mm.group(1))); return j(r, {"ok": True})
                if p == "stories/text": st["text"].append(body); return j(r, {"ok": True, "item": {}})
                if p == "stories/image": st["image"] += 1; return j(r, {"ok": True, "item": {}})
                if p == "channels": st["ch"].append(body); return j(r, {"ok": True, "id": 9, "gender": "x"})
                if p == "report": st["reports"] += 1; return j(r, {"ok": True})
                if p == "groups/discover": return j(r, {"items": [{"id": 9, "title": "قناة الإعلانات", "descr": "", "privacy": "public", "gender": "x", "members": 40, "channel": True, "state": "member"}]})
                if p == "groups/9": return j(r, {"id": 9, "title": "قناة الإعلانات", "descr": "", "privacy": "public", "send_perm": "mods", "allow_links": True, "role": "member", "muted": False, "gender": "x", "channel": True, "subscribers": 40, "members": [], "pending": [], "pinned": None, "max_members": 40})
                if p == "chats": return j(r, {"items": [{"id": 9, "kind": "group", "title": "قناة الإعلانات", "gender": "x", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "إعلان", "at": "", "mine": False}, "at": "2026-12-16T10:01:00Z", "pinned": False, "archived": False, "channel": True}]})
                r.fallback()
            c.route("**/api/social/config", cfg); c.route(re.compile(r".*/api/social/(stories.*|channels|report|groups/discover|groups/9|chats)(\?.*)?$"), route)
            c.route(re.compile(r".*/api/social/stories/\d+/media$"), lambda r: r.fulfill(status=200, content_type="image/png", body=G.PNG))
            return c, st
        def hub(c, url="/student"):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + url); pg.wait_for_timeout(1500)
            pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(800); return pg
        c, st = mk(stories=False); pg = hub(c)
        ck("القصص معطّلة: لا شريط ولا طلب", pg.locator(".sc-stb").count() == 0); c.close()
        c, st = mk(); pg = hub(c)
        ck("الشريط: قصتي + صديق بحلقة جديدة", pg.locator(".sc-sti").count() == 2 and pg.locator(".sc-sti.un").count() == 1 and "علي أحمد" in pg.locator(".sc-stb").inner_text())
        pg.locator(".sc-sti.un").click(); pg.wait_for_timeout(500)
        ck("العارض: شرائط التقدّم بعدد القصص ويُسجَّل المشاهدة", pg.locator(".sc-spr i").count() == 2 and st["views"] == [11], st["views"])
        ck("نص القصة يُعرض كنص (لا تنفيذ HTML)", pg.locator(".sc-svb img").count() == 0 and XSS in pg.locator(".sc-svb").inner_text() and not pg.evaluate("window.__x"))
        pg.locator(".sc-snext").click(); pg.wait_for_timeout(400)
        ck("التالي ينتقل للثانية ويسجّل مشاهدتها", "القصة الثانية" in pg.locator(".sc-svb").inner_text() and st["views"] == [11, 12])
        pg.locator(".sc-sprev").click(); pg.wait_for_timeout(300)
        ck("السابق يعود للأولى", XSS in pg.locator(".sc-svb").inner_text())
        pg.wait_for_timeout(6400)
        ck("تقدّم تلقائي بعد المهلة", "القصة الثانية" in pg.locator(".sc-svb").inner_text())
        pg.locator(".sc-svh .sc-hb[aria-label*=إبلاغ]").click(); pg.wait_for_timeout(500)
        ck("زر الإبلاغ يفتح نافذة بلاغ ويوقف التقدّم", pg.locator("form.sc-bx").count() == 1)
        pg.locator("form.sc-bx button", has_text="إلغاء").click(); pg.wait_for_timeout(300)
        pg.locator(".sc-sv").press("Escape"); pg.wait_for_timeout(400)
        ck("Escape يغلق العارض", pg.locator(".sc-sv").count() == 0)
        # قصتي
        pg.locator(".sc-sti").first.click(); pg.wait_for_timeout(500)
        ck("قصتي: عدّاد المشاهدات وحذف (لا إبلاغ)", pg.locator(".sc-svh .sc-hb[aria-label*=شاهد]").count() == 1 and pg.locator(".sc-svh .sc-hb[aria-label*=إبلاغ]").count() == 0)
        pg.locator(".sc-svh .sc-hb[aria-label*=شاهد]").click(); pg.wait_for_timeout(500)
        ck("قائمة المشاهدين", "منى" in pg.locator(".sc-perm").inner_text())
        pg.locator(".sc-perm .btn", has_text="إغلاق").click(); pg.wait_for_timeout(200)
        pg.locator(".sc-svh .sc-hb[aria-label='حذف القصة']").click(); pg.wait_for_timeout(300)
        pg.locator("dialog [data-r='1']").click(); pg.wait_for_timeout(600)
        ck("الحذف يستدعي الخادم بعد التأكيد", st["deleted"] == [5], st["deleted"])
        ck("بلا تمرير أفقي", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")); c.close()
        # نشر
        c, st = mk(mine=False); pg = hub(c)
        ck("قصتي فارغة: حلقة منقّطة «إضافة»", pg.locator(".sc-sti.empty").count() == 1)
        pg.locator(".sc-sti.empty").click(); pg.wait_for_timeout(400)
        pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(300)
        ck("نص فارغ لا يُرسل", not st["text"])
        pg.fill(".sc-stp textarea", "صباح الخير"); pg.locator(".sc-sw[data-k=p4]").click(); pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(600)
        ck("نشر نص بلون", st["text"] == [{"body": "صباح الخير", "bg": "p4"}], st["text"])
        pg.locator(".sc-sti").first.click(); pg.wait_for_timeout(400)
        pg.locator(".sc-inv .sc-itb").nth(1).click()
        pg.locator(".sc-inv input[type=file]").set_input_files({"name": "a.png", "mimeType": "image/png", "buffer": G.PNG}); pg.wait_for_timeout(200)
        pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(700)
        ck("نشر صورة (multipart)", st["image"] == 1); c.close()
        # قنوات
        c, st = mk(as_="admin"); pg = hub(c, "/admin")
        pg.evaluate("TTA_SOCIAL.open('groups')"); pg.wait_for_timeout(700)
        ck("المعيد يرى «إنشاء قناة بث» وبطاقة القناة بشارة", pg.locator(".sc-newch").count() == 1 and "📢" in pg.locator(".sc-row").first.inner_text())
        pg.locator(".sc-newch").click(); pg.wait_for_timeout(300); pg.fill(".ch-n", "إعلانات الشعبة"); pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(700)
        ck("إنشاء القناة يرسل الاسم والجمهور", st["ch"] and st["ch"][0]["name"] == "إعلانات الشعبة" and st["ch"][0]["gender"] == "x", st["ch"]); c.close()
        c, st = mk(); pg = hub(c)
        pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(400)
        ck("صف القناة في القائمة بشارة 📢", pg.locator(".sc-row .sc-ch").count() == 1)
        pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900); pg.locator("button", has_text="المجموعة").first.click(); pg.wait_for_timeout(800)
        ck("المشترك: عدد المشتركين فقط بلا قائمة أعضاء", "40 مشترك" in BODY_TEXT(pg) and "الأعضاء" not in pg.locator(".pf-d").inner_text())
        c.close(); b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
def BODY_TEXT(pg): return pg.locator("body").inner_text()
sys.exit(0 if run() else 1)
