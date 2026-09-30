from contextlib import asynccontextmanager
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

@asynccontextmanager
async def lifespan(app: FastAPI):
    # إعداد قاعدة البيانات والبيانات الأولية عند بدء التطبيق
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        admin_user = db.query(User).filter_by(username=C.ADMIN_USER).first()
        if not admin_user:
            db.add(User(
                username=C.ADMIN_USER,
                name="المعيد الرئيسي",
                role="admin",
                email=C.ADMIN_EMAIL,
                pw_hash=hash_pw(C.ADMIN_PASS)
            ))
            db.commit()
        else:
            if admin_user.role != "admin":
                admin_user.role = "admin"
            if C.ADMIN_EMAIL and not admin_user.email:
                admin_user.email = C.ADMIN_EMAIL
            db.commit()
        seed_permissions(db)
    
    # تشغيل العامل الخلفي للمزامنة
    syncer.start_worker()
    
    yield  # السيرفر يعمل الآن

app = FastAPI(title=C.SITE_NAME, version=C.VERSION, lifespan=lifespan)

# ربط الـ Routers الأساسية
for r in (auth, people, live, materials, insights, student):
    app.include_router(r.router)

# ربط المجلدات الإستاتيكية
app.mount("/static", StaticFiles(directory=STATIC), name="static")

# المسارات الرئيسية للواجهات
@app.get("/")
def page_login():
    return FileResponse(STATIC / "login.html")

@app.get("/admin")
def page_admin():
    return FileResponse(STATIC / "admin.html")

@app.get("/student")
def page_student():
    return FileResponse(STATIC / "student.html")


def build_email_template(title: str, recipient_name: str, body_content: str, action_url: str = "", action_text: str = "") -> str:
    """توليد قالب رسالة بريد إلكتروني فخم وتفاعلي يدعم اللغة العربية بتصميم فاخر."""
    btn_html = ""
    if action_url and action_text:
        btn_html = f"""
        <div style="text-align: center; margin: 30px 0;">
            <a href="{action_url}" style="background-color: #2563eb; color: #ffffff; text-decoration: none; padding: 12px 28px; border-radius: 8px; font-weight: bold; font-size: 15px; display: inline-block; box-shadow: 0 4px 6px -1px rgba(37, 99, 235, 0.2);">
                {action_text}
            </a>
        </div>
        """
        
    return f"""
    <!DOCTYPE html>
    <html dir="rtl" lang="ar">
    <head>
        <meta charset="UTF-8">
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f8fafc; margin: 0; padding: 0; direction: rtl; color: #1e293b; }}
            .container {{ max-width: 600px; margin: 30px auto; background: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.05); border: 1px solid #e2e8f0; }}
            .header {{ background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); color: #ffffff; padding: 30px; text-align: center; border-bottom: 3px solid #3b82f6; }}
            .header h1 {{ margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.5px; }}
            .header p {{ margin: 5px 0 0; font-size: 13px; color: #94a3b8; }}
            .content {{ padding: 35px 30px; line-height: 1.8; font-size: 15px; }}
            .greeting {{ font-size: 17px; font-weight: 600; color: #0f172a; margin-bottom: 15px; }}
            .footer {{ background-color: #f1f5f9; padding: 20px; text-align: center; font-size: 12px; color: #64748b; border-top: 1px solid #e2e8f0; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>{C.SITE_NAME}</h1>
                <p>نظام إدارة المعامل والأربطة التفاعلية</p>
            </div>
            <div class="content">
                <div class="greeting">مرحباً {recipient_name}،</div>
                <div style="color: #334155;">
                    {body_content}
                </div>
                {btn_html}
            </div>
            <div class="footer">
                <p>هذه الرسالة تم إرسالها تلقائياً بواسطة منصة {C.SITE_NAME}.</p>
                <p style="margin-top: 5px; color: #94a3b8;">جميع الحقوق محفوظة &copy;</p>
            </div>
        </div>
    </body>
    </html>
    """