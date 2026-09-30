"""محرك التقارير: يبني جداول تفصيلية لكل بيانات النظام ويصدّرها بصيغ CSV / Excel / PDF / Word / HTML / JSON."""
import csv, io, json, re, zipfile
from datetime import datetime, timedelta

from . import config as C
from .core import KIND_LABELS, S, fmt_dt, local_dt
from .database import (Attempt, Attendance, AuditLog, Batch, LabSession, Material, Notification,
                       PermissionGrant, Quiz, SyncLog, SyncQueue, User, now)

ST_AR = {"present": "حاضر", "late": "متأخر", "excused": "معذور", "absent": "غائب"}
CH_AR = {"local": "محلي", "cloud": "عبر الإنترنت", "manual": "يدوي"}
MODE_AR = {"local": "محلي فقط", "online": "عبر الإنترنت فقط", "both": "محلي + إنترنت"}
LVL_AR = {"info": "عادي", "warning": "تحذير", "critical": "حرج"}
ROLE_AR = {"admin": "معيد", "delegate": "مندوب", "student": "طالب"}
FLAG_AR = {"leave": "مغادرة الصفحة", "copy": "محاولة نسخ", "paste": "محاولة لصق", "cut": "محاولة قص", "contextmenu": "قائمة الفأرة",
           "fullscreen_exit": "خروج من ملء الشاشة", "print": "محاولة طباعة", "multi_tab": "تبويبات متعددة",
           "fast": "تسليم سريع جداً", "late": "تسليم متأخر", "server_submit": "سلّمه الخادم"}


def pct(a, b):
    return round(100 * a / b, 1) if b else 0.0


def flags_text(raw):
    try:
        d = json.loads(raw or "{}")
    except ValueError:
        return ""
    return "، ".join(f"{FLAG_AR.get(k, k)}×{v}" if v > 1 else FLAG_AR.get(k, k) for k, v in d.items())


def _d(s, end=False):
    try:
        dt = datetime.strptime(s, "%Y-%m-%d") - timedelta(hours=C.TZ_OFFSET_HOURS)
        return dt + timedelta(days=1) if end else dt
    except (TypeError, ValueError):
        return None


class Ctx:
    """يحمّل البيانات مرة واحدة حسب المرشحات ليعيد استخدامها كل تقرير."""

    def __init__(self, db, f):
        self.db, self.f = db, f
        self.batches = {b.id: b.name for b in db.query(Batch)}
        us = db.query(User).filter(User.role != "admin")
        if f.get("batch_id"):
            us = us.filter(User.batch_id == int(f["batch_id"]))
        if f.get("user_id"):
            us = us.filter(User.id == int(f["user_id"]))
        self.users = us.order_by(User.name, User.username).all()
        ss = db.query(LabSession)
        if f.get("session_id"):
            ss = ss.filter(LabSession.id == int(f["session_id"]))
        if _d(f.get("date_from")):
            ss = ss.filter(LabSession.created_at >= _d(f["date_from"]))
        if _d(f.get("date_to")):
            ss = ss.filter(LabSession.created_at < _d(f["date_to"], True))
        self.sessions = ss.order_by(LabSession.id).all()
        sids = [s.id for s in self.sessions]
        self.smap = {s.id: s for s in self.sessions}
        self.att = {(a.session_id, a.user_id): a for a in db.query(Attendance).filter(Attendance.session_id.in_(sids))} if sids else {}
        qq = db.query(Quiz).filter(Quiz.session_id.in_(sids)) if sids else db.query(Quiz).filter(Quiz.id < 0)
        if f.get("quiz_id"):
            qq = qq.filter(Quiz.id == int(f["quiz_id"]))
        self.quizzes = qq.order_by(Quiz.id).all()
        qids = [q.id for q in self.quizzes]
        self.attempts = {(a.quiz_id, a.user_id): a for a in db.query(Attempt).filter(Attempt.quiz_id.in_(qids))} if qids else {}
        self.umap = {u.id: u for u in self.users}

    def bname(self, u):
        return self.batches.get(u.batch_id, "—")

    def rel(self, u):
        return [s for s in self.sessions if s.batch_id is None or s.batch_id == u.batch_id]

    def stat(self, u):
        c = {"present": 0, "late": 0, "excused": 0, "absent": 0}
        rel = self.rel(u)
        for s in rel:
            a = self.att.get((s.id, u.id))
            c[a.status if a and a.status in c else "absent"] += 1
        base = len(rel) - c["excused"]
        c["total"], c["pct"] = len(rel), pct(c["present"] + c["late"], base)
        return c

    def qstats(self, u):
        pcs = [pct(a.score, a.total) for q in self.quizzes if (a := self.attempts.get((q.id, u.id))) and a.submitted_at and a.total]
        return (round(sum(pcs) / len(pcs), 1) if pcs else None), len(pcs)


