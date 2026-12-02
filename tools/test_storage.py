"""اختبار مزوّدي التخزين بخادم Supabase وهمي محلي: الاختيار التلقائي، الحفظ/القراءة/الحذف، الرابط الموقّع، التحويل عند الفشل، الترحيل.
التشغيل: python3 tools/test_storage.py  (لا يحتاج حزماً خارجية)"""
import json, os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

OBJ, STATE = {}, {"fail": False, "bucket": False}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body=b"", ct="application/json"):
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def _auth(self):
        if STATE["fail"] or self.headers.get("Authorization") != "Bearer KEY":
            self._send(401, b'{"message":"bad key"}'); return False
        return True
    def do_POST(self):
        if not self._auth(): return
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)
        if self.path == "/storage/v1/bucket": STATE["bucket"] = True; return self._send(200, b"{}")
        if self.path.startswith("/storage/v1/object/sign/"):
            k = self.path[len("/storage/v1/object/sign/"):]; return self._send(200, json.dumps({"signedURL": f"/object/sign/{k}?token=T"}).encode())
        if self.path.startswith("/storage/v1/object/"):
            OBJ[self.path[len("/storage/v1/object/"):]] = body; return self._send(200, b'{"Key":"x"}')
        self._send(404)
    def do_GET(self):
        if not self._auth(): return
        k = self.path[len("/storage/v1/object/authenticated/"):]
        if k in OBJ: return self._send(200, OBJ[k], "application/octet-stream")
        self._send(400, b'{"statusCode":"404","error":"not_found"}')
    def do_DELETE(self):
        if not self._auth(): return
        OBJ.pop(self.path[len("/storage/v1/object/"):], None); self._send(200, b"{}")

srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
tmp = tempfile.mkdtemp()
os.environ.update(SUPABASE_URL="https://x.invalid", SUPABASE_SERVICE_KEY="KEY", SUPABASE_BUCKET="b1")
from app import config as C, storage as S
C.UPLOAD_DIR = __import__("pathlib").Path(tmp)
sb = S._ALL[0]; sb.url = f"http://127.0.0.1:{srv.server_port}"          # الوجهة الوهمية (http للاختبار فقط)
sb.configured = lambda: True
ok = 0
def t(n, c):
    global ok; assert c, n; ok += 1; print("✓", n)

st = S.status(retest=True)
t("Supabase يُختار تلقائياً كمزوّد أول", st["active"] == "supabase" and st["persistent"])
t("الحاوية أُنشئت تلقائياً", STATE["bucket"])
S.save("a.png", b"IMG1")
t("الحفظ ذهب إلى Supabase لا للقرص", any("a.png" in k for k in OBJ) and not (C.UPLOAD_DIR / "a.png").exists())
t("القراءة", S.read("a.png") == b"IMG1" and S.exists("a.png") and not S.exists("nope.png"))
u = S.signed_url("a.png", "صورة.png"); t("رابط موقّع مع اسم التنزيل", u and "token=T" in u and "download=" in u)
# ترحيل ملف محلي
(C.UPLOAD_DIR / "old.pdf").write_bytes(b"OLD"); S.migrate_local()
t("ترحيل ملف القرص المحلي إلى Supabase", S.read("old.pdf") == b"OLD" and any("old.pdf" in k for k in OBJ) and (C.UPLOAD_DIR / "old.pdf").exists())
# فشل المزوّد أثناء التشغيل ← تحويل للمحلي دون ضياع
STATE["fail"] = True; S.save("b.png", b"IMG2")
t("عند فشل Supabase يُحفظ محلياً تلقائياً", (C.UPLOAD_DIR / "b.png").exists() and S.status()["active"] == "local")
t("القراءة تجمع المصدرين (الملف القديم في Supabase متعذّر حالياً، المحلي متاح)", S.read("b.png") == b"IMG2")
STATE["fail"] = False; S._st["supabase"]["at"] = 0; S.refresh()
t("يعود Supabase تلقائياً بعد تعافيه", S.status()["active"] == "supabase")
S.delete("a.png"); t("الحذف", not S.exists("a.png"))
os.environ.pop("SUPABASE_URL")
print(f"\n✓ {ok} فحصاً نجح")
