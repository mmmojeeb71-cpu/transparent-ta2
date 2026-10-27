import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import config as C
from . import worker
from .core import _TZ, set_setting, setting
from .database import Base, SessionLocal, Setting, User, engine
from .mailer import provider
from .routers import attendance, audit, auth, lms, quizzes, reports, student, students, sync
from .routers.sync import key_ok
from .security import hash_pw

# ويندوز قد يربط .js بنوع خاطئ (text/plain) من السجل، ومع nosniff يرفض المتصفح تشغيل السكربت
for _ext, _t in ((".js", "text/javascript"), (".css", "text/css"), (".svg", "image/svg+xml"), (".json", "application/json")):
    mimetypes.add_type(_t, _ext)

STATIC = Path(__file__).resolve().parent.parent / "static"
# معرّف إصدار يتغير بتغيّر الملفات: يجبر المتصفح على تحميل JS/CSS الجديدة بدل نسخة قديمة من الكاش
BUILD = C.VERSION + "." + str(int(max((f.stat().st_mtime for f in STATIC.rglob("*") if f.is_file()), default=0)))


def init():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        adm = db.query(User).filter_by(username=C.ADMIN_USER).first()
        if not adm:
            adm = User(username=C.ADMIN_USER, name="المعيد", role="admin", pw_hash=hash_pw(C.ADMIN_PASS))
            db.add(adm)
        if C.ADMIN_EMAIL and not adm.email:
            adm.email = C.ADMIN_EMAIL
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
    yield


# التوثيق التلقائي مُعطَّل عمداً: لا نكشف قائمة مسارات الإدارة للعموم
app = FastAPI(title=C.SITE_NAME, version=C.VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
for r in (auth, students, attendance, quizzes, lms, reports, audit, sync, student):
    app.include_router(r.router)


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")      # يلزم لتشغيل فيديوهات يوتيوب المضمّنة
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/api/"):
        h["Cache-Control"] = "no-store"
    return resp


@app.get("/api/health", include_in_schema=False)
def health(x_api_key: str = Header(default="")):
    """فحص عام بلا بيانات حساسة؛ يرجع key_ok فقط إذا طابق المفتاح المرسل مفتاح الاستضافة."""
    return {"ok": True, "version": C.VERSION, "mode": C.MODE, "key_ok": key_ok(x_api_key) if x_api_key else False,
            "db_persistent": not C.DATABASE_URL.startswith("sqlite"), "mail": provider()}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _page(name):
    def view():
        html = (STATIC / name).read_text(encoding="utf-8").replace("__V__", BUILD)
        return HTMLResponse(html, headers={"Cache-Control": "no-cache"})
    return view


for path, f in (("/", "login.html"), ("/admin", "admin.html"), ("/student", "student.html"), ("/report", "report.html")):
    app.add_api_route(path, _page(f), methods=["GET"], include_in_schema=False, name=f"page_{f}")
