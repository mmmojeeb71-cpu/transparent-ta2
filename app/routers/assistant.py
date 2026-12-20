"""مساعد المنصة الذكي — الواجهة البرمجية (الخادم هو الحَكَم الوحيد على الدور والصلاحيات والروابط).
قواعد: المفاتيح من البيئة فقط • الدور من الجلسة لا من الطلب • لا تُخزَّن الصور • الإجراءات قائمة بيضاء بموافقة صريحة •
المسؤول لا يقرأ محادثات المستخدمين الخاصة (يرى فقط ما أبلغ عنه أصحابها) • كل وصول/تعديل إداري مسجّل."""
import json
import re
import secrets
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import actions as ACT
from ..ai import engine, guard, llm
from ..ai.kb_seed import ARTICLES, PAGES, SUGGEST
from ..ai.retrieve import Index
from ..core import client, current, enqueue, get_db, lt, log, mail_html, rate, super_only
from ..database import AiAction, AiConv, AiMsg, AiRequestLog, AiSource, SessionLocal, Setting, User, now

router = APIRouter()
DEF = {"ai.enabled": "1", "ai.images": "1", "ai.visitors": "1", "ai.maintenance": "0", "ai.daily_limit": "60", "ai.max_chars": "1500",
       "ai.default_style": "detailed", "ai.scope": "open", "ai.retention_days": "90", "ai.roles": "visitor,student,teacher,org,super"}
_IX = {"sig": None, "ix": None}
_PURGE = {"t": 0}


def cfg(db, k):
    r = db.get(Setting, k)
    return r.value if r is not None else DEF[k]


def set_cfg(db, k, v):
    r = db.get(Setting, k)
    if r:
        r.value = str(v)
    else:
        db.add(Setting(key=k, value=str(v)))


def ensure_seed(db):
    have = {s.skey for s in db.query(AiSource.skey).all()}
    new = [a for a in ARTICLES if a[0] not in have]
    for a in new:
        db.add(AiSource(skey=a[0], kind=a[1], title=a[2], roles=a[3], url=",".join(a[4]), keywords=a[5], body=a[6], origin="builtin", updated_by="system"))
    if new:
        db.commit()


def _sources(db, only_published=True):
    q = db.query(AiSource)
    return [dict(id=s.id, title=s.title, body=s.body, keywords=s.keywords, roles=s.roles, url=s.url, status=s.status, kind=s.kind, version=s.version)
            for s in q.all() if not only_published or s.status == "published"]


def index(db) -> Index:
    ensure_seed(db)
    rows = db.query(AiSource.id, AiSource.version, AiSource.status, AiSource.updated_at).all()
    sig = tuple(sorted((r[0], r[1], r[2], str(r[3])) for r in rows))
    if _IX["sig"] != sig:
        _IX["ix"], _IX["sig"] = Index(_sources(db)), sig
    return _IX["ix"]


