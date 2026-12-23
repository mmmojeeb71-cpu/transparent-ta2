"""Firebase Cloud Messaging (HTTP v1) لتطبيق الجوال: يصل الإشعار والتطبيق مغلق تماماً.
الإعداد: متغير بيئة FCM_SERVICE_ACCOUNT (نص JSON الخاص بحساب الخدمة، أو base64 له) أو FCM_SERVICE_ACCOUNT_FILE (مسار ملف).
لا يُسجَّل المفتاح في أي مكان. بلا إعداد يبقى كل شيء يعمل (جرس المنصة وWeb Push) ويُبلَّغ بأن FCM غير مفعّل.
كل إشعار داخلي (Notification) يولّد دفعاً تلقائياً عبر حدث الجلسة أدناه، فلا حاجة لاستدعاء يدوي في كل موضع."""
import base64
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("tta.fcm")
_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_cache = {"tok": "", "exp": 0.0}
_lock = threading.Lock()


def account() -> dict:
    raw = os.environ.get("FCM_SERVICE_ACCOUNT", "").strip()
    try:
        if not raw and os.environ.get("FCM_SERVICE_ACCOUNT_FILE"):
            raw = open(os.environ["FCM_SERVICE_ACCOUNT_FILE"], encoding="utf-8").read()
        if raw and not raw.lstrip().startswith("{"):
            raw = base64.b64decode(raw).decode("utf-8")
        d = json.loads(raw) if raw else {}
    except Exception:                                    # noqa: BLE001
        return {}
    ok = d.get("type") == "service_account" and d.get("private_key") and d.get("client_email") and d.get("project_id")
    return d if ok else {}


def enabled() -> bool:
    return bool(account())


def status_text() -> str:
    return "مفعّل" if enabled() else "غير مفعّل — ينقص: FCM_SERVICE_ACCOUNT (حساب خدمة Firebase)"


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _jwt(acc: dict) -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    now = int(time.time())
    head = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps({"iss": acc["client_email"], "scope": _SCOPE, "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3000}).encode())
    key = serialization.load_pem_private_key(acc["private_key"].encode(), password=None)
    sig = key.sign(f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{head}.{body}.{_b64(sig)}"


def _access(acc: dict) -> str:
    with _lock:
        if _cache["tok"] and _cache["exp"] > time.time() + 60:
            return _cache["tok"]
        data = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": _jwt(acc)}).encode()
        with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=15) as r:
            j = json.loads(r.read().decode())
        _cache["tok"], _cache["exp"] = j["access_token"], time.time() + int(j.get("expires_in", 3000))
        return _cache["tok"]


def build(token: str, title: str, body: str, url: str, tag: str) -> dict:
    url = url if (url.startswith("/") and not url.startswith("//")) else "/student"
    return {"message": {
        "token": token,
        "notification": {"title": title[:80], "body": body[:180]},
        "data": {"url": url, "tag": tag or "tta"},
        "android": {"priority": "HIGH", "ttl": "86400s", "notification": {"channel_id": "tta_main", "tag": tag or "tta", "default_sound": True}},
        "apns": {"headers": {"apns-priority": "10"}, "payload": {"aps": {"sound": "default"}}},
    }}


def dead(code: int, text: str) -> bool:
    """هل الرمز منتهٍ/غير صالح فيُحذف؟"""
    return code == 404 or (code == 400 and ("UNREGISTERED" in text or "INVALID_ARGUMENT" in text)) or "UNREGISTERED" in text


def _send_one(acc: dict, access: str, token: str, payload: dict):
    req = urllib.request.Request(f"https://fcm.googleapis.com/v1/projects/{acc['project_id']}/messages:send",
                                 data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15).read()
        return 200, ""
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"").decode("utf-8", "ignore")[:400]
    except Exception as e:                               # noqa: BLE001
        return 0, type(e).__name__


def _send_all(items: list):
    """items: [(user_id, title, body, url, tag)] — يُرسل لكل أجهزة كل مستخدم، ويحذف الرموز المنتهية."""
    from .database import FcmToken, SessionLocal
    acc = account()
    if not acc or not items:
        return
    access = _access(acc)
    with SessionLocal() as db:
        by_user = {}
        for it in items:
            by_user.setdefault(it[0], []).append(it)
        uids = list(by_user)
        rows = []
        for i in range(0, len(uids), 500):
            rows += db.query(FcmToken).filter(FcmToken.user_id.in_(uids[i:i + 500])).all()
        jobs = [(r, build(r.token, it[1], it[2], it[3], it[4])) for r in rows for it in by_user.get(r.user_id, [])[-3:]]
        gone = []

        def run(j):
            r, payload = j
            code, text = _send_one(acc, access, r.token, payload)
            if dead(code, text):
                gone.append(r.id)
            elif code != 200:
                log.warning("fcm failed %s", code)
        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(run, jobs))
        if gone:
            db.query(FcmToken).filter(FcmToken.id.in_(set(gone))).delete(synchronize_session=False)
            db.commit()


def send_async(items: list):
    if not items or not enabled():
        return False

    def go():
        try:
            _send_all(items)
        except Exception as e:                           # noqa: BLE001
            log.warning("fcm thread error %s", type(e).__name__)
    threading.Thread(target=go, daemon=True).start()
    return True


def install_hooks():
    """يربط إنشاء أي Notification بالدفع بعد نجاح commit فقط (وليس عند التراجع)."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from .database import Notification

    @event.listens_for(Session, "after_flush")
    def _collect(session, ctx):                          # noqa: ANN001
        if not enabled():
            return
        for o in session.new:
            if isinstance(o, Notification) and o.user_id:
                session.info.setdefault("fcm_q", []).append((int(o.user_id), o.title or "", o.body or "", o.url or "/student", o.kind or "tta"))

    @event.listens_for(Session, "after_commit")
    def _go(session):                                    # noqa: ANN001
        q = session.info.pop("fcm_q", None)
        if q:
            send_async(q)

    @event.listens_for(Session, "after_rollback")
    def _drop(session):                                  # noqa: ANN001
        session.info.pop("fcm_q", None)
