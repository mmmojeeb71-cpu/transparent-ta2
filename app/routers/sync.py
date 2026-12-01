"""المزامنة بين اللابتوب والسحابة (ثنائية الاتجاه، تلقائية كل دقيقة عند تغيّر البيانات)."""
import hashlib, json, secrets, urllib.request
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .. import config as C
from ..core import get_db, log, lt, primary_id, set_setting, setting, username_taken
from ..database import (Attempt, Attendance, Batch, Event, LabSession, Outbox, Quiz, SessionLocal, SyncBase, SyncLog, User, now)
from .. import syncv2 as V2
from ..syncplan import plan_kind
from ..mailer import MailError, mail_configured, provider, send_mail
from ..netutil import explain_exc, url_problem

router = APIRouter()


def _ep(dt):
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) if dt else None


def _dt(ep):
    return datetime.utcfromtimestamp(ep) if ep else None


def _iso(s):
    return datetime.fromisoformat(s) if s else now()


# ───────── جهة اللابتوب
def _scope(db):
    """كل المزامنة تخص المعيد الأصل فقط؛ المعيدون السحابيون الآخرون لا يظهرون هنا إطلاقاً."""
    pid = primary_id(db)
    if pid is None:
        raise HTTPException(503, "لا يوجد حساب معيد أصل بعد")
    db.tenant = pid
    return pid


def build_payload(db):
    _scope(db)
    bn = {b.id: b.name for b in db.query(Batch)}
    sess = db.query(LabSession).all()
    suid = {s.id: s.uid for s in sess}
    users = {u.id: u for u in db.query(User)}
    students = [{"username": u.username, "email": u.email, "name": u.name, "pw_hash": u.pw_hash,
                 "batch": bn.get(u.batch_id, ""), "status": u.status} for u in users.values() if u.role == "student"]
    sessions = [{"uid": s.uid, "title": s.title, "created_at": s.created_at.isoformat(), "att_mode": s.att_mode,
                 "att_until": _ep(s.att_until), "att_opened_at": _ep(s.att_opened_at), "att_total": s.att_total,
                 "late_after": s.late_after, "batch": bn.get(s.batch_id, "")} for s in sess]
    attendance = [{"session": suid[a.session_id], "username": users[a.user_id].username, "status": a.status,
                   "method": a.method, "at": a.at.isoformat(), "ip": a.ip, "note": a.note}
                  for a in db.query(Attendance).filter_by(source="local")
                  if a.session_id in suid and a.user_id in users]
    quizzes = []
    for q in db.query(Quiz):
        res = [{"username": users[a.user_id].username, "score": a.score, "total": a.total,
                "at": a.submitted_at.isoformat(), "violations": a.violations}
               for a in db.query(Attempt).filter(Attempt.quiz_id == q.id, Attempt.submitted_at != None)   # noqa: E711
               if a.user_id in users]
        quizzes.append({"uid": q.uid, "session": suid.get(q.session_id), "title": q.title, "duration": q.duration,
                        "opts": q.opts, "results": res})
    return {"students": students, "sessions": sessions, "attendance": attendance, "quizzes": quizzes}


class SyncError(Exception):
    pass


def _call(path, payload=None, timeout=90):
    bad = url_problem(C.CLOUD_URL)
    if bad:
        raise SyncError(f"CLOUD_URL غير صالح: {bad}")
    req = urllib.request.Request(C.CLOUD_URL + path, json.dumps(payload).encode() if payload is not None else None,
                                 method="POST" if payload is not None else "GET",
                                 headers={"Content-Type": "application/json", "X-API-Key": C.SYNC_API_KEY,
                                          "User-Agent": "TransparentTA-Sync/" + C.VERSION})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except SyncError:
        raise
    except Exception as e:                                       # noqa: BLE001
        raise SyncError(explain_exc(e, C.CLOUD_URL)) from e


