"""بيانات توضيحية (وهمية بالكامل) لالتقاط لقطات حقيقية من واجهة المنصة. لا علاقة لها بأي بيانات فعلية."""
import json, re

NAMES = ["نورة العتيبي", "خالد المنصوري", "ريم الحربي", "سلطان القحطاني", "هند الزهراني", "فهد الشمري", "لمى الغامدي", "ماجد السبيعي",
         "أروى الدوسري", "تركي العنزي", "جود البلوي", "بدر الحازمي", "سارة المالكي", "عمر الشهري", "دانة الرشيدي", "يوسف العمري"]
ME = {"id": 1, "name": "د. سلمان العمران", "username": "demo", "role": "admin", "kind": "دكتور", "perms": [], "mode": "cloud", "institution_id": None,
      "email": "demo@example.com", "home": "/admin", "features": {}}
OPTS = {"time_mode": "total", "shuffle_q": True, "shuffle_opts": True, "allow_back": True, "show_result": "immediate", "pass_percent": 50,
        "max_violations": 3, "require_attendance": True, "email_result": True, "join_minutes": 0}
EVENTS = [
    {"id": 1, "label": "رمز تحضير خاطئ متكرر", "severity": "warn", "actor": NAMES[2], "target": "محاضرة 5 — قواعد البيانات", "read": 0, "at": "09:42", "detail": "4 محاولات خلال دقيقتين", "ip": "10.0.0.8"},
    {"id": 2, "label": "جهاز مشترك بين حسابين", "severity": "high", "actor": NAMES[5], "target": "الدفعة الأولى", "read": 0, "at": "09:31", "detail": "نفس بصمة الجهاز", "ip": "10.0.0.14"},
    {"id": 3, "label": "مغادرة صفحة الكويز", "severity": "warn", "actor": NAMES[8], "target": "كويز الأسبوع 5", "read": 0, "at": "09:12", "detail": "مخالفة 1 من 3", "ip": "10.0.0.21"},
]
STUDENTS = [{"id": 100 + i, "name": n, "username": "s%04d" % (2041 + i * 7), "email": "s%d@example.edu" % (2041 + i * 7), "batch": "الدفعة الأولى" if i % 3 else "الدفعة الثانية",
             "batch_id": 1 if i % 3 else 2, "status": "active" if i != 6 else "suspended", "bound": i != 9, "pending": i == 9, "last_login": "2026-11-10 08:%02d" % (10 + i), "last_ip": "10.0.0.%d" % (10 + i), "present": 5 + (i % 4)}
            for i, n in enumerate(NAMES)]
SESSIONS = [{"id": 5, "title": "محاضرة 5 — قواعد البيانات", "date": "2026-11-10", "batch": "الدفعة الأولى", "batch_id": 1, "subject_id": 1},
            {"id": 4, "title": "محاضرة 4 — النمذجة", "date": "2026-11-03", "batch": "الدفعة الأولى", "batch_id": 1, "subject_id": 1}]