def opt_user(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """مستخدم مسجّل أو None (زائر). لا يرفع 401 للزائر."""
    if not authorization.strip():
        return None
    try:
        return current(authorization, db)
    except HTTPException:
        return None


def _ctx(u):
    if not u:
        return "visitor", set(guard.role_set("visitor")), False, ""
    key = "student" if (u.role == "student") else u.role
    return key, guard.role_set(u.role, getattr(u, "inst_role", "") or ""), True, getattr(u, "inst_role", "") or ""


ROLE_AR = {"visitor": "زائر", "student": "طالب", "teacher": "معيد/مدرس", "admin": "معيد", "super": "مدير النظام", "oversight": "إشراف"}


def _gate(db, role):
    if cfg(db, "ai.enabled") != "1":
        raise HTTPException(503, "المساعد متوقف مؤقتاً من الإدارة")
    if cfg(db, "ai.maintenance") == "1":
        raise HTTPException(503, "المساعد في وضع الصيانة حالياً، حاول لاحقاً")
    rr = {"admin": "teacher"}.get(role, role)
    if rr not in cfg(db, "ai.roles").split(",") and role != "super":
        raise HTTPException(403, "المساعد غير مفعّل لدورك حالياً")
    if role == "visitor" and cfg(db, "ai.visitors") != "1":
        raise HTTPException(403, "المساعد متاح للمسجّلين فقط حالياً")


@router.get("/api/assistant/config")
def config(u=Depends(opt_user), db: Session = Depends(get_db)):
    role, roles, logged, _ = _ctx(u)
    on = cfg(db, "ai.enabled") == "1" and cfg(db, "ai.maintenance") != "1" and (role != "visitor" or cfg(db, "ai.visitors") == "1")
    st = llm.status()
    sk = "org" if ("org" in roles and role == "teacher") else {"admin": "teacher"}.get(role, role)
    sug = SUGGEST.get(sk, SUGGEST["visitor"])
    return {"enabled": on, "maintenance": cfg(db, "ai.maintenance") == "1", "logged_in": logged, "role": role, "role_ar": ROLE_AR.get(role, ""),
            "mode": "llm" if st["configured"] else "kb", "images": cfg(db, "ai.images") == "1", "vision": bool(st["vision"]), "max_images": 3,
            "styles": {k: {"ar": v[0], "en": v[1]} for k, v in engine.STYLES.items()}, "default_style": cfg(db, "ai.default_style"),
            "welcome": {"ar": engine.welcome("ar"), "en": engine.welcome("en")}, "suggest": sug, "max_chars": int(cfg(db, "ai.max_chars"))}


class ImgIn(BaseModel):
    b64: str = Field(max_length=4_500_000)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    conv: str = ""
    style: str = ""
    lang: str = ""
    page: str = Field(default="", max_length=80)
    element: dict | None = None
    image: ImgIn | None = None
    images: list[ImgIn] = Field(default_factory=list, max_length=3)


def _purge(db):
    if time.time() - _PURGE["t"] < 3600:
        return
    _PURGE["t"] = time.time()
    days = int(cfg(db, "ai.retention_days") or 90)
    cut = now() - timedelta(days=max(days, 1))
    old = [c.id for c in db.query(AiConv.id).filter(AiConv.updated_at < cut).all()]
    if old:
        db.query(AiMsg).filter(AiMsg.conv_id.in_(old)).delete(synchronize_session=False)
        db.query(AiConv).filter(AiConv.id.in_(old)).delete(synchronize_session=False)
        db.commit()


def _llm_fn():
    return (lambda system, msgs, img: llm.complete(system, msgs, img)) if llm.provider() != "none" else None


@router.post("/api/assistant/chat")
def chat(b: ChatIn, request: Request, u=Depends(opt_user), db: Session = Depends(get_db)):
    role, roles, logged, inst = _ctx(u)
    _gate(db, role)
    ip, _ = client(request)
    t0 = time.time()
    if logged:
        rate(f"ai:{u.id}", 12, 60, "رسائل كثيرة، انتظر قليلاً")
        rate(f"aid:{u.id}", int(cfg(db, "ai.daily_limit")), 86400, "بلغت الحد اليومي لاستخدام المساعد")
    else:
        rate(f"aiv:{ip}", 8, 60, "رسائل كثيرة، انتظر قليلاً")
        rate(f"aivd:{ip}", 30, 86400, "بلغت الحد اليومي. سجّل دخولك للمتابعة")
    _purge(db)
    img = []
    raws = ([b.image] if b.image else []) + list(b.images)
    if raws:
        if cfg(db, "ai.images") != "1":
            raise HTTPException(400, "استقبال الصور موقوف من إدارة المنصة. اكتب وصف المشكلة وسأساعدك.")
        import base64
        for x in raws[:3]:
            try:
                raw = base64.b64decode(x.b64, validate=True)
            except Exception:                                   # noqa: BLE001
                raise HTTPException(400, "إحدى الصور غير صالحة")
            mt = llm.sniff_image(raw)
            if not mt or len(raw) > 3_000_000:
                raise HTTPException(400, "الصورة يجب أن تكون PNG أو JPG أو WEBP وبحجم لا يتجاوز 3MB")
            img.append({"media_type": mt, "b64": llm.b64(raw)})
    vision = llm.vision_ok()
    if img and not vision:
        img_ignored, img = True, []                            # لا مزود رؤية: نقولها بصدق ولا نتظاهر بالتحليل
    else:
        img_ignored = False
    style = b.style if b.style in engine.STYLES else cfg(db, "ai.default_style")
    hist = []
    conv = None
    if logged:
        if b.conv:
            conv = db.query(AiConv).filter(AiConv.uid == b.conv, AiConv.user_id == u.id).first()      # عزل: محادثاتك فقط
            if not conv:
                raise HTTPException(404, "المحادثة غير موجودة")
        else:
            conv = AiConv(uid=secrets.token_hex(12), user_id=u.id, title=guard.mask_secrets(guard.clean(b.text, 60)))
            db.add(conv)
            db.flush()
        for m in db.query(AiMsg).filter(AiMsg.conv_id == conv.id).order_by(AiMsg.id.desc()).limit(12).all()[::-1]:
            hist.append({"role": "user" if m.who == "user" else "assistant", "content": m.text})
    has_email = bool(logged and (u.email or "").strip())
    res = engine.answer(b.text, index=index(db), roles=roles, role_name=ROLE_AR.get(role, role), logged_in=logged, page=guard.clean(b.page, 80),
                        element=b.element, history=hist, style=style, lang=b.lang or None, image=img, llm=_llm_fn(), has_email=has_email,
                        role_key=role, max_chars=int(cfg(db, "ai.max_chars")), open_scope=cfg(db, "ai.scope") != "platform")
    if img_ignored:
        res["text"] = ("تعذّر تحليل الصورة: النموذج المضبوط لا يدعم الصور (أو لم يُضبط AI_VISION_MODEL)، فاعتمدت على وصفك النصي فقط. اكتب لي ما يظهر في الصورة وسأتابع معك.\n\n" + res["text"])
        res["image_ignored"] = True
    ms = int((time.time() - t0) * 1000)
    acts = []
    if logged:
        for k in res["actions"]:
            tok = secrets.token_urlsafe(18)
            db.add(AiAction(token=tok, user_id=u.id, conv_id=conv.id, kind=k))
            a = ACT.ACTIONS[k]
            acts.append({"token": tok, "kind": k, "label": a[0], "label_en": a[1], "desc": a[2], "runs": a[4]})
    elif res["actions"] and "client_reset" in res["actions"]:
        a = ACT.ACTIONS["client_reset"]
        acts.append({"token": "", "kind": "client_reset", "label": a[0], "label_en": a[1], "desc": a[2], "runs": "client"})
    mid = None
    if logged:
        meta = {"sources": res["sources"], "links": res["links"], "style": style, "lang": res["lang"], "mode": res["mode"], "ms": ms,
                "unanswered": res["unanswered"], "has_image": bool(img) or img_ignored, "provider": llm.status()["provider"], "llm_failed": bool(res.get("llm_failed"))}
        um = AiMsg(conv_id=conv.id, user_id=u.id, who="user", text=guard.mask_secrets(guard.clean(b.text, 4000)), meta=json.dumps({"has_image": bool(img) or img_ignored}))
        am = AiMsg(conv_id=conv.id, user_id=u.id, who="assistant", text=res["text"], meta=json.dumps(meta, ensure_ascii=False))
        db.add_all([um, am])
        conv.updated_at = now()
        db.flush()
        mid = am.id
        if res["injected"]:
            log(db, "ai_injection_attempt", "warn", u, target=conv.uid, detail="رسالة تحاول تغيير قواعد المساعد", request=request)
        db.commit()
    elif res["injected"]:
        log(db, "ai_injection_attempt", "warn", None, target="visitor", detail="زائر: محاولة حقن", ip=ip, owner=None)
    return {"conv": conv.uid if conv else "", "msg_id": mid, "text": res["text"], "sources": res["sources"], "links": res["links"], "actions": acts,
            "mode": res["mode"], "unanswered": res["unanswered"], "llm_failed": bool(res.get("llm_failed")), "role_blocked": bool(res.get("role_blocked")),
            "image_ignored": bool(res.get("image_ignored")), "out_of_scope": bool(res.get("out_of_scope")), "ms": ms}


@router.get("/api/assistant/convs")
def convs(u: User = Depends(current), db: Session = Depends(get_db)):
    rows = db.query(AiConv).filter(AiConv.user_id == u.id).order_by(AiConv.updated_at.desc()).limit(30).all()
    return [{"uid": c.uid, "title": c.title, "at": lt(c.updated_at)} for c in rows]


@router.get("/api/assistant/convs/{uid}")
def conv_get(uid: str, u: User = Depends(current), db: Session = Depends(get_db)):
    c = db.query(AiConv).filter(AiConv.uid == uid, AiConv.user_id == u.id).first()
    if not c:
        raise HTTPException(404, "المحادثة غير موجودة")
    msgs = db.query(AiMsg).filter(AiMsg.conv_id == c.id).order_by(AiMsg.id).limit(200).all()
    return {"uid": c.uid, "title": c.title, "msgs": [{"id": m.id, "who": m.who, "text": m.text, "feedback": m.feedback,
                                                      "meta": {k: v for k, v in json.loads(m.meta or "{}").items() if k in ("sources", "links", "mode", "style")}} for m in msgs]}


@router.delete("/api/assistant/convs/{uid}")
def conv_del(uid: str, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    c = db.query(AiConv).filter(AiConv.uid == uid, AiConv.user_id == u.id).first()
    if not c:
        raise HTTPException(404, "المحادثة غير موجودة")
    db.query(AiMsg).filter(AiMsg.conv_id == c.id).delete(synchronize_session=False)
    db.delete(c)
    db.commit()
    return {"ok": True}


@router.delete("/api/assistant/convs")
def conv_del_all(u: User = Depends(current), db: Session = Depends(get_db)):
    ids = [c.id for c in db.query(AiConv.id).filter(AiConv.user_id == u.id).all()]
    if ids:
        db.query(AiMsg).filter(AiMsg.conv_id.in_(ids)).delete(synchronize_session=False)
        db.query(AiConv).filter(AiConv.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
    return {"ok": True, "deleted": len(ids)}


class FbIn(BaseModel):
    msg_id: int
    value: int = Field(ge=-1, le=1)
    reason: str = Field(default="", max_length=40)
    report: bool = False
    note: str = Field(default="", max_length=300)


REASONS = ("inaccurate", "unclear", "bad_link", "not_understood", "too_long", "too_short", "other")


@router.post("/api/assistant/feedback")
def feedback(b: FbIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    rate(f"aifb:{u.id}", 30, 3600)
    m = db.query(AiMsg).filter(AiMsg.id == b.msg_id, AiMsg.user_id == u.id, AiMsg.who == "assistant").first()
    if not m:
        raise HTTPException(404, "الرسالة غير موجودة")
    m.feedback = b.value
    m.fb_reason = b.reason if b.reason in REASONS else ""
    if b.report:
        m.reported, m.report_note = 1, guard.mask_secrets(guard.clean(b.note, 300))
        log(db, "ai_report", "info", u, target=str(m.id), detail="بلاغ عن إجابة", request=request)
    db.commit()
    return {"ok": True}


@router.post("/api/assistant/actions/{token}/run")
def run_action(token: str, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    """تنفيذ إجراء إصلاح بعد نقرة الموافقة. على حساب صاحبه فقط، مرة واحدة، خلال 15 دقيقة."""
    rate(f"aiact:{u.id}", 10, 3600, "إجراءات كثيرة، حاول لاحقاً")
    a = db.query(AiAction).filter(AiAction.token == token, AiAction.user_id == u.id).first()
    if not a or a.status != "pending" or (now() - a.created_at).total_seconds() > 900:
        raise HTTPException(400, "انتهت صلاحية هذا الإجراء. اطلب من المساعد من جديد.")
    role = "student" if u.role == "student" else u.role
    if not ACT.allowed(a.kind, role, bool((u.email or "").strip()), True):
        raise HTTPException(403, "هذا الإجراء غير متاح لحسابك")
    out = {"ok": True, "kind": a.kind}
    try:
        if a.kind == "diag":
            facts = [f"الحساب: {u.name or u.username} — الحالة: {'نشط' if u.status == 'active' else u.status}", f"آخر دخول: {lt(u.last_login) or '—'}"]
            if u.role == "student":
                from .student import _state
                facts += ACT.interpret_state(_state(u, db))
            out["facts"] = facts
            a.result = " | ".join(facts)[:400]
        elif a.kind == "client_reset":
            out["client"] = "clear_cache_reload"
        elif a.kind == "relogin":
            u.token = ""
            out["client"] = "logout"
        elif a.kind == "reset_link":
            from .auth import ForgotIn, forgot
            forgot(ForgotIn(email=u.email), request, db)
            out["message"] = "إن كان البريد المسجّل في حسابك صحيحاً فقد أُرسل إليه رابط الاستعادة (صالح ساعة). راجع الوارد والسبام."
        a.status, a.done_at = "done", now()
    except HTTPException:
        a.status = "failed"
        db.commit()
        raise
    log(db, "ai_action", "info", u, target=a.kind, detail="إجراء إصلاح بموافقة المستخدم", request=request)
    db.commit()
    return out


class TicketDraftIn(BaseModel):
    conv: str = ""
    subject: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=3, max_length=2000)
    category: str = "other"


@router.post("/api/assistant/ticket")
def ai_ticket(b: TicketDraftIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    """تذكرة دعم حقيقية بعد أن يراجع المستخدم المسودة ويضغط إرسال. تُنشأ عبر خدمة الدعم نفسها."""
    from .support import TicketIn, create_ticket
    body = guard.mask_secrets(guard.clean(b.body, 2000)) + "\n\n— أُنشئت عبر مساعد المنصة بموافقة المستخدم."
    t = create_ticket(TicketIn(subject=guard.mask_secrets(guard.clean(b.subject, 160)), body=body, category=b.category, priority="normal"), request, u, db)
    return {"ref": t["ref"], "status": t["status"], "url": "/support"}


# ─────────────── لوحة إدارة المساعد (مدير النظام فقط) ───────────────
class SrcIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=2, max_length=20000)
    kind: str = "faq"
    roles: str = "all"
    url: str = ""
    keywords: str = Field(default="", max_length=400)
    status: str = "draft"


VALID_ROLES = {"all", "visitor", "student", "teacher", "org", "super"}


def _clean_src(b: SrcIn):
    roles = ",".join(r for r in b.roles.replace(" ", "").split(",") if r in VALID_ROLES) or "all"
    keys = ",".join(k for k in b.url.replace(" ", "").split(",") if k in PAGES)             # روابط من الخريطة المعتمدة فقط
    if b.status not in ("published", "draft", "disabled"):
        raise HTTPException(400, "حالة غير صالحة")
    return roles, keys


def _conflicts(db):
    src = [s for s in db.query(AiSource).filter(AiSource.status == "published").all()]
    out, seen = [], {}
    for s in src:
        t = guard.clean(s.title).lower()
        if t in seen:
            out.append({"a": seen[t], "b": s.id, "why": "عنوان مكرر"})
        seen[t] = s.id
        for k in (s.url or "").split(","):
            if k and k not in PAGES:
                out.append({"a": s.id, "b": None, "why": f"رابط غير موجود في الخريطة: {k}"})
    old = now() - timedelta(days=180)
    out += [{"a": s.id, "b": None, "why": "لم يُحدَّث منذ أكثر من 180 يوماً"} for s in src if s.origin == "admin" and s.updated_at and s.updated_at < old]
    return out


@router.get("/api/assistant/admin/overview")
def a_overview(request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    ensure_seed(db)
    since = now() - timedelta(days=30)
    msgs = db.query(AiMsg).filter(AiMsg.created_at >= since)
    ast = [m for m in msgs.filter(AiMsg.who == "assistant").all()]
    metas = [json.loads(m.meta or "{}") for m in ast]
    ms = [x.get("ms", 0) for x in metas if x.get("ms")]
    up = sum(1 for m in ast if m.feedback == 1)
    down = sum(1 for m in ast if m.feedback == -1)
    reasons = {}
    for m in ast:
        if m.feedback == -1 and m.fb_reason:
            reasons[m.fb_reason] = reasons.get(m.fb_reason, 0) + 1
    log(db, "ai_admin_view", "info", u, target="overview", request=request)
    return {"provider": llm.status(), "days": 30, "convs": db.query(AiConv).filter(AiConv.updated_at >= since).count(),
            "users": len({m.user_id for m in ast}), "answers": len(ast), "unanswered": sum(1 for x in metas if x.get("unanswered")),
            "llm_failed": sum(1 for x in metas if x.get("llm_failed")), "avg_ms": int(sum(ms) / len(ms)) if ms else 0, "helpful": up, "not_helpful": down,
            "reasons": reasons, "reported": db.query(AiMsg).filter(AiMsg.reported == 1).count(),
            "sources": {"published": db.query(AiSource).filter(AiSource.status == "published").count(), "draft": db.query(AiSource).filter(AiSource.status == "draft").count(),
                        "disabled": db.query(AiSource).filter(AiSource.status == "disabled").count()},
            "cost": None, "cost_note": "التكلفة تُقرأ من لوحة المزود؛ لا يوفرها هذا النظام."}


@router.get("/api/assistant/admin/sources")
def a_sources(request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    ensure_seed(db)
    rows = db.query(AiSource).order_by(AiSource.id).all()
    return {"pages": {k: v[1] for k, v in PAGES.items()}, "conflicts": _conflicts(db),
            "rows": [{"id": s.id, "skey": s.skey, "kind": s.kind, "title": s.title, "body": s.body, "keywords": s.keywords, "roles": s.roles, "url": s.url,
                      "status": s.status, "origin": s.origin, "version": s.version, "updated": lt(s.updated_at), "by": s.updated_by} for s in rows]}


@router.post("/api/assistant/admin/sources")
def a_add(b: SrcIn, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    roles, keys = _clean_src(b)
    s = AiSource(skey="u-" + secrets.token_hex(4), kind=b.kind[:14], title=b.title.strip(), body=b.body.strip(), keywords=b.keywords, roles=roles, url=keys,
                 status=b.status, origin="admin", updated_by=u.username)
    db.add(s)
    log(db, "ai_source_add", "info", u, target=s.title, request=request)
    db.commit()
    return {"id": s.id}


@router.put("/api/assistant/admin/sources/{sid}")
def a_edit(sid: int, b: SrcIn, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    s = db.get(AiSource, sid)
    if not s:
        raise HTTPException(404, "المصدر غير موجود")
    roles, keys = _clean_src(b)
    s.kind, s.title, s.body, s.keywords, s.roles, s.url, s.status = b.kind[:14], b.title.strip(), b.body.strip(), b.keywords, roles, keys, b.status
    s.version, s.updated_at, s.updated_by = (s.version or 1) + 1, now(), u.username
    log(db, "ai_source_edit", "info", u, target=s.title, detail=f"v{s.version}", request=request)
    db.commit()
    return {"ok": True}


@router.post("/api/assistant/admin/sources/{sid}/status")
def a_status(sid: int, status: str, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    s = db.get(AiSource, sid)
    if not s or status not in ("published", "draft", "disabled"):
        raise HTTPException(400, "طلب غير صالح")
    s.status, s.updated_at, s.updated_by, s.version = status, now(), u.username, (s.version or 1) + 1
    log(db, "ai_source_status", "info", u, target=s.title, detail=status, request=request)
    db.commit()
    return {"ok": True}


@router.delete("/api/assistant/admin/sources/{sid}")
def a_del(sid: int, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    s = db.get(AiSource, sid)
    if not s:
        raise HTTPException(404, "المصدر غير موجود")
    if s.origin == "builtin":
        raise HTTPException(400, "المصادر المدمجة لا تُحذف؛ عطّلها بدلاً من ذلك")
    log(db, "ai_source_del", "warn", u, target=s.title, request=request)
    db.delete(s)
    db.commit()
    return {"ok": True}


class PrevIn(BaseModel):
    q: str = Field(min_length=1, max_length=500)
    role: str = "student"


@router.post("/api/assistant/admin/llm-test")
def a_llm_test(request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    rate(f"ailt:{u.id}", 10, 300, "اختبارات كثيرة")
    r = llm.ping()
    log(db, "ai_test", "info", u, detail="نجح" if r.get("ok") else "فشل", request=request)
    return r


@router.post("/api/assistant/admin/llm-test-vision")
def a_llm_test_vision(request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    rate(f"ailv:{u.id}", 6, 300, "اختبارات كثيرة")
    r = llm.ping_vision()
    log(db, "ai_test_vision", "info", u, detail="نجح" if r.get("ok") else "فشل", request=request)
    return r


@router.post("/api/assistant/admin/preview")
def a_preview(b: PrevIn, u: User = Depends(super_only), db: Session = Depends(get_db)):
    """معاينة المقاطع التي يسترجعها المساعد لسؤال ودور معيّنين (بلا توليد ولا تخزين)."""
    role = b.role if b.role in VALID_ROLES - {"all"} else "student"
    hits = index(db).search(b.q, {role}, k=5, min_score=0.1)
    return {"hits": [{"id": h["id"], "title": h["title"], "score": h["score"], "text": h["text"][:300]} for h in hits], "threshold": engine.MIN_STRONG}


@router.get("/api/assistant/admin/quality")
def a_quality(request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    """مراجعة الجودة: الإجابات المُبلَّغ عنها فقط (يراها المسؤول بموافقة صاحبها الضمنية بالإبلاغ) + أسئلة بلا إجابة مجمّعة بلا هوية."""
    rep = db.query(AiMsg).filter(AiMsg.reported == 1).order_by(AiMsg.id.desc()).limit(50).all()
    out_rep = []
    for m in rep:
        q = db.query(AiMsg).filter(AiMsg.conv_id == m.conv_id, AiMsg.id < m.id, AiMsg.who == "user").order_by(AiMsg.id.desc()).first()
        out_rep.append({"id": m.id, "q": q.text if q else "", "a": m.text, "note": m.report_note, "reason": m.fb_reason, "at": lt(m.created_at)})
    gaps = {}
    for m in db.query(AiMsg).filter(AiMsg.who == "assistant").order_by(AiMsg.id.desc()).limit(600).all():
        if json.loads(m.meta or "{}").get("unanswered"):
            q = db.query(AiMsg).filter(AiMsg.conv_id == m.conv_id, AiMsg.id < m.id, AiMsg.who == "user").order_by(AiMsg.id.desc()).first()
            if q:
                k = guard.clean(q.text, 120)
                gaps[k] = gaps.get(k, 0) + 1
    log(db, "ai_admin_view", "info", u, target="quality", request=request)
    return {"reported": out_rep, "unanswered": sorted(({"q": k, "n": n} for k, n in gaps.items()), key=lambda x: -x["n"])[:30]}


class CfgIn(BaseModel):
    values: dict


@router.get("/api/assistant/admin/settings")
def a_cfg(u: User = Depends(super_only), db: Session = Depends(get_db)):
    return {"values": {k: cfg(db, k) for k in DEF}, "provider": llm.status()}


@router.put("/api/assistant/admin/settings")
def a_cfg_set(b: CfgIn, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    ch = []
    for k, v in b.values.items():
        if k not in DEF:
            continue
        v = str(v)[:200]
        if k in ("ai.daily_limit", "ai.max_chars", "ai.retention_days") and not v.isdigit():
            raise HTTPException(400, f"قيمة غير صالحة: {k}")
        if k == "ai.scope" and v not in ("open", "platform"):
            raise HTTPException(400, "نطاق غير معروف")
        if k == "ai.default_style" and v not in engine.STYLES:
            raise HTTPException(400, "نمط غير معروف")
        set_cfg(db, k, v)
        ch.append(k)
    log(db, "ai_settings", "info", u, detail=",".join(ch), request=request)
    db.commit()
    return {"ok": True}


# ───────── فقاعة المشكلة التلقائية: حل سريع حتمي (بلا نموذج لغوي، بلا تكلفة، يعمل للزائر أيضاً) ─────────
STATUS_HINT = {
    0: ("لا يوجد اتصال بالخادم", ["تأكد أن الإنترنت يعمل ثم أعد المحاولة.", "حدّث الصفحة (Ctrl+F5 أو اسحب للأسفل على الهاتف).", "إن استمر الخلل فقد يكون الخادم يستيقظ من سكون؛ انتظر نصف دقيقة وأعد المحاولة."]),
    401: ("انتهت جلستك أو سُجّل دخول من جهاز آخر", ["سجّل الدخول من جديد.", "الحساب يعمل بجلسة واحدة نشطة: الدخول من جهاز آخر ينهي الجلسة السابقة."]),
    403: ("هذا الإجراء غير مسموح لحسابك حالياً", ["اقرأ سبب المنع في الرسالة أعلاه (جهاز مقيّد، صلاحية ناقصة، حساب موقوف).", "اطلب من معيدك منحك الصلاحية أو إعادة ضبط جهازك."]),
    404: ("العنصر المطلوب غير موجود", ["ربما حُذف أو لم يعد متاحاً لك. ارجع للصفحة السابقة وحدّثها."]),
    413: ("الملف أكبر من الحد المسموح", ["قلّل حجم الملف أو اضغطه، ثم أعد الرفع.", "الحد الأقصى يضبطه المعيد/الإدارة."]),
    422: ("بيانات غير مكتملة أو غير صالحة", ["راجع الحقول المطلوبة في النموذج وصحّح ما تشير إليه الرسالة ثم أعد الإرسال."]),
    429: ("محاولات كثيرة في وقت قصير", ["انتظر دقيقة أو دقيقتين ثم أعد المحاولة."]),
    500: ("خطأ مؤقت في الخادم", ["أعد المحاولة بعد لحظات.", "إن تكرر فأرسل لنا تذكرة دعم ليُفحص السبب."]),
}


class ProbIn(BaseModel):
    status: int = 0
    message: str = Field(default="", max_length=300)
    path: str = Field(default="", max_length=120)
    page: str = Field(default="", max_length=80)


@router.post("/api/assistant/problem")
def problem(b: ProbIn, request: Request, u=Depends(opt_user), db: Session = Depends(get_db)):
    role, roles, logged, _ = _ctx(u)
    if cfg(db, "ai.enabled") != "1" or cfg(db, "ai.maintenance") == "1":
        raise HTTPException(503, "المساعد متوقف")
    ip, _ = client(request)
    rate(f"aip:{u.id if u else ip}", 20, 60, "طلبات كثيرة")
    st = 500 if b.status >= 500 else b.status if b.status in STATUS_HINT else 422 if 400 <= b.status < 500 else 0
    title, steps = STATUS_HINT.get(st, STATUS_HINT[0])
    msg = guard.mask_secrets(guard.clean(b.message, 300))
    hits = [h for h in index(db).search(msg + " " + b.path.replace("/", " "), roles, k=1) if h["score"] >= engine.MIN_STRONG]
    src = []
    if hits:
        lines = [l.strip() for l in hits[0]["text"].split("\n") if l.strip()][:4]
        steps = steps[:1] + [re.sub(r"^\s*(?:\d+[\)\.]|[•\-])\s*", "", l) for l in lines[1:]]
        src = [{"id": hits[0]["id"], "title": hits[0]["title"]}]
    acts = []
    for k in ACT.suggest(msg + " " + ("انتهت الجلسة" if st == 401 else "بطيئة" if st in (0, 500) else ""), role, logged, bool(logged and (u.email or "").strip())):
        a = ACT.ACTIONS[k]
        if logged:
            tok = secrets.token_urlsafe(18)
            conv = AiConv(uid=secrets.token_hex(12), user_id=u.id, title="مشكلة تلقائية")
            db.add(conv)
            db.flush()
            db.add(AiAction(token=tok, user_id=u.id, conv_id=conv.id, kind=k))
            acts.append({"token": tok, "kind": k, "label": a[0], "desc": a[2], "runs": a[4]})
        elif k == "client_reset":
            acts.append({"token": "", "kind": k, "label": a[0], "desc": a[2], "runs": "client"})
    if st == 401 and not any(x["kind"] == "client_reset" for x in acts) and not logged:
        pass
    db.commit()
    return {"status": st, "title": title, "happened": msg, "steps": steps[:4], "sources": src, "actions": acts[:2], "logged_in": logged}



# ───────── إدارة النماذج والسجل (v10.9.2): الترتيب/التفعيل/المهلة/الاستراحة تُحفظ في الإعدادات وتُطبَّق على طبقة llm
MODELS_KEY = "ai.models_cfg"
NAME_RE = re.compile(r"^[A-Za-z0-9_.:/\-]{1,100}$")
_ALERT = {"t": 0.0}


def _cfg_load() -> dict:
    db = SessionLocal()
    try:
        r = db.get(Setting, MODELS_KEY)
        d = json.loads(r.value) if r and r.value else {}
    except ValueError:
        d = {}
    finally:
        db.close()
    on = lambda rows: [x["name"] for x in rows if x.get("on")]                   # noqa: E731
    return {"models": on(d.get("models", [])), "vision": on(d.get("vision", [])), "timeout": d.get("timeout"), "cool": d.get("cool")}


def _hook(ev: dict) -> None:
    """يسجّل محاولة نموذج (بلا محتوى) وينبّه مدير المنصة إن فشلت كل النماذج (مرة كل 10 دقائق كحد أقصى)."""
    db = SessionLocal()
    try:
        db.add(AiRequestLog(model=str(ev.get("model", ""))[:100], ok=1 if ev.get("ok") else 0, ms=int(ev.get("ms", 0)), kind=str(ev.get("kind", ""))[:10],
                            pos=int(ev.get("pos", 0)), vision=1 if ev.get("vision") else 0, all_failed=1 if ev.get("all_failed") else 0))
        db.commit()
        if ev.get("all_failed") and time.time() - _ALERT["t"] > 600:
            _ALERT["t"] = time.time()
            log(db, "ai_all_failed", "high", None, detail=f"جُرّب {ev.get('tried', 0)} نموذجاً وفشلت كلها ({ev.get('kind', '')})", owner=None)
            for a in db.query(User).filter(User.role == "super", User.email != "").limit(3).all():
                enqueue(db, a.email, "[تنبيه] فشلت كل نماذج الذكاء الاصطناعي", mail_html("فشلت كل نماذج الذكاء الاصطناعي", [("عدد النماذج المجرَّبة", str(ev.get("tried", 0))), ("نوع الخطأ", str(ev.get("kind", "")))],
                        "المساعد يعمل الآن بوضع «المعرفة المباشرة». راجع لوحة الذكاء الاصطناعي ← النماذج.", level="danger"), dedupe_s=600)
        if ev.get("model") and ev.get("pos", 0) == 0 and ev.get("ok") and secrets.randbelow(200) == 0:              # تنظيف دوري: احتفاظ 90 يوماً
            db.query(AiRequestLog).filter(AiRequestLog.at < now() - timedelta(days=90)).delete()
            db.commit()
    finally:
        db.close()


llm.LOADER = _cfg_load
llm.HOOK = _hook


class ModelRow(BaseModel):
    name: str
    on: bool = True


class ModelsIn(BaseModel):
    models: list[ModelRow] = Field(max_length=12)
    vision: list[ModelRow] = Field(default=[], max_length=12)
    timeout: float | None = None
    cool: float | None = None


def _rows(saved: list, env: list) -> list:
    out = [{"name": x["name"], "on": bool(x.get("on", True))} for x in saved if NAME_RE.match(x.get("name", ""))]
    have = {x["name"] for x in out}
    return out + [{"name": n, "on": True} for n in env if n not in have]


@router.get("/api/assistant/admin/models")
def a_models(u: User = Depends(super_only), db: Session = Depends(get_db)):
    r = db.get(Setting, MODELS_KEY)
    try:
        d = json.loads(r.value) if r and r.value else {}
    except ValueError:
        d = {}
    env_m = llm._split(__import__("os").environ.get("AI_MODEL", "")) or ([llm.models()[0]] if llm.provider() != "none" else [])
    env_v = llm._split(__import__("os").environ.get("AI_VISION_MODEL", ""))
    t = time.time()
    rows = []
    for x in _rows(d.get("models", []), env_m):
        st = llm.STATS.get(x["name"], {})
        rows.append({**x, "cool_s": max(0, int(llm.COOL.get(x["name"], 0) - t)), "ok": st.get("ok", 0), "fail": st.get("fail", 0), "last_kind": st.get("last_kind", ""), "last_ms": st.get("last_ms", 0)})
    since = now() - timedelta(days=30)
    agg = {}
    for m, ok, n, ms in db.query(AiRequestLog.model, AiRequestLog.ok, func_count(), func_avg(AiRequestLog.ms)).filter(AiRequestLog.at >= since, AiRequestLog.model != "*").group_by(AiRequestLog.model, AiRequestLog.ok).all():
        a = agg.setdefault(m, {"ok": 0, "fail": 0, "avg_ms": 0})
        a["ok" if ok else "fail"] = n
        if ok:
            a["avg_ms"] = int(ms or 0)
    kinds = {k: n for k, n in db.query(AiRequestLog.kind, func_count()).filter(AiRequestLog.at >= since, AiRequestLog.ok == 0, AiRequestLog.model != "*").group_by(AiRequestLog.kind).all()}
    fb = db.query(AiRequestLog).filter(AiRequestLog.at >= since, AiRequestLog.ok == 1, AiRequestLog.pos > 0).count()
    allf = db.query(AiRequestLog).filter(AiRequestLog.at >= since, AiRequestLog.all_failed == 1).count()
    return {"provider": llm.provider(), "models": rows, "vision": _rows(d.get("vision", []), env_v), "timeout": d.get("timeout") or llm.TIMEOUT, "cool": d.get("cool") or llm.COOL_SEC,
            "usage": agg, "fail_kinds": kinds, "fallbacks": fb, "all_failed": allf, "env_note": "تُقرأ الأسماء الأولية من AI_MODEL؛ ما تحفظه هنا يتغلّب عليها. المفاتيح لا تُعرض أبداً."}


def func_count():
    from sqlalchemy import func
    return func.count(AiRequestLog.id)


def func_avg(c):
    from sqlalchemy import func
    return func.avg(c)


@router.put("/api/assistant/admin/models")
def a_models_set(b: ModelsIn, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    for lst in (b.models, b.vision):
        names = [x.name.strip() for x in lst]
        if any(not NAME_RE.match(n) for n in names) or len(set(names)) != len(names):
            raise HTTPException(422, "اسم نموذج غير صالح أو مكرر (حروف لاتينية وأرقام و . _ : / - فقط)")
    if b.models and not any(x.on for x in b.models):
        raise HTTPException(422, "فعّل نموذجاً واحداً على الأقل")
    if b.timeout is not None and not 3 <= b.timeout <= 90:
        raise HTTPException(422, "المهلة بين 3 و90 ثانية")
    if b.cool is not None and not 5 <= b.cool <= 900:
        raise HTTPException(422, "مدة الاستراحة بين 5 و900 ثانية")
    old = db.get(Setting, MODELS_KEY)
    val = json.dumps({"models": [{"name": x.name.strip(), "on": x.on} for x in b.models], "vision": [{"name": x.name.strip(), "on": x.on} for x in b.vision], "timeout": b.timeout, "cool": b.cool}, ensure_ascii=False)
    set_cfg(db, MODELS_KEY, val)
    db.commit()
    log(db, "ai_models_set", "warn", u, detail=("قبل: " + (_names(old.value) if old and old.value else "البيئة") + " | بعد: " + ", ".join(f"{x.name}{'' if x.on else '(معطّل)'}" for x in b.models))[:900], request=request, owner=None)
    llm._NEXT_LOAD["t"] = 0
    llm.set_override(_cfg_load())
    return {"ok": True}


def _names(v: str) -> str:
    try:
        return ", ".join(f"{x['name']}{'' if x.get('on') else '(معطّل)'}" for x in json.loads(v).get("models", []))
    except (ValueError, AttributeError, KeyError, TypeError):
        return "—"


class TestIn(BaseModel):
    name: str
    vision: bool = False


@router.post("/api/assistant/admin/models/test")
def a_model_test(b: TestIn, request: Request, u: User = Depends(super_only), db: Session = Depends(get_db)):
    rate(f"aimt:{u.id}", 20, 300, "اختبارات كثيرة")
    if not NAME_RE.match(b.name.strip()):
        raise HTTPException(422, "اسم نموذج غير صالح")
    r = llm.test_model(b.name.strip(), b.vision)
    log(db, "ai_model_test", "info", u, target=b.name[:100], detail="نجح" if r.get("ok") else "فشل: " + str(r.get("kind")), request=request, owner=None)
    return r


@router.get("/api/assistant/admin/ai-log")
def a_ai_log(u: User = Depends(super_only), db: Session = Depends(get_db)):
    rows = db.query(AiRequestLog).order_by(AiRequestLog.id.desc()).limit(60).all()
    return {"items": [{"at": lt(r.at, "%m-%d %H:%M:%S"), "model": r.model, "ok": bool(r.ok), "ms": r.ms, "kind": r.kind, "pos": r.pos, "vision": bool(r.vision), "all_failed": bool(r.all_failed)} for r in rows]}
