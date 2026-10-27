"""قالب البريد المؤسسي AL-MUJEEB: حاوية 620px، متوافق مع الوضعين الفاتح والداكن، كتل بيانات معزولة قابلة للتحديد بنقرة.

ملاحظة تقنية: عملاء البريد (Gmail/Outlook/Apple Mail) يحجبون JavaScript، لذلك لا يمكن وضع زر نسخ حقيقي داخل الرسالة.
البديل المطبّق: كل قيمة حسّاسة داخل كتلة كود معزولة بخاصية user-select:all فيتحدد النص كاملاً بنقرة/لمسة واحدة.
الأنماط هنا مضمّنة (inline) عمداً لأن عملاء البريد لا يدعمون ملفات CSS خارجية.
"""
import html as _h
import re

from . import config as C

TECH = re.compile(r"^(https?://\S+|[\w.+-]+@[\w-]+(\.[\w-]+)+|\d{1,3}(\.\d{1,3}){3}(:\d+)?|[A-Za-z0-9_.:/#@%+=~-]+)$")
ACCENT = {"info": "#10b981", "verify": "#7c3aed", "danger": "#f43f5e"}
FONT = "'Segoe UI','Noto Sans Arabic','Noto Sans',Tahoma,Arial,sans-serif"
MONO = "ui-monospace,'Cascadia Mono',Consolas,Menlo,monospace"


def esc(x) -> str:
    return _h.escape("" if x is None else str(x))


def ltr(x) -> str:
    return f'<span dir="ltr" style="unicode-bidi:isolate;direction:ltr;display:inline-block">{esc(x)}</span>'


def val(x, force_ltr=False) -> str:
    s = "" if x is None else str(x)
    return ltr(s) if (force_ltr or (s and TECH.match(s) and any(c.isalnum() for c in s))) else esc(s)


def _rows(rows) -> str:
    out = []
    for r in rows:
        k, v = r[0], r[1]
        f = r[2] if len(r) > 2 else False
        out.append(
            '<tr><td class="tx-mute rl" style="padding:10px 0;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px;width:34%;vertical-align:top">'
            f'{esc(k)}</td><td class="tx rl" style="padding:10px 0;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:15px;font-weight:600;word-break:break-word">'
            f'{val(v, f)}</td></tr>')
    return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:0 0 8px">'
            + "".join(out) + "</table>")


def _codes(codes) -> str:
    out = []
    for label, value in codes:
        out.append(
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 14px">'
            f'<tr><td class="tx-mute" style="padding:0 0 6px;color:#475569;font-size:13px">{esc(label)}</td></tr>'
            '<tr><td class="code" style="background:#ecfdf5;border:1px solid #6ee7b7;border-radius:12px;padding:12px 14px;'
            f'font-family:{MONO};font-size:16px;line-height:1.5;color:#064e3b;direction:ltr;text-align:left;'
            'user-select:all;-webkit-user-select:all;-moz-user-select:all;word-break:break-all">'
            f'<span dir="ltr" style="user-select:all;-webkit-user-select:all;-moz-user-select:all">{esc(value)}</span></td></tr></table>')
    out.append('<p class="tx-mute" style="margin:0 0 6px;color:#475569;font-size:12.5px">'
               "لنسخ أي قيمة: المس القيمة أو انقر عليها نقرة واحدة فتُحدَّد كاملة، ثم اختر «نسخ».</p>")
    return "".join(out)


def _button(label, url) -> str:
    return ('<table role="presentation" cellpadding="0" cellspacing="0" style="margin:18px 0 6px"><tr>'
            '<td align="center" bgcolor="#10b981" style="border-radius:12px;background:#10b981">'
            f'<a href="{esc(url)}" style="display:inline-block;padding:14px 28px;font-family:{FONT};font-size:16px;font-weight:700;'
            f'color:#03140e;text-decoration:none;border-radius:12px">{esc(label)}</a></td></tr></table>')


