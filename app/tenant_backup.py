"""نسخ احتياطي واستعادة لكل مستخدم/مؤسسة حسب الصلاحية الممنوحة من الأعلى.

من يستطيع ماذا (يجب تحقق الشرطين معاً):
  1) سياسة الإدارة العامة (عامة + استثناء لكل معيد/مؤسسة): create / restore / auto / keep / files / max_mb.
  2) صلاحية داخل المؤسسة: backup.create / backup.restore (المالك كل شيء، المدير الإنشاء، والتفويض للأسفل ضمن نطاق وحدة).
النطاق: مالك/مدير/معيد مستقل = كل بياناته؛ مدير قسم بتفويض = بيانات وحدته وأبنائها (وحدات، أعضاء أدنى رتبة، قبول، حفظ).
العزل: كل استعلام يقيَّد صراحةً بـ owner_id (وinstitution_id)؛ الملف مشفّر بمفتاح مشتق من عبارة النظام + رقم المستأجر
(فلا تُفكّ نسخة مستأجر بمفتاح آخر)، وعند الاستعادة يُرفض الملف كله إن وُجد فيه صف لمستأجر آخر.
الاستعادة: دمج (يرجع المحذوف/المعدَّل ولا يلمس الجديد) أو استبدال كامل (للنسخة الكاملة فقط)؛ تسبقها نسخة أمان تلقائية،
وتجري داخل معاملة واحدة (فشل = لا تغيير). لا تُستعاد صفوف رتبتها ≥ رتبة المستعيد، ولا صف المستعيد نفسه ولا صف المالك."""
from __future__ import annotations

import gzip
import hashlib
import json
import secrets
import shutil
import tarfile
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import backup as BK
from . import cache
from . import config as C
from . import storage
from .core import current, get_db, log, lt, rate
from .database import (AcademicTerm, Attendance, Attempt, Base, Batch, Comment, Grant, Institution, LabSession, Link, Material, OrgGrant,
                       OrgUnit, QuranLog, Quiz, Setting, SchoolSubject, TeachingAssignment, TimetableSlot, ResultEntry, StudentProfile, Guardianship,
                       BehaviorRecord, StaffRecord, StaffAttendance, SessionLocal, StudentApplication, Subject, TenantBackup, User, UserUnit, engine, now)
from .notify import notify
from .org import RANK, _my_perms, _perm_paths
from .security import verify_pw

router = APIRouter(prefix="/api/backup")

# ترتيب الجداول (الآباء أولاً). Event/Notification/Outbox عمداً خارج النسخة (سجلات مؤقتة).
TENANT_MODELS = [Batch, User, Grant, Subject, LabSession, Attendance, Quiz, Attempt, Material, Comment, Link, OrgUnit, UserUnit, OrgGrant,
                 StudentApplication, AcademicTerm, QuranLog, SchoolSubject, TeachingAssignment, TimetableSlot, ResultEntry, StudentProfile,
                 Guardianship, BehaviorRecord, StaffRecord, StaffAttendance]
T = {m.__tablename__: m.__table__ for m in TENANT_MODELS}
SCOPED = ("org_units", "user_units", "users", "student_applications", "quran_logs")        # ما يدخل في النسخة بنطاق وحدة
POL_DEF = {"create": 1, "restore": 1, "auto": 1, "keep": 5, "files": 1, "max_mb": 200}
_SEM = threading.BoundedSemaphore(2)                                                       # حدّ التوازي داخل العملية


# ───────────────────────── السياسة
def _json(db, key, default):
    r = db.get(Setting, key)
    try:
        return json.loads(r.value) if r and r.value else default
    except ValueError:
        return default


def _setj(db, key, val):
    r = db.get(Setting, key)
    if val is None:
        if r:
            db.delete(r)
    elif r:
        r.value = json.dumps(val)
    else:
        db.add(Setting(key=key, value=json.dumps(val)))
    db.commit()


def clean_policy(d: dict) -> dict:
    out = {}
    for k in ("create", "restore", "auto", "files"):
        if k in d:
            out[k] = 1 if d[k] in (1, True, "1") else 0
    if "keep" in d:
        out["keep"] = max(1, min(30, int(d["keep"])))
    if "max_mb" in d:
        out["max_mb"] = max(5, min(2000, int(d["max_mb"])))
    return out


