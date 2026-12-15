"""يلتقط لقطات حقيقية من واجهات المنصة (الكود الفعلي) ببيانات توضيحية وهمية. الاستخدام: python3 tools/shots.py out_dir"""
import http.server, json, os, re, socketserver, sys, threading
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(__file__))
import shots_fixtures as F

ROOT = os.path.join(os.path.dirname(__file__), "..", "static")
PAGES = {"/super": "super.html", "/support": "support.html", "/": "landing.html", "/welcome": "landing.html", "/login": "login.html", "/admin": "admin.html", "/student": "student.html", "/institutions": "institution.html", "/join": "join.html", "/org": "org.html", "/backups": "backups.html", "/billing": "billing.html", "/support": "support.html"}

class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path); p = u.path
        f = PAGES.get(p)
        if f is None and p.startswith("/static/"): f = p[len("/static/"):]
        if f is None: self.send_response(404); self.end_headers(); return
        fp = os.path.join(ROOT, f)
        if not os.path.isfile(fp): self.send_response(404); self.end_headers(); return
        data = open(fp, "rb").read()
        if f.endswith((".html", ".js", ".css")): data = data.replace(b"__V__", b"x").replace(b"__ORIGIN__", b"")
        ct = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "png": "image/png", "webp": "image/webp", "svg": "image/svg+xml", "ico": "image/x-icon"}.get(f.rsplit(".", 1)[-1], "application/octet-stream")
        self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(data)

def serve():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]

def make_ctx(b, port, **kw):
    ctx = b.new_context(locale="ar-SA", **kw)
    ctx.add_init_script("localStorage.setItem('tta_token','demo');")
    def handler(route):
        r = route.request; u = urlparse(r.url)
        if u.path.startswith("/api/"):
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            q["_as"] = ctx._as if hasattr(ctx, "_as") else ""
            route.fulfill(status=200, content_type="application/json", body=json.dumps(F.reply(r.method, u.path, q), ensure_ascii=False))
        elif u.hostname not in ("127.0.0.1", "localhost"):
            route.abort()
        else:
            route.continue_()
    ctx.route("**/*", handler)
    return ctx

if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    srv, port = serve(); base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errs = []
        def shot(name, url, w=1366, h=800, role="admin", theme="light", prep=None, full=False, scale=2, mobile=False, clip=None):
            kw = {"viewport": {"width": w, "height": h}, "device_scale_factor": scale}
            if mobile: kw.update(is_mobile=True, has_touch=True)
            ctx = make_ctx(b, port, **kw); ctx._as = role
            ctx.add_init_script(f"localStorage.setItem('tta_theme','{theme}');")
            pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append((name, str(e))))
            pg.goto(base + url); pg.wait_for_timeout(1200)
            if prep: prep(pg)
            pg.wait_for_timeout(500)
            pg.screenshot(path=f"{out}/{name}.png", full_page=full, clip=clip)
            ctx.close()
        mode = sys.argv[2] if len(sys.argv) > 2 else "all"
        exec(open(os.path.join(os.path.dirname(__file__), "shots_plan.py"), encoding="utf-8").read())
        b.close()
    print("page errors:", errs)
