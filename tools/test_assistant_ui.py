"""اختبار واجهة المساعد في Chromium مع خادم وهمي يستخدم محرك الإجابة الحقيقي (app/ai) — لا يختبر طبقة FastAPI (غير متوفرة هنا)."""
import base64, json, os, secrets, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse, parse_qs
import shots as S
import shots_fixtures as F
from playwright.sync_api import sync_playwright
from app.ai import actions as ACT, engine, guard
from app.ai.kb_seed import ARTICLES, SUGGEST
from app.ai.retrieve import Index

SRC = [dict(id=i, title=a[2], body=a[6], keywords=a[5], roles=a[3], url=",".join(a[4]), status="published", kind=a[1], version=1) for i, a in enumerate(ARTICLES)]
IX = Index(SRC)
LOG = []
PNG = base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000100080600000").ljust(80, b"0") if False else base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")).decode()


def mock(ctx, images=True):
    def h(route):
        r = route.request; u = urlparse(r.url)
        who = getattr(ctx, "_as", "student")
        if u.path.startswith("/api/assistant/"):
            role = {"visitor": "visitor", "student": "student", "admin": "teacher", "org": "org", "super": "super"}.get(who, "student")
            logged = role != "visitor"
            p = u.path[len("/api/assistant/"):]
            if p == "config":
                body = {"enabled": True, "maintenance": False, "logged_in": logged, "role": role, "role_ar": role, "mode": "kb", "images": images,
                        "styles": {k: {"ar": v[0], "en": v[1]} for k, v in engine.STYLES.items()}, "default_style": "detailed",
                        "welcome": {"ar": engine.welcome("ar"), "en": engine.welcome("en")}, "suggest": SUGGEST.get(role if role != "org" else "org", SUGGEST["visitor"]), "max_chars": 1500}
            elif p == "chat":
                b = json.loads(r.post_data); LOG.append(b)
                res = engine.answer(b["text"], index=IX, roles=guard.role_set("teacher" if role == "teacher" else role), role_name=role, logged_in=logged, role_key=role,
                                    has_email=True, element=b.get("element"), style=b.get("style") or "detailed", lang=b.get("lang") or None, page=b.get("page", ""))
                acts = [{"token": secrets.token_hex(6), "kind": k, "label": ACT.ACTIONS[k][0], "label_en": ACT.ACTIONS[k][1], "desc": ACT.ACTIONS[k][2], "runs": ACT.ACTIONS[k][4]} for k in res["actions"]] if logged else []
                body = {"conv": "c1" if logged else "", "msg_id": 7 if logged else None, "text": res["text"], "sources": res["sources"], "links": res["links"], "actions": acts,
                        "mode": res["mode"], "unanswered": res["unanswered"], "llm_failed": False, "ms": 5}
            elif p.endswith("/run"):
                LOG.append({"run": p})
                body = {"ok": True, "kind": "diag", "facts": ACT.interpret_state({"attendance": {"title": "محاضرة 1", "open": False, "done": False, "remaining": 0}, "quiz": None})}
            elif p == "ticket":
                LOG.append({"ticket": json.loads(r.post_data)}); body = {"ref": "TTA-ABC123", "status": "new", "url": "/support"}
            elif p == "feedback":
                LOG.append({"fb": json.loads(r.post_data)}); body = {"ok": True}
            elif p == "convs":
                body = []
            elif p == "admin/overview":
                body = {"provider": {"provider": "none", "model": "", "configured": False, "vision": False}, "days": 30, "convs": 12, "users": 7, "answers": 31, "unanswered": 4, "llm_failed": 0, "avg_ms": 38,
                        "helpful": 9, "not_helpful": 2, "reasons": {"unclear": 1, "bad_link": 1}, "reported": 1, "sources": {}, "cost": None, "cost_note": "التكلفة تُقرأ من لوحة المزود؛ لا يوفرها هذا النظام."}
            elif p == "admin/sources":
                from app.ai.kb_seed import PAGES
                body = {"pages": {k: v[1] for k, v in PAGES.items()}, "conflicts": [{"a": 3, "b": None, "why": "رابط غير موجود في الخريطة: x"}],
                        "rows": [{"id": i + 1, "skey": a[0], "kind": a[1], "title": a[2], "body": a[6], "keywords": a[5], "roles": a[3], "url": ",".join(a[4]), "status": "published", "origin": "builtin", "version": 1, "updated": "2026-12-15 09:00", "by": "system"} for i, a in enumerate(ARTICLES[:6])]}
            elif p == "admin/quality":
                body = {"reported": [{"id": 1, "q": "الكويز ما يفتح", "a": "…", "note": "الرابط خطأ", "reason": "bad_link", "at": "2026-12-14 10:00"}], "unanswered": [{"q": "كيف أطبع الشهادة؟", "n": 3}]}
            elif p == "admin/settings":
                body = {"values": {"ai.enabled": "1", "ai.images": "1", "ai.visitors": "1", "ai.maintenance": "0", "ai.daily_limit": "60", "ai.max_chars": "1500", "ai.default_style": "detailed", "ai.retention_days": "90", "ai.roles": "visitor,student,teacher,org,super"}, "provider": {}}
            elif p == "admin/preview":
                body = {"hits": [{"id": 1, "title": "نسيت كلمة السر", "score": 17.7, "text": "…"}], "threshold": 3.0}
            else:
                body = {}
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(body, ensure_ascii=False))
        if who == "super" and u.path == "/api/me":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "role": "super", "name": "مدير النظام", "username": "root"}, ensure_ascii=False))
        if who == "super" and u.path.startswith("/api/super/"):
            return route.fulfill(status=200, content_type="application/json", body="{}")
        if u.path.startswith("/api/"):
            q = {k: v[0] for k, v in parse_qs(u.query).items()}; q["_as"] = who
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(F.reply(r.method, u.path, q), ensure_ascii=False))
        if u.hostname not in ("127.0.0.1", "localhost"):
            return route.abort()
        route.continue_()
    ctx.route("**/*", h)


