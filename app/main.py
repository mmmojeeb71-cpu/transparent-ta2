import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

import os
import logging
import logging.handlers
import traceback
import time
import uuid
from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import config as C
from . import worker
from .core import _TZ, set_setting, setting
from .database import Base, HasOwner, migrate, SessionLocal, Setting, User, engine, now
from .mailer import provider
from . import academic, admissions, apps, bulk_students, billing, institutions, org, site, tenant_backup, branding, org_stats, chat, teaching, school, national, oauth
from .routers import social_c, social_g, social_x, social_files, favorites, telegram, accounts, app_dl, banners, engage, profile, social, assistant, attendance, audit, auth, lms, quizzes, reports, student, students, superadmin, support, sync
from .routers.sync import key_ok
from .security import hash_pw, verify_pw

# ويندوز قد يربط .js بنوع خاطئ (text/plain) من السجل، ومع nosniff يرفض المتصفح تشغيل السكربت
for _ext, _t in ((".js", "text/javascript"), (".css", "text/css"), (".svg", "image/svg+xml"), (".json", "application/json")):
    mimetypes.add_type(_t, _ext)

STATIC = Path(__file__).resolve().parent.parent / "static"
# معرّف إصدار يتغير بتغيّر الملفات: يجبر المتصفح على تحميل JS/CSS الجديدة بدل نسخة قديمة من الكاش
BUILD = C.VERSION + "." + str(int(max((f.stat().st_mtime for f in STATIC.rglob("*") if f.is_file()), default=0)))


