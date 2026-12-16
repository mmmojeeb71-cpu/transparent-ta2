"""طبقة مزوّد النموذج اللغوي (من الخادم فقط؛ المفاتيح من البيئة، لا تصل للواجهة). تبديل المزود بمتغيرات البيئة دون لمس الواجهة.
  AI_PROVIDER = anthropic | openai | none   (الافتراضي: anthropic إن وُجد ANTHROPIC_API_KEY، وإلا openai إن وُجد AI_API_KEY، وإلا none)
  anthropic: ANTHROPIC_API_KEY, AI_MODEL (افتراضي claude-haiku-5-5)
  openai (أي خدمة متوافقة): AI_BASE_URL (افتراضي https://api.openai.com/v1), AI_API_KEY, AI_MODEL
عند none: يعمل المساعد بوضع «المعرفة المباشرة» (يعرض مقاطع الدليل المسترجعة) دون توليد لغوي، ولا يدّعي غير ذلك."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

TIMEOUT = float(os.environ.get("AI_TIMEOUT", "25"))


class LLMError(Exception):
    pass


def provider() -> str:
    p = os.environ.get("AI_PROVIDER", "").strip().lower()
    if p in ("anthropic", "openai", "none"):
        return p
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("AI_API_KEY"):
        return "openai"
    return "none"


LAST = {"ok": None, "at": 0, "error": "", "ms": 0}               # آخر نتيجة اتصال (للتشخيص في لوحة المدير؛ بلا مفاتيح)
_KEYRE = re.compile(r"(gsk_|sk-|sk_|key[-_=: ]+)[A-Za-z0-9_\-]{8,}", re.I)


def mask(s: str) -> str:
    return _KEYRE.sub("[مفتاح محجوب]", s or "")[:300]


def model(vision: bool = False) -> str:
    if vision and os.environ.get("AI_VISION_MODEL", "").strip():
        return os.environ["AI_VISION_MODEL"].strip()
    return os.environ.get("AI_MODEL", "claude-haiku-5-5" if provider() == "anthropic" else "gpt-4o-mini")


def vision_ok() -> bool:
    """هل يمكن تحليل الصور فعلاً؟ anthropic: نعم. متوافق مع OpenAI: فقط إن حُدّد AI_VISION_MODEL أو كان المزوّد OpenAI نفسه."""
    p = provider()
    if p == "anthropic":
        return True
    if p == "openai":
        return bool(os.environ.get("AI_VISION_MODEL", "").strip()) or "api.openai.com" in os.environ.get("AI_BASE_URL", "https://api.openai.com/v1")
    return False


def status() -> dict:
    p = provider()
    host = re.sub(r"^https?://", "", os.environ.get("AI_BASE_URL", "")).split("/")[0] if p == "openai" else ("api.anthropic.com" if p == "anthropic" else "")
    return {"provider": p, "model": model() if p != "none" else "", "configured": p != "none", "vision": vision_ok(), "host": host,
            "vision_model": os.environ.get("AI_VISION_MODEL", "").strip(), "last": dict(LAST)}


def _post(url: str, headers: dict, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    last = None
    for attempt in range(2):                                   # إعادة محاولة واحدة عند 5xx/انتهاء المهلة
        # User-Agent صريح: Cloudflare (أمام Groq وغيره) يحظر «Python-urllib» الافتراضي برد 403/1010
        req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", "accept": "application/json", "user-agent": "TransparentTA/10 (+assistant)", **headers}, method="POST")
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                out = json.loads(r.read().decode())
                LAST.update(ok=True, at=int(time.time()), error="", ms=int((time.time() - t0) * 1000))
                return out
        except urllib.error.HTTPError as e:
            try:
                body = mask(e.read().decode("utf-8", "ignore"))
            except Exception:                                  # noqa: BLE001
                body = ""
            last = LLMError(f"http {e.code}: {body}")
            if e.code < 500 and e.code != 429:
                break
        except Exception as e:                                 # noqa: BLE001
            last = LLMError(type(e).__name__ + ": " + mask(str(e)))
    LAST.update(ok=False, at=int(time.time()), error=str(last), ms=0)
    raise last or LLMError("failed")


def complete(system: str, messages: list, image=None, max_tokens: int = 900) -> str:
    """messages: [{role:'user'|'assistant', content:str}] ; image: {media_type, b64} للرسالة الأخيرة (في الذاكرة فقط، لا تُخزَّن)."""
    p = provider()
    if p == "none":
        raise LLMError("no provider")
    imgs = [image] if isinstance(image, dict) else list(image or [])           # صورة واحدة أو عدة صور
    if p == "anthropic":
        msgs = [dict(m) for m in messages]
        if imgs and msgs and msgs[-1]["role"] == "user":
            msgs[-1]["content"] = [{"type": "image", "source": {"type": "base64", "media_type": i["media_type"], "data": i["b64"]}} for i in imgs] + \
                                  [{"type": "text", "text": msgs[-1]["content"]}]
        r = _post("https://api.anthropic.com/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                  {"model": model(), "max_tokens": max_tokens, "system": system, "messages": msgs})
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()
    base = os.environ.get("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    msgs = [{"role": "system", "content": system}] + [dict(m) for m in messages]
    if imgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]}] + \
                              [{"type": "image_url", "image_url": {"url": f"data:{i['media_type']};base64,{i['b64']}"}} for i in imgs]
    r = _post(base + "/chat/completions", {"authorization": "Bearer " + os.environ.get("AI_API_KEY", "")},
              {"model": model(bool(imgs)), "max_tokens": max_tokens, "messages": msgs})
    return (r["choices"][0]["message"]["content"] or "").strip()


def ping() -> dict:
    """اختبار اتصال صغير لمدير المنصة: يعيد السبب الدقيق عند الفشل (محجوب المفاتيح)."""
    t0 = time.time()
    try:
        txt = complete("أجب بكلمة واحدة فقط.", [{"role": "user", "content": "قل: جاهز"}], None, 20)
        return {"ok": True, "ms": int((time.time() - t0) * 1000), "reply": mask(txt)[:80], **{k: v for k, v in status().items() if k != "last"}}
    except Exception as e:                                     # noqa: BLE001
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "error": mask(str(e)), "hint": _hint(str(e)), **{k: v for k, v in status().items() if k != "last"}}


def _hint(err: str) -> str:
    e = err.lower()
    if "http 401" in e or "invalid api key" in e:
        return "المفتاح مرفوض: تأكد أن AI_API_KEY منسوخ كاملاً بلا مسافات، وأنه لم يُلغَ في لوحة المزوّد."
    if "http 403" in e or "1010" in e:
        return "المزوّد رفض الطلب (403): غالباً حماية Cloudflare أو منطقة/صلاحية المفتاح. جرّب مفتاحاً جديداً."
    if "http 404" in e:
        return "العنوان أو اسم النموذج غير صحيح: تحقق من AI_BASE_URL (يجب أن ينتهي بـ /v1) ومن AI_MODEL."
    if "http 400" in e and "model" in e:
        return "اسم النموذج غير مقبول عند المزوّد: انسخه حرفياً من صفحة النماذج لديه."
    if "http 429" in e:
        return "تجاوزت حد الطلبات المجاني عند المزوّد: انتظر قليلاً أو ارفع الخطة."
    if "timeout" in e or "urlerror" in e or "name or service" in e:
        return "تعذّر الوصول للمزوّد من الخادم: تحقق من AI_BASE_URL ومن أن الخدمة تعمل."
    if "no provider" in e:
        return "لا مزوّد مضبوط: أضف AI_API_KEY (أو ANTHROPIC_API_KEY)."
    return "راجع الرسالة أعلاه."


def sniff_image(raw: bytes):
    """نوع الصورة من البايتات (لا نثق بالامتداد/النوع المُرسل). يعيد media_type أو None."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()
