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


COOL: dict = {}                                            # نموذج ← وقت انتهاء الاستراحة بعد 429/تعطل (ثوانٍ epoch)
COOL_SEC = 60

# ── إدارة النماذج من لوحة المدير (v10.9.2): ترتيب/تفعيل/مهلة تُخزَّن في قاعدة البيانات وتتغلّب على AI_MODEL
OVERRIDE = {"models": None, "vision": None, "timeout": None, "cool": None}     # None = استخدم البيئة
LOADER = None                                              # callable() → dict من الإعدادات (يضبطه الراوتر)؛ يُستدعى كل ≤ 30 ثانية
HOOK = None                                                # callable(event: dict) لتسجيل كل محاولة (بلا محتوى رسائل)
STATS: dict = {}                                           # نموذج ← {ok, fail, last_kind, last_ms, last_at} (للعملية الحالية)
_NEXT_LOAD = {"t": 0.0}
ERR_KINDS = ("quota", "rate", "timeout", "server", "model", "auth", "other")


def classify(err: str) -> str:
    """نوع الخطأ: نفاد الحصة | تجاوز المعدل | مهلة | خطأ خادم | نموذج غير متاح | مصادقة | غير ذلك."""
    e = (err or "").lower()
    if "http 401" in e or "http 403" in e:
        return "auth"
    if "http 429" in e:
        return "quota" if re.search(r"quota|exceeded your|billing|insufficient|per day|daily|tokens per day|tpd", e) else "rate"
    if "timeout" in e or "timed out" in e:
        return "timeout"
    if "http 404" in e or ("http 400" in e and ("model" in e or "decommission" in e or "not support" in e)):
        return "model"
    if "http 5" in e or "urlerror" in e or "connection" in e:
        return "server"
    return "other"


def set_override(d: dict) -> None:
    """يطبّق إعدادات اللوحة: models/vision قوائم أسماء مفعّلة بالترتيب (أو None للبيئة)، timeout بالثواني، cool بالثواني."""
    def lst(v):
        return [x for x in (v or []) if isinstance(x, str) and x.strip()] if isinstance(v, list) else None
    OVERRIDE["models"] = lst(d.get("models")) or None
    OVERRIDE["vision"] = lst(d.get("vision")) or None
    for k, lo, hi in (("timeout", 3, 90), ("cool", 5, 900)):
        try:
            v = float(d.get(k))
            OVERRIDE[k] = v if lo <= v <= hi else None
        except (TypeError, ValueError):
            OVERRIDE[k] = None


def _timeout() -> float:
    return OVERRIDE["timeout"] or TIMEOUT


def _reload() -> None:
    if LOADER and time.time() >= _NEXT_LOAD["t"]:
        _NEXT_LOAD["t"] = time.time() + 30
        try:
            d = LOADER()
            if isinstance(d, dict):
                set_override(d)
        except Exception:                                  # noqa: BLE001
            pass


def _emit(ev: dict) -> None:
    st = STATS.setdefault(ev.get("model", "?"), {"ok": 0, "fail": 0, "last_kind": "", "last_ms": 0, "last_at": 0})
    st["ok" if ev.get("ok") else "fail"] += 1
    st.update(last_kind=ev.get("kind", ""), last_ms=ev.get("ms", 0), last_at=int(time.time()))
    if HOOK:
        try:
            HOOK(ev)
        except Exception:                                  # noqa: BLE001
            pass


def _split(v: str) -> list:
    """AI_MODEL قد يحوي عدة نماذج مفصولة بفاصلة أو فاصلة منقوطة أو سطر جديد: الأول أساسي والبقية احتياطية بالترتيب."""
    out = []
    for x in re.split(r"[,;\n|]+", v or ""):
        x = x.strip()
        if x and x not in out:
            out.append(x)
    return out


def models(vision: bool = False) -> list:
    """قائمة النماذج بترتيب التجربة. الصور: AI_VISION_MODEL إن وُجد (قد يكون قائمة) وإلا AI_MODEL."""
    if vision:
        if OVERRIDE["vision"]:
            return list(OVERRIDE["vision"])
        v = _split(os.environ.get("AI_VISION_MODEL", ""))
        if v:
            return v
    elif OVERRIDE["models"]:
        return list(OVERRIDE["models"])
    d = "claude-haiku-5-5" if provider() == "anthropic" else "gpt-4o-mini"
    return _split(os.environ.get("AI_MODEL", "")) or [d]


def model(vision: bool = False) -> str:
    return models(vision)[0]


def _order(vision: bool = False) -> list:
    """النماذج الجاهزة أولاً؛ ما في استراحة يُؤجَّل إلى آخر القائمة (لا يُستبعد نهائياً: قد يكون الوحيد)."""
    t = time.time(); ms = models(vision)
    return [m for m in ms if COOL.get(m, 0) <= t] + [m for m in ms if COOL.get(m, 0) > t]


