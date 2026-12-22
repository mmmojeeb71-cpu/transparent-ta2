"""بوت تيليجرام (نفس بوت إرسال الملفات TG_BOT_TOKEN وwebhook واحد: /api/tg/webhook/{secret} في bulk_students يحوّل الرسائل هنا): نفس المساعد الذكي (مع القائمة الاحتياطية للنماذج) بعد ربط الحساب برمز لمرة واحدة.
الأمان: سرّ webhook في المسار (يتحقق منه bulk_students) • محادثات خاصة فقط • الربط برمز عشوائي 10 دقائق مخزَّن مجزّأً • لا ربط لمدير النظام •
الصلاحيات نفسها صلاحيات الحساب على المنصة (نفس دوال المسارات) • المفاتيح من البيئة فقط."""
import json
import secrets
import urllib.error
import urllib.request
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import config as C
from .. import telegram_rules as T
from ..core import (client, current, get_db, inst_id_for, inst_suspended, log, rate, setting, set_setting, super_only, tenant_of)
from ..database import AiConv, TelegramLink, TelegramLinkToken, User, now
from ..site import base as site_base

router = APIRouter()
LINKABLE = ("student", "admin")                           # المعيد والطالب فقط؛ مدير النظام لا يُربط (حسابه الأعلى صلاحية)


_UN: dict = {}                                            # اسم البوت المُجلَب من getMe (يُخزَّن في الذاكرة)


def configured() -> bool:
    """يكفي TG_BOT_TOKEN؛ اسم المستخدم اختياري (يُجلب تلقائياً من getMe إن لم يُضبط TG_BOT_USERNAME)."""
    return bool(C.TG_BOT_TOKEN)


def bot_username() -> str:
    if C.TG_BOT_USERNAME:
        return C.TG_BOT_USERNAME
    if not _UN.get("v") and C.TG_BOT_TOKEN:
        try:
            _UN["v"] = ((_api("getMe", {}, 8).get("result") or {}).get("username") or "").strip()
        except Exception:                                                    # noqa: BLE001
            return ""
    return _UN.get("v", "")


