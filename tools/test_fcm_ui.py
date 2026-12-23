"""الواجهة: داخل التطبيق يُسجَّل رمز FCM بعد الدخول، ويُفكّ قبل الخروج؛ وخارج التطبيق لا يحدث شيء."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import urlparse
import shots as S, test_assistant_ui as A
from playwright.sync_api import sync_playwright
res = []
def ck(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "" if ok else i)
def run():
    srv, port = S.serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for app in (True, False):
            calls = []
            c = b.new_context(locale="ar-SA", user_agent="Mozilla/5.0 TTAApp" if app else None); c._as = "student"
            c.add_init_script("if(!sessionStorage.getItem('seeded')){sessionStorage.setItem('seeded','1');localStorage.setItem('tta_token','demo');}" + ("""
              window.flutter_inappwebview={callHandler:(n)=>Promise.resolve(n==='fcmToken'?'TOKEN_ABCDEFGHIJKLMNOPQRSTUVWXYZ':(n==='notifState'?'on':'granted'))};""" if app else ""))
            A.mock(c, True)
            def h(route):
                r = route.request; p = urlparse(r.url).path
                calls.append((p, r.post_data)); route.fulfill(status=200, content_type="application/json", body="{\"ok\":true}")
            c.route("**/api/fcm/**", h)
            pg = c.new_page(); pg.goto(base + "/student"); pg.wait_for_timeout(2600)
            reg = [x for x in calls if x[0] == "/api/fcm/register"]
            if app:
                ck("داخل التطبيق: تسجيل الرمز", len(reg) == 1 and "TOKEN_ABCDEFGHIJKLMNOPQRSTUVWXYZ" in (reg[0][1] or "") and '"android"' in (reg[0][1] or ""), calls)
                pg.evaluate("ACT.logout()"); pg.wait_for_timeout(1500)
                ck("داخل التطبيق: فك الرمز قبل الخروج", any(x[0] == "/api/fcm/unregister" for x in calls), calls)
                ck("تم مسح الجلسة", pg.evaluate("localStorage.getItem('tta_token')") is None)
            else:
                ck("خارج التطبيق: لا تسجيل", not reg, calls)
                pg.evaluate("ACT.logout()"); pg.wait_for_timeout(800)
                ck("خارج التطبيق: الخروج يعمل بلا فك", not any(x[0] == "/api/fcm/unregister" for x in calls) and pg.evaluate("localStorage.getItem('tta_token')") is None)
            c.close()
        b.close()
    print(f"{sum(res)}/{len(res)}"); srv.shutdown(); return all(res)
sys.exit(0 if run() else 1)
