from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config as C, syncer
from .core import seed_permissions
from .database import Base, SessionLocal, User, engine, migrate
from .routers import auth, insights, live, materials, people, student
from .security import hash_pw

STATIC = Path(__file__).resolve().parent.parent / "static"
app = FastAPI(title=C.SITE_NAME, version=C.VERSION)


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        if not db.query(User).filter_by(username=C.ADMIN_USER).first():
            db.add(User(username=C.ADMIN_USER, name="المعيد", role="admin", email=C.ADMIN_EMAIL, pw_hash=hash_pw(C.ADMIN_PASS)))
            db.commit()
        else:
            a = db.query(User).filter_by(username=C.ADMIN_USER).first()
            if a.role != "admin":
                a.role = "admin"
            if C.ADMIN_EMAIL and not a.email:
                a.email = C.ADMIN_EMAIL
            db.commit()
        seed_permissions(db)
    syncer.start_worker()


for r in (auth, people, live, materials, insights, student):
    app.include_router(r.router)

app.mount("/static", StaticFiles(directory=STATIC), name="static")
# ملاحظة: مجلد uploads لم يعد متاحاً للعامة؛ التنزيل يتم عبر /api/materials/{id}/download بعد فحص الصلاحية.


@app.get("/")
def page_login():
    return FileResponse(STATIC / "login.html")


@app.get("/admin")
def page_admin():
    return FileResponse(STATIC / "admin.html")


@app.get("/student")
def page_student():
    return FileResponse(STATIC / "student.html")