def _raw(method, path, data=None, timeout=120):
    """طلب بيانات خام (ملفات) إلى السحابة."""
    req = urllib.request.Request(C.CLOUD_URL + path, data, method=method,
                                 headers={"Content-Type": "application/octet-stream", "X-API-Key": C.SYNC_API_KEY,
                                          "User-Agent": "TransparentTA-Sync/" + C.VERSION})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception as e:                                       # noqa: BLE001
        raise SyncError(explain_exc(e, C.CLOUD_URL)) from e


def record(direction, ok, detail):
    """سجل المزامنة في جلسة مستقلة كي لا يتأثر بأي تراجع في المعاملة الرئيسية."""
    try:
        with SessionLocal() as d:
            d.add(SyncLog(direction=direction, ok=int(ok), detail=str(detail)[:300]))
            d.commit()
            old = d.query(SyncLog.id).order_by(SyncLog.id.desc()).offset(60).first()
            if old:
                d.query(SyncLog).filter(SyncLog.id <= old[0]).delete()
                d.commit()
    except Exception:                                            # noqa: BLE001
        pass


def check_cloud():
    """فحص الاتصال بالاستضافة قبل أي مزامنة: يرجع قائمة خطوات (اسم، نجاح، تفصيل)."""
    steps = []
    bad = url_problem(C.CLOUD_URL)
    steps.append(("صحة رابط CLOUD_URL", not bad, bad or C.CLOUD_URL))
    if bad:
        return steps
    try:
        h = _call("/api/health", timeout=60)
    except SyncError as e:
        steps.append(("الوصول إلى الاستضافة", False, str(e)))
        return steps
    steps.append(("الوصول إلى الاستضافة", True, f"الإصدار {h.get('version', '؟')}"))
    steps.append(("الاستضافة بوضع cloud", h.get("mode") == "cloud",
                  "سليم" if h.get("mode") == "cloud" else f"الوضع الحالي '{h.get('mode')}' — اضبط APP_MODE=cloud على Render"))
    steps.append(("مفتاح المزامنة SYNC_API_KEY", bool(h.get("key_ok")),
                  "متطابق" if h.get("key_ok") else "غير متطابق مع الاستضافة (أو غير مضبوط هناك)"))
    steps.append(("قاعدة بيانات الاستضافة", bool(h.get("db_persistent")),
                  "PostgreSQL" if h.get("db_persistent") else "SQLite مؤقتة: ستُمسح البيانات — ضع DATABASE_URL"))
    steps.append(("البريد على الاستضافة", h.get("mail") in ("brevo", "smtp"),
                  {"brevo": "Brevo (HTTPS)", "smtp": "SMTP (محجوب على Render المجاني)", "none": "غير مضبوط"}.get(h.get("mail"), "؟")))
    return steps


# ───────── المزامنة الثنائية الدقيقة v2 (لابتوب ↔ سحابة)
import threading
from urllib.parse import quote
_LOCK = threading.Lock()
_PEND: dict = {}
CHUNK = 250


def _load_base(db):
    base = {k: {} for k in V2.KINDS}
    keys = {}
    for r in db.query(SyncBase.kind, SyncBase.kh, SyncBase.key, SyncBase.hl, SyncBase.hr):
        if r[0] in base:
            base[r[0]][r[2]] = (r[3], r[4])
    return base


def _save_base(db, kind, key, hl, hr):
    kh = V2.khash(kind, key)
    row = db.query(SyncBase).filter_by(kind=kind, kh=kh).first()
    if hl is None and hr is None:
        if row:
            db.delete(row)
        return
    if not row:
        db.add(SyncBase(kind=kind, kh=kh, key=key, hl=hl, hr=hr))
    else:
        row.hl, row.hr = hl, hr


def _chunks(seq, n=CHUNK):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _remote_fetch(kind, keys):
    out = {}
    for part in _chunks(keys):
        out.update(_call("/api/sync/v2/fetch", {"kind": kind, "keys": part}, timeout=120)["records"])
    return out


