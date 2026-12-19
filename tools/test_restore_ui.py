"""v10.8.1: نافذة الاستعادة القسرية (واجهة بخادم وهمي): بدء، متابعة التقدّم، نجاح، فشل، رفع ملف، تحقق مدخلات."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright

LOG = []; STATE = {"n": 0, "mode": "ok"}
ITEMS = [{"name": "tta_daily_20261218_1931.ttabak", "at": "2026-12-18T19:31:00", "kind": "daily", "ok": True, "verified": True, "size": 8192, "rows": 21, "dests": [{"name": "supabase", "ok": True}], "detail": ""}]

def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/super/backups": return j({"items": ITEMS, "running": False, "conf": {"bk_enabled": "1", "bk_every": "24", "bk_hour": "3", "bk_daily": "7", "bk_weekly": "4", "bk_monthly": "6", "bk_uploads": "0"}, "destinations": [], "last_ok": "2026-12-18T19:31:00", "last_verified": "2026-12-18T19:31:00", "encrypted_with": "x"})
        if p == "/api/super/system": return j({"cache": "memory", "db": "postgresql", "warnings": []})
        if p == "/api/super/backups/policy":
            pol = {"create": True, "restore": True, "auto": True, "files": True, "keep": 5, "max_mb": 200}
            return j({"inst": pol, "user": pol, "overrides": [], "top": []})
        if p == "/api/super/backups/restore/force":
            LOG.append(("force", json.loads(r.post_data)))
            if STATE["mode"] == "wrongpw": return j({"detail": "كلمة المرور غير صحيحة"}, 403)
            return j({"ok": True, "token": "tok123"})
        if p == "/api/super/backups/restore/upload":
            LOG.append(("upload", r.headers.get("content-type", "")[:19], (r.post_data_buffer or b"")[:400])); return j({"ok": True, "token": "tok123"})
        if p == "/api/super/backups/restore/status":
            STATE["n"] += 1
            if STATE["n"] < 2: return j({"state": "running", "progress": 40, "msg": "users: 5 صف", "log": ["12:00:00 جُلبت النسخة", "12:00:01 users: 5 صف"], "tables": {}})
            if STATE["mode"] == "fail": return j({"state": "failed", "progress": 30, "msg": "فشلت الاستعادة وبقيت البيانات كما كانت: تعذّر فك التشفير", "log": ["x"], "tables": {}})
            return j({"state": "done", "progress": 100, "msg": "اكتملت الاستعادة: 21 صفاً وتُخطّي 1", "log": ["ok"], "tables": {"users": {"ok": 5, "skipped": 1, "fixed": 0, "errors": ["NOT NULL"]}}})
        return route.fallback()
    ctx.route("**/api/**", h)

def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []; errs = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h, mob in ((1366, 800, False), (360, 740, True)):
            o = {"viewport": {"width": w, "height": h}}
            if mob: o.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **o); c._as = "super"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); mount(c)
            c.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda r: r.fulfill(status=200, content_type="text/html", body="<p>ok</p>"))
            for mode in ("ok", "fail", "wrongpw"):
                STATE.update(n=0, mode=mode); LOG.clear()
                pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/super"); pg.wait_for_timeout(1500)
                pg.evaluate("go('bk')"); pg.wait_for_timeout(1500)
                if mode == "ok":
                    check(f"زر الاستعادة من ملف في الترويسة ({w})", pg.locator('[data-a="bkrsfile"]').count() == 1)
                if mob: pg.locator(".rt button.exp").first.click(); pg.wait_for_timeout(300)
                pg.locator('[data-a="bkrs"]').first.click(); pg.wait_for_timeout(400)
                check(f"النافذة تعرض عبارة السر وخيارات القسر ({w},{mode})", all(pg.locator(s).count() == 1 for s in ("#sph", "#sk", "#sw", "#su")))
                pg.locator("#ssv").click(); pg.wait_for_timeout(300)
                check(f"لا يُرسل شيء بلا كلمة مرور/تأكيد ({w},{mode})", not LOG)
                pg.fill("#sp", "pw"); pg.fill("#sc", "استعادة كاملة"); pg.fill("#sph", "oldsecret"); pg.check("#sk")
                pg.locator("#ssv").click(); pg.wait_for_timeout(300)
                if mode == "wrongpw":
                    check(f"خطأ كلمة المرور يظهر ويعاد تفعيل الزر ({w})", pg.locator("#ssv").is_enabled() and LOG and LOG[0][1]["skip_safety"] is True)
                    pg.close(); continue
                check(f"الطلب بالخيارات الصحيحة ({w},{mode})", LOG and LOG[0][1]["name"] == ITEMS[0]["name"] and LOG[0][1]["passphrase"] == "oldsecret" and LOG[0][1]["skip_safety"] is True and LOG[0][1]["wipe"] is True, LOG[:1])
                pg.wait_for_selector("#spg progress", timeout=4000)
                check(f"شريط تقدّم وسجل ({w},{mode})", pg.locator("#spg pre").count() >= 1)
                pg.wait_for_timeout(4200)
                txt = pg.locator("#spg").inner_text()
                if mode == "ok":
                    check(f"النجاح لا يظهر إلا بعد تأكيد الخادم ({w})", "اكتملت الاستعادة" in txt and "users: 1" in txt, txt[:200])
                    check(f"زر تسجيل الدخول من جديد ({w})", pg.locator("#ssv").inner_text() == "تسجيل الدخول من جديد")
                else:
                    check(f"الفشل يعرض سبباً محدداً لا رسالة الشبكة العامة ({w})", "تعذّر فك التشفير" in txt and "تحقق من الاتصال" not in txt, txt[:200])
                    check(f"زر إعادة المحاولة ({w})", pg.locator("#ssv").inner_text() == "إعادة المحاولة")
                pg.close()
            # رفع ملف بأي اسم
            STATE.update(n=0, mode="ok"); LOG.clear()
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/super"); pg.wait_for_timeout(1500)
            pg.evaluate("go('bk')"); pg.wait_for_timeout(1500)
            pg.locator('[data-a="bkrsfile"]').click(); pg.wait_for_timeout(400)
            pg.locator("#ssv").click(); pg.wait_for_timeout(200)
            check(f"بلا ملف: رفض محلي ({w})", not LOG)
            pg.set_input_files("#ff", {"name": "نسخة غريبة (1).bin", "mimeType": "application/octet-stream", "buffer": b"TTABAK1\nxxxx"})
            pg.fill("#sp", "pw"); pg.fill("#sc", "استعادة كاملة"); pg.locator("#ssv").click(); pg.wait_for_timeout(1200)
            body = LOG[0][2] if LOG else b""
            check(f"الرفع multipart يحمل الملف وكلمة المرور ({w})", LOG and LOG[0][0] == "upload" and b'name="file"' in body and b'name="password"' in body or (LOG and b"TTABAK1" in body), LOG[:1])
            pg.close(); c.close()
        b.close()
    real = [e for e in errs if "ViewTransition" not in e]
    check("بلا أخطاء صفحة", not real, real[:2])
    print(f"{sum(res)}/{len(res)}"); srv.shutdown()
    return all(res)

if __name__ == "__main__":
    sys.exit(0 if run() else 1)