# ───────── سجل الأخطاء السري: يُكتب في logs/error.log (وفي مخرجات الخدمة) ولا يظهر للمستخدم أبداً
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
elog = logging.getLogger("tta.error")
elog.setLevel(logging.ERROR)
if not elog.handlers:
    _fh = logging.handlers.RotatingFileHandler(LOG_DIR / "error.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    elog.addHandler(_fh)
    elog.addHandler(logging.StreamHandler())

GENERIC = {
    400: "تعذّر تنفيذ الطلب، تحقق من البيانات وحاول مجدداً",
    403: "لا تملك صلاحية لهذا الإجراء",
    404: "المطلوب غير موجود أو تم نقله",
    405: "هذا الإجراء غير مسموح به",
    413: "الملف أو الطلب أكبر من المسموح",
    422: "البيانات المُدخلة غير صالحة، تحقق منها وحاول مجدداً",
    429: "محاولات كثيرة، انتظر قليلاً ثم حاول",
}


def init():
    from . import storage as _storage
    _storage.boot()                                    # اختبار مزوّدي التخزين وترحيل الملفات المحلية في الخلفية
    Base.metadata.create_all(engine)
    try:
        migrate()
    except Exception as e:                                # noqa: BLE001
        print("[تحذير ترقية القاعدة]", str(e)[:200])
    try:
        with SessionLocal() as _db:
            billing.seed_plans(_db)
    except Exception as e:                                # noqa: BLE001
        print("[تحذير الباقات]", str(e)[:200])
    try:
        from . import migrations
        ran = migrations.run()
        if ran:
            print("[ترحيلات المخطط] نُفِّذت:", ran)
    except Exception as e:                                # noqa: BLE001
        print("[تحذير ترحيلات المخطط]", str(e)[:200])
    with SessionLocal() as db:
        adm = db.query(User).filter_by(username=C.ADMIN_USER).first()
        if not adm:
            adm = User(username=C.ADMIN_USER, name="المعيد", role="admin", pw_hash=hash_pw(C.ADMIN_PASS))
            db.add(adm)
        if C.ADMIN_EMAIL and not adm.email:
            adm.email = C.ADMIN_EMAIL
        db.commit()
        if adm.owner_id != adm.id:                       # المعيد الأصل «مستأجر» يملك بياناته؛ ويُسند إليه كل ما كان بلا مالك (ترقية من نسخة قديمة)
            adm.owner_id = adm.id
            db.commit()
        db.tenant = None
        for model in HasOwner.__subclasses__():
            q = db.query(model).filter(model.owner_id == None)                                                       # noqa: E711
            if model is User:
                q = q.filter(User.role != "super")                                                                   # مدير النظام بلا مالك عمداً
            q.update({"owner_id": adm.id}, synchronize_session=False)
        db.commit()
        if C.MODE == "cloud" and C.SUPER_PASS and len(C.SUPER_PASS) >= 8:
            sup = db.query(User).filter_by(username=C.SUPER_USER).first()
            if not sup:
                sup = User(username=C.SUPER_USER, name="مدير النظام", role="super", pw_hash=hash_pw(C.SUPER_PASS), email=C.SUPER_EMAIL)
                db.add(sup)
            else:
                sup.role, sup.status = "super", "active"
                if not verify_pw(C.SUPER_PASS, sup.pw_hash):
                    sup.pw_hash, sup.token = hash_pw(C.SUPER_PASS), ""
                if C.SUPER_EMAIL:
                    sup.email = C.SUPER_EMAIL
            sup.owner_id = None
            db.commit()
        # حذف طلبات التسجيل التي لم تُؤكَّد خلال 3 أيام
        db.query(User).filter(User.status == "pending", User.role == "teacher", User.created_at < now() - __import__("datetime").timedelta(days=3)).delete(synchronize_session=False)
        db.commit()
        # قيم أولية للتنبيهات من ملف .env (تُطبَّق مرة واحدة فقط، بعدها تُدار من لوحة الإعدادات)
        for key, val in (("alert_email_enabled", "1" if C.NOTIFY else "0"),
                         ("alert_recipient", C.ALERT_RECIPIENT),
                         ("login_alerts_mode", "always" if C.NOTIFY else "off")):
            if db.get(Setting, key) is None and (val != "" or key != "alert_recipient"):
                set_setting(db, key, val)
        try:
            _TZ["v"] = float(setting(db, "tz_offset"))
        except ValueError:
            pass
    print(f"[Transparent TA {C.VERSION}] mode={C.MODE} db={'postgres' if not C.DATABASE_URL.startswith('sqlite') else 'sqlite'} mail={provider()}")
    for w in C.warnings():
        print("[تحذير إعداد]", w)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init()
    worker.start()
    try:
        from . import fcm
        fcm.install_hooks()
    except Exception as e:                                # noqa: BLE001
        print("[تحذير] FCM hooks:", type(e).__name__)
    yield


# التوثيق التلقائي مُعطَّل عمداً: لا نكشف قائمة مسارات الإدارة للعموم
app = FastAPI(title=C.SITE_NAME, version=C.VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=800)
for r in (social_c, social_g, social_x, social_files, favorites, telegram, accounts, app_dl, banners, engage, profile, social, assistant, auth, students, attendance, quizzes, lms, reports, audit, sync, student, superadmin, support, institutions, org, academic, admissions, billing, tenant_backup, branding, org_stats, chat, teaching, school, national, oauth):
    app.include_router(r.router)
app.include_router(bulk_students.router)                    # إضافة الطلاب بالاسم + بيانات الدخول + التصدير والإرسال
app.include_router(admissions.pub)                       # مسارات التقديم العامة /api/join/* (قائمة المؤسسات والتقديم والمتابعة)
site.BUILD["v"] = BUILD
apps.BUILD["v"] = BUILD


@app.get("/healthz", include_in_schema=False)
def healthz():
    """حيوية العملية فقط (بلا قاعدة بيانات): لموازن الأحمال/Render health check."""
    return {"ok": True, "version": C.VERSION}


@app.get("/readyz", include_in_schema=False)
def readyz():
    """جاهزية الخدمة: القاعدة، الكاش، آخر نسخة احتياطية، إصدار المخطط. لا يكشف أسراراً ولا بيانات مستخدمين."""
    from sqlalchemy import text as _t
    from . import cache, migrations
    out = {"version": C.VERSION, "mode": C.MODE, "db": False, "cache": cache.backend(), "schema": migrations.current_version()}
    try:
        with engine.connect() as con:
            con.execute(_t("SELECT 1"))
        out["db"] = True
    except Exception:                                      # noqa: BLE001
        pass
    try:
        from .database import BackupLog
        with SessionLocal() as db:
            b = db.query(BackupLog).filter(BackupLog.ok == 1).order_by(BackupLog.id.desc()).first()
            out["last_backup_hours"] = round((now() - b.at).total_seconds() / 3600, 1) if b else None
    except Exception:                                      # noqa: BLE001
        out["last_backup_hours"] = None
    out["ok"] = out["db"]
    return JSONResponse(out, status_code=200 if out["ok"] else 503, headers={"Cache-Control": "no-store"})


def _err_page(code: int):
    name = "error404.html" if code == 404 else "error500.html"
    html = (STATIC / name).read_text(encoding="utf-8").replace("__V__", BUILD)
    return HTMLResponse(html, status_code=code, headers={"Cache-Control": "no-store"})


def _wants_html(request: Request) -> bool:
    return not request.url.path.startswith(("/api/", "/static/")) and "text/html" in request.headers.get("accept", "")


@app.exception_handler(StarletteHTTPException)
async def http_exc(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and _wants_html(request):
        return _err_page(404)
    # رسائلنا العربية المقصودة تُعرض كما هي؛ أي رسالة تقنية افتراضية تُستبدل بجملة توضيحية
    d = exc.detail if (isinstance(exc.detail, str) and any("\u0600" <= c <= "\u06ff" for c in exc.detail)) else GENERIC.get(exc.status_code, "تعذّر إتمام الطلب")
    return JSONResponse({"detail": d}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def val_exc(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": GENERIC[422]}, status_code=422)


@app.exception_handler(Exception)
async def any_exc(request: Request, exc: Exception):
    ref = uuid.uuid4().hex[:8]
    elog.error("ref=%s %s %s\n%s", ref, request.method, request.url.path, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    if _wants_html(request):
        return _err_page(500)
    hint = ""
    if os.environ.get("DIAG_ERRORS", "0") == "1":                      # تشخيص مرحلة الاختبار: اسم الخطأ + أول سطر من سببه (اجعلها 0 عند الإطلاق)
        o = getattr(exc, "orig", None) or exc
        hint = f" [{type(exc).__name__}: {str(o).splitlines()[0][:140] if str(o) else ''}]"
    return JSONResponse({"detail": f"حدث خطأ غير متوقع، حاول مرة أخرى بعد قليل. (رمز المرجع {ref}){hint}"}, status_code=500)


# سياسة أمان المحتوى: تمنع الإضافات والتأطير والقاعدة المزيفة وإرسال النماذج لخارج الموقع. نص inline مسموح لأن الصفحات تحمل مقطعاً صغيراً وخطوط جوجل onload.
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
       "font-src 'self' data: https://fonts.gstatic.com; img-src 'self' data: blob: https:; media-src 'self' blob: https:; connect-src 'self' https:; frame-src https:; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
SLOW: dict = {}                                                       # مسار → [عدد، مجموع ms، أقصى ms] للطلبات الأبطأ من 800ms (تشخيص الأداء)


@app.middleware("http")
async def security_headers(request, call_next):
    _t0 = time.perf_counter()
    resp = await call_next(request)
    _ms = (time.perf_counter() - _t0) * 1000
    if _ms > 800 and request.url.path.startswith("/api/") and len(SLOW) < 300:
        e = SLOW.setdefault(request.method + " " + request.url.path, [0, 0.0, 0.0])
        e[0] += 1
        e[1] += _ms
        e[2] = max(e[2], _ms)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")      # يلزم لتشغيل فيديوهات يوتيوب المضمّنة
    if request.url.path.startswith("/static/"):
        h.setdefault("Cache-Control", "public, max-age=31536000, immutable")      # الروابط تحمل ?v=BUILD فتتجدد عند أي تعديل
    h.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=(self)")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
    h.setdefault("Content-Security-Policy", CSP)
    if C.MODE == "cloud":
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/"):
        h["Cache-Control"] = "no-store"
    return resp


@app.get("/api/health", include_in_schema=False)
def health(x_api_key: str = Header(default="")):
    """فحص عام بلا بيانات حساسة؛ يرجع key_ok فقط إذا طابق المفتاح المرسل مفتاح الاستضافة."""
    return {"ok": True, "version": C.VERSION, "mode": C.MODE, "key_ok": key_ok(x_api_key) if x_api_key else False,
            "db_persistent": not C.DATABASE_URL.startswith("sqlite"), "mail": provider(), "sync": 2}


_PSTATS = {"t": 0.0, "d": {}}


@app.get("/api/public/stats")
def public_stats():
    """أرقام تجميعية حية للصفحة العامة: أعداد فقط، بلا أسماء أو بيانات شخصية. تُخزَّن 5 دقائق.
    لا يُعاد رقم صفري (تُحذف الخانة) كي لا يظهر للزائر «0 مؤسسة» في منصة ناشئة."""
    from sqlalchemy import func
    from .database import Attendance, Institution, Quiz
    if time.time() - _PSTATS["t"] > 300:
        db = SessionLocal()
        try:
            n = lambda q: int(q or 0)
            d = {
                "institutions": n(db.query(func.count(Institution.id)).filter(Institution.status == "active").scalar()),
                "teachers": n(db.query(func.count(User.id)).filter(User.role.in_(("admin", "teacher")), User.status == "active").scalar()),
                "students": n(db.query(func.count(User.id)).filter(User.role == "student", User.status == "active").scalar()),
                "attendance": n(db.query(func.count(Attendance.id)).scalar()),
                "quizzes": n(db.query(func.count(Quiz.id)).scalar()),
            }
            _PSTATS.update(t=time.time(), d={k: v for k, v in d.items() if v > 0})
        except Exception:
            logging.getLogger("tta").exception("public_stats")
            _PSTATS.update(t=time.time() - 240, d=_PSTATS["d"])
        finally:
            db.close()
    return JSONResponse(_PSTATS["d"], headers={"Cache-Control": "public, max-age=120"})


_THEME = {"t": 0.0, "mode": "both", "def": "light"}


@app.get("/static/js/theme.js", include_in_schema=False)
def theme_js():
    """سكربت المظهر بإعدادات مدير المنصة مضمّنة (نهاري/ليلي/الاثنان + الرئيسي) كي لا يحدث وميض عند التحميل.
    يُخزَّن 60 ثانية فقط حتى تصل تغييرات الإدارة بسرعة."""
    from fastapi.responses import Response
    import time as _t
    if _t.time() - _THEME["t"] > 30:
        try:
            with SessionLocal() as db:
                m, d = setting(db, "theme_mode", None) or "both", setting(db, "theme_default", None) or "light"
            _THEME.update(t=_t.time(), mode=m if m in ("both", "light", "dark") else "both", **{"def": d if d in ("light", "dark") else "light"})
        except Exception:                                              # noqa: BLE001  عند أي خلل: السلوك القديم (فاتح + تبديل)
            _THEME.update(t=_t.time(), mode="both", **{"def": "light"})
    src = (STATIC / "js" / "theme.js").read_text(encoding="utf-8")
    cfg = f'var TTA_THEME = {{ mode: "{_THEME["mode"]}", def: "{_THEME["def"]}" }};\n'
    return Response(cfg + src, media_type="application/javascript", headers={"Cache-Control": "public, max-age=60"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _page(name):
    def view(request: Request):
        html = (STATIC / name).read_text(encoding="utf-8").replace("__V__", BUILD).replace("__ORIGIN__", site.base(request))
        return HTMLResponse(html, headers={"Cache-Control": "no-cache"})
    return view


for path, f in (("/", "landing.html" if C.MODE == "cloud" else "login.html"), ("/welcome", "landing.html"), ("/login", "login.html"), ("/admin", "admin.html"), ("/student", "student.html"),
                ("/report", "report.html"), ("/verify", "verify.html"), ("/forgot", "forgot.html"), ("/reset", "reset.html"), ("/super", "super.html"), ("/support", "support.html"), ("/institutions", "institution.html"), ("/org", "org.html"), ("/national", "national.html"), ("/join", "join.html"), ("/billing", "billing.html"), ("/backups", "backups.html")):
    app.add_api_route(path, _page(f), methods=["GET"], include_in_schema=False, name=f"page_{f}")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC / "favicon.ico", media_type="image/x-icon", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse("User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /student\nDisallow: /super\nDisallow: /org\nDisallow: /national\nDisallow: /billing\nDisallow: /backups\nDisallow: /report\nDisallow: /support\nDisallow: /api/\nDisallow: /verify\nDisallow: /reset\nSitemap: " + (C.SITE_URL or "") + "/sitemap.xml\n")

app.include_router(apps.router)
app.include_router(site.router)