def _remote_apply(ops):
    res = []
    for part in _chunks(ops, 150):
        res.extend(_call("/api/sync/v2/apply", {"ops": part}, timeout=180)["results"])
    return res


def sync_v2(db: Session) -> dict:
    """جولة مزامنة كاملة بثلاث جهات: اللابتوب، السحابة، وأساس الاتفاق السابق. تُرجع ملخصاً بالأعداد."""
    if not _LOCK.acquire(blocking=False):
        return {"busy": True}
    try:
        _scope(db)
        base = _load_base(db)
        L, R, cx = {}, {}, V2.Ctx(db)
        for k in V2.KINDS:
            L[k] = V2.digest(db, k, cx)
            R[k] = _call(f"/api/sync/v2/digest?kind={k}", timeout=120)["items"]
        plans = {k: plan_kind(base[k], L[k], R[k], append_only=k in V2.APPEND_ONLY) for k in V2.KINDS}
        stats = {"to_cloud": 0, "to_local": 0, "del_cloud": 0, "del_local": 0, "merged": 0, "stale": 0, "skipped": 0, "warn": []}
        rem_ops, loc_ops, tag = [], [], []                       # tag: (kind, key, side)
        for k in V2.KINDS:
            p = plans[k]
            if p.mass_guard:
                stats["warn"].append(f"{k}: {p.mass_guard}")
            need_local = p.to_remote + p.merge
            need_remote = p.to_local + p.merge
            lrecs = V2.export(db, k, cx, keys=need_local) if need_local else {}
            rrecs = _remote_fetch(k, need_remote) if need_remote else {}
            for key in p.to_remote:
                rem_ops.append({"kind": k, "key": key, "op": "put", "rec": lrecs[key], "expect": R[k].get(key)})
            for key in p.to_local:
                loc_ops.append({"kind": k, "key": key, "op": "put", "rec": rrecs[key], "expect": L[k].get(key)})
            for key in p.merge:
                m = V2.merge(k, lrecs[key], rrecs[key])
                rem_ops.append({"kind": k, "key": key, "op": "put", "rec": m, "expect": R[k].get(key)})
                loc_ops.append({"kind": k, "key": key, "op": "put", "rec": m, "expect": L[k].get(key)})
                stats["merged"] += 1
            for key in p.del_remote:
                rem_ops.append({"kind": k, "key": key, "op": "del", "expect": R[k].get(key)})
            for key in p.del_local:
                loc_ops.append({"kind": k, "key": key, "op": "del", "expect": L[k].get(key)})
        # الأحداث والسجلات تُدفع/تُسحب بالدفعات؛ المحلي يُطبَّق مباشرة والسحابي عبر الشبكة
        lres = V2.apply_ops(db, loc_ops) if loc_ops else []
        rres = _remote_apply(rem_ops) if rem_ops else []
        outcome = {}                                             # (kind, key) → كل العمليات عليه نجحت؟
        for o, r, is_loc in [(o, r, True) for o, r in zip(loc_ops, lres)] + [(o, r, False) for o, r in zip(rem_ops, rres)]:
            kk = (o["kind"], o["key"])
            outcome[kk] = outcome.get(kk, True) and r["r"] == "ok"
            if r["r"] == "stale":
                stats["stale"] += 1
            elif r["r"] == "skip":
                stats["skipped"] += 1
                if len(stats["warn"]) < 5:
                    stats["warn"].append(f"{o['kind']}: {r.get('why', '')}")
            elif r["r"] == "ok":
                if o["op"] == "del":
                    stats["del_local" if is_loc else "del_cloud"] += 1
                else:
                    stats["to_local" if is_loc else "to_cloud"] += 1
        # إعادة قياس البصمات الفعلية بعد التطبيق لتثبيت الأساس (تفادي أي فرق تطبيع بين القاعدتين)
        touched = {kk[0] for kk in outcome} | {k for k in V2.KINDS if plans[k].same}
        cx2 = V2.Ctx(db)
        for k in touched:
            l2 = V2.digest(db, k, cx2)
            r2 = _call(f"/api/sync/v2/digest?kind={k}", timeout=120)["items"]
            changed = set(plans[k].same) | {key for (kk, key), good in outcome.items() if kk == k and good}
            for key in changed:
                _save_base(db, k, key, l2.get(key), r2.get(key))
        db.commit()
        # الملفات المرفوعة: ما هو موجود في جهة وناقص في الأخرى
        stats.update(sync_files(db))
        return stats
    finally:
        _LOCK.release()


