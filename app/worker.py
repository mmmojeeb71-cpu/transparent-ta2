"""العامل الخلفي (خيط واحد): طابور البريد + المزامنة التلقائية. شغّل عملية خادم واحدة فقط (بدون --workers)."""
import threading, time
from . import config as C
from .core import setting
from .database import Outbox, SessionLocal, now
from .mailer import MailError, mail_configured, send_mail
from .routers.sync import push_now

MAX_TRIES = 8


def process_outbox(limit=10):
    """يرسل الرسائل المعلّقة. يرجع (أُرسل، فشل). على اللابتوب: انقطاع الإنترنت لا يستهلك المحاولات."""
    if not mail_configured():
        return 0, 0
    sent = failed = 0
    with SessionLocal() as db:
        rows = db.query(Outbox).filter(Outbox.sent_at == None, Outbox.tries < MAX_TRIES).order_by(Outbox.id).limit(limit).all()   # noqa: E711
        for m in rows:
            try:
                send_mail(m.to_addr, m.subject, m.html)
                m.sent_at, m.html, m.last_error = now(), "", ""
                sent += 1
            except MailError as e:
                m.last_error = str(e)[:240]
                if e.offline:
                    db.commit()
                    break                                         # لا إنترنت: توقف وأعد المحاولة لاحقاً دون حرق المحاولات
                m.tries = MAX_TRIES if e.permanent else m.tries + 1
                failed += 1
            except Exception as e:                                # noqa: BLE001
                m.tries += 1
                m.last_error = str(e)[:240]
                failed += 1
            db.commit()
    return sent, failed


def _loop():
    tick = 0
    while True:
        try:
            process_outbox()
            tick += 1
            if C.MODE == "local" and C.CLOUD_URL:
                with SessionLocal() as db:
                    streak = int(setting(db, "sync_fail_streak") or 0)
                    due = tick % 4 == 0 if streak < 5 else tick % 40 == 0     # مع تكرار الفشل: محاولة كل 10 دقائق
                    if due and setting(db, "auto_sync") == "1":
                        push_now(db)
        except Exception:                                        # noqa: BLE001
            pass
        time.sleep(15)


def start():
    threading.Thread(target=_loop, daemon=True, name="tta-worker").start()
