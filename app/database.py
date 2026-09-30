from datetime import datetime, timezone
from sqlalchemy import (create_engine, event, inspect, text, Column, Integer, String, Text,
                        DateTime, ForeignKey, UniqueConstraint)
from sqlalchemy.orm import declarative_base, sessionmaker
from . import config as C

_sqlite = C.DATABASE_URL.startswith("sqlite")

# ضبط خيارات المحرك حسب نوع قاعدة البيانات (Local SQLite أم Cloud Database)
engine = create_engine(
    C.DATABASE_URL,
    **({"connect_args": {"check_same_thread": False, "timeout": 30}} if _sqlite else {"pool_pre_ping": True, "pool_recycle": 1800}),
)

if _sqlite:
    @event.listens_for(engine, "connect")
    def _wal(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

def get_utc_now():
    return datetime.now(timezone.utc)

now = get_utc_now


class Batch(Base):                                       # الدفعات / الشعب
    __tablename__ = "batches"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), unique=True, nullable=False)
    note = Column(String(300), default="")
    created_at = Column(DateTime, default=now)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(190), default="")
    name = Column(String(120), default="")
    role = Column(String(10), default="student")        # admin | delegate | student
    pw_hash = Column(String(200), nullable=False)
    temp_pw = Column(String(40), default="")            # يُمسح بعد إرسال الإيميل
    device_id = Column(String(64), default="")
    token = Column(String(64), index=True, default="")
    batch_id = Column(Integer, ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    active = Column(Integer, default=1)
    note = Column(String(300), default="")
    failed_logins = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)
    last_login = Column(DateTime, nullable=True)
    last_ip = Column(String(64), default="")
    last_ua = Column(String(250), default="")


