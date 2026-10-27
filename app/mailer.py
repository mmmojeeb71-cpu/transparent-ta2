import json, smtplib, socket, urllib.error, urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from . import config as C
from .emailtpl import to_text


def provider() -> str:
    if C.BREVO_API_KEY and C.MAIL_FROM_EMAIL:
        return "brevo"
    if C.SMTP_HOST and C.SMTP_USER and C.SMTP_PASS:
        return "smtp"
    return "none"


def mail_configured() -> bool:
    return provider() != "none"


class MailError(RuntimeError):
    """خطأ بريد بصياغة عربية مفهومة. permanent=True: لا فائدة من إعادة المحاولة قبل تعديل الإعدادات."""

    def __init__(self, msg, permanent=False, offline=False):
        super().__init__(msg)
        self.permanent, self.offline = permanent, offline


def _brevo(to, subject, html):
    body = json.dumps({"sender": {"name": C.MAIL_FROM_NAME, "email": C.MAIL_FROM_EMAIL}, "to": [{"email": to}],
                       "subject": subject, "htmlContent": html, "textContent": to_text(html)}).encode()
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", body, method="POST",
                                 headers={"api-key": C.BREVO_API_KEY, "Content-Type": "application/json",
                                          "accept": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8", "ignore")).get("message", "")
        except Exception:                                        # noqa: BLE001
            detail = ""
        if e.code in (401, 403):
            raise MailError(f"Brevo رفض المفتاح ({e.code}): تأكد من BREVO_API_KEY (مفتاح API وليس مفتاح SMTP). {detail}", True)
        if e.code == 400:
            raise MailError(f"Brevo رفض الطلب (400): غالباً MAIL_FROM_EMAIL غير موثّق كمرسل في حساب Brevo. {detail}", True)
        if e.code == 429:
            raise MailError("Brevo: تم تجاوز الحد اليومي للإرسال (300 رسالة في الخطة المجانية). ستُستأنف الرسائل تلقائياً غداً", False, offline=True)
        raise MailError(f"Brevo HTTP {e.code}: {detail}", False)
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as e:
        raise MailError("لا يوجد اتصال بخدمة البريد: " + str(getattr(e, "reason", e))[:120], offline=True)


def _smtp(to, subject, html):
    msg = EmailMessage()
    msg["Subject"], msg["To"] = subject, to
    msg["From"] = C.SMTP_FROM or formataddr((C.MAIL_FROM_NAME, C.SMTP_USER))
    msg.set_content(to_text(html))
    msg.add_alternative(html, subtype="html")
    try:
        cls = smtplib.SMTP_SSL if C.SMTP_PORT == 465 else smtplib.SMTP
        with cls(C.SMTP_HOST, C.SMTP_PORT, timeout=15) as s:
            if C.SMTP_PORT != 465:
                s.starttls()
            s.login(C.SMTP_USER, C.SMTP_PASS)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("فشل تسجيل الدخول إلى SMTP: استخدم App Password من Google (16 حرفاً) وليس كلمة سر Gmail، "
                        "وتأكد أن SMTP_USER هو نفس بريد الحساب", True)
    except smtplib.SMTPRecipientsRefused:
        raise MailError("عنوان المستلم مرفوض", True)
    except smtplib.SMTPException as e:
        raise MailError("خطأ SMTP: " + str(e)[:150])
    except (socket.timeout, TimeoutError, OSError) as e:
        extra = " (Render المجاني يحجب منافذ SMTP؛ استخدم Brevo)" if C.MODE == "cloud" else ""
        raise MailError("تعذّر الاتصال بخادم SMTP: " + str(e)[:100] + extra, permanent=(C.MODE == "cloud"), offline=(C.MODE == "local"))


def send_mail(to: str, subject: str, html: str):
    p = provider()
    if p == "brevo":
        return _brevo(to, subject, html)
    if p == "smtp":
        return _smtp(to, subject, html)
    raise MailError("إعدادات البريد غير مضبوطة (BREVO_API_KEY + MAIL_FROM_EMAIL أو SMTP_*)", True)
