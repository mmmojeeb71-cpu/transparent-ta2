"""محرك التقارير: كل تقرير دالة ترجع {title, columns, rows}. التصدير: JSON / CSV / Excel (وPDF من صفحة الطباعة)."""
import csv, io, json, re
from statistics import median
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from ..core import KIND_AR, STATUS_AR, admin_only, is_staff, current, csv_safe, get_db, has_perm, log, lt, setting
from ..database import (Attempt, Attendance, Batch, Comment, Event, Grant, LabSession, Material, Outbox, Quiz,
                        Subject, User)
from .quizzes import _selected, qopts

router = APIRouter()


def _int(p, k):
    try:
        return int(p.get(k) or 0)
    except ValueError:
        return 0


def _d(p, k, end=False):
    from datetime import datetime, timedelta
    try:
        d = datetime.strptime(p.get(k, ""), "%Y-%m-%d")
    except ValueError:
        return None
    return d + timedelta(days=1) if end else d


def _pct(a, b):
    return round(100 * a / b, 1) if b else 0


def _students(db, p):
    q = db.query(User).filter_by(role="student")
    if _int(p, "batch_id"):
        q = q.filter(User.batch_id == _int(p, "batch_id"))
    if _int(p, "user_id"):
        q = q.filter(User.id == _int(p, "user_id"))
    return q.order_by(User.name, User.username).all()


def _sessions(db, p):
    q = db.query(LabSession)
    if _int(p, "session_id"):
        q = q.filter(LabSession.id == _int(p, "session_id"))
    if _int(p, "batch_id"):
        q = q.filter((LabSession.batch_id == None) | (LabSession.batch_id == _int(p, "batch_id")))   # noqa: E711
    if _d(p, "date_from"):
        q = q.filter(LabSession.created_at >= _d(p, "date_from"))
    if _d(p, "date_to"):
        q = q.filter(LabSession.created_at < _d(p, "date_to", True))
    return q.order_by(LabSession.id).all()


def _bn(db):
    return {b.id: b.name for b in db.query(Batch)}


def _applies(s, u):
    return not s.batch_id or s.batch_id == u.batch_id


def _tally(db, students, sess):
    att = {(a.session_id, a.user_id): a for a in db.query(Attendance)}
    res = {}
    for u in students:
        c = {"present": 0, "late": 0, "absent": 0, "excused": 0, "n": 0, "cells": []}
        for s in sess:
            if not _applies(s, u):
                c["cells"].append("—")
                continue
            a = att.get((s.id, u.id))
            st = a.status if a else "absent"
            c[st] += 1
            c["n"] += 1
            c["cells"].append(STATUS_AR[st])
        c["pct"] = _pct(c["present"] + c["late"], c["n"])
        res[u.id] = c
    return res


def _attempts(db):
    return {(a.quiz_id, a.user_id): a for a in db.query(Attempt) if a.submitted_at}


# ───────── التقارير
def r_overview(db, p):
    st, sess, qz = _students(db, {}), db.query(LabSession).all(), db.query(Quiz).all()
    t = _tally(db, st, sess)
    att = sum(v["present"] + v["late"] for v in t.values())
    n = sum(v["n"] for v in t.values())
    ats = list(_attempts(db).items())
    pcts = [_pct(a.score, a.total) for _, a in ats if a.total]
    qm = {x.id: x for x in qz}
    passed = sum(1 for (qid, _), a in ats if a.total and qid in qm and _pct(a.score, a.total) >= qopts(qm[qid])["pass_percent"])
    rows = [["عدد الطلاب", len(st)], ["عدد الدفعات", db.query(Batch).count()], ["عدد المحاضرات", len(sess)],
            ["نسبة الحضور الكلية %", _pct(att, n)], ["عدد الكويزات", len(qz)], ["عدد المحاولات المسلّمة", len(ats)],
            ["متوسط نتائج الكويزات %", round(sum(pcts) / len(pcts), 1) if pcts else 0],
            ["نسبة النجاح في الكويزات %", _pct(passed, len(pcts))], ["طلاب أجهزتهم مربوطة", sum(1 for u in st if u.device_id)],
            ["طلاب موقوفون", sum(1 for u in st if u.status != "active")],
            ["تنبيهات أمنية غير مقروءة", db.query(Event).filter(Event.is_read == 0, Event.severity != "info").count()],
            ["إجمالي الأحداث المسجلة", db.query(Event).count()],
            ["رسائل بانتظار الإرسال", db.query(Outbox).filter(Outbox.sent_at == None).count()],   # noqa: E711
            ["آخر مزامنة", setting(db, "last_sync") or "—"]]
    return {"title": "ملخص عام للنظام", "columns": ["المؤشر", "القيمة"], "rows": rows}


