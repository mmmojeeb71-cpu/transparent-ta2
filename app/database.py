from datetime import datetime
from sqlalchemy import (create_engine, event, Column, Integer, String, Text,
                        DateTime, UniqueConstraint)
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from . import config as C

_sqlite = C.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    C.DATABASE_URL,
    **({"connect_args": {"check_same_thread": False, "timeout": 20}} if _sqlite else {"pool_pre_ping": True, "pool_recycle": 280, "pool_size": 10, "max_overflow": 20, "pool_timeout": 30}),
)
if _sqlite:
    @event.listens_for(engine, "connect")
    def _wal(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")

Base = declarative_base()
now = datetime.utcnow
# ملاحظة: لا توجد مفاتيح أجنبية عمداً؛ الحذف المتسلسل يتم يدوياً داخل الكود.


class HasOwner:
    """كل سجل يتبع «مستأجراً» واحداً (المعيد/الدكتور صاحب البيانات). owner_id = رقم حساب المعيد."""
    owner_id = Column(Integer, index=True, nullable=True)


class TenantSession(Session):
    """جلسة قاعدة بيانات تعزل بيانات كل معيد تلقائياً:
    - عند tenant != None: كل db.query(Model) على جدول يملك owner_id يُقيَّد بصاحبه، و db.get يرجع None لسجل غيره،
      و db.add يملأ owner_id تلقائياً. tenant = None (مدير النظام أو العمليات الداخلية) يرى كل شيء."""
    tenant = None

    def query(self, *entities, **kw):
        q = super().query(*entities, **kw)
        t = self.tenant
        if t is not None:
            for e in entities:
                cls = e if isinstance(e, type) else getattr(e, "class_", None)
                if isinstance(cls, type) and issubclass(cls, HasOwner):
                    q = q.filter(cls.owner_id == t)
        return q

    def get(self, entity, ident, *args, **kw):
        o = super().get(entity, ident, *args, **kw)
        t = self.tenant
        if o is not None and t is not None and isinstance(o, HasOwner) and o.owner_id != t:
            return None
        return o

    def add(self, instance, *args, **kw):
        t = self.tenant
        if t is not None and isinstance(instance, HasOwner) and getattr(instance, "owner_id", None) is None:
            instance.owner_id = t
        super().add(instance, *args, **kw)


SessionLocal = sessionmaker(bind=engine, class_=TenantSession, autoflush=False)


class Batch(HasOwner, Base):
    __tablename__ = "batches"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), index=True)          # فريدة داخل كل معيد (يُتحقق منها في الكود)


class User(HasOwner, Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(190), default="")
    name = Column(String(120), default="")
    role = Column(String(10), default="student")          # super | admin (المعيد الأصل) | teacher (معيد/دكتور سحابي) | student
    pw_hash = Column(String(200), nullable=False)
    temp_pw = Column(String(40), default="")
    device_id = Column(String(64), default="", index=True)
    token = Column(String(64), index=True, default="")
    batch_id = Column(Integer, index=True, nullable=True)
    status = Column(String(12), default="active")         # active | suspended | pending (بانتظار تأكيد البريد)
    created_at = Column(DateTime, default=now)
    last_login = Column(DateTime, nullable=True)
    last_ip = Column(String(60), default="")
    last_ua = Column(String(250), default="")
    fail_count = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    kind = Column(String(20), default="")                 # معيد | دكتور (للحسابات السحابية)
    institution = Column(String(160), default="")
    verify_hash = Column(String(64), default="", index=True)
    verify_exp = Column(DateTime, nullable=True)
    ad_free_until = Column(DateTime, nullable=True)       # اشتراك بدون إعلانات
    fp = Column(String(64), default="")                   # بصمة الجهاز التقريبية
    created_ip = Column(String(60), default="")


class Grant(HasOwner, Base):                                        # صلاحية ممنوحة: لشخص / لدفعة / للجميع
    __tablename__ = "grants"
    id = Column(Integer, primary_key=True)
    perm = Column(String(40), index=True)
    user_id = Column(Integer, nullable=True)
    batch_id = Column(Integer, nullable=True)             # الاثنان فارغان = للجميع
    expires_at = Column(DateTime, nullable=True)
    note = Column(String(200), default="")
    created_at = Column(DateTime, default=now)


class Subject(HasOwner, Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True)
    name = Column(String(160))
    code = Column(String(30), default="")
    batch_id = Column(Integer, nullable=True)
    description = Column(Text, default="")


class LabSession(HasOwner, Base):
    __tablename__ = "lab_sessions"
    id = Column(Integer, primary_key=True)
    uid = Column(String(40), unique=True, index=True)
    title = Column(String(160))
    subject_id = Column(Integer, nullable=True)
    batch_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    att_mode = Column(String(8), default="local")         # local | online | both
    att_until = Column(DateTime, nullable=True)
    att_opened_at = Column(DateTime, nullable=True)
    att_total = Column(Integer, default=0)
    late_after = Column(Integer, default=0)               # ثوانٍ، 0 = بدون تأخير
    req_code = Column(Integer, default=0)                 # 1 = يشترط رمز التحضير المتغيّر


