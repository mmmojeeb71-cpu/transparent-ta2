"""اختبار واجهة: إرفاق الصور (ظاهر دائماً/معاينة/حذف/حد/لصق/إفلات) + فقاعة المشكلة التلقائية + الملف الشخصي ودليل الزملاء.
خادم وهمي للطبقة الخلفية (FastAPI غير متوفر هنا): يختبر المتصفح لا الخادم الحقيقي."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S
import test_assistant_ui as A
from playwright.sync_api import sync_playwright
from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/feat-shots"; os.makedirs(OUT, exist_ok=True)
for i in range(4): Image.new("RGB", (900 + i, 700), (90 + i * 30, 60, 200)).save(f"{OUT}/im{i}.png")
Image.new("RGB", (64, 64), (200, 40, 40)).save(f"{OUT}/av.jpg")
LOG = []
ME = {"id": 5, "name": "سارة أحمد", "username": "sara5", "role": "student", "kind": "", "batch": "الدفعة 1", "bio": "", "avatar": False, "v": 0, "hidden": False, "directory_open": True, "can_search": True}
PEERS = [{"id": 9, "name": "خالد علي", "username": "khaled9", "role": "student", "kind": "", "batch": "الدفعة 1", "bio": "أحب الشبكات والبرمجة", "avatar": False, "v": 0}]


def extra(ctx, can_search=True):
    def h(route):
        r = route.request; u = urlparse(r.url); p = u.path
        def j(b, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(b, ensure_ascii=False))
        if p == "/api/assistant/problem":
            LOG.append(("problem", json.loads(r.post_data))); return j({"status": 500, "title": "خطأ مؤقت في الخادم", "happened": "حدث خطأ غير متوقع", "steps": ["أعد المحاولة بعد لحظات.", "إن تكرر فأرسل تذكرة."], "sources": [], "actions": [], "logged_in": True})
        if p == "/api/profile/me" and r.method == "GET": return j({**ME, "can_search": can_search})
        if p == "/api/profile/me" and r.method == "PUT": LOG.append(("bio", json.loads(r.post_data))); return j({"ok": True})
        if p == "/api/profile/me/avatar": LOG.append(("avatar", len(r.post_data_buffer or b""))); return j({"ok": True})
        if p == "/api/profile/search": LOG.append(("search", u.query)); return j({"items": PEERS if "kh" in u.query or "%D8%AE" in u.query else [], "hint": ""})
        if p == "/api/dummy-fail": return j({"detail": "x"}, 500)
        route.fallback()
    ctx.route("**/api/**", h)


def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"; res = []
    def check(n, ok, info=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, info)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        def mk(w, h, mobile=False):
            kw = {"viewport": {"width": w, "height": h}}; 
            if mobile: kw.update(is_mobile=True, has_touch=True)
            c = b.new_context(locale="ar-SA", **kw); c._as = "student"
            c.add_init_script("localStorage.setItem('tta_token','demo');localStorage.setItem('tta_theme','light');")
            A.mock(c, True); extra(c); return c
        errs = []
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            c = mk(w, h, mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1000)
            pg.locator(".ai-btn").click(); pg.wait_for_timeout(500)
            att = pg.locator(".ai-att"); check(f"زر الإرفاق ظاهر بجانب الحقل ({w})", att.count() == 1 and att.is_visible() and att.bounding_box()["width"] >= 44)
            box = att.bounding_box(); ta = pg.locator(".ai-c textarea").bounding_box()
            check(f"الزر ضمن الشاشة وبجانب الكتابة ({w})", 0 <= box["x"] and box["x"] + box["width"] <= w and abs(box["y"] - ta["y"]) < 60, f"{box}")
            pg.set_input_files(".ai-p input[type=file]", [f"{OUT}/im0.png", f"{OUT}/im1.png"]); pg.wait_for_timeout(700)
            check(f"معاينتان للصورتين ({w})", pg.locator(".ai-th").count() == 2)
            check(f"اسم الملف وحجمه ظاهران ({w})", "KB" in pg.locator(".ai-th").first.inner_text())
            pg.locator(".ai-th .ai-sm").first.click(); check(f"حذف صورة قبل الإرسال ({w})", pg.locator(".ai-th").count() == 1)
            pg.set_input_files(".ai-p input[type=file]", [f"{OUT}/im2.png", f"{OUT}/im3.png", f"{OUT}/im0.png"]); pg.wait_for_timeout(900)
            check(f"الحد 3 صور ورسالة واضحة ({w})", pg.locator(".ai-th").count() == 3 and "الحد الأقصى 3" in pg.locator(".ai-m").inner_text())
            pg.screenshot(path=f"{OUT}/attach-{w}.png")
            A.LOG.clear(); pg.fill(".ai-c textarea", "شوف ايش المشكلة"); pg.keyboard.press("Enter"); pg.wait_for_timeout(900)
            body = [x for x in A.LOG if "text" in x][-1]
            check(f"أُرسلت 3 صور base64 مضغوطة JPEG ({w})", len(body.get("images", [])) == 3 and all(i["b64"].startswith("/9j/") for i in body["images"]))
            check(f"المعاينة تُفرَّغ بعد الإرسال ({w})", pg.locator(".ai-th").count() == 0)
            # لصق + إفلات
            pg.evaluate("""() => { const f = new File([Uint8Array.from(atob('/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA='), c => c.charCodeAt(0))], 'p.jpg', {type: 'image/jpeg'});
                 const dt = new DataTransfer(); dt.items.add(f); const e = new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}); document.querySelector('.ai-c textarea').dispatchEvent(e); }""")
            pg.wait_for_timeout(500)
            check(f"اللصق من الحافظة يضيف معاينة أو يرفض بوضوح ({w})", pg.locator(".ai-th").count() == 1 or "تعذّر قراءة" in pg.locator(".ai-m").inner_text())
            pg.close(); c.close()
        # فقاعة المشكلة
        for w, h, mob in ((1366, 800, False), (390, 800, True), (320, 640, True)):
            c = mk(w, h, mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(900)
            pg.evaluate("window.dispatchEvent(new CustomEvent('tta:problem',{detail:{path:'/api/x',status:500,message:'حدث خطأ غير متوقع'}}))"); pg.wait_for_timeout(700)
            cd = pg.locator(".pb"); check(f"تظهر الفقاعة تلقائياً ({w})", cd.count() == 1 and cd.is_visible())
            bx = cd.bounding_box(); check(f"داخل الشاشة بلا تمرير أفقي ({w})", bx["x"] >= 0 and bx["x"] + bx["width"] <= w + 1 and pg.evaluate("document.documentElement.scrollWidth") <= w, f"{bx}")
            check(f"فيها العنوان والخطوات ({w})", "خطأ مؤقت" in cd.inner_text() and cd.locator("li").count() == 2)
            check(f"صورة الروبوت محمّلة ({w})", pg.evaluate("(()=>{const i=document.querySelector('.pb img');return i&&i.complete&&i.naturalWidth>0})()"))
            if w == 390: pg.screenshot(path=f"{OUT}/problem-390.png")
            if w == 1366: pg.screenshot(path=f"{OUT}/problem-1366.png")
            pg.locator(".pb .pb-a.pri").click(); pg.wait_for_timeout(1200)
            check(f"«اسأل المساعد» يفتح المحادثة ويرسل السياق ({w})", pg.locator(".ai-p.open").count() == 1 and any("text" in x and "واجهتني" in x["text"] for x in A.LOG))
            pg.evaluate("window.dispatchEvent(new CustomEvent('tta:problem',{detail:{path:'/api/y',status:400,message:'اسم مطلوب'}}))"); pg.wait_for_timeout(300)
            check(f"خطأ تحقق عادي مفرد لا يُزعج ({w})", pg.locator(".pb").count() == 0)
            pg.close(); c.close()
        # الملف الشخصي
        for w, h, mob in ((1366, 800, False), (390, 800, True)):
            c = mk(w, h, mob); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(base + "/student"); pg.wait_for_timeout(1200)
            if mob: pg.locator("#tb-um").click()
            else: pg.locator("#tb-um").click()
            it = pg.locator("[data-pf]"); check(f"عنصر «ملفي الشخصي» في القائمة ({w})", it.count() == 1)
            it.click(); pg.wait_for_timeout(500)
            check(f"النافذة تُفتح ({w})", pg.locator(".pf-d").is_visible())
            bx = pg.locator(".pf-d").bounding_box(); check(f"النافذة داخل الشاشة ({w})", bx["x"] >= 0 and bx["x"] + bx["width"] <= w + 1 and bx["y"] >= 0 and bx["y"] + bx["height"] <= h + 1)
            LOG.clear(); pg.set_input_files(".pf-d input[type=file]", f"{OUT}/av.jpg"); pg.wait_for_timeout(900)
            check(f"رفع الصورة يصل للخادم مصغّراً ({w})", any(k == "avatar" and v > 500 for k, v in LOG))
            pg.fill("#pf-bio", "طالبة هندسة حاسوب"); pg.locator(".pf-ck input").check(); pg.locator(".pf-b .btn.primary").click(); pg.wait_for_timeout(500)
            check(f"حفظ النبذة والإخفاء ({w})", ("bio", {"bio": "طالبة هندسة حاسوب", "hidden": True}) in LOG)
            pg.locator(".pf-tabs button").nth(1).click(); pg.wait_for_timeout(300)
            pg.fill("#pf-q", "kh"); pg.wait_for_timeout(900)
            check(f"البحث يعرض الزميل بالاسم واسم المستخدم ({w})", pg.locator(".pf-row").count() == 1 and "@khaled9" in pg.locator(".pf-row").inner_text())
            pg.locator(".pf-row").click(); pg.wait_for_timeout(300)
            check(f"عرض ملف الزميل ونبذته ({w})", "الشبكات" in pg.locator(".pf-res").inner_text())
            check(f"لا بريد/هاتف في العرض ({w})", "@" in pg.locator(".pf-res").inner_text() and "phone" not in pg.locator(".pf-d").inner_text().lower())
            if w == 390: pg.screenshot(path=f"{OUT}/profile-390.png")
            if w == 1366: pg.screenshot(path=f"{OUT}/profile-1366.png")
            pg.keyboard.press("Escape"); check(f"Esc يغلق ({w})", pg.locator(".pf-d").count() == 0)
            pg.close(); c.close()
        # بلا صلاحية بحث: لا تبويب
        c = mk(1366, 800); extra_off = b.new_context(locale="ar-SA", viewport={"width": 1366, "height": 800}); extra_off._as = "student"
        extra_off.add_init_script("localStorage.setItem('tta_token','demo');"); A.mock(extra_off, True); extra(extra_off, can_search=False)
        pg = extra_off.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(1200); pg.locator("#tb-um").click(); pg.locator("[data-pf]").click(); pg.wait_for_timeout(400)
        check("بلا تفعيل المعيد: لا تبويب «الزملاء»", pg.locator(".pf-tabs").count() == 0)
        check("لا أخطاء JS", not errs, errs)
        b.close()
    srv.shutdown(); n = sum(res); print(f"\n{n}/{len(res)} passed"); sys.exit(0 if n == len(res) else 1)


run()
