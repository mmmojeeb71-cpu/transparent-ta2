"""نسخ احتياطي متعدد الوجهات، مشفّر، مع تدوير (يومي/أسبوعي/شهري) واختبار استعادة فعلي.

الفكرة:
  1) تفريغ منطقي لكل الجداول إلى JSONL (يعمل على SQLite وPostgreSQL دون pg_dump) + الملفات المرفوعة اختيارياً،
  2) ضغط tar.gz ثم تشفير AES-256-GCM بالتدفق (لا يحمّل الملف كله في الذاكرة) بمفتاح مشتق من BACKUP_PASSPHRASE (scrypt)،
  3) رفع نفس الملف إلى كل الوجهات: قرص محلي، مجلدات إضافية (قرص خارجي/مثبّت)، وأي عدد من وجهات S3 (R2/B2/Wasabi/AWS)،
  4) تحقق فعلي: فك التشفير ثم تحميل النسخة في قاعدة SQLite مؤقتة ومقارنة أعداد الصفوف بالبيان (manifest)،
  5) تدوير بنظام الجدّ-الأب-الابن، وتسجيل كل شيء في backup_log.
الاستعادة: `python tools/restore.py <ملف.ttabak> --target <DATABASE_URL>` (لا تتم من الواجهة عمداً لتفادي الحوادث)."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import shutil
import struct
import tarfile
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, func, select, text

from . import cache
from . import config as C
from .database import Base, BackupLog, SessionLocal, engine, now

MAGIC = b"TTABAK1\n"
CHUNK = 1024 * 1024
LOCAL_DIR = C.BASE / "data" / "backups"
_state = {"running": False}


# ───────────────────────── التشفير بالتدفق (AES-256-GCM، كتل 1MiB، نونس = بادئة عشوائية + عدّاد)
def _key(passphrase: str, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(passphrase.encode())


_BOOT = time.time()


def polite():
    """يخفّض أولوية الخيط الحالي (Linux) كي لا تبطّئ النسخ الاحتياطية خدمة المستخدمين."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 15)
    except Exception:                                                # noqa: BLE001
        pass


def _pass() -> str:
    return C.BACKUP_PASSPHRASE or ("derived:" + C.APP_SECRET)


def encrypt_file(src: Path, dst: Path, passphrase: str | None = None):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, prefix = os.urandom(16), os.urandom(4)
    aes = AESGCM(_key(passphrase or _pass(), salt))
    with open(src, "rb") as f, open(dst, "wb") as o:
        o.write(MAGIC + salt + prefix)
        i = 0
        while True:
            blk = f.read(CHUNK)
            last = len(blk) < CHUNK
            # بايت «الأخيرة» داخل البيانات المصادَق عليها يمنع بتر الملف دون اكتشاف
            ct = aes.encrypt(prefix + struct.pack(">Q", i), blk, b"L" if last else b"M")
            o.write(struct.pack(">I", len(ct)) + ct)
            i += 1
            if last:
                break


def decrypt_file(src: Path, dst: Path, passphrase: str | None = None):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    with open(src, "rb") as f, open(dst, "wb") as o:
        if f.read(len(MAGIC)) != MAGIC:
            raise ValueError("ملف ليس نسخة Transparent TA أو تالف")
        salt, prefix = f.read(16), f.read(4)
        aes = AESGCM(_key(passphrase or _pass(), salt))
        i, saw_last = 0, False
        while True:
            h = f.read(4)
            if not h:
                break
            (n,) = struct.unpack(">I", h)
            ct = f.read(n)
            nonce = prefix + struct.pack(">Q", i)
            try:
                try:
                    pt = aes.decrypt(nonce, ct, b"M")
                except Exception:                                  # noqa: BLE001
                    pt = aes.decrypt(nonce, ct, b"L")
                    saw_last = True
            except Exception as e:                                 # noqa: BLE001
                raise ValueError("فشل فك التشفير: عبارة السر خاطئة أو الملف تالف") from e
            o.write(pt)
            i += 1
        if not saw_last:
            raise ValueError("النسخة مبتورة (لم تكتمل)")


# ───────────────────────── التفريغ والتحميل
def _ser(v):
    if isinstance(v, datetime):
        return {"$dt": v.isoformat()}
    if isinstance(v, (bytes, bytearray)):
        return {"$b": bytes(v).hex()}
    return v