def policy(db, kind: str, ident: int | None) -> dict:
    base = {**POL_DEF, **_json(db, f"bk_pol_{kind}", {})}
    if ident:
        base.update(_json(db, f"bk_ov_{kind}:{ident}", {}))
    return base


# ───────────────────────── من أنا وماذا أملك
class Ctx:
    def __init__(self, db, u: User):
        self.u = u
        if u.institution_id and u.inst_role in RANK:
            self.kind, self.tenant, self.inst = "inst", u.owner_id, u.institution_id
            perms = _my_perms(db, u)
            # النطاق = أضيق نطاق بين صلاحيتي الإنشاء/الاستعادة المملوكتين (لا يتسرب نطاق صلاحية إلى أخرى)
            pp = [_perm_paths(db, u, x) for x in ("backup.create", "backup.restore") if x in perms]
            self.paths = None if any(x is None for x in pp) and u.inst_role in ("owner", "admin") else (
                None if pp and all(x is None for x in pp) else sorted({q for x in pp if x for q in x}))
            ident = u.institution_id
        elif u.role in ("admin", "teacher") and not u.institution_id:
            self.kind, self.tenant, self.inst, self.paths = "user", (u.owner_id or u.id), None, None
            perms = {"backup.create", "backup.restore"}
            ident = self.tenant
        else:
            raise HTTPException(403, "النسخ الاحتياطي غير متاح لهذا الحساب")
        self.pol = policy(db, self.kind, ident)
        self.can_create = bool(self.pol["create"]) and "backup.create" in perms
        self.can_restore = bool(self.pol["restore"]) and "backup.restore" in perms
        self.can_auto = bool(self.pol["auto"]) and self.can_create and self.paths is None
        self.rank = RANK.get(u.inst_role, 100) if self.kind == "inst" else 100
        self.units: list[int] = []
        if self.paths is not None:
            self.units = [x.id for x in db.query(OrgUnit).filter(OrgUnit.owner_id == self.tenant, OrgUnit.institution_id == self.inst, OrgUnit.status == "active")
                          if any(x.path.startswith(p) for p in self.paths)]


def _ctx(db, u) -> Ctx:
    return Ctx(db, u)


# ───────────────────────── التصدير
def _sel(con, t, where):
    return con.execution_options(stream_results=True).execute(select(t).where(*where))


def _where(table: str, tenant: int, inst: int | None, units: list[int] | None, rank: int | None, con):
    t = T[table]
    w = [t.c.owner_id == tenant]
    if inst is not None and "institution_id" in t.c:
        w.append(t.c.institution_id == inst)
    if units is None:
        return w
    # نسخة بنطاق وحدة
    if table == "org_units":
        w.append(t.c.id.in_(units or [0]))
    elif table == "user_units":
        w.append(t.c.unit_id.in_(units or [0]))
    elif table in ("student_applications", "quran_logs"):
        w.append(t.c.unit_id.in_(units or [0]))
    elif table == "users":
        uu = T["user_units"]
        ids = [r[0] for r in con.execute(select(uu.c.user_id).where(uu.c.owner_id == tenant, uu.c.unit_id.in_(units or [0])))]
        low = [k for k, v in RANK.items() if v < (rank or 0)]
        w += [t.c.id.in_(ids or [0]), t.c.inst_role.in_(low or [""])]
    return w


def _read_file(key: str) -> bytes | None:
    name = Path(key).name
    try:
        if storage.enabled():
            return storage._client().get_object(Bucket=storage.cfg()["bucket"], Key=storage._k(name))["Body"].read()
        p = C.UPLOAD_DIR / name
        return p.read_bytes() if p.exists() else None
    except Exception:                                                # noqa: BLE001
        return None


def _pass(tenant: int) -> str:
    return f"{BK._pass()}|tenant|{tenant}"


def _make(bid: int):
    """ينفّذ نسخة مسجَّلة (صف TenantBackup) — يُستدعى في خيط خلفي أو من العامل. الحدّ على التوازي هنا فقط."""
    with _SEM:
        _do_make(bid)


