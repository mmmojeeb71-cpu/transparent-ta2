"""بيانات توضيحية (وهمية بالكامل) لبوابة المؤسسة بأنواعها الخمسة، لالتقاط لقطات حقيقية من الواجهة الفعلية."""
KIND_AR = {"stage": "مرحلة", "grade": "صف", "section": "شعبة", "faculty": "كلية", "department": "قسم", "specialization": "تخصص", "level": "مستوى",
           "program": "برنامج", "cohort": "دفعة", "group": "مجموعة", "track": "مسار", "halaqa": "حلقة"}
PERMS = {"units.manage": "إدارة الهيكل", "users.manage": "إدارة المستخدمين", "students.manage": "إدارة الطلاب", "attendance.manage": "إدارة الحضور",
         "exams.manage": "إدارة الاختبارات", "content.manage": "إدارة المحتوى", "reports.export": "تصدير التقارير", "grants.delegate": "تفويض الصلاحيات",
         "admissions.manage": "مراجعة طلبات القبول", "backup.create": "إنشاء نسخة احتياطية", "backup.restore": "استعادة نسخة احتياطية", "quran.log": "تسجيل الحفظ والمراجعة"}
ROLES = {"admin": "مدير المؤسسة", "dept_head": "مدير قسم/وحدة", "staff": "موظف إداري", "teacher": "معلم/مدرّس", "student": "طالب", "guardian": "ولي أمر"}
N = [("نورة العتيبي", "s1"), ("خالد المنصوري", "s2"), ("ريم الحربي", "s3"), ("سلطان القحطاني", "s4"), ("هند الزهراني", "s5"), ("فهد الشمري", "s6"),
     ("لمى الغامدي", "s7"), ("ماجد السبيعي", "s8"), ("أروى الدوسري", "s9"), ("تركي العنزي", "s10"), ("جود البلوي", "s11"), ("بدر الحازمي", "s12")]

# (النوع، الاسم، المدير، الأعضاء، [الأبناء])
SPECS = {
    "org": ("university", "جامعة المثال", [
        ("faculty", "كلية الحاسبات وتقنية المعلومات", "", 0, [
            ("department", "قسم علوم الحاسب", "د. هالة المطيري", 0, [
                ("specialization", "الذكاء الاصطناعي", "", 0, [("level", "المستوى الأول", "", 38, []), ("level", "المستوى الثاني", "", 31, [])]),
                ("specialization", "هندسة البرمجيات", "", 0, [("level", "المستوى الأول", "", 42, [])])]),
            ("department", "قسم نظم المعلومات", "د. عادل السقاف", 0, [])]),
        ("faculty", "كلية الطب والعلوم الصحية", "", 0, [
            ("department", "قسم الطب البشري", "د. منى الحارثي", 0, [("specialization", "الطب العام", "", 0, [("level", "المستوى الأول", "", 55, [])])]),
            ("department", "قسم طب الأسنان", "", 0, [])]),
        ("faculty", "كلية الهندسة", "", 0, [("department", "قسم الهندسة المدنية", "", 0, []), ("department", "قسم الهندسة المعمارية", "", 0, [])])]),
    "org-school": ("school", "مدرسة النور النموذجية", [
        ("stage", "التعليم الأساسي", "", 0, [
            ("grade", "الصف الأول الأساسي", "", 0, [("section", "شعبة أ", "", 32, []), ("section", "شعبة ب", "", 30, [])]),
            ("grade", "الصف الثاني الأساسي", "", 0, [("section", "شعبة أ", "", 31, []), ("section", "شعبة ب", "", 29, [])]),
            ("grade", "الصف الثالث الأساسي", "", 0, [("section", "شعبة أ", "", 33, [])])]),
        ("stage", "المرحلة الثانوية", "", 0, [
            ("grade", "الصف الأول الثانوي", "", 0, [("section", "شعبة أ", "", 36, []), ("section", "شعبة ب", "", 35, [])]),
            ("grade", "الصف الثاني الثانوي", "", 0, [("section", "علمي", "", 34, []), ("section", "أدبي", "", 28, [])]),
            ("grade", "الصف الثالث الثانوي", "", 0, [("section", "علمي", "", 33, []), ("section", "أدبي", "", 27, [])])])]),
    "org-college": ("college", "كلية المجتمع التطبيقية", [
        ("department", "قسم الحاسوب", "أ. سامي الرداعي", 0, [("specialization", "برمجة تطبيقات", "", 0, [("level", "المستوى الأول", "", 40, []), ("level", "المستوى الثاني", "", 36, [])])]),
        ("department", "قسم المحاسبة", "أ. وفاء الجبري", 0, [("specialization", "محاسبة مالية", "", 0, [("level", "المستوى الأول", "", 44, [])])]),
        ("department", "قسم التمريض", "", 0, [])]),
    "org-institute": ("institute", "معهد الأفق التقني", [
        ("program", "دبلوم الشبكات", "", 0, [("cohort", "دفعة 2026", "", 0, [("group", "المجموعة الصباحية", "", 24, []), ("group", "المجموعة المسائية", "", 21, [])])]),
        ("program", "دبلوم التصميم الرقمي", "", 0, [("cohort", "دفعة 2026", "", 0, [("group", "المجموعة الصباحية", "", 26, [])])]),
        ("program", "اللغة الإنجليزية", "", 0, [])]),
    "org-quran": ("quran", "دار الفرقان لتحفيظ القرآن", [
        ("track", "مسار الحفظ", "الشيخ أحمد البناء", 0, [("halaqa", "حلقة الفاتحة", "", 14, []), ("halaqa", "حلقة البقرة", "", 12, []), ("halaqa", "حلقة آل عمران", "", 15, [])]),
        ("track", "مسار المراجعة", "", 0, [("halaqa", "حلقة المراجعة المسائية", "", 18, [])]),
        ("track", "مسار التلقين والتجويد", "", 0, [("halaqa", "حلقة المبتدئين", "", 16, [])])]),
}


