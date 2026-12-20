"""v10.9.2: تصنيف أخطاء النماذج، تجاوز القائمة من اللوحة، التحويل، سجل المحاولات، تنبيه فشل الكل، اختبار نموذج منفرد."""
import importlib.util, os, sys, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("llm", Path(__file__).resolve().parent.parent / "app" / "ai" / "llm.py")
L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
ok = bad = 0
def chk(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)
def run():
    os.environ.update(AI_PROVIDER="openai", AI_API_KEY="x", AI_MODEL="a,b")
    chk("env models", L.models() == ["a", "b"])
    for e, k in (("http 429: Rate limit reached ... tokens per day (TPD)", "quota"), ("http 429: Rate limit reached for requests", "rate"), ("TimeoutError: timed out", "timeout"),
                 ("http 503: x", "server"), ("http 404: model not found", "model"), ("http 400: The model `x` has been decommissioned", "model"),
                 ("http 401: bad key", "auth"), ("http 403: 1010", "auth"), ("weird", "other"), ("URLError: <urlopen error>", "server")):
        chk("classify " + k, L.classify(e) == k)
    L.set_override({"models": ["z", "a"], "vision": None, "timeout": 12, "cool": 5})
    chk("override order", L.models() == ["z", "a"] and L._timeout() == 12.0)
    L.set_override({"models": [], "timeout": 1000, "cool": "x"})
    chk("empty/invalid override falls back to env", L.models() == ["a", "b"] and L._timeout() == L.TIMEOUT and L.OVERRIDE["cool"] is None)
    L.set_override({"models": ["m1", "m2", "m3"], "cool": 5})
    ev = []; L.HOOK = ev.append; L.COOL.clear(); L.STATS.clear()
    calls = []
    def fake(p, mdl, system, messages, imgs, mt):
        calls.append(mdl)
        if mdl == "m1": raise L.LLMError("http 429: Rate limit reached tokens per day")
        if mdl == "m2": raise L.LLMError("http 401: bad key")
        return "ok"
    L._complete_with = fake
    try: L.complete("s", [{"role": "user", "content": "q"}]); chk("auth error stops chain", False)
    except L.LLMError: chk("auth error stops chain", calls == ["m1", "m2"])
    chk("events logged with kinds", [(e["model"], e["ok"], e["kind"]) for e in ev] == [("m1", False, "quota"), ("m2", False, "auth")])
    chk("no all_failed on auth stop", not any(e.get("all_failed") for e in ev))
    chk("m1 cooled by override secs", 0 < L.COOL["m1"] - time.time() <= 5.5)
    ev.clear(); calls.clear(); L.COOL.clear()
    def fake2(p, mdl, system, messages, imgs, mt):
        calls.append(mdl)
        if mdl in ("m1", "m2"): raise L.LLMError("http 503: down")
        return "fine"
    L._complete_with = fake2
    chk("falls back to third", L.complete("s", [{"role": "user", "content": "q"}]) == "fine" and calls == ["m1", "m2", "m3"])
    chk("success has pos 2", ev[-1]["ok"] and ev[-1]["pos"] == 2)
    ev.clear(); calls.clear(); L.COOL.clear()
    L._complete_with = lambda *a: (_ for _ in ()).throw(L.LLMError("http 503: down"))
    try: L.complete("s", [{"role": "user", "content": "q"}])
    except L.LLMError: pass
    af = [e for e in ev if e.get("all_failed")]
    chk("all-failed event once", len(af) == 1 and af[0]["tried"] == 3)
    chk("stats counted", L.STATS["m1"]["fail"] >= 1 and L.STATS["m1"]["last_kind"] == "server")
    L.HOOK = lambda e: 1 / 0
    L.COOL.clear(); L._complete_with = lambda *a: "fine"
    chk("hook failure never breaks a request", L.complete("s", [{"role": "user", "content": "q"}]) == "fine")
    L.HOOK = None
    r = L.test_model("m1"); chk("test_model ok", r["ok"] and r["model"] == "m1" and "m1" not in L.COOL)
    L._complete_with = lambda *a: (_ for _ in ()).throw(L.LLMError("http 404: model not found gsk_ABCDEFGH12345678"))
    r = L.test_model("zz"); chk("test_model classifies + masks key", (not r["ok"]) and r["kind"] == "model" and "gsk_ABCDEFGH" not in r["error"])
    # LOADER يُستدعى بحد أدنى 30 ثانية
    n = []; L.LOADER = lambda: n.append(1) or {"models": ["q"]}; L._NEXT_LOAD["t"] = 0; L._complete_with = lambda *a: "fine"
    L.complete("s", [{"role": "user", "content": "q"}]); L.complete("s", [{"role": "user", "content": "q"}])
    chk("loader throttled", len(n) == 1 and L.models() == ["q"])
    L.LOADER = lambda: (_ for _ in ()).throw(RuntimeError("db down")); L._NEXT_LOAD["t"] = 0
    chk("loader failure ignored", L.complete("s", [{"role": "user", "content": "q"}]) == "fine")
    print(f"{ok}/{ok+bad}"); return bad == 0
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