def sync_files(db) -> dict:
    up = down = 0
    local_names = set(V2.file_names(db))
    remote_have = set(_call("/api/sync/v2/files/list")["names"])
    miss = [n for n in local_names if n not in remote_have]
    for n in miss:
        data = V2.read_file(n)
        if data is not None:
            _raw("POST", "/api/sync/v2/files/put?name=" + quote(n), data)
            up += 1
    # ملفات مواد السحابة الناقصة محلياً (المادة موجودة محلياً لكن الملف لم يصل)
    for key in _call("/api/sync/v2/digest?kind=material")["items"]:
        if key.startswith("f" + V2.SEP):
            n = key.split(V2.SEP, 1)[1]
            if n in local_names and not V2.storage.exists(n):
                data = _raw("GET", "/api/sync/v2/files/get?name=" + quote(n))
                if data:
                    V2.save_file(n, data)
                    down += 1
    return {"files_up": up, "files_down": down}


def local_pending(db) -> bool:
    """هل في اللابتوب تغيير لم يُرسل بعد؟ (محسوب محلياً فقط، ومخزَّن 30 ثانية)."""
    import time
    c = _PEND.get("c")
    if c and time.time() - c[0] < 30:
        return c[1]
    _scope(db)
    base = _load_base(db)
    cx = V2.Ctx(db)
    pend = False
    for k in V2.KINDS:
        if k in V2.APPEND_ONLY:
            continue
        cur = V2.digest(db, k, cx)
        b = base[k]
        if any(b.get(key, (None, None))[0] != h for key, h in cur.items()) or any(key not in cur and b[key][0] is not None for key in b):
            pend = True
            break
    _PEND["c"] = (time.time(), pend)
    return pend


def push_now(db: Session, force=False):
    """جولة مزامنة ثنائية الاتجاه كاملة (v2) إن كانت السحابة تدعمها، وإلا الطريقة القديمة (رفع + سحب أحداث/حضور)."""
    if C.MODE != "local":
        return False, "المزامنة تُشغَّل من اللابتوب (APP_MODE=local)"
    _scope(db)
    bad = url_problem(C.CLOUD_URL)
    if bad:
        set_setting(db, "sync_error", f"CLOUD_URL: {bad}")
        return False, f"CLOUD_URL: {bad}"

    def fail(msg):
        streak = int(setting(db, "sync_fail_streak") or 0) + 1
        set_setting(db, "sync_fail_streak", streak)
        set_setting(db, "sync_error", str(msg)[:250])
        record("push", False, msg)
        if streak in (1, 30):
            log(db, "sync_failed", "warn", detail=str(msg)[:200])
        return False, str(msg)[:250]
    try:
        h = _call("/api/health", timeout=60)
    except SyncError as e:
        return fail(e)
    if h.get("sync") != 2:
        set_setting(db, "sync_proto", "1")
        return _push_legacy(db, force)
    set_setting(db, "sync_proto", "2")
    try:
        st = sync_v2(db)
    except SyncError as e:
        db.rollback()
        return fail(e)
    except Exception as e:                                       # noqa: BLE001
        db.rollback()
        return fail("خطأ غير متوقع في المزامنة: " + str(e)[:200])
    if st.get("busy"):
        return True, "جولة مزامنة أخرى قيد التنفيذ"
    moved = st["to_cloud"] + st["to_local"] + st["del_cloud"] + st["del_local"]
    if moved or st["merged"] or st["warn"] or st["files_up"] or st["files_down"]:
        record("push", True, f"إلى السحابة {st['to_cloud']} • إلى اللابتوب {st['to_local']} • حذف سحابي {st['del_cloud']} • حذف محلي {st['del_local']}"
                             f" • دمج تعارض {st['merged']} • ملفات ↑{st['files_up']} ↓{st['files_down']}" + (f" • ⚠ {st['warn'][0]}" if st["warn"] else ""))
    _PEND["c"] = None
    try:
        relayed = relay_outbox(db)
        if relayed:
            record("pull", True, f"أُرسل {relayed} رسالة بريد نيابةً عن السحابة")
    except Exception as e:                                       # noqa: BLE001
        record("pull", False, str(e))
    set_setting(db, "sync_fail_streak", 0)
    set_setting(db, "sync_error", ("تنبيه: " + st["warn"][0][:200]) if st["warn"] else "")
    set_setting(db, "last_sync", lt_now())
    return True, st