def att_stats(db):
    c = Ctx(db, {})
    return c, {u.id: c.stat(u) for u in c.users}


# ───────────────────────── سجل التقارير ─────────────────────────
REPORTS = {}


def report(key, title, group, filters=(), perm="reports.view", desc=""):
    def deco(fn):
        REPORTS[key] = dict(fn=fn, title=title, group=group, filters=list(filters), perm=perm, desc=desc)
        return fn
    return deco


def catalog():
    return [{"key": k, "title": v["title"], "group": v["group"], "filters": v["filters"], "perm": v["perm"], "desc": v["desc"]}
            for k, v in REPORTS.items()]


def run(db, key, f=None):
    f = {k: v for k, v in (f or {}).items() if v not in (None, "", "0")}
    meta = REPORTS[key]
    out = meta["fn"](Ctx(db, f), f)
    out.setdefault("summary", [])
    out.update(key=key, title=meta["title"], org=S(db, "org_name"), footer=S(db, "report_footer"),
               generated=fmt_dt(now(), "%Y-%m-%d %H:%M"), filters_used={k: v for k, v in f.items()})
    return out


# ───────────────────────── التقارير ─────────────────────────
@report("overview", "ملخص عام للنظام", "عام", desc="أهم المؤشرات في صفحة واحدة")
def r_overview(c, f):
    db = c.db
    stats = [c.stat(u) for u in c.users if u.role in ("student", "delegate")]
    qa = [pct(a.score, a.total) for a in c.attempts.values() if a.submitted_at and a.total]
    since = now() - timedelta(days=7)
    rows = [["عدد الطلاب", len([u for u in c.users if u.role == "student"])], ["عدد المناديب", len([u for u in c.users if u.role == "delegate"])],
            ["عدد الدفعات", len(c.batches)], ["عدد المحاضرات", len(c.sessions)], ["عدد الكويزات", len(c.quizzes)],
            ["محاولات كويز مُسلَّمة", len(qa)], ["متوسط نسبة الحضور %", round(sum(s["pct"] for s in stats) / len(stats), 1) if stats else 0],
            ["متوسط درجات الكويزات %", round(sum(qa) / len(qa), 1) if qa else 0],
            ["طلاب معرَّضون للحرمان (حضور أقل من الحد)", sum(1 for s in stats if s["total"] and s["pct"] < S(db, "att_low_threshold"))],
            ["عدد المواد", db.query(Material).count()], ["مواد بانتظار الموافقة", db.query(Material).filter_by(status="pending").count()],
            ["أحداث أمنية حرجة (آخر 7 أيام)", db.query(AuditLog).filter(AuditLog.level == "critical", AuditLog.at > since).count()],
            ["تحذيرات (آخر 7 أيام)", db.query(AuditLog).filter(AuditLog.level == "warning", AuditLog.at > since).count()],
            ["تنبيهات غير مقروءة", db.query(Notification).filter_by(read=0).count()],
            ["عناصر بانتظار المزامنة", db.query(SyncQueue).filter_by(done=0).count()]]
    return {"columns": ["المؤشر", "القيمة"], "rows": rows}


@report("attendance_matrix", "جدول الحضور الكامل (طلاب × محاضرات)", "الحضور", ("batch", "session", "dates"),
        desc="كل طالب مقابل كل محاضرة مع الإجماليات")
def r_att_matrix(c, f):
    cols = ["الطالب", "المستخدم", "الدفعة"] + [f"{s.title} ({fmt_dt(s.created_at, '%m-%d')})" for s in c.sessions] + \
           ["حاضر", "متأخر", "معذور", "غائب", "النسبة %"]
    rows = []
    for u in c.users:
        st, cells = c.stat(u), []
        for s in c.sessions:
            if not (s.batch_id is None or s.batch_id == u.batch_id):
                cells.append("—")
                continue
            a = c.att.get((s.id, u.id))
            cells.append(ST_AR.get(a.status if a else "absent", "غائب"))
        rows.append([u.name or u.username, u.username, c.bname(u)] + cells + [st["present"], st["late"], st["excused"], st["absent"], st["pct"]])
    return {"columns": cols, "rows": rows, "summary": [("عدد الطلاب", len(rows)), ("عدد المحاضرات", len(c.sessions))]}