def _de(v):
    if isinstance(v, dict):
        if "$dt" in v:
            return datetime.fromisoformat(v["$dt"])
        if "$b" in v:
            return bytes.fromhex(v["$b"])
    return v


def dump_tables(outdir: Path) -> dict:
    """يكتب كل جدول إلى tables/<name>.jsonl.gz ويرجع {الجدول: عدد الصفوف}."""
    counts = {}
    (outdir / "tables").mkdir(parents=True, exist_ok=True)
    with engine.connect() as con:
        for t in Base.metadata.sorted_tables:
            n = 0
            with gzip.open(outdir / "tables" / f"{t.name}.jsonl.gz", "wt", encoding="utf-8", compresslevel=6) as g:
                for row in con.execution_options(stream_results=True).execute(select(t)):
                    g.write(json.dumps({k: _ser(v) for k, v in row._mapping.items()}, ensure_ascii=False) + "\n")
                    n += 1
                    if n % 400 == 0:
                        time.sleep(0.003)                           # يترك الـGIL لخدمة الطلبات
            counts[t.name] = n
    return counts


def load_tables(srcdir: Path, eng, counts: dict | None = None):
    """يحمّل tables/*.jsonl.gz في قاعدة هدف فارغة (تُنشأ الجداول إن لزم). يرجع {الجدول: الصفوف المحمّلة}."""
    Base.metadata.create_all(eng)
    got = {}
    with eng.begin() as con:
        for t in Base.metadata.sorted_tables:
            p = srcdir / "tables" / f"{t.name}.jsonl.gz"
            if not p.exists():
                continue
            cols = {c.name for c in t.columns}
            batch, n = [], 0
            with gzip.open(p, "rt", encoding="utf-8") as g:
                for line in g:
                    r = {k: _de(v) for k, v in json.loads(line).items() if k in cols}
                    batch.append(r)
                    n += 1
                    if len(batch) >= 1000:
                        con.execute(t.insert(), batch)
                        batch = []
                if batch:
                    con.execute(t.insert(), batch)
            got[t.name] = n
        if eng.dialect.name == "postgresql":                      # أعد ضبط المتسلسلات بعد إدخال معرّفات صريحة
            for t in Base.metadata.sorted_tables:
                pk = [c for c in t.primary_key.columns if c.type.python_type is int]
                if len(pk) == 1:
                    con.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','{pk[0].name}'), COALESCE((SELECT MAX({pk[0].name}) FROM {t.name}),1))"))
    return got


# ───────────────────────── الوجهات
def _s3_dests() -> list[dict]:
    if not C.BACKUP_S3:
        return []
    try:
        v = json.loads(C.BACKUP_S3)
        return v if isinstance(v, list) else [v]
    except Exception:                                                # noqa: BLE001
        return []


def _s3(d):
    import boto3                                                     # noqa: PLC0415
    from botocore.config import Config                               # noqa: PLC0415
    kw = {"s3": {"addressing_style": "path" if d.get("endpoint") else "auto"}, "signature_version": "s3v4", "retries": {"max_attempts": 3}}
    try:                                                             # botocore ≥1.36 يرسل رؤوس checksum ترفضها خدمات S3 المتوافقة (Supabase/R2)
        cfg = Config(request_checksum_calculation="when_required", response_checksum_validation="when_required", **kw)
    except TypeError:
        cfg = Config(**kw)
    return boto3.client("s3", endpoint_url=d.get("endpoint") or None, aws_access_key_id=d.get("key"),
                        aws_secret_access_key=d.get("secret"), region_name=d.get("region") or "auto", config=cfg)


def destinations() -> list[dict]:
    out = [{"name": "local", "type": "dir", "path": str(LOCAL_DIR)}]
    for i, p in enumerate(C.BACKUP_DIRS, 1):
        out.append({"name": f"dir{i}:{p}", "type": "dir", "path": p})
    for i, d in enumerate(_s3_dests(), 1):
        out.append({"name": d.get("name") or f"s3-{i}", "type": "s3", "cfg": d})
    return out