def _push_legacy(db: Session, force=False):
    """رفع التغييرات (إن وُجدت) ثم السحب دائماً: تحضير الطلاب الأونلاين وأحداث السحابة، ثم ترحيل بريد السحابة إن لزم."""
    if C.MODE != "local":
        return False, "المزامنة تُشغَّل من اللابتوب (APP_MODE=local)"
    _scope(db)
    bad = url_problem(C.CLOUD_URL)
    if bad:
        set_setting(db, "sync_error", f"CLOUD_URL: {bad}")
        return False, f"CLOUD_URL: {bad}"

    def fail(msg):
        streak = int(setting(db, "sync_fail_streak") or 0) + 1
        set_setting(db, "sync_fail_streak", streak)
        set_setting(db, "sync_error", str(msg)[:250])
        record("push", False, msg)
        if streak in (1, 30):
            log(db, "sync_failed", "warn", detail=str(msg)[:200])
        return False, str(msg)[:250]

    payload = build_payload(db)
    h = hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    res = None
    if force or setting(db, "sync_hash") != h:
        try:
            res = _call("/api/sync/receive", payload)
        except SyncError as e:
            return fail(e)
        set_setting(db, "sync_hash", h)
        record("push", True, f"طلاب {res.get('students', 0)} • حضور جديد {res.get('attendance_added', 0)} • نتائج {res.get('results_synced', 0)}")
    try:
        got = pull(db)
        if got["attendance"] or got["events"]:
            record("pull", True, f"حضور أونلاين جديد {got['attendance']} • أحداث سحابية {got['events']}")
        relayed = relay_outbox(db)
        if relayed:
            record("pull", True, f"أُرسل {relayed} رسالة بريد نيابةً عن السحابة")
    except SyncError as e:
        if res is None:
            return fail(e)
        set_setting(db, "sync_error", "فشل السحب: " + str(e)[:200])
        record("pull", False, str(e))
    except Exception as e:                                       # noqa: BLE001
        set_setting(db, "sync_error", "خطأ في السحب: " + str(e)[:200])
        record("pull", False, str(e))
        if res is None:
            return False, str(e)[:200]
    set_setting(db, "sync_fail_streak", 0)
    if res is not None or not setting(db, "sync_error").startswith("فشل"):
        set_setting(db, "sync_error", "")
    set_setting(db, "last_sync", lt_now())
    return True, res if res is not None else "لا تغييرات للرفع"


def lt_now():
    from ..core import lt
    return lt(now(), "%Y-%m-%d %H:%M:%S")


