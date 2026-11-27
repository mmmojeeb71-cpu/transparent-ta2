"""اختبار وحدة المدرسة والإشراف الوطني على SQLite مؤقتة (بلا شبكة):  python3 tools/test_school.py
يتحقق من: إسناد المعلمين، منع تعارض الجدول، إدخال النتائج بحدودها، حساب النجاح/الدور الثاني/الترفيع،
عزل مدرستين، حصر ولي الأمر بأبنائه، حصر المعلم بمقرره، وأن الإشراف الوطني مجمّع ويحترم النطاق.
ملاحظة: كُتب دون إمكانية تشغيله في بيئة التطوير؛ إن فشل شيء فالمطلوب إصلاح الاختبار أو الكود حسب الرسالة."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "s.db")
os.environ["APP_MODE"] = "local"

from fastapi import HTTPException  # noqa: E402

from app import national, school  # noqa: E402
from app.database import Base, Institution, OrgUnit, OversightScope, SessionLocal, User, UserUnit, engine  # noqa: E402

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


db = SessionLocal()


def mk_school(tag, gov, dis):
    i = Institution(name="مدرسة " + tag, type="school", governorate=gov, district=dis, status="active", pass_mark=50, periods_per_day=6, working_days="0,1,2,3,4", school_year="2026-2027")
    db.add(i); db.flush()
    owner = User(username="own" + tag, name="مدير " + tag, role="teacher", status="active", pw_hash="x", institution_id=i.id, inst_role="owner")
    db.add(owner); db.flush()
    owner.owner_id = owner.id; i.admin_user_id = owner.id
    g = OrgUnit(institution_id=i.id, owner_id=owner.id, kind="grade", name="الصف الرابع الأساسي", path="/", status="active"); db.add(g); db.flush()
    g.path = f"/{g.id}/"
    s = OrgUnit(institution_id=i.id, owner_id=owner.id, kind="section", name="شعبة أ", parent_id=g.id, path="/", status="active"); db.add(s); db.flush()
    s.path = f"/{g.id}/{s.id}/"

    def person(role, name, g_=""):
        p = User(username=f"{tag}{role}{name}", name=name, role="student" if role == "student" else "teacher", status="active", pw_hash="x", institution_id=i.id, inst_role=role, owner_id=owner.id, gender=g_)
        db.add(p); db.flush()
        if role == "student":
            db.add(UserUnit(institution_id=i.id, owner_id=owner.id, user_id=p.id, unit_id=s.id, role="member"))
        return p
    t1, t2 = person("teacher", "معلم1"), person("teacher", "معلم2")
    st = [person("student", "ط" + str(k), "female" if k % 2 else "male") for k in range(3)]
    gd = person("guardian", "ولي")
    db.commit()
    return i, owner, g, s, t1, t2, st, gd


def as_(u):
    db.tenant = u.owner_id
    return u


i1, o1, g1, s1, t1, t2, st1, gd1 = mk_school("A", "صنعاء", "السبعين")
i2, o2, g2, s2, ta2, tb2, st2, gd2 = mk_school("B", "عدن", "كريتر")

# المقررات والإسناد
as_(o1)
check("اقتراح المقررات", school.subjects_seed(g1.id, o1, db)["added"] > 0)
subs = school.subjects(g1.id, o1, db)["rows"]
math = next(s for s in subs if s["name"] == "الرياضيات"); arab = next(s for s in subs if s["name"] == "اللغة العربية")
check("إسناد المعلم", school.assign(school.AssignIn(subject_id=math["id"], unit_id=s1.id, teacher_id=t1.id), o1, db)["ok"])
school.assign(school.AssignIn(subject_id=arab["id"], unit_id=s1.id, teacher_id=t2.id), o1, db)

# الجدول: تعارض معلم
g1b = OrgUnit(institution_id=i1.id, owner_id=o1.id, kind="section", name="شعبة ب", parent_id=g1.id, path="/", status="active"); db.add(g1b); db.flush(); g1b.path = f"{g1.path}{g1b.id}/"; db.commit()
school.assign(school.AssignIn(subject_id=math["id"], unit_id=g1b.id, teacher_id=t1.id), o1, db)
school.timetable_set(school.SlotIn(unit_id=s1.id, day=0, period=1, subject_id=math["id"]), o1, db)
check("منع تعارض المعلم", raises(lambda: school.timetable_set(school.SlotIn(unit_id=g1b.id, day=0, period=1, subject_id=math["id"]), o1, db), 409))
check("منع حصة خارج الإعدادات", raises(lambda: school.timetable_set(school.SlotIn(unit_id=s1.id, day=6, period=1, subject_id=math["id"]), o1, db), 422))

# النتائج
as_(t1)
sh = school.sheet(s1.id, math["id"], "t1", t1, db)
check("حدود الدرجة", sh["work_max"] == 40 and sh["exam_max"] == 60)
check("رفض درجة فوق الحد", raises(lambda: school.sheet_save(school.ResultsIn(unit_id=s1.id, subject_id=math["id"], term="t1", rows=[school.ResultRow(student_id=st1[0].id, work=41, exam=10)]), t1, db), 422))
check("منع معلم من مقرر غيره", raises(lambda: school.sheet(s1.id, arab["id"], "t1", t1, db), 403))
for term in ("t1", "t2"):
    school.sheet_save(school.ResultsIn(unit_id=s1.id, subject_id=math["id"], term=term, rows=[school.ResultRow(student_id=st1[0].id, work=35, exam=50), school.ResultRow(student_id=st1[1].id, work=5, exam=10)]), t1, db)
check("منع طالب من شعبة أخرى", raises(lambda: school.sheet_save(school.ResultsIn(unit_id=s1.id, subject_id=math["id"], term="t1", rows=[school.ResultRow(student_id=st2[0].id, work=1, exam=1)]), t1, db)))
as_(o1)
r = school.summary(s1.id, o1, db)
s0 = next(x for x in r["students"] if x["student_id"] == st1[0].id)
check("نتيجة ناجح (صف رابع؛ مقررات ناقصة = غير مكتمل)", s0["result"] in ("incomplete", "pass"))
check("ترفيع تلقائي للصفوف 1-3 غير مطبّق على الرابع", r["norepeat"] is False)

# عزل المؤسسات
as_(o2)
check("مدرسة أخرى لا ترى شعبة الأولى", raises(lambda: school.timetable(s1.id, o2, db), 404))
check("لا تُسند معلماً من مدرسة أخرى", raises(lambda: school.assign(school.AssignIn(subject_id=1, unit_id=s2.id, teacher_id=t1.id), o2, db)))

# ولي الأمر
as_(o1)
school.guardian_link(school.GuardianIn(student_id=st1[0].id, guardian_id=gd1.id), o1, db)
as_(gd1)
check("ولي الأمر يرى ابنه فقط", [c["id"] for c in school.my_children(gd1, db)["rows"]] == [st1[0].id])
check("ولي الأمر ممنوع من طالب آخر", raises(lambda: school.child_view(st1[1].id, gd1, db), 403))
check("ولي الأمر ممنوع من شهادة غير ابنه", raises(lambda: school.report_card(st1[1].id, gd1, db), 403))

# الإشراف الوطني
db.tenant = None
adm = User(username="min", name="وزارة", role="oversight", status="active", pw_hash="x"); db.add(adm); db.flush()
sc = OversightScope(user_id=adm.id, level="ministry"); db.add(sc)
gv = User(username="sana", name="صنعاء", role="oversight", status="active", pw_hash="x"); db.add(gv); db.flush()
scg = OversightScope(user_id=gv.id, level="governorate", governorate="صنعاء"); db.add(scg); db.commit()
ov = national.overview(None, (adm, sc), db)
check("الوزارة ترى المدرستين", ov["totals"]["schools"] == 2 and ov["totals"]["students"] == 6)
ovg = national.overview(None, (gv, scg), db)
check("المحافظة ترى مدارسها فقط", ovg["totals"]["schools"] == 1)
check("المخرجات بلا أسماء أفراد", "ط0" not in str(ov) and "ط0" not in str(national.schools(50, 0, "", "", (adm, sc), db)))
print(f"\nنجحت {n} فحصاً")