def r_trend(db, p):
    """سلسلة حقيقية للوحة القيادة: نسبة الحضور لآخر المحاضرات (قراءة فقط، نفس نطاق التقارير)."""
    st = _students(db, {})
    sess = db.query(LabSession).order_by(LabSession.id.desc()).limit(12).all()[::-1]
    att = {(a.session_id, a.user_id): a for a in db.query(Attendance)}
    rows = []
    for s in sess:
        n = ok = 0
        for u in st:
            if not _applies(s, u):
                continue
            n += 1
            a = att.get((s.id, u.id))
            if a and a.status in ("present", "late"):
                ok += 1
        rows.append([s.title or "", lt(s.created_at, "%m-%d"), _pct(ok, n), ok, n])
    return {"title": "اتجاه الحضور", "columns": ["المحاضرة", "التاريخ", "نسبة الحضور %", "الحاضرون", "المعنيّون"], "rows": rows}


def r_students_master(db, p):
    bn, st = _bn(db), _students(db, p)
    sess = db.query(LabSession).all()
    t = _tally(db, st, sess)
    ev = {}
    for e in db.query(Event).filter(Event.severity != "info"):
        ev[e.actor_id] = ev.get(e.actor_id, 0) + 1
    ats = _attempts(db)
    rows = []
    for u in st:
        mine = [_pct(a.score, a.total) for (q, uid), a in ats.items() if uid == u.id and a.total]
        rows.append([u.name or u.username, u.username, u.email, bn.get(u.batch_id, ""), "نشط" if u.status == "active" else "موقوف",
                     "مربوط" if u.device_id else "غير مربوط", lt(u.last_login), u.last_ip, t[u.id]["pct"],
                     round(sum(mine) / len(mine), 1) if mine else "—", ev.get(u.id, 0)])
    return {"title": "بيانات الطلاب الكاملة",
            "columns": ["الاسم", "المستخدم", "الإيميل", "الدفعة", "الحالة", "الجهاز", "آخر دخول", "آخر IP",
                        "نسبة الحضور %", "متوسط الكويزات %", "تنبيهات"], "rows": rows}


def r_attendance_matrix(db, p):
    bn, st, sess = _bn(db), _students(db, p), _sessions(db, p)
    t = _tally(db, st, sess)
    rows = [[i + 1, u.name or u.username, u.username, bn.get(u.batch_id, "")] + t[u.id]["cells"] +
            [t[u.id]["present"], t[u.id]["late"], t[u.id]["excused"], t[u.id]["absent"], t[u.id]["pct"]]
            for i, u in enumerate(st)]
    return {"title": "جدول الحضور والغياب",
            "columns": ["#", "الاسم", "المستخدم", "الدفعة"] + [s.title for s in sess] + ["حاضر", "متأخر", "معتذر", "غائب", "النسبة %"],
            "rows": rows}


