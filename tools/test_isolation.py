"""اختبار عزل المستأجرين والمؤسسات (يعمل على SQLite مؤقتة، بلا شبكة).
التشغيل من جذر المشروع:   python tools/test_isolation.py
يتحقق من: (1) فلترة الاستعلامات حسب المستأجر، (2) حارس الكتابة يمنع حفظ سجل لمستأجر آخر،
(3) فحص النطاق في org.py (مدير القسم لا يرى قسماً آخر)، (4) منع تصعيد الصلاحيات."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "t.db")
os.environ["APP_MODE"] = "local"

from fastapi import HTTPException  # noqa: E402

from app import admissions, org  # noqa: E402
from app.database import (StudentApplication, Base, Institution, Notification, OrgGrant, OrgUnit, SessionLocal, TenantViolation, User, UserUnit, engine)  # noqa: E402

Base.metadata.create_all(engine)
ok = 0


def check(name, cond):
    global ok
    assert cond, "فشل: " + name
    ok += 1
    print("✓", name)


def raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    return False


def mk_inst(name, tenant_user):
    with SessionLocal() as db:
        i = Institution(name=name, display_name=name, type="university", status="active")
        db.add(i)
        db.flush()
        o = User(username=tenant_user, role="teacher", inst_role="owner", institution_id=i.id, status="active", pw_hash="x")
        db.add(o)
        db.flush()
        o.owner_id = o.id
        i.admin_user_id = o.id
        db.commit()
        return i.id, o.id


A, ownerA = mk_inst("جامعة أ", "ownera")
B, ownerB = mk_inst("جامعة ب", "ownerb")


def as_user(uid):
    db = SessionLocal()
    u = db.get(User, uid)
    db.tenant = u.owner_id
    return db, u


# (1) فلترة الاستعلام
db, u = as_user(ownerA)
db.add(OrgUnit(institution_id=A, kind="faculty", name="طب", path="/1/"))
db.commit()
db.close()
db, u = as_user(ownerB)
check("مؤسسة ب لا ترى وحدات مؤسسة أ", db.query(OrgUnit).count() == 0)
check("مؤسسة ب لا ترى مستخدمي أ", db.query(User).filter(User.id == ownerA).first() is None)
db.close()

# (2) حارس الكتابة
db, u = as_user(ownerA)
db.add(Notification(user_id=ownerA, title="x"))
db.commit()
n = Notification(user_id=ownerB, title="تسريب", owner_id=ownerB)
db.add(n)
check("الحارس يمنع كتابة سجل لمستأجر آخر", raises(db.commit, TenantViolation))
db.rollback()
db.close()

# (3) النطاق وتسلسل الرتب
db, u = as_user(ownerA)
med = OrgUnit(institution_id=A, kind="faculty", name="كلية الطب", parent_id=None)
eng = OrgUnit(institution_id=A, kind="faculty", name="كلية الهندسة", parent_id=None)
db.add(med)
db.add(eng)
db.flush()
med.path, eng.path = f"/{med.id}/", f"/{eng.id}/"
dep = OrgUnit(institution_id=A, kind="department", name="طب عام", parent_id=med.id)
db.add(dep)
db.flush()
dep.path = med.path + f"{dep.id}/"
head = User(username="head1", role="teacher", inst_role="dept_head", institution_id=A, status="active", pw_hash="x", owner_id=ownerA)
db.add(head)
db.flush()
db.add(UserUnit(institution_id=A, user_id=head.id, unit_id=med.id, role="head"))
db.commit()
hid, medid, engid, depid = head.id, med.id, eng.id, dep.id
db.close()

db, h = as_user(hid)
paths = org._scope_paths(db, h)
check("مدير الطب يرى طب عام (ابن)", org._in_scope(paths, db.get(OrgUnit, depid)))
check("مدير الطب لا يرى الهندسة", not org._in_scope(paths, db.get(OrgUnit, engid)))
check("الوصول لوحدة خارج النطاق = 404", raises(lambda: org._unit(db, h, engid, paths), HTTPException))
check("لا يتعامل مع رتبة مساوية", raises(lambda: org._below(h, "dept_head"), HTTPException))
check("لا يتعامل مع رتبة أعلى", raises(lambda: org._below(h, "admin"), HTTPException))
check("يتعامل مع الأدنى (موظف)", not raises(lambda: org._below(h, "staff")))

# (4) تصعيد الصلاحيات
check("مدير القسم لا يملك استعادة المؤسسة", "backup.restore" not in org._my_perms(db, h))
try:
    org.grant_create(org.GrantIn(user_id=hid, perm="backup.restore", unit_id=medid), None, h, db)
    check("منع منح ما لا يملك", False)
except HTTPException as e:
    check("منع منح ما لا يملك", e.status_code in (403, 404))
db.close()

# (5) مستخدم من مؤسسة أخرى لا يصل لسجلات أ بالمعرّف
db, ob = as_user(ownerB)
check("get بمعرّف من مؤسسة أخرى = None", db.get(OrgUnit, medid) is None)
db.close()
# (6) طلبات القبول: مدير الطب يرى طلبات طب عام فقط
db, h = as_user(hid)
a1 = StudentApplication(ref="TTS-AAAAAA", institution_id=A, owner_id=ownerA, unit_id=depid, name="طالب 1")
a2 = StudentApplication(ref="TTS-BBBBBB", institution_id=A, owner_id=ownerA, unit_id=engid, name="طالب 2")
a3 = StudentApplication(ref="TTS-CCCCCC", institution_id=A, owner_id=ownerA, unit_id=None, name="طالب 3")
db.add_all([a1, a2, a3])
db.commit()
pp = org._scope_paths(db, h)
check("يرى طلب وحدته", admissions._visible(db, h, pp, a1))
check("لا يرى طلب قسم آخر", not admissions._visible(db, h, pp, a2))
check("لا يرى طلباً بلا وحدة", not admissions._visible(db, h, pp, a3))
check("الوصول بالمعرّف لطلب خارج النطاق = 404", raises(lambda: admissions._get(db, h, "TTS-BBBBBB", pp), HTTPException))
db.close()
db, ob = as_user(ownerB)
check("مؤسسة ب لا ترى طلبات أ", db.query(StudentApplication).count() == 0)
db.close()
print(f"\nنجحت {ok} فحصاً")