@report("attendance_by_student", "ملخص الحضور لكل طالب", "الحضور", ("batch", "dates"))
def r_att_student(c, f):
    low = S(c.db, "att_low_threshold")
    rows = []
    for u in c.users:
        s = c.stat(u)
        rows.append([u.name or u.username, u.username, c.bname(u), s["total"], s["present"], s["late"], s["excused"], s["absent"], s["pct"],
                     "معرَّض للحرمان" if s["total"] and s["pct"] < low else "منتظم"])
    rows.sort(key=lambda r: r[8])
    return {"columns": ["الطالب", "المستخدم", "الدفعة", "المحاضرات", "حاضر", "متأخر", "معذور", "غائب", "نسبة الحضور %", "الحالة"], "rows": rows,
            "summary": [("حد الحرمان %", low)]}


@report("attendance_by_session", "ملخص الحضور لكل محاضرة", "الحضور", ("batch", "dates"))
def r_att_session(c, f):
    rows = []
    for s in c.sessions:
        tg = [u for u in c.users if s.batch_id is None or s.batch_id == u.batch_id]
        cnt = {"present": 0, "late": 0, "excused": 0, "absent": 0}
        for u in tg:
            a = c.att.get((s.id, u.id))
            cnt[a.status if a and a.status in cnt else "absent"] += 1
        rows.append([s.title, fmt_dt(s.created_at), c.batches.get(s.batch_id, "الكل"), MODE_AR.get(s.att_mode, "—"), len(tg),
                     cnt["present"], cnt["late"], cnt["excused"], cnt["absent"], pct(cnt["present"] + cnt["late"], len(tg) - cnt["excused"])])
    return {"columns": ["المحاضرة", "التاريخ", "الدفعة", "طريقة التحضير", "المستهدفون", "حاضر", "متأخر", "معذور", "غائب", "النسبة %"], "rows": rows}


@report("attendance_log", "سجل التحضير التفصيلي", "الحضور", ("batch", "session", "user", "dates"),
        desc="من حضر، متى، من أين (IP)، وبأي طريقة")
def r_att_log(c, f):
    rows = []
    for (sid, uid), a in sorted(c.att.items(), key=lambda kv: kv[1].at or now()):
        u, s = c.umap.get(uid), c.smap.get(sid)
        if u and s:
            rows.append([s.title, u.name or u.username, u.username, ST_AR.get(a.status, a.status), CH_AR.get(a.channel, a.channel),
                         fmt_dt(a.at, "%Y-%m-%d %H:%M:%S"), a.ip, a.note, a.marked_by])
    return {"columns": ["المحاضرة", "الطالب", "المستخدم", "الحالة", "الطريقة", "الوقت", "IP", "ملاحظة", "سجّله"], "rows": rows}


def _qlabel(c, q):
    s = c.smap.get(q.session_id)
    return f"{s.title if s else ''}: {q.title}"


@report("quiz_matrix", "جدول درجات الكويزات (طلاب × كويزات)", "الكويزات", ("batch", "session", "quiz", "dates"))
def r_quiz_matrix(c, f):
    cols = ["الطالب", "المستخدم", "الدفعة"] + [_qlabel(c, q) for q in c.quizzes] + ["المتوسط %", "عدد الكويزات المُسلَّمة"]
    rows = []
    for u in c.users:
        cells = []
        for q in c.quizzes:
            a = c.attempts.get((q.id, u.id))
            cells.append(f"{a.score}/{a.total} ({pct(a.score, a.total)}%)" if a and a.submitted_at else "—")
        avg, n = c.qstats(u)
        rows.append([u.name or u.username, u.username, c.bname(u)] + cells + [avg if avg is not None else "—", n])
    return {"columns": cols, "rows": rows}


@report("quiz_by_quiz", "ملخص إحصائي لكل كويز", "الكويزات", ("batch", "session", "quiz", "dates"))
def r_quiz_summary(c, f):
    rows = []
    for q in c.quizzes:
        at = [a for (qid, _), a in c.attempts.items() if qid == q.id and a.submitted_at and a.total]
        ps = [pct(a.score, a.total) for a in at]
        dur = [(a.submitted_at - a.started_at).total_seconds() for a in at]
        ok = sum(1 for p in ps if p >= q.pass_percent)
        rows.append([_qlabel(c, q), len(json.loads(q.questions or "[]")), f"{q.duration // 60} د", len(at),
                     round(sum(ps) / len(ps), 1) if ps else "—", max(ps) if ps else "—", min(ps) if ps else "—",
                     ok, pct(ok, len(at)), f"{int(sum(dur) / len(dur) // 60)}:{int(sum(dur) / len(dur) % 60):02d}" if dur else "—"])
    return {"columns": ["الكويز", "الأسئلة", "المدة", "المُسلِّمون", "المتوسط %", "الأعلى %", "الأدنى %", "الناجحون", "نسبة النجاح %", "متوسط الزمن"], "rows": rows}