def _fallbackable(err: str) -> bool:
    """أخطاء النموذج/الحصة/الخادم تستحق تجربة النموذج التالي؛ المفتاح الخاطئ (401/403) أو الطلب السيئ لا."""
    e = (err or "").lower()
    if "http 401" in e or "http 403" in e:
        return False
    if "http 404" in e or "http 429" in e or "http 5" in e or "timeout" in e or "urlerror" in e or "timed out" in e:
        return True
    return "http 400" in e and ("model" in e or "not support" in e or "decommission" in e)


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
    return {"provider": p, "model": model() if p != "none" else "", "models": models() if p != "none" else [], "configured": p != "none", "vision": vision_ok(), "host": host,
            "vision_model": os.environ.get("AI_VISION_MODEL", "").strip(), "last": dict(LAST)}


def _retry_after(body: str, header) -> "float | None":
    """مدة الانتظار التي يطلبها المزوّد عند 429 (من الرأس أو من نص الرسالة «try again in 29.34s»)."""
    try:
        if header:
            return float(header)
    except (TypeError, ValueError):
        pass
    m = re.search(r"try again in\s+([\d.]+)\s*(ms|s|m)\b", body or "", re.I)
    if not m:
        return None
    v = float(m.group(1))
    return v / 1000 if m.group(2).lower() == "ms" else v * 60 if m.group(2).lower() == "m" else v


def _extra(base: str, mdl: str) -> dict:
    """معاملات خاصة بالمزوّد: نماذج Qwen3 على Groq تفكّر افتراضياً فتستهلك حد الإخراج (OTPM) قبل الجواب؛ نطلب الوضع المباشر."""
    if "groq.com" in base and "qwen3" in (mdl or "").lower() and os.environ.get("AI_REASONING", "none") != "default":
        return {"reasoning_effort": "none"}
    return {}


def _cap(base: str, max_tokens: int) -> int:
    """سقف الإخراج: AI_MAX_TOKENS إن ضُبط؛ وعلى Groq المجاني نخفضه كي لا يتجاوز حد الدقيقة (يُحجز المطلوب كاملاً)."""
    try:
        env = int(os.environ.get("AI_MAX_TOKENS", "0"))
    except ValueError:
        env = 0
    if env > 0:
        return env
    return min(max_tokens, 450) if "groq.com" in base else max_tokens


def _post(url: str, headers: dict, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    last = None
    for attempt in range(2):                                   # إعادة محاولة واحدة عند 5xx/انتهاء المهلة
        # User-Agent صريح: Cloudflare (أمام Groq وغيره) يحظر «Python-urllib» الافتراضي برد 403/1010
        req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", "accept": "application/json", "user-agent": "TransparentTA/10 (+assistant)", **headers}, method="POST")
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=_timeout()) as r:
                out = json.loads(r.read().decode())
                LAST.update(ok=True, at=int(time.time()), error="", ms=int((time.time() - t0) * 1000))
                return out
        except urllib.error.HTTPError as e:
            try:
                raw_body = e.read().decode("utf-8", "ignore")
            except Exception:                                  # noqa: BLE001
                raw_body = ""
            body = mask(raw_body)
            last = LLMError(f"http {e.code}: {body}")
            if e.code == 429:
                w = _retry_after(raw_body, e.headers.get("retry-after") if e.headers else None)
                if attempt == 0 and w is not None and w <= 8:
                    time.sleep(w + 0.3)
                    continue
                break
            if e.code < 500:
                break
        except Exception as e:                                 # noqa: BLE001
            last = LLMError(type(e).__name__ + ": " + mask(str(e)))
    LAST.update(ok=False, at=int(time.time()), error=str(last), ms=0)
    raise last or LLMError("failed")


def complete(system: str, messages: list, image=None, max_tokens: int = 900) -> str:
    """messages: [{role:'user'|'assistant', content:str}] ; image: {media_type, b64} للرسالة الأخيرة (في الذاكرة فقط، لا تُخزَّن).
    عدة نماذج في AI_MODEL: يجرّب بالترتيب؛ عند 429/404/5xx/انتهاء المهلة ينتقل للتالي ويضع الفاشل في استراحة دقيقة."""
    p = provider()
    if p == "none":
        raise LLMError("no provider")
    _reload()
    imgs = [image] if isinstance(image, dict) else list(image or [])           # صورة واحدة أو عدة صور
    last_err = None
    order = _order(bool(imgs))
    for i, mdl in enumerate(order):
        t0 = time.time()
        try:
            out = _complete_with(p, mdl, system, messages, imgs, max_tokens)
            LAST.update(model=mdl, fallback=i > 0)
            _emit({"model": mdl, "ok": True, "ms": int((time.time() - t0) * 1000), "kind": "", "pos": i, "vision": bool(imgs)})
            return out
        except LLMError as e:
            last_err = e
            kind = classify(str(e))
            _emit({"model": mdl, "ok": False, "ms": int((time.time() - t0) * 1000), "kind": kind, "pos": i, "vision": bool(imgs)})
            if i + 1 < len(order) and _fallbackable(str(e)):
                COOL[mdl] = time.time() + (OVERRIDE["cool"] or COOL_SEC)
                continue
            if i + 1 >= len(order) and _fallbackable(str(e)):
                _emit({"model": "*", "ok": False, "all_failed": True, "ms": 0, "kind": kind, "pos": i, "vision": bool(imgs), "tried": len(order)})
            raise
    raise last_err or LLMError("failed")


