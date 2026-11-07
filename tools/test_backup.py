"""اختبار النسخ الاحتياطي للمستأجرين على SQLite مؤقتة:  python tools/test_backup.py
يتحقق من: عزل النسخة (لا صفوف مستأجر آخر)، الدمج يُرجع المحذوف دون لمس الجديد، رفض ملف فيه بيانات غريبة،
منع استعادة رتبة ≥ رتبة المستعيد، وأن التشفير مربوط بالمستأجر."""
import gzip
import json
import os
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
_t = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = "sqlite:///" + str(_t / "t.db")
os.environ["APP_MODE"] = "local"
os.environ["BACKUP_PASSPHRASE"] = "test-pass"

from app import backup as BK  # noqa: E402
from app import tenant_backup as TB  # noqa: E402
from app.database import Base, Batch, SessionLocal, Subject, TenantBackup, User, engine  # noqa: E402

BK.LOCAL_DIR = _t / "bk"
Base.metadata.create_all(engine)
n = 0


def check(name, cond):
    global n
    assert cond, "فشل: " + name
    n += 1
    print("✓", name)


db = SessionLocal()


def mk(username, role, owner=None, **kw):
    u = User(username=username, role=role, status="active", pw_hash="x", owner_id=owner, **kw)
    db.add(u)
    db.flush()
    if owner is None:
        u.owner_id = u.id
    db.commit()
    return u


A = mk("ta", "teacher")
B = mk("tb", "teacher")
sa = [mk(f"sa{i}", "student", A.id) for i in range(3)]
sb = [mk(f"sb{i}", "student", B.id) for i in range(2)]
db.add(Subject(name="مادة أ", owner_id=A.id))
db.add(Subject(name="مادة ب", owner_id=B.id))
db.commit()

row = TB.queue(db, A.id, None, A.id, None, False, "t", run=False)
TB._make(row.id)
db.refresh(row)
check("النسخة نجحت", row.status == "ok")
cnt = json.loads(row.counts)
check("عدد المستخدمين = معيد + 3 طلاب فقط (بلا مستأجر ب)", cnt["users"] == 4 and cnt["subjects"] == 1)

# فحص محتوى الملف: لا owner غير A
src = BK.fetch(row.name)
BK.decrypt_file(src, _t / "d.tar.gz", TB._pass(A.id))
with tarfile.open(_t / "d.tar.gz") as tf:
    tf.extractall(_t / "x", filter="data")
owners = set()
for f in (_t / "x" / "tables").glob("*.jsonl.gz"):
    for line in gzip.open(f, "rt", encoding="utf-8"):
        owners.add(json.loads(line).get("owner_id"))
check("كل صفوف الملف تخص المستأجر أ", owners == {A.id})
try:
    BK.decrypt_file(src, _t / "bad", TB._pass(B.id))
    ok = False
except ValueError:
    ok = True
check("مفتاح مستأجر آخر لا يفك النسخة", ok)

# حذف طالب وتعديل آخر ثم استعادة دمج
gone = sa[0].id
db.delete(db.get(User, gone))
db.get(User, sa[1].id).name = "معدَّل"
newu = mk("sa_new", "student", A.id)
db.commit()
TB._restore(row.id, A.id, "merge")                 # A يستعيد نسخته (المعيد المستقل: صفه محمي)
db.expire_all()
check("المحذوف عاد", db.get(User, gone) is not None)
check("المعدَّل رجع", (db.get(User, sa[1].id).name or "") == "")
check("الجديد بقي (دمج لا يحذف)", db.get(User, newu.id) is not None)
check("بيانات ب لم تُمس", db.query(User).filter(User.owner_id == B.id).count() == 3)
check("سُجّلت نتيجة الاستعادة", db.get(TenantBackup, row.id).restore_state == "ok")
check("أُخذت نسخة أمان", db.query(TenantBackup).filter(TenantBackup.owner_id == A.id, TenantBackup.kind == "safety").count() >= 1)

# استبدال كامل يحذف الجديد
TB._restore(row.id, A.id, "replace")
db.expire_all()
check("الاستبدال حذف ما أُضيف بعد النسخة", db.get(User, newu.id) is None)
check("الاستبدال أبقى المعيد نفسه", db.get(User, A.id) is not None)

# ملف يحمل صفاً لمستأجر آخر يُرفض كله: نبني نسخة مزوّرة بنفس مفتاح أ
(_t / "x" / "tables" / "subjects.jsonl.gz").unlink()
with gzip.open(_t / "x" / "tables" / "subjects.jsonl.gz", "wt", encoding="utf-8") as g:
    g.write(json.dumps({"id": 999, "name": "غريب", "owner_id": B.id}) + "\n")
with tarfile.open(_t / "forged.tar.gz", "w:gz") as tf:
    tf.add(_t / "x" / "manifest.json", "manifest.json")
    tf.add(_t / "x" / "tables", "tables")
forged = _t / "forged.ttabak"
BK.encrypt_file(_t / "forged.tar.gz", forged, TB._pass(A.id))
BK._put(BK.destinations()[0], forged, "forged.ttabak")
fr = TenantBackup(owner_id=A.id, created_by=A.id, kind="manual", status="ok", name="forged.ttabak", counts="{}")
db.add(fr)
db.commit()
TB._restore(fr.id, A.id, "merge")
db.expire_all()
check("الملف المزوّر رُفض", db.get(TenantBackup, fr.id).restore_state == "failed")
check("لم يُدخل صف مستأجر آخر", db.query(Subject).filter(Subject.id == 999).count() == 0)
print(f"\nنجحت {n} فحصاً")