@report("quiz_results", "نتائج الكويزات التفصيلية (محاولة بمحاولة)", "الكويزات", ("batch", "session", "quiz", "dates"))
def r_quiz_results(c, f):
    rows = []
    for (qid, uid), a in sorted(c.attempts.items(), key=lambda kv: kv[1].started_at or now()):
        q = next((x for x in c.quizzes if x.id == qid), None)
        u = c.umap.get(uid)
        if not (q and u and a.submitted_at):
            continue
        p = pct(a.score, a.total)
        d = (a.submitted_at - a.started_at).total_seconds()
        rows.append([_qlabel(c, q), u.name or u.username, u.username, c.bname(u), a.score, a.total, p, "ناجح" if p >= q.pass_percent else "راسب",
                     fmt_dt(a.started_at, "%H:%M:%S"), fmt_dt(a.submitted_at, "%H:%M:%S"), f"{int(d // 60)}:{int(d % 60):02d}",
                     a.leaves or 0, a.auto or "", flags_text(a.flags), a.ip])
    return {"columns": ["الكويز", "الطالب", "المستخدم", "الدفعة", "الدرجة", "من", "النسبة %", "النتيجة", "البدء", "التسليم", "الزمن", "المغادرات",
                        "تسليم تلقائي", "مؤشرات الاشتباه", "IP"], "rows": rows}


@report("quiz_questions", "تحليل أسئلة الكويز (الأصعب والأسهل)", "الكويزات", ("quiz",), desc="اختر كويزاً: نسبة الصواب لكل سؤال")
def r_quiz_questions(c, f):
    rows = []
    for q in c.quizzes[:1]:
        qs = json.loads(q.questions or "[]")
        stat = {}
        for (qid, _), a in c.attempts.items():
            if qid != q.id or not a.submitted_at:
                continue
            for k, v in json.loads(a.answers or "{}").items():
                if not k.isdigit() or int(k) >= len(qs):
                    continue
                st = stat.setdefault(int(k), {"n": 0, "ok": 0, "wrong": {}})
                st["n"] += 1
                if v == qs[int(k)]["answer"]:
                    st["ok"] += 1
                else:
                    st["wrong"][v] = st["wrong"].get(v, 0) + 1
        for i, item in enumerate(qs):
            st = stat.get(i, {"n": 0, "ok": 0, "wrong": {}})
            top = max(st["wrong"], key=st["wrong"].get) if st["wrong"] else None
            rows.append([i + 1, item["q"][:120], st["n"], st["ok"], pct(st["ok"], st["n"]), item["options"][item["answer"]][:60],
                         item["options"][top][:60] if top is not None and top < len(item["options"]) else "—"])
        rows.sort(key=lambda r: r[4])
    return {"columns": ["#", "السؤال", "أجاب", "صحيح", "نسبة الصواب %", "الإجابة الصحيحة", "أكثر خطأ اختاره الطلاب"], "rows": rows,
            "summary": [("الكويز", _qlabel(c, c.quizzes[0]) if c.quizzes else "اختر كويزاً من المرشحات")]}


@report("student_full", "السجل الكامل لطالب", "الطلاب", ("user",), perm="reports.view", desc="اختر طالباً: حضوره ودرجاته وكل شيء عنه")
def r_student_full(c, f):
    rows = []
    for u in c.users[:1]:
        for s in c.rel(u):
            a = c.att.get((s.id, u.id))
            qs = []
            for q in [x for x in c.quizzes if x.session_id == s.id]:
                at = c.attempts.get((q.id, u.id))
                qs.append(f"{q.title}: {at.score}/{at.total}" if at and at.submitted_at else f"{q.title}: —")
            rows.append([s.title, fmt_dt(s.created_at), ST_AR.get(a.status if a else "absent", "غائب"), CH_AR.get(a.channel, "") if a else "",
                         fmt_dt(a.at, "%H:%M") if a else "", " | ".join(qs) or "—"])
    u = c.users[0] if c.users else None
    sm = []
    if u:
        st, (avg, n) = c.stat(u), c.qstats(u)
        sm = [("الطالب", f"{u.name or u.username} ({u.username})"), ("الدفعة", c.bname(u)), ("نسبة الحضور %", st["pct"]),
              ("حاضر/متأخر/معذور/غائب", f"{st['present']}/{st['late']}/{st['excused']}/{st['absent']}"),
              ("متوسط الكويزات %", avg if avg is not None else "—"), ("آخر دخول", fmt_dt(u.last_login) or "—")]
    return {"columns": ["المحاضرة", "التاريخ", "الحضور", "الطريقة", "وقت الحضور", "الكويزات"], "rows": rows, "summary": sm}


