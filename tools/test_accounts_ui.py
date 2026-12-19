"""v10.8: واجهة الدخول بنقرة واحدة، مربع البريد، الأجهزة المتذكَّرة، اختيار الخروج — بخادم وهمي (لا يختبر الخادم الحقيقي)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/acc-shots"; os.makedirs(OUT, exist_ok=True)
LOG = []; ST = {"remembered": True, "status": "none", "pending": ""}


def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/oauth/providers": return j({"providers": []})
        if p == "/api/login/remembered" and r.method == "GET": return j({"ok": True, "name": "سارة", "username": "sara"} if ST["remembered"] else {"ok": False})
        if p == "/api/login/remembered" and r.method == "POST": LOG.append(("rml", json.loads(r.post_data))); return j({"token": "tok" * 12, "role": "student", "name": "سارة", "home": "/student"})
        if p == "/api/login": LOG.append(("login", json.loads(r.post_data))); return j({"token": "tok" * 12, "role": "student", "name": "سارة", "home": "/student", "remember": True})
        if p == "/api/me": return j({"id": 1, "name": "سارة", "username": "sara", "role": "student", "batch": "1", "perms": [], "mode": "cloud", "kind": "", "email": "", "init_pw": False, "institution_id": None, "inst_role": "", "home": "/student", "must_change": False, "gender": "f", "g": "", "multi_device": True})
        if p == "/api/student/email" and r.method == "GET": return j({"status": ST["status"], "email": "", "pending": ST["pending"], "mode": "code", "cooldown": 0})
        if p == "/api/student/email" and r.method == "POST": LOG.append(("email", json.loads(r.post_data))); ST.update(status="pending", pending="sa***@gmail.com"); return j({"ok": True, "mode": "code", "cooldown": 60})
        if p == "/api/student/email/verify": LOG.append(("verify", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/account/devices" and r.method == "GET": return j({"items": [{"id": 3, "label": "Chrome • Android", "created": "2026-12-01", "last_used": "2026-12-18 10:00", "current": True}, {"id": 4, "label": "Safari • iPhone", "created": "2026-12-05", "last_used": "", "current": False}], "allowed": True})
        if re.match(r"/api/account/devices/\d+$", p): LOG.append(("devdel", p)); return j({"ok": True})
        if p == "/api/account/devices" and r.method == "DELETE": LOG.append(("devall",)); return j({"ok": True})
        if p == "/api/logout": LOG.append(("logout", r.url)); return j({"ok": True})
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
            # صفحة الدخول
            c = b.new_context(locale="ar-SA", **o); mount(c); LOG.clear(); ST.update(remembered=True)
            pg = c.new_page(); pg.on("pageerror", lambda e: (errs.append(str(e)) if "ViewTransition" not in str(e) else None)); pg.goto(base + "/login"); pg.wait_for_timeout(1500)
            check(f"لوحة الدخول بنقرة واحدة تظهر باسم الطالب ({w})", pg.locator("#one").is_visible() and "سارة" in pg.locator("#onet").inner_text())
            check(f"حقل الدخول يقبل البريد ({w})", "البريد" in pg.locator("label[for=u]").inner_text())
            check(f"خيار حفظ الجهاز موجود وغير مفعّل افتراضياً ({w})", pg.locator("#rem").count() == 1 and not pg.locator("#rem").is_checked())
            pg.locator("#oneother").click(); check(f"«حساب آخر» تُخفي اللوحة ({w})", not pg.locator("#one").is_visible())
            pg.fill("#u", "sara@gmail.com"); pg.fill("#p", "secret123"); pg.check("#rem"); pg.click("#go"); pg.wait_for_timeout(800)
            lg = [x[1] for x in LOG if x[0] == "login"]
            check(f"الدخول يرسل البريد وعلم التذكر ({w})", lg and lg[0]["username"] == "sara@gmail.com" and lg[0]["remember"] is True and lg[0]["device_id"], lg)
            check(f"كلمة السر لا تُخزَّن محلياً ({w})", "secret123" not in str(pg.evaluate("JSON.stringify(localStorage)")) if pg.url.startswith(base) else True)
            c.close()
            c = b.new_context(locale="ar-SA", **o); mount(c); LOG.clear()
            pg = c.new_page(); pg.goto(base + "/login"); pg.wait_for_timeout(1500); pg.locator("#onego").click(); pg.wait_for_timeout(800)
            rm = [x[1] for x in LOG if x[0] == "rml"]
            check(f"النقرة الواحدة ترسل device_id فقط (لا كلمة سر) ({w})", rm and set(rm[0]) == {"device_id"} and rm[0]["device_id"], rm)
            c.close()
            # لوحة الطالب
            c = b.new_context(locale="ar-SA", **o); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); mount(c); LOG.clear(); ST.update(status="none", pending="")
            pg = c.new_page(); pg.on("pageerror", lambda e: (errs.append(str(e)) if "ViewTransition" not in str(e) else None)); pg.goto(base + "/student"); pg.wait_for_timeout(1800)
            pg.evaluate("ACT.nav({id:'em'})"); pg.wait_for_timeout(700)
            dlg = pg.locator("dialog.modal[open]")
            check(f"مربع البريد يعرض الحالة «غير مضاف» ({w})", "غير مضاف" in dlg.inner_text())
            check(f"حقل الرمز مخفي قبل الإرسال ({w})", not pg.locator("#emv").is_visible())
            pg.fill("#emi", "sara@gmail.com"); pg.click("#ems"); pg.wait_for_timeout(700)
            check(f"الإرسال يمرّر البريد ويُظهر حقل الرمز ({w})", ("email", {"email": "sara@gmail.com"}) in LOG and pg.locator("#emv").is_visible())
            pg.fill("#emc", "0042"); pg.click("#emok"); pg.wait_for_timeout(700)
            check(f"تأكيد الرمز يُرسل الرمز ({w})", ("verify", {"code": "0042"}) in LOG)
            if w == 390: pg.screenshot(path=f"{OUT}/email-390.png")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            pg.evaluate("ACT.nav({id:'dv'})"); pg.wait_for_timeout(700)
            dlg = pg.locator("dialog.modal[open]")
            check(f"قائمة الأجهزة مع علامة «هذا الجهاز» ({w})", "Chrome" in dlg.inner_text() and "هذا الجهاز" in dlg.inner_text() and "Safari" in dlg.inner_text())
            dlg.locator("button[data-id='4']").click(); pg.wait_for_timeout(600)
            check(f"إلغاء جهاز واحد ({w})", ("devdel", "/api/account/devices/4") in LOG)
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            pg.evaluate("ACT.logout()"); pg.wait_for_timeout(700)
            dlg = pg.locator("dialog.modal[open]")
            check(f"الخروج يسأل عن نسيان الجهاز ({w})", "نسيان" in dlg.inner_text())
            tb = dlg.locator("#lo2").bounding_box(); check(f"أهداف لمس الخروج ≥ 44 ({w})", tb["height"] >= 43.5, tb)
            LOG.clear(); dlg.locator("#lo2").click(); pg.wait_for_timeout(800)
            check(f"«نسيان الجهاز» يرسل forget=1 ({w})", any(x[0] == "logout" and "forget=1" in x[1] for x in LOG), LOG)
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            c.close()
        b.close()
    srv.shutdown()
    print(f"\nالنتيجة: {sum(res)}/{len(res)} • أخطاء صفحة: {len(errs)} {errs[:3]}")
    sys.exit(0 if all(res) and not errs else 1)


if __name__ == "__main__":
    run()