def units(profile):
    typ, name, spec = SPECS[profile]
    out, nid = [], [0]
    def walk(items, parent, path):
        for kind, nm, head, mem, kids in items:
            nid[0] += 1; i = nid[0]; p = f"{path}{i}/"
            out.append({"id": i, "kind": kind, "kind_label": KIND_AR[kind], "name": nm, "code": "", "parent_id": parent, "head": head, "head_user_id": None,
                        "status": "active", "members": mem, "path": p})
            walk(kids, i, p)
    walk(spec, None, "/")
    return out


def me(profile):
    typ, name, _ = SPECS[profile]
    return {"institution": {"id": 3, "name": name, "type": typ, "country": "اليمن", "brand": {}}, "role": "owner", "role_label": "مالك المؤسسة", "perms": sorted(PERMS),
            "all_perms": PERMS, "roles": ROLES, "kinds": KIND_AR, "whole": True, "legacy_tools": True}


def reply(profile, method, p, q):
    typ = SPECS[profile][0]
    if p == "/api/me":
        return {"id": 9, "name": "أ. منى الحارثي", "username": "org", "role": "teacher", "perms": [], "mode": "cloud", "institution_id": 3, "inst_role": "owner", "home": "/org", "features": {}}
    if p == "/api/org/me": return me(profile)
    if p == "/api/org/units": return {"rows": units(profile)}
    if p == "/api/org/stats":
        return {"totals": {"units": len(units(profile)), "students": 412, "staff": 38, "invited": 3, "suspended": 0, "archived": 1, "users": 450}, "by_kind": {}, "units": [], "learning": {}}
    if p == "/api/org/users":
        rows = [("د. هالة المطيري", "dept_head"), ("أ. صالح البكري", "teacher"), ("أ. سمر الأهدل", "teacher"), ("أ. ياسر الصبري", "staff"), ("نورة العتيبي", "student"), ("خالد المنصوري", "student"), ("ريم الحربي", "student")]
        return {"total": 412, "rows": [{"id": 20 + i, "name": n, "username": f"u{i}", "email": f"u{i}@example.edu" if r != "student" else "", "role": r, "role_label": ROLES[r],
                "status": "active" if i != 3 else "invited", "units": [units(profile)[min(i + 2, 6)]["name"]], "unit_ids": [], "last_login": "2026-11-12 09:%02d" % (10 + i)} for i, (n, r) in enumerate(rows)]}
    if p == "/api/org/grants":
        return {"rows": [{"id": 1, "user_id": 20, "user": "د. هالة المطيري", "perm": "attendance.manage", "label": "إدارة الحضور", "unit": "قسم علوم الحاسب", "expires": "", "by": 9},
                         {"id": 2, "user_id": 20, "user": "د. هالة المطيري", "perm": "exams.manage", "label": "إدارة الاختبارات", "unit": "قسم علوم الحاسب", "expires": "", "by": 9},
                         {"id": 3, "user_id": 20, "user": "د. هالة المطيري", "perm": "reports.export", "label": "تصدير التقارير", "unit": "قسم علوم الحاسب", "expires": "", "by": 9},
                         {"id": 4, "user_id": 21, "user": "أ. صالح البكري", "perm": "content.manage", "label": "إدارة المحتوى", "unit": "كل المؤسسة", "expires": "2026-12-30", "by": 9}]}
    if p == "/api/teach/roster": return {"unit": {"id": 1, "name": units(profile)[0]["name"]}, "rows": [{"id": 100 + i, "name": n, "username": u} for i, (n, u) in enumerate(N)]}
    if p == "/api/teach/attendance":
        st = ["present", "present", "late", "present", "absent", "present", "present", "excused", "present", "present", "late", "present"]
        return {"day": q.get("day", "2026-11-12"), "taken": True, "rows": [{"id": 100 + i, "name": n, "username": u, "status": st[i], "note": "" if i != 7 else "عذر طبي"} for i, (n, u) in enumerate(N)]}
    if p == "/api/teach/assessments":
        return {"rows": [{"id": 1, "title": "اختبار الفصل الأول", "kind": "midterm", "max": 30, "weight": 30, "date": "2026-11-02", "published": True, "graded": 38},
                         {"id": 2, "title": "واجب الأسبوع الرابع", "kind": "homework", "max": 10, "weight": 10, "date": "2026-11-09", "published": False, "graded": 31},
                         {"id": 3, "title": "كويز قصير — الوحدة 3", "kind": "quiz", "max": 10, "weight": 0, "date": "2026-11-11", "published": False, "graded": 0}]}
    if p == "/api/teach/posts": return {"rows": []}
    if p == "/api/org/admissions":
        names = ["أحمد صالح الحداد", "مريم عبدالله النجار", "يوسف علي الشرعبي", "سلمى حسن المقطري", "عمر خالد البحري"]
        return {"total": 23, "rows": [{"ref": "TTS-%06X" % (0xA10F2 + i), "name": n, "email": "", "phone": "", "guardian": "", "guardian_phone": "", "previous": "", "notes": "", "unit_id": 1,
                "unit": units(profile)[min(i + 1, 5)]["name"], "status": ["review", "review", "need_info", "approved", "review"][i], "label": ["قيد المراجعة", "قيد المراجعة", "مطلوب استكمال", "مقبول", "قيد المراجعة"][i],
                "review_notes": "", "internal": "", "created": "2026-11-1%d 10:%02d" % (i, 12 + i), "user_id": None} for i, n in enumerate(names)]}
    if p == "/api/org/admissions/settings": return {"open": True, "required_docs": "صورة الهوية، شهادة آخر مرحلة، صورة شخصية", "min_docs": 2}
    if p == "/api/org/terms": return {"rows": [{"id": 1, "name": "2026/2027", "kind": "year", "parent_id": None, "starts": "2026-09-01", "ends": "2027-06-30", "current": True},
                                               {"id": 2, "name": "الفصل الأول", "kind": "term", "parent_id": 1, "starts": "2026-09-01", "ends": "2027-01-15", "current": True}]}
    if p == "/api/chat/rooms":
        return {"rows": [{"id": 1, "name": "غرفة اجتماع الموظفين والإدارة", "kind": "staff", "unread": 2, "roles": [], "unit_id": None},
                         {"id": 2, "name": "غرفة أولياء الأمور", "kind": "guardians", "unread": 0, "roles": [], "unit_id": None},
                         {"id": 3, "name": "لجنة الاختبارات", "kind": "custom", "unread": 0, "roles": ["المدير", "المعلم"], "unit_id": None}], "can_manage": True}
    if p == "/api/chat/rooms/1/messages":
        rows = [("أ. صالح البكري", "معلم/مدرّس", "09:12", "صباح الخير، جدول الاختبارات النصفية جاهز للمراجعة."), ("د. هالة المطيري", "مدير قسم/وحدة", "09:15", "تمت المراجعة. نبدأ الأحد القادم بإذن الله."),
                ("أ. منى الحارثي", "مالك المؤسسة", "09:20", "ممتاز. رابط الاجتماع الأسبوعي: https://meet.example.org/weekly"), ("أ. سمر الأهدل", "معلم/مدرّس", "09:24", "وصلني، شكراً.")]
        return {"rows": [{"id": 10 + i, "user_id": 20 + i, "name": n, "role": r, "body": b, "deleted": False, "at": t, "mine": i == 2, "can_del": i == 2} for i, (n, r, t, b) in enumerate(rows)], "more": False}
    if p == "/api/org/seed/templates": return {"rows": [{"id": "uni:medicine", "label": "كلية الطب والعلوم الصحية"}, {"id": "uni:computer", "label": "كلية الحاسوب وتقنية المعلومات"}], "school": typ == "school"}
    if p == "/api/org/branding": return {"logo": "", "banner": "", "tagline": "", "color": "", "lat": None, "lng": None, "address": ""}
    if p == "/api/backup/me":
        return {"kind": "inst", "whole": True, "can_create": True, "can_restore": True, "can_auto": True, "policy": {"keep": 5, "files": 1, "max_mb": 200}, "auto": {"every": "daily", "files": 0}, "units": 9,
                "items": [{"id": 5, "at": "2026-11-14 02:00", "kind": "auto", "status": "ok", "size": 3481200, "note": "تلقائية", "detail": "5320 سجل", "scoped": False, "files": False, "counts": 5320, "restore_state": "", "restore_at": "", "restore_detail": ""},
                          {"id": 4, "at": "2026-11-13 02:00", "kind": "auto", "status": "ok", "size": 3470100, "note": "تلقائية", "detail": "5291 سجل", "scoped": False, "files": False, "counts": 5291, "restore_state": "", "restore_at": "", "restore_detail": ""},
                          {"id": 3, "at": "2026-11-11 16:40", "kind": "manual", "status": "ok", "size": 4120000, "note": "قبل بدء الفصل", "detail": "5110 سجل، 12 ملف", "scoped": False, "files": True, "counts": 5110, "restore_state": "ok", "restore_at": "2026-11-11 17:05", "restore_detail": "أُعيد 4 وأُضيف 0"}]}
    return None