@report("at_risk", "الطلاب المعرَّضون للخطر (حضور أو درجات ضعيفة)", "الطلاب", ("batch", "dates"))
def r_at_risk(c, f):
    low, ps = S(c.db, "att_low_threshold"), S(c.db, "default_pass_percent")
    rows = []
    for u in c.users:
        st, (avg, n) = c.stat(u), c.qstats(u)
        why = []
        if st["total"] and st["pct"] < low:
            why.append(f"حضور {st['pct']}% أقل من {low}%")
        if avg is not None and avg < ps:
            why.append(f"متوسط كويزات {avg}% أقل من {ps}%")
        if why:
            rows.append([u.name or u.username, u.username, c.bname(u), st["pct"], avg if avg is not None else "—", st["absent"], "؛ ".join(why)])
    return {"columns": ["الطالب", "المستخدم", "الدفعة", "الحضور %", "متوسط الكويزات %", "مرات الغياب", "السبب"], "rows": rows}


def similar_pairs(qs, entries, min_wrong):
    """entries: [(اسم, Attempt)] → أزواج تتطابق أخطاؤهم بشكل مريب."""
    parsed = [(n, json.loads(a.answers or "{}")) for n, a in entries]
    out = []
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            (n1, A), (n2, B) = parsed[i], parsed[j]
            common = [k for k in A if k in B and k.isdigit() and int(k) < len(qs)]
            if len(common) < 5:
                continue
            same = sum(1 for k in common if A[k] == B[k] and A[k] != qs[int(k)]["answer"])
            both = sum(1 for k in common if A[k] != qs[int(k)]["answer"] and B[k] != qs[int(k)]["answer"])
            if min_wrong and same >= min_wrong and both and same / both >= 0.8:
                out.append((n1, n2, same, both, len(common)))
    return out


@report("suspicious", "الاشتباه بالغش والمخالفات", "الأمان", ("batch", "session", "quiz", "dates"),
        desc="مغادرة الصفحة، تسليم سريع، وتطابق أخطاء بين طلاب")
def r_suspicious(c, f):
    rows = []
    for (qid, uid), a in c.attempts.items():
        q = next((x for x in c.quizzes if x.id == qid), None)
        u = c.umap.get(uid)
        if not (q and u and a.submitted_at):
            continue
        ft = flags_text(a.flags)
        if ft or a.auto:
            rows.append(["مخالفات أثناء الكويز", _qlabel(c, q), f"{u.name or u.username} ({u.username})", (ft + (f" — {a.auto}" if a.auto else "")).strip(" —"), a.ip])
    mw = S(c.db, "similar_wrong_min")
    for q in c.quizzes:
        qs = json.loads(q.questions or "[]")
        ent = [((c.umap[uid].name or c.umap[uid].username), a) for (qid, uid), a in c.attempts.items() if qid == q.id and a.submitted_at and uid in c.umap]
        for n1, n2, same, both, com in similar_pairs(qs, ent, mw):
            rows.append(["تطابق أخطاء", _qlabel(c, q), f"{n1} ↔ {n2}", f"أخطأ الاثنان في {both} سؤالاً واختارا نفس الإجابة الخاطئة في {same} من أصل {com} سؤالاً مشتركاً", ""])
    return {"columns": ["النوع", "الكويز", "الطالب/الطالبان", "التفاصيل", "IP"], "rows": rows}


@report("students", "قائمة الحسابات", "الطلاب", ("batch",), perm="students.view")
def r_students(c, f):
    rows = [[u.name or u.username, u.username, u.email, ROLE_AR.get(u.role, u.role), c.bname(u), "فعّال" if u.active != 0 else "معطّل",
             "مربوط" if u.device_id else "غير مربوط", fmt_dt(u.last_login), u.last_ip, fmt_dt(u.created_at, "%Y-%m-%d")] for u in c.users]
    return {"columns": ["الاسم", "المستخدم", "الإيميل", "الدور", "الدفعة", "الحالة", "الجهاز", "آخر دخول", "آخر IP", "تاريخ الإنشاء"], "rows": rows}


@report("batches", "إحصائيات الدفعات", "الطلاب", (), perm="students.view")
def r_batches(c, f):
    rows = []
    for bid, name in c.batches.items():
        us = [u for u in c.users if u.batch_id == bid]
        st = [c.stat(u) for u in us]
        av = [c.qstats(u)[0] for u in us if c.qstats(u)[0] is not None]
        rows.append([name, len(us), round(sum(s["pct"] for s in st) / len(st), 1) if st else 0, round(sum(av) / len(av), 1) if av else "—"])
    return {"columns": ["الدفعة", "عدد الطلاب", "متوسط الحضور %", "متوسط الكويزات %"], "rows": rows}