def test_model(name: str, vision: bool = False) -> dict:
    """يختبر نموذجاً واحداً بعينه دون تحويل تلقائي ودون التأثير على الاستراحة (لمدير المنصة)."""
    p = provider()
    if p == "none":
        return {"ok": False, "model": name, "error": "لا مزوّد مضبوط", "kind": "other", "ms": 0}
    t0 = time.time()
    try:
        img = [{"media_type": "image/png", "b64": b64(_red_png())}] if vision else []
        q = "ما لون هذه الصورة؟" if vision else "قل: جاهز"
        txt = _complete_with(p, name, "أجب بكلمة واحدة.", [{"role": "user", "content": q}], img, 30)
        return {"ok": True, "model": name, "ms": int((time.time() - t0) * 1000), "reply": mask(txt)[:60], "kind": ""}
    except Exception as e:                                 # noqa: BLE001
        return {"ok": False, "model": name, "ms": int((time.time() - t0) * 1000), "error": mask(str(e)), "kind": classify(str(e)), "hint": _hint(str(e))}


def _complete_with(p: str, mdl: str, system: str, messages: list, imgs: list, max_tokens: int) -> str:
    if p == "anthropic":
        msgs = [dict(m) for m in messages]
        if imgs and msgs and msgs[-1]["role"] == "user":
            msgs[-1]["content"] = [{"type": "image", "source": {"type": "base64", "media_type": i["media_type"], "data": i["b64"]}} for i in imgs] + \
                                  [{"type": "text", "text": msgs[-1]["content"]}]
        r = _post("https://api.anthropic.com/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                  {"model": mdl, "max_tokens": max_tokens, "system": system, "messages": msgs})
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()
    base = os.environ.get("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    msgs = [{"role": "system", "content": system}] + [dict(m) for m in messages]
    if imgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]}] + \
                              [{"type": "image_url", "image_url": {"url": f"data:{i['media_type']};base64,{i['b64']}"}} for i in imgs]
    payload = {"model": mdl, "max_tokens": _cap(base, max_tokens), "messages": msgs, **_extra(base, mdl)}
    hdr = {"authorization": "Bearer " + os.environ.get("AI_API_KEY", "")}
    try:
        r = _post(base + "/chat/completions", hdr, payload)
    except LLMError as e:
        # المزوّد لا يعرف المعامل الإضافي: أعد المحاولة بدونه
        if "http 400" in str(e) and "reasoning" in str(e).lower() and "reasoning_effort" in payload:
            payload.pop("reasoning_effort")
            r = _post(base + "/chat/completions", hdr, payload)
        else:
            raise
    txt = (r["choices"][0]["message"]["content"] or "").strip()
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()   # نماذج التفكير قد تُرجع وسم think


def _red_png(n: int = 48) -> bytes:
    import struct
    import zlib
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * n for _ in range(n))
    def ch(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def ping_vision() -> dict:
    """اختبار تحليل الصور بصورة حمراء صغيرة مولَّدة محلياً (لا بيانات مستخدمين)."""
    t0 = time.time()
    st = {k: v for k, v in status().items() if k != "last"}
    if not vision_ok():
        return {"ok": False, "ms": 0, "error": "لا نموذج رؤية مضبوط", "hint": "اضبط AI_VISION_MODEL على نموذج يدعم الصور (مثل qwen/qwen3.8-27b على Groq).", **st}
    try:
        txt = complete("أجب بكلمة واحدة بالعربية.", [{"role": "user", "content": "ما لون هذه الصورة؟"}], {"media_type": "image/png", "b64": b64(_red_png())}, 30)
        return {"ok": True, "ms": int((time.time() - t0) * 1000), "reply": mask(txt)[:80], "model": model(True), **st}
    except Exception as e:                                     # noqa: BLE001
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "error": mask(str(e)), "hint": _hint(str(e)), "model": model(True), **st}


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
        return "تجاوزت حد الطلبات/الرموز عند المزوّد (الخطة المجانية على Groq محدودة جداً): انتظر دقيقة أو ارفع الخطة، أو ضع أكثر من نموذج في AI_MODEL مفصولة بفاصلة (يُجرَّب التالي تلقائياً)."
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
