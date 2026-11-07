"""تخزين الملفات المرفوعة: مجلد محلي (افتراضي) أو تخزين كائنات متوافق مع S3 (R2/B2/Wasabi/AWS) عند ضبط UPLOADS_S3.
مع S3: الملفات تُخزَّن بمفاتيح خاصة (غير علنية) والتنزيل عبر رابط موقّع مؤقت (5 دقائق) فلا يمر الملف عبر الخادم،
وهو ما يسمح بتشغيل عدة خوادم دون قرص مشترك ويحمي من ضياع الملفات عند إعادة التشغيل."""
import json
from pathlib import Path
from . import config as C

_cfg = None
_cl = None


def cfg():
    global _cfg
    if _cfg is None:
        try:
            _cfg = json.loads(C.UPLOADS_S3) if C.UPLOADS_S3 else {}
        except Exception:                                  # noqa: BLE001
            _cfg = {}
    return _cfg


def enabled() -> bool:
    c = cfg()
    return bool(c.get("bucket") and c.get("key") and c.get("secret"))


def _client():
    global _cl
    if _cl is None:
        import boto3                                       # noqa: PLC0415
        c = cfg()
        _cl = boto3.client("s3", endpoint_url=c.get("endpoint") or None, aws_access_key_id=c["key"],
                           aws_secret_access_key=c["secret"], region_name=c.get("region") or "auto")
    return _cl


def _k(name: str) -> str:
    return cfg().get("prefix", "uploads/").rstrip("/") + "/" + Path(name).name


def save(name: str, data: bytes):
    if enabled():
        _client().put_object(Bucket=cfg()["bucket"], Key=_k(name), Body=data)
    else:
        (C.UPLOAD_DIR / name).write_bytes(data)


def delete(name: str):
    try:
        if enabled():
            _client().delete_object(Bucket=cfg()["bucket"], Key=_k(name))
        else:
            (C.UPLOAD_DIR / Path(name).name).unlink(missing_ok=True)
    except Exception:                                      # noqa: BLE001
        pass


def exists(name: str) -> bool:
    if enabled():
        try:
            _client().head_object(Bucket=cfg()["bucket"], Key=_k(name))
            return True
        except Exception:                                  # noqa: BLE001
            return False
    return (C.UPLOAD_DIR / Path(name).name).exists()


def signed_url(name: str, filename: str, ttl: int = 300) -> str | None:
    """رابط تنزيل موقّع مؤقت (S3 فقط)؛ None إن كان التخزين محلياً."""
    if not enabled():
        return None
    from urllib.parse import quote
    return _client().generate_presigned_url("get_object", ExpiresIn=ttl, Params={
        "Bucket": cfg()["bucket"], "Key": _k(name),
        "ResponseContentDisposition": "attachment; filename*=UTF-8''" + quote(filename or name)})


def read(name: str) -> bytes | None:
    """يقرأ ملفاً مخزَّناً (محلي أو S3). None إن لم يوجد."""
    name = Path(name).name
    try:
        if enabled():
            return _client().get_object(Bucket=cfg()["bucket"], Key=_k(name))["Body"].read()
        p = C.UPLOAD_DIR / name
        return p.read_bytes() if p.exists() else None
    except Exception:                                                # noqa: BLE001
        return None
