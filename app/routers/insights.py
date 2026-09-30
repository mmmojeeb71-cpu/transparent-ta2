import json
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config as C, reports as R, syncer
from ..core import KIND_LABELS, PERMS, audit, fmt_dt, get_db, need, user_perms, current
from ..database import (Attempt, Attendance, AuditLog, Batch, LabSession, Material, Notification, PermissionGrant, Quiz, Setting, User, now)
from ..reports import LVL_AR

router = APIRouter()
FILTER_KEYS = ("session_id", "quiz_id", "batch_id", "user_id", "date_from", "date_to", "level", "kind", "q")


def _filters(request: Request) -> dict:
    return {k: request.query_params.get(k) for k in FILTER_KEYS if request.query_params.get(k)}


# ───────────────────────── لوحة المعلومات ─────────────────────────
@router.get("/api/admin/dashboard")
def dashboard(db: Session = Depends(get_db), u=Depends(need("reports.view"))):
    kp = R.run(db, "overview")
    by_s = R.run(db, "attendance_by_session")["rows"][-8:]
    by_q = R.run(db, "quiz_by_quiz")["rows"][-8:]
    risk = R.run(db, "at_risk")["rows"][:6]
    perms = user_perms(db, u)
    recent = []
    if "audit.view" in perms:
        recent = [{"at": fmt_dt(a.at, "%m-%d %H:%M"), "level": a.level, "text": KIND_LABELS.get(a.kind, a.kind), "who": a.actor_name, "detail": a.target or a.detail}
                  for a in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(12)]
    return {"kpis": kp["rows"], "sessions": [{"title": r[0], "pct": r[9]} for r in by_s],
            "quizzes": [{"title": r[0], "avg": r[4] if r[4] != "—" else 0} for r in by_q], "at_risk": risk, "recent": recent,
            "unread": db.query(Notification).filter_by(read=0).count() if "notifications.view" in perms else 0}


# ───────────────────────── التنبيهات ─────────────────────────
@router.get("/api/admin/notifications/count")
def notif_count(db: Session = Depends(get_db), _=Depends(need("notifications.view"))):
    n = db.query(Notification).filter_by(read=0)
    return {"unread": n.count(), "critical": n.filter(Notification.level == "critical").count(),
            "latest": n.order_by(Notification.id.desc()).first().id if n.count() else 0}


@router.get("/api/admin/notifications")
def notif_list(unread: int = 0, limit: int = 100, db: Session = Depends(get_db), _=Depends(need("notifications.view"))):
    q = db.query(Notification)
    if unread:
        q = q.filter_by(read=0)
    return [{"id": n.id, "at": fmt_dt(n.at, "%Y-%m-%d %H:%M:%S"), "level": n.level, "title": n.title, "body": n.body, "read": bool(n.read),
             "count": n.count or 1} for n in q.order_by(Notification.id.desc()).limit(min(limit, 300))]


class ReadIn(BaseModel):
    ids: list[int] = []
    all: bool = False


@router.post("/api/admin/notifications/read")
def notif_read(b: ReadIn, db: Session = Depends(get_db), _=Depends(need("notifications.view"))):
    q = db.query(Notification)
    if not b.all:
        q = q.filter(Notification.id.in_(b.ids or [-1]))
    q.update({"read": 1}, synchronize_session=False)
    db.commit()
    return {"ok": True}


# ───────────────────────── سجل التدقيق ─────────────────────────
@router.get("/api/admin/audit/kinds")
def audit_kinds(_=Depends(need("audit.view"))):
    return [{"key": k, "label": v} for k, v in KIND_LABELS.items()]


# ───────────────────────── التقارير ─────────────────────────
@router.get("/api/admin/reports/catalog")
def rep_catalog(db: Session = Depends(get_db), u=Depends(need("reports.view", "students.view", "audit.view", "sync.manage", "permissions.manage"))):
    perms = user_perms(db, u)
    return {"formats": R.FORMATS, "can_export": "reports.export" in perms, "can_backup": "backup.export" in perms,
            "reports": [r for r in R.catalog() if r["perm"] in perms]}


def _check(key, db, u):
    if key not in R.REPORTS:
        raise HTTPException(404, "تقرير غير موجود")
    if R.REPORTS[key]["perm"] not in user_perms(db, u):
        raise HTTPException(403, "ليست لديك صلاحية لهذا التقرير")


