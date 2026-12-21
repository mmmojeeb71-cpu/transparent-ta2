"""منطق بوت تيليجرام الصرف (بلا شبكة ولا قاعدة بيانات) — قابل للاختبار منفصلاً.
القواعد: محادثات خاصة فقط • الأوامر من القائمة البيضاء • الرد لا يتجاوز 4096 حرفاً • نص المستخدم لا يُفسَّر HTML."""
import hashlib
import hmac
import re
import secrets

COMMANDS = ("start", "help", "account", "materials", "notifications", "ask", "reset", "unlink")
LINK_TTL_MIN = 10
MAX_TEXT = 1500
TG_LIMIT = 4096


def new_token() -> str:
    return "L" + secrets.token_urlsafe(24)               # تبدأ بحرف: start payload في تيليجرام يقبل [A-Za-z0-9_-] حتى 64


def token_hash(t: str) -> str:
    return hashlib.sha256(("tg:" + t).encode()).hexdigest()


def valid_token_shape(t: str) -> bool:
    return bool(re.fullmatch(r"L[A-Za-z0-9_-]{20,60}", t or ""))


def webhook_secret(env_secret: str, bot_token: str, app_secret: str) -> str:
    """سر الـ webhook: من البيئة إن وُجد وإلا مشتق (HMAC) من رمز البوت وسر التطبيق. يطابق [A-Za-z0-9_-]{1,256}."""
    if env_secret and re.fullmatch(r"[A-Za-z0-9_-]{16,256}", env_secret):
        return env_secret
    return hmac.new((app_secret or "x").encode(), ("tg-webhook:" + (bot_token or "")).encode(), hashlib.sha256).hexdigest()


def secret_ok(got: str, want: str) -> bool:
    return bool(got) and bool(want) and hmac.compare_digest(got.encode(), want.encode())


def parse_update(upd: dict):
    """يُرجع (chat_id, text) لرسالة نصية في محادثة خاصة، وإلا None (مجموعات/قنوات/وسائط تُتجاهل)."""
    if not isinstance(upd, dict):
        return None
    m = upd.get("message")
    if not isinstance(m, dict):
        return None
    ch = m.get("chat") or {}
    if ch.get("type") != "private" or not isinstance(ch.get("id"), int):
        return None
    t = m.get("text")
    if not isinstance(t, str) or not t.strip():
        return ch["id"], ""                                # رسالة غير نصية: نرد برسالة توضيح
    return ch["id"], t.strip()[:4000]


def parse_command(text: str, bot_username: str = ""):
    """('ask', 'نص') للنص الحر، أو (cmd, arg). أمر مجهول → ('unknown','')."""
    if not text.startswith("/"):
        return "ask", text
    head, _, arg = text.partition(" ")
    name, _, target = head[1:].partition("@")
    if target and bot_username and target.lower() != bot_username.lower().lstrip("@"):
        return "ignore", ""                                # أمر موجّه لبوت آخر
    name = name.lower()
    return (name, arg.strip()) if name in COMMANDS else ("unknown", "")


def esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def chunks(text: str, limit: int = TG_LIMIT):
    text = text or ""
    out = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut if cut > limit // 2 else limit
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text:
        out.append(text)
    return out


def md_to_html(t: str) -> str:
    """تحويل آمن لتنسيق الذكاء (**غامق** و`شيفرة`) إلى HTML تيليجرام بعد تهريب كل شيء."""
    t = esc(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
    return t


def fmt_materials(rows, base: str, limit: int = 8) -> str:
    if not rows:
        return "لا توجد مواد متاحة لك حالياً."
    icon = {"file": "📄", "youtube": "🎬", "link": "🔗"}
    lines = ["<b>أحدث المواد</b>"]
    for m in rows[:limit]:
        sub = f" — {esc(m.get('subject') or '')}" if m.get("subject") else ""
        lines.append(f"{icon.get(m.get('kind'), '•')} {esc(m.get('title') or '')}{sub}")
    lines.append(f"\nللتنزيل والتفاصيل افتح المنصة: {esc(base)}")
    return "\n".join(lines)


def fmt_notifications(d, limit: int = 5) -> str:
    rows = (d or {}).get("rows") or []
    if not rows:
        return "لا توجد إشعارات غير مقروءة."
    lines = [f"<b>إشعارات غير مقروءة ({int((d or {}).get('unread', len(rows)))})</b>"]
    for n in rows[:limit]:
        lines.append(f"• <b>{esc(n.get('title') or '')}</b>\n{esc((n.get('body') or '')[:200])}\n<i>{esc(n.get('at') or '')}</i>")
    return "\n\n".join([lines[0], *lines[1:]]) if len(lines) > 1 else lines[0]


HELP = ("<b>أوامر البوت</b>\n/account — بيانات حسابك\n/materials — أحدث المواد\n/notifications — الإشعارات غير المقروءة\n"
        "/ask سؤالك — اسأل المساعد (أو اكتب سؤالك مباشرة)\n/reset — بدء محادثة جديدة مع المساعد\n/unlink — فك ربط هذا الحساب\n/help — هذه القائمة")
NOT_LINKED = ("هذا البوت مرتبط بحسابك في المنصة. لربطه: افتح المنصة ← قائمة الحساب ← «ربط تيليجرام»، ثم اضغط الرابط الذي يظهر لك.")
