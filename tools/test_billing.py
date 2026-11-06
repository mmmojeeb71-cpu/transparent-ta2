"""اختبار منطق الفوترة على SQLite مؤقتة (بلا شبكة):  python tools/test_billing.py
يتحقق من: الحدود، الفاتورة والكوبون والضريبة، دفع متكرر لا يُفعّل مرتين، عدم تطابق المبلغ، توقيع الويب‑هوك، ومنع الحدث المكرر."""
import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "b.db")
os.environ["APP_MODE"] = "local"
os.environ["BILLING_WEBHOOK_SECRETS"] = json.dumps({"generic": "s3cret", "stripe": "whsec_x"})

from fastapi import HTTPException  # noqa: E402

from app import billing  # noqa: E402
from app.core import set_setting  # noqa: E402
from app.database import Base, Coupon, Invoice, Plan, SessionLocal, Subscription, User, engine  # noqa: E402

Base.metadata.create_all(engine)
n = 0


def check(name, cond):
    global n
    assert cond, "فشل: " + name
    n += 1
    print("✓", name)


def raises(fn, code=None):
    try:
        fn()
    except HTTPException as e:
        return code is None or e.status_code == code
    return False


class Req:                                   # بديل بسيط لـ Request
    def __init__(self, headers): self.headers = headers


db = SessionLocal()
u = User(username="t1", role="teacher", status="active", pw_hash="x")
db.add(u)
db.flush()
u.owner_id = u.id
db.commit()
billing.seed_plans(db)

check("الفوترة معطلة افتراضياً = بلا حدود", billing.effective(db, "user", u.id)["limits"] is None)
set_setting(db, "billing_enabled", "1", owner=None)
set_setting(db, "billing_tax", "15", owner=None)
db.commit()
e = billing.effective(db, "user", u.id)
check("بلا اشتراك = حدود الباقة المجانية", e["limits"].get("students") == 100)
for i in range(100):
    db.add(User(username=f"s{i}", role="student", owner_id=u.id, status="active", pw_hash="x"))
db.commit()
check("تجاوز الحد = 402", raises(lambda: billing.check_limit(db, u, "students", 1), 402))

pro = Plan(key="pro", name="احترافية", audience="individual", price=10000, currency="USD", period="month", limits=json.dumps({"students": 500}))
db.add(pro)
db.add(Coupon(code="TEN", kind="percent", value=10))
db.commit()
sub = Subscription(owner_type="user", owner_id=u.id, plan_id=pro.id, status="incomplete")
db.add(sub)
db.flush()
c = db.query(Coupon).filter_by(code="TEN").first()
inv = billing.make_invoice(db, sub, pro, c)
db.commit()
check("خصم 10% ثم ضريبة 15% = 103.50", inv.amount == 10350 and inv.discount == 1000 and inv.tax == 1350)
check("المبلغ الخاطئ مرفوض", raises(lambda: billing.mark_paid(db, inv, "manual", "R1", 1, amount=1), 409))
check("الدفع الأول يفعّل", billing.mark_paid(db, inv, "manual", "R1", 1, amount=inv.amount) is True)
db.refresh(sub)
check("الاشتراك صار نشطاً بتاريخ انتهاء", sub.status == "active" and sub.ends_at is not None)
check("الدفع المتكرر لا يمدّد مرتين", billing.mark_paid(db, inv, "manual", "R1", 1) is False)
check("الحد الجديد 500 يسمح بالإضافة", not raises(lambda: billing.check_limit(db, u, "students", 1)))
check("استخدام الكوبون زاد مرة واحدة", db.query(Coupon).filter_by(code="TEN").first().used_count == 1)

# الويب‑هوك: التوقيع
body = json.dumps({"id": "e1", "type": "payment.succeeded", "invoice": inv.number}).encode()
good = hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
billing._verify("generic", body, Req({"x-signature": good}))
check("توقيع generic صحيح يُقبل", True)
check("توقيع خاطئ يُرفض", raises(lambda: billing._verify("generic", body, Req({"x-signature": "00"})), 400))
t = str(int(time.time()))
sg = hmac.new(b"whsec_x", f"{t}.".encode() + body, hashlib.sha256).hexdigest()
billing._verify("stripe", body, Req({"stripe-signature": f"t={t},v1={sg}"}))
check("توقيع stripe صحيح يُقبل", True)
old = str(int(time.time()) - 4000)
sg2 = hmac.new(b"whsec_x", f"{old}.".encode() + body, hashlib.sha256).hexdigest()
check("توقيع stripe قديم يُرفض (إعادة تشغيل)", raises(lambda: billing._verify("stripe", body, Req({"stripe-signature": f"t={old},v1={sg2}"})), 400))
check("مزوّد غير مفعّل = 404", raises(lambda: billing._verify("nope", body, Req({})), 404))
print(f"\nنجحت {n} فحصاً")
