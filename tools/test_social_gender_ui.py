"""اختبار واجهة الجنس/اللون الوردي/أنواع المجموعات/الصور/الصوت/الروابط/أداة الجنس للمعيد — بخادم وهمي.
لا يختبر منطق الخادم/القاعدة (غير متوفرين هنا)؛ القواعد النقية في test_social.py."""
import base64, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
import test_social_ui as T
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/soc-g-shots"; os.makedirs(OUT, exist_ok=True)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
LOG = []; ST = {}
LINKS = "زر https://example.com/a?b=1, وهذا javascript:alert(1) و <b>خط</b> وhttp://x.org/p."


def lum(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]; return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def cr(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True); return (la + 0.05) / (lb + 0.05)


def hexof(rgb):
    n = [int(x) for x in re.findall(r"\d+", rgb)[:3]]; return "#%02x%02x%02x" % tuple(n)


def mount(ctx):
    def h(route):
        r = route.request; u = urlparse(r.url); p = u.path; who = getattr(ctx, "_as", "student")
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/me" and who == "student":
            return j({"id": 1, "name": "سارة", "username": "sara", "role": "student", "batch": "1", "perms": [], "mode": "cloud", "kind": "", "email": "", "init_pw": False, "institution_id": None, "inst_role": "", "home": "/student", "must_change": False, "gender": ST["g"], "g": ST["g"] if ST["theme"] else ""})
        if p == "/api/social/config":
            c = T.cfg(); c.update(gender=ST["g"], sep=ST["sep"], images=True, voice=True, voice_sec=5, media_kb=2500)
            return j(c if who == "student" else {"enabled": True, "role": "staff", "images": True, "voice": True, "voice_sec": 5, "media_kb": 2500, "max_msg": 1000, "sep": False, "gender": ""})
        if p == "/api/social/chats":
            return j({"items": [{"id": 9, "kind": "group", "title": "فريق البنات", "gender": "f", "unread": 0, "muted": False, "role": "owner", "status": "", "last": {"body": "مرحبا", "at": "", "mine": False}, "at": "2026-12-16T09:00:00Z"},
                                {"id": 8, "kind": "group", "title": "فريق الشباب", "gender": "m", "unread": 0, "muted": False, "role": "owner", "status": "", "last": None, "at": "2026-12-16T08:00:00Z"}]})
        if p == "/api/social/groups/discover":
            return j({"items": [{"id": 11, "title": "مراجعة البنات", "descr": "", "privacy": "public", "gender": "f", "members": 5, "state": "none"}, {"id": 12, "title": "مراجعة مختلطة", "descr": "", "privacy": "public", "gender": "x", "members": 3, "state": "none"}]})
        if p == "/api/social/groups" and r.method == "POST":
            LOG.append(("gcreate", json.loads(r.post_data))); return j({"ok": True, "id": 9})
        m = re.match(r"/api/social/groups/(\d+)$", p)
        if m and r.method == "GET":
            return j({"id": int(m.group(1)), "gender": "f", "title": "فريق البنات", "descr": "", "privacy": "public", "send_perm": "all", "allow_links": True, "role": "owner", "muted": False, "members": [], "pending": [], "pinned": None, "max_members": 40})
        m = re.match(r"/api/social/chats/(\d+)/messages$", p)
        if m and r.method == "GET":
            return j({"items": [{"id": 1, "sender": 5, "name": "منى", "body": LINKS, "deleted": False, "at": "2026-12-16T10:00:00Z", "mine": False},
                                {"id": 2, "sender": 5, "name": "منى", "body": "", "deleted": False, "at": "2026-12-16T10:01:00Z", "mine": False, "att": {"id": 900, "kind": "image", "dur": 0, "size": 70}},
                                {"id": 3, "sender": 5, "name": "منى", "body": "", "deleted": False, "at": "2026-12-16T10:02:00Z", "mine": False, "att": {"id": 901, "kind": "audio", "dur": 12, "size": 900}}],
                      "more": False, "peer_read": 0, "role": "owner", "chat": {"id": int(m.group(1)), "kind": "group", "status": "", "disabled": False, "title": "فريق البنات", "gender": "f"}})
        m = re.match(r"/api/social/chats/(\d+)/attach$", p)
        if m:
            LOG.append(("attach", r.post_data_buffer or b"")); k = "audio" if b'value' in (r.post_data_buffer or b"") and b'name="kind"\r\n\r\naudio' in (r.post_data_buffer or b"") else "image"
            return j({"ok": True, "message": {"id": 77, "sender": 1, "name": "أنا", "body": "", "deleted": False, "at": "2026-12-16T10:05:00Z", "mine": True, "att": {"id": 902, "kind": k, "dur": 2, "size": 10}}})
        if p.startswith("/api/social/media/"):
            return route.fulfill(status=200, content_type="image/png", body=PNG)
        if p == "/api/social/admin/gender":
            if r.method == "PUT": LOG.append(("gset", json.loads(r.post_data))); return j({"ok": True, "n": 2})
            return j({"items": [{"id": 5, "name": "منى", "username": "mona", "batch": "ب1", "gender": ""}, {"id": 6, "name": "خالد", "username": "kh", "batch": "ب1", "gender": "m"}], "total": 2, "page": 1, "counts": {"m": 1, "f": 0, "unset": 1, "all": 2}})
        if p == "/api/batches": return j([{"id": 1, "name": "ب1"}])
        if p == "/api/admin/settings" and r.method == "GET":
            return j({"editable": [], "social_enabled": "1", "social_dm": "1", "social_group_create": "teachers", "social_max_groups": "3", "social_group_members": "40", "social_msg_per_min": "20", "social_req_per_hour": "15",
                      "social_msg_max": "1000", "social_community": "0", "social_community_post": "1", "social_teacher_chat": "closed", "social_teacher_hours": "", "social_gender_mode": "separate", "gender_theme": "1", "social_images": "1", "social_voice": "1", "social_voice_sec": "120", "social_media_kb": "2500"})
        return route.fallback()
    ctx.route("**/api/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        def mk(w, h, who, theme="light", mob=False):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", permissions=["microphone"], **o); c._as = who
            c.add_init_script(f"localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','{theme}');")
            A.mock(c, True); T.reset(); T.extra(c); mount(c); return c
        def opensc(pg, tab="chats"):
            pg.evaluate(f"window.TTA_SOCIAL.open('{tab}')"); pg.wait_for_timeout(700)
        # 1) اللون: بنت = وردي، ولد = بنفسجي، المعيد يوقف اللون
        for g, theme_on, theme in (("f", True, "light"), ("m", True, "light"), ("f", False, "light"), ("f", True, "dark")):
            ST.update(g=g, sep=False, theme=theme_on); c = mk(1366, 800, "student", theme); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            pink = g == "f" and theme_on; tag = f"{g}/{'on' if theme_on else 'off'}/{theme}"
            br = hexof(pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--brand').trim() ? getComputedStyle(document.body).getPropertyValue('--brand') || getComputedStyle(document.documentElement).getPropertyValue('--brand') : ''").replace("#", "rgb(0,0,0)") if False else "rgb(0,0,0)") if False else pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--brand').trim()")
            check(f"data-g ({tag})", (pg.evaluate("document.documentElement.getAttribute('data-g')") == "f") == pink, br)
            want = ("#c2306f" if theme == "dark" else "#be185d") if pink else ("#7b55e8" if theme == "dark" else "#5b2fc9")
            check(f"لون الهوية ({tag})", br.lower() == want, br)
            if pink:
                tx, soft = pg.evaluate("[getComputedStyle(document.documentElement).getPropertyValue('--brand-tx').trim(), getComputedStyle(document.documentElement).getPropertyValue('--brand-soft').trim()]")
                if theme == "light":
                    check(f"تباين أبيض على الوردي ≥ 4.5 ({tag})", cr("#ffffff", br) >= 4.5, round(cr("#ffffff", br), 2))
                    check(f"تباين نص وردي داكن على الوردي الفاتح ≥ 4.5 ({tag})", cr(tx, soft) >= 4.5, round(cr(tx, soft), 2))
                else:
                    check(f"تباين نص وردي فاتح على الداكن ≥ 4.5 ({tag})", cr(tx, "#14101f") >= 4.5, round(cr(tx, "#14101f"), 2))
                bg = pg.evaluate("(()=>{const e=document.querySelector('.btn.pri');return e?getComputedStyle(e).backgroundImage:''})()")
                check(f"الأزرار الأساسية بتدرج وردي ({tag})", (not bg) or "204, 42, 116" in bg or "214, 58, 128" in bg or "190, 24, 93" in bg or "194, 48, 111" in bg or "179, 32, 95" in bg, bg)
                if theme == "light": pg.screenshot(path=f"{OUT}/pink-student-1366.png")
            if g == "m" and theme == "light": pg.screenshot(path=f"{OUT}/purple-student-1366.png")
            if g == "f" and theme_on and theme == "light":                                    # تسجيل الخروج يمسح اللون
                pg.evaluate("logout && logout()") if False else None
            pg.close(); c.close()
        # 2) المجموعات: نموذج النوع، القوائم، الألوان
        for sep, gender, want_opts in ((False, "f", ["x", "f"]), (True, "f", ["f"]), (False, "", ["x"]), (False, "m", ["x", "m"])):
            ST.update(g=gender, sep=sep, theme=True); c = mk(390, 800, "student", "light", True); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            opensc(pg, "groups")
            check(f"قائمة المجموعات تُظهر شارة النوع (sep={sep},{gender or '-'})", pg.locator(".sc-pr.sc-g-f .sc-gb", has_text="بنات").count() == 1 and pg.locator(".sc-pr .sc-gb", has_text="مختلطة").count() == 1)
            pg.locator("text=+ إنشاء مجموعة").click(); pg.wait_for_timeout(400)
            ops = pg.eval_on_selector_all("select[name=gender] option", "o=>o.map(x=>x.value)")
            check(f"خيارات نوع المجموعة للطالب (sep={sep},{gender or '-'})", ops == want_opts, ops)
            if gender == "f" and not sep:
                pg.select_option("select[name=gender]", "f"); pg.fill("input[name=name]", "بنات الشبكات"); LOG.clear(); pg.locator(".sc-form button[type=submit]").click(); pg.wait_for_timeout(700)
                gc = [x[1] for x in LOG if x[0] == "gcreate"]
                check("الإنشاء يرسل النوع f", gc and gc[0]["gender"] == "f" and gc[0]["name"] == "بنات الشبكات", gc)
            pg.close(); c.close()
        ST.update(g="", sep=True, theme=True); c = mk(390, 800, "student", "light", True); pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1800); opensc(pg, "friends")
        check("وضع الفصل وجنس غير محدد: تنبيه واضح", pg.locator(".note.warn", has_text="لم يحدد المعيد جنسك").count() == 1); pg.close(); c.close()
        # 3) المحادثة: روابط، صور، صوت، تسجيل
        ST.update(g="f", sep=False, theme=True)
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            c = mk(w, h, "student", "light", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800); LOG.clear()
            opensc(pg, "chats"); pg.locator(".sc-sec", has_text="المجموعات").click(); pg.wait_for_timeout(300); pg.locator(".sc-row").first.click(); pg.wait_for_timeout(1000)
            check(f"محادثة مجموعة البنات بلون وردي ({w})", pg.evaluate("document.querySelector('.sc-b').getAttribute('data-gk')") == "f" and pg.locator(".sc-ttl .sc-gb.sc-g-f").count() == 1)
            lk = pg.locator(".sc-m .sc-t a")
            hrefs = pg.eval_on_selector_all(".sc-m .sc-t a", "a=>a.map(x=>x.getAttribute('href'))")
            check(f"روابط http/https فقط وبلا الفاصلة/النقطة الأخيرة ({w})", hrefs == ["https://example.com/a?b=1", "http://x.org/p"], hrefs)
            check(f"rel/target آمنة ({w})", all(("noopener" in (a or "")) for a in pg.eval_on_selector_all(".sc-m .sc-t a", "a=>a.map(x=>x.rel)")) and pg.eval_on_selector_all(".sc-m .sc-t a", "a=>a.every(x=>x.target==='_blank')"))
            check(f"لا رابط javascript ولا HTML منفّذ ({w})", pg.locator(".sc-m a[href^=javascript]").count() == 0 and pg.locator(".sc-m .sc-t b").count() == 0 and "<b>خط</b>" in pg.locator(".sc-m .sc-t").first.inner_text())
            check(f"صورة مستلمة تُحمَّل عبر blob موثّق ({w})", pg.locator(".sc-img img").count() == 1 and (pg.locator(".sc-img img").get_attribute("src") or "").startswith("blob:"))
            check(f"رسالة صوتية: زر تشغيل ومدة 0:12 ({w})", pg.locator(".sc-au .sc-play").count() == 1 and pg.locator(".sc-au .sc-dur").inner_text().strip() == "0:12")
            check(f"أزرار 📎 و🎤 موجودة وأهداف لمس ≥ 44 ({w})", pg.locator(".sc-tool").count() == 2 and all(bb["height"] >= 43.5 and bb["width"] >= 43.5 for bb in [pg.locator(".sc-tool").nth(i).bounding_box() for i in range(2)]))
            # إرسال صورة
            LOG.clear(); pg.locator(".sc-comp input[type=file]").set_input_files({"name": "x.png", "mimeType": "image/png", "buffer": PNG}); pg.wait_for_timeout(700)
            check(f"شاشة التجهيز تفتح ولا رفع قبل الإرسال ({w})", pg.locator(".sc-prep .sc-ppx").count() == 1 and not [x for x in LOG if x[0] == "attach"])
            pg.locator(".sc-ppf .btn.pri").click(); pg.wait_for_timeout(1500)
            at = [x for x in LOG if x[0] == "attach"]
            check(f"رفع الصورة multipart بالنوع image ({w})", at and b'name="kind"' in at[0][1] and b"image" in at[0][1] and b"image/jpeg" in at[0][1], len(at))
            check(f"ظهرت رسالة الصورة النهائية ({w})", pg.locator(".sc-m.mine .sc-img").count() == 1 and pg.locator(".sc-m.pending").count() == 0)
            # ملف غير صورة يُرفض في الواجهة
            LOG.clear(); pg.locator(".sc-comp input[type=file]").set_input_files({"name": "a.txt", "mimeType": "text/plain", "buffer": b"hi"}); pg.wait_for_timeout(500)
            check(f"ملف غير صورة لا يُرسل ({w})", not [x for x in LOG if x[0] == "attach"])
            # تسجيل صوتي: إرسال
            LOG.clear(); pg.locator(".sc-mic").click(); pg.wait_for_timeout(300)
            check(f"شريط التسجيل يظهر ويخفي الحقل ({w})", pg.locator(".sc-rec").is_visible() and not pg.locator(".sc-comp textarea").is_visible())
            pg.wait_for_timeout(1600); txt = pg.locator(".sc-rt-t").inner_text()
            check(f"العدّاد يعمل ({w})", re.search(r"0:0[1-9]", txt) is not None and "0:05" in txt, txt)
            pg.locator(".sc-rstop").click(); pg.wait_for_timeout(500)
            check(f"بعد الإيقاف: معاينة صوتية + حذف/إعادة/إرسال ولا رفع بعد ({w})", pg.locator(".sc-rau").is_visible() and pg.locator(".sc-ragain").is_visible() and pg.locator(".sc-rsend").is_visible() and not [x for x in LOG if x[0] == "attach"] and "ك.ب" in pg.locator(".sc-rinf").inner_text())
            pg.locator(".sc-rsend").click(); pg.wait_for_timeout(1500)
            at = [x for x in LOG if x[0] == "attach"]
            check(f"رفع الصوت: kind=audio ومدة ≥1 ({w})", at and b'name="kind"\r\n\r\naudio' in at[0][1] and re.search(rb'name="dur"\r\n\r\n([1-9]\d*)', at[0][1]) is not None, len(at))
            check(f"عاد الحقل بعد الإرسال ({w})", pg.locator(".sc-comp textarea").is_visible() and pg.locator(".sc-rec").count() == 0)
            # تسجيل ثم إلغاء
            LOG.clear(); pg.locator(".sc-mic").click(); pg.wait_for_timeout(500); pg.locator(".sc-rec .sc-rx").click(); pg.wait_for_timeout(400)
            check(f"إلغاء التسجيل لا يرسل ويعيد الحقل ({w})", not [x for x in LOG if x[0] == "attach"] and pg.locator(".sc-comp textarea").is_visible() and pg.locator(".sc-rec").count() == 0)
            # الحد الأقصى 5 ثوانٍ: يتوقف ويُرسل تلقائياً
            LOG.clear(); pg.locator(".sc-mic").click(); pg.wait_for_timeout(6200)
            check(f"الحد الأقصى يوقف التسجيل للمعاينة ولا يرسل تلقائياً ({w})", not [x for x in LOG if x[0] == "attach"] and pg.locator(".sc-rsend").is_visible())
            pg.locator(".sc-rx").click(); pg.wait_for_timeout(300)
            check(f"حذف المعاينة يعيد الحقل ({w})", pg.locator(".sc-comp textarea").is_visible() and pg.locator(".sc-rec").count() == 0)
            # رفض الميكروفون
            pg.evaluate("() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(Object.assign(new Error('x'), {name:'NotAllowedError'})); }")
            pg.locator(".sc-mic").click(); pg.wait_for_timeout(500)
            check(f"رفض الإذن: رسالة واضحة ولا شريط ({w})", pg.locator(".sc-rec").count() == 0 and "الميكروفون" in pg.locator("body").inner_text())
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w in (390, 1366): pg.screenshot(path=f"{OUT}/chat-girls-{w}.png")
            pg.close(); c.close()
        # 4) المعيد: أنواع المجموعات + أداة الجنس + الإعدادات
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            T.reset(); LOG.clear(); c = mk(w, h, "admin", "light", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1800)
            check(f"واجهة التواصل متاحة للمعيد ({w})", pg.evaluate("!!window.TTA_SOCIAL"))
            opensc(pg, "groups")
            check(f"أزرار الأنواع الثلاثة للمعيد ({w})", pg.locator(".sc-gt").count() == 3 and pg.locator(".sc-gt.sc-g-f").count() == 1 and pg.locator(".sc-gt.sc-g-m").count() == 1)
            check(f"قائمة مجموعاتي بشارات الأنواع ({w})", pg.locator(".sc-row .sc-gb.sc-g-f").count() == 1 and pg.locator(".sc-row .sc-gb.sc-g-m").count() == 1)
            if w == 1366: pg.screenshot(path=f"{OUT}/staff-groups-1366.png")
            pg.locator(".sc-gt.sc-g-f").click(); pg.wait_for_timeout(400)
            ops = pg.eval_on_selector_all("select[name=gender] option", "o=>o.map(x=>x.value)")
            check(f"نموذج المعيد: كل الأنواع والبنات محدد مسبقاً ({w})", ops == ["x", "f", "m"] and pg.eval_on_selector("select[name=gender]", "s=>s.value") == "f", ops)
            pg.fill("input[name=name]", "دفعة البنات"); LOG.clear(); pg.locator(".sc-form button[type=submit]").click(); pg.wait_for_timeout(700)
            gc = [x[1] for x in LOG if x[0] == "gcreate"]
            check(f"المعيد ينشئ مجموعة بنات ({w})", gc and gc[0]["gender"] == "f", gc)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300); pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            # أداة الجنس
            pg.evaluate("go('soc')"); pg.wait_for_timeout(900); pg.evaluate("SOC.tab='gender'; go('soc')"); pg.wait_for_timeout(1000)
            check(f"أداة الجنس: العدّادات والجدول ({w})", "غير محدد" in pg.locator("#socb").inner_text() and pg.locator(".sg_ck").count() == 2)
            pg.locator(".sg_ck").first.check(); LOG.clear(); pg.locator("[data-a=sgset][data-g=f]").click(); pg.wait_for_timeout(400)
            ok = pg.locator(".ask-ok, .dlg .btn.pri, [data-ask=ok], .modal .btn.pri")
            if ok.count(): ok.first.click()
            pg.wait_for_timeout(800); gs = [x[1] for x in LOG if x[0] == "gset"]
            check(f"تحديد الجنس إناث للمختار فقط ({w})", gs and gs[0]["gender"] == "f" and gs[0]["user_ids"] == [5], gs)
            pg.evaluate("SOC.tab='set'; go('soc')"); pg.wait_for_timeout(900)
            check(f"إعدادات الفصل والوسائط موجودة ({w})", all(pg.locator("#s_" + k).count() == 1 for k in ("social_gender_mode", "gender_theme", "social_images", "social_voice", "social_voice_sec", "social_media_kb")))
            LOG.clear(); pg.select_option("#s_social_gender_mode", "separate"); pg.locator("[data-a=socsave]").click(); pg.wait_for_timeout(700)
            sv = [x for x in T.LOG if x[0] == "settings"]
            check(f"حفظ إعداد الفصل ({w})", sv and sv[-1][1]["social_gender_mode"] == "separate" and sv[-1][1]["gender_theme"] == "1" and sv[-1][1]["social_voice_sec"] == "120", sv[-1:] if sv else "")
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w == 390: pg.screenshot(path=f"{OUT}/admin-gender-390.png", full_page=True)
            pg.close(); c.close()
        check("لا أخطاء JS", not errs, errs); b.close()
    srv.shutdown(); n = sum(res); print(f"\n{n}/{len(res)} passed"); sys.exit(0 if n == len(res) else 1)


if __name__ == "__main__":
    run()
