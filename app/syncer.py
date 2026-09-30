"""المزامنة الذكية: التحضير والنتائج تُخزَّن محلياً دائماً وتُرفع للسحابة تلقائياً فور توفر الإنترنت."""
import json, secrets, threading, time, urllib.request
from datetime import datetime

from . import config as C
from .core import S, audit
from .database import (Attempt, Attendance, Batch, LabSession, Quiz, SessionLocal, SyncLog, SyncQueue, User, now)

LOCK = threading.Lock()
WAKE = threading.Event()
STATE = {"last_ok": None, "last_error": "", "last_pull": 0.0}


def enqueue(db, reason: str):
    """يُستدعى بعد أي تغيير يجب أن يصل للسحابة (تحضير، نتيجة، فتح بوابة...)."""
    if C.MODE != "local":
        return
    db.add(SyncQueue(reason=reason))
    db.commit()
    WAKE.set()


def _iso(dt):
    return dt.isoformat() if dt else None


def build_payload(db):
    bn = {b.id: b.name for b in db.query(Batch)}
    students = [{"username": u.username, "email": u.email, "name": u.name, "pw_hash": u.pw_hash, "role": u.role,
                 "batch": bn.get(u.batch_id, ""), "active": u.active if u.active is not None else 1}
                for u in db.query(User).filter(User.role != "admin")]
    umap = {u.id: u.username for u in db.query(User)}
    att = {}
    for a in db.query(Attendance):
        att.setdefault(a.session_id, []).append({"username": umap.get(a.user_id), "status": a.status, "channel": a.channel,
                                                "at": _iso(a.at), "ip": a.ip, "note": a.note, "marked_by": a.marked_by})
    sessions = []
    for s in db.query(LabSession):
        quizzes = []
        for q in db.query(Quiz).filter_by(session_id=s.id):
            res = [{"username": umap.get(a.user_id), "score": a.score, "total": a.total, "leaves": a.leaves, "flags": a.flags,
                    "submitted_at": _iso(a.submitted_at)}
                   for a in db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None)]  # noqa: E711
            quizzes.append({"uid": q.uid, "title": q.title, "duration": q.duration, "pass_percent": q.pass_percent, "results": res})
        sessions.append({"uid": s.uid, "title": s.title, "created_at": s.created_at.isoformat(), "batch": bn.get(s.batch_id, ""),
                         "gate": {"mode": s.att_mode, "until": _iso(s.att_until), "total": s.att_total, "opened": _iso(s.att_opened_at),
                                  "late_after": s.late_after, "updated": _iso(s.gate_updated)},
                         "attendance": [x for x in att.get(s.id, []) if x["username"]], "quizzes": quizzes})
    return {"students": students, "sessions": sessions, "batches": list(bn.values())}


def _call(path, payload=None, method="POST"):
    req = urllib.request.Request(C.CLOUD_URL + path, json.dumps(payload).encode() if payload is not None else None, method=method,
                                 headers={"Content-Type": "application/json", "X-API-Key": C.SYNC_API_KEY})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _log(db, direction, ok, detail):
    db.add(SyncLog(direction=direction, ok=1 if ok else 0, detail=str(detail)[:500]))
    db.commit()


def push(db) -> dict:
    if C.MODE != "local" or not C.CLOUD_URL:
        raise RuntimeError("المزامنة تعمل من اللابتوب فقط، وتتطلب ضبط CLOUD_URL في .env")
    last = db.query(SyncQueue).order_by(SyncQueue.id.desc()).first()
    mark = last.id if last else 0
    r = _call("/api/sync/receive", build_payload(db))
    db.query(SyncQueue).filter(SyncQueue.id <= mark, SyncQueue.done == 0).update({"done": 1})
    db.commit()
    _log(db, "push", True, f"{r.get('students', 0)} حساب، {r.get('attendance_added', 0)} حضور جديد، {r.get('results_synced', 0)} نتيجة")
    STATE["last_ok"], STATE["last_error"] = time.time(), ""
    return r


def merge_pull(db, data: dict) -> int:
    """يدمج حضور الطلاب الذي سُجِّل عبر الإنترنت على السحابة داخل قاعدة اللابتوب."""
    umap = {u.username: u.id for u in db.query(User)}
    n = 0
    for row in data.get("attendance", []):
        s = db.query(LabSession).filter_by(uid=row["session_uid"]).first()
        uid = umap.get(row["username"])
        if not s or not uid or db.query(Attendance).filter_by(session_id=s.id, user_id=uid).first():
            continue
        db.add(Attendance(session_id=s.id, user_id=uid, status=row.get("status", "present"), channel="cloud",
                          at=datetime.fromisoformat(row["at"]) if row.get("at") else now(), ip=row.get("ip", ""), note=row.get("note", "")))
        n += 1
    db.commit()
    return n


def pull(db) -> dict:
    data = _call("/api/sync/pull", method="GET")
    n = merge_pull(db, data)
    STATE["last_pull"] = time.time()
    if n:
        _log(db, "pull", True, f"{n} تسجيل حضور عبر الإنترنت أُضيف محلياً")
    return {"attendance_added": n}


def run_cycle(force=False):
    if not LOCK.acquire(blocking=False):
        return {"busy": True}
    try:
        with SessionLocal() as db:
            out = {}
            try:
                pending = db.query(SyncQueue).filter_by(done=0).count()
                if force or pending:
                    out["push"] = push(db)
                gate_online = db.query(LabSession).filter(LabSession.att_until > now(), LabSession.att_mode != "local").count()
                if force or gate_online or time.time() - STATE["last_pull"] > 300:
                    out["pull"] = pull(db)
            except Exception as e:                               # noqa: BLE001
                msg = str(e)[:200]
                first = not STATE["last_error"]
                STATE["last_error"] = msg
                _log(db, "push", False, msg)
                if first:                                        # ننبّه المعيد عند أول فشل فقط بعد نجاح
                    audit(db, "sync_fail", "warning", None, detail=f"{msg} — البيانات محفوظة محلياً وستُرفع تلقائياً عند عودة الاتصال", dedupe="sync_fail")
                if force:
                    raise
            return out
    finally:
        LOCK.release()


