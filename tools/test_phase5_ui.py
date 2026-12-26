"""v10.9.18: الخصوصية (آخر ظهور/متصل الآن/إيصالات القراءة) وحوار الأجهزة. الخادم مُحاكى."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(pres):
            c = b.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="ar-SA"); c._as = "student"
            c.add_init_script("if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}")
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"priv": [], "dev_del": [], "devs": [{"id": 1, "label": "هذا الهاتف", "created": "2026-12-01", "last_used": "2026-12-26 10:00", "current": True}, {"id": 2, "label": "حاسوب المكتب", "created": "2026-12-02", "last_used": "", "current": False}]}
            def j(r, x, s=200): r.fulfill(status=s, content_type="application/json", body=json.dumps(x, ensure_ascii=False))
            def cfg(r):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=False, files=False, video=False, edit_min=15, pin_max=3, privacy={"last_seen": "peers", "receipts": 1}); j(r, d)
            def msgs(r):
                if r.request.method != "GET": return r.fallback()
                out = {"items": [{"id": 1, "sender": 1, "name": "أنا", "body": "مرحبا", "deleted": False, "at": "2026-12-26T09:00:00Z", "mine": True}], "more": False, "peer_read": 1, "role": "member", "chat": {"id": 7, "kind": "dm", "status": "", "disabled": False, "title": "", "gender": "", "descr": "", "bg": "", "my_bg": ""}}
                if "after=" not in r.request.url and pres is not None: out["presence"] = pres
                j(r, out)
            def route(r):
                p = r.request.url.split("?")[0].split("/api/")[1]; m = r.request.method
                body = json.loads(r.request.post_data) if r.request.post_data else None
                if p == "social/privacy": st["priv"].append(body); return j(r, {"ok": True, **body})
                if p == "account/devices" and m == "GET": return j(r, {"items": st["devs"], "allowed": True})
                if p == "account/devices" and m == "DELETE": st["devs"] = [x for x in st["devs"] if x["current"]]; st["dev_del"].append("all"); return j(r, {"ok": True})
                mm = re.match(r"account/devices/(\d+)$", p)
                if mm: st["dev_del"].append(int(mm.group(1))); st["devs"] = [x for x in st["devs"] if x["id"] != int(mm.group(1))]; return j(r, {"ok": True})
                r.fallback()
            def chl(r):
                if r.request.method != "GET": return r.fallback()
                j(r, {"items": [{"id": 7, "kind": "dm", "title": "علي أحمد", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "أهلاً", "at": "", "mine": True}, "at": "2026-12-16T10:01:00Z", "peer": {"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0}}]})
            c.route(re.compile(r".*/api/social/chats(\?.*)?$"), chl)
            c.route("**/api/social/config", cfg); c.route(re.compile(r".*/api/social/chats/7/messages(\?.*)?$"), msgs); c.route(re.compile(r".*/api/(social/privacy|account/devices.*)$"), route)
            return c, st
        def chat(c):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900); return pg
        c, st = mk({"hidden": False, "at": "2026-12-26T08:00:00Z", "online": True}); pg = chat(c)
        ck("متصل الآن", "متصل الآن" in pg.locator(".sc-sub").inner_text() and "on" in pg.locator(".sc-sub").get_attribute("class")); c.close()
        c, st = mk({"hidden": False, "at": "2026-12-20T08:00:00Z", "online": False}); pg = chat(c)
        ck("آخر ظهور بالتاريخ", "آخر ظهور" in pg.locator(".sc-sub").inner_text()); c.close()
        c, st = mk({"hidden": True}); pg = chat(c)
        ck("مخفي: لا سطر حالة", pg.locator(".sc-sub").count() == 0); c.close()
        c, st = mk(None); pg = chat(c)
        ck("بلا presence: لا سطر حالة", pg.locator(".sc-sub").count() == 0); c.close()
        # الخصوصية والأجهزة
        c, st = mk(None); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500); pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600)
        pg.locator(".sc-kebab").click(); pg.locator(".sc-mi[data-t=priv]").click(); pg.wait_for_timeout(400)
        ck("خيارا الخصوصية الجديدان ظاهران", pg.locator(".sc-prvd select[data-k=last_seen]").count() == 1 and pg.locator(".sc-prvd select[data-k=receipts]").count() == 1)
        pg.locator("select[data-k=receipts]").select_option("0"); pg.wait_for_timeout(400)
        ck("إيقاف الإيصالات يُحفظ", st["priv"] == [{"last_seen": "peers", "receipts": 0}], st["priv"])
        pg.locator("select[data-k=last_seen]").select_option("none"); pg.wait_for_timeout(400)
        ck("إخفاء آخر الظهور يُحفظ مع الإيصالات الحالية", st["priv"][-1] == {"last_seen": "none", "receipts": 0})
        pg.locator(".sc-devb").click(); pg.wait_for_timeout(500)
        ck("قائمة الأجهزة: جهازان والحالي موسوم", pg.locator(".sc-ivr").count() == 2 and "هذا الجهاز" in pg.locator(".sc-ivr").first.inner_text())
        pg.locator(".sc-ivr .btn", has_text="إزالة").last.click(); pg.wait_for_timeout(500)
        ck("إزالة جهاز تستدعي الخادم وتحدّث القائمة", st["dev_del"] == [2] and pg.locator(".sc-ivr").count() == 1)
        ck("بلا تمرير أفقي", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        c.close(); b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