def _api(method: str, payload: dict, timeout: int = 12) -> dict:
    req = urllib.request.Request(f"https://api.telegram.org/bot{C.TG_BOT_TOKEN}/{method}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:                  # noqa: S310  مضيف ثابت https
        return json.loads(r.read().decode() or "{}")


def _send(chat_id, html: str) -> None:
    """يرسل ردّاً (مقسَّماً). أي فشل شبكة يُبتلع: لا يجوز أن يفشل الـ webhook فيعيد تيليجرام المحاولة بلا نهاية."""
    for part in T.chunks(html):
        try:
            _api("sendMessage", {"chat_id": chat_id, "text": part, "parse_mode": "HTML", "disable_web_page_preview": True})
        except Exception:                                                    # noqa: BLE001
            return


def _enabled(db) -> bool:
    return configured() and setting(db, "telegram_enabled", None) != "0"


# ───────── من جهة المستخدم (الواجهة)
@router.get("/api/telegram/status")
def status(u: User = Depends(current), db: Session = Depends(get_db)):
    ln = db.query(TelegramLink).filter(TelegramLink.user_id == u.id).first()
    return {"available": _enabled(db), "linkable": u.role in LINKABLE, "bot": bot_username() if configured() else "",
            "linked": bool(ln), "since": ln.created_at.strftime("%Y-%m-%d") if ln else ""}


@router.post("/api/telegram/link")
def link_start(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    if not _enabled(db):
        raise HTTPException(503, "بوت تيليجرام غير مفعّل حالياً")
    if u.role not in LINKABLE:
        raise HTTPException(403, "ربط تيليجرام متاح للطالب والمعيد فقط")
    rate(f"tgl:{u.id}", 5, 3600, "طلبات ربط كثيرة، حاول لاحقاً")
    db.query(TelegramLinkToken).filter(TelegramLinkToken.user_id == u.id, TelegramLinkToken.used_at == None).delete(synchronize_session=False)  # noqa: E711
    tok = T.new_token()
    db.add(TelegramLinkToken(token_hash=T.token_hash(tok), user_id=u.id, expires_at=now() + timedelta(minutes=T.LINK_TTL_MIN)))
    db.commit()
    un = bot_username()
    if not un:
        raise HTTPException(503, "تعذّر معرفة اسم البوت من تيليجرام. تحقق من TG_BOT_TOKEN أو اضبط TG_BOT_USERNAME")
    return {"url": f"https://t.me/{un}?start={tok}", "minutes": T.LINK_TTL_MIN}


@router.delete("/api/telegram/link")
def link_remove(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    n = db.query(TelegramLink).filter(TelegramLink.user_id == u.id).delete(synchronize_session=False)
    db.query(TelegramLinkToken).filter(TelegramLinkToken.user_id == u.id, TelegramLinkToken.used_at == None).delete(synchronize_session=False)  # noqa: E711
    db.commit()
    if n:
        log(db, "telegram_unlink", "info", u, detail="من المنصة", request=request)
    return {"ok": True, "was_linked": bool(n)}


# ───────── من جهة مدير النظام
@router.get("/api/super/telegram")
def super_info(request: Request, db: Session = Depends(get_db), _=Depends(super_only)):
    out = {"configured": configured(), "enabled": setting(db, "telegram_enabled", None) != "0", "bot": bot_username() if configured() else "",
           "links": db.query(TelegramLink).count(), "has_token": bool(C.TG_BOT_TOKEN), "webhook": None,
           "expected_host": site_base(request)}
    if configured():
        try:                                                 # تشخيص: هل الـ Webhook مسجَّل على هذا المضيف؟ وما آخر خطأ لدى تيليجرام؟
            w = _api("getWebhookInfo", {}, 8).get("result") or {}
            u = w.get("url") or ""
            out["webhook"] = {"set": bool(u), "host": (u.split("/api/tg/webhook/")[0] if u else ""), "pending": w.get("pending_update_count", 0),
                              "last_error": (w.get("last_error_message") or "")[:200], "same_host": bool(u) and u.startswith(site_base(request))}
        except Exception:                                    # noqa: BLE001
            out["webhook"] = {"error": "تعذّر سؤال تيليجرام"}
    return out


@router.put("/api/super/telegram")
def super_set(b: dict, request: Request, db: Session = Depends(get_db), me=Depends(super_only)):
    v = "1" if str(b.get("enabled", "1")) == "1" else "0"
    set_setting(db, "telegram_enabled", v, None)
    log(db, "platform_settings", "warn", me, detail=f"telegram_enabled={v}", request=request, owner=None)
    return {"ok": True}


# ───────── webhook تيليجرام
def _user_ok(db, u) -> str:
    """'' إن كان الحساب صالحاً للاستعمال عبر البوت، وإلا سبب بالعربية. (نفس قواعد current بدون رمز الجلسة)"""
    if not u:
        return "الحساب غير موجود"
    if u.status != "active" and u.role not in ("admin", "super"):
        return "الحساب موقوف، تواصل مع المعيد"
    iid = inst_id_for(db, u)
    if iid and inst_suspended(db, iid):
        return "المؤسسة موقوفة. تواصل مع إدارة المنصة"
    if u.role not in LINKABLE:
        return "هذا النوع من الحسابات غير مدعوم في البوت"
    return ""


def _handle(db: Session, request: Request, chat_id: int, text: str) -> str:
    cid = str(chat_id)
    cmd, arg = T.parse_command(text, C.TG_BOT_USERNAME or _UN.get('v', ''))
    if cmd == "ignore":
        return ""
    ln = db.query(TelegramLink).filter(TelegramLink.chat_id == cid).first()
    if cmd == "start":
        return _start(db, request, cid, ln, arg)
    if cmd == "help":
        return T.HELP
    if not ln:
        return T.NOT_LINKED
    u = db.get(User, ln.user_id)
    bad = _user_ok(db, u)
    if bad:
        return esc_msg(bad)
    db.tenant = tenant_of(u)                                                 # عزل بيانات المعيد كما في المسارات العادية
    rate(f"tgm:{u.id}", 20, 60, "رسائل كثيرة، انتظر قليلاً")
    ln.last_at = now()
    if cmd == "unlink":
        db.delete(ln)
        db.commit()
        log(db, "telegram_unlink", "info", u, detail="من تيليجرام")
        return "تم فك الربط. يمكنك الربط من جديد من المنصة."
    if cmd == "reset":
        ln.conv_uid = ""
        db.commit()
        return "بدأنا محادثة جديدة. اسألني ما تشاء."
    if cmd == "account":
        db.commit()
        role = {"student": "طالب", "admin": "معيد"}.get(u.role, u.role)
        return f"<b>{T.esc(u.name or u.username)}</b>\nاسم المستخدم: {T.esc(u.username or '')}\nالدور: {role}\nالبريد: {'مضاف' if (u.email or '').strip() else 'غير مضاف'}"
    if cmd == "materials":
        db.commit()
        from .lms import materials
        return T.fmt_materials(materials(subject_id=0, u=u, db=db), site_base(request))
    if cmd == "notifications":
        db.commit()
        from .support import my_notifications
        return T.fmt_notifications(my_notifications(unread=1, limit=5, offset=0, u=u, db=db))
    if cmd == "unknown":
        return "أمر غير معروف.\n\n" + T.HELP
    q = arg if text.startswith("/") else text
    if not q.strip():
        return "اكتب سؤالك بعد الأمر، مثل: /ask كيف أرفع ملفاً؟"
    return _ask(db, request, u, ln, q[:T.MAX_TEXT])


def esc_msg(s: str) -> str:
    return T.esc(s)


def _ask(db, request, u, ln, q: str) -> str:
    from .assistant import ChatIn, chat
    conv = ln.conv_uid
    if conv and not db.query(AiConv).filter(AiConv.uid == conv, AiConv.user_id == u.id).first():
        conv = ""
    try:
        r = chat(ChatIn(text=q, conv=conv), request, u, db)                  # المسار نفسه: الحدود، القائمة الاحتياطية، السجل، فحص الحقن
    except HTTPException as e:
        return T.esc(str(e.detail))
    except Exception:                                                        # noqa: BLE001
        return "حدث خطأ غير متوقع أثناء الرد. حاول بعد قليل."
    if r.get("conv") and r["conv"] != ln.conv_uid:
        ln.conv_uid = r["conv"]
    db.commit()
    out = T.md_to_html(r.get("text") or "")
    if r.get("links"):
        base = site_base(request)
        out += "\n\n" + "\n".join(f"🔗 {T.esc(str(l.get('title') or l.get('label') or ''))}: {T.esc(base + str(l.get('url') or l.get('href') or ''))}"
                                   for l in r["links"][:3] if isinstance(l, dict) and (l.get("url") or l.get("href")))
    return out


def _start(db, request, cid: str, ln, arg: str) -> str:
    if not arg:
        return ("مرحباً بك 👋\n" + (T.HELP if ln else T.NOT_LINKED))
    ip, _ = client(request)
    rate(f"tgs:{cid}", 6, 600, "محاولات كثيرة")
    if not T.valid_token_shape(arg):
        return "رابط الربط غير صالح. ولّد رابطاً جديداً من المنصة."
    row = db.query(TelegramLinkToken).filter(TelegramLinkToken.token_hash == T.token_hash(arg)).first()
    if not row or row.used_at or not row.expires_at or row.expires_at < now():
        return "رابط الربط منتهٍ أو مستخدم. ولّد رابطاً جديداً من المنصة."
    if ln and ln.user_id != row.user_id:
        return "هذه المحادثة مرتبطة بحساب آخر. أرسل /unlink أولاً ثم أعد المحاولة."
    u = db.get(User, row.user_id)
    bad = _user_ok(db, u)
    if bad:
        return T.esc(bad)
    row.used_at = now()                                                      # يُستهلك قبل أي شيء: لا إعادة استخدام
    old = db.query(TelegramLink).filter(TelegramLink.user_id == u.id).first()
    if old:
        old.chat_id, old.conv_uid, old.last_at = cid, "", now()
    elif not ln:
        db.add(TelegramLink(user_id=u.id, chat_id=cid))
    db.commit()
    log(db, "telegram_link", "info", u, detail="ربط محادثة تيليجرام", ip=ip, owner=tenant_of(u))
    return f"تم ربط حسابك: <b>{T.esc(u.name or u.username)}</b> ✅\n\n" + T.HELP


def handle_update(request: Request, upd) -> bool:
    """نقطة الدخول من webhook المنصة الموحّد. تُرجع True إن عولجت الرسالة (محادثة خاصة صالحة) وإلا False. لا ترفع أخطاء أبداً."""
    try:
        from ..database import SessionLocal
        db = SessionLocal()
        try:
            if not _enabled(db):
                return False
        finally:
            db.close()
        p = T.parse_update(upd)
        if not p:
            return False
        _process(request, p)
        return True
    except Exception:                                                        # noqa: BLE001
        return False


def _process(request: Request, p) -> None:
    from ..database import SessionLocal
    db = SessionLocal()
    try:
        chat_id, text = p
        if not text:
            _send(chat_id, "أستطيع التعامل مع الرسائل النصية فقط حالياً.")
            return
        try:
            out = _handle(db, request, chat_id, text)
        except HTTPException as e:
            db.rollback()
            out = T.esc(str(e.detail))
        except Exception:                                                    # noqa: BLE001
            db.rollback()
            out = "حدث خطأ غير متوقع. حاول بعد قليل."
        if out:
            _send(chat_id, out)
    finally:
        db.close()
