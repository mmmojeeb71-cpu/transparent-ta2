"""زر «تنزيل التطبيق»: وضع الصيانة (افتراضي) مع تسجيل بريد المهتم، وإشعارهم عند الجاهزية.
الحالة والرابط إعدادان عامّان يضبطهما مدير المنصة فقط. التسجيل عام (بلا دخول) بردّ موحّد لا يكشف إن كان البريد مسجّلاً."""
import csv
import io
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import site
from ..mirror_rules import parse_mirrors
from ..accounts_rules import norm_email, valid_email
from ..core import client, enqueue, get_db, log, mail_html, rate, set_setting, setting, super_only
from ..database import AppWaitlist

router = APIRouter()
S = Depends(super_only)


def _url_ok(u: str) -> bool:
    return bool(re.fullmatch(r"https?://[^\s<>\"']{4,500}", u or ""))


def _info(db):
    mode = setting(db, "app_mode", None)
    url = setting(db, "app_url", None)
    ready = mode == "ready"
    return {"ready": ready, "url": (url if _url_ok(url) else "/app") if ready else ""}      # بلا رابط مخصّص: صفحة /app الموجودة


@router.get("/api/app/status")
def app_status(db: Session = Depends(get_db)):
    return _info(db)


_CORS = {"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"}      # بيانات عامة بلا أسرار: تقرؤها التطبيقات/العامل من أي خادم


@router.get("/api/app/health")
def app_health():
    """فحص سريع تستخدمه التطبيقات لاختيار أول خادم يعمل. لا يمسّ قاعدة البيانات."""
    from ..config import VERSION
    return JSONResponse({"ok": True, "v": VERSION}, headers=_CORS)


@router.get("/api/app/mirrors")
def app_mirrors(db: Session = Depends(get_db)):
    """قائمة عناوين الخوادم المرتبطة بنفس قاعدة البيانات (الأول الأصلي ثم الاحتياطية). تحدّثها التطبيقات عند كل تشغيل."""
    lst, _ = parse_mirrors(setting(db, "app_mirrors", None))
    return JSONResponse({"mirrors": lst}, headers=_CORS)


class WaitIn(BaseModel):
    email: str


@router.post("/api/app/notify")
def app_notify(b: WaitIn, request: Request, db: Session = Depends(get_db)):
    rate(f"appwl:{client(request)}", 6, 3600, "محاولات كثيرة، حاول لاحقاً")
    e = norm_email(b.email)
    if not valid_email(e):
        raise HTTPException(422, "البريد الإلكتروني غير صالح")
    if not db.query(AppWaitlist.id).filter(AppWaitlist.email == e).first():
        db.add(AppWaitlist(email=e))
        db.commit()
        log(db, "app_waitlist", "info", None, target="", detail="تسجيل بريد لإشعار التطبيق", request=request, owner=None)
    return {"ok": True}                                                 # ردّ موحّد


class AppSet(BaseModel):
    mode: str
    url: str = ""


@router.get("/api/super/app")
def app_admin(db: Session = Depends(get_db), me=S):
    rows = db.query(AppWaitlist).order_by(AppWaitlist.id.desc()).limit(500).all()
    return {"mode": setting(db, "app_mode", None), "url": setting(db, "app_url", None), "mirrors": setting(db, "app_mirrors", None), "total": db.query(AppWaitlist).count(),
            "pending": db.query(AppWaitlist).filter(AppWaitlist.notified_at.is_(None)).count(),
            "items": [{"id": r.id, "email": r.email, "at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "", "notified": bool(r.notified_at)} for r in rows]}


@router.put("/api/super/app")
def app_set(b: AppSet, request: Request, db: Session = Depends(get_db), me=S):
    if b.mode not in ("maintenance", "ready"):
        raise HTTPException(422, "حالة غير صالحة")
    url = b.url.strip()
    if url and not _url_ok(url):
        raise HTTPException(422, "رابط غير صالح")
    set_setting(db, "app_mode", b.mode, None)
    set_setting(db, "app_url", url, None)
    log(db, "app_settings", "warn", me, detail=b.mode, request=request, owner=None)
    return {"ok": True}


class MirrorsIn(BaseModel):
    text: str


@router.put("/api/super/app/mirrors")
def app_mirrors_set(b: MirrorsIn, request: Request, db: Session = Depends(get_db), me=S):
    """روابط الخوادم الاحتياطية (https فقط). كل الخوادم يجب أن تشير إلى قاعدة البيانات نفسها."""
    lst, errs = parse_mirrors(b.text)
    if errs:
        raise HTTPException(422, "؛ ".join(f"{a or 'القائمة'}: {w}" for a, w in errs[:4]))
    old = setting(db, "app_mirrors", None)
    set_setting(db, "app_mirrors", "\n".join(lst), None)
    log(db, "app_mirrors_set", "warn", me, detail=f"قبل: {old.replace(chr(10), ' | ')[:300]} ← بعد: {' | '.join(lst)}"[:900], request=request, owner=None)
    return {"ok": True, "mirrors": lst}


@router.post("/api/super/app/notify-all")
def app_notify_all(request: Request, db: Session = Depends(get_db), me=S):
    """يرسل «التطبيق جاهز» لمن لم يُشعَر بعد (لا يعيد الإرسال لمن أُشعر). يتطلب الحالة «جاهز»."""
    inf = _info(db)
    if not inf["ready"]:
        raise HTTPException(409, "فعّل الحالة «جاهز» أولاً")
    rows = db.query(AppWaitlist).filter(AppWaitlist.notified_at.is_(None)).limit(500).all()
    html = mail_html("تطبيق تحضير المعيد الشفاف أصبح جاهزاً", [], note="طلبتَ إشعارك عند جاهزية التطبيق. يمكنك تنزيله الآن.", button=("تنزيل التطبيق", inf["url"] if inf["url"].startswith("http") else site.base(request).rstrip("/") + inf["url"]))
    for r in rows:
        enqueue(db, r.email, "التطبيق أصبح جاهزاً للتنزيل", html, dedupe_s=0)
        r.notified_at = datetime.utcnow()
    db.commit()
    log(db, "app_notify", "warn", me, detail=f"{len(rows)} مستلم", request=request, owner=None)
    return {"ok": True, "sent": len(rows), "left": db.query(AppWaitlist).filter(AppWaitlist.notified_at.is_(None)).count()}


@router.delete("/api/super/app/waitlist/{wid}")
def app_wl_del(wid: int, db: Session = Depends(get_db), me=S):
    r = db.get(AppWaitlist, wid)
    if r:
        db.delete(r)
        db.commit()
    return {"ok": True}


@router.get("/api/super/app/export")
def app_export(db: Session = Depends(get_db), me=S):
    o = io.StringIO()
    w = csv.writer(o)
    w.writerow(["email", "registered_at", "notified"])
    for r in db.query(AppWaitlist).order_by(AppWaitlist.id).all():
        w.writerow([("'" + r.email) if r.email[:1] in "=+-@" else r.email, r.created_at, r.notified_at or ""])
    return Response("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="app_waitlist.csv"'})
