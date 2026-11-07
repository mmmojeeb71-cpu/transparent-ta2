"""إحصائيات وتقارير المؤسسة (للقراءة فقط). كل رقم محسوب على نطاق المستخدم: المالك/المدير = كل المؤسسة، مدير القسم = وحداته فقط.
بيانات الحضور والاختبارات تخص مستأجر المؤسسة (owner_id) ولا تُعرض إلا لمن يرى كل المؤسسة."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .core import get_db
from .database import (Attendance, Attempt, Batch, Comment, Event, LabSession, Link, Material, OrgUnit, Quiz, QuranLog, StudentApplication,
                       User, UserUnit, now)
from .org import KIND_AR, ROLE_AR, _in_scope, _inst, _my_perms, _scope_paths, _unit, org_user

router = APIRouter(prefix="/api/org")


def _count(db, model, *flt):
    return db.query(func.count(model.id)).filter(*flt).scalar() or 0


@router.get("/stats")
def stats(unit_id: int | None = None, u: User = Depends(org_user), db: Session = Depends(get_db)):
    perms = _my_perms(db, u)
    if "reports.export" not in perms and u.inst_role not in ("owner", "admin", "dept_head"):
        raise HTTPException(403, "لا تملك صلاحية عرض الإحصائيات")
    inst = _inst(db, u)
    iid = u.institution_id
    paths = _scope_paths(db, u)
    root = _unit(db, u, unit_id, paths) if unit_id else None
    whole = paths is None and root is None
    allu = [x for x in db.query(OrgUnit).filter(OrgUnit.institution_id == iid).order_by(OrgUnit.path).limit(5000).all() if _in_scope(paths, x)]
    if root:
        allu = [x for x in allu if x.path.startswith(root.path)]
    active = [x for x in allu if x.status == "active"]
    ids = [x.id for x in active]
    by_kind: dict = {}
    for x in active:
        by_kind[KIND_AR.get(x.kind, x.kind)] = by_kind.get(KIND_AR.get(x.kind, x.kind), 0) + 1
    # الأعضاء
    uq = db.query(User).filter(User.institution_id == iid)
    if not whole:
        uids = {r[0] for r in db.query(UserUnit.user_id).filter(UserUnit.institution_id == iid, UserUnit.unit_id.in_(ids or [0]))}
        uq = uq.filter(User.id.in_(uids or [0]))
    users = uq.all()
    roles: dict = {}
    for x in users:
        roles[ROLE_AR.get(x.inst_role, x.inst_role)] = roles.get(ROLE_AR.get(x.inst_role, x.inst_role), 0) + 1
    ucount, scount = {}, {}
    ustu = {x.id for x in users if x.inst_role == "student"}
    for m in db.query(UserUnit).filter(UserUnit.institution_id == iid, UserUnit.unit_id.in_(ids or [0])):
        d = ucount if m.user_id in ustu else scount
        d[m.unit_id] = d.get(m.unit_id, 0) + 1
    kids: dict = {}
    for x in active:
        kids[x.parent_id] = kids.get(x.parent_id, 0) + 1
    name_of = {x.id: x.name for x in allu}
    rows = [{"id": x.id, "name": x.name, "kind": KIND_AR.get(x.kind, x.kind), "parent": name_of.get(x.parent_id, ""), "students": ucount.get(x.id, 0),
             "staff": scount.get(x.id, 0), "children": kids.get(x.id, 0), "depth": x.path.count("/") - 2} for x in active][:600]
    # نمو الأعضاء 6 أشهر
    since = now() - timedelta(days=180)
    growth: dict = {}
    for x in users:
        if x.created_at and x.created_at >= since:
            k = x.created_at.strftime("%Y-%m")
            growth[k] = growth.get(k, 0) + 1
    out = {"scope": root.name if root else ("كل المؤسسة" if whole else "وحداتك"), "whole": whole, "generated": now().strftime("%Y-%m-%d %H:%M"),
           "totals": {"units": len(active), "archived": len(allu) - len(active), "users": len(users), "students": len(ustu),
                      "staff": len(users) - len(ustu), "invited": sum(1 for x in users if x.status == "invited"), "suspended": sum(1 for x in users if x.status == "suspended")},
           "by_kind": by_kind, "roles": roles, "units": rows, "growth": dict(sorted(growth.items()))}
    if not whole:
        return out
    # القبول
    ad = dict(db.query(StudentApplication.status, func.count(StudentApplication.id)).filter(StudentApplication.institution_id == iid).group_by(StudentApplication.status).all())
    out["admissions"] = {"by_status": ad, "total": sum(ad.values()), "last30": _count(db, StudentApplication, StudentApplication.institution_id == iid, StudentApplication.created_at >= now() - timedelta(days=30))}
    # الحضور والاختبارات والمواد (بيانات المؤسسة)
    att = dict(db.query(Attendance.status, func.count(Attendance.id)).group_by(Attendance.status).all())
    sc = db.query(func.count(Attempt.id), func.avg(case((Attempt.total > 0, Attempt.score * 100.0 / Attempt.total), else_=None))).filter(Attempt.submitted_at != None).first()   # noqa: E711
    out["learning"] = {"batches": _count(db, Batch), "sessions": _count(db, LabSession), "attendance": att, "attendance_total": sum(att.values()),
                       "quizzes": _count(db, Quiz), "attempts": sc[0] or 0, "avg_score": round(float(sc[1] or 0), 1), "materials": _count(db, Material),
                       "links": _count(db, Link), "comments": _count(db, Comment)}
    if inst.type == "quran":
        q = db.query(func.count(QuranLog.id), func.count(func.distinct(QuranLog.student_id)), func.avg(QuranLog.rating)).filter(QuranLog.institution_id == iid).first()
        kinds = dict(db.query(QuranLog.kind, func.count(QuranLog.id)).filter(QuranLog.institution_id == iid).group_by(QuranLog.kind).all())
        out["quran"] = {"logs": q[0] or 0, "students": q[1] or 0, "avg_rating": round(float(q[2] or 0), 2), "kinds": kinds}
    # النشاط (سجل التدقيق)
    ev = db.query(Event.kind, func.count(Event.id)).filter(Event.at >= now() - timedelta(days=30)).group_by(Event.kind).order_by(func.count(Event.id).desc()).limit(12).all()
    out["activity"] = {"events30": sum(x[1] for x in ev), "top": [[k, c] for k, c in ev]}
    try:
        from .chat import ChatMessage
        out["chat"] = {"messages": _count(db, ChatMessage, ChatMessage.institution_id == iid)}
    except Exception:                                                # noqa: BLE001
        pass
    return out
