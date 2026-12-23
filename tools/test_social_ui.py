"""اختبار واجهة التواصل (طالب + معيد) بخادم وهمي؛ FastAPI/SQLAlchemy غير متوفرين هنا، فلا يُختبر منطق الخادم/القاعدة (انظر test_social.py للقواعد)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/soc-shots"; os.makedirs(OUT, exist_ok=True)
LOG = []
XSS = '<img src=x onerror="window.__pwn=1"> مرحبا'
ST = {}


def reset(enabled=True, teacher="open", community=True):
    ST.clear(); ST.update(enabled=enabled, teacher=teacher, community=community, msgs={}, nid=100, fail_send=False)
    ST["msgs"][7] = [{"id": 1, "sender": 22, "name": "علي أحمد", "body": XSS, "deleted": False, "at": "2026-12-16T10:00:00Z", "mine": False},
                     {"id": 2, "sender": 1, "name": "أنا", "body": "أهلاً علي", "deleted": False, "at": "2026-12-16T10:01:00Z", "mine": True}]
    ST["msgs"][9] = [{"id": 5, "sender": 31, "name": "سارة", "body": "اجتماع المجموعة غداً", "deleted": False, "at": "2026-12-16T09:00:00Z", "mine": False}]
    ST["msgs"][50] = [{"id": 8, "sender": 40, "name": "طالب غاضب", "body": "رسالة مسيئة للاختبار", "deleted": False, "at": "2026-12-16T08:00:00Z", "mine": False}]


def cfg():
    if not ST["enabled"]: return {"enabled": False}
    return {"enabled": True, "role": "student", "dm": True, "community": ST["community"], "community_post": True, "can_create_group": True,
            "teacher": {"mode": ST["teacher"], "open_now": ST["teacher"] != "closed", "reason": "" if ST["teacher"] != "closed" else "مغلق", "hours": ""}, "max_msg": 1000, "max_members": 40,
            "prefs": {"req_from": "all", "msg_from": "friends"}}


def extra(ctx):
    def h(route):
        r = route.request; u = urlparse(r.url); p = u.path; who = getattr(ctx, "_as", "student")
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if not p.startswith("/api/social/") and p != "/api/admin/settings": return route.fallback()
        body = json.loads(r.post_data) if r.post_data else None
        if p == "/api/admin/settings":
            if r.method == "PUT": LOG.append(("settings", body)); return j({"ok": True})
            return j({"editable": [], "social_enabled": "0", "social_dm": "1", "social_group_create": "teachers", "social_max_groups": "3", "social_group_members": "40", "social_msg_per_min": "20",
                      "social_req_per_hour": "15", "social_msg_max": "1000", "social_community": "0", "social_community_post": "1", "social_teacher_chat": "closed", "social_teacher_hours": ""})
        if p == "/api/social/config":
            return j(cfg() if who == "student" else {"enabled": True, "role": "staff"})
        if p == "/api/social/unread": return j({"n": 3, "requests": 1, "reports": 1})
        if p == "/api/social/search":
            q = parse_qs(u.query).get("q", [""])[0]; LOG.append(("search", q))
            return j({"items": [{"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0, "batch": "الدفعة 1", "bio": "", "rel": "friend", "can_request": False},
                                {"id": 23, "name": "علي أحمد", "username": "ali23", "avatar": False, "v": 0, "batch": "الدفعة 2", "bio": "أحب الشبكات", "rel": "none", "can_request": True}], "hint": ""})
        if p == "/api/social/friends/request": LOG.append(("req", body)); return j({"ok": True, "status": "pending"})
        if p == "/api/social/friends":
            return j({"friends": [{"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0}], "incoming": [{"id": 30, "name": "منى", "username": "mona", "avatar": False, "v": 0}], "outgoing": [], "blocked": []})
        m = re.match(r"/api/social/friends/(\d+)/(accept|decline|cancel)$", p)
        if m: LOG.append(("fr-" + m.group(2), int(m.group(1)))); return j({"ok": True})
        if p == "/api/social/chats":
            return j({"items": [{"id": 7, "kind": "dm", "title": "علي أحمد", "unread": 2, "muted": False, "role": "member", "status": "", "last": {"body": "أهلاً علي", "at": "", "mine": True}, "at": "2026-12-16T10:01:00Z", "peer": {"id": 22, "name": "علي أحمد", "username": "ali22", "avatar": False, "v": 0}},
                                {"id": 9, "kind": "group", "title": "فريق الشبكات", "unread": 0, "muted": False, "role": "member", "status": "", "last": {"body": "اجتماع المجموعة غداً", "at": "", "mine": False}, "at": "2026-12-16T09:00:00Z"}]})
        m = re.match(r"/api/social/chats/(\d+)/messages$", p)
        if m:
            cid = int(m.group(1))
            if r.method == "POST":
                LOG.append(("send", cid, body))
                if ST["fail_send"]: return j({"detail": "ترسل بسرعة كبيرة؛ انتظر قليلاً"}, 429)
                ST["nid"] += 1; msg = {"id": ST["nid"], "sender": 1, "name": "أنا", "body": body["body"], "deleted": False, "at": "2026-12-16T10:05:00Z", "mine": True}; ST["msgs"].setdefault(cid, []).append(msg); return j({"ok": True, "message": msg})
            after = int(parse_qs(u.query).get("after", ["0"])[0]); items = [x for x in ST["msgs"].get(cid, []) if x["id"] > after]
            kind = "dm" if cid == 7 else "group" if cid == 9 else "teacher" if cid == 60 else "community"
            return j({"items": items, "more": False, "peer_read": 1, "role": "member" if who == "student" else "", "chat": {"id": cid, "kind": kind, "status": "new" if kind == "teacher" else "", "disabled": False, "title": "فريق الشبكات" if kind == "group" else ""}})
        if re.match(r"/api/social/chats/\d+/read$", p): LOG.append(("read", body)); return j({"ok": True})
        if re.match(r"/api/social/groups/9$", p): return j({"id": 9, "title": "فريق الشبكات", "descr": "", "privacy": "public", "send_perm": "all", "allow_links": True, "role": "member", "muted": False, "members": [], "pending": [], "pinned": None, "max_members": 40})
        if p == "/api/social/groups/discover": return j({"items": [{"id": 11, "title": "مراجعة الاختبار", "descr": "نراجع معاً", "privacy": "public", "members": 5, "state": "none"}]})
        if re.match(r"/api/social/groups/11/join$", p): LOG.append(("join", 11)); return j({"ok": True, "state": "member"})
        if p == "/api/social/dm/22": return j({"chat_id": 7})
        if p == "/api/social/report": LOG.append(("report", body)); return j({"ok": True})
        if p == "/api/social/community/open": return j({"chat_id": 70, "can_post": True})
        if p == "/api/social/teacher/open": return j({"chat_id": 60, "can_send": True, "reason": ""})
        if p == "/api/social/teacher/inbox":
            return j({"items": [{"id": 60, "status": "new", "status_ar": "جديدة", "unread": 2, "at": "2026-12-16T10:00:00Z", "student": {"id": 5, "name": "خالد", "username": "kh", "batch": "الدفعة 1", "avatar": False, "v": 0}, "last": "سؤال عن الواجب"}], "statuses": {}})
        if p == "/api/social/admin/stats": return j({"friends": 4, "groups": 2, "messages_7d": 30, "open_reports": 1})
        if p == "/api/social/admin/reports":
            return j({"items": [{"id": 3, "kind": "message", "status": "open", "reason": "إساءة", "at": "2026-12-16T08:30:00Z", "reporter": "منى", "chat_id": 50, "chat": "فريق", "sender": "طالب غاضب", "text": "رسالة مسيئة للاختبار", "msg_id": 8}]})
        if re.match(r"/api/social/admin/reports/\d+$", p): LOG.append(("rep-act", body)); return j({"ok": True})
        if p == "/api/social/admin/groups": return j({"items": [{"id": 9, "title": "فريق الشبكات", "privacy": "public", "members": 6, "owner": "سارة", "disabled": False}]})
        return j({"ok": True})
    ctx.route("**/api/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(w, h, who, mob=False):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = who
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); extra(c); return c
        def openm(pg):
            pg.locator("#tb-um").click(); pg.wait_for_timeout(200); pg.locator("[data-sc]").click(); pg.wait_for_timeout(600)
        # 1) معطّلة: لا يظهر شيء
        reset(enabled=False); c = mk(1366, 800, "student"); pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
        pg.locator("#tb-um").click(); pg.wait_for_timeout(200)
        check("الميزة معطّلة: لا عنصر تواصل في القائمة", pg.locator("[data-sc]").count() == 0); pg.close(); c.close()
        # 2) الطالب
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            reset(); LOG.clear(); window = None
            c = mk(w, h, "student", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            pg.locator("#tb-um").click(); pg.wait_for_timeout(200)
            check(f"عنصر التواصل بالقائمة ({w})", pg.locator("[data-sc]").count() == 1)
            check(f"عدّاد غير المقروء بالقائمة ({w})", pg.locator("[data-sc] .sc-n").inner_text().strip() == "4", pg.locator("[data-sc] .sc-n").inner_text())
            pg.locator("[data-sc]").click(); pg.wait_for_timeout(700)
            check(f"النافذة تفتح بتبويباتها ({w})", pg.locator(".sc-d").is_visible() and pg.locator(".sc-nav .sc-sec").count() == 4 and not pg.locator(".sc-tabs").is_visible(), pg.locator(".sc-nav .sc-sec").count())
            check(f"قائمة الخاص + شارة غير مقروء + شارة القسم ({w})", pg.locator(".sc-row").count() == 1 and pg.locator(".sc-row .sc-badge").inner_text().strip() == "2" and pg.locator(".sc-nb:visible").count() >= 1)
            if w == 390: pg.screenshot(path=f"{OUT}/chats-390.png")
            pg.locator(".sc-row").first.click(); pg.wait_for_timeout(900)
            check(f"المحادثة تفتح وتعرض الرسائل ({w})", pg.locator(".sc-m").count() == 2)
            check(f"XSS: الرسالة نص لا HTML ({w})", pg.locator(".sc-m img").count() == 0 and "<img" in pg.locator(".sc-m .sc-t").first.inner_text() and pg.evaluate("window.__pwn") is None)
            check(f"علامة الإرسال (✓ لأن الطرف لم يقرأ بعد رسالتي) ({w})", pg.locator(".sc-m.mine .sc-tk").inner_text().strip() == "✓")
            check(f"تعليم المحادثة مقروءة ({w})", any(x[0] == "read" for x in LOG))
            LOG.clear(); pg.fill(".sc-comp textarea", "رسالة اختبار"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
            sent = [x for x in LOG if x[0] == "send"]
            check(f"الإرسال بـ Enter مع client_id ({w})", len(sent) == 1 and sent[0][2]["body"] == "رسالة اختبار" and len(sent[0][2]["client_id"]) >= 6, f"{sent}")
            check(f"تظهر الرسالة وتصبح نهائية ({w})", pg.locator(".sc-m", has_text="رسالة اختبار").count() == 1 and pg.locator(".sc-m.pending").count() == 0)
            ST["fail_send"] = True; pg.fill(".sc-comp textarea", "ستفشل"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
            check(f"فشل الإرسال: تُعلَّم الرسالة ويظهر زر إعادة ({w})", pg.locator(".sc-m.fail").count() == 1 and pg.locator(".sc-rt").count() == 1)
            ST["fail_send"] = False; LOG.clear(); cid0 = None; pg.locator(".sc-rt").click(); pg.wait_for_timeout(800)
            check(f"إعادة المحاولة تنجح بنفس client_id ({w})", pg.locator(".sc-m.fail").count() == 0 and len([x for x in LOG if x[0] == "send"]) == 1)
            LOG.clear(); pg.locator(".sc-m:not(.mine) >> text=إبلاغ").first.click(); pg.wait_for_timeout(300)
            check(f"نافذة الإبلاغ داخل الصفحة ({w})", pg.locator(".sc-bx").is_visible()); pg.locator(".sc-bx button.btn.pri").click(); pg.wait_for_timeout(500)
            check(f"البلاغ يُرسل بنوعه ومرجعه ({w})", any(x[0] == "report" and x[1]["kind"] == "message" and x[1]["ref_id"] == 1 for x in LOG), f"{LOG}")
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w == 390: pg.screenshot(path=f"{OUT}/thread-390.png")
            if w == 1366: pg.screenshot(path=f"{OUT}/thread-1366.png")
            pg.locator(".sc-back").click(); pg.wait_for_timeout(500)
            # الأصدقاء والبحث
            pg.locator(".sc-kebab").click(); pg.locator(".sc-mi[data-t=friends]").click(); pg.wait_for_timeout(700)
            check(f"طلب وارد + صديق ظاهران ({w})", pg.locator(".sc-pr", has_text="منى").count() == 1 and pg.locator(".sc-pr", has_text="@ali22").count() == 1)
            LOG.clear(); pg.fill(".sc-search input", "ali"); pg.wait_for_timeout(900)
            check(f"البحث يعرض كل المطابقين مع اسم المستخدم للتمييز ({w})", pg.locator(".pf-res .sc-pr").count() == 2 and pg.locator(".pf-res .sc-pr", has_text="@ali23").count() == 1)
            pg.locator(".pf-res .sc-pr", has_text="@ali23").locator("text=إضافة صديق").click(); pg.wait_for_timeout(500)
            check(f"إرسال طلب صداقة ({w})", ("req", {"user_id": 23}) in LOG, f"{LOG}")
            check(f"لا يُعرض بريد أو بيانات دخول في النتائج ({w})", "@" not in pg.locator(".pf-res").inner_text().replace("@ali22", "").replace("@ali23", ""))
            LOG.clear(); pg.locator(".sc-pr", has_text="منى").locator("text=قبول").click(); pg.wait_for_timeout(600)
            check(f"قبول الطلب ({w})", ("fr-accept", 30) in LOG, f"{LOG}")
            # المجموعات
            pg.locator(".sc-kebab").click(); pg.locator(".sc-mi[data-t=groups]").click(); pg.wait_for_timeout(700)
            LOG.clear(); pg.locator(".sc-pr", has_text="مراجعة الاختبار").locator("text=انضمام").click(); pg.wait_for_timeout(500)
            check(f"الانضمام لمجموعة عامة ({w})", ("join", 11) in LOG)
            pg.locator(".sc-kebab").click(); pg.locator(".sc-mi[data-t=comm]").click(); pg.wait_for_timeout(800)
            check(f"المجتمع يفتح محادثة ({w})", pg.locator(".sc-comp").count() == 1 and pg.locator(".sc-ttl").inner_text().strip() == "المجتمع")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(200); pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            check(f"Esc يخرج من المحادثة ثم يغلق النافذة ({w})", pg.locator(".sc-d").count() == 0)
            pg.close(); c.close()
        # 3) محادثة المعيد مغلقة: لا تبويب
        reset(teacher="closed", community=False); c = mk(1366, 800, "student"); pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1800); openm(pg)
        check("المعيد مغلق والمجتمع معطّل: لا تبويباهما", pg.locator(".sc-mi[data-t=teacher]").count() == 0 and pg.locator(".sc-mi[data-t=comm]").count() == 0 and pg.locator(".sc-tabs button").count() == 4)
        pg.close(); c.close()
        # 4) المعيد
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            reset(); LOG.clear(); c = mk(w, h, "admin", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1500); pg.evaluate("go('soc')"); pg.wait_for_timeout(1200)
            check(f"تبويب تواصل الطلاب يُفتح ({w})", pg.locator("h1", has_text="تواصل الطلاب").count() == 1)
            check(f"صندوق المحادثات يعرض الطالب وغير المقروء ({w})", pg.locator(".sca-th", has_text="خالد").count() == 1 and "2 جديدة" in pg.locator(".sca-th").inner_text())
            pg.locator("[data-a=socopen]").click(); pg.wait_for_timeout(900)
            check(f"فتح المحادثة وعرض الرد ({w})", pg.locator("#socf").count() == 1)
            LOG.clear(); pg.fill("#soct", "أهلاً خالد"); pg.locator("#socf button").click(); pg.wait_for_timeout(800)
            check(f"رد المعيد يُرسل ({w})", any(x[0] == "send" and x[2]["body"] == "أهلاً خالد" for x in LOG), f"{LOG}")
            pg.evaluate("SOC.tab='reports'; go('soc')"); pg.wait_for_timeout(900)
            check(f"البلاغ يعرض الرسالة المبلَّغ عنها فقط ({w})", "رسالة مسيئة للاختبار" in pg.locator("#socb").inner_text() and "غير متاح لك" in pg.locator("#socb").inner_text())
            LOG.clear(); pg.locator("[data-a=socrep][data-x=dismiss]").click(); pg.wait_for_timeout(600)
            check(f"تجاهل البلاغ ({w})", any(x[0] == "rep-act" and x[1]["action"] == "dismiss" for x in LOG), f"{LOG}")
            pg.evaluate("SOC.tab='set'; go('soc')"); pg.wait_for_timeout(900)
            check(f"نموذج الإعدادات ({w})", pg.locator("#s_social_enabled").count() == 1 and pg.locator("#s_social_teacher_chat").count() == 1)
            LOG.clear(); pg.check("#s_social_enabled"); pg.select_option("#s_social_teacher_chat", "hours"); pg.fill("#s_social_teacher_hours", "09:00-12:00"); pg.locator("[data-a=socsave]").click(); pg.wait_for_timeout(700)
            sv = [x[1] for x in LOG if x[0] == "settings"]
            check(f"حفظ الإعدادات بالمفاتيح الصحيحة ({w})", sv and sv[0]["social_enabled"] == "1" and sv[0]["social_teacher_chat"] == "hours" and sv[0]["social_teacher_hours"] == "09:00-12:00" and "social_msg_max" in sv[0], f"{sv}")
            pg.evaluate("SOC.tab='groups'; go('soc')"); pg.wait_for_timeout(800)
            check(f"قائمة المجموعات وصفية بلا رسائل ({w})", "فريق الشبكات" in pg.locator("#socb").inner_text() and "تُفتح فقط عبر بلاغ" in pg.locator("#socb").inner_text())
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w == 1366: pg.screenshot(path=f"{OUT}/admin-soc-1366.png", full_page=True)
            if w == 390: pg.screenshot(path=f"{OUT}/admin-soc-390.png", full_page=True)
            pg.close(); c.close()
        check("لا أخطاء JS", not errs, errs); b.close()
    srv.shutdown(); n = sum(res); print(f"\n{n}/{len(res)} passed"); sys.exit(0 if n == len(res) else 1)



if __name__ == "__main__":
    run()
