"""طبقة مزوّد النموذج اللغوي (من الخادم فقط؛ المفاتيح من البيئة، لا تصل للواجهة). تبديل المزود بمتغيرات البيئة دون لمس الواجهة.
  AI_PROVIDER = anthropic | openai | none   (الافتراضي: anthropic إن وُجد ANTHROPIC_API_KEY، وإلا openai إن وُجد AI_API_KEY، وإلا none)
  anthropic: ANTHROPIC_API_KEY, AI_MODEL (افتراضي claude-haiku-5-5)
  openai (أي خدمة متوافقة): AI_BASE_URL (افتراضي https://api.openai.com/v1), AI_API_KEY, AI_MODEL
عند none: يعمل المساعد بوضع «المعرفة المباشرة» (يعرض مقاطع الدليل المسترجعة) دون توليد لغوي، ولا يدّعي غير ذلك."""
import base64
import json
import os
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


def model() -> str:
    return os.environ.get("AI_MODEL", "claude-haiku-5-5" if provider() == "anthropic" else "gpt-4o-mini")


def status() -> dict:
    p = provider()
    return {"provider": p, "model": model() if p != "none" else "", "configured": p != "none", "vision": p != "none"}


def _post(url: str, headers: dict, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    last = None
    for attempt in range(2):                                   # إعادة محاولة واحدة عند 5xx/انتهاء المهلة
        req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", **headers}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            last = LLMError(f"http {e.code}")
            if e.code < 500 and e.code != 429:
                break
        except Exception as e:                                 # noqa: BLE001
            last = LLMError(type(e).__name__)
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
              {"model": model(), "max_tokens": max_tokens, "messages": msgs})
    return (r["choices"][0]["message"]["content"] or "").strip()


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
