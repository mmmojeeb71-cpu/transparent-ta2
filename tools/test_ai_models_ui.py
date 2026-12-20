"""v10.9.2: بطاقة نماذج الذكاء الاصطناعي في لوحة مدير المنصة (ترتيب/تفعيل/إضافة/اختبار/حفظ/سجل)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
LOG = []
D = {"provider": "openai", "models": [{"name": "qwen/qwen3.8-27b", "on": True, "cool_s": 0, "ok": 5, "fail": 1, "last_kind": "rate", "last_ms": 300},
      {"name": "openai/gpt-oss-120b", "on": True, "cool_s": 30, "ok": 0, "fail": 0, "last_kind": "", "last_ms": 0}, {"name": "allam-2-7b", "on": False, "cool_s": 0, "ok": 0, "fail": 0, "last_kind": "", "last_ms": 0}],
     "vision": [], "timeout": 25, "cool": 60, "usage": {"qwen/qwen3.8-27b": {"ok": 40, "fail": 3, "avg_ms": 900}}, "fail_kinds": {"rate": 2, "quota": 1}, "fallbacks": 3, "all_failed": 0, "env_note": ""}
def mount(ctx):
    def h(route):
        r = route.request; p = urlparse(r.url).path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/assistant/admin/models" and r.method == "GET": return j(D)
        if p == "/api/assistant/admin/models" and r.method == "PUT": LOG.append(("save", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/assistant/admin/models/test":
            b = json.loads(r.post_data); LOG.append(("test", b))
            return j({"ok": True, "model": b["name"], "ms": 120, "reply": "جاهز"}) if "gpt" in b["name"] else j({"ok": False, "kind": "model", "error": "http 404: <b>x</b>", "hint": "تحقق من الاسم", "ms": 5})
        if p == "/api/assistant/admin/ai-log": return j({"items": [{"at": "12-20 10:00:00", "model": "<i>m</i>", "ok": False, "ms": 30, "kind": "rate", "pos": 0, "vision": False, "all_failed": False}]})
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
            A.mock(c, True); mount(c); LOG.clear(); t = f"({w})"
            pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/super"); pg.wait_for_timeout(1500); pg.evaluate("go('ai')"); pg.wait_for_selector(".aim-row", timeout=8000)
            check("ثلاثة نماذج بالترتيب والحالة " + t, pg.locator(".aim-row").count() == 3 and "أساسي" in pg.locator(".aim-row").first.inner_text())
            check("الاستراحة والإحصاءات ظاهرة " + t, "استراحة 30" in pg.locator(".aim-row").nth(1).inner_text() and "40 نجاح" in pg.locator(".aim-row").first.inner_text())
            check("المعطّل غير مُعلَّم " + t, not pg.locator('[data-aim="models:2"]').is_checked())
            pg.locator('[data-a="aimv"][data-k="models"][data-i="0"][data-d="1"]').click()
            check("تحريك لأسفل يغيّر الأساسي " + t, "gpt-oss-120b" in pg.locator(".aim-row").first.inner_text())
            pg.locator('[data-aim="models:2"]').check()
            pg.fill("#aim_new", "bad name!"); pg.locator('[data-a="aimadd"][data-k="models"]').click()
            check("اسم غير صالح لا يُضاف " + t, pg.locator(".aim-row").count() == 3)
            pg.fill("#aim_new", "llama-3.3-70b"); pg.locator('[data-a="aimadd"][data-k="models"]').click()
            check("إضافة نموذج صالح " + t, pg.locator(".aim-row").count() == 4)
            pg.locator('[data-a="aimt"][data-k="models"][data-i="0"]').click(); pg.wait_for_timeout(400)
            check("اختبار ناجح يعرض الزمن " + t, "يعمل" in pg.locator("#aimr-models-0").inner_text())
            pg.locator('[data-a="aimt"][data-k="models"][data-i="1"]').click(); pg.wait_for_timeout(400)
            tx = pg.locator("#aimr-models-1").inner_text()
            check("اختبار فاشل يعرض نوع الخطأ نصاً آمناً " + t, "نموذج غير متاح" in tx and "<b>x</b>" in tx and pg.locator("#aimr-models-1 b").count() == 0)
            pg.locator('[data-a="aimx"][data-k="models"][data-i="3"]').click()
            pg.fill("#aim_to", "30"); pg.locator('[data-a="aimsave"]').click(); pg.wait_for_timeout(600)
            sv = [x[1] for x in LOG if x[0] == "save"]
            check("الحفظ يرسل الترتيب والتفعيل والمهلة " + t, sv and [m["name"] for m in sv[0]["models"]] == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "allam-2-7b"] and sv[0]["models"][2]["on"] is True and sv[0]["timeout"] == 30, sv[:1])
            pg.locator('[data-a="ailog"]').click(); pg.wait_for_timeout(500)
            check("سجل المحاولات نص آمن " + t, pg.locator("#ailogbox tbody tr").count() == 1 and "<i>m</i>" in pg.locator("#ailogbox").text_content() and pg.locator("#ailogbox i").count() == 0)
            check("لا تمرير أفقي " + t, pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            pg.close(); c.close()
        b.close()
    real = [e for e in errs if "ViewTransition" not in e]
    check("بلا أخطاء صفحة", not real, real[:2]); print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