class LabSession(Base):
    __tablename__ = "lab_sessions"
    id = Column(Integer, primary_key=True)
    uid = Column(String(40), unique=True, index=True)
    title = Column(String(160))
    created_at = Column(DateTime, default=now)
    att_until = Column(DateTime, nullable=True)
    att_total = Column(Integer, default=0)
    att_mode = Column(String(10), default="both")       # local | online | both
    att_opened_at = Column(DateTime, nullable=True)
    late_after = Column(Integer, default=0)             # بالثواني: بعدها يُسجَّل "متأخر" (0 = بدون)
    gate_updated = Column(DateTime, nullable=True)
    batch_id = Column(Integer, ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    note = Column(String(300), default="")


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("lab_sessions.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    at = Column(DateTime, default=now)
    status = Column(String(10), default="present")      # present | late | excused | absent
    channel = Column(String(10), default="local")       # local | cloud | manual
    ip = Column(String(64), default="")
    note = Column(String(300), default="")
    marked_by = Column(String(80), default="")
    __table_args__ = (UniqueConstraint("session_id", "user_id"),)


class Quiz(Base):
    __tablename__ = "quizzes"
    id = Column(Integer, primary_key=True)
    uid = Column(String(40), unique=True, index=True)
    session_id = Column(Integer, ForeignKey("lab_sessions.id", ondelete="CASCADE"))
    title = Column(String(160))
    duration = Column(Integer, default=300)             # بالثواني
    count = Column(Integer, default=0)                  # عدد الأسئلة لكل طالب (0 = الكل)
    questions = Column(Text, default="[]")
    active = Column(Integer, default=0)
    started_at = Column(DateTime, nullable=True)
    pass_percent = Column(Integer, default=60)
    shuffle_q = Column(Integer, default=1)
    shuffle_opts = Column(Integer, default=1)
    show_result = Column(String(10), default="now")     # now | after | never
    max_leaves = Column(Integer, default=3)             # 0 = بدون حد
    require_att = Column(Integer, default=-1)           # -1 حسب الإعدادات | 0 لا | 1 نعم


class Attempt(Base):
    __tablename__ = "attempts"
    id = Column(Integer, primary_key=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    started_at = Column(DateTime, default=now)
    submitted_at = Column(DateTime, nullable=True)
    score = Column(Integer, default=0)
    total = Column(Integer, default=0)
    tab_id = Column(String(40), default="")
    leaves = Column(Integer, default=0)
    ip = Column(String(64), default="")
    answers = Column(Text, default="{}")                # آخر إجابات محفوظة (أصل رقم الخيار)
    flags = Column(Text, default="{}")                  # مؤشرات الاشتباه {نوع: عدد}
    auto = Column(String(20), default="")               # سبب التسليم التلقائي إن وجد
    __table_args__ = (UniqueConstraint("quiz_id", "user_id"),)


class Material(Base):
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True)
    title = Column(String(200))
    kind = Column(String(10))                            # file | youtube | link
    url = Column(String(500))
    created_at = Column(DateTime, default=now)
    description = Column(String(500), default="")
    uploaded_by = Column(String(80), default="")
    status = Column(String(10), default="approved")      # approved | pending
    allow_download = Column(Integer, default=1)
    batch_id = Column(Integer, ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    size = Column(Integer, default=0)
    filename = Column(String(200), default="")
    downloads = Column(Integer, default=0)


class PermissionGrant(Base):                             # صلاحية ممنوحة لشخص / دفعة / دور / الجميع
    __tablename__ = "permission_grants"
    id = Column(Integer, primary_key=True)
    target_type = Column(String(10))                     # user | batch | role | all
    target_id = Column(Integer, nullable=True)
    target_role = Column(String(10), default="")
    perm = Column(String(40), index=True)
    note = Column(String(300), default="")
    granted_by = Column(String(80), default="")
    created_at = Column(DateTime, default=now)
    expires_at = Column(DateTime, nullable=True)
    active = Column(Integer, default=1)


class AuditLog(Base):                                    # سجل كل حركة في النظام
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now, index=True)
    level = Column(String(10), default="info", index=True)   # info | warning | critical
    kind = Column(String(40), index=True)
    actor_id = Column(Integer, nullable=True, index=True)
    actor_name = Column(String(120), default="")
    target = Column(String(200), default="")
    detail = Column(String(1000), default="")
    ip = Column(String(64), default="")
    ua = Column(String(250), default="")


class Notification(Base):                                # تنبيهات المعيد
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now, index=True)
    level = Column(String(10), default="warning")
    kind = Column(String(40))
    title = Column(String(200))
    body = Column(String(1000), default="")
    read = Column(Integer, default=0)
    count = Column(Integer, default=1)
    dedupe_key = Column(String(120), default="", index=True)
    audit_id = Column(Integer, nullable=True)


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(60), primary_key=True)
    value = Column(Text, default="")


class SyncQueue(Base):
    __tablename__ = "sync_queue"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now)
    reason = Column(String(60), default="")
    done = Column(Integer, default=0)


class SyncLog(Base):
    __tablename__ = "sync_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now)
    direction = Column(String(10), default="push")
    ok = Column(Integer, default=1)
    detail = Column(String(500), default="")


def migrate():
    """ترقية تلقائية: يضيف أي أعمدة جديدة لقاعدة بيانات قديمة دون حذف بياناتها."""
    insp = inspect(engine)
    with engine.begin() as cx:
        for t in Base.metadata.sorted_tables:
            if not insp.has_table(t.name):
                continue
            have = {c["name"] for c in insp.get_columns(t.name)}
            for c in t.columns:
                if c.name in have:
                    continue
                typ = c.type.compile(engine.dialect)
                d = ""
                if c.default is not None and getattr(c.default, "is_scalar", False):
                    v = c.default.arg
                    if isinstance(v, (int, float)):
                        d = f" DEFAULT {v}"
                    elif isinstance(v, str):
                        d = " DEFAULT '" + v.replace("'", "''") + "'"
                cx.execute(text(f"ALTER TABLE {t.name} ADD COLUMN {c.name} {typ}{d}"))