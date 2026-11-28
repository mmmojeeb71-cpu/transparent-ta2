"""الاشتراكات والفوترة. تُشغَّل/تُعطَّل من الإدارة العامة (billing_enabled). عند التعطيل لا حدود ولا فواتير.
المبالغ أعداد صحيحة بأصغر وحدة للعملة (لا أعداد عشرية). تفعيل الاشتراك بعد الدفع ذرّي ومتكرر الأمان (idempotent):
الفاتورة تتحول open→paid مرة واحدة فقط، والويب‑هوك يُتحقق من توقيعه ومن المبلغ والعملة ويُسجَّل معرّف الحدث.
لا نخزّن بيانات بطاقات. أسرار المزوّدين في متغيرات البيئة فقط (BILLING_WEBHOOK_SECRETS)."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from . import cache
from . import config as C
from .core import client, current, enqueue, get_db, lt, log, mail_html, rate, set_setting, setting, super_only
from .database import (Coupon, Institution, Invoice, OrgUnit, Payment, Plan, Quiz, Subscription, User, WebhookEvent, now)
from .notify import notify

router = APIRouter()
S = Depends(super_only)

LIMIT_KEYS = {"students": "الطلاب", "staff": "الموظفون والمعلمون", "units": "الوحدات الهيكلية", "quizzes": "الاختبارات"}
DEFAULTS = {"billing_enabled": "0", "billing_currency": "USD", "billing_tax": "0", "billing_grace_days": "7", "billing_remind_days": "7,3,1"}
PERIOD_DAYS = {"month": 30, "year": 365}


def cfg(db, k: str) -> str:
    v = setting(db, k, None)
    return v if v not in (None, "") else DEFAULTS[k]


def enabled(db) -> bool:
    return cfg(db, "billing_enabled") == "1"


def _j(v, d):
    try:
        return json.loads(v) if v else d
    except ValueError:
        return d


def money(x: int, cur: str) -> str:
    return f"{x / 100:,.2f} {cur}"


# ═════════ الخطط الافتراضية (مجانية فقط؛ الأسعار قرار المالك)
def seed_plans(db):
    if db.query(Plan).count():
        return
    db.add(Plan(key="free-individual", name="مجانية للمعيد", audience="individual", price=0, period="free", sort=1,
                description="للبدء: حضور واختبارات وتقارير بحدود أساسية.", limits=json.dumps({"students": 100, "quizzes": 30}, ensure_ascii=False),
                features=json.dumps(["حضور برمز متغير", "اختبارات مقاومة للغش", "تقارير PDF/Excel"], ensure_ascii=False)))
    db.add(Plan(key="free-institution", name="مؤسسة — تجريبية", audience="institution", price=0, period="free", sort=1,
                description="لتجربة نظام المؤسسة بحدود صغيرة.", limits=json.dumps({"students": 100, "staff": 10, "units": 30, "quizzes": 30}, ensure_ascii=False),
                features=json.dumps(["هيكل أكاديمي", "قبول الطلاب", "صلاحيات هرمية"], ensure_ascii=False)))
    db.commit()


# ═════════ الاشتراك الحالي والحدود
def owner_of(u: User) -> tuple[str, int]:
    """صاحب الاشتراك: المؤسسة لمستخدميها، وإلا الحساب نفسه (المعيد الأصل/المعلم السحابي)."""
    return ("institution", u.institution_id) if u.institution_id else ("user", u.owner_id or u.id)


def current_sub(db, otype: str, oid: int) -> Subscription | None:
    return (db.query(Subscription).filter(Subscription.owner_type == otype, Subscription.owner_id == oid,
                                           Subscription.status.in_(("trialing", "active", "past_due", "incomplete")))
            .order_by(Subscription.id.desc()).first())


def _default_plan(db, otype: str) -> Plan | None:
    return (db.query(Plan).filter(Plan.audience == ("institution" if otype == "institution" else "individual"), Plan.price == 0, Plan.status != "archived")
            .order_by(Plan.sort, Plan.id).first())


def effective(db, otype: str, oid: int) -> dict:
    """{plan, status, limits:{...}|None, writable}. بلا فوترة: بلا حدود. منتهٍ بعد المهلة: قراءة فقط لإنشاء الجديد."""
    if not enabled(db):
        return {"plan": None, "status": "disabled", "limits": None, "writable": True}
    sub = current_sub(db, otype, oid)
    if sub and sub.status in ("trialing", "active", "past_due") and sub.plan_id:
        pl = db.get(Plan, sub.plan_id)
        return {"plan": pl, "sub": sub, "status": sub.status, "limits": _j(pl.limits, {}) if pl else {}, "writable": True}
    pl = _default_plan(db, otype)
    return {"plan": pl, "sub": sub, "status": "free" if not sub else sub.status, "limits": _j(pl.limits, {}) if pl else {}, "writable": True}


def usage(db, otype: str, oid: int) -> dict:
    if otype == "institution":
        i = db.get(Institution, oid)
        tenant = i.admin_user_id if i else 0
        base = db.query(User).filter(User.institution_id == oid, User.status != "suspended")
        stu = db.query(User).filter(User.owner_id == tenant, User.role == "student", User.status != "suspended").count()      # يشمل طلاباً أُنشئوا بأدوات المعيد
        return {"students": stu, "staff": base.filter(User.inst_role.in_(("owner", "admin", "dept_head", "staff", "teacher"))).count(),
                "units": db.query(OrgUnit).filter(OrgUnit.institution_id == oid, OrgUnit.status == "active").count(),
                "quizzes": db.query(Quiz).filter(Quiz.owner_id == tenant).count()}
    return {"students": db.query(User).filter(User.owner_id == oid, User.role == "student").count(), "staff": 0, "units": 0,
            "quizzes": db.query(Quiz).filter(Quiz.owner_id == oid).count()}


def check_limit(db, u: User, key: str, add: int = 1):
    """تُستدعى قبل أي إنشاء. ترفع 402 عند تجاوز حد الباقة. لا تحذف ولا تُخفي شيئاً موجوداً."""
    otype, oid = owner_of(u)
    lim_map = effective(db, otype, oid)["limits"]
    if lim_map is None or lim_map.get(key) in (None, ""):
        return
    lim = int(lim_map[key])
    if usage(db, otype, oid).get(key, 0) + add > lim:
        raise HTTPException(402, f"بلغت حد باقتك ({LIMIT_KEYS.get(key, key)}: {lim}). رقِّ باقتك من صفحة الاشتراك.")


# ═════════ الفواتير والدفع (ذرّي ومتكرر الأمان)
def _next_number(db) -> str:
    y = now().year
    n = db.query(func.count(Invoice.id)).filter(Invoice.number.like(f"INV-{y}-%")).scalar() or 0
    return f"INV-{y}-{n + 1:06d}"


def make_invoice(db, sub: Subscription, plan: Plan, coupon: Coupon | None = None, credit: int = 0, desc: str = "") -> Invoice:
    sub_total = plan.price
    disc = 0
    if coupon:
        disc = sub_total * coupon.value // 100 if coupon.kind == "percent" else min(coupon.value, sub_total)
    disc = min(sub_total, disc + max(credit, 0))
    taxable = sub_total - disc
    tax = taxable * int(float(cfg(db, "billing_tax")) * 100) // 10000
    for _ in range(5):
        inv = Invoice(number=_next_number(db), subscription_id=sub.id, owner_type=sub.owner_type, owner_id=sub.owner_id, plan_id=plan.id, subtotal=sub_total,
                      discount=disc, tax=tax, amount=taxable + tax, currency=plan.currency, coupon_id=coupon.id if coupon else None,
                      description=desc or f"{plan.name}", due_at=now() + timedelta(days=7), period_days=PERIOD_DAYS.get(plan.period, 30))
        try:
            with db.begin_nested():                                  # نقطة حفظ: التعارض لا يُسقط بقية العملية
                db.add(inv)
                db.flush()
            return inv
        except IntegrityError:
            continue
    raise HTTPException(500, "تعذّر إصدار رقم الفاتورة")


def mark_paid(db, inv: Invoice, provider: str, reference: str, who: int | None, amount: int | None = None) -> bool:
    """يحوّل الفاتورة open→paid مرة واحدة فقط ويفعّل/يمدّد الاشتراك. يرجع False إن كانت مدفوعة مسبقاً."""
    if amount is not None and amount != inv.amount:
        raise HTTPException(409, "المبلغ لا يطابق الفاتورة")
    n = db.query(Invoice).filter(Invoice.id == inv.id, Invoice.status == "open").update({"status": "paid", "paid_at": now()}, synchronize_session=False)
    if n != 1:
        db.rollback()
        return False
    p = db.query(Payment).filter(Payment.provider == provider, Payment.reference == reference).first()
    if p:
        p.status, p.verified_by, p.verified_at = "succeeded", who, now()
    else:
        db.add(Payment(invoice_id=inv.id, provider=provider, reference=reference, amount=inv.amount, currency=inv.currency, status="succeeded", verified_by=who, verified_at=now()))
    sub = db.get(Subscription, inv.subscription_id)
    if sub:
        base = sub.ends_at if (sub.ends_at and sub.ends_at > now() and sub.status in ("active", "trialing")) else now()
        sub.ends_at, sub.status, sub.updated_at = base + timedelta(days=inv.period_days or 30), "active", now()
        sub.plan_id = inv.plan_id or sub.plan_id
        sub.trial_used = sub.trial_used
    if inv.coupon_id:
        db.query(Coupon).filter(Coupon.id == inv.coupon_id).update({"used_count": Coupon.used_count + 1}, synchronize_session=False)
    db.commit()
    _notify_owner(db, inv.owner_type, inv.owner_id, "تم استلام دفعتك", f"الفاتورة {inv.number} — {money(inv.amount, inv.currency)}", f"inv-paid-{inv.number}")
    return True


def _recipients(db, otype: str, oid: int) -> list[User]:
    if otype == "institution":
        return db.query(User).filter(User.institution_id == oid, User.inst_role == "owner").all()
    u = db.get(User, oid)
    return [u] if u else []


def _notify_owner(db, otype, oid, title, body, dedupe):
    for r in _recipients(db, otype, oid):
        notify(db, r.id, title, body, "billing", "/billing", dedupe=f"{dedupe}-{r.id}")
        if r.email:
            enqueue(db, r.email, title, mail_html(title, [("التفاصيل", body)], "إدارة الاشتراك من صفحة الاشتراك في حسابك.", level="verify"))
    db.commit()


# ═════════ دورة الحياة (تُستدعى من العامل كل ساعة)
def tick(db) -> dict:
    if not enabled(db) or not cache.lock("billing-tick", 3000):
        return {}
    out = {"expired": 0, "past_due": 0, "reminded": 0, "renewed": 0}
    grace = int(cfg(db, "billing_grace_days") or 7)
    days = [int(x) for x in cfg(db, "billing_remind_days").split(",") if x.strip().isdigit()]
    t = now()
    for sub in db.query(Subscription).filter(Subscription.status.in_(("trialing", "active", "past_due")), Subscription.ends_at != None, Subscription.ends_at < t + timedelta(days=max(days or [7]) + 1)).all():   # noqa: E711
        left = (sub.ends_at - t).total_seconds() / 86400
        if left > 0:
            for d in days:
                if left <= d:
                    _notify_owner(db, sub.owner_type, sub.owner_id, "اشتراكك يقترب من الانتهاء", f"ينتهي خلال {max(int(left), 0) + 1} يوم/أيام. جدّد من صفحة الاشتراك.", f"sub-end-{sub.id}-{d}-{sub.ends_at:%Y%m%d}")
                    out["reminded"] += 1
                    break
            continue
        if sub.pending_plan_id and sub.auto_renew:                                   # تخفيض مجدول
            sub.plan_id, sub.pending_plan_id = sub.pending_plan_id, None
        pl = db.get(Plan, sub.plan_id)
        if pl and pl.price == 0 and pl.period in ("free", "lifetime"):
            continue
        if sub.auto_renew and pl and not db.query(Invoice).filter_by(subscription_id=sub.id, status="open").first():
            inv = make_invoice(db, sub, pl, desc=f"تجديد {pl.name}")
            db.commit()
            _notify_owner(db, sub.owner_type, sub.owner_id, "فاتورة تجديد", f"{inv.number} — {money(inv.amount, inv.currency)}", f"inv-new-{inv.number}")
            out["renewed"] += 1
        if sub.status != "past_due":
            sub.status = "past_due"
            out["past_due"] += 1
        if (t - sub.ends_at).days >= grace:
            sub.status = "expired"
            out["expired"] += 1
        sub.updated_at = t
    db.commit()
    return out


# ═════════ عام للعميل
@router.get("/api/billing/plans")
def plans(audience: str = "", db: Session = Depends(get_db)):
    q = db.query(Plan).filter(Plan.status == "active")
    if audience in ("individual", "institution"):
        q = q.filter(Plan.audience == audience)
    return {"enabled": enabled(db), "rows": [_pdict(p) for p in q.order_by(Plan.sort, Plan.price).all()]}


def _pdict(p: Plan):
    return {"id": p.id, "key": p.key, "name": p.name, "description": p.description, "audience": p.audience, "price": p.price, "currency": p.currency,
            "period": p.period, "trial_days": p.trial_days, "limits": _j(p.limits, {}), "features": _j(p.features, []), "status": p.status, "sort": p.sort,
            "price_label": "مجاني" if p.price == 0 else f"{money(p.price, p.currency)} / {'شهر' if p.period == 'month' else 'سنة' if p.period == 'year' else ''}".strip()}


def _bill_user(u: User) -> User:
    if u.role in ("student", "super") or (u.institution_id and u.inst_role != "owner"):
        raise HTTPException(403, "إدارة الاشتراك لصاحب الحساب أو مالك المؤسسة")
    return u


def _coupon(db, code: str, plan: Plan) -> Coupon:
    c = db.query(Coupon).filter(Coupon.code == code.strip().upper(), Coupon.status == "active").first()
    t = now()
    if (not c or (c.starts_at and c.starts_at > t) or (c.ends_at and c.ends_at < t) or (c.usage_limit and c.used_count >= c.usage_limit)
            or (c.plan_keys and plan.key not in [x.strip() for x in c.plan_keys.split(",")]) or (c.kind == "fixed" and c.currency and c.currency != plan.currency)):
        raise HTTPException(422, "الكوبون غير صالح لهذه الباقة")
    return c


@router.get("/api/billing/me")
def my_billing(u: User = Depends(current), db: Session = Depends(get_db)):
    _bill_user(u)
    otype, oid = owner_of(u)
    e = effective(db, otype, oid)
    sub = e.get("sub") or current_sub(db, otype, oid)
    invs = db.query(Invoice).filter(Invoice.owner_type == otype, Invoice.owner_id == oid).order_by(Invoice.id.desc()).limit(50).all()
    pend = {p.invoice_id for p in db.query(Payment).filter(Payment.invoice_id.in_([i.id for i in invs] or [0]), Payment.status == "pending")}
    return {"enabled": enabled(db), "status": e["status"], "plan": _pdict(e["plan"]) if e["plan"] else None, "limits": e["limits"] or {}, "usage": usage(db, otype, oid),
            "limit_labels": LIMIT_KEYS, "ends": lt(sub.ends_at) if sub and sub.ends_at else "", "auto_renew": bool(sub.auto_renew) if sub else False,
            "pending_plan": (db.get(Plan, sub.pending_plan_id).name if sub and sub.pending_plan_id else ""), "audience": "institution" if otype == "institution" else "individual",
            "invoices": [{"number": i.number, "amount": i.amount, "label": money(i.amount, i.currency), "status": i.status, "issued": lt(i.issued_at), "due": lt(i.due_at) if i.due_at else "",
                          "desc": i.description, "proof_sent": i.id in pend} for i in invs]}


class SubIn(BaseModel):
    plan_key: str
    coupon: str = ""


@router.get("/api/billing/quote")
def quote(plan_key: str, coupon: str = "", u: User = Depends(current), db: Session = Depends(get_db)):
    _bill_user(u)
    pl = db.query(Plan).filter(Plan.key == plan_key, Plan.status == "active").first()
    if not pl:
        raise HTTPException(404, "الباقة غير موجودة")
    c = _coupon(db, coupon, pl) if coupon else None
    disc = (pl.price * c.value // 100 if c.kind == "percent" else min(c.value, pl.price)) if c else 0
    tax = (pl.price - disc) * int(float(cfg(db, "billing_tax")) * 100) // 10000
    return {"subtotal": pl.price, "discount": disc, "tax": tax, "total": pl.price - disc + tax, "currency": pl.currency, "label": money(pl.price - disc + tax, pl.currency)}


@router.post("/api/billing/subscribe")
def subscribe(b: SubIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    _bill_user(u)
    if not enabled(db):
        raise HTTPException(400, "الاشتراكات غير مفعّلة حالياً")
    rate(f"subscribe:{u.id}", 20, 3600, "محاولات كثيرة")
    otype, oid = owner_of(u)
    pl = db.query(Plan).filter(Plan.key == b.plan_key, Plan.status == "active").first()
    if not pl or pl.audience != ("institution" if otype == "institution" else "individual"):
        raise HTTPException(404, "الباقة غير متاحة لحسابك")
    cur = current_sub(db, otype, oid)
    use = usage(db, otype, oid)
    for k, v in _j(pl.limits, {}).items():                                                    # لا تخفيض/تغيير إلى باقة لا تتسع للاستخدام الحالي
        if k in use and v not in (None, "") and use[k] > int(v):
            raise HTTPException(409, f"استخدامك الحالي ({LIMIT_KEYS.get(k, k)}: {use[k]}) يتجاوز حد هذه الباقة ({v})")
    c = _coupon(db, b.coupon, pl) if b.coupon else None
    # باقة مجانية: فورية
    if pl.price == 0:
        if cur:
            if cur.plan_id != pl.id:
                cplan = db.get(Plan, cur.plan_id)
                if cplan and cplan.price > 0 and cur.ends_at and cur.ends_at > now():
                    cur.pending_plan_id, cur.updated_at = pl.id, now()          # يبقى المدفوع حتى نهاية فترته
                    db.commit()
                    return {"ok": True, "scheduled": True}
                cur.plan_id, cur.status, cur.ends_at = pl.id, "active", None
        else:
            db.add(Subscription(owner_type=otype, owner_id=oid, plan_id=pl.id, status="active"))
        db.commit()
        return {"ok": True}
    # تجربة مجانية مرة واحدة لكل مالك
    used_trial = db.query(Subscription).filter(Subscription.owner_type == otype, Subscription.owner_id == oid, Subscription.trial_used == 1).first()
    if pl.trial_days and not used_trial and not cur:
        s = Subscription(owner_type=otype, owner_id=oid, plan_id=pl.id, status="trialing", ends_at=now() + timedelta(days=pl.trial_days), trial_used=1)
        db.add(s)
        db.commit()
        return {"ok": True, "trial": True, "ends": lt(s.ends_at)}
    # ترقية/اشتراك: فاتورة (مع رصيد الأيام المتبقية من الباقة المدفوعة الحالية)
    credit = 0
    if cur and cur.status == "active" and cur.ends_at and cur.ends_at > now() and cur.plan_id != pl.id:
        old = db.get(Plan, cur.plan_id)
        if old and old.price > 0 and old.currency == pl.currency:
            total_days = PERIOD_DAYS.get(old.period, 30)
            credit = int(old.price * max((cur.ends_at - now()).total_seconds() / 86400, 0) / total_days)
    if not cur:
        cur = Subscription(owner_type=otype, owner_id=oid, plan_id=pl.id, status="incomplete")
        db.add(cur)
        db.flush()
    elif cur.status == "incomplete":
        cur.plan_id = pl.id
    open_ = db.query(Invoice).filter_by(subscription_id=cur.id, status="open").all()
    for o in open_:
        o.status = "void"                                                                    # فاتورة جديدة تلغي القديمة المفتوحة
    inv = make_invoice(db, cur, pl, c, credit, desc=f"{'ترقية إلى' if credit else 'اشتراك في'} {pl.name}")
    db.commit()
    log(db, "billing", "info", u, target=inv.number, detail=f"فاتورة {money(inv.amount, inv.currency)}", request=request, owner=None)
    db.commit()
    return {"ok": True, "invoice": inv.number, "amount": inv.amount, "label": money(inv.amount, inv.currency)}


class ProofIn(BaseModel):
    reference: str = Field(min_length=3, max_length=120)
    note: str = Field(default="", max_length=300)


@router.post("/api/billing/invoices/{number}/proof")
def proof(number: str, b: ProofIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    """العميل يبلّغ بدفع يدوي (حوالة/إيداع) برقم مرجعي؛ الإدارة تتحقق وتؤكد. لا يُفعَّل شيء قبل التأكيد."""
    _bill_user(u)
    otype, oid = owner_of(u)
    inv = db.query(Invoice).filter_by(number=number, owner_type=otype, owner_id=oid).first()
    if not inv or inv.status != "open":
        raise HTTPException(404, "الفاتورة غير موجودة أو غير مفتوحة")
    rate(f"proof:{u.id}", 10, 3600, "محاولات كثيرة")
    try:
        db.add(Payment(invoice_id=inv.id, provider="manual", reference=b.reference.strip(), amount=inv.amount, currency=inv.currency, status="pending", note=b.note.strip(), submitted_by=u.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "هذا المرجع مسجّل مسبقاً")
    for sup in db.query(User).filter(User.role == "super").all():
        notify(db, sup.id, "إشعار دفع جديد " + inv.number, b.reference.strip(), "billing", "/super", dedupe=f"pay-{inv.number}-{b.reference.strip()}")
    db.commit()
    return {"ok": True}


@router.post("/api/billing/auto-renew")
def auto_renew(on: bool = True, u: User = Depends(current), db: Session = Depends(get_db)):
    _bill_user(u)
    sub = current_sub(db, *owner_of(u))
    if not sub:
        raise HTTPException(404, "لا اشتراك")
    sub.auto_renew, sub.canceled_at, sub.updated_at = 1 if on else 0, None if on else now(), now()
    db.commit()
    return {"ok": True}


# ═════════ ويب‑هوك موقَّع
def _secrets() -> dict:
    return _j(C.BILLING_SECRETS, {})


def _verify(provider: str, raw: bytes, request: Request) -> None:
    sec = _secrets().get(provider)
    if not sec:
        raise HTTPException(404, "المزوّد غير مفعّل")
    if provider == "stripe":                                                                # صيغة Stripe: t=...,v1=HMAC(t + "." + body)
        hdr = request.headers.get("stripe-signature", "")
        parts = dict(p.split("=", 1) for p in hdr.split(",") if "=" in p)
        t, v1 = parts.get("t", ""), parts.get("v1", "")
        if not t.isdigit() or abs(time.time() - int(t)) > 300:
            raise HTTPException(400, "توقيع منتهٍ")
        exp = hmac.new(sec.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(exp.encode(), v1.encode()):
            raise HTTPException(400, "توقيع غير صالح")
        return
    sig = request.headers.get("x-signature", "")
    exp = hmac.new(sec.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(exp.encode(), sig.encode()):
        raise HTTPException(400, "توقيع غير صالح")


def _normalize(provider: str, ev: dict) -> dict:
    """يحوّل حدث المزوّد إلى {id, type, invoice, amount, currency, reference}. generic: الصيغة نفسها مباشرة."""
    if provider == "stripe":
        obj = (ev.get("data") or {}).get("object") or {}
        typ = {"checkout.session.completed": "payment.succeeded", "payment_intent.succeeded": "payment.succeeded", "payment_intent.payment_failed": "payment.failed",
               "charge.refunded": "payment.refunded"}.get(ev.get("type", ""), "ignored")
        return {"id": ev.get("id", ""), "type": typ, "invoice": (obj.get("metadata") or {}).get("invoice", ""),
                "amount": int(obj.get("amount_total") or obj.get("amount_received") or obj.get("amount") or 0), "currency": str(obj.get("currency", "")).upper(),
                "reference": str(obj.get("payment_intent") or obj.get("id") or "")}
    return {"id": str(ev.get("id", "")), "type": ev.get("type", ""), "invoice": ev.get("invoice", ""), "amount": int(ev.get("amount", 0)),
            "currency": str(ev.get("currency", "")).upper(), "reference": str(ev.get("reference", ""))}


@router.post("/api/billing/webhook/{provider}")
async def webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"whk:{ip}", 120, 60, "كثير")
    raw = await request.body()
    if len(raw) > 200_000:
        raise HTTPException(413, "كبير")
    _verify(provider, raw, request)
    try:
        ev = _normalize(provider, json.loads(raw))
    except (ValueError, TypeError):
        raise HTTPException(400, "حمولة غير صالحة")
    if not ev["id"]:
        raise HTTPException(400, "بلا معرّف")
    try:                                                                                    # منع المعالجة المزدوجة: القيد الفريد (provider,event_id)
        db.add(WebhookEvent(provider=provider, event_id=ev["id"], kind=ev["type"]))
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"ok": True, "duplicate": True}
    inv = db.query(Invoice).filter_by(number=ev["invoice"]).first() if ev["invoice"] else None
    outcome = "ignored"
    if inv and ev["type"] == "payment.succeeded":
        if ev["currency"] != inv.currency or ev["amount"] != inv.amount:
            outcome = "mismatch"
            log(db, "billing", "high", None, target=inv.number, detail=f"عدم تطابق مبلغ/عملة من {provider}", request=request, owner=None)
        else:
            outcome = "paid" if mark_paid(db, inv, provider, ev["reference"] or ev["id"], None, ev["amount"]) else "already"
    elif inv and ev["type"] == "payment.failed":
        outcome = "failed"
        _notify_owner(db, inv.owner_type, inv.owner_id, "تعذّر الدفع", f"الفاتورة {inv.number}. حاول مرة أخرى أو استخدم الدفع اليدوي.", f"pay-fail-{ev['id']}")
    db.query(WebhookEvent).filter_by(provider=provider, event_id=ev["id"]).update({"outcome": outcome})
    db.commit()
    return {"ok": True, "outcome": outcome}


# ═════════ مدير النظام
class SettingsIn(BaseModel):
    billing_enabled: bool = False
    billing_currency: str = Field(default="USD", min_length=3, max_length=3)
    billing_tax: float = Field(default=0, ge=0, le=100)
    billing_grace_days: int = Field(default=7, ge=0, le=90)
    billing_remind_days: str = "7,3,1"


@router.get("/api/super/billing/settings")
def get_settings(db: Session = Depends(get_db), _=S):
    return {"billing_enabled": enabled(db), "billing_currency": cfg(db, "billing_currency"), "billing_tax": float(cfg(db, "billing_tax")), "billing_grace_days": int(cfg(db, "billing_grace_days")),
            "billing_remind_days": cfg(db, "billing_remind_days"), "providers": sorted(_secrets().keys())}


@router.put("/api/super/billing/settings")
def put_settings(b: SettingsIn, request: Request, db: Session = Depends(get_db), me=S):
    for k, v in (("billing_enabled", "1" if b.billing_enabled else "0"), ("billing_currency", b.billing_currency.upper()), ("billing_tax", b.billing_tax),
                 ("billing_grace_days", b.billing_grace_days), ("billing_remind_days", ",".join(x.strip() for x in b.billing_remind_days.split(",") if x.strip().isdigit()) or "7,3,1")):
        set_setting(db, k, v, owner=None)
    seed_plans(db)
    log(db, "billing", "warn", me, target="settings", detail=f"enabled={b.billing_enabled}", request=request, owner=None)
    db.commit()
    return {"ok": True}


class PlanIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9\-]{3,40}$")
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=400)
    audience: str = "individual"
    price: int = Field(default=0, ge=0, le=100_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    period: str = "month"
    trial_days: int = Field(default=0, ge=0, le=365)
    limits: dict = {}
    features: list[str] = []
    status: str = "active"
    sort: int = 0


def _plan_apply(p: Plan, b: PlanIn):
    if b.audience not in ("individual", "institution") or b.period not in ("month", "year", "free", "lifetime") or b.status not in ("active", "hidden", "archived"):
        raise HTTPException(422, "قيم غير صالحة")
    if b.price == 0 and b.period in ("month", "year"):
        b.period = "free"
    if b.price > 0 and b.period in ("free", "lifetime") and b.period == "free":
        raise HTTPException(422, "باقة مدفوعة تحتاج فترة شهر/سنة/مدى الحياة")
    lim = {k: int(v) for k, v in b.limits.items() if k in LIMIT_KEYS and str(v).strip() != ""}
    p.key, p.name, p.description, p.audience, p.price, p.currency, p.period = b.key, b.name.strip(), b.description.strip(), b.audience, b.price, b.currency.upper(), b.period
    p.trial_days, p.limits, p.features, p.status, p.sort = b.trial_days, json.dumps(lim), json.dumps([f.strip() for f in b.features if f.strip()][:20], ensure_ascii=False), b.status, b.sort


@router.get("/api/super/billing/plans")
def super_plans(db: Session = Depends(get_db), _=S):
    return {"rows": [{**_pdict(p), "subscribers": db.query(Subscription).filter(Subscription.plan_id == p.id, Subscription.status.in_(("active", "trialing", "past_due"))).count()}
                     for p in db.query(Plan).order_by(Plan.audience, Plan.sort, Plan.price).all()], "limit_labels": LIMIT_KEYS}


@router.post("/api/super/billing/plans")
def plan_create(b: PlanIn, request: Request, db: Session = Depends(get_db), me=S):
    if db.query(Plan).filter_by(key=b.key).first():
        raise HTTPException(409, "المفتاح مستخدم")
    p = Plan()
    _plan_apply(p, b)
    db.add(p)
    log(db, "billing", "info", me, target=b.key, detail="إنشاء باقة", request=request, owner=None)
    db.commit()
    return {"id": p.id}


@router.put("/api/super/billing/plans/{pid}")
def plan_update(pid: int, b: PlanIn, request: Request, db: Session = Depends(get_db), me=S):
    p = db.get(Plan, pid)
    if not p:
        raise HTTPException(404, "غير موجودة")
    if b.key != p.key and db.query(Plan).filter_by(key=b.key).first():
        raise HTTPException(409, "المفتاح مستخدم")
    _plan_apply(p, b)                                      # الأسعار الجديدة لا تغيّر فواتير صدرت سابقاً
    log(db, "billing", "info", me, target=p.key, detail="تعديل باقة", request=request, owner=None)
    db.commit()
    return {"ok": True}


@router.get("/api/super/billing/subscriptions")
def super_subs(status: str = "", owner_type: str = "", limit: int = 40, offset: int = 0, db: Session = Depends(get_db), _=S):
    q = db.query(Subscription)
    if status:
        q = q.filter(Subscription.status == status)
    if owner_type:
        q = q.filter(Subscription.owner_type == owner_type)
    total = q.count()
    rows = q.order_by(Subscription.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    plans_ = {p.id: p.name for p in db.query(Plan)}
    out = []
    for s in rows:
        if s.owner_type == "institution":
            i = db.get(Institution, s.owner_id)
            nm = i.name if i else f"#{s.owner_id}"
        else:
            u = db.get(User, s.owner_id)
            nm = (u.name or u.username) if u else f"#{s.owner_id}"
        out.append({"id": s.id, "owner_type": s.owner_type, "owner": nm, "owner_id": s.owner_id, "plan": plans_.get(s.plan_id, ""), "status": s.status,
                    "ends": lt(s.ends_at) if s.ends_at else "", "auto_renew": bool(s.auto_renew), "note": s.note})
    return {"total": total, "rows": out}


class AssignIn(BaseModel):
    owner_type: str
    owner_id: int
    plan_key: str
    days: int = Field(default=30, ge=0, le=3650)         # 0 = بلا انتهاء (مجاني/هدية)
    note: str = Field(default="", max_length=200)


@router.post("/api/super/billing/assign")
def assign(b: AssignIn, request: Request, db: Session = Depends(get_db), me=S):
    """منح/تغيير اشتراك يدوياً (هدية، تعويض، ترقية بالاتفاق) دون فاتورة."""
    pl = db.query(Plan).filter_by(key=b.plan_key).first()
    if b.owner_type not in ("user", "institution") or not pl:
        raise HTTPException(422, "بيانات غير صالحة")
    if (db.get(Institution, b.owner_id) if b.owner_type == "institution" else db.get(User, b.owner_id)) is None:
        raise HTTPException(404, "المالك غير موجود")
    s = current_sub(db, b.owner_type, b.owner_id)
    if not s:
        s = Subscription(owner_type=b.owner_type, owner_id=b.owner_id, plan_id=pl.id)
        db.add(s)
    s.plan_id, s.status, s.pending_plan_id, s.note, s.updated_at = pl.id, "active", None, b.note, now()
    s.ends_at = now() + timedelta(days=b.days) if b.days else None
    log(db, "billing", "warn", me, target=f"{b.owner_type}:{b.owner_id}", detail=f"منح {pl.key} {b.days} يوم", request=request, owner=None)
    db.commit()
    return {"ok": True}


@router.put("/api/super/billing/subscriptions/{sid}/status")
def sub_status(sid: int, status: str, request: Request, db: Session = Depends(get_db), me=S):
    s = db.get(Subscription, sid)
    if not s or status not in ("active", "canceled", "expired", "past_due"):
        raise HTTPException(400, "طلب غير صالح")
    s.status, s.updated_at = status, now()
    log(db, "billing", "warn", me, target=str(sid), detail=status, request=request, owner=None)
    db.commit()
    return {"ok": True}


@router.get("/api/super/billing/invoices")
def super_invoices(status: str = "", limit: int = 40, offset: int = 0, db: Session = Depends(get_db), _=S):
    q = db.query(Invoice)
    if status:
        q = q.filter(Invoice.status == status)
    total = q.count()
    rows = q.order_by(Invoice.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    pend = {}
    for p in db.query(Payment).filter(Payment.invoice_id.in_([i.id for i in rows] or [0]), Payment.status == "pending"):
        pend.setdefault(p.invoice_id, []).append({"id": p.id, "reference": p.reference, "note": p.note})
    return {"total": total, "rows": [{"id": i.id, "number": i.number, "owner_type": i.owner_type, "owner_id": i.owner_id, "label": money(i.amount, i.currency), "status": i.status,
                                      "issued": lt(i.issued_at), "paid": lt(i.paid_at) if i.paid_at else "", "desc": i.description, "pending": pend.get(i.id, [])} for i in rows]}


class PayIn(BaseModel):
    reference: str = Field(min_length=3, max_length=120)


@router.post("/api/super/billing/invoices/{number}/mark-paid")
def invoice_paid(number: str, b: PayIn, request: Request, db: Session = Depends(get_db), me=S):
    inv = db.query(Invoice).filter_by(number=number).first()
    if not inv:
        raise HTTPException(404, "غير موجودة")
    ok = mark_paid(db, inv, "manual", b.reference.strip(), me.id)
    log(db, "billing", "warn", me, target=number, detail="تأكيد دفع يدوي", request=request, owner=None)
    db.commit()
    return {"ok": ok}


@router.post("/api/super/billing/invoices/{number}/void")
def invoice_void(number: str, request: Request, db: Session = Depends(get_db), me=S):
    n = db.query(Invoice).filter(Invoice.number == number, Invoice.status == "open").update({"status": "void"}, synchronize_session=False)
    db.commit()
    log(db, "billing", "warn", me, target=number, detail="إلغاء فاتورة", request=request, owner=None)
    db.commit()
    return {"ok": bool(n)}


@router.post("/api/super/billing/invoices/{number}/refund")
def invoice_refund(number: str, request: Request, db: Session = Depends(get_db), me=S):
    """تسجيل استرداد (لا يرسل مالاً؛ الاسترداد الفعلي عند المزوّد/المصرف). يُنهي الاشتراك المرتبط."""
    inv = db.query(Invoice).filter_by(number=number).first()
    if not inv or inv.status != "paid":
        raise HTTPException(400, "الفاتورة غير مدفوعة")
    inv.status = "refunded"
    db.query(Payment).filter(Payment.invoice_id == inv.id, Payment.status == "succeeded").update({"status": "refunded"})
    s = db.get(Subscription, inv.subscription_id)
    if s:
        s.status, s.ends_at, s.updated_at = "canceled", now(), now()
    log(db, "billing", "high", me, target=number, detail="استرداد", request=request, owner=None)
    db.commit()
    return {"ok": True}


class CouponIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_\-]{3,40}$")
    kind: str = "percent"
    value: int = Field(ge=1)
    currency: str = ""
    days: int = Field(default=0, ge=0, le=3650)
    usage_limit: int = Field(default=0, ge=0)
    plan_keys: str = ""
    status: str = "active"


@router.get("/api/super/billing/coupons")
def coupons(db: Session = Depends(get_db), _=S):
    return {"rows": [{"id": c.id, "code": c.code, "kind": c.kind, "value": c.value, "currency": c.currency, "ends": lt(c.ends_at) if c.ends_at else "", "limit": c.usage_limit,
                      "used": c.used_count, "plans": c.plan_keys, "status": c.status} for c in db.query(Coupon).order_by(Coupon.id.desc()).limit(200).all()]}


@router.post("/api/super/billing/coupons")
def coupon_create(b: CouponIn, db: Session = Depends(get_db), me=S):
    if b.kind not in ("percent", "fixed") or (b.kind == "percent" and b.value > 100) or (b.kind == "fixed" and len(b.currency) != 3):
        raise HTTPException(422, "قيمة الكوبون غير صالحة (النسبة ≤ 100، والثابت يتطلب عملة)")
    if db.query(Coupon).filter_by(code=b.code.upper()).first():
        raise HTTPException(409, "الكود مستخدم")
    db.add(Coupon(code=b.code.upper(), kind=b.kind, value=b.value, currency=b.currency.upper(), ends_at=(now() + timedelta(days=b.days)) if b.days else None,
                  usage_limit=b.usage_limit, plan_keys=b.plan_keys.strip(), status=b.status))
    db.commit()
    return {"ok": True}


@router.put("/api/super/billing/coupons/{cid}/status")
def coupon_status(cid: int, status: str, db: Session = Depends(get_db), _=S):
    c = db.get(Coupon, cid)
    if not c or status not in ("active", "off"):
        raise HTTPException(400, "طلب غير صالح")
    c.status = status
    db.commit()
    return {"ok": True}


@router.get("/api/super/billing/summary")
def summary(db: Session = Depends(get_db), _=S):
    by = {s: n for s, n in db.query(Subscription.status, func.count(Subscription.id)).group_by(Subscription.status)}
    since = now() - timedelta(days=30)
    rev = {c: int(v or 0) for c, v in db.query(Payment.currency, func.sum(Payment.amount)).filter(Payment.status == "succeeded", Payment.verified_at >= since).group_by(Payment.currency)}
    mrr: dict = {}
    for s, p in db.query(Subscription, Plan).filter(Subscription.plan_id == Plan.id, Subscription.status == "active", Plan.price > 0):
        mrr[p.currency] = mrr.get(p.currency, 0) + (p.price if p.period == "month" else p.price // 12 if p.period == "year" else 0)
    return {"subs": by, "revenue_30d": {c: money(v, c) for c, v in rev.items()}, "mrr": {c: money(v, c) for c, v in mrr.items()},
            "open_invoices": db.query(Invoice).filter(Invoice.status == "open").count(), "pending_proofs": db.query(Payment).filter(Payment.status == "pending").count(),
            "webhooks": db.query(WebhookEvent).count()}
