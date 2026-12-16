"""طبقة المزوّد بخادم HTTP وهمي: ترويسة User-Agent (حظر Cloudflare لـ Python-urllib)، حجب المفاتيح من رسائل الخطأ، نصائح التشخيص، دعم الصور، ونطاق الإجابة."""
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
F = []; seen = {}
def ok(n, c): F.append(bool(c)); print(("PASS " if c else "FAIL ") + n)
class H(BaseHTTPRequestHandler):
    def do_POST(s):
        seen["ua"] = s.headers.get("user-agent", ""); seen["auth"] = s.headers.get("authorization"); seen["path"] = s.path
        seen["body"] = json.loads(s.rfile.read(int(s.headers["content-length"])))
        if seen["auth"] == "Bearer bad":
            s.send_response(401); s.end_headers(); s.wfile.write(b'{"error":{"message":"Invalid API Key gsk_ABCDEFGH12345678"}}'); return
        if seen["ua"].startswith("Python-urllib"):
            s.send_response(403); s.end_headers(); s.wfile.write(b"error code: 1010"); return
        s.send_response(200); s.send_header("content-type", "application/json"); s.end_headers(); s.wfile.write(json.dumps({"choices": [{"message": {"content": "جاهز"}}]}).encode())
    def log_message(*a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(AI_PROVIDER="openai", AI_API_KEY="good", AI_BASE_URL=f"http://127.0.0.1:{srv.server_port}/openai/v1", AI_MODEL="llama-3.3-70b-versatile")
os.environ.pop("AI_VISION_MODEL", None)
from app.ai import engine, llm
r = llm.ping()
ok("اتصال ناجح عبر /chat/completions", r["ok"] and seen["path"] == "/openai/v1/chat/completions")
ok("User-Agent ليس Python-urllib", not seen["ua"].startswith("Python-urllib") and "TransparentTA" in seen["ua"])
ok("نموذج نصي فقط ← الصور غير مدعومة (بصدق)", r["vision"] is False)
os.environ["AI_API_KEY"] = "bad"; r = llm.ping()
ok("خطأ 401 يظهر مع حجب المفتاح من الرسالة", (not r["ok"]) and "gsk_ABCDEFGH" not in r["error"] and "401" in r["error"])
ok("نصيحة تشخيص مناسبة للمفتاح المرفوض", "المفتاح مرفوض" in r["hint"])
ok("last يحفظ الخطأ للوحة المدير", llm.status()["last"]["ok"] is False)
os.environ["AI_VISION_MODEL"] = "meta-llama/llama-4-scout-17b-16e-instruct"; os.environ["AI_API_KEY"] = "good"
ok("مع AI_VISION_MODEL تُدعم الصور ويُستخدم نموذجها للصور فقط", llm.vision_ok() and llm.model(True).endswith("scout-17b-16e-instruct") and llm.model(False) == "llama-3.3-70b-versatile")
llm.complete("s", [{"role": "user", "content": "ما هذا"}], [{"media_type": "image/png", "b64": "AA"}])
ok("طلب الصور يذهب بنموذج الرؤية وبصيغة image_url", seen["body"]["model"].endswith("scout-17b-16e-instruct") and seen["body"]["messages"][-1]["content"][1]["type"] == "image_url")
for e, h in (("http 403: error code: 1010", "403"), ("http 404", "AI_BASE_URL"), ("http 429", "حد الطلبات"), ("URLError: Name or service", "تعذّر الوصول")):
    ok(f"نصيحة: {e[:20]}", h in llm._hint(e))
o = engine.system_prompt("طالب", {"student"}, True, "detailed", "ar", "/s", [], [], True); p = engine.system_prompt("طالب", {"student"}, True, "detailed", "ar", "/s", [], [], False)
ok("نطاق حر: لا اعتذار عن الأسئلة الخارجية", "أي موضوع" in o and "[[scope:out]] ثم" not in o)
ok("نطاق مقيّد: علامة الاعتذار موجودة", "[[scope:out]] ثم" in p)
ok("حماية المحتوى الضار باقية في النطاق الحر", "محتوى جنسياً أو عنيفاً" in o)

# ---- v10.3.2: حدود Groq، وضع qwen المباشر، اختبار الرؤية ----
ok("Groq: reasoning_effort=none لـ qwen3", llm._extra("https://api.groq.com/openai/v1", "qwen/qwen3.8-27b") == {"reasoning_effort": "none"})
ok("لا معاملات إضافية لـ llama أو لمزوّد آخر", llm._extra("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile") == {} and llm._extra("https://api.openai.com/v1", "qwen3") == {})
os.environ.pop("AI_MAX_TOKENS", None)
ok("سقف الإخراج 450 على Groq و900 عند غيره", llm._cap("https://api.groq.com/openai/v1", 900) == 450 and llm._cap("https://api.openai.com/v1", 900) == 900)
os.environ["AI_MAX_TOKENS"] = "600"; ok("AI_MAX_TOKENS يتغلب", llm._cap("https://api.groq.com/openai/v1", 900) == 600); os.environ.pop("AI_MAX_TOKENS")
ok("قراءة مدة 429 من النص", llm._retry_after("Please try again in 29.34s.", None) == 29.34 and abs(llm._retry_after("try again in 500ms", None) - 0.5) < 1e-9 and llm._retry_after("x", "3") == 3.0 and llm._retry_after("x", None) is None)
png = llm._red_png(); ok("صورة الاختبار PNG صالحة", llm.sniff_image(png) == "image/png" and len(png) < 400)
os.environ["AI_VISION_MODEL"] = ""; ok("ping_vision بلا نموذج رؤية يشرح السبب", (not llm.ping_vision()["ok"]) and "AI_VISION_MODEL" in llm.ping_vision()["hint"])
n = sum(F); print(f"\n{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
