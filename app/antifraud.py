"""منطق منع الغش النقي (بلا قاعدة بيانات): رمز التحضير المتغيّر، تقدير الخطر، وكشف تشابه الإجابات الخاطئة."""
import hashlib
import hmac
import time

STEP = 30                      # الرمز يتغير كل 30 ثانية


def totp_code(secret: str, t: float | None = None, offset: int = 0, digits: int = 4) -> str:
    c = int((time.time() if t is None else t) // STEP) + offset
    mac = hmac.new(secret.encode(), str(c).encode(), hashlib.sha256).digest()
    return str(int.from_bytes(mac[:4], "big") % (10 ** digits)).zfill(digits)


def code_ok(secret: str, given: str, t: float | None = None) -> bool:
    """مقبول: الرمز الحالي أو السابق (يعطي الطالب فسحة زمن الكتابة)."""
    g = (given or "").strip()
    if len(g) != 4 or not g.isdigit():
        return False
    return any(hmac.compare_digest(totp_code(secret, t, -o), g) for o in (0, 1))


def code_left(t: float | None = None) -> int:
    return STEP - int((time.time() if t is None else t) % STEP)


def fast_ratio(log: list, min_ms: int = 1200) -> float:
    """نسبة الإجابات الصادرة بسرعة غير بشرية. log: [[pos, key, t_ms], ...] مرتبة بالزمن."""
    if len(log) < 5:
        return 0.0
    prev, fast = 0, 0
    for item in log:
        t = int(item[2])
        if t - prev < min_ms:
            fast += 1
        prev = t
    return fast / len(log)


def risk(violations=0, gaps=0, fast=0.0, tab_switches=0, blocked=0, ip_changes=0, fp_changed=0, similar=0) -> dict:
    """درجة خطر من 0 إلى 100 مع أسباب مقروءة. المخالفات الصريحة أثقل من المؤشرات الضعيفة."""
    parts = [
        ("مخالفات مغادرة/تبديل نافذة", min(40, violations * 12)),
        ("انقطاعات في اتصال الكويز", min(18, gaps * 6)),
        ("إجابات أسرع من القدرة البشرية", round(min(20, fast * 40)) if fast >= 0.4 else 0),
        ("فتح الكويز في أكثر من تبويب", min(20, tab_switches * 10)),
        ("محاولات نسخ/لصق/اختصارات محظورة", min(12, blocked * 3)),
        ("تغيّر عنوان IP أثناء الكويز", min(12, ip_changes * 6)),
        ("تغيّر بصمة الجهاز", 10 if fp_changed else 0),
        ("تشابه إجابات خاطئة مع زميل", min(30, similar * 8)),
    ]
    flags = [{"why": w, "pts": p} for w, p in parts if p > 0]
    score = min(100, sum(p for _, p in parts))
    return {"score": score, "level": "high" if score >= 50 else "medium" if score >= 25 else "low", "flags": flags}


def similar_pairs(items: list[dict], min_shared: int = 3, min_ratio: float = 0.6, limit: int = 30) -> list[dict]:
    """items: [{id, name, wrong: {qi: k}, at: seconds, ip}] -> أزواج بإجابات خاطئة متطابقة بشكل غير معتاد.
    الإجابة الخاطئة المتطابقة على خيار واحد بعينه (من بين عدة خيارات خاطئة) هي أقوى مؤشر على النقل."""
    out = []
    n = len(items)
    for i in range(n):
        a = items[i]
        if len(a["wrong"]) < min_shared:
            continue
        for j in range(i + 1, n):
            b = items[j]
            if len(b["wrong"]) < min_shared:
                continue
            shared = sum(1 for q, k in a["wrong"].items() if b["wrong"].get(q) == k)
            if shared < min_shared:
                continue
            ratio = shared / min(len(a["wrong"]), len(b["wrong"]))
            if ratio < min_ratio:
                continue
            close = abs(a.get("at", 0) - b.get("at", 0)) <= 90
            same_ip = bool(a.get("ip") and a.get("ip") == b.get("ip"))
            out.append({"a": a["id"], "b": b["id"], "a_name": a["name"], "b_name": b["name"], "shared": shared,
                        "ratio": round(100 * ratio), "close_submit": close, "same_ip": same_ip,
                        "score": shared + (2 if close else 0) + (3 if same_ip else 0)})
    out.sort(key=lambda r: (-r["score"], -r["ratio"]))
    return out[:limit]