def r_attendance_log(db, p):
    bn = _bn(db)
    sess = {s.id: s for s in _sessions(db, p)}
    users = {u.id: u for u in _students(db, p)}
    rows = []
    for a in db.query(Attendance).order_by(Attendance.at):
        if a.session_id in sess and a.user_id in users:
            u = users[a.user_id]
            rows.append([sess[a.session_id].title, u.name or u.username, bn.get(u.batch_id, ""), STATUS_AR[a.status],
                         {"local": "محلي", "online": "أونلاين", "manual": "يدوي"}.get(a.method, a.method),
                         "سحابة" if a.source == "cloud" else "لابتوب", lt(a.at, "%Y-%m-%d %H:%M:%S"), a.ip, a.note])
    return {"title": "سجل الحضور التفصيلي",
            "columns": ["المحاضرة", "الطالب", "الدفعة", "الحالة", "الطريقة", "المصدر", "الوقت", "IP", "ملاحظة"], "rows": rows}


def r_quiz_summary(db, p):
    ss = {s.id: s.title for s in db.query(LabSession)}
    ats = _attempts(db)
    rows = []
    for q in db.query(Quiz).order_by(Quiz.id):
        if _int(p, "quiz_id") and q.id != _int(p, "quiz_id"):
            continue
        mine = [a for (qid, _), a in ats.items() if qid == q.id and a.total]
        pc = [_pct(a.score, a.total) for a in mine]
        pp = qopts(q)["pass_percent"]
        rows.append([q.title, ss.get(q.session_id, ""), len(json.loads(q.questions)) if q.questions != "[]" else "—", len(mine),
                     round(sum(pc) / len(pc), 1) if pc else "—", max(pc) if pc else "—", min(pc) if pc else "—",
                     median(pc) if pc else "—", _pct(sum(1 for x in pc if x >= pp), len(pc)) if pc else "—",
                     sum(a.violations for a in mine)])
    return {"title": "ملخص الكويزات",
            "columns": ["الكويز", "المحاضرة", "الأسئلة", "المسلّمون", "المتوسط %", "الأعلى %", "الأدنى %", "الوسيط %",
                        "نسبة النجاح %", "إجمالي المخالفات"], "rows": rows}


def r_quiz_results(db, p):
    bn, users = _bn(db), {u.id: u for u in db.query(User)}
    qs = {q.id: q for q in db.query(Quiz)}
    rows = []
    for (qid, uid), a in sorted(_attempts(db).items(), key=lambda kv: (kv[0][0], -kv[1].score)):
        u, q = users.get(uid), qs.get(qid)
        if not u or not q or (_int(p, "quiz_id") and qid != _int(p, "quiz_id")) or (_int(p, "batch_id") and u.batch_id != _int(p, "batch_id")) \
                or (_int(p, "user_id") and uid != _int(p, "user_id")):
            continue
        pct = _pct(a.score, a.total)
        rows.append([q.title, u.name or u.username, bn.get(u.batch_id, ""), a.score, a.total, pct,
                     "ناجح" if pct >= qopts(q)["pass_percent"] else "راسب", int((a.submitted_at - a.started_at).total_seconds()),
                     a.violations, "نعم" if a.auto else "لا", lt(a.submitted_at, "%Y-%m-%d %H:%M:%S"),
                     a.risk or 0, "مُبطلة" if a.invalid else ""])
    return {"title": "نتائج الكويزات التفصيلية",
            "columns": ["الكويز", "الطالب", "الدفعة", "الدرجة", "من", "النسبة %", "النتيجة", "الزمن (ث)", "المخالفات",
                        "تسليم تلقائي", "وقت التسليم", "درجة الخطر", "ملاحظة"], "rows": rows}


