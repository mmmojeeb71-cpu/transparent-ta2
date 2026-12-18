"""AI_MODEL بقائمة نماذج: الأول أساسي والبقية احتياطية؛ الانتقال عند 404/429/5xx فقط، واستراحة للفاشل، وبلا انتقال عند 401."""
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
F = []; calls = []
def ok(n, c, i=""): F.append(bool(c)); print(("PASS " if c else "FAIL ") + n, i)
class H(BaseHTTPRequestHandler):
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers["content-length"]))); m = b["model"]; calls.append(m)
        def send(code, body): s.send_response(code); s.send_header("content-type", "application/json"); s.end_headers(); s.wfile.write(json.dumps(body).encode())
        if s.headers.get("authorization") == "Bearer bad": return send(401, {"error": {"message": "Invalid API Key"}})
        if m == "gone": return send(404, {"error": {"message": "The model `gone` does not exist (model_not_found)"}})
        if m == "limited": return send(429, {"error": {"message": "Rate limit reached. Please try again in 90s"}})
        if m == "boom": return send(500, {"error": {"message": "oops"}})
        send(200, {"choices": [{"message": {"content": "رد من " + m}}]})
    def log_message(*a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(AI_PROVIDER="openai", AI_API_KEY="good", AI_BASE_URL=f"http://127.0.0.1:{srv.server_port}/v1")
os.environ.pop("AI_VISION_MODEL", None)
from app.ai import llm
ask = lambda: llm.complete("s", [{"role": "user", "content": "q"}])
os.environ["AI_MODEL"] = "gone, limited;boom\nokay | okay"
ok("تقسيم القائمة (فاصلة/منقوطة/سطر/شريط) بلا تكرار", llm.models() == ["gone", "limited", "boom", "okay"])
ok("model() يعيد الأول (توافق للخلف)", llm.model() == "gone")
ok("نموذج واحد بلا فواصل كما كان", (os.environ.update(AI_MODEL="solo") or llm.models()) == ["solo"])
os.environ["AI_MODEL"] = "gone,limited,boom,okay"; llm.COOL.clear(); calls.clear()
r = ask()
ok("الانتقال عبر 404 و429 و500 حتى النموذج السليم", r == "رد من okay" and calls[0] == "gone" and calls[-1] == "okay", calls)
ok("LAST يسجّل النموذج المستعمل والاحتياط", llm.LAST.get("model") == "okay" and llm.LAST.get("fallback") is True)
calls.clear(); r = ask()
ok("الفاشلون في استراحة: يُجرَّب السليم أولاً", r == "رد من okay" and calls == ["okay"], calls)
llm.COOL.clear(); os.environ["AI_MODEL"] = "okay,gone"; calls.clear(); r = ask()
ok("الأول سليم: لا انتقال", r == "رد من okay" and calls == ["okay"])
os.environ["AI_MODEL"] = "gone,boom"; llm.COOL.clear(); calls.clear()
try: ask(); fell = False
except llm.LLMError as e: fell = "http 500" in str(e) or "http 404" in str(e)
ok("فشل الجميع: يُرفع الخطأ", fell and calls == ["gone", "boom"] or fell and len(calls) >= 2, calls)
os.environ["AI_MODEL"] = "okay,gone"; os.environ["AI_API_KEY"] = "bad"; llm.COOL.clear(); calls.clear()
try: ask(); n401 = False
except llm.LLMError as e: n401 = "401" in str(e)
ok("401 لا ينتقل للتالي (المفتاح هو المشكلة)", n401 and calls == ["okay"], calls)
os.environ["AI_API_KEY"] = "good"; os.environ["AI_MODEL"] = "gone,okay"; os.environ["AI_VISION_MODEL"] = "limited,visok"; llm.COOL.clear(); calls.clear()
llm.complete("s", [{"role": "user", "content": "q"}], [{"media_type": "image/png", "b64": "AA"}])
ok("الصور: قائمة AI_VISION_MODEL بنفس القاعدة", calls[0] == "limited" and calls[-1] == "visok" and llm.models(True) == ["limited", "visok"], calls)
ok("status يعرض القائمة بلا مفاتيح", llm.status()["models"] == ["gone", "okay"] and "good" not in json.dumps(llm.status()))
ok("نصيحة 429 تذكر قائمة النماذج", "AI_MODEL" in llm._hint("http 429"))
n = sum(F); print(f"\n{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