@router.get("/api/admin/reports/{key}")
def rep_run(key: str, request: Request, db: Session = Depends(get_db), u=Depends(need("reports.view", "students.view", "audit.view", "sync.manage", "permissions.manage"))):
    _check(key, db, u)
    return R.run(db, key, _filters(request))


@router.get("/api/admin/reports/{key}/export")
def rep_export(key: str, request: Request, fmt: str = "pdf", db: Session = Depends(get_db), u=Depends(need("reports.export"))):
    _check(key, db, u)
    data, mime, fn = R.render([R.run(db, key, _filters(request))], fmt, key)
    audit(db, "report_export", "info", u, target=R.REPORTS[key]["title"], detail=fmt.upper(), request=request)
    return Response(data, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fn)}"})


ALL_KEYS = ["overview", "attendance_matrix", "attendance_by_student", "attendance_by_session", "attendance_log", "quiz_matrix", "quiz_by_quiz",
            "quiz_results", "at_risk", "suspicious", "students", "batches", "materials", "audit", "permissions", "sync_log"]


@router.get("/api/admin/export/all")
def export_all(request: Request, fmt: str = "xlsx", db: Session = Depends(get_db), u=Depends(need("reports.export"))):
    perms = user_perms(db, u)
    reps = [R.run(db, k, _filters(request)) for k in ALL_KEYS if R.REPORTS[k]["perm"] in perms]
    data, mime, fn = R.render(reps, fmt, "all_reports")
    audit(db, "report_export", "info", u, target="كل التقارير", detail=fmt.upper(), request=request)
    return Response(data, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fn)}"})


@router.get("/api/admin/backup.json")
def backup(request: Request, db: Session = Depends(get_db), u=Depends(need("backup.export"))):
    def rows(model, skip=()):
        return [{c.name: (getattr(o, c.name).isoformat() if hasattr(getattr(o, c.name), "isoformat") else getattr(o, c.name))
                 for c in model.__table__.columns if c.name not in skip} for o in db.query(model)]
    dump = {"version": C.VERSION, "mode": C.MODE, "at": now().isoformat(),
            "users": rows(User, ("pw_hash", "token", "temp_pw")), "batches": rows(Batch), "sessions": rows(LabSession), "attendance": rows(Attendance),
            "quizzes": rows(Quiz), "attempts": rows(Attempt), "materials": rows(Material), "grants": rows(PermissionGrant),
            "notifications": rows(Notification), "settings": rows(Setting), "audit": rows(AuditLog)}
    audit(db, "backup_export", "warning", u, detail="نسخة احتياطية كاملة JSON", request=request)
    fn = f"backup_{fmt_dt(now(), '%Y%m%d_%H%M')}.json"
    return Response(json.dumps(dump, ensure_ascii=False, default=str).encode(), media_type="application/json",
                    headers={"Content-Disposition": f"attachment; filename={fn}"})


# ───────────────────────── المزامنة ─────────────────────────
@router.get("/api/admin/sync/status")
def sync_status(db: Session = Depends(get_db), _=Depends(need("sync.manage"))):
    return syncer.status(db)


@router.post("/api/admin/sync/run")
@router.post("/api/admin/sync/push")
def sync_run(request: Request, db: Session = Depends(get_db), u=Depends(need("sync.manage"))):
    try:
        out = syncer.run_cycle(force=True)
    except Exception as e:                                       # noqa: BLE001
        raise HTTPException(502, f"تعذّر الاتصال بالاستضافة (تأكد من الإنترنت والمفتاح): {e}")
    if out.get("busy"):
        raise HTTPException(409, "مزامنة أخرى قيد التنفيذ")
    audit(db, "sync_ok", "info", u, detail=json.dumps(out, ensure_ascii=False)[:400], request=request)
    return out


class SyncIn(BaseModel):
    students: list[dict] = []
    sessions: list[dict] = []
    batches: list[str] = []


@router.post("/api/sync/receive")
def sync_receive(b: SyncIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    if not syncer.key_ok(x_api_key):
        audit(db, "perm_denied", "critical", None, target="/api/sync/receive", detail="محاولة مزامنة بمفتاح خاطئ")
        raise HTTPException(401, "مفتاح المزامنة غير صحيح")
    return syncer.receive(db, b.model_dump())


@router.get("/api/sync/pull")
def sync_pull(x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    if not syncer.key_ok(x_api_key):
        raise HTTPException(401, "مفتاح المزامنة غير صحيح")
    return syncer.export_cloud_attendance(db)