STUDENT_ME = {"id": 100, "name": "نورة العتيبي", "username": "s1", "role": "student", "perms": [], "mode": "cloud", "kind": "طالب", "batch": "", "institution_id": 3, "inst_role": "student", "home": "/student"}
STUDENT_MY = {"units": [{"id": 5, "name": "الصف الأول الثانوي — شعبة أ"}],
              "posts": [{"title": "واجب الرياضيات — المعادلات", "body": "حل التمارين 1 إلى 8 وتسليمها يوم الأحد.", "url": "", "kind": "homework", "unit": "الصف الأول الثانوي", "at": "2026-11-12 08:30"},
                        {"title": "رابط الحصة الإضافية", "body": "حصة مراجعة قبل الاختبار.", "url": "https://meet.example.org/review", "kind": "link", "unit": "الصف الأول الثانوي", "at": "2026-11-11 19:00"}],
              "attendance": {"present": 41, "absent": 2, "late": 3, "excused": 1},
              "grades": [{"title": "اختبار الفصل الأول", "kind": "midterm", "score": 27, "max": 30, "unit": "الصف الأول الثانوي", "date": "2026-11-02"},
                         {"title": "واجب الأسبوع الثالث", "kind": "homework", "score": 9, "max": 10, "unit": "الصف الأول الثانوي", "date": "2026-10-26"}]}