def pull(db: Session) -> dict:
    _scope(db)
    since = int(setting(db, "cloud_event_cursor") or 0)
    d = _call(f"/api/sync/pull?since={since}")
    sess = {s.uid: s for s in db.query(LabSession)}
    bn = {b.name: b.id for b in db.query(Batch)}
    for s in d["sessions"]:
        if s["uid"] not in sess:
            ns = LabSession(uid=s["uid"], title=s["title"], created_at=_iso(s["created_at"]), att_mode="online",
                            batch_id=bn.get(s.get("batch")))
            db.add(ns)
            db.flush()
            sess[s["uid"]] = ns
    users = {u.username: u.id for u in db.query(User)}
    n_att = n_ev = 0
    for a in d["attendance"]:
        s, uid = sess.get(a["session"]), users.get(a["username"])
        if s and uid and not db.query(Attendance).filter_by(session_id=s.id, user_id=uid).first():
            db.add(Attendance(session_id=s.id, user_id=uid, status=a["status"], method=a["method"], source="cloud",
                              at=_iso(a["at"]), ip=a.get("ip", "")))
            n_att += 1
    for e in d["events"]:
        if not db.query(Event).filter_by(uid=e["uid"]).first():
            db.add(Event(uid=e["uid"], at=_iso(e["at"]), severity=e["severity"], kind=e["kind"], actor_name=e["actor_name"],
                         target=e["target"], detail=e["detail"], ip=e["ip"], ua=e["ua"], node="cloud"))
            n_ev += 1
    if d.get("last_event_id"):
        set_setting(db, "cloud_event_cursor", d["last_event_id"])
    db.commit()
    return {"attendance": n_att, "events": n_ev}


def relay_outbox(db: Session) -> int:
    """إن لم يكن للسحابة مزوّد بريد (Brevo)، يرسل اللابتوب رسائلها عبر Gmail ثم يؤكد ذلك."""
    if not mail_configured():
        return 0
    items = _call("/api/sync/outbox?limit=20").get("items", [])
    sent, failed = [], []
    for m in items:
        try:
            send_mail(m["to"], m["subject"], m["html"])
            sent.append(m["id"])
        except MailError as e:
            if e.offline or not e.permanent:
                break
            failed.append({"id": m["id"], "error": str(e)[:200]})
    if sent or failed:
        _call("/api/sync/outbox/ack", {"sent": sent, "failed": failed})
    return len(sent)


def sync_status(db):
    if C.MODE == "local":
        _scope(db)
    pending = False
    if C.MODE == "local" and C.CLOUD_URL and setting(db, "sync_proto") == "2":
        pending = local_pending(db)
    elif C.MODE == "local" and C.CLOUD_URL:
        payload = build_payload(db)
        pending = setting(db, "sync_hash") != hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {"mode": C.MODE, "cloud_url": C.CLOUD_URL, "url_problem": url_problem(C.CLOUD_URL) if C.MODE == "local" else "",
            "last_sync": setting(db, "last_sync"), "error": setting(db, "sync_error"), "pending": pending,
            "fail_streak": int(setting(db, "sync_fail_streak") or 0),
            "log": [{"at": lt(r.at, "%Y-%m-%d %H:%M:%S"), "direction": r.direction, "ok": bool(r.ok), "detail": r.detail}
                    for r in db.query(SyncLog).order_by(SyncLog.id.desc()).limit(20)]}


# ───────── جهة السحابة
def key_ok(x_api_key: str) -> bool:
    if C.SYNC_API_KEY in ("", "change-me"):
        return False
    return secrets.compare_digest(x_api_key.strip().encode(), C.SYNC_API_KEY.encode())


def _key(x_api_key: str):
    if C.MODE != "cloud":
        raise HTTPException(403, "هذه النسخة ليست سحابية (APP_MODE يجب أن يكون cloud)")
    if C.SYNC_API_KEY in ("", "change-me"):
        raise HTTPException(503, "SYNC_API_KEY غير مضبوط على الاستضافة")
    if not key_ok(x_api_key):
        raise HTTPException(401, "مفتاح المزامنة غير صحيح")


class SyncIn(BaseModel):
    students: list[dict]
    sessions: list[dict]
    attendance: list[dict]
    quizzes: list[dict]


