"""طبقة الذاكرة المؤقتة وتحديد المعدل: Redis عند ضبط REDIS_URL (مشتركة بين كل العمليات والخوادم)،
وإلا ذاكرة العملية (تكفي لعملية واحدة). أي عطل في Redis لا يُسقط الموقع: نرجع تلقائياً للذاكرة المحلية."""
import json
import threading
import time
from . import config as C

_r = None
_r_down_until = 0.0
_lock = threading.Lock()
_mem: dict = {}          # key -> (exp, value)
_win: dict = {}          # key -> [timestamps] (تحديد معدل محلي منزلق)


def _redis():
    global _r, _r_down_until
    if not C.REDIS_URL or time.time() < _r_down_until:
        return None
    if _r is None:
        try:
            import redis                                   # noqa: PLC0415
            _r = redis.Redis.from_url(C.REDIS_URL, socket_timeout=0.4, socket_connect_timeout=0.6, decode_responses=True,
                                      health_check_interval=30)
            _r.ping()
        except Exception:                                  # noqa: BLE001
            _r = None
            _r_down_until = time.time() + 20               # لا نعيد المحاولة كل طلب
            return None
    return _r


def _down():
    global _r, _r_down_until
    _r, _r_down_until = None, time.time() + 20


def backend() -> str:
    return "redis" if _redis() else "memory"


def get(key: str):
    r = _redis()
    if r:
        try:
            v = r.get("c:" + key)
            return json.loads(v) if v is not None else None
        except Exception:                                  # noqa: BLE001
            _down()
    hit = _mem.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    return None


def put(key: str, value, ttl: int = 5):
    r = _redis()
    if r:
        try:
            r.setex("c:" + key, max(1, int(ttl)), json.dumps(value, default=str))
            return
        except Exception:                                  # noqa: BLE001
            _down()
    with _lock:
        _mem[key] = (time.time() + ttl, value)
        if len(_mem) > 20000:
            t = time.time()
            for k in [k for k, v in _mem.items() if v[0] < t]:
                _mem.pop(k, None)


def drop(key: str):
    r = _redis()
    if r:
        try:
            r.delete("c:" + key)
        except Exception:                                  # noqa: BLE001
            _down()
    _mem.pop(key, None)


def hit(key: str, limit: int, window: int) -> bool:
    """يسجّل محاولة ويرجع True إن كانت ضمن الحد. على Redis: نافذة ثابتة ذرية (INCR+EXPIRE) مشتركة بين الخوادم."""
    r = _redis()
    if r:
        try:
            k = f"rl:{key}:{int(time.time() // window)}"
            p = r.pipeline()
            p.incr(k)
            p.expire(k, window + 1)
            n = p.execute()[0]
            return n <= limit
        except Exception:                                  # noqa: BLE001
            _down()
    t = time.time()
    with _lock:
        arr = [x for x in _win.get(key, []) if t - x < window]
        if len(arr) >= limit:
            _win[key] = arr
            return False
        arr.append(t)
        _win[key] = arr
        if len(_win) > 30000:
            for k in [k for k, v in _win.items() if not v or t - v[-1] > 3600]:
                _win.pop(k, None)
    return True


def lock(name: str, ttl: int = 600) -> bool:
    """قفل موزّع بسيط (لمنع تشغيل نسخة احتياطية أو مهمة من أكثر من خادم في الوقت نفسه)."""
    r = _redis()
    if r:
        try:
            return bool(r.set("lk:" + name, "1", nx=True, ex=ttl))
        except Exception:                                  # noqa: BLE001
            _down()
    with _lock:
        hit_ = _mem.get("lk:" + name)
        if hit_ and hit_[0] > time.time():
            return False
        _mem["lk:" + name] = (time.time() + ttl, 1)
        return True


def unlock(name: str):
    r = _redis()
    if r:
        try:
            r.delete("lk:" + name)
        except Exception:                                  # noqa: BLE001
            _down()
    _mem.pop("lk:" + name, None)
