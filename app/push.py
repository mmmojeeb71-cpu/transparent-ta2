"""إشعارات الجوال (Web Push / VAPID). تعمل فقط إذا ضُبط VAPID_PUBLIC_KEY و VAPID_PRIVATE_KEY وتوفرت حزمة pywebpush؛
وإلا تبقى إشعارات المنصة الداخلية تعمل ويُبلَّغ المعيد بأن الجوال غير مفعّل (لا ادّعاء كاذب).
الإرسال في خيط خلفي بجلسته الخاصة كي لا يبطئ الطلب، وتُحذف الاشتراكات المنتهية (404/410) تلقائياً."""
import json
import logging
import os
import threading

log = logging.getLogger("tta.push")


def vapid() -> dict:
    pub, prv = os.environ.get("VAPID_PUBLIC_KEY", "").strip(), os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    try:
        import pywebpush  # noqa: F401
        lib = True
    except Exception:                                     # noqa: BLE001
        lib = False
    return {"public": pub, "private": prv, "subject": os.environ.get("VAPID_SUBJECT", "mailto:admin@example.com"), "lib": lib,
            "enabled": bool(pub and prv and lib)}


def status_text() -> str:
    v = vapid()
    if v["enabled"]:
        return "مفعّل"
    miss = [n for n, ok in (("VAPID_PUBLIC_KEY", v["public"]), ("VAPID_PRIVATE_KEY", v["private"]), ("حزمة pywebpush", v["lib"])) if not ok]
    return "غير مفعّل — ينقص: " + "، ".join(miss)


def _send_all(user_ids: list, payload: dict):
    from .database import PushSub, SessionLocal
    v = vapid()
    if not v["enabled"] or not user_ids:
        return
    from pywebpush import WebPushException, webpush
    data = json.dumps(payload, ensure_ascii=False)
    with SessionLocal() as db:
        subs = []
        for i in range(0, len(user_ids), 500):
            subs += db.query(PushSub).filter(PushSub.user_id.in_(user_ids[i:i + 500])).all()
        dead = []
        for s in subs:
            try:
                webpush(subscription_info={"endpoint": s.endpoint, "keys": {"p256dh": s.p256dh, "auth": s.auth}}, data=data,
                        vapid_private_key=v["private"], vapid_claims={"sub": v["subject"]}, ttl=86400)
            except WebPushException as e:
                code = getattr(getattr(e, "response", None), "status_code", 0)
                if code in (404, 410):
                    dead.append(s.id)
                else:
                    log.warning("push failed %s", code)
            except Exception as e:                       # noqa: BLE001
                log.warning("push error %s", type(e).__name__)
        if dead:
            db.query(PushSub).filter(PushSub.id.in_(dead)).delete(synchronize_session=False)
            db.commit()


def push_users(user_ids, title: str, body: str = "", url: str = "/student", tag: str = ""):
    """يرسل في الخلفية ولا يرفع استثناء أبداً. يعيد True إن جُدول الإرسال."""
    ids = list(dict.fromkeys(int(i) for i in user_ids if i))
    if not ids or not vapid()["enabled"]:
        return False
    payload = {"title": title[:80], "body": body[:180], "url": url if (url.startswith("/") and not url.startswith("//")) else "/student", "tag": tag or "tta"}
    threading.Thread(target=lambda: _safe(ids, payload), daemon=True).start()
    return True


def _safe(ids, payload):
    try:
        _send_all(ids, payload)
    except Exception as e:                                # noqa: BLE001
        log.warning("push thread error %s", type(e).__name__)