@router.post("/api/sync/receive")
def receive(b: SyncIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    _scope(db)

    def batch_id(name):
        if not name:
            return None
        r = db.query(Batch).filter_by(name=name).first()
        if not r:
            r = Batch(name=name)
            db.add(r)
            db.flush()
        return r.id
    umap = {}
    for s in b.students:
        u = db.query(User).filter_by(username=s["username"]).first()
        if not u and username_taken(s["username"]):
            continue                                             # الاسم محجوز لمعيد آخر على المنصة
        if not u:
            u = User(username=s["username"], role="student", pw_hash=s["pw_hash"])
            db.add(u)
        u.email, u.name, u.pw_hash, u.status = s.get("email", ""), s.get("name", ""), s["pw_hash"], s.get("status", "active")
        u.batch_id = batch_id(s.get("batch"))
        db.flush()
        umap[u.username] = u.id
    smap, n_att, n_res = {}, 0, 0
    for s in b.sessions:
        ls = db.query(LabSession).filter_by(uid=s["uid"]).first()
        if not ls:
            ls = LabSession(uid=s["uid"], created_at=_iso(s["created_at"]))
            db.add(ls)
        ls.title, ls.att_mode, ls.att_until = s["title"], s["att_mode"], _dt(s["att_until"])
        ls.att_opened_at, ls.att_total, ls.late_after = _dt(s["att_opened_at"]), s["att_total"], s["late_after"]
        ls.batch_id = batch_id(s.get("batch"))
        db.flush()
        smap[s["uid"]] = ls.id
    for a in b.attendance:
        sid, uid = smap.get(a["session"]), umap.get(a["username"])
        if not sid or not uid:
            continue
        ex = db.query(Attendance).filter_by(session_id=sid, user_id=uid).first()
        if ex and ex.source == "cloud" and a["method"] != "manual":
            continue                                             # تحضير أونلاين سابق يبقى كما هو
        if not ex:
            ex = Attendance(session_id=sid, user_id=uid)
            db.add(ex)
            n_att += 1
        ex.status, ex.method, ex.source, ex.at, ex.ip, ex.note = a["status"], a["method"], "local", _iso(a["at"]), a.get("ip", ""), a.get("note", "")
    for qd in b.quizzes:
        if not qd.get("session") or qd["session"] not in smap:
            continue
        q = db.query(Quiz).filter_by(uid=qd["uid"]).first()
        if not q:
            q = Quiz(uid=qd["uid"], questions="[]", active=0)
            db.add(q)
        q.session_id, q.title, q.duration, q.opts = smap[qd["session"]], qd["title"], qd["duration"], qd.get("opts", "{}")
        db.flush()
        for r in qd["results"]:
            uid = umap.get(r["username"])
            if not uid:
                continue
            at = db.query(Attempt).filter_by(quiz_id=q.id, user_id=uid).first()
            if not at:
                at = Attempt(quiz_id=q.id, user_id=uid)
                db.add(at)
            at.score, at.total, at.violations, at.submitted_at = r["score"], r["total"], r.get("violations", 0), _iso(r["at"])
            n_res += 1
    db.commit()
    return {"ok": True, "students": len(umap), "sessions": len(smap), "attendance_added": n_att, "results_synced": n_res}


@router.get("/api/sync/pull")
def pull_ep(since: int = 0, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    _scope(db)
    users = {u.id: u.username for u in db.query(User)}
    ses = {s.id: s for s in db.query(LabSession)}
    bn = {b.id: b.name for b in db.query(Batch)}
    rows = db.query(Attendance).filter_by(source="cloud").all()
    need = {a.session_id for a in rows if a.session_id in ses}
    evs = db.query(Event).filter(Event.id > since).order_by(Event.id).limit(500).all()
    return {"sessions": [{"uid": ses[i].uid, "title": ses[i].title, "created_at": ses[i].created_at.isoformat(),
                          "batch": bn.get(ses[i].batch_id, "")} for i in need],
            "attendance": [{"session": ses[a.session_id].uid, "username": users.get(a.user_id, ""), "status": a.status,
                            "method": a.method, "at": a.at.isoformat(), "ip": a.ip}
                           for a in rows if a.session_id in ses and a.user_id in users],
            "events": [{"uid": e.uid, "at": e.at.isoformat(), "severity": e.severity, "kind": e.kind,
                        "actor_name": e.actor_name, "target": e.target, "detail": e.detail, "ip": e.ip, "ua": e.ua} for e in evs],
            "last_event_id": evs[-1].id if evs else since}


@router.get("/api/sync/outbox")
def outbox_out(limit: int = 20, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    if provider() != "none":                                     # للسحابة مزوّد بريد خاص بها: لا حاجة للترحيل
        return {"items": []}
    rows = db.query(Outbox).filter(Outbox.sent_at == None, Outbox.tries < 8).order_by(Outbox.id).limit(min(limit, 50)).all()   # noqa: E711
    return {"items": [{"id": m.id, "to": m.to_addr, "subject": m.subject, "html": m.html} for m in rows]}


class AckIn(BaseModel):
    sent: list[int] = []
    failed: list[dict] = []


@router.post("/api/sync/outbox/ack")
def outbox_ack(b: AckIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _key(x_api_key)
    for m in db.query(Outbox).filter(Outbox.id.in_(b.sent)):
        m.sent_at, m.html, m.last_error = now(), "", "أُرسلت عبر اللابتوب"
    for f in b.failed:
        m = db.get(Outbox, f.get("id"))
        if m:
            m.tries, m.last_error = 8, str(f.get("error", ""))[:240]
    db.commit()
    return {"ok": True}


# ───────── جهة السحابة: نقاط v2 (كلها بمفتاح المزامنة)
class FetchIn(BaseModel):
    kind: str
    keys: list[str]


class OpsIn(BaseModel):
    ops: list[dict]


def _v2(x_api_key, db):
    _key(x_api_key)
    _scope(db)


@router.get("/api/sync/v2/digest")
def v2_digest(kind: str, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    if kind not in V2.KINDS:
        raise HTTPException(422, "نوع غير معروف")
    return {"kind": kind, "items": V2.digest(db, kind)}


@router.post("/api/sync/v2/fetch")
def v2_fetch(b: FetchIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    if b.kind not in V2.KINDS or len(b.keys) > 500:
        raise HTTPException(422, "طلب غير صالح")
    return {"records": V2.export(db, b.kind, keys=b.keys)}


@router.post("/api/sync/v2/apply")
def v2_apply(b: OpsIn, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    if len(b.ops) > 500:
        raise HTTPException(413, "دفعة كبيرة")
    return {"results": V2.apply_ops(db, b.ops)}


@router.get("/api/sync/v2/files/list")
def v2_files_list(x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    return {"names": [n for n in V2.file_names(db) if V2.storage.exists(n)]}


@router.get("/api/sync/v2/files/get")
def v2_files_get(name: str, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    if name not in set(V2.file_names(db)):
        raise HTTPException(404, "ملف غير مسجَّل")
    data = V2.read_file(name)
    if data is None:
        raise HTTPException(404, "الملف غير موجود")
    return Response(data, media_type="application/octet-stream")


@router.post("/api/sync/v2/files/put")
async def v2_files_put(request: Request, name: str, x_api_key: str = Header(default=""), db: Session = Depends(get_db)):
    _v2(x_api_key, db)
    import re
    if not re.match(r"^[A-Za-z0-9._-]{1,200}$", name) or ".." in name:
        raise HTTPException(422, "اسم ملف غير صالح")
    data = await request.body()
    if len(data) > V2.MAX_FILE:
        raise HTTPException(413, "الملف كبير")
    V2.save_file(name, data)
    return {"ok": True}