@report("materials", "المواد التعليمية", "المواد", (), perm="reports.view")
def r_materials(c, f):
    rows = [[m.title, m.kind, "بانتظار الموافقة" if m.status == "pending" else "معتمدة", m.uploaded_by, c.batches.get(m.batch_id, "الكل"),
             "مسموح" if m.allow_download != 0 else "ممنوع", round((m.size or 0) / 1024), m.downloads or 0, fmt_dt(m.created_at)]
            for m in c.db.query(Material).order_by(Material.id.desc())]
    return {"columns": ["العنوان", "النوع", "الحالة", "رفعها", "الدفعة", "التنزيل", "الحجم KB", "مرات التنزيل", "التاريخ"], "rows": rows}


@report("audit", "سجل الأمان والتدقيق", "الأمان", ("level", "kind", "q", "dates"), perm="audit.view", desc="كل حركة في النظام")
def r_audit(c, f):
    q = c.db.query(AuditLog)
    if f.get("level"):
        q = q.filter(AuditLog.level == f["level"])
    if f.get("kind"):
        q = q.filter(AuditLog.kind == f["kind"])
    if f.get("q"):
        like = f"%{f['q']}%"
        q = q.filter(AuditLog.actor_name.like(like) | AuditLog.detail.like(like) | AuditLog.target.like(like) | AuditLog.ip.like(like))
    if _d(f.get("date_from")):
        q = q.filter(AuditLog.at >= _d(f["date_from"]))
    if _d(f.get("date_to")):
        q = q.filter(AuditLog.at < _d(f["date_to"], True))
    rows = [[fmt_dt(a.at, "%Y-%m-%d %H:%M:%S"), LVL_AR.get(a.level, a.level), KIND_LABELS.get(a.kind, a.kind), a.actor_name, a.target, a.detail, a.ip]
            for a in q.order_by(AuditLog.id.desc()).limit(5000)]
    return {"columns": ["الوقت", "المستوى", "الحدث", "المنفّذ", "الهدف", "التفاصيل", "IP"], "rows": rows}


@report("permissions", "الصلاحيات الممنوحة", "الأمان", (), perm="permissions.manage")
def r_perms(c, f):
    from .core import PERMS
    bn = c.batches
    un = {u.id: (u.name or u.username) for u in c.db.query(User)}
    rows = []
    for g in c.db.query(PermissionGrant).order_by(PermissionGrant.id.desc()):
        tgt = {"user": f"شخص: {un.get(g.target_id, g.target_id)}", "batch": f"دفعة: {bn.get(g.target_id, g.target_id)}",
               "role": f"دور: {ROLE_AR.get(g.target_role, g.target_role)}", "all": "الجميع"}.get(g.target_type, "")
        rows.append([tgt, PERMS.get(g.perm, (g.perm,))[0], "فعّالة" if g.active else "ملغاة", fmt_dt(g.expires_at) or "بدون انتهاء", g.granted_by, fmt_dt(g.created_at), g.note])
    return {"columns": ["الممنوح له", "الصلاحية", "الحالة", "تنتهي", "منحها", "التاريخ", "ملاحظة"], "rows": rows}


@report("sync_log", "سجل المزامنة مع السحابة", "النظام", (), perm="sync.manage")
def r_sync(c, f):
    rows = [[fmt_dt(s.at, "%Y-%m-%d %H:%M:%S"), "رفع" if s.direction == "push" else "استلام", "نجاح" if s.ok else "فشل", s.detail]
            for s in c.db.query(SyncLog).order_by(SyncLog.id.desc()).limit(500)]
    return {"columns": ["الوقت", "الاتجاه", "النتيجة", "التفاصيل"], "rows": rows}


# ───────────────────────── التصدير ─────────────────────────
XL_FILL = {"حاضر": "C6EFCE", "غائب": "FFC7CE", "متأخر": "FFEB9C", "معذور": "DDEBF7", "ناجح": "C6EFCE", "راسب": "FFC7CE",
           "حرج": "FFC7CE", "تحذير": "FFEB9C", "معرَّض للحرمان": "FFC7CE"}