def status(db):
    return {"mode": C.MODE, "cloud_url": C.CLOUD_URL, "pending": db.query(SyncQueue).filter_by(done=0).count(),
            "last_ok": STATE["last_ok"], "last_error": STATE["last_error"],
            "log": [{"at": s.at.isoformat(), "direction": s.direction, "ok": s.ok, "detail": s.detail}
                    for s in db.query(SyncLog).order_by(SyncLog.id.desc()).limit(12)]}


def _worker():
    time.sleep(3)
    while True:
        gap = 20
        try:
            with SessionLocal() as db:
                on, gap = S(db, "auto_sync"), max(5, S(db, "sync_interval"))
            if on:
                run_cycle()
        except Exception as e:                                   # noqa: BLE001
            print("[sync] خطأ:", e)
        WAKE.wait(timeout=gap)
        WAKE.clear()


def start_worker():
    if C.MODE == "local" and C.CLOUD_URL:
        threading.Thread(target=_worker, daemon=True, name="sync-worker").start()


# ───────────────────────── جهة السحابة ─────────────────────────
def key_ok(k: str) -> bool:
    return C.MODE == "cloud" and secrets.compare_digest(k or "", C.SYNC_API_KEY)


def receive(db, b: dict) -> dict:
    bmap = {}
    for name in b.get("batches", []):
        row = db.query(Batch).filter_by(name=name).first() or Batch(name=name)
        db.add(row)
        db.flush()
        bmap[name] = row.id
    umap = {}
    for s in b.get("students", []):
        u = db.query(User).filter_by(username=s["username"]).first()
        if not u:
            u = User(username=s["username"], role=s.get("role", "student"), pw_hash=s["pw_hash"])
            db.add(u)
        u.email, u.name, u.pw_hash = s.get("email", ""), s.get("name", ""), s["pw_hash"]
        if u.role != "admin":
            u.role = s.get("role", "student")
        u.batch_id, u.active = bmap.get(s.get("batch", "")), s.get("active", 1)
        db.flush()
        umap[u.username] = u.id
    n_att = n_res = 0
    for s in b.get("sessions", []):
        ls = db.query(LabSession).filter_by(uid=s["uid"]).first()
        if not ls:
            ls = LabSession(uid=s["uid"], title=s["title"], created_at=datetime.fromisoformat(s["created_at"]))
            db.add(ls)
            db.flush()
        ls.title, ls.batch_id = s["title"], bmap.get(s.get("batch", ""))
        g = s.get("gate") or {}
        gu = datetime.fromisoformat(g["updated"]) if g.get("updated") else None
        if gu and (not ls.gate_updated or gu >= ls.gate_updated):          # آخر تعديل للبوابة يفوز
            ls.att_mode, ls.att_total, ls.late_after, ls.gate_updated = g.get("mode", "both"), g.get("total", 0), g.get("late_after", 0), gu
            ls.att_until = datetime.fromisoformat(g["until"]) if g.get("until") else None
            ls.att_opened_at = datetime.fromisoformat(g["opened"]) if g.get("opened") else None
        for a in s.get("attendance", []):
            uid = umap.get(a["username"])
            if not uid:
                continue
            row = db.query(Attendance).filter_by(session_id=ls.id, user_id=uid).first()
            if not row:
                db.add(Attendance(session_id=ls.id, user_id=uid, status=a.get("status", "present"), channel=a.get("channel", "local"),
                                  at=datetime.fromisoformat(a["at"]) if a.get("at") else now(), ip=a.get("ip", ""),
                                  note=a.get("note", ""), marked_by=a.get("marked_by", "")))
                n_att += 1
            elif a.get("channel") == "manual":
                row.status, row.note, row.marked_by, row.channel = a.get("status", row.status), a.get("note", ""), a.get("marked_by", ""), "manual"
        for qd in s.get("quizzes", []):
            q = db.query(Quiz).filter_by(uid=qd["uid"]).first()
            if not q:
                q = Quiz(uid=qd["uid"], session_id=ls.id, title=qd["title"], duration=qd["duration"], questions="[]")
                db.add(q)
                db.flush()
            q.pass_percent = qd.get("pass_percent", 60)
            for r in qd.get("results", []):
                uid = umap.get(r["username"])
                if not uid:
                    continue
                a = db.query(Attempt).filter_by(quiz_id=q.id, user_id=uid).first() or Attempt(quiz_id=q.id, user_id=uid)
                db.add(a)
                a.score, a.total, a.leaves, a.flags = r["score"], r["total"], r.get("leaves", 0), r.get("flags", "{}")
                a.submitted_at = datetime.fromisoformat(r["submitted_at"]) if r.get("submitted_at") else now()
                n_res += 1
    db.commit()
    return {"ok": True, "students": len(umap), "attendance_added": n_att, "results_synced": n_res}


def export_cloud_attendance(db) -> dict:
    umap = {u.id: u.username for u in db.query(User)}
    smap = {s.id: s.uid for s in db.query(LabSession)}
    return {"attendance": [{"session_uid": smap[a.session_id], "username": umap[a.user_id], "status": a.status, "at": _iso(a.at), "ip": a.ip, "note": a.note}
                           for a in db.query(Attendance).filter(Attendance.channel == "cloud")
                           if a.session_id in smap and a.user_id in umap]}
