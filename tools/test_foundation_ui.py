"""واجهة: تصفية نشاط الطلاب وآخر ظهور، مرشحات سجل التدقيق، نافذة تغيير اسم المستخدم — بخادم وهمي (لا يختبر الخادم الحقيقي)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/found-shots"; os.makedirs(OUT, exist_ok=True)
LOG = []
ROWS = [{"id": 1, "username": "ali", "email": "", "name": "علي", "batch_id": 1, "batch": "ب1", "status": "active", "bound": True, "pending": False, "last_login": "", "last_ip": "1.1.1.1", "present": 3, "last_seen": "2026-12-18 10:00", "activity": "active", "online": True, "inactive_days": 14},
        {"id": 2, "username": "sara", "email": "", "name": "سارة", "batch_id": 1, "batch": "ب1", "status": "active", "bound": False, "pending": False, "last_login": "", "last_ip": "", "present": 0, "last_seen": "2026-11-01 09:00", "activity": "inactive", "online": False, "inactive_days": 14},
        {"id": 3, "username": "omar", "email": "", "name": "عمر", "batch_id": 1, "batch": "ب1", "status": "active", "bound": False, "pending": False, "last_login": "", "last_ip": "", "present": 0, "last_seen": "", "activity": "never", "online": False, "inactive_days": 14},
        {"id": 4, "username": "huda", "email": "", "name": "هدى", "batch_id": 1, "batch": "ب1", "status": "suspended", "bound": False, "pending": False, "last_login": "", "last_ip": "", "present": 0, "last_seen": "", "activity": "disabled", "online": False, "inactive_days": 14}]


def mount(ctx):
    def h(route):
        r = route.request; u = urlparse(r.url); p = u.path; qs = parse_qs(u.query)
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/meta": return j({"quiz_defaults": {}, "version": "10.5", "mode": "cloud", "kinds": {"batch_add": "إضافة دفعة", "login": "تسجيل دخول"}, "perms": {}})
        if p == "/api/admin/students" and r.method == "GET":
            LOG.append(("students", {k: v[0] for k, v in qs.items()})); a = qs.get("act", [""])[0]
            return j([x for x in ROWS if not a or x["activity"] == a])
        if p == "/api/admin/settings" and r.method == "PUT": LOG.append(("settings", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/admin/events":
            LOG.append(("events", {k: v[0] for k, v in qs.items()})); return j({"total": 1, "rows": [{"id": 1, "at": "2026-12-18 10:00:00", "severity": "info", "kind": "batch_add", "label": "إضافة دفعة", "actor": "المعيد", "target": "ب1", "detail": "", "ip": "1.1.1.1", "ua": "Chrome", "node": "cloud", "read": True}]})
        if p == "/api/profile/username" and r.method == "GET": return j({"username": "sara", "used": 0, "left": 2, "max": 2, "gap_days": 14, "next_at": "", "allowed": True})
        if p == "/api/profile/username" and r.method == "POST":
            LOG.append(("uname", json.loads(r.post_data))); return j({"ok": True, "username": "sara2", "left": 1})
        if p == "/api/me" and getattr(ctx, "_as", "") == "student":
            return j({"id": 1, "name": "سارة", "username": "sara", "role": "student", "batch": "1", "perms": [], "mode": "cloud", "kind": "", "email": "", "init_pw": False, "institution_id": None, "inst_role": "", "home": "/student", "must_change": False, "gender": "", "g": ""})
        return route.fallback()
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
            A.mock(c, True); mount(c); return c
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            c = mk(w, h, "admin", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1500)
            pg.evaluate("go('students')"); pg.wait_for_timeout(1200)
            opts = pg.eval_on_selector_all("#fa option", "o=>o.map(x=>x.value)")
            check(f"مرشح النشاط بكل الفئات ({w})", opts == ["", "active", "inactive", "never", "disabled"], opts)
            check(f"عدّاد المتصلين الآن ({w})", "1 متصل الآن" in pg.locator("#cnt").inner_text() and pg.locator("#fd").count() == 1)
            txt = pg.locator("#stt").inner_text() + pg.locator("#stt").inner_html()
            check(f"آخر ظهور وحالة النشاط في الجدول ({w})", "متصل الآن" in txt and "غير نشط" in txt and "لم يدخل" in txt and "معطّل" in txt, txt[:120].replace("\n", " "))
            LOG.clear(); pg.select_option("#fa", "inactive"); pg.wait_for_timeout(600)
            check(f"التصفية ترسل act=inactive وتُظهر سارة فقط ({w})", [x for x in LOG if x[0] == "students" and x[1].get("act") == "inactive"] and pg.locator("#stt .ck").count() == 1)
            LOG.clear(); pg.select_option("#fd", "30"); pg.wait_for_timeout(600)
            check(f"تغيير مدة النشاط يحفظ inactive_days ({w})", [x for x in LOG if x[0] == "settings" and x[1].get("inactive_days") == "30"], LOG[:2])
            check(f"لا تمرير أفقي ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w)
            if w == 390: pg.screenshot(path=f"{OUT}/students-390.png", full_page=True)
            pg.evaluate("go('sec')"); pg.wait_for_timeout(1000); LOG.clear()
            pg.fill("#xsn", "2026-12-01"); pg.fill("#xun", "2026-12-18"); pg.fill("#xq", "دفعة"); pg.wait_for_timeout(900)
            ev = [x[1] for x in LOG if x[0] == "events"]
            check(f"سجل التدقيق: التاريخ والبحث يُرسلان ({w})", ev and ev[-1].get("since") == "2026-12-01" and ev[-1].get("until") == "2026-12-18" and ev[-1].get("q") == "دفعة", ev[-1:] )
            check(f"سجل التدقيق: النوع الجديد بتسمية عربية ({w})", "إضافة دفعة" in pg.locator("#xl").inner_text())
            pg.close(); c.close()
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            c = mk(w, h, "student", mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1500)
            nav = pg.locator("[data-a=nav][data-id=un]").first
            check(f"عنصر «اسم المستخدم» في القائمة ({w})", nav.count() >= 1)
            pg.evaluate("unBox()"); pg.wait_for_timeout(600)
            check(f"النافذة تعرض المتبقي 2 والفاصل 14 ({w})", "المتبقي" in pg.locator("dialog.modal[open]").last.inner_text() and "14" in pg.locator("dialog.modal[open]").last.inner_text())
            LOG.clear(); pg.fill("#un", "sara2"); pg.fill("#unp", "secret123"); pg.locator("#unsv").click(); pg.wait_for_timeout(700)
            un = [x[1] for x in LOG if x[0] == "uname"]
            check(f"الإرسال باسم جديد وكلمة سر ({w})", un and un[0] == {"username": "sara2", "password": "secret123"}, un)
            if w == 390: pg.screenshot(path=f"{OUT}/username-390.png")
            pg.close(); c.close()
        check("لا أخطاء JS", not errs, errs[:3]); b.close()
    srv.shutdown(); n = sum(res); print(f"\n{n}/{len(res)} passed"); sys.exit(0 if n == len(res) else 1)


run()
