"""v10.9.16: رابط دعوة (معاينة/انضمام/خطأ)، إنشاء/نسخ/إبطال الروابط، صلاحيات المجموعة، كتم بمدة، إعدادات الإشعارات، بحث شامل. الخادم مُحاكى."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S, test_assistant_ui as A, test_social_ui as T, test_social_gender_ui as G, test_comm_ui as C
from playwright.sync_api import sync_playwright
res = []; errs = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(role="member", inv_state="none", bad_token=False):
            c = b.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="ar-SA", permissions=["clipboard-read", "clipboard-write"]); c._as = "student"
            c.add_init_script("if(!sessionStorage.getItem('s')){sessionStorage.setItem('s','1');localStorage.setItem('tta_token','demo');}")
            G.ST.update(g="m", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); C.mount2(c); C.mount3(c)
            st = {"joined": [], "created": [], "revoked": [], "perms": [], "mute": [], "notif": [], "gs": [], "invs": [], "prefs": {"media": "all", "voice": "all", "invite": "mods"}, "np": {"dm": 1, "group": 1, "teacher": 1, "req": 1}}
            def j(r, x, s=200): r.fulfill(status=s, content_type="application/json", body=json.dumps(x, ensure_ascii=False))
            def cfg(r):
                d = T.cfg(); d.update(gender="m", sep=False, images=True, voice=False, files=False, video=False, edit_min=15, pin_max=3)
                j(r, d)
            def route(r):
                u = urlparse(r.request.url); p = u.path; m = r.request.method
                body = json.loads(r.request.post_data) if r.request.post_data else None
                if p.startswith("/api/social/invites/"):
                    if bad_token: return j(r, {"detail": "الرابط غير صالح أو منتهٍ"}, 404)
                    if p.endswith("/join"): st["joined"].append(p.split("/")[-2]); return j(r, {"ok": True, "state": "member", "chat_id": 9})
                    return j(r, {"title": "مجموعة الدعوة", "descr": "وصف المجموعة", "members": 12, "state": inv_state, "chat_id": 9 if inv_state == "member" else 0})
                if re.match(r"/api/social/groups/9/invites$", p):
                    if m == "POST": st["created"].append(body); i = {"id": 50 + len(st["created"]), "token": "TKN%d" % len(st["created"]), "path": "/student?invite=TKN%d" % len(st["created"]), "expires": "", "max_uses": body["max_uses"], "uses": 0, "live": True, "at": "2026-12-26T10:00:00Z"}; st["invs"].append(i); return j(r, {"ok": True, "invite": i})
                    return j(r, {"items": st["invs"]})
                mm = re.match(r"/api/social/groups/9/invites/(\d+)$", p)
                if mm: st["revoked"].append(int(mm.group(1))); st["invs"] = [i for i in st["invs"] if i["id"] != int(mm.group(1))]; return j(r, {"ok": True})
                if p == "/api/social/groups/9/perms":
                    if m == "PUT": st["perms"].append(body); st["prefs"].update(body); return j(r, {"ok": True, **st["prefs"]})
                    return j(r, st["prefs"])
                if p == "/api/social/groups/9" and m == "GET":
                    return j(r, {"id": 9, "title": "فريق الشبكات", "descr": "", "privacy": "public", "send_perm": "all", "allow_links": True, "role": role, "muted": False, "gender": "x", "members": [{"id": 1, "name": "أنا", "username": "me", "role": role, "avatar": False, "v": 0}], "pending": [], "pinned": None, "max_members": 40})
                mm = re.match(r"/api/social/chats/(\d+)/mute_for$", p)
                if mm: st["mute"].append(body); return j(r, {"ok": True, "muted": body["hours"] != -1, "until": "" if body["hours"] <= 0 else "2026-12-27T10:00:00Z"})
                if p == "/api/social/notif-prefs":
                    if m == "PUT": st["notif"].append(body); st["np"].update(body); return j(r, {"ok": True, **st["np"]})
                    return j(r, st["np"])
                if p == "/api/social/gsearch":
                    q = parse_qs(u.query).get("q", [""])[0]; st["gs"].append(q)
                    return j(r, {"q": q, "items": [{"id": 77, "chat_id": 7, "kind": "dm", "title": "علي أحمد", "who": "علي أحمد", "body": "موعد الاختبار غداً", "at": "2026-12-25T10:00:00Z"}] if "اختبار" in q else []})
                r.fallback()
            c.route("**/api/social/config", cfg); c.route(re.compile(r".*/api/social/(invites/.*|groups/9(/.*)?|chats/\d+/mute_for|notif-prefs|gsearch)(\?.*)?$"), route)
            return c, st
        def hub(c, url="/student"):
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + url); pg.wait_for_timeout(1800)
            if "invite" not in url: pg.evaluate("TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600)
            return pg
        # ── رابط دعوة صالح
        c, st = mk(inv_state="none"); pg = hub(c, "/student?invite=abc123")
        ck("فتح رابط دعوة يعرض اسم المجموعة ووصفها وعدد الأعضاء", pg.locator(".sc-perm").is_visible() and "مجموعة الدعوة" in pg.locator(".sc-perm").inner_text() and "12" in pg.locator(".sc-perm").inner_text())
        ck("المعاملة تُنظَّف من الرابط (لا تكرار عند التحديث)", "invite=" not in pg.url)
        pg.locator(".sc-perm .btn.pri").click(); pg.wait_for_timeout(1200)
        ck("الانضمام يرسل الرمز ويفتح المجموعة", st["joined"] == ["abc123"] and pg.locator(".sc-thread-b, .sc-msgs").count() >= 1, st["joined"]); c.close()
        c, st = mk(inv_state="full"); pg = hub(c, "/student?invite=abc")
        ck("مجموعة مكتملة: رسالة بلا زر انضمام", "مكتملة" in pg.locator(".sc-perm").inner_text() and pg.locator(".sc-perm .btn.pri").count() == 0); c.close()
        c, st = mk(bad_token=True); pg = hub(c, "/student?invite=zzz"); pg.wait_for_timeout(400)
        ck("رابط منتهٍ: رسالة خطأ ولا نافذة انضمام", pg.locator(".sc-perm").count() == 0 and not st["joined"]); c.close()
        # ── إنشاء/نسخ/إبطال + صلاحيات (مشرف)
        c, st = mk(role="owner"); pg = hub(c)
        pg.evaluate("TTA_SOCIAL.open('chats','9')"); pg.wait_for_timeout(300)
        c.close(); c, st = mk(role="owner"); pg = hub(c)
        pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
        pg.locator("button", has_text="المجموعة").first.click(); pg.wait_for_timeout(800)
        ck("مشرف المجموعة يرى «روابط الدعوة» و«صلاحيات»", pg.locator(".sc-gi").count() == 1 and pg.locator(".sc-gp").count() == 1)
        pg.locator(".sc-gi").click(); pg.wait_for_timeout(500)
        pg.locator(".iv-n").fill("5"); pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(500)
        ck("إنشاء رابط: يُرسل المدة والحد ويظهر الرابط", st["created"] == [{"hours": 168, "max_uses": 5}] and pg.locator(".sc-ivr").count() == 1 and "invite=TKN1" in pg.locator(".sc-ivu").inner_text())
        pg.locator(".sc-ivr .btn", has_text="نسخ").click(); pg.wait_for_timeout(300)
        ck("النسخ يضع الرابط الكامل في الحافظة", "/student?invite=TKN1" in pg.evaluate("navigator.clipboard.readText()"))
        pg.locator(".sc-ivr .btn", has_text="إبطال").click(); pg.wait_for_timeout(400)
        ck("الإبطال يحذف الصف ويستدعي الخادم", st["revoked"] == [51] and pg.locator(".sc-ivr").count() == 0)
        pg.locator(".sc-perm .btn", has_text="إغلاق").click(); pg.wait_for_timeout(200)
        pg.locator(".sc-gp").click(); pg.wait_for_timeout(500)
        pg.locator(".pm-m").select_option("mods"); pg.locator(".pm-v").select_option("mods"); pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(500)
        ck("حفظ الصلاحيات التقييدية", st["perms"] == [{"media": "mods", "voice": "mods", "invite": "mods"}], st["perms"])
        ck("بلا تمرير أفقي", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")); c.close()
        # ── عضو عادي: لا صلاحيات؛ رابط دعوة فقط إن سمح المشرف
        c, st = mk(role="member"); st["prefs"]["invite"] = "all"; pg = hub(c)
        pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
        pg.locator("button", has_text="المجموعة").first.click(); pg.wait_for_timeout(900)
        ck("العضو لا يرى «صلاحيات» ويرى «رابط دعوة» إن سُمح", pg.locator(".sc-gp").count() == 0 and pg.locator(".sc-gi").count() == 1); c.close()
        c, st = mk(role="member"); pg = hub(c)
        pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
        pg.locator("button", has_text="المجموعة").first.click(); pg.wait_for_timeout(900)
        ck("العضو بلا إذن دعوة: لا زر", pg.locator(".sc-gi").count() == 0 and pg.locator(".sc-gp").count() == 0)
        # ── كتم بمدة
        pg.locator("button", has_text="→").first.click(); pg.wait_for_timeout(700)
        pg.locator(".sc-mute").click(); pg.wait_for_timeout(300)
        ck("نافذة الكتم: خمس مدد", pg.locator(".sc-rm .btn").count() == 6)
        pg.locator(".sc-rm .btn", has_text="8 ساعات").click(); pg.wait_for_timeout(500)
        ck("الكتم بمدة يُرسل hours=8 ويغيّر الزر", st["mute"] == [{"hours": 8}] and pg.locator(".sc-mute").inner_text() == "إلغاء الكتم")
        pg.locator(".sc-mute").click(); pg.wait_for_timeout(300); pg.locator(".sc-rm .btn.pri").click(); pg.wait_for_timeout(500)
        ck("إلغاء الكتم hours=-1", st["mute"][-1] == {"hours": -1} and pg.locator(".sc-mute").inner_text() == "كتم"); c.close()
        # ── إعدادات الإشعارات
        c, st = mk(); pg = hub(c)
        pg.locator(".sc-kebab").click(); pg.locator(".sc-mi[data-t=notif]").click(); pg.wait_for_timeout(600)
        ck("أربعة أنواع إشعارات مفعّلة افتراضياً", pg.locator(".sc-inv input[type=checkbox]").count() == 4 and all(pg.locator(".sc-inv input[type=checkbox]").nth(i).is_checked() for i in range(4)))
        pg.locator(".sc-inv input[data-k=dm]").uncheck(); pg.locator(".sc-inv .btn.pri").click(); pg.wait_for_timeout(500)
        ck("حفظ إيقاف إشعارات الخاص", st["notif"] == [{"dm": 0, "group": 1, "teacher": 1, "req": 1}], st["notif"]); c.close()
        # ── بحث شامل
        c, st = mk(); pg = hub(c)
        pg.fill(".sc-hsearch input", "ا"); pg.wait_for_timeout(700)
        ck("حرف واحد: لا طلب بحث شامل", not st["gs"])
        pg.fill(".sc-hsearch input", "اختبار"); pg.wait_for_timeout(1200)
        ck("البحث الشامل يعرض نتيجة رسالة باسم المحادثة والمرسل", pg.locator(".sc-hit").count() == 1 and "موعد الاختبار" in pg.locator(".sc-hit").inner_text() and "علي أحمد" in pg.locator(".sc-hit").inner_text(), st["gs"])
        ck("بلا تمرير أفقي في نتائج البحث", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        c.close(); b.close()
    ck("لا أخطاء JS", not [e for e in errs if "ViewTransition" not in e], errs[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