def _put(dest: dict, f: Path, name: str):
    if dest["type"] == "dir":
        Path(dest["path"]).mkdir(parents=True, exist_ok=True)
        tmp = Path(dest["path"]) / (name + ".part")
        shutil.copyfile(f, tmp)
        tmp.replace(Path(dest["path"]) / name)                       # نقل ذري: لا نسخة نصف مكتوبة
    else:
        cfg = dest["cfg"]
        _s3(cfg).upload_file(str(f), cfg["bucket"], (cfg.get("prefix", "tta/").rstrip("/") + "/" + name))


def _del(dest: dict, name: str):
    try:
        if dest["type"] == "dir":
            (Path(dest["path"]) / name).unlink(missing_ok=True)
        else:
            cfg = dest["cfg"]
            _s3(cfg).delete_object(Bucket=cfg["bucket"], Key=(cfg.get("prefix", "tta/").rstrip("/") + "/" + name))
    except Exception:                                                # noqa: BLE001
        pass


def fetch(name: str, dest_name: str | None = None) -> Path:
    """يجلب نسخة (بالاسم) من أول وجهة تحتويها إلى ملف مؤقت."""
    tmp = Path(tempfile.mkdtemp()) / name
    for d in destinations():
        if dest_name and d["name"] != dest_name:
            continue
        try:
            if d["type"] == "dir" and (Path(d["path"]) / name).exists():
                shutil.copyfile(Path(d["path"]) / name, tmp)
                return tmp
            if d["type"] == "s3":
                cfg = d["cfg"]
                _s3(cfg).download_file(cfg["bucket"], cfg.get("prefix", "tta/").rstrip("/") + "/" + name, str(tmp))
                return tmp
        except Exception:                                            # noqa: BLE001
            continue
    raise FileNotFoundError(name)


# ───────────────────────── التنفيذ
def _kind(manual) -> str:
    if manual in ("safety", "manual"):
        return manual
    if manual:
        return "manual"
    d = datetime.utcnow()
    return "monthly" if d.day == 1 else ("weekly" if d.weekday() == 6 else "daily")


