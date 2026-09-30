import smtplib, threading
from email.message import EmailMessage
from . import config as C


def send_mail(to: str, subject: str, html: str):
    if not C.SMTP_HOST or not C.SMTP_USER:
        raise RuntimeError("إعدادات البريد (SMTP) غير مضبوطة في ملف .env")
    msg = EmailMessage()
    msg["Subject"], msg["To"] = subject, to
    msg["From"] = C.SMTP_FROM or C.SMTP_USER
    msg.set_content("افتح الرسالة بعارض يدعم HTML.")
    msg.add_alternative(html, subtype="html")
    cls = smtplib.SMTP_SSL if C.SMTP_PORT == 465 else smtplib.SMTP
    with cls(C.SMTP_HOST, C.SMTP_PORT, timeout=30) as s:
        if C.SMTP_PORT != 465:
            s.starttls()
        s.login(C.SMTP_USER, C.SMTP_PASS)
        s.send_message(msg)


def mail_ready() -> bool:
    return bool(C.SMTP_HOST and C.SMTP_USER)


def send_async(to: str, subject: str, html: str, on_fail=None):
    """إرسال في خيط منفصل حتى لا يتعطل النظام عند غياب الإنترنت (المعمل المحلي)."""
    if not to or not mail_ready():
        return

    def run():
        try:
            send_mail(to, subject, html)
        except Exception as e:                                   # noqa: BLE001
            print(f"[mail] فشل الإرسال إلى {to}: {e}")
            if on_fail:
                try:
                    on_fail(str(e)[:200])
                except Exception:                                # noqa: BLE001
                    pass
    threading.Thread(target=run, daemon=True).start()