class Attendance(HasOwner, Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    at = Column(DateTime, default=now)
    status = Column(String(10), default="present")        # present | late | absent | excused
    method = Column(String(8), default="local")           # local | online | manual
    source = Column(String(8), default="local")           # أين سُجّل: local | cloud
    ip = Column(String(60), default="")
    note = Column(String(200), default="")
    fp = Column(String(64), default="")
    via_code = Column(Integer, default=0)
    __table_args__ = (UniqueConstraint("session_id", "user_id"),)


class Quiz(HasOwner, Base):
    __tablename__ = "quizzes"
    id = Column(Integer, primary_key=True)
    uid = Column(String(40), unique=True, index=True)
    session_id = Column(Integer, index=True)
    title = Column(String(160))
    duration = Column(Integer, default=300)
    count = Column(Integer, default=0)
    questions = Column(Text, default="[]")
    opts = Column(Text, default="{}")
    active = Column(Integer, default=0)
    started_at = Column(DateTime, nullable=True)


class Attempt(HasOwner, Base):
    __tablename__ = "attempts"
    id = Column(Integer, primary_key=True)
    quiz_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    started_at = Column(DateTime, default=now)
    submitted_at = Column(DateTime, nullable=True)
    score = Column(Integer, default=0)
    total = Column(Integer, default=0)
    tab_id = Column(String(40), default="")
    answers = Column(Text, default="{}")
    violations = Column(Integer, default=0)
    auto = Column(Integer, default=0)
    ip = Column(String(60), default="")
    answers_log = Column(Text, default="[]")              # [[موضع, مفتاح, ms منذ البدء], ...] حفظ فوري من الخادم
    last_ping = Column(DateTime, nullable=True)
    gaps = Column(Integer, default=0)                     # انقطاعات نبض الاتصال
    blocked = Column(Integer, default=0)                  # محاولات نسخ/لصق/اختصارات محظورة
    tab_switches = Column(Integer, default=0)
    ip_changes = Column(Integer, default=0)
    fp = Column(String(64), default="")
    risk = Column(Integer, default=0)
    flags = Column(Text, default="[]")
    invalid = Column(Integer, default=0)                  # أبطلها المعيد
    __table_args__ = (UniqueConstraint("quiz_id", "user_id"),)


class Material(HasOwner, Base):
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True)
    subject_id = Column(Integer, index=True, nullable=True)
    title = Column(String(200))
    kind = Column(String(10))                             # file | youtube | link
    url = Column(String(600), default="")
    filename = Column(String(200), default="")
    size = Column(Integer, default=0)
    downloadable = Column(Integer, default=1)
    uploader_id = Column(Integer, nullable=True)
    downloads = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class Comment(HasOwner, Base):
    __tablename__ = "comments"
    id = Column(Integer, primary_key=True)
    material_id = Column(Integer, index=True)
    user_id = Column(Integer)
    text = Column(Text)
    created_at = Column(DateTime, default=now)


class Link(HasOwner, Base):
    __tablename__ = "links"
    id = Column(Integer, primary_key=True)
    subject_id = Column(Integer, nullable=True)
    batch_id = Column(Integer, nullable=True)
    platform = Column(String(20), default="other")        # discord | telegram | whatsapp | other
    title = Column(String(160))
    url = Column(String(600))


class Event(HasOwner, Base):                                        # سجل التدقيق + التنبيهات الأمنية
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    uid = Column(String(40), unique=True, index=True)
    at = Column(DateTime, default=now, index=True)
    severity = Column(String(6), default="info", index=True)   # info | warn | high
    kind = Column(String(40), index=True)
    actor_id = Column(Integer, nullable=True, index=True)
    actor_name = Column(String(120), default="")
    target = Column(String(200), default="")
    detail = Column(Text, default="")
    ip = Column(String(60), default="")
    ua = Column(String(250), default="")
    node = Column(String(8), default="local")
    is_read = Column(Integer, default=0)


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(60), primary_key=True)
    value = Column(Text, default="")


class Outbox(Base):                                       # طابور البريد: يُرسل عند توفر الإنترنت
    __tablename__ = "outbox"
    id = Column(Integer, primary_key=True)
    to_addr = Column(String(190))                         # (لا نسمّيه to لأنه كلمة محجوزة في PostgreSQL)
    subject = Column(String(250))
    html = Column(Text)
    tries = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    sent_at = Column(DateTime, nullable=True)
    last_error = Column(String(250), default="")


class SyncLog(Base):                                      # سجل محاولات المزامنة (يُحتفظ بآخر 60)
    __tablename__ = "sync_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now)
    direction = Column(String(10), default="push")        # push | pull | test
    ok = Column(Integer, default=0)
    detail = Column(String(300), default="")


def migrate():
    """ترقية خفيفة لقاعدة موجودة من إصدار سابق: تضيف الأعمدة الناقصة فقط (لا حذف ولا تعديل بيانات).
    الجداول الجديدة تُنشئها create_all. على SQLite المحلية يُفضَّل حذف data/local.db عند أول تشغيل للإصدار 3 لإزالة القيد القديم على اسم الدفعة."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as con:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or col.primary_key:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                con.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}'))
        if not _sqlite:                                        # اسم الدفعة لم يعد فريداً على مستوى المنصة
            con.execute(text("ALTER TABLE batches DROP CONSTRAINT IF EXISTS batches_name_key"))