def run_backup(manual=False) -> dict:
    """ينشئ نسخة كاملة ويرفعها لكل الوجهات ثم يتحقق منها ويدوّر القديم. آمن للاستدعاء من عدة خوادم (قفل موزّع)."""
    if not cache.lock("backup", 3 * 3600):
        return {"ok": False, "detail": "نسخة قيد التنفيذ في خادم آخر"}
    _state["running"] = True
    polite()
    with SessionLocal() as _d:
        inc_up = conf(_d)["bk_uploads"] == "1"
    work = Path(tempfile.mkdtemp(prefix="ttabak_"))
    log = BackupLog(kind=_kind(manual), at=now(), ok=0)
    try:
        counts = dump_tables(work)
        manifest = {"version": C.VERSION, "created": datetime.utcnow().isoformat(), "mode": C.MODE,
                    "db": engine.dialect.name, "tables": counts, "uploads": bool(inc_up)}
        (work / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        tar_path = work / "bundle.tar.gz"
        with tarfile.open(tar_path, "w:gz", compresslevel=6) as tf:
            tf.add(work / "manifest.json", "manifest.json")
            tf.add(work / "tables", "tables")
            if inc_up and C.UPLOAD_DIR.exists():
                tf.add(C.UPLOAD_DIR, "uploads")
        stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
        name = f"tta-{C.MODE}-{log.kind}-{stamp}.ttabak"
        out = work / name
        encrypt_file(tar_path, out)
        h = hashlib.sha256()
        with open(out, "rb") as f:
            for b in iter(lambda: f.read(CHUNK), b""):
                h.update(b)
        res = []
        for d in destinations():
            try:
                _put(d, out, name)
                res.append({"name": d["name"], "ok": True})
            except Exception as e:                                   # noqa: BLE001
                res.append({"name": d["name"], "ok": False, "error": str(e)[:160]})
        log.name, log.size, log.sha256, log.rows = name, out.stat().st_size, h.hexdigest(), sum(counts.values())
        log.dests = json.dumps(res, ensure_ascii=False)
        log.ok = 1 if any(r["ok"] for r in res) else 0
        log.verified = 1 if (log.ok and verify_file(out, counts)) else 0
        okc = sum(1 for r in res if r["ok"])
        log.detail = f"{okc}/{len(res)} وجهة" + ("" if log.verified else " — لم يتم التحقق")
    except Exception as e:                                           # noqa: BLE001
        log.ok, log.detail = 0, ("فشل: " + str(e))[:290]
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _state["running"] = False
        cache.unlock("backup")
    with SessionLocal() as db:
        db.add(log)
        db.commit()
        rotate(db)
        return {"ok": bool(log.ok), "name": log.name, "size": log.size, "verified": bool(log.verified), "detail": log.detail}


def verify_file(path: Path, expect: dict | None = None, passphrase: str | None = None) -> bool:
    """اختبار استعادة فعلي: فك التشفير ← استخراج ← تحميل في SQLite مؤقتة ← مقارنة الأعداد."""
    tmp = Path(tempfile.mkdtemp(prefix="ttaver_"))
    try:
        dec = tmp / "d.tar.gz"
        decrypt_file(path, dec, passphrase)
        with tarfile.open(dec, "r:gz") as tf:
            tf.extractall(tmp / "x", filter="data")
        man = json.loads((tmp / "x" / "manifest.json").read_text(encoding="utf-8"))
        eng = create_engine(f"sqlite:///{tmp / 'v.db'}")
        got = load_tables(tmp / "x", eng)
        eng.dispose()
        want = expect or man["tables"]
        return all(got.get(t, 0) == n for t, n in want.items())
    except Exception:                                                # noqa: BLE001
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rotate(db):
    """يحتفظ بآخر N من كل نوع (يومي/أسبوعي/شهري) ويحذف الباقي من كل الوجهات. اليدوية: آخر 5."""
    c = conf(db)
    keep = {"daily": int(float(c["bk_daily"])), "weekly": int(float(c["bk_weekly"])), "monthly": int(float(c["bk_monthly"])), "manual": 5, "safety": 3}
    dests = destinations()
    for kind, n in keep.items():
        rows = db.query(BackupLog).filter(BackupLog.kind == kind, BackupLog.ok == 1, BackupLog.name != "").order_by(BackupLog.id.desc()).all()
        for r in rows[n:]:
            for d in dests:
                _del(d, r.name)
            r.ok, r.detail = 0, "حُذفت بالتدوير"
    db.query(BackupLog).filter(BackupLog.id < (db.query(func.max(BackupLog.id)).scalar() or 0) - 400).delete(synchronize_session=False)
    db.commit()


# ───────────────────────── إعدادات تتحكم بها الإدارة العامة (تُخزَّن في settings وتتغلب على متغيرات البيئة)
SK = {"bk_enabled": "1" if C.BACKUP_ENABLED else "0", "bk_every": str(C.BACKUP_EVERY_HOURS), "bk_daily": str(C.BACKUP_KEEP_DAILY),
      "bk_weekly": str(C.BACKUP_KEEP_WEEKLY), "bk_monthly": str(C.BACKUP_KEEP_MONTHLY), "bk_uploads": "1" if C.BACKUP_INCLUDE_UPLOADS else "0",
      "bk_hour": "2"}                                             # bk_hour: ساعة UTC المفضّلة للتشغيل (-1 = أي وقت)


def conf(db) -> dict:
    from .database import Setting
    out = {}
    for k, d in SK.items():
        r = db.get(Setting, k)
        out[k] = r.value if r is not None else d
    return out


def _num(v, d, lo, hi):
    try:
        return min(hi, max(lo, float(v)))
    except (TypeError, ValueError):
        return d


def save_conf(db, data: dict):
    from .database import Setting
    lim = {"bk_every": (0.25, 720), "bk_daily": (1, 60), "bk_weekly": (0, 52), "bk_monthly": (0, 36), "bk_hour": (-1, 23)}
    for k in SK:
        if k not in data:
            continue
        v = data[k]
        if k in ("bk_enabled", "bk_uploads"):
            v = "1" if v in (1, True, "1", "true") else "0"
        else:
            v = str(_num(v, float(SK[k]), *lim[k]))
        r = db.get(Setting, k)
        if r:
            r.value = v
        else:
            db.add(Setting(key=k, value=v))
    db.commit()


def due() -> bool:
    if _state["running"]:
        return False
    if time.time() - _BOOT < 600:
        return False                                                  # لا نبدأ نسخة ثقيلة أثناء إقلاع الخادم
    with SessionLocal() as db:
        c = conf(db)
        if c["bk_enabled"] != "1":
            return False
        last = db.query(func.max(BackupLog.at)).filter(BackupLog.kind.in_(("daily", "weekly", "monthly"))).scalar()
    every = float(c["bk_every"]) * 3600
    hr = int(float(c["bk_hour"]))
    if last is not None and (now() - last).total_seconds() < every:
        return False
    if hr >= 0 and last is not None and datetime.utcnow().hour != hr and (now() - last).total_seconds() < every * 2:
        return False                                              # انتظر الساعة المفضلة (إلا إن تأخرت أكثر من ضعف الفترة)
    return True


def status(db) -> dict:
    rows = db.query(BackupLog).order_by(BackupLog.id.desc()).limit(30).all()
    last_ok = next((r for r in rows if r.ok), None)
    c = conf(db)
    return {"enabled": c["bk_enabled"] == "1", "running": _state["running"], "every_hours": float(c["bk_every"]), "conf": c,
            "destinations": [{"name": d["name"], "type": d["type"]} for d in destinations()],
            "encrypted_with": "BACKUP_PASSPHRASE" if C.BACKUP_PASSPHRASE else "APP_SECRET (غير مستحسن)",
            "last_ok": last_ok.at.isoformat() if last_ok else None,
            "last_verified": any(r.verified for r in rows),
            "items": [{"id": r.id, "at": r.at.isoformat(), "kind": r.kind, "name": r.name, "size": r.size, "rows": r.rows,
                       "ok": bool(r.ok), "verified": bool(r.verified), "detail": r.detail,
                       "dests": json.loads(r.dests or "[]")} for r in rows]}


def run_async(manual=True):
    threading.Thread(target=run_backup, args=(manual,), daemon=True, name="tta-backup").start()


# ───────────────────────── الاستعادة الكاملة من الواجهة (مدير النظام فقط)
KEEP_TABLES = {"backup_log", "schema_migrations", "webhook_events", "tenant_backups", "outbox"}      # سجلات تشغيلية لا تُستبدل بالاستعادة


def restore_full(name: str, restore_uploads: bool = True) -> dict:
    """يستعيد النظام كله من نسخة موجودة. الأمان:
      1) يفك التشفير ويتحقق من النسخة في قاعدة SQLite مؤقتة أولاً (إن فشل لا يُلمس شيء)،
      2) يأخذ «نسخة أمان» من الحالة الحالية قبل أي تغيير،
      3) يستبدل البيانات داخل معاملة واحدة: إن فشل أي إدخال تُلغى المعاملة كلها وتبقى البيانات كما كانت،
      4) لا يمسّ backup_log وschema_migrations."""
    if not cache.lock("backup", 3 * 3600):
        return {"ok": False, "detail": "نسخة/استعادة قيد التنفيذ"}
    cache.unlock("backup")                                           # نتحقق فقط؛ run_backup يأخذ القفل بنفسه
    src = fetch(name)
    tmp = Path(tempfile.mkdtemp(prefix="ttarest_"))
    try:
        if not verify_file(src):
            return {"ok": False, "detail": "فشل التحقق من النسخة (تالفة أو عبارة سر مختلفة) — لم يتغير شيء"}
        safety = run_backup("safety")
        if not safety.get("ok"):
            return {"ok": False, "detail": "تعذّر أخذ نسخة أمان قبل الاستعادة — أُلغيت العملية: " + str(safety.get("detail"))}
        dec = tmp / "d.tar.gz"
        decrypt_file(src, dec)
        with tarfile.open(dec, "r:gz") as tf:
            tf.extractall(tmp / "x", filter="data")
        man = json.loads((tmp / "x" / "manifest.json").read_text(encoding="utf-8"))
        if not cache.lock("backup", 3600):
            return {"ok": False, "detail": "نسخة قيد التنفيذ"}
        _state["running"] = True
        try:
            got = {}
            with engine.begin() as con:                              # معاملة واحدة
                tables = [t for t in Base.metadata.sorted_tables if t.name not in KEEP_TABLES]
                for t in reversed(tables):
                    con.execute(t.delete())
                for t in tables:
                    p = tmp / "x" / "tables" / f"{t.name}.jsonl.gz"
                    if not p.exists():
                        continue
                    cols = {c.name for c in t.columns}
                    batch, n = [], 0
                    with gzip.open(p, "rt", encoding="utf-8") as g:
                        for line in g:
                            batch.append({k: _de(v) for k, v in json.loads(line).items() if k in cols})
                            n += 1
                            if len(batch) >= 1000:
                                con.execute(t.insert(), batch)
                                batch = []
                    if batch:
                        con.execute(t.insert(), batch)
                    got[t.name] = n
                if engine.dialect.name == "postgresql":
                    for t in tables:
                        pk = [c for c in t.primary_key.columns if c.type.python_type is int]
                        if len(pk) == 1:
                            con.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','{pk[0].name}'), COALESCE((SELECT MAX({pk[0].name}) FROM {t.name}),1))"))
                known = {t.name for t in tables}
                bad = {t: (n, got.get(t, 0)) for t, n in man["tables"].items() if t in known and got.get(t, 0) != n}
                if bad:
                    raise RuntimeError("عدم تطابق الأعداد: " + str(list(bad.items())[:3]))
            up = False
            if restore_uploads and (tmp / "x" / "uploads").exists():
                shutil.copytree(tmp / "x" / "uploads", C.UPLOAD_DIR, dirs_exist_ok=True)
                up = True
        finally:
            _state["running"] = False
            cache.unlock("backup")
        return {"ok": True, "rows": sum(got.values()), "uploads": up, "safety": safety.get("name"), "detail": "تمت الاستعادة"}
    except Exception as e:                                           # noqa: BLE001
        return {"ok": False, "detail": ("فشلت الاستعادة وبقيت البيانات كما كانت: " + str(e))[:300]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(src.parent, ignore_errors=True)


# ───────────────────────── الاستعادة القسرية (خلفية + تقدّم) — v10.8.1
# تقبل نسخة بالاسم من أي وجهة أو ملفاً مرفوعاً بأي اسم/صيغة، وتتسامح مع اختلاف المخطط:
# معاملة واحدة بنقاط حفظ (SAVEPOINT) لكل جدول/صف، فصف تالف يُتخطّى ويُبلَّغ عنه ولا يوقف البقية،
# وأي فشل جسيم (انقطاع الاتصال مثلاً) يُلغي المعاملة كلها فتبقى البيانات كما كانت.
import secrets as _secrets
from . import restore_rules as RR

_job: dict = {"state": "idle"}
_job_lock = threading.Lock()
UPLOAD_TMP = C.BASE / "data" / "restore_tmp"


def _kind_of(col) -> str:
    try:
        pt = col.type.python_type
    except Exception:                                                # noqa: BLE001
        return "other"
    if pt is bool:
        return "bool"
    if pt is int:
        return "int"
    if pt is float or pt.__name__ == "Decimal":
        return "float"
    if pt is str:
        return "str"
    if pt is datetime:
        return "dt"
    if pt in (bytes, bytearray):
        return "bytes"
    return "other"


def _cols_of(t) -> dict:
    return {c.name: (_kind_of(c), bool(c.nullable), c.default is not None or c.server_default is not None, bool(c.primary_key)) for c in t.columns}


def job_public(token: str | None = None) -> dict:
    """حالة المهمة للواجهة (أسماء جداول وأعداد فقط؛ لا بيانات مستخدمين). تتطلب رمز المهمة."""
    j = dict(_job)
    if j.get("state") == "idle" or not token or not _secrets.compare_digest(str(j.get("token", "")), str(token)):
        return {"state": "none"}
    j.pop("token", None)
    j["log"] = list(j.get("log", []))[-60:]
    return j


def _say(msg: str):
    _job.setdefault("log", []).append(time.strftime("%H:%M:%S ") + msg)
    _job["msg"] = msg


def restore_force_start(*, name: str | None = None, upload: Path | None = None, passphrase: str | None = None,
                        uploads: bool = True, skip_safety: bool = False, wipe: bool = True) -> dict:
    """يبدأ الاستعادة في خيط خلفي ويرجع فوراً {ok, token}. المتابعة عبر job_public(token)."""
    with _job_lock:
        if _job.get("state") == "running":
            return {"ok": False, "detail": "استعادة أخرى قيد التنفيذ"}
        if not (name or upload):
            return {"ok": False, "detail": "اختر نسخة أو ارفع ملفاً"}
        tok = _secrets.token_hex(16)
        _job.clear()
        _job.update({"state": "running", "token": tok, "started": time.time(), "log": [], "tables": {}, "msg": "بدأت", "progress": 0})
    threading.Thread(target=_restore_force_run, args=(name, upload, passphrase, uploads, skip_safety, wipe), daemon=True, name="tta-restore").start()
    return {"ok": True, "token": tok}


def _find_remote(name: str) -> Path:
    """يجلب النسخة بالاسم؛ وإن لم يُطابَق تماماً يجرّب مطابقة غير حساسة لحالة الأحرف/جزء من الاسم في الوجهات."""
    try:
        return fetch(name)
    except FileNotFoundError:
        pass
    want = name.lower().strip()
    for d in destinations():
        try:
            names = []
            if d["type"] == "dir" and Path(d["path"]).exists():
                names = [p.name for p in Path(d["path"]).iterdir() if p.is_file()]
            elif d["type"] == "s3":
                cfg = d["cfg"]
                pre = cfg.get("prefix", "tta/").rstrip("/") + "/"
                r = _s3(cfg).list_objects_v2(Bucket=cfg["bucket"], Prefix=pre)
                names = [o["Key"][len(pre):] for o in r.get("Contents", []) if o["Key"][len(pre):]]
            for n in names:
                if n.lower() == want or want in n.lower():
                    return fetch(n, d["name"])
        except Exception:                                            # noqa: BLE001
            continue
    raise FileNotFoundError(name)


def _restore_force_run(name, upload, passphrase, restore_uploads, skip_safety, wipe):
    tmp = Path(tempfile.mkdtemp(prefix="ttaforce_"))
    srcdir = None
    try:
        if not cache.lock("backup", 3 * 3600):
            raise RuntimeError("نسخة/استعادة أخرى قيد التنفيذ")
        _state["running"] = True
        try:
            if upload:
                src = Path(upload)
                _say("استُلم الملف المرفوع (%d KB)" % (src.stat().st_size // 1024))
            else:
                _say("جلب النسخة من الوجهات…")
                src = _find_remote(name)
                srcdir = src.parent
                _say("جُلبت النسخة (%d KB)" % (src.stat().st_size // 1024))
            _job["progress"] = 8
            info = RR.extract_any(src, tmp / "w", decrypt_file, RR.passphrases(passphrase, C.BACKUP_PASSPHRASE, C.APP_SECRET))
            tabs = info["tables"]
            _say("الصيغة: %s — %d جدولاً %s" % (info["format"], len(tabs), info["note"]))
            _job["progress"] = 20
            if not skip_safety:
                try:
                    _say("أخذ نسخة أمان من الحالة الحالية…")
                    s = run_backup("safety")
                    _say("نسخة الأمان: " + ("نجحت " + str(s.get("name")) if s.get("ok") else "فشلت (تُجوهلت في الوضع القسري): " + str(s.get("detail"))[:120]))
                except Exception as e:                               # noqa: BLE001
                    _say("نسخة الأمان فشلت (تُجوهلت): " + str(e)[:120])
            else:
                _say("تم تخطّي نسخة الأمان بطلبك")
            _job["progress"] = 30
            Base.metadata.create_all(engine)
            targets = [t for t in Base.metadata.sorted_tables if t.name not in KEEP_TABLES]
            unknown = sorted(set(tabs) - {t.name for t in Base.metadata.sorted_tables})
            if unknown:
                _say("جداول في النسخة غير موجودة في النظام الحالي (تُجوهلت): " + "، ".join(unknown[:8]))
            total_rows = skipped_rows = 0
            with engine.connect() as con:
                tx = con.begin()
                try:
                    if engine.dialect.name == "postgresql":
                        sp = None
                        try:
                            sp = con.begin_nested()
                            con.execute(text("SET LOCAL session_replication_role = replica"))
                            sp.commit()
                            _say("عُطّلت قيود المفاتيح الأجنبية مؤقتاً")
                        except Exception:                            # noqa: BLE001
                            if sp is not None:
                                sp.rollback()
                            _say("تعذّر تعطيل قيود المفاتيح الأجنبية (الصلاحيات)؛ سيُتخطّى ما يخالفها")
                    if wipe:
                        for t in reversed(targets):
                            if t.name not in tabs:
                                continue                             # لا نمسح جدولاً ليس في النسخة
                            sp = con.begin_nested()
                            try:
                                con.execute(t.delete())
                                sp.commit()
                            except Exception as e:                   # noqa: BLE001
                                sp.rollback()
                                _say("تعذّر تفريغ %s: %s" % (t.name, str(e)[:100]))
                    done = 0
                    todo = [t for t in targets if t.name in tabs]
                    for t in todo:
                        cols = _cols_of(t)
                        ok_n = sk_n = fx_n = 0
                        errs = []
                        batch = []

                        def flush_rows(rows):
                            nonlocal ok_n, sk_n, errs
                            if not rows:
                                return
                            sp = con.begin_nested()
                            try:
                                con.execute(t.insert(), rows)
                                sp.commit()
                                ok_n += len(rows)
                                return
                            except Exception:                        # noqa: BLE001
                                sp.rollback()
                            for r in rows:                           # الدفعة فشلت: صفاً صفاً
                                sp2 = con.begin_nested()
                                try:
                                    con.execute(t.insert(), [r])
                                    sp2.commit()
                                    ok_n += 1
                                except Exception as e:               # noqa: BLE001
                                    sp2.rollback()
                                    sk_n += 1
                                    if len(errs) < RR.MAX_ERRS_PER_TABLE:
                                        errs.append(str(e).splitlines()[0][:140])
                        for raw in RR.read_rows(tabs[t.name]):
                            if isinstance(raw, Exception):
                                sk_n += 1
                                if len(errs) < RR.MAX_ERRS_PER_TABLE:
                                    errs.append("سطر غير مقروء")
                                continue
                            row, ch = RR.fix_row(raw, cols)
                            if ch:
                                fx_n += 1
                            if batch and set(batch[0]) != set(row):      # executemany يتطلب مفاتيح موحّدة
                                flush_rows(batch)
                                batch = []
                            batch.append(row)
                            if len(batch) >= 500:
                                flush_rows(batch)
                                batch = []
                        flush_rows(batch)
                        total_rows += ok_n
                        skipped_rows += sk_n
                        _job["tables"][t.name] = {"ok": ok_n, "skipped": sk_n, "fixed": fx_n, "errors": errs}
                        done += 1
                        _job["progress"] = 30 + int(60 * done / max(1, len(todo)))
                        _say("%s: %d صف%s" % (t.name, ok_n, (" — تخطّي %d" % sk_n) if sk_n else ""))
                    if engine.dialect.name == "postgresql":
                        for t in todo:
                            pk = [c for c in t.primary_key.columns if _kind_of(c) == "int"]
                            if len(pk) == 1:
                                sp = con.begin_nested()
                                try:
                                    con.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','{pk[0].name}'), COALESCE((SELECT MAX({pk[0].name}) FROM {t.name}),1))"))
                                    sp.commit()
                                except Exception:                    # noqa: BLE001
                                    sp.rollback()
                    if total_rows == 0:
                        raise RuntimeError("لم يُدخَل أي صف — أُلغيت العملية وبقيت البيانات كما كانت")
                    tx.commit()
                except Exception:
                    tx.rollback()
                    raise
            up = False
            if restore_uploads and info.get("uploads"):
                try:
                    shutil.copytree(info["uploads"], C.UPLOAD_DIR, dirs_exist_ok=True)
                    up = True
                    _say("استُعيدت الملفات المرفوعة")
                except Exception as e:                               # noqa: BLE001
                    _say("تعذّرت استعادة الملفات المرفوعة: " + str(e)[:100])
        finally:
            _state["running"] = False
            cache.unlock("backup")
        _job.update({"state": "done", "progress": 100, "rows": total_rows, "skipped": skipped_rows, "uploads": up,
                     "msg": "اكتملت الاستعادة: %d صفاً%s" % (total_rows, (" وتُخطّي %d" % skipped_rows) if skipped_rows else "")})
        _say(_job["msg"])
    except Exception as e:                                           # noqa: BLE001
        _job.update({"state": "failed", "msg": ("فشلت الاستعادة وبقيت البيانات كما كانت: " + str(e))[:400]})
        _say(_job["msg"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if srcdir:
            shutil.rmtree(srcdir, ignore_errors=True)
        if upload:
            try:
                Path(upload).unlink()
            except OSError:
                pass
        _job["ended"] = time.time()