def r_question_analysis(db, p):
    q = db.get(Quiz, _int(p, "quiz_id"))
    if not q or q.questions == "[]":
        raise HTTPException(422, "اختر كويزاً من هذه النسخة (الأسئلة محفوظة عند اللابتوب)")
    o, stats = qopts(q), {}
    for a in db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None):    # noqa: E711
        qs, _, idx = _selected(q, a, o)
        ans = json.loads(a.answers or "{}")
        for i in idx:
            s = stats.setdefault(i, [0, 0, 0])
            s[0] += 1
            if str(i) in ans:
                s[1] += 1
                s[2] += ans[str(i)] == qs[i]["answer"]
    qs = json.loads(q.questions)
    rows = [[qs[i]["q"][:90], v[0], v[1], v[2], _pct(v[2], v[0]),
             "صعب" if _pct(v[2], v[0]) < 40 else "متوسط" if _pct(v[2], v[0]) < 75 else "سهل"] for i, v in sorted(stats.items())]
    return {"title": f"تحليل أسئلة: {q.title}",
            "columns": ["السؤال", "ظهر لـ", "أُجيب", "صحيح", "نسبة الصواب %", "المستوى"], "rows": rows}


def r_grand_table(db, p):
    bn, st, sess = _bn(db), _students(db, p), _sessions(db, p)
    t = _tally(db, st, sess)
    qz = db.query(Quiz).order_by(Quiz.id).all()
    ats = _attempts(db)
    ev = {}
    for e in db.query(Event).filter(Event.severity != "info"):
        ev[e.actor_id] = ev.get(e.actor_id, 0) + 1
    rows = []
    for i, u in enumerate(st):
        cells, got = [], []
        for q in qz:
            a = ats.get((q.id, u.id))
            if a and a.total:
                cells.append(_pct(a.score, a.total))
                got.append(_pct(a.score, a.total))
            else:
                cells.append("لم يحل")
        avg = round(sum(got) / len(got), 1) if got else "—"
        ok = t[u.id]["pct"] >= 75 and (avg == "—" or avg >= 50)
        rows.append([i + 1, u.name or u.username, u.username, bn.get(u.batch_id, ""), t[u.id]["present"], t[u.id]["late"],
                     t[u.id]["excused"], t[u.id]["absent"], t[u.id]["pct"]] + cells + [avg, ev.get(u.id, 0),
                                                                                       "منتظم" if ok else "يحتاج متابعة"])
    return {"title": "الجدول الشامل: الحضور + الكويزات",
            "columns": ["#", "الاسم", "المستخدم", "الدفعة", "حاضر", "متأخر", "معتذر", "غائب", "الحضور %"] +
                       [f"{q.title} %" for q in qz] + ["متوسط الكويزات %", "تنبيهات", "الحالة"], "rows": rows}


def r_student_full(db, p):
    u = db.get(User, _int(p, "user_id"))
    if not u:
        raise HTTPException(422, "اختر طالباً")
    sess = [s for s in db.query(LabSession).order_by(LabSession.id) if _applies(s, u)]
    att = {a.session_id: a for a in db.query(Attendance).filter_by(user_id=u.id)}
    ats = _attempts(db)
    quizzes = {}
    for q in db.query(Quiz):
        quizzes.setdefault(q.session_id, []).append(q)
    rows = []
    for s in sess:
        a = att.get(s.id)
        qtxt = " | ".join(f"{q.title}: {ats[(q.id, u.id)].score}/{ats[(q.id, u.id)].total}" for q in quizzes.get(s.id, [])
                          if (q.id, u.id) in ats) or "—"
        rows.append([s.title, lt(s.created_at, "%Y-%m-%d"), STATUS_AR[a.status] if a else "غائب",
                     lt(a.at, "%H:%M:%S") if a else "", a.method if a else "", qtxt])
    return {"title": f"ملف الطالب: {u.name or u.username} ({u.username})",
            "columns": ["المحاضرة", "التاريخ", "الحضور", "وقت التسجيل", "الطريقة", "الكويزات"], "rows": rows}