def run(out):
    os.makedirs(out, exist_ok=True)
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    res = []
    def check(name, ok, info=""):
        res.append((name, bool(ok))); print(("PASS " if ok else "FAIL ") + name, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def ctx_for(who, w, h, mobile=False, theme="light", images=True):
            kw = {"viewport": {"width": w, "height": h}, "device_scale_factor": 1}
            if mobile: kw.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **kw); c._as = who
            c.add_init_script(f"localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','{theme}');")
            mock(c, images); return c
        errs = []
        # 1) طالب على الجوال
        c = ctx_for("student", 390, 800, True); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(base + "/student"); pg.wait_for_timeout(900)
        btn = pg.locator(".ai-btn"); check("زر المساعد ظاهر", btn.count() == 1 and btn.is_visible())
        bb, lb = btn.bounding_box(), pg.locator(".lang-sel").bounding_box() if pg.locator(".lang-sel").count() else None
        check("الزر بجانب اللغة بلا تداخل", lb is None or bb["x"] + bb["width"] <= lb["x"] + 1 or lb["x"] + lb["width"] <= bb["x"] + 1, f"{bb} {lb}")
        check("الزر ≥44px", bb["height"] >= 44 and bb["width"] >= 44)
        btn.click(); pg.wait_for_timeout(600)
        check("اللوحة تفتح وتحمل الترحيب", pg.locator(".ai-p.open .ai-b.a").count() >= 1)
        pg.screenshot(path=f"{out}/assistant-open-390.png")
        pg.fill(".ai-c textarea", "الكويز ما يفتح معي"); pg.keyboard.press("Enter"); pg.wait_for_timeout(900)
        check("إجابة مع مصدر", pg.locator(".ai-src").count() >= 1)
        check("رابط داخلي مسموح", pg.locator(".ai-lk[href='/student#lab']").count() == 1)
        check("أزرار إصلاح مقترحة", pg.locator(".ai-act").filter(has_text="افحص حالة حسابي").count() == 1 and pg.locator(".ai-act").filter(has_text="تنظيف ذاكرة").count() == 1)
        check("زر تذكرة", pg.locator(".ai-act").filter(has_text="إنشاء تذكرة").count() == 1)
        pg.on("dialog", lambda d: d.accept())
        pg.locator(".ai-act").filter(has_text="افحص حالة حسابي").click(); pg.wait_for_timeout(700)
        check("الفحص نُفّذ بعد الموافقة وظهرت حقائق", any("run" in x for x in LOG) and pg.locator(".ai-b.a").last.inner_text().count("مغلقة") >= 1)
        pg.locator(".ai-act").filter(has_text="إنشاء تذكرة").first.click(); pg.wait_for_timeout(300)
        check("نموذج مسودة تذكرة", pg.locator(".ai-form input").count() == 1)
        pg.locator(".ai-form .ai-pri").click(); pg.wait_for_timeout(600)
        check("التذكرة أُرسلت بعد الضغط فقط", any("ticket" in x for x in LOG) and "TTA-ABC123" in pg.locator(".ai-b.a").last.inner_text())
        pg.screenshot(path=f"{out}/assistant-chat-390.png")
        sw = pg.evaluate("document.documentElement.scrollWidth"); check("لا تمرير أفقي (390)", sw <= 390, sw)
        c.close()
        # 2) 320 + ليلي
        c = ctx_for("student", 320, 640, True, "dark"); pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(800)
        pg.locator(".ai-btn").click(); pg.wait_for_timeout(500); pg.fill(".ai-c textarea", "نسيت كلمة السر"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
        check("لا تمرير أفقي (320 ليلي)", pg.evaluate("document.documentElement.scrollWidth") <= 320)
        pg.screenshot(path=f"{out}/assistant-dark-320.png"); c.close()
        # 3) معيد على الحاسوب + حدّد واسأل
        c = ctx_for("admin", 1366, 800); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/admin"); pg.wait_for_timeout(1200)
        pg.locator(".ai-btn").click(); pg.wait_for_timeout(500)
        pg.fill(".ai-c textarea", "كيف أضيف طلاب؟"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
        txt = pg.locator(".ai-b.a").last.inner_text(); check("إجابة المعيد عن إضافة الطلاب", "إضافة دفعة" in txt)
        check("رابط صفحة الطلاب", pg.locator(".ai-lk[href='/admin#students']").count() == 1)
        pg.screenshot(path=f"{out}/assistant-desktop-1366.png")
        h0 = pg.evaluate("location.hash"); pg.locator(".ai-tools button").filter(has_text="حدّد المشكلة").click(); pg.wait_for_timeout(300)
        check("وضع التحديد يعمل ويُغلق اللوحة", pg.locator(".ai-bar").count() == 1 and not pg.locator(".ai-p.open").count())
        tgt = pg.locator(".nav-item").nth(2); tgt.hover(); pg.wait_for_timeout(200); check("إطار التمييز ظاهر", pg.locator(".ai-hl").is_visible())
        pg.screenshot(path=f"{out}/assistant-pick-1366.png")
        tgt.click(); pg.wait_for_timeout(300)
        check("النقر لم ينفّذ وظيفة العنصر أثناء التحديد", pg.evaluate("location.hash") == h0)
        check("تأكيد العنصر مع إلغاء/اسأل", pg.locator(".ai-bar button").filter(has_text="اسأل المساعد").count() == 1 and pg.locator(".ai-bar button").filter(has_text="إلغاء").count() >= 1)
        pg.locator(".ai-bar button").filter(has_text="اسأل المساعد").click(); pg.wait_for_timeout(900)
        el = LOG[-1].get("element") or {}
        check("السياق المُرسل عنصر موجز بلا DOM/قيم", set(el) <= set(guard.ELEM_KEYS) and "html" not in json.dumps(el).lower() and len(json.dumps(el)) < 600, json.dumps(el, ensure_ascii=False))
        check("وضع التحديد أُنهي والصفحة عادت طبيعية", pg.locator(".ai-bar").count() == 0 and not pg.evaluate("document.body.classList.contains('ai-pick')"))
        pg.locator(".ai-tools button").filter(has_text="حدّد المشكلة").click(); pg.wait_for_timeout(200); pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
        check("Esc يلغي التحديد", pg.locator(".ai-bar").count() == 0)
        c.close()
        # 4) زائر + صورة
        c = ctx_for("visitor", 1280, 760); pg = c.new_page(); pg.goto(base + "/login"); pg.wait_for_timeout(700)
        pg.locator(".ai-btn").click(); pg.wait_for_timeout(500)
        check("الزائر: لا سجل محادثات", not pg.locator("#ai-hb").is_visible())
        pg.fill(".ai-c textarea", "ما هي المنصة؟"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800); check("الزائر يحصل على جواب عام", pg.locator(".ai-src").count() >= 1)
        pg.fill(".ai-c textarea", "كيف أضيف طلاب؟"); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
        check("الزائر لا يرى خطوات المعيد", "إضافة دفعة" not in pg.locator(".ai-b.a").last.inner_text())
        pg.set_input_files("input[type=file]", {"name": "a.png", "mimeType": "image/png", "buffer": base64.b64decode(PNG)}); pg.wait_for_timeout(300)
        check("معاينة الصورة المرفقة", pg.locator(".ai-img img").count() == 1)
        pg.screenshot(path=f"{out}/assistant-visitor-1280.png"); c.close()
        # 5) لوحة الإدارة
        for w, hh, mob in ((1366, 900, False), (390, 900, True)):
            c = ctx_for("super", w, hh, mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/super"); pg.wait_for_timeout(1500); pg.evaluate("go('ai')"); pg.wait_for_timeout(1200)
            check(f"لوحة المساعد تُعرض ({w})", pg.locator("text=إدارة المعرفة").count() >= 1 and pg.locator("text=مراجعة الجودة").count() >= 1)
            check(f"لا تمرير أفقي في اللوحة ({w})", pg.evaluate("document.documentElement.scrollWidth") <= w, pg.evaluate("document.documentElement.scrollWidth"))
            if not mob:
                pg.locator("[data-a=aiadd]").click(); pg.wait_for_timeout(300); check("نموذج مصدر جديد", pg.locator("#ai_t").count() == 1)
                pg.fill("#ai_pq", "نسيت كلمة السر"); pg.locator("[data-a=aiprev]").click(); pg.wait_for_timeout(400); check("معاينة الاسترجاع", pg.locator("#ai_pv li").count() == 1)
            pg.screenshot(path=f"{out}/assistant-admin-{w}.png", full_page=True); c.close()
        check("لا أخطاء JS", not errs, errs)
        b.close()
    bad = [n for n, ok in res if not ok]
    print(f"\n{len(res) - len(bad)}/{len(res)} passed"); return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ai_shots"))