MIME = {"csv": "text/csv; charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "pdf": "application/pdf",
        "json": "application/json", "html": "text/html; charset=utf-8", "zip": "application/zip",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
FORMATS = ["pdf", "xlsx", "csv", "docx", "html", "json"]


def _safe(name):
    return re.sub(r"[^\w\-. ]+", "_", name, flags=re.U).strip() or "report"


def _csv_bytes(r):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(r["columns"])
    w.writerows(r["rows"])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _xlsx(reports):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    thin = Side(style="thin", color="BBBBBB")
    used = set()
    for r in reports:
        nm = re.sub(r"[\[\]\*\?/\\:]", "", r["title"])[:28] or "Sheet"
        while nm in used:
            nm = nm[:25] + str(len(used))
        used.add(nm)
        ws = wb.create_sheet(nm)
        ws.sheet_view.rightToLeft = True
        ws.append([r["title"]])
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([f"تاريخ الإصدار: {r['generated']}" + (f" — {r['org']}" if r.get("org") else "")])
        for k, v in r["summary"]:
            ws.append([k, v])
        ws.append([])
        hr = ws.max_row + 1
        ws.append(r["columns"])
        for cell in ws[hr]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E5F")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        for row in r["rows"]:
            ws.append(row)
            for cell in ws[ws.max_row]:
                cell.alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                if isinstance(cell.value, str) and cell.value in XL_FILL:
                    cell.fill = PatternFill("solid", fgColor=XL_FILL[cell.value])
        for i, col in enumerate(r["columns"], 1):
            w = max([len(str(col))] + [len(str(x[i - 1])) for x in r["rows"][:200] if len(x) >= i])
            ws.column_dimensions[get_column_letter(i)].width = min(48, max(10, w + 3))
        if r["rows"]:
            ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(r['columns']))}{ws.max_row}"
        ws.freeze_panes = ws.cell(row=hr + 1, column=1)
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToHeight = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _html(reports):
    from html import escape as e
    parts = ['<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>تقرير</title><style>'
             'body{font-family:Tahoma,Arial,sans-serif;margin:24px;color:#111}h1{font-size:20px;margin:0}h2{font-size:15px;color:#444;margin:4px 0 12px}'
             'table{border-collapse:collapse;width:100%;font-size:12px;margin-bottom:8px}th{background:#1f4e5f;color:#fff}'
             'th,td{border:1px solid #bbb;padding:5px 7px;text-align:right}tr:nth-child(even) td{background:#f5f8f9}'
             '.meta{color:#666;font-size:12px;margin-bottom:10px}section{page-break-after:always;margin-bottom:30px}'
             '@media print{body{margin:8mm}@page{size:A4 landscape}}</style></head><body>']
    for r in reports:
        parts.append(f'<section><h1>{e(r["title"])}</h1><div class="meta">{e(r.get("org") or "")} — {e(r["generated"])}</div>')
        if r["summary"]:
            parts.append("<table style='width:auto'>" + "".join(f"<tr><th>{e(str(k))}</th><td>{e(str(v))}</td></tr>" for k, v in r["summary"]) + "</table>")
        parts.append("<table><thead><tr>" + "".join(f"<th>{e(str(c))}</th>" for c in r["columns"]) + "</tr></thead><tbody>")
        for row in r["rows"]:
            parts.append("<tr>" + "".join(f"<td>{e(str(v))}</td>" for v in row) + "</tr>")
        parts.append(f'</tbody></table><div class="meta">{len(r["rows"])} صف {("— " + e(r["footer"])) if r.get("footer") else ""}</div></section>')
    parts.append("</body></html>")
    return "".join(parts).encode("utf-8")


def _docx(reports):
    import docx
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.shared import Pt

    def rtl(p):
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        for run in p.runs:
            run._r.get_or_add_rPr().append(OxmlElement("w:rtl"))

    d = docx.Document()
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for i, r in enumerate(reports):
        if i:
            d.add_page_break()
        p = d.add_heading(r["title"], 1)
        rtl(p)
        rtl(d.add_paragraph(f"{r.get('org') or ''} — {r['generated']}"))
        for k, v in r["summary"]:
            rtl(d.add_paragraph(f"{k}: {v}"))
        if not r["columns"]:
            continue
        t = d.add_table(rows=1, cols=len(r["columns"]))
        t.style = "Table Grid"
        t._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
        for j, c in enumerate(r["columns"]):
            cell = t.rows[0].cells[j]
            cell.text = str(c)
            for pp in cell.paragraphs:
                for run in pp.runs:
                    run.bold, run.font.size = True, Pt(8)
                rtl(pp)
        for row in r["rows"]:
            cells = t.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v)
                for pp in cells[j].paragraphs:
                    for run in pp.runs:
                        run.font.size = Pt(8)
                    rtl(pp)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _shaper():
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        rs = arabic_reshaper.ArabicReshaper()
        return lambda s: get_display(rs.reshape(s)) if re.search(r"[\u0600-\u06FF]", s) else s
    except Exception:                                            # noqa: BLE001 — المكتبتان غير مثبتتين
        return lambda s: s