def r_materials_activity(db, p):
    sn = {s.id: s.name for s in db.query(Subject)}
    un = {u.id: (u.name or u.username) for u in db.query(User)}
    cc = {}
    for c in db.query(Comment):
        cc[c.material_id] = cc.get(c.material_id, 0) + 1
    rows = [[m.title, sn.get(m.subject_id, ""), m.kind, un.get(m.uploader_id, ""), m.downloads, cc.get(m.id, 0),
             "نعم" if m.downloadable else "لا", lt(m.created_at)] for m in db.query(Material).order_by(Material.id.desc())]
    return {"title": "نشاط المواد التعليمية",
            "columns": ["المادة", "المقرر", "النوع", "الرافع", "التنزيلات", "التعليقات", "قابل للتنزيل", "التاريخ"], "rows": rows}


def _events(db, p, kinds=None):
    q = db.query(Event).order_by(Event.id.desc())
    if kinds:
        q = q.filter(Event.kind.in_(kinds))
    if p.get("severity"):
        q = q.filter(Event.severity == p["severity"])
    if p.get("kind"):
        q = q.filter(Event.kind == p["kind"])
    if _int(p, "user_id"):
        q = q.filter(Event.actor_id == _int(p, "user_id"))
    if _d(p, "date_from"):
        q = q.filter(Event.at >= _d(p, "date_from"))
    if _d(p, "date_to"):
        q = q.filter(Event.at < _d(p, "date_to", True))
    return q.limit(5000).all()


def r_security_events(db, p):
    sev = {"info": "معلومة", "warn": "تحذير", "high": "خطير"}
    rows = [[lt(e.at, "%Y-%m-%d %H:%M:%S"), sev[e.severity], KIND_AR.get(e.kind, e.kind), e.actor_name, e.target,
             e.detail, e.ip, e.ua, "سحابة" if e.node == "cloud" else "لابتوب"] for e in _events(db, p)]
    return {"title": "سجل الأمان والتدقيق",
            "columns": ["الوقت", "الخطورة", "الحدث", "المستخدم", "الهدف", "التفاصيل", "IP", "الجهاز", "المصدر"], "rows": rows}


def r_login_history(db, p):
    rows = [[lt(e.at, "%Y-%m-%d %H:%M:%S"), KIND_AR.get(e.kind, e.kind), e.actor_name or e.target, e.ip, e.ua, e.detail]
            for e in _events(db, p, ["login", "login_fail", "logout", "account_locked", "device_mismatch", "device_shared", "login_new_ip"])]
    return {"title": "سجل تسجيل الدخول", "columns": ["الوقت", "الحدث", "المستخدم", "IP", "الجهاز", "التفاصيل"], "rows": rows}


def r_permissions(db, p):
    bn = _bn(db)
    un = {u.id: (u.name or u.username) for u in db.query(User)}
    from ..core import PERMS
    rows = [[PERMS.get(g.perm, g.perm), "شخص" if g.user_id else "دفعة" if g.batch_id else "الجميع",
             un.get(g.user_id, "") if g.user_id else bn.get(g.batch_id, "") if g.batch_id else "كل الطلاب",
             lt(g.expires_at) if g.expires_at else "دائمة", g.note, lt(g.created_at)] for g in db.query(Grant).order_by(Grant.id.desc())]
    return {"title": "الصلاحيات الممنوحة", "columns": ["الصلاحية", "النطاق", "الممنوحة لـ", "الانتهاء", "ملاحظة", "التاريخ"], "rows": rows}


REPORTS = {  # name: (function, group, admin_only)
    "overview": (r_overview, "عام", False), "trend": (r_trend, "عام", False), "grand_table": (r_grand_table, "عام", False),
    "students_master": (r_students_master, "عام", False), "student_full": (r_student_full, "عام", False),
    "attendance_matrix": (r_attendance_matrix, "الحضور", False), "attendance_log": (r_attendance_log, "الحضور", False),
    "quiz_summary": (r_quiz_summary, "الكويزات", False), "quiz_results": (r_quiz_results, "الكويزات", False),
    "question_analysis": (r_question_analysis, "الكويزات", False), "materials_activity": (r_materials_activity, "المواد", False),
    "security_events": (r_security_events, "الأمان", True), "login_history": (r_login_history, "الأمان", True),
    "permissions": (r_permissions, "الأمان", True),
}


