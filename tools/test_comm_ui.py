"""v10.6: منتقي الإضافة المصنّف بالجنس، خلفية المجموعة والوصف، الشاشة الكاملة، قيود التسجيل الصوتي، زر المعيد — بخادم وهمي.
لا يختبر منطق الخادم/القاعدة (غير متوفرين هنا)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S
import test_assistant_ui as A
import test_social_ui as T
import test_social_gender_ui as G
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/comm-shots"; os.makedirs(OUT, exist_ok=True)
LOG = []; BG = {"v": "mint"}
CAND = [{"id": 5, "name": "منى", "username": "mona", "avatar": False, "v": 0, "g": "f", "member": False, "banned": False},
        {"id": 6, "name": "هدى", "username": "huda", "avatar": False, "v": 0, "g": "f", "member": True, "banned": False},
        {"id": 7, "name": "خالد", "username": "kh", "avatar": False, "v": 0, "g": "m", "member": False, "banned": False},
        {"id": 8, "name": "سعيد", "username": "sa", "avatar": False, "v": 0, "g": "x", "member": False, "banned": False}]


def mount2(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path; who = getattr(ctx, "_as", "student")
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if re.match(r"/api/social/groups/9$", p) and r.method == "GET":
            return j({"id": 9, "gender": "f", "title": "فريق البنات", "descr": "وصف المجموعة هنا", "bg": BG["v"], "privacy": "public", "send_perm": "all", "allow_links": True, "role": "owner", "muted": False,
                      "members": [{"id": 1, "name": "أنا", "username": "sara", "avatar": False, "v": 0, "role": "owner"}], "pending": [], "pinned": None, "max_members": 40})
        if re.match(r"/api/social/chats/9/messages$", p) and r.method == "GET":
            return j({"items": [], "more": False, "peer_read": 0, "role": "owner", "chat": {"id": 9, "kind": "group", "status": "", "disabled": False, "title": "فريق البنات", "gender": "f", "descr": "وصف المجموعة هنا", "bg": BG["v"]}})
        if re.match(r"/api/social/groups/9/candidates$", p):
            q = parse_qs(urlparse(r.url).query).get("q", [""])[0]; LOG.append(("cand", q))
            return j({"items": [c for c in CAND if q in c["name"]], "gender": "f"})
        if re.match(r"/api/social/groups/9/members/many$", p):
            LOG.append(("many", json.loads(r.post_data))); return j({"ok": True, "added": len(json.loads(r.post_data)["user_ids"]), "skipped": {"عضو بالفعل": 1}})
        if re.match(r"/api/social/groups/9/style$", p):
            b = json.loads(r.post_data); BG["v"] = b["bg"]; LOG.append(("style", b)); return j({"ok": True, "bg": b["bg"]})
        return route.fallback()
    ctx.route("**/api/social/groups/9**", h); ctx.route("**/api/social/chats/9/messages", h)


import datetime as _dt
def _iso(d): return (_dt.datetime.utcnow() - _dt.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
HUB = [{"id": 21, "kind": "dm", "title": "منى", "unread": 2, "muted": False, "role": "member", "status": "", "last": {"body": "أهلاً", "at": _iso(0), "mine": False}, "at": _iso(0), "peer": {"id": 5, "name": "منى", "username": "mona", "avatar": False, "v": 0}},
       {"id": 22, "kind": "dm", "title": "هدى", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "قديمة", "at": _iso(20), "mine": False}, "at": _iso(20), "peer": {"id": 6, "name": "هدى", "username": "huda", "avatar": False, "v": 0}},
       {"id": 9, "kind": "group", "title": "فريق البنات", "unread": 1, "muted": False, "role": "owner", "status": "", "last": {"body": "x", "at": _iso(1), "mine": False}, "at": _iso(1), "gender": "f"},
       {"id": 31, "kind": "community", "title": "المجتمع", "unread": 0, "muted": False, "role": "member", "status": "", "last": None, "at": _iso(10)},
       {"id": 41, "kind": "teacher", "title": "المعيد", "unread": 0, "muted": False, "role": "member", "status": "answered", "last": None, "at": _iso(2)}]


def mount3(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b): route.fulfill(status=200, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/social/chats": return j({"items": HUB})
        if p == "/api/social/mentions": LOG.append(("mentions",)); return j({"items": [{"id": 5, "chat_id": 9, "kind": "group", "title": "فريق البنات", "name": "منى", "body": "@sara تعالي", "at": _iso(0)}]})
        if p == "/api/social/saved": LOG.append(("savedlist",)); return j({"items": [{"id": 6, "chat_id": 21, "kind": "dm", "title": "محادثة خاصة", "name": "منى", "body": "رقم القاعة 12", "at": _iso(0)}]})
        if re.match(r"/api/social/saved/\d+$", p): LOG.append(("save", p)); return j({"ok": True, "saved": True})
        return route.fallback()
    ctx.route("**/api/social/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", permissions=["microphone"], **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            G.ST.update(g="f", sep=False, theme=True); BG["v"] = "mint"
            A.mock(c, True); T.reset(); T.extra(c); G.mount(c); mount2(c)
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            pg.evaluate("window.TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(700); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300)
            bx = pg.locator(".sc-d").bounding_box()
            check(f"المحادثة تملأ الشاشة ({w})", abs(bx["width"] - w) <= 1 and abs(bx["height"] - h) <= 1, bx)
            pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
            check(f"خلفية المجموعة مطبقة ({w})", pg.evaluate("document.querySelector('.sc-msgs').getAttribute('data-bg')") == "mint")
            check(f"وصف المجموعة ظاهر في الرأس ({w})", "وصف المجموعة هنا" in pg.locator(".sc-sub").inner_text())
            nb = pg.evaluate("(()=>{const r=document.querySelector('.sc-comp').getBoundingClientRect();return [r.left,r.right,innerWidth]})()")
            check(f"الكتابة داخل الشاشة بلا تمرير أفقي ({w})", nb[0] >= 0 and nb[1] <= nb[2] + 1 and pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), nb)
            if w == 1366:
                mw = pg.evaluate("document.querySelector('.sc-msgs').getBoundingClientRect().width")
                check("على الشاشة العريضة المحتوى في عمود وسطي", pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.sc-comp')).paddingInlineStart)") > 100, mw)
                wl = pg.evaluate("getComputedStyle(document.querySelector('.sc-msgs')).backgroundColor")
                check("الخلفية المختارة (نعناع) تغلب لون البنات", wl == "rgb(232, 246, 239)", wl)
                pg.screenshot(path=f"{OUT}/chat-1366.png")
            # الإعدادات: تغيير الخلفية
            pg.locator(".sc-act >> text=المجموعة").click(); pg.wait_for_timeout(700)
            pg.locator("text=إعدادات").first.click(); pg.wait_for_timeout(500)
            LOG.clear(); pg.locator(".sc-bgs", has_text="ليلي").click(); pg.wait_for_timeout(500)
            check(f"حفظ الخلفية يرسل الاسم ({w})", ("style", {"bg": "night"}) in LOG, LOG)
            check(f"زر الخلفية المختار aria-pressed ({w})", pg.locator(".sc-bgs[aria-pressed=true]").inner_text() == "ليلي")
            pg.locator(".sc-form >> text=إلغاء").click(); pg.wait_for_timeout(800)
            pg.locator(".sc-act >> text=المجموعة").click(); pg.wait_for_timeout(700)
            pg.locator("button", has_text="إضافة صديق للمجموعة").click(); pg.wait_for_timeout(700)
            heads = pg.eval_on_selector_all(".sc-pg > summary", "s=>s.map(x=>x.textContent.trim())")
            check(f"المنتقي مصنّف بالجنس ({w})", len(heads) == 3 and "البنات (2)" in heads[0] and "الشباب (1)" in heads[1], heads)
            check(f"العضو الحالي معلّم «✓ أُضيف» ومعطّل ({w})", pg.locator(".sc-pk.is-in .sc-in").inner_text() == "✓ أُضيف" and pg.locator(".sc-pk.is-in input").is_disabled())
            pg.locator(".sc-pk", has_text="منى").locator("input").check(); pg.locator(".sc-pk", has_text="خالد").locator("input").check()
            check(f"عدّاد المحدد ({w})", "(2)" in pg.locator(".sc-pickgo").inner_text())
            check(f"أهداف اللمس ≥ 44 ({w})", pg.locator(".sc-pk").first.bounding_box()["height"] >= 44 and pg.locator(".sc-pickgo").bounding_box()["height"] >= 44, [pg.locator(".sc-pk").first.bounding_box(), pg.locator(".sc-pickgo").bounding_box()])
            pg.fill(".sc-search input", "منى"); pg.wait_for_timeout(700)
            check(f"البحث يمرّر q ({w})", ("cand", "منى") in LOG)
            pg.fill(".sc-search input", ""); pg.wait_for_timeout(700)
            pg.locator(".sc-pk", has_text="منى").locator("input").check(); pg.locator(".sc-pk", has_text="سعيد").locator("input").check()
            LOG.clear(); pg.locator(".sc-pickgo").click(); pg.wait_for_timeout(800)
            mm = [x[1] for x in LOG if x[0] == "many"]
            check(f"الإضافة المتعددة ترسل المحدد ({w})", mm and sorted(mm[0]["user_ids"]) == [5, 7, 8], mm)
            if w == 390: pg.screenshot(path=f"{OUT}/picker-390.png")
            pg.close(); c.close()
        # مركز التواصل
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            G.ST.update(g="f", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); mount2(c); mount3(c)
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            check(f"زر الطائرة الورقية بجانب الملف الشخصي ({w})", pg.locator("#tb-sc").count() == 1 and pg.evaluate("document.querySelector('#tb-sc').nextElementSibling.classList.contains('tb-user')"))
            check(f"زر التواصل القديم في القائمة باقٍ ({w})", pg.locator("#tb-menu [data-sc]").count() == 1)
            bb = pg.locator("#tb-sc").bounding_box(); check(f"هدف لمس الطائرة ≥ 44 ({w})", bb["width"] >= 43.5 and bb["height"] >= 43.5, bb)
            pg.locator("#tb-sc").click(); pg.wait_for_timeout(900)
            secs = pg.eval_on_selector_all(".sc-sec", "e=>e.map(x=>x.textContent.replace(/\\d+$/,'').trim())")
            check(f"أربعة أقسام ({w})", secs == ["الخاص", "المجموعات", "المجتمعات", "المحادثة العامة"], secs)
            fl = pg.eval_on_selector_all(".sc-fil .sc-chip", "e=>e.map(x=>x.textContent.trim())")
            fl = [re.sub(r"\s*\d+$", "", x) for x in fl]; check(f"تسعة مرشّحات (مع المؤرشفة) ({w})", fl == ["الكل", "غير المقروء", "المقروء", "الجديدة", "القديمة", "الأصدقاء", "المنشن", "المحفوظات", "المؤرشفة"], fl)
            def names(): return pg.eval_on_selector_all(".sc-hl .sc-row .pf-rt b", "e=>e.map(x=>x.textContent.trim())")
            check(f"الخاص/الكل: محادثتان ({w})", names() == ["منى", "هدى"], names())
            pg.locator(".sc-fil .sc-chip", has_text="غير المقروء").click(); pg.wait_for_timeout(500); check(f"غير المقروء ({w})", names() == ["منى"], names())
            pg.locator(".sc-fil .sc-chip").filter(has_text=re.compile(r"^المقروء$")).click(); pg.wait_for_timeout(500)
            check(f"المقروء ({w})", names() == ["هدى"], names())
            pg.locator(".sc-fil .sc-chip", has_text="القديمة").click(); pg.wait_for_timeout(500); check(f"القديمة ({w})", names() == ["هدى"], names())
            pg.locator(".sc-fil .sc-chip", has_text="الجديدة").click(); pg.wait_for_timeout(500); check(f"الجديدة ({w})", names() == ["منى"], names())
            pg.locator(".sc-fil .sc-chip", has_text="الأصدقاء").click(); pg.wait_for_timeout(500); check(f"الأصدقاء في الخاص ({w})", len(names()) == 2, names())
            pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(500)
            check(f"الأصدقاء في المجموعات: توضيح لا بيانات ({w})", pg.locator(".sc-hl .sc-bio").count() == 1 and not names())
            pg.locator(".sc-fil .sc-chip", has_text="المنشن").click(); pg.wait_for_timeout(600)
            check(f"المنشن يجلب من الخادم ويعرض في المجموعات ({w})", ("mentions",) in LOG and "@sara تعالي" in pg.locator(".sc-hit").inner_text())
            pg.locator(".sc-sec", has_text="الخاص").click(); pg.wait_for_timeout(500)
            check(f"المنشن في قسم آخر فارغ برسالة ({w})", pg.locator(".sc-hit").count() == 0 and pg.locator(".sc-empty").count() == 1)
            pg.locator(".sc-fil .sc-chip", has_text="المحفوظات").click(); pg.wait_for_timeout(600)
            check(f"المحفوظات في الخاص ({w})", "رقم القاعة 12" in pg.locator(".sc-hit").inner_text())
            pg.locator(".sc-sec", has_text="المحادثة العامة").click(); pg.locator(".sc-fil .sc-chip", has_text="الكل").click(); pg.wait_for_timeout(600)
            check(f"المحادثة العامة تعرض محادثة المعيد ({w})", names() == ["المعيد"], names())
            pg.locator(".sc-sec", has_text="المجتمعات").click(); pg.wait_for_timeout(500); check(f"المجتمعات ({w})", names() == ["المجتمع"], names())
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            if w == 390: pg.screenshot(path=f"{OUT}/hub-390.png")
            # زر الحفظ داخل المحادثة
            pg.locator(".sc-row").first.click(); pg.wait_for_timeout(800); pg.close(); c.close()
        # تسجيل الصوت: القيود
        c = b.new_context(locale="ar-SA", permissions=["microphone"], viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True); c._as = "student"
        c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
        G.ST.update(g="f", sep=False, theme=True); A.mock(c, True); T.reset(); T.extra(c); G.mount(c); mount2(c)
        pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
        pg.evaluate("window.__c=null;const o=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=(c)=>{window.__c=c;return o({audio:true})}")
        pg.evaluate("window.TTA_SOCIAL.open('chats')"); pg.wait_for_timeout(600); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(800)
        pg.locator(".sc-tool").nth(1).click(); pg.wait_for_timeout(800)
        cs = pg.evaluate("window.__c")
        check("التسجيل يطلب إلغاء الصدى وخفض الضجيج والتحكم بالكسب", cs and cs["audio"]["echoCancellation"] and cs["audio"]["noiseSuppression"] and cs["audio"]["autoGainControl"] and cs["audio"]["channelCount"] == 1, cs)
        pg.close(); c.close()
        # المعيد: زر الفتح بشاشة كاملة
        c = b.new_context(locale="ar-SA", viewport={"width": 1280, "height": 800}); c._as = "staff"
        pg = c.new_page(); src = open(os.path.join(os.path.dirname(__file__), "..", "static", "js", "admin_soc.js"), encoding="utf-8").read()
        check("تبويب المعيد فيه زر الفتح بشاشة كاملة للرد بالصوت والصورة", "socfull" in src and "TTA_SOCIAL.open('chats', String(id))" in src)
        pg.close(); c.close(); b.close()
    srv.shutdown()
    print(f"\nالنتيجة: {sum(res)}/{len(res)} • أخطاء صفحة: {len(errs)} {errs[:3]}")
    sys.exit(0 if all(res) and not errs else 1)


if __name__ == "__main__":
    run()