def _pdf(reports):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    if "TTA" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("TTA", str(C.FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("TTA-B", str(C.FONT_DIR / "DejaVuSans-Bold.ttf")))
    ar = _shaper()
    buf = io.BytesIO()
    W, H = landscape(A4)
    footer = reports[0].get("footer", "") if reports else ""

    def deco(canv, doc):
        canv.setFont("TTA", 7)
        canv.setFillColor(colors.grey)
        canv.drawString(20, 12, ar(f"{C.SITE_NAME} — {footer}"[:120]))
        canv.drawRightString(W - 20, 12, f"{doc.page}")

    doc = SimpleDocTemplate(buf, pagesize=(W, H), leftMargin=20, rightMargin=20, topMargin=22, bottomMargin=26,
                            title="Report", author=C.SITE_NAME)
    h1 = ParagraphStyle("h1", fontName="TTA-B", fontSize=14, alignment=2, leading=20)
    meta = ParagraphStyle("m", fontName="TTA", fontSize=8, alignment=2, textColor=colors.grey, leading=12)
    story = []
    for ri, r in enumerate(reports):
        if ri:
            story.append(PageBreak())
        story += [Paragraph(ar(r["title"]), h1), Paragraph(ar(f"{r.get('org') or ''}  {r['generated']}"), meta), Spacer(1, 6)]
        if r["summary"]:
            st = Table([[ar(str(v)), ar(str(k))] for k, v in r["summary"]], hAlign="RIGHT")
            st.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "TTA", 8), ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                                    ("GRID", (0, 0), (-1, -1), .3, colors.lightgrey), ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#eef4f6"))]))
            story += [st, Spacer(1, 8)]
        cols, rows = r["columns"], r["rows"]
        if not rows:
            story.append(Paragraph(ar("لا توجد بيانات"), meta))
            continue
        fixed, per = (2, 9) if len(cols) > 12 else (0, len(cols))
        groups = [list(range(len(cols)))] if not fixed else \
            [list(range(fixed)) + list(range(i, min(i + per, len(cols)))) for i in range(fixed, len(cols), per)]
        for gi, idx in enumerate(groups):
            if gi:
                story.append(Spacer(1, 10))
            fs = 8 if len(idx) <= 8 else 7 if len(idx) <= 11 else 6
            lim = 60 if len(idx) <= 6 else 34 if len(idx) <= 10 else 22
            order = list(reversed(idx))                              # RTL: أول عمود على اليمين
            data = [[ar(str(cols[i])[:lim + 8]) for i in order]]
            for row in rows:
                data.append([ar(str(row[i])[:lim]) if i < len(row) else "" for i in order])
            aw = W - 40
            weights = [max(5, min(lim, max(len(str(data[k][j])) for k in range(0, min(len(data), 60))))) for j in range(len(order))]
            cw = [aw * w / sum(weights) for w in weights]
            t = Table(data, colWidths=cw, repeatRows=1, hAlign="RIGHT")
            style = [("FONT", (0, 0), (-1, -1), "TTA", fs), ("FONT", (0, 0), (-1, 0), "TTA-B", fs), ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                     ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e5f")),
                     ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#bbbbbb")),
                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f7f8")]),
                     ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
            fills = {ar(k): colors.HexColor("#" + v) for k, v in XL_FILL.items()}
            for ri2 in range(1, len(data)):
                for cj, val in enumerate(data[ri2]):
                    if val in fills:
                        style.append(("BACKGROUND", (cj, ri2), (cj, ri2), fills[val]))
            t.setStyle(TableStyle(style))
            story.append(t)
        story.append(Paragraph(ar(f"{len(rows)} صف"), meta))
    doc.build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def render(reports, fmt, name="report"):
    """→ (bytes, mime, filename). لعدة تقارير مع CSV/JSON نحصل على ملف ZIP."""
    fmt = fmt.lower()
    if fmt not in FORMATS:
        raise ValueError("صيغة غير مدعومة")
    stamp = fmt_dt(now(), "%Y%m%d_%H%M")
    base = _safe(name) + "_" + stamp
    if fmt == "csv":
        if len(reports) == 1:
            return _csv_bytes(reports[0]), MIME["csv"], base + ".csv"
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for r in reports:
                zf.writestr(_safe(r["title"]) + ".csv", _csv_bytes(r))
        return z.getvalue(), MIME["zip"], base + "_csv.zip"
    if fmt == "json":
        return json.dumps({"generated": reports[0]["generated"] if reports else "", "reports": reports}, ensure_ascii=False, default=str, indent=1).encode(), \
            MIME["json"], base + ".json"
    fn = {"xlsx": _xlsx, "pdf": _pdf, "html": _html, "docx": _docx}[fmt]
    return fn(reports), MIME[fmt], f"{base}.{fmt}"