def _do_make(bid: int):
    BK.polite()
    if True:
        with SessionLocal() as db:
            b = db.get(TenantBackup, bid)
            if not b or b.status not in ("queued", "running"):
                return
            if not cache.lock(f"tbk:{b.owner_id}", 3600):
                b.status, b.detail = "failed", "عملية أخرى جارية لهذا الحساب"
                db.commit()
                return
            b.status = "running"
            db.commit()
            work = Path(tempfile.mkdtemp(prefix="ttatbk_"))
            try:
                units = json.loads(b.scope_units) if b.scope_units else None
                rank = None
                if units is not None:
                    cu = db.get(User, b.created_by)
                    rank = RANK.get(cu.inst_role, 0) if cu else 0
                counts, files_n, skipped = {}, 0, 0
                (work / "tables").mkdir()
                cap = int(policy(db, "inst" if b.institution_id else "user", b.institution_id or b.owner_id)["max_mb"]) * 1024 * 1024
                used = 0
                with engine.connect() as con:
                    for tn, t in T.items():
                        if units is not None and tn not in SCOPED:
                            continue
                        n = 0
                        with gzip.open(work / "tables" / f"{tn}.jsonl.gz", "wt", encoding="utf-8", compresslevel=6) as g:
                            for row in _sel(con, t, _where(tn, b.owner_id, b.institution_id, units, rank, con)):
                                g.write(json.dumps({k: BK._ser(v) for k, v in row._mapping.items()}, ensure_ascii=False) + "\n")
                                n += 1
                                if n % 400 == 0:
                                    time.sleep(0.003)
                        counts[tn] = n
                    if b.with_files and units is None:
                        (work / "files").mkdir()
                        m = T["materials"]
                        for r in con.execute(select(m.c.url).where(m.c.owner_id == b.owner_id, m.c.kind == "file", m.c.url != "")):
                            data = _read_file(r[0])
                            if data is None or used + len(data) > cap:
                                skipped += 1
                                continue
                            (work / "files" / Path(r[0]).name).write_bytes(data)
                            used += len(data)
                            files_n += 1
                man = {"kind": "tenant", "tenant": b.owner_id, "institution_id": b.institution_id, "units": units, "created": datetime.utcnow().isoformat(),
                       "version": C.VERSION, "tables": counts, "files": files_n}
                (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
                tar = work / "b.tar.gz"
                with tarfile.open(tar, "w:gz", compresslevel=6) as tf:
                    tf.add(work / "manifest.json", "manifest.json")
                    tf.add(work / "tables", "tables")
                    if files_n:
                        tf.add(work / "files", "files")
                name = f"tenant-{b.owner_id}-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(4)}.ttabak"
                out = work / name
                BK.encrypt_file(tar, out, _pass(b.owner_id))
                h = hashlib.sha256()
                with open(out, "rb") as f:
                    for blk in iter(lambda: f.read(BK.CHUNK), b""):
                        h.update(blk)
                okd = 0
                for d in BK.destinations():
                    try:
                        BK._put(d, out, name)
                        okd += 1
                    except Exception:                                # noqa: BLE001
                        pass
                if not okd:
                    raise RuntimeError("تعذّر الحفظ في أي وجهة تخزين")
                b.name, b.size, b.sha256, b.counts, b.status = name, out.stat().st_size, h.hexdigest(), json.dumps(counts), "ok"
                b.detail = f"{sum(counts.values())} سجل" + (f"، {files_n} ملف" if files_n else "") + (f"، تخطّي {skipped} ملف (تجاوز الحد)" if skipped else "")
            except Exception as e:                                   # noqa: BLE001
                b.status, b.detail = "failed", ("فشل: " + str(e))[:290]
            finally:
                shutil.rmtree(work, ignore_errors=True)
                cache.unlock(f"tbk:{b.owner_id}")
            db.commit()
            _rotate(db, b.owner_id, b.institution_id)


def _rotate(db, tenant: int, inst: int | None):
    keep = int(policy(db, "inst" if inst else "user", inst or tenant)["keep"])
    for kind, n in (("manual", keep), ("auto", max(keep, 7)), ("safety", 3)):
        rows = (db.query(TenantBackup).filter(TenantBackup.owner_id == tenant, TenantBackup.kind == kind, TenantBackup.status == "ok")
                .order_by(TenantBackup.id.desc()).all())
        for r in rows[n:]:
            _drop_file(r)
            db.delete(r)
    db.commit()


def _drop_file(b: TenantBackup):
    if b.name:
        for d in BK.destinations():
            BK._del(d, b.name)


def queue(db, tenant, inst, by, units, files, note, kind="manual", run=True) -> TenantBackup:
    b = TenantBackup(owner_id=tenant, institution_id=inst, created_by=by, kind=kind, status="queued", with_files=1 if files else 0,
                     scope_units=json.dumps(units) if units is not None else "", note=note[:200])
    db.add(b)
    db.commit()
    if run:
        threading.Thread(target=_make, args=(b.id,), daemon=True, name="tta-tbk").start()
    return b


# ───────────────────────── الاستعادة
def _restore(bid: int, actor_id: int, mode: str):
    with _SEM:
        with SessionLocal() as db:
            b = db.get(TenantBackup, bid)
            actor = db.get(User, actor_id)
            res = {"ok": False, "detail": ""}
            tmp = Path(tempfile.mkdtemp(prefix="ttatrs_"))
            src = None
            try:
                ctx = Ctx(db, actor)
                units = json.loads(b.scope_units) if b.scope_units else None
                if not cache.lock(f"tbk:{b.owner_id}", 3600):
                    raise RuntimeError("عملية نسخ/استعادة أخرى جارية لهذا الحساب")
                locked = True
                try:
                    src = BK.fetch(b.name)
                    dec = tmp / "d.tar.gz"
                    BK.decrypt_file(src, dec, _pass(b.owner_id))
                    with tarfile.open(dec, "r:gz") as tf:
                        tf.extractall(tmp / "x", filter="data")
                    man = json.loads((tmp / "x" / "manifest.json").read_text(encoding="utf-8"))
                    if man.get("kind") != "tenant" or man.get("tenant") != b.owner_id or man.get("institution_id") != b.institution_id:
                        raise RuntimeError("الملف لا يخص هذا الحساب")
                    # نسخة أمان من الحالة الحالية (بنفس نطاق النسخة المستعادة) قبل أي تغيير
                    sb = queue(db, b.owner_id, b.institution_id, actor.id, units, False, "تلقائية قبل الاستعادة", "safety", run=False)
                    cache.unlock(f"tbk:{b.owner_id}")
                    locked = False
                    _do_make(sb.id)
                    db.refresh(sb)
                    if sb.status != "ok":
                        raise RuntimeError("تعذّر أخذ نسخة الأمان — أُلغيت الاستعادة: " + sb.detail)
                    if not cache.lock(f"tbk:{b.owner_id}", 3600):
                        raise RuntimeError("عملية أخرى بدأت أثناء التحضير")
                    locked = True
                    protected = {actor.id, b.owner_id}
                    if b.institution_id:
                        inst = db.get(Institution, b.institution_id)
                        if inst:
                            protected.add(inst.admin_user_id)
                    stats = {"restored": 0, "inserted": 0, "skipped": 0, "removed": 0}
                    with engine.begin() as con:
                        names = [tn for tn in T if (units is None or tn in SCOPED)]
                        if mode == "replace":
                            for tn in reversed(names):
                                t = T[tn]
                                cond = [t.c.owner_id == b.owner_id]
                                if tn == "users":
                                    cond.append(t.c.id.notin_(protected))
                                    if ctx.kind == "user":
                                        cond.append(t.c.role == "student")
                                    else:
                                        low = [k for k, v in RANK.items() if v < ctx.rank]
                                        cond.append(t.c.inst_role.in_(low or [""]))
                                stats["removed"] += con.execute(t.delete().where(*cond)).rowcount or 0
                        for tn in names:
                            p = tmp / "x" / "tables" / f"{tn}.jsonl.gz"
                            if not p.exists():
                                continue
                            t = T[tn]
                            cols = {c.name for c in t.columns}
                            rows = []
                            with gzip.open(p, "rt", encoding="utf-8") as g:
                                for line in g:
                                    r = {k: BK._de(v) for k, v in json.loads(line).items() if k in cols}
                                    if r.get("owner_id") != b.owner_id or ("institution_id" in cols and b.institution_id and r.get("institution_id") != b.institution_id):
                                        raise RuntimeError("الملف يحتوي بيانات لا تخص هذا الحساب — رُفض بالكامل")
                                    rows.append(r)
                            for i in range(0, len(rows), 500):
                                part = rows[i:i + 500]
                                if tn == "users":
                                    part = _guard_users(con, t, part, ctx, protected, b, stats)
                                if not part:
                                    continue
                                ids = [r["id"] for r in part]
                                have = {r[0]: r[1] for r in con.execute(select(t.c.id, t.c.owner_id).where(t.c.id.in_(ids)))}
                                ins = []
                                pairs = {}
                                if tn == "user_units":
                                    pairs = {(x[0], x[1]): x[2] for x in con.execute(select(t.c.user_id, t.c.unit_id, t.c.id).where(
                                        t.c.owner_id == b.owner_id, t.c.user_id.in_([r["user_id"] for r in part])))}
                                for r in part:
                                    if tn == "user_units" and pairs.get((r["user_id"], r["unit_id"]), r["id"]) != r["id"]:
                                        stats["skipped"] += 1
                                        continue
                                    if r["id"] in have:
                                        if have[r["id"]] != b.owner_id:
                                            stats["skipped"] += 1                  # معرّف يخص مستأجراً آخر: لا نلمسه أبداً
                                            continue
                                        con.execute(t.update().where(t.c.id == r["id"], t.c.owner_id == b.owner_id).values(**{k: v for k, v in r.items() if k != "id"}))
                                        stats["restored"] += 1
                                    else:
                                        ins.append(r)
                                if ins:
                                    con.execute(t.insert(), ins)
                                    stats["inserted"] += len(ins)
                    nf = 0
                    fdir = tmp / "x" / "files"
                    if fdir.exists() and units is None:
                        mats = {Path(r[0]).name for r in db.query(Material.url).filter(Material.owner_id == b.owner_id, Material.kind == "file")}
                        for f in fdir.iterdir():
                            if f.name in mats and not storage.exists(f.name):
                                storage.save(f.name, f.read_bytes())
                                nf += 1
                    res = {"ok": True, "detail": f"أُعيد {stats['restored']} وأُضيف {stats['inserted']}" + (f"، حُذف {stats['removed']} (استبدال)" if mode == "replace" else "")
                           + (f"، تخطّي {stats['skipped']}" if stats["skipped"] else "") + (f"، ملفات {nf}" if nf else "")}
                finally:
                    if locked:
                        cache.unlock(f"tbk:{b.owner_id}")
            except Exception as e:                                   # noqa: BLE001
                res = {"ok": False, "detail": ("فشلت الاستعادة (لم يتغير شيء): " + str(e))[:380]}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
                if src is not None:
                    shutil.rmtree(src.parent, ignore_errors=True)
            b = db.get(TenantBackup, bid)
            b.restore_state, b.restore_at, b.restore_by, b.restore_detail = ("ok" if res["ok"] else "failed"), now(), actor_id, res["detail"]
            db.commit()
            log(db, "backup_restore", "high" if res["ok"] else "warn", actor, target=b.name, detail=f"{mode}: {res['detail']}", owner=b.owner_id)
            notify(db, actor_id, "اكتملت الاستعادة" if res["ok"] else "فشلت الاستعادة", res["detail"], "info", "")
            db.commit()


def _guard_users(con, t, part, ctx: Ctx, protected, b, stats):
    """يمنع التصعيد: لا يُستعاد صف رتبته ≥ رتبة المستعيد، ولا المحميّون، ولا من يتعارض اسمه مع مستخدم آخر."""
    ok = []
    for r in part:
        if r["id"] in protected or r.get("role") == "super":
            stats["skipped"] += 1
            continue
        if ctx.kind == "inst":
            if RANK.get(r.get("inst_role") or "", 0) >= ctx.rank:
                stats["skipped"] += 1
                continue
        elif r.get("role") != "student":
            stats["skipped"] += 1
            continue
        r["token"], r["fail_count"], r["locked_until"] = "", 0, None             # لا تُبعث جلسات قديمة
        ok.append(r)
    if ok:
        clash = {row[0]: row[1] for row in con.execute(select(t.c.username, t.c.id).where(t.c.username.in_([r["username"] for r in ok])))}
        keep = []
        for r in ok:
            if r["username"] in clash and clash[r["username"]] != r["id"]:
                stats["skipped"] += 1
            else:
                keep.append(r)
        ok = keep
    return ok


# ───────────────────────── API
def _item(b: TenantBackup) -> dict:
    return {"id": b.id, "at": lt(b.created_at), "kind": b.kind, "status": b.status, "size": b.size, "note": b.note, "detail": b.detail,
            "scoped": bool(b.scope_units), "files": bool(b.with_files), "counts": sum((json.loads(b.counts or "{}")).values()),
            "restore_state": b.restore_state, "restore_at": lt(b.restore_at), "restore_detail": b.restore_detail}


def _mine(db, ctx: Ctx, bid: int) -> TenantBackup:
    b = db.get(TenantBackup, bid)
    if not b or b.owner_id != ctx.tenant or (ctx.inst and b.institution_id != ctx.inst):
        raise HTTPException(404, "النسخة غير موجودة")
    if ctx.paths is not None:                                       # مفوَّض بنطاق: لا يرى إلا نسخاً بنطاقه
        sc = json.loads(b.scope_units) if b.scope_units else None
        if sc is None or not set(sc) <= set(ctx.units):
            raise HTTPException(404, "النسخة غير موجودة")
    return b


@router.get("/me")
def me(u: User = Depends(current), db: Session = Depends(get_db)):
    c = _ctx(db, u)
    q = db.query(TenantBackup).filter(TenantBackup.owner_id == c.tenant)
    if c.inst:
        q = q.filter(TenantBackup.institution_id == c.inst)
    rows = q.order_by(TenantBackup.id.desc()).limit(40).all()
    stale = now() - timedelta(minutes=45)
    items = []
    for b in rows:
        if b.status in ("queued", "running") and b.created_at < stale:
            b.status, b.detail = "failed", "انتهت المهلة"
            db.commit()
        try:
            _mine(db, c, b.id)
        except HTTPException:
            continue
        items.append(_item(b))
    auto = _json(db, f"tbk_auto:{c.tenant}", {"every": "off", "files": 0})
    return {"kind": c.kind, "whole": c.paths is None, "can_create": c.can_create, "can_restore": c.can_restore, "can_auto": c.can_auto,
            "policy": {k: c.pol[k] for k in ("keep", "files", "max_mb")}, "auto": auto, "items": items, "units": len(c.units)}


class CreateIn(BaseModel):
    files: bool = False
    note: str = Field(default="", max_length=200)


@router.post("/create")
def create(b: CreateIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    c = _ctx(db, u)
    if not c.can_create:
        log(db, "permission_denied", "warn", u, target="backup.create", owner=c.tenant)
        raise HTTPException(403, "لا تملك صلاحية إنشاء نسخة احتياطية (يحددها المسؤول الأعلى)")
    rate(f"tbk:c:{u.id}", 6, 3600, "عدد كبير من النسخ — حاول لاحقاً")
    if b.files and not c.pol["files"]:
        raise HTTPException(403, "تضمين الملفات غير مسموح لحسابك")
    if c.paths is not None and not c.units:
        raise HTTPException(400, "لا وحدات ضمن نطاقك")
    running = db.query(TenantBackup).filter(TenantBackup.owner_id == c.tenant, TenantBackup.status.in_(("queued", "running")),
                                            TenantBackup.created_at > now() - timedelta(minutes=45)).count()
    if running:
        raise HTTPException(409, "توجد عملية جارية — انتظر حتى تنتهي")
    nb = queue(db, c.tenant, c.inst, u.id, c.units if c.paths is not None else None, b.files, b.note)
    log(db, "backup_create", "info", u, target=str(nb.id), detail="نسخة بنطاق وحدة" if c.paths is not None else "نسخة كاملة", request=request, owner=c.tenant)
    return {"ok": True, "id": nb.id}


class RestoreIn(BaseModel):
    mode: str = "merge"
    password: str = Field(min_length=1, max_length=200)
    confirm: str = ""


@router.post("/{bid}/restore")
def restore(bid: int, b: RestoreIn, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    c = _ctx(db, u)
    if not c.can_restore:
        log(db, "permission_denied", "warn", u, target="backup.restore", owner=c.tenant)
        raise HTTPException(403, "لا تملك صلاحية الاستعادة (يحددها المسؤول الأعلى)")
    rate(f"tbk:r:{u.id}", 5, 3600, "محاولات استعادة كثيرة")
    if not verify_pw(b.password, u.pw_hash):
        rate(f"tbk:rp:{u.id}", 5, 900, "كلمة مرور خاطئة مرات كثيرة")
        raise HTTPException(403, "كلمة المرور غير صحيحة")
    if b.confirm.strip() != "استعادة":
        raise HTTPException(400, "اكتب كلمة «استعادة» للتأكيد")
    if b.mode not in ("merge", "replace"):
        raise HTTPException(400, "وضع غير معروف")
    row = _mine(db, c, bid)
    if row.status != "ok":
        raise HTTPException(409, "النسخة غير صالحة للاستعادة")
    if b.mode == "replace" and (c.paths is not None or row.scope_units):
        raise HTTPException(400, "الاستبدال الكامل للنسخ الكاملة وبصلاحية كاملة فقط")
    if row.restore_state == "running" and row.restore_at and row.restore_at > now() - timedelta(minutes=45):
        raise HTTPException(409, "استعادة جارية")
    row.restore_state, row.restore_at, row.restore_by, row.restore_detail = "running", now(), u.id, "قيد التنفيذ…"
    db.commit()
    log(db, "backup_restore_start", "high", u, target=str(bid), detail=b.mode, request=request, owner=c.tenant)
    threading.Thread(target=_restore, args=(bid, u.id, b.mode), daemon=True, name="tta-tbk-restore").start()
    return {"ok": True}


@router.delete("/{bid}")
def remove(bid: int, request: Request, u: User = Depends(current), db: Session = Depends(get_db)):
    c = _ctx(db, u)
    if not c.can_create:
        raise HTTPException(403, "لا تملك الصلاحية")
    row = _mine(db, c, bid)
    if row.status in ("queued", "running"):
        raise HTTPException(409, "العملية جارية")
    _drop_file(row)
    db.delete(row)
    db.commit()
    log(db, "backup_delete", "info", u, target=str(bid), request=request, owner=c.tenant)
    return {"ok": True}


class AutoIn(BaseModel):
    every: str = "off"
    files: bool = False


@router.post("/auto")
def auto(b: AutoIn, u: User = Depends(current), db: Session = Depends(get_db)):
    c = _ctx(db, u)
    if not c.can_auto:
        raise HTTPException(403, "الجدولة التلقائية غير متاحة لحسابك")
    if b.every not in ("off", "daily", "weekly"):
        raise HTTPException(400, "قيمة غير صحيحة")
    if b.files and not c.pol["files"]:
        raise HTTPException(403, "تضمين الملفات غير مسموح")
    _setj(db, f"tbk_auto:{c.tenant}", {"every": b.every, "files": 1 if b.files else 0, "by": u.id})
    return {"ok": True}


def tick_auto(limit: int = 20):
    """يُستدعى من العامل: ينشئ النسخ التلقائية المستحقة لمن فعّلها (بحدّ أقصى لكل دورة لحماية الخادم)."""
    done = 0
    with SessionLocal() as db:
        for r in db.query(Setting).filter(Setting.key.like("tbk_auto:%")).all():
            if done >= limit:
                break
            try:
                tenant = int(r.key.split(":", 1)[1])
                cfg = json.loads(r.value)
            except (ValueError, IndexError):
                continue
            if cfg.get("every") not in ("daily", "weekly"):
                continue
            owner = db.get(User, tenant)
            if not owner or owner.status != "active":
                continue
            inst = owner.institution_id
            pol = policy(db, "inst" if inst else "user", inst or tenant)
            if not (pol["auto"] and pol["create"]):
                continue
            last = db.query(TenantBackup.created_at).filter(TenantBackup.owner_id == tenant, TenantBackup.kind == "auto").order_by(TenantBackup.id.desc()).first()
            gap = timedelta(days=7 if cfg["every"] == "weekly" else 1) - timedelta(minutes=30)
            if last and now() - last[0] < gap:
                continue
            b = queue(db, tenant, inst, cfg.get("by"), None, bool(cfg.get("files") and pol["files"]), "تلقائية", "auto", run=False)
            _make(b.id)
            done += 1
    return done