def render(title, *, preheader="", intro="", rows=None, codes=None, button=None, note="", level="info") -> str:
    accent = ACCENT.get(level, ACCENT["info"])
    body = []
    if intro:
        body.append(f'<p class="tx" style="margin:0 0 16px;color:#0f172a;font-size:16px;line-height:1.8">{intro}</p>')
    if rows:
        body.append(_rows(rows))
    if codes:
        body.append(_codes(codes))
    if button:
        body.append(_button(*button))
    if note:
        body.append(f'<div class="note" style="margin:18px 0 0;padding:12px 14px;border-radius:12px;background:#f1f5f9;border-inline-start:4px solid {accent};'
                    f'color:#334155;font-size:14px;line-height:1.7">{note}</div>')
    pre = (f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;font-size:1px">{esc(preheader or title)}</div>')
    return f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark"><title>{esc(title)}</title>
<style>
:root{{color-scheme:light dark;supported-color-schemes:light dark}}
@media (prefers-color-scheme:dark){{
 .bg-page{{background:#030712!important}} .bg-card{{background:#090d16!important;border-color:#1f2a3a!important}}
 .tx{{color:#f1f5f9!important}} .tx-mute{{color:#b6c2d1!important}} .rl{{border-color:#1f2a3a!important}}
 .code{{background:#030712!important;border-color:#1f6f55!important;color:#6ee7b7!important}} .code span{{color:#6ee7b7!important}}
 .note{{background:#0f172a!important;color:#cbd5e1!important}} .seal{{background:#0f172a!important;color:#a7f3d0!important;border-color:#1f6f55!important}}
}}
@media (max-width:480px){{ .px{{padding-left:18px!important;padding-right:18px!important}} }}
</style></head>
<body class="bg-page" style="margin:0;padding:0;background:#eef2f6;font-family:{FONT}">{pre}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="bg-page" style="background:#eef2f6"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;width:100%">
<tr><td bgcolor="#10b981" style="background:#10b981;background-image:linear-gradient(135deg,#10b981 0%,#06b6d4 100%);border-radius:20px 20px 0 0;padding:26px 28px">
 <div style="font-family:{FONT};font-size:13px;font-weight:700;color:#03140e">AL-MUJEEB &nbsp;·&nbsp; المجيب</div>
 <div style="font-family:{FONT};font-size:24px;font-weight:800;color:#03140e;margin-top:4px">Transparent TA</div>
 <div style="font-family:{FONT};font-size:14px;color:#03140e;margin-top:2px">تحضير المعيد الشفاف</div></td></tr>
<tr><td class="bg-card px" style="background:#ffffff;border:1px solid #e2e8f0;border-top:0;border-radius:0 0 20px 20px;padding:26px 30px 30px;font-family:{FONT}">
 <div class="seal" style="display:inline-block;margin:0 0 16px;padding:5px 14px;border-radius:999px;border:1px solid #6ee7b7;background:#ecfdf5;color:#064e3b;font-size:12.5px;font-weight:700">🔒 رسالة مؤمّنة · لا تشارك بياناتك مع أحد</div>
 <h1 class="tx" style="margin:0 0 14px;color:#0f172a;font-size:21px;line-height:1.5;border-inline-start:5px solid {accent};padding-inline-start:12px">{esc(title)}</h1>
 {"".join(body)}
</td></tr>
<tr><td align="center" class="tx-mute" style="padding:16px 12px 0;color:#475569;font-size:12.5px;line-height:1.7;font-family:{FONT}">
 رسالة آلية من نظام Transparent TA · AL-MUJEEB Ecosystem<br>لا ترد على هذه الرسالة.</td></tr>
</table></td></tr></table></body></html>"""


def to_text(html: str) -> str:
    """نسخة نصية بسيطة من الرسالة (للعملاء الذين لا يعرضون HTML ولتقليل احتمال السبام)."""
    t = re.sub(r"(?is)<(style|head|script).*?</\1>", "", html)
    t = re.sub(r"(?i)<br\s*/?>|</(p|tr|h1|div|table)>", "\n", t)
    t = re.sub(r"(?i)</td>", "  ", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = _h.unescape(t)
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()
