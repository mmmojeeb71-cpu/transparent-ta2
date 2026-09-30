import smtplib
import threading
from email.message import EmailMessage
from . import config as C


def send_mail(to: str, subject: str, html: str):
    """إرسال البريد الإلكتروني بشكل مباشر عبر سيرفر SMTP."""
    if not C.SMTP_HOST or not C.SMTP_USER:
        raise RuntimeError("إعدادات البريد (SMTP) غير مضبوطة في ملف .env")
    
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["To"] = to
    msg["From"] = C.SMTP_FROM or C.SMTP_USER
    
    msg.set_content("يرجى فتح الرسالة في متصفح أو برنامج بريد يدعم عرض HTML.")
    msg.add_alternative(html, subtype="html")
    
    cls = smtplib.SMTP_SSL if C.SMTP_PORT == 465 else smtplib.SMTP
    with cls(C.SMTP_HOST, C.SMTP_PORT, timeout=30) as s:
        if C.SMTP_PORT != 465:
            s.starttls()
        s.login(C.SMTP_USER, C.SMTP_PASS)
        s.send_message(msg)


def mail_ready() -> bool:
    """التحقق من جاهزية إعدادات البريد."""
    return bool(C.SMTP_HOST and C.SMTP_USER)


def send_async(to: str, subject: str, html: str, on_fail=None):
    """إرسال البريد في خيط خلفي (Background Thread) لعدم تعطيل استجابة النظام."""
    if not to or not mail_ready():
        return

    def run():
        try:
            send_mail(to, subject, html)
        except Exception as e:  # noqa: BLE001
            print(f"[mail] فشل الإرسال إلى {to}: {e}")
            if on_fail:
                try:
                    on_fail(str(e)[:200])
                except Exception:  # noqa: BLE001
                    pass

    threading.Thread(target=run, daemon=True).start()


def send_templated_email_async(
    to: str,
    subject: str,
    recipient_name: str,
    body_content: str,
    action_url: str = "",
    action_text: str = "",
    on_fail=None
):
    """إرسال بريد إلكتروني خلفي مُنسق ومصمم بطابع فاخر متوافق مع هوية المنصة."""
    from .main import build_email_template

    formatted_html = build_email_template(
        title=subject,
        recipient_name=recipient_name,
        body_content=body_content,
        action_url=action_url,
        action_text=action_text
    )
    
    send_async(to=to, subject=subject, html=formatted_html, on_fail=on_fail)