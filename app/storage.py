"""تخزين الملفات المرفوعة (صور المؤسسات، شعاراتها وخلفياتها، وثائق المتقدمين، مواد المعيدين …) بمزوّدين خارجيين تلقائيين.

لماذا: قرص استضافة مثل Render يُمسح عند كل إعادة بناء/نشر؛ فالملفات يجب أن تعيش خارجه.

المزوّدون بترتيب الأولوية (يُفعَّل كل منهم تلقائياً بمجرد وجود بياناته في متغيرات الاستضافة):
 1) Supabase Storage  ← الأول:  SUPABASE_URL + SUPABASE_SERVICE_KEY  (+ SUPABASE_BUCKET اختياري، الافتراضي tta-uploads)
 2) تخزين متوافق مع S3 (Cloudflare R2 · Backblaze B2 · AWS S3 · Wasabi · DigitalOcean Spaces · MinIO):
    S3_BUCKET + S3_KEY + S3_SECRET (+ S3_ENDPOINT, S3_REGION, S3_PREFIX) أو الصيغة القديمة UPLOADS_S3 (JSON)
 3) قرص الخادم المحلي ← الملاذ الأخير فقط (يُحذَّر منه في لوحة المعيد لأنه يضيع عند إعادة البناء)

الاختيار تلقائي: يُختبر كل مزوّد مضبوط باختبار فعلي (كتابة ← قراءة ← حذف). المزوّد النشط = أول من ينجح. إن فشل أثناء التشغيل
يُحوَّل الحفظ فوراً إلى التالي، والقراءة تبحث في كل المزوّدين فلا يضيع ملف. الملفات الموجودة على القرص المحلي تُرحَّل تلقائياً
إلى المزوّد النشط في الخلفية (دون حذف المحلي).
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config as C

log = logging.getLogger("tta.storage")
ENV = __import__("os").environ
RETEST_SEC = 300                      # إعادة اختبار المزوّدين الفاشلين كل 5 دقائق


def _clean(name: str) -> str:
    return Path(name).name


# ─────────────────────────── المزوّدون
class Local:
    name, label, external = "local", "قرص الخادم المحلي (مؤقت)", False

    def configured(self):
        return True

    def save(self, name, data):
        (C.UPLOAD_DIR / _clean(name)).write_bytes(data)

    def read(self, name):
        p = C.UPLOAD_DIR / _clean(name)
        return p.read_bytes() if p.exists() else None

    def exists(self, name):
        return (C.UPLOAD_DIR / _clean(name)).exists()

    def delete(self, name):
        (C.UPLOAD_DIR / _clean(name)).unlink(missing_ok=True)

    def signed_url(self, name, filename, ttl=300):
        return None


class Supabase:
    name, label, external = "supabase", "Supabase Storage", True

    def __init__(self):
        self.url = (ENV.get("SUPABASE_URL") or "").strip().rstrip("/")
        self.key = (ENV.get("SUPABASE_SERVICE_KEY") or ENV.get("SUPABASE_SECRET_KEY") or "").strip()
        self.bucket = (ENV.get("SUPABASE_BUCKET") or "tta-uploads").strip()
        self._ready = False

    def configured(self):
        return bool(self.url.startswith("https://") and self.key)

    def _req(self, method, path, data=None, headers=None, timeout=30, ok404=False):
        h = {"Authorization": "Bearer " + self.key, "apikey": self.key, **(headers or {})}
        req = urllib.request.Request(self.url + "/storage/v1" + path, data, h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if ok404 and e.code in (400, 404):
                return 404, b""
            raise RuntimeError(f"Supabase {e.code}: {e.read()[:200].decode('utf-8', 'ignore')}") from e

    def _ensure(self):
        """ينشئ الحاوية الخاصة تلقائياً إن لم توجد. أي رد (موجودة مسبقاً، صلاحيات …) يُتجاهَل: نجاح الرفع بعدها هو الحَكَم في الاختبار."""
        if self._ready:
            return
        try:
            self._req("POST", "/bucket", json.dumps({"id": self.bucket, "name": self.bucket, "public": False}).encode(),
                      {"Content-Type": "application/json"})
        except RuntimeError:
            pass
        self._ready = True

    def _p(self, name):
        return f"{urllib.parse.quote(self.bucket)}/uploads/{urllib.parse.quote(_clean(name))}"

    def save(self, name, data):
        self._ensure()
        self._req("POST", "/object/" + self._p(name), data, {"Content-Type": "application/octet-stream", "x-upsert": "true"}, timeout=60)

    def read(self, name):
        st, body = self._req("GET", "/object/authenticated/" + self._p(name), ok404=True, timeout=120)
        return body if st == 200 else None

    def exists(self, name):
        st, _ = self._req("GET", "/object/authenticated/" + self._p(name), headers={"Range": "bytes=0-0"}, ok404=True)
        return st in (200, 206)

    def delete(self, name):
        self._req("DELETE", "/object/" + self._p(name), ok404=True)

    def signed_url(self, name, filename, ttl=300):
        _, body = self._req("POST", "/object/sign/" + self._p(name), json.dumps({"expiresIn": ttl}).encode(), {"Content-Type": "application/json"})
        u = json.loads(body)["signedURL"]
        u = u if u.startswith("http") else self.url + "/storage/v1" + (u if u.startswith("/") else "/" + u)
        return u + "&download=" + urllib.parse.quote(filename or name)


class S3:
    name, label, external = "s3", "تخزين S3 (R2 / B2 / AWS / Wasabi / Spaces)", True

    def __init__(self):
        c = {}
        try:
            c = json.loads(C.UPLOADS_S3) if C.UPLOADS_S3 else {}
        except Exception:                                 # noqa: BLE001
            c = {}
        self.c = {"bucket": ENV.get("S3_BUCKET") or c.get("bucket", ""), "key": ENV.get("S3_KEY") or c.get("key", ""),
                  "secret": ENV.get("S3_SECRET") or c.get("secret", ""), "endpoint": ENV.get("S3_ENDPOINT") or c.get("endpoint", ""),
                  "region": ENV.get("S3_REGION") or c.get("region", "") or "auto", "prefix": ENV.get("S3_PREFIX") or c.get("prefix", "uploads/")}
        self._cl = None

    def configured(self):
        return bool(self.c["bucket"] and self.c["key"] and self.c["secret"])

    def _client(self):
        if self._cl is None:
            import boto3                                  # noqa: PLC0415
            from botocore.config import Config            # noqa: PLC0415
            kw = {"connect_timeout": 6, "read_timeout": 40, "retries": {"max_attempts": 2}, "signature_version": "s3v4",
                  "s3": {"addressing_style": "path" if self.c["endpoint"] else "auto"}}
            try:                                          # botocore ≥1.36: رؤوس checksum ترفضها بعض خدمات S3 المتوافقة
                cfg = Config(request_checksum_calculation="when_required", response_checksum_validation="when_required", **kw)
            except TypeError:
                cfg = Config(**kw)
            self._cl = boto3.client("s3", endpoint_url=self.c["endpoint"] or None, aws_access_key_id=self.c["key"],
                                    aws_secret_access_key=self.c["secret"], region_name=self.c["region"], config=cfg)
        return self._cl

    def _k(self, name):
        return self.c["prefix"].rstrip("/") + "/" + _clean(name)

    def save(self, name, data):
        self._client().put_object(Bucket=self.c["bucket"], Key=self._k(name), Body=data)

    def read(self, name):
        try:
            return self._client().get_object(Bucket=self.c["bucket"], Key=self._k(name))["Body"].read()
        except Exception as e:                            # noqa: BLE001
            if "NoSuchKey" in str(e) or "404" in str(e):
                return None
            raise

    def exists(self, name):
        try:
            self._client().head_object(Bucket=self.c["bucket"], Key=self._k(name))
            return True
        except Exception as e:                            # noqa: BLE001
            if "404" in str(e) or "NoSuchKey" in str(e) or "Not Found" in str(e):
                return False
            raise

    def delete(self, name):
        self._client().delete_object(Bucket=self.c["bucket"], Key=self._k(name))

    def signed_url(self, name, filename, ttl=300):
        return self._client().generate_presigned_url("get_object", ExpiresIn=ttl, Params={
            "Bucket": self.c["bucket"], "Key": self._k(name),
            "ResponseContentDisposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(filename or name)})


# ─────────────────────────── الاختيار التلقائي
_LOCAL = Local()
_ALL = [Supabase(), S3(), _LOCAL]                         # الترتيب = الأولوية
_st: dict = {}                                            # name → {"ok": bool, "err": str, "at": float}
_lock = threading.Lock()
_loc: dict = {}                                           # name الملف → اسم المزوّد الذي يحويه (كاش صغير)


def _test(p) -> tuple[bool, str]:
    """اختبار فعلي: كتابة ← قراءة ← حذف لملف صغير."""
    if not p.external:
        try:
            C.UPLOAD_DIR.mkdir(exist_ok=True)
            n = f"_ping-{secrets.token_hex(4)}"
            p.save(n, b"ok")
            ok = p.read(n) == b"ok"
            p.delete(n)
            return ok, "" if ok else "فشل القراءة"
        except Exception as e:                            # noqa: BLE001
            return False, str(e)[:160]
    try:
        n = f"_ping-{secrets.token_hex(6)}"
        p.save(n, b"ok")
        got = p.read(n)
        p.delete(n)
        return (got == b"ok"), "" if got == b"ok" else "كُتب الملف لكن القراءة لم تطابق"
    except Exception as e:                                # noqa: BLE001
        return False, str(e)[:200]


def refresh(force: bool = False) -> dict:
    """يختبر المزوّدين المضبوطين (الفاشلين يُعاد اختبارهم كل 5 دقائق فقط)."""
    now = time.time()
    with _lock:
        for p in _ALL:
            if not p.configured():
                _st.pop(p.name, None)
                continue
            s = _st.get(p.name)
            if s and not force and (s["ok"] or now - s["at"] < RETEST_SEC):
                continue
            ok, err = _test(p)
            _st[p.name] = {"ok": ok, "err": err, "at": now}
            if not ok:
                log.warning("مزوّد التخزين %s فشل اختباره: %s", p.name, err)
    return _st


def _order() -> list:
    """المزوّدون الصالحون بترتيب الأولوية (الخارجيون أولاً، والمحلي أخيراً دائماً)."""
    refresh()
    ext = [p for p in _ALL if p.external and p.configured() and _st.get(p.name, {}).get("ok")]
    return ext + [_LOCAL]


def active():
    return _order()[0]


def enabled() -> bool:
    """هل يوجد مزوّد خارجي فعّال؟"""
    return active().external


def _fail(p, e):
    with _lock:
        _st[p.name] = {"ok": False, "err": str(e)[:200], "at": time.time()}
    log.error("فشل مزوّد التخزين %s أثناء التشغيل: %s", p.name, e)


# ─────────────────────────── الواجهة (نفس الدوال القديمة)
def save(name: str, data: bytes):
    last = None
    for p in _order():
        try:
            p.save(name, data)
            _loc[_clean(name)] = p.name
            return
        except Exception as e:                            # noqa: BLE001
            last = e
            if p.external:
                _fail(p, e)                               # يُحوَّل الحفظ تلقائياً للمزوّد التالي
    raise RuntimeError("تعذّر حفظ الملف في أي مزوّد تخزين: " + str(last))


def _find(name: str):
    """المزوّد الذي يحوي الملف (يبحث في كل المزوّدين المضبوطين، لا الفعّال فقط)."""
    n = _clean(name)
    hint = _loc.get(n)
    cands = [p for p in _ALL if p.configured() and not (p.external and _st.get(p.name, {}).get("ok") is False and time.time() - _st[p.name]["at"] < RETEST_SEC)]
    cands.sort(key=lambda p: 0 if p.name == hint else 1)
    for p in cands:
        try:
            if p.exists(n):
                _loc[n] = p.name
                return p
        except Exception as e:                            # noqa: BLE001
            if p.external:
                _fail(p, e)
    return None


def exists(name: str) -> bool:
    return _find(name) is not None


def read(name: str) -> bytes | None:
    """يقرأ الملف من أي مزوّد يحويه. None إن لم يوجد."""
    p = _find(name)
    if not p:
        return None
    try:
        return p.read(name)
    except Exception as e:                                # noqa: BLE001
        if p.external:
            _fail(p, e)
        return None


def delete(name: str):
    for p in _ALL:
        if p.configured():
            try:
                p.delete(name)
            except Exception:                             # noqa: BLE001
                pass
    _loc.pop(_clean(name), None)


def signed_url(name: str, filename: str, ttl: int = 300) -> str | None:
    """رابط تنزيل موقّع مؤقت من المزوّد الذي يحوي الملف؛ None إن كان محلياً."""
    p = _find(name)
    if not p or not p.external:
        return None
    try:
        return p.signed_url(name, filename, ttl)
    except Exception as e:                                # noqa: BLE001
        _fail(p, e)
        return None


def response(name: str, filename: str, mime: str = "application/octet-stream", inline: bool = False):
    """استجابة تنزيل جاهزة: تحويل لرابط موقّع إن أمكن وإلا بثّ الملف عبر الخادم. 404 إن لم يوجد.
    inline=True للعرض داخل الصفحة (صور/صوت): يُبثّ عبر الخادم دائماً لأن الرابط الموقّع يفرض التنزيل."""
    from fastapi import HTTPException
    from fastapi.responses import RedirectResponse, Response
    url = None if inline else signed_url(name, filename)
    if url:
        return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
    data = read(name)
    if data is None:
        raise HTTPException(404, "الملف غير موجود في التخزين (قد يكون رُفع قبل ضبط التخزين الخارجي وحُذف عند إعادة بناء الاستضافة)")
    return Response(data, media_type=mime, headers={
        "Content-Disposition": ("inline" if inline else "attachment") + "; filename*=UTF-8''" + urllib.parse.quote(filename or name),
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


# ─────────────────────────── ترحيل الملفات المحلية + الحالة + الإقلاع
_mig = {"done": 0, "failed": 0, "running": False, "total": 0}


def migrate_local():
    """يرفع ما على القرص المحلي إلى المزوّد الخارجي النشط (دون حذف المحلي). يُستدعى في الخلفية."""
    a = active()
    if not a.external or _mig["running"]:
        return
    _mig.update(running=True, done=0, failed=0, total=0)
    try:
        files = [f for f in C.UPLOAD_DIR.iterdir() if f.is_file() and not f.name.startswith("_ping-")]
        _mig["total"] = len(files)
        for f in files:
            try:
                if not a.exists(f.name):
                    a.save(f.name, f.read_bytes())
                _mig["done"] += 1
            except Exception as e:                        # noqa: BLE001
                _mig["failed"] += 1
                log.warning("تعذّر ترحيل %s: %s", f.name, e)
                if _mig["failed"] >= 5:
                    break
    finally:
        _mig["running"] = False


def boot():
    """عند إقلاع الخادم: اختبار المزوّدين وترحيل المحلي إلى الخارجي، في خيط خلفي كي لا يتأخر الإقلاع."""
    def run():
        try:
            refresh(force=True)
            a = active()
            print(f"[تخزين] المزوّد النشط: {a.label}" + ("" if a.external else " — تحذير: ملفاتك ستضيع عند إعادة بناء الاستضافة، فعّل Supabase (docs/STORAGE.md)"))
            migrate_local()
        except Exception as e:                            # noqa: BLE001
            print("[تخزين] خطأ في الإقلاع:", str(e)[:150])
    threading.Thread(target=run, daemon=True, name="storage-boot").start()


def status(retest: bool = False) -> dict:
    refresh(force=retest)
    a = active()
    rows = []
    for p in _ALL:
        s = _st.get(p.name)
        rows.append({"id": p.name, "label": p.label, "configured": p.configured(), "external": p.external,
                     "ok": (s["ok"] if s else None), "error": (s["err"] if s else ""), "active": p.name == a.name})
    try:
        local_n = sum(1 for f in C.UPLOAD_DIR.iterdir() if f.is_file())
    except Exception:                                     # noqa: BLE001
        local_n = 0
    return {"active": a.name, "active_label": a.label, "persistent": a.external, "providers": rows, "local_files": local_n, "migration": dict(_mig)}


# توافق مع الشيفرة القديمة التي كانت تقرأ S3 مباشرة
def cfg():
    return _ALL[1].c