LIVE = {"code": {"code": "4719", "left": 21}, "req_code": True, "att_remaining": 412, "att_total": 600, "mode": "online", "batch": 1,
        "present": [{"id": 100 + i, "name": NAMES[i], "at": "09:%02d:%02d" % (40 + i // 3, 10 + i * 3), "status": "حاضر" if i != 4 else "متأخر", "method": "code", "source": "cloud", "code": True} for i in range(9)],
        "missing": [{"id": 120 + i, "name": NAMES[9 + i], "status": ""} for i in range(5)], "eligible": 14, "quizzes": []}
QUIZZES = [{"id": 7, "title": "كويز الأسبوع 5 — الاستعلامات", "session": "محاضرة 5 — قواعد البيانات", "minutes": 10, "questions": 20, "count": 15, "active": True, "submitted": 9,
            "opts": OPTS, "remaining": 240},
           {"id": 6, "title": "كويز الأسبوع 4 — النمذجة", "session": "محاضرة 4 — النمذجة", "minutes": 8, "questions": 15, "count": 0, "active": False, "submitted": 14, "opts": OPTS, "remaining": 0}]
MONITOR = {"active": True, "rows": [
    {"name": NAMES[0], "invalid": False, "done": False, "answered": 11, "ping_ago": 3, "violations": 0, "risk": 4, "level": "low", "flags": []},
    {"name": NAMES[1], "invalid": False, "done": True, "answered": 15, "ping_ago": None, "violations": 0, "risk": 6, "level": "low", "flags": []},
    {"name": NAMES[5], "invalid": False, "done": False, "answered": 7, "ping_ago": 9, "violations": 2, "risk": 46, "level": "mid", "flags": [{"why": "مغادرة الصفحة مرتين", "pts": 20}, {"why": "نبض متقطع", "pts": 26}]},
    {"name": NAMES[8], "invalid": False, "done": False, "answered": 12, "ping_ago": 2, "violations": 1, "risk": 18, "level": "low", "flags": [{"why": "تبديل نافذة", "pts": 18}]},
    {"name": NAMES[3], "invalid": False, "done": True, "answered": 15, "ping_ago": None, "violations": 0, "risk": 52, "level": "mid", "flags": [{"why": "تطابق أخطاء مع طالب آخر", "pts": 40}, {"why": "تسليم متقارب", "pts": 12}]}],
    "pairs": [{"a_name": NAMES[3], "b_name": NAMES[11], "shared": 4, "ratio": 80, "close_submit": True, "same_ip": False}]}
OVERVIEW = {"rows": [["عدد الطلاب", 120], ["عدد الدفعات", 3], ["عدد المحاضرات", 8], ["نسبة الحضور الكلية %", 87], ["عدد الكويزات", 5], ["عدد المحاولات المسلّمة", 312], ["متوسط نتائج الكويزات %", 74.5], ["نسبة النجاح في الكويزات %", 82], ["طلاب أجهزتهم مربوطة", 109], ["طلاب موقوفون", 2], ["تنبيهات أمنية غير مقروءة", 3], ["إجمالي الأحداث المسجلة", 1840], ["رسائل بانتظار الإرسال", 4], ["آخر مزامنة", "2026-12-13 09:12"]]}
STATE = {"attendance": {"session_id": 5, "title": "محاضرة 5 — قواعد البيانات", "remaining": 412, "total": 600, "req_code": True, "done": False, "status": ""},
         "quiz": {"id": 7, "title": "كويز الأسبوع 5 — الاستعلامات", "minutes": 10, "time_mode": "total", "join_remaining": 300, "submitted": False, "score": None, "total": None,
                  "needs_attendance": False, "in_progress": False}}
QUESTIONS = [{"id": 1, "q": "أي أمر SQL يُستخدم لاسترجاع بيانات من جدول؟", "options": [{"k": 1, "t": "SELECT"}, {"k": 2, "t": "INSERT"}, {"k": 3, "t": "UPDATE"}, {"k": 4, "t": "DELETE"}]}] * 5
STUDENT_ME = {"id": 100, "name": NAMES[0], "username": "s2041", "role": "student", "perms": [], "mode": "cloud", "kind": "طالب", "batch": "الدفعة الأولى", "institution_id": None}

ORG_ME = {"id": 9, "name": "أ. منى الحارثي", "username": "org", "role": "teacher", "perms": [], "mode": "cloud", "institution_id": 3, "inst_role": "owner", "home": "/org", "features": {}}
def _u(i, kind, name, parent, path, members=0, head=""):
    return {"id": i, "kind": kind, "kind_label": {"faculty": "كلية", "department": "قسم", "major": "تخصص", "level": "مستوى"}[kind], "name": name, "code": "", "parent_id": parent,
            "head": head, "head_user_id": None, "status": "active", "members": members, "path": path}
ORG_UNITS = [_u(1, "faculty", "كلية الحاسبات", None, "/1/"), _u(2, "department", "قسم علوم الحاسب", 1, "/1/2/", 0, "د. هالة المطيري"), _u(3, "major", "الذكاء الاصطناعي", 2, "/1/2/3/"),
             _u(4, "level", "المستوى الأول", 3, "/1/2/3/4/", 38), _u(5, "level", "المستوى الثاني", 3, "/1/2/3/5/", 31), _u(6, "department", "قسم نظم المعلومات", 1, "/1/6/", 0, "د. ماجد الدوسري"),
             _u(7, "faculty", "كلية الهندسة", None, "/7/"), _u(8, "department", "قسم الهندسة المدنية", 7, "/7/8/")]
ORG_KINDS = {"faculty": "كلية", "department": "قسم", "major": "تخصص", "level": "مستوى"}
ORG_PERMS = {"units.manage": "إدارة الهيكل", "users.manage": "إدارة المستخدمين", "students.manage": "إدارة الطلاب", "attendance.manage": "التحضير", "exams.manage": "الاختبارات والدرجات",
             "content.manage": "المحتوى", "reports.export": "تصدير التقارير", "grants.delegate": "تفويض الصلاحيات", "admissions.manage": "طلبات القبول", "backup.create": "إنشاء نسخة احتياطية", "backup.restore": "استعادة نسخة"}

def reply(method, path, query):
    p = path
    import shots_org as SO
    a = query.get('_as', '')
    if a in SO.SPECS:
        r = SO.reply(a, method, p, query)
        if r is not None: return r
    if a == 'org-student':
        if p == '/api/me': return SO.STUDENT_ME
        if p == '/api/teach/my': return SO.STUDENT_MY
        if p == '/api/student/state': return {'attendance': None, 'quiz': None}
    if p == "/api/notifications": return {"unread": 3, "rows": []}
    if query.get("_as") == "org":
        if p == "/api/me": return ORG_ME
        if p == "/api/org/me": return {"institution": {"id": 3, "name": "جامعة المثال", "type": "university", "country": "اليمن", "brand": {}}, "role": "owner", "role_label": "مدير المؤسسة",
                                       "perms": sorted(ORG_PERMS), "all_perms": ORG_PERMS, "roles": {"admin": "مدير", "dept_head": "رئيس قسم", "staff": "موظف", "teacher": "معلم", "student": "طالب", "guardian": "ولي أمر"},
                                       "kinds": ORG_KINDS, "whole": True, "legacy_tools": True}
        if p == "/api/org/units": return {"rows": ORG_UNITS}
        if p == "/api/org/stats": return {"totals": {"units": 6, "students": 120, "staff": 14, "invited": 3, "suspended": 0, "archived": 0, "users": 134}, "by_kind": {}, "units": [], "learning": {}, "admissions": {}, "activity": {}}
        if p == "/api/org/users": return {"total": 4, "rows": [{"id": 20 + i, "name": n, "username": "u%d" % i, "role": r, "role_label": rl, "status": "active", "email": "u%d@example.edu" % i, "units": ["قسم علوم الحاسب"], "last_login": "2026-11-10 08:1%d" % i}
                                                             for i, (n, r, rl) in enumerate([("د. هالة المطيري", "dept_head", "رئيس قسم"), ("أ. صالح البكري", "teacher", "معلم"), ("أ. نادية الزبيدي", "staff", "موظف"), ("خالد المنصوري", "student", "طالب")])]}
        if p.startswith("/api/chat/rooms"): return {"rows": [{"id": 1, "name": "غرفة اجتماع الموظفين والإدارة", "kind": "staff", "unread": 2, "roles": [], "unit_id": None}], "can_manage": True}
    if p == "/api/me": return STUDENT_ME if query.get("_as") == "student" else ME
    if p == "/api/meta": return {"quiz_defaults": OPTS, "version": "6.8", "mode": "cloud"}
    if p == "/api/batches": return [{"id": 1, "name": "الدفعة الأولى"}, {"id": 2, "name": "الدفعة الثانية"}]
    if p == "/api/reports/overview": return OVERVIEW
    if p == "/api/reports/trend": return {"columns": [], "rows": [["محاضرة %d" % i, "11-%02d" % (i + 1), v, v, 100] for i, v in enumerate([78, 84, 81, 90, 87, 93, 89, 95])]}
    if p.startswith("/api/admin/events"): return {"rows": EVENTS, "total": 3}
    if p == "/api/admin/status": return {"mode": "cloud", "version": "6.8", "alerts": {"count": 3, "high": 1}, "attendance": {"remaining": 412}, "quiz": {"remaining": 240}, "mail": {"provider": "smtp", "failed": 0, "pending": 0}, "sync": None, "lab": {}}
    if p == "/api/admin/sync/status": return {"mode": "cloud"}
    if p == "/api/admin/students": return STUDENTS
    if p == "/api/admin/sessions": return SESSIONS
    if re.match(r"/api/admin/sessions/\d+/live", p): return LIVE
    if p == "/api/admin/quizzes": return QUIZZES
    if re.match(r"/api/admin/quizzes/\d+/monitor", p): return MONITOR
    if p == "/api/subjects": return [{"id": 1, "name": "قواعد البيانات"}]
    if p == "/api/student/state": return STATE
    if p.startswith("/api/student/quiz/") and p.endswith("/start"): return {"questions": QUESTIONS, "saved": {"1": 1, "2": 3}, "elapsed": 90, "remaining": 510, "violations": 0, "opts": {**OPTS, "per_q": 30}}
    if p.startswith("/api/student/"): return {"ok": True}
    if p == "/api/config": return {"register": True}
    if method != "GET": return {"ok": True}
    return {} if not p.endswith("s") else []