TITLES = {"overview": "ملخص عام للنظام", "trend": "اتجاه الحضور", "grand_table": "الجدول الشامل (حضور + كويزات)", "students_master": "بيانات الطلاب الكاملة",
          "student_full": "ملف طالب (اختر الطالب)", "attendance_matrix": "جدول الحضور والغياب", "attendance_log": "سجل الحضور التفصيلي",
          "quiz_summary": "ملخص الكويزات", "quiz_results": "نتائج الكويزات التفصيلية", "question_analysis": "تحليل الأسئلة (اختر الكويز)",
          "materials_activity": "نشاط المواد التعليمية", "security_events": "سجل الأمان والتدقيق", "login_history": "سجل تسجيل الدخول",
          "permissions": "الصلاحيات الممنوحة"}


# ───────── التصدير
def to_csv(d):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([csv_safe(c) for c in d["columns"]])
    w.writerows([[csv_safe(c) for c in r] for r in d["rows"]])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def to_xlsx(datas):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    wb.remove(wb.active)
    used = set()
    for d in datas:
        name = (re.sub(r"[\\/*?:\[\]]", "", d["title"])[:28] or "Sheet")
        while name in used:
            name += "_"
        used.add(name)
        ws = wb.create_sheet(name)
        ws.sheet_view.rightToLeft = True
        ws.append(d["columns"])
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0D2733")
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for r in d["rows"]:
            ws.append(["" if x is None else csv_safe(x) for x in r])
        for i, col in enumerate(ws.columns):
            ws.column_dimensions[col[0].column_letter].width = min(48, max(12, max(len(str(c.value or "")) for c in col[:60]) + 2))
        ws.freeze_panes = "A2"
        if d["rows"]:
            ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/api/reports")
def list_reports(u: User = Depends(current), db: Session = Depends(get_db)):
    if not has_perm(db, u, "reports.view"):
        raise HTTPException(403, "لا تملك صلاحية التقارير")
    return [{"name": k, "title": TITLES[k], "group": v[1]} for k, v in REPORTS.items() if is_staff(u) or not v[2]]


@router.get("/api/reports-bundle.xlsx")
def bundle(request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    if not has_perm(db, u, "reports.export"):
        raise HTTPException(403, "لا تملك صلاحية التصدير")
    datas = []
    for k, (fn, _, adm) in REPORTS.items():
        if k in ("student_full", "question_analysis") or (adm and not is_staff(u)):
            continue
        datas.append(fn(db, dict(request.query_params)))
    log(db, "export", "info", u, target="bundle", detail="حزمة كل التقارير Excel", request=request)
    return Response(to_xlsx(datas), headers={"Content-Disposition": "attachment; filename=all-reports.xlsx"},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/api/reports/{name}")
def report(name: str, request: Request, fmt: str = "json", u: User = Depends(current), db: Session = Depends(get_db)):
    if name not in REPORTS:
        raise HTTPException(404, "تقرير غير موجود")
    fn, _, adm = REPORTS[name]
    if adm and not is_staff(u):
        raise HTTPException(403, "هذا التقرير للمعيد فقط")
    if not has_perm(db, u, "reports.view" if fmt == "json" else "reports.export"):
        raise HTTPException(403, "لا تملك صلاحية هذا الإجراء")
    d = fn(db, dict(request.query_params))
    if fmt == "json":
        return d
    log(db, "export", "info", u, target=name, detail=fmt, request=request)
    fn_ = f"{name}.{fmt}"
    if fmt == "csv":
        return Response(to_csv(d), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename={fn_}"})
    if fmt == "xlsx":
        return Response(to_xlsx([d]), headers={"Content-Disposition": f"attachment; filename={fn_}"},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    raise HTTPException(422, "صيغة غير مدعومة")
