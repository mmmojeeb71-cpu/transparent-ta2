from datetime import datetime
from sqlalchemy import (create_engine, event, Column, Integer, String, Text,
                        DateTime, UniqueConstraint, Float, Index)
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from . import config as C

_sqlite = C.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    C.DATABASE_URL,
    **({"connect_args": {"check_same_thread": False, "timeout": 20}} if _sqlite else {"pool_pre_ping": True, "pool_recycle": 280, "pool_size": C.DB_POOL_SIZE, "max_overflow": C.DB_MAX_OVERFLOW, "pool_timeout": 30}),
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


class TenantViolation(RuntimeError):
    """محاولة كتابة سجل يخص مستأجراً/مؤسسة أخرى. لا تُنفَّذ الكتابة أبداً."""


@event.listens_for(TenantSession, "before_flush")
def _tenant_guard(session, _ctx, _instances):
    """حارس كتابة: جلسة مقيّدة بمستأجر لا تستطيع إضافة/تعديل سجل owner_id فيه لمستأجر آخر (حتى لو أخطأ الكود).
    owner_id=None مسموح (سجلات عامة مثل إشعار موجّه لمدير النظام). يُعطَّل بـ TENANT_STRICT=0."""
    t = session.tenant
    if t is None or not C.TENANT_STRICT:
        return
    for o in list(session.new) + list(session.dirty):
        if isinstance(o, HasOwner) and o.owner_id is not None and o.owner_id != t:
            raise TenantViolation(f"{type(o).__name__}: owner {o.owner_id} != tenant {t}")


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
    phone = Column(String(40), default="")                # بيانات الموظف (تُدخلها إدارة المؤسسة)
    job_title = Column(String(80), default="")
    emp_no = Column(String(30), default="")
    hired_on = Column(String(10), default="")
    gender = Column(String(8), default="")
    note = Column(String(300), default="")
    institution = Column(String(160), default="")
    verify_hash = Column(String(64), default="", index=True)
    verify_exp = Column(DateTime, nullable=True)
    reset_hash = Column(String(64), default="", index=True)         # استعادة كلمة السر (للمعيدين والدكاترة فقط)
    reset_exp = Column(DateTime, nullable=True)
    fp = Column(String(64), default="")                   # بصمة الجهاز التقريبية
    created_ip = Column(String(60), default="")
    institution_id = Column(Integer, index=True, nullable=True)   # المؤسسة التي يتبع لها (فارغ = معيد مستقل)
    inst_role = Column(String(20), default="")            # owner | admin | dept_head | staff | teacher | student | guardian
    must_change = Column(Integer, default=0)              # 1 = يُطلب من المستخدم تغيير كلمة سره عند أول دخول (حسابات الإضافة الجماعية)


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
    unit_id = Column(Integer, nullable=True, index=True)  # مؤسسات: وحدة (صف/فصل/حلقة…) صاحبة الحصة عبر الإنترنت؛ فارغ = النظام الفردي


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
    sort_order = Column(Integer, default=0)               # ترتيب يدوي (0 = بلا ترتيب → الأحدث أولاً)
    created_at = Column(DateTime, default=now)


class MaterialLike(HasOwner, Base):
    __tablename__ = "material_likes"
    __table_args__ = (UniqueConstraint("user_id", "material_id", name="uq_material_like"),)
    id = Column(Integer, primary_key=True)
    material_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    created_at = Column(DateTime, default=now)


class StudentEmail(HasOwner, Base):
    """بريد الطالب وحالة توثيقه. لا يُنقل إلى users.email إلا بعد نجاح التحقق. vemail فريد (NULL لغير الموثّق)."""
    __tablename__ = "student_emails"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    email = Column(String(190), default="")                 # البريد المرشّح قيد التحقق
    vemail = Column(String(190), unique=True, nullable=True)  # البريد الموثّق (فريد عبر المنصة)
    code_hash = Column(String(64), default="")
    link_hash = Column(String(64), default="", index=True)
    exp = Column(DateTime, nullable=True)
    attempts = Column(Integer, default=0)
    sent_at = Column(DateTime, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)


class RememberToken(HasOwner, Base):
    """رمز «تذكّر الجهاز»: نخزّن تجزئته فقط؛ الرمز الخام في Cookie HttpOnly. قابل للإبطال."""
    __tablename__ = "remember_tokens"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    token_hash = Column(String(64), unique=True, index=True)
    device_id = Column(String(64), default="")
    label = Column(String(120), default="")
    last_ip = Column(String(60), default="")
    created_at = Column(DateTime, default=now)
    last_used = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    revoked = Column(Integer, default=0)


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


class BulkJob(HasOwner, Base):                            # عملية إضافة جماعية: بيانات الدخول الأولية مشفّرة ومؤقتة (تُمسح عند الانتهاء)
    __tablename__ = "bulk_jobs"
    id = Column(String(24), primary_key=True)
    user_id = Column(Integer, index=True)                 # المعيد الذي أنشأها (وحده يصل إليها)
    idem = Column(String(64), index=True, default="")     # مفتاح منع التكرار عند إعادة الطلب
    batch_id = Column(Integer, nullable=True)
    group = Column(String(120), default="")
    count = Column(Integer, default=0)
    payload = Column(Text, default="")                    # AES-GCM: {rows:[{n,name,username,password}]}
    created_at = Column(DateTime, default=now)
    expires_at = Column(DateTime, nullable=True, index=True)
    __table_args__ = (UniqueConstraint("owner_id", "idem"),)


class BulkSend(HasOwner, Base):                           # سجل إرسال (واتساب/تيليجرام) وحالته الحقيقية، بلا أسرار
    __tablename__ = "bulk_sends"
    id = Column(Integer, primary_key=True)
    job_id = Column(String(24), index=True)
    user_id = Column(Integer, index=True)
    channel = Column(String(12))                          # whatsapp | telegram
    kind = Column(String(12), default="")                 # file | text
    target_key = Column(String(40), default="")           # teacher | s<رقم>
    target_mask = Column(String(40), default="")          # رقم مُخفى جزئياً للعرض
    status = Column(String(10), default="pending")        # pending | sent | failed | action
    error = Column(String(250), default="")
    provider_id = Column(String(80), default="")
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("job_id", "channel", "target_key"),)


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


class OAuthIdentity(Base):                                # هوية مزوّد خارجي مرتبطة بمستخدم (provider + sub ثابت لا يتغيّر ببريد الحساب)
    __tablename__ = "oauth_identities"
    id = Column(Integer, primary_key=True)
    provider = Column(String(12), index=True)
    sub = Column(String(190), index=True)
    user_id = Column(Integer, index=True)
    email = Column(String(190), default="")
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("provider", "sub"),)


class SyncBase(Base):                                     # آخر بصمة متفق عليها لكل سجل على الطرفين (أساس المزامنة الثلاثية، على اللابتوب فقط)
    __tablename__ = "sync_base"
    id = Column(Integer, primary_key=True)
    kind = Column(String(12), index=True)
    kh = Column(String(40), index=True)                   # sha1(kind|key)
    key = Column(Text)
    hl = Column(String(40), nullable=True)                # بصمة اللابتوب بعد آخر اتفاق
    hr = Column(String(40), nullable=True)                # بصمة السحابة بعد آخر اتفاق
    __table_args__ = (UniqueConstraint("kind", "kh"),)


class BackupLog(Base):                                    # سجل النسخ الاحتياطية وحالة التحقق من استعادتها
    __tablename__ = "backup_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now, index=True)
    kind = Column(String(10), default="daily")            # daily | weekly | monthly | manual
    name = Column(String(160), default="")
    size = Column(Integer, default=0)
    sha256 = Column(String(64), default="")
    rows = Column(Integer, default=0)
    ok = Column(Integer, default=0)
    verified = Column(Integer, default=0)                 # 1 = جُرّبت استعادتها فعلياً في قاعدة مؤقتة ونجحت
    dests = Column(Text, default="[]")                    # [{name, ok, error}] لكل وجهة
    detail = Column(String(300), default="")


class Notification(HasOwner, Base):                       # إشعارات داخل المنصة (جرس الإشعارات)
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    kind = Column(String(30), default="info")             # info | quiz | attendance | grade | support | system
    title = Column(String(160), default="")
    body = Column(String(500), default="")
    url = Column(String(200), default="")
    dedupe = Column(String(80), default="", index=True)   # يمنع تكرار الإشعار نفسه عند إعادة المحاولة
    created_at = Column(DateTime, default=now, index=True)
    read_at = Column(DateTime, nullable=True)


class SupportTicket(Base):                                # تذاكر الدعم: ترى المنصة كلها؛ والمستخدم يرى تذاكره فقط
    __tablename__ = "support_tickets"
    id = Column(Integer, primary_key=True)
    ref = Column(String(16), unique=True, index=True)     # رقم مرجعي مثل TTA-7F3K9Q
    user_id = Column(Integer, index=True)
    user_name = Column(String(120), default="")
    subject = Column(String(160), default="")
    category = Column(String(20), default="other")        # bug | account | quiz | attendance | billing | other
    priority = Column(String(8), default="normal")        # low | normal | high
    status = Column(String(12), default="new", index=True)  # new | open | waiting | solved | closed
    rating = Column(Integer, nullable=True)               # تقييم الدعم بعد الإغلاق 1-5
    created_at = Column(DateTime, default=now, index=True)
    updated_at = Column(DateTime, default=now)


class SupportReply(Base):
    __tablename__ = "support_replies"
    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, index=True)
    author_id = Column(Integer, index=True)
    author_name = Column(String(120), default="")
    is_staff = Column(Integer, default=0)
    is_internal = Column(Integer, default=0)              # ملاحظة داخلية لا يراها صاحب التذكرة
    body = Column(Text, default="")
    created_at = Column(DateTime, default=now)


class Institution(Base):                                  # سجل المؤسسات المعتمدة (عام؛ العزل يتم عبر institution_id/owner_id)
    __tablename__ = "institutions"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), default="")
    display_name = Column(String(120), default="")
    type = Column(String(12), default="school", index=True)   # school | university | college | institute | quran
    country = Column(String(60), default="")
    city = Column(String(80), default="")
    address = Column(String(250), default="")
    school_code = Column(String(30), default="", index=True)   # الرقم الرسمي لدى وزارة التربية
    governorate = Column(String(40), default="", index=True)   # المحافظة (من قائمة المحافظات)
    district = Column(String(80), default="", index=True)      # المديرية
    ownership = Column(String(12), default="public")           # public | private | community
    gender_type = Column(String(8), default="mixed")           # boys | girls | mixed
    shifts = Column(String(12), default="single")              # single | double
    working_days = Column(String(20), default="0,1,2,3,4")     # 0=السبت … 6=الجمعة
    periods_per_day = Column(Integer, default=6)
    results_published = Column(Integer, default=0)             # 1 = النتائج معتمدة ويراها الطالب وولي الأمر
    pass_mark = Column(Float, default=50)                      # درجة النجاح (% قابلة للتعديل)
    school_year = Column(String(9), default="")                # 2026-2027
    website = Column(String(200), default="")
    timezone = Column(String(40), default="")
    status = Column(String(12), default="active", index=True)  # active | suspended
    status_reason = Column(String(300), default="")
    admin_user_id = Column(Integer, nullable=True, index=True)
    plan_id = Column(Integer, nullable=True)
    settings = Column(Text, default="")                   # JSON: admissions_open, required_docs, min_docs ...
    lat = Column(Float, nullable=True)                    # موقع المؤسسة على الخريطة
    lng = Column(Float, nullable=True)
    logo_key = Column(String(120), default="")            # شعار المؤسسة (مفتاح تخزين عشوائي)
    banner_key = Column(String(120), default="")          # بنر الترويسة (يُطبع مع التقارير)
    brand = Column(Text, default="")                      # JSON: color, tagline, phone, print_footer, show_banner
    approved_by = Column(Integer, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)


class InstApplication(Base):                              # طلب تسجيل مؤسسة (عام بلا حساب؛ المتابعة برقم مرجعي + رمز سري)
    __tablename__ = "inst_applications"
    id = Column(Integer, primary_key=True)
    ref = Column(String(16), unique=True, index=True)
    code_hash = Column(String(64), default="")
    type = Column(String(12), default="school", index=True)
    name = Column(String(200), default="")
    display_name = Column(String(120), default="")
    country = Column(String(60), default="")
    city = Column(String(80), default="")
    address = Column(String(250), default="")
    website = Column(String(200), default="")
    contact_name = Column(String(120), default="")
    contact_title = Column(String(80), default="")
    email = Column(String(190), index=True, default="")
    phone = Column(String(40), default="")
    expected_students = Column(Integer, default=0)
    expected_staff = Column(Integer, default=0)
    plan_wanted = Column(String(40), default="")
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    status = Column(String(12), default="review", index=True)   # review | need_info | approved | rejected | cancelled
    review_notes = Column(String(600), default="")             # يراها مقدم الطلب (سبب الرفض/المطلوب استكماله)
    internal_notes = Column(Text, default="")                  # ملاحظات داخلية لا يراها مقدم الطلب
    need_fields = Column(String(300), default="")              # حقول طلبت الإدارة تعديلها (CSV)؛ فارغ = أي حقل
    warnings = Column(Text, default="")                        # تحذيرات الفحص المسبق التي تجاوزها المتقدم (تراها الإدارة)
    reviewed_by = Column(Integer, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    institution_id = Column(Integer, nullable=True)
    ip = Column(String(60), default="")
    created_at = Column(DateTime, default=now, index=True)
    updated_at = Column(DateTime, default=now)


class AppDocument(Base):                                  # وثائق الإثبات (مؤسسة/طالب) — تُخزَّن بمفاتيح عشوائية خاصة
    __tablename__ = "app_documents"
    id = Column(Integer, primary_key=True)
    scope = Column(String(8), default="inst", index=True)     # inst | student
    app_id = Column(Integer, index=True)
    doc_type = Column(String(30), default="proof")
    orig_name = Column(String(200), default="")
    mime = Column(String(60), default="")
    size = Column(Integer, default=0)
    sha256 = Column(String(64), default="")
    key = Column(String(80), default="")
    created_at = Column(DateTime, default=now)


class Invitation(Base):                                   # دعوة تفعيل مؤقتة (تُخزَّن بصمة الرمز لا الرمز)
    __tablename__ = "invitations"
    id = Column(Integer, primary_key=True)
    email = Column(String(190), default="")
    institution_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    inst_role = Column(String(20), default="owner")
    token_hash = Column(String(64), unique=True, index=True)
    expires_at = Column(DateTime)
    accepted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)


class OrgUnit(HasOwner, Base):                            # وحدة هيكلية عامة: مرحلة/صف/شعبة · كلية/قسم/تخصص/مستوى · برنامج/دفعة/حلقة
    __tablename__ = "org_units"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    kind = Column(String(16), index=True)
    name = Column(String(120), default="")
    code = Column(String(30), default="")
    parent_id = Column(Integer, nullable=True, index=True)
    path = Column(String(300), default="/", index=True)   # مسار مادّي "/1/5/9/" لاستعلام كل الأبناء ببادئة واحدة
    head_user_id = Column(Integer, nullable=True, index=True)
    status = Column(String(10), default="active")         # active | archived (لا حذف نهائي لبيانات أكاديمية)
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class UserUnit(HasOwner, Base):                           # عضوية مستخدم في وحدة (تحدد نطاقه)
    __tablename__ = "user_units"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)
    role = Column(String(10), default="member")           # member | head
    __table_args__ = (UniqueConstraint("user_id", "unit_id"),)


class OrgGrant(HasOwner, Base):                           # صلاحية ممنوحة من مدير أعلى (بنطاق وحدة اختيارياً وبمدة)
    __tablename__ = "org_grants"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    perm = Column(String(30), index=True)
    unit_id = Column(Integer, nullable=True)              # فارغ = على مستوى المؤسسة (يمنحه المدير/الأعلى فقط)
    granted_by = Column(Integer)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)


class StudentApplication(HasOwner, Base):                 # طلب التحاق طالب بمؤسسة (يقدَّم بلا حساب؛ يُراجعه المخوَّلون داخل المؤسسة فقط)
    __tablename__ = "student_applications"
    id = Column(Integer, primary_key=True)
    ref = Column(String(16), unique=True, index=True)
    code_hash = Column(String(64), default="")
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, nullable=True, index=True)  # الصف/التخصص/البرنامج/المسار المطلوب
    name = Column(String(120), default="")
    email = Column(String(190), default="", index=True)
    phone = Column(String(40), default="")
    guardian_name = Column(String(120), default="")
    guardian_phone = Column(String(40), default="")
    previous = Column(String(200), default="")            # المدرسة/الجامعة السابقة
    details = Column(Text, default="")                    # JSON: الحقول الإضافية التي طلبتها المؤسسة + إجابات أسئلتها
    notes = Column(String(500), default="")
    status = Column(String(12), default="review", index=True)   # review | need_info | approved | rejected
    review_notes = Column(String(600), default="")
    internal_notes = Column(Text, default="")
    reviewed_by = Column(Integer, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    user_id = Column(Integer, nullable=True)
    ip = Column(String(60), default="")
    created_at = Column(DateTime, default=now, index=True)
    updated_at = Column(DateTime, default=now)


class AcademicTerm(HasOwner, Base):                       # العام/الفصل الدراسي
    __tablename__ = "academic_terms"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    name = Column(String(80), default="")
    kind = Column(String(8), default="year")              # year | term
    parent_id = Column(Integer, nullable=True)
    starts = Column(String(10), default="")               # YYYY-MM-DD
    ends = Column(String(10), default="")
    is_current = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class QuranLog(HasOwner, Base):                           # متابعة الحفظ والمراجعة في مدارس التحفيظ
    __tablename__ = "quran_logs"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    unit_id = Column(Integer, nullable=True)
    teacher_id = Column(Integer)
    kind = Column(String(8), default="hifz")              # hifz | muraja | talqin
    surah = Column(Integer, default=1)
    from_ayah = Column(Integer, default=1)
    to_ayah = Column(Integer, default=1)
    rating = Column(Integer, default=0)                   # 0-5
    note = Column(String(300), default="")
    on_date = Column(String(10), default="", index=True)
    created_at = Column(DateTime, default=now)


class Plan(Base):                                         # باقة اشتراك (تُدار كلها من الإدارة العامة)
    __tablename__ = "plans"
    id = Column(Integer, primary_key=True)
    key = Column(String(40), unique=True, index=True)
    name = Column(String(100), default="")
    description = Column(String(400), default="")
    audience = Column(String(12), default="individual", index=True)   # individual | institution
    price = Column(Integer, default=0)                    # بأصغر وحدة للعملة (سنت/هللة): 1999 = 19.99
    currency = Column(String(3), default="USD")
    period = Column(String(8), default="month")           # month | year | free | lifetime
    trial_days = Column(Integer, default=0)
    limits = Column(Text, default="{}")                   # JSON: students, staff, units, quizzes (فارغ/غير موجود = بلا حد)
    features = Column(Text, default="[]")                 # JSON: قائمة نصوص تُعرض للعميل
    status = Column(String(10), default="active")         # active | hidden | archived
    sort = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id = Column(Integer, primary_key=True)
    owner_type = Column(String(12), index=True)           # user | institution
    owner_id = Column(Integer, index=True)
    plan_id = Column(Integer, index=True)
    pending_plan_id = Column(Integer, nullable=True)      # تخفيض يُطبَّق عند نهاية الفترة
    status = Column(String(12), default="active", index=True)   # incomplete | trialing | active | past_due | expired | canceled
    starts_at = Column(DateTime, default=now)
    ends_at = Column(DateTime, nullable=True, index=True)
    trial_used = Column(Integer, default=0)
    auto_renew = Column(Integer, default=1)
    canceled_at = Column(DateTime, nullable=True)
    note = Column(String(200), default="")
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class Invoice(Base):
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True)
    number = Column(String(20), unique=True, index=True)
    subscription_id = Column(Integer, index=True)
    owner_type = Column(String(12), index=True)
    owner_id = Column(Integer, index=True)
    plan_id = Column(Integer)
    amount = Column(Integer, default=0)                   # الإجمالي المستحق بعد الخصم والضريبة (أصغر وحدة)
    subtotal = Column(Integer, default=0)
    discount = Column(Integer, default=0)
    tax = Column(Integer, default=0)
    currency = Column(String(3), default="USD")
    coupon_id = Column(Integer, nullable=True)
    status = Column(String(10), default="open", index=True)    # open | paid | void | refunded
    description = Column(String(200), default="")
    issued_at = Column(DateTime, default=now)
    due_at = Column(DateTime, nullable=True)
    paid_at = Column(DateTime, nullable=True)
    period_days = Column(Integer, default=30)


class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, index=True)
    provider = Column(String(20), default="manual", index=True)
    reference = Column(String(120), default="")
    amount = Column(Integer, default=0)
    currency = Column(String(3), default="USD")
    status = Column(String(10), default="pending", index=True)  # pending | succeeded | failed | refunded
    note = Column(String(300), default="")
    submitted_by = Column(Integer, nullable=True)
    verified_by = Column(Integer, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("provider", "reference"),)


class Coupon(Base):
    __tablename__ = "coupons"
    id = Column(Integer, primary_key=True)
    code = Column(String(40), unique=True, index=True)
    kind = Column(String(8), default="percent")           # percent | fixed
    value = Column(Integer, default=0)                    # نسبة (0-100) أو مبلغ ثابت بأصغر وحدة
    currency = Column(String(3), default="")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    usage_limit = Column(Integer, default=0)              # 0 = بلا حد
    used_count = Column(Integer, default=0)
    plan_keys = Column(String(300), default="")           # فارغ = كل الباقات
    status = Column(String(8), default="active")
    created_at = Column(DateTime, default=now)


class WebhookEvent(Base):                                 # يمنع معالجة الحدث نفسه مرتين
    __tablename__ = "webhook_events"
    id = Column(Integer, primary_key=True)
    provider = Column(String(20))
    event_id = Column(String(120))
    kind = Column(String(60), default="")
    outcome = Column(String(120), default="")
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("provider", "event_id"),)


class TenantBackup(Base):                                 # نسخة احتياطية لمستأجر واحد (معيد مستقل أو مؤسسة أو نطاق وحدة منها)
    __tablename__ = "tenant_backups"
    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, index=True)                # المستأجر (حساب المعيد/مالك المؤسسة)
    institution_id = Column(Integer, nullable=True, index=True)
    scope_units = Column(Text, default="")                # "" = كامل المستأجر؛ وإلا JSON لمعرّفات الوحدات (نسخة بنطاق)
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now, index=True)
    kind = Column(String(8), default="manual")            # manual | auto | safety
    status = Column(String(8), default="queued")          # queued | running | ok | failed
    name = Column(String(160), default="")                # اسم الملف في وجهات التخزين
    size = Column(Integer, default=0)
    sha256 = Column(String(64), default="")
    counts = Column(Text, default="{}")
    with_files = Column(Integer, default=0)
    note = Column(String(200), default="")
    detail = Column(String(300), default="")
    restore_state = Column(String(8), default="")         # "" | running | ok | failed
    restore_at = Column(DateTime, nullable=True)
    restore_by = Column(Integer, nullable=True)
    restore_detail = Column(String(400), default="")


class ChatRoom(HasOwner, Base):                           # غرفة دردشة داخل مؤسسة (موظفين/أولياء أمور/مخصصة)
    __tablename__ = "chat_rooms"
    __table_args__ = (UniqueConstraint("institution_id", "slug", name="uq_chat_room_slug"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    slug = Column(String(40), default="")                 # staff | guardians | c-xxxx
    kind = Column(String(10), default="custom")           # staff | guardians | custom
    name = Column(String(80), default="")
    roles = Column(String(120), default="")               # أدوار المؤسسة المسموح لها (CSV)
    unit_id = Column(Integer, nullable=True)              # تقييد بوحدة (وأبنائها) إن لزم
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    archived = Column(Integer, default=0)


class ChatMessage(HasOwner, Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    room_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    body = Column(Text, default="")
    created_at = Column(DateTime, default=now)
    deleted = Column(Integer, default=0)
    kind = Column(String(8), default="text")              # text | image | file | voice
    att_key = Column(String(80), default="")              # مفتاح الملف في التخزين
    att_name = Column(String(120), default="")
    att_mime = Column(String(60), default="")
    att_size = Column(Integer, default=0)


class ChatRead(Base):                                     # آخر رسالة قرأها المستخدم في الغرفة
    __tablename__ = "chat_reads"
    __table_args__ = (UniqueConstraint("room_id", "user_id", name="uq_chat_read"),)
    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    last_id = Column(Integer, default=0)


class InstAttendance(HasOwner, Base):                     # تحضير طالب في وحدة ليوم معيّن (مؤسسات)
    __tablename__ = "inst_attendance"
    __table_args__ = (UniqueConstraint("unit_id", "student_id", "day", name="uq_inst_att"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    day = Column(String(10), index=True)                  # YYYY-MM-DD
    status = Column(String(8), default="present")         # present | absent | late | excused
    note = Column(String(200), default="")
    by = Column(Integer, nullable=True)
    updated_at = Column(DateTime, default=now)


class Assessment(HasOwner, Base):                         # اختبار/واجب/نشاط لوحدة (مؤسسات)
    __tablename__ = "assessments"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)
    title = Column(String(120), default="")
    kind = Column(String(10), default="quiz")             # quiz | homework | midterm | final | activity | oral
    max_score = Column(Float, default=100)
    weight = Column(Float, default=0)                     # وزن اختياري في المجموع (0 = يُحسب بالدرجة الخام)
    on_date = Column(String(10), default="")
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    published = Column(Integer, default=0)                # 1 = يرى الطالب درجته


class Grade(HasOwner, Base):
    __tablename__ = "grades"
    __table_args__ = (UniqueConstraint("assessment_id", "student_id", name="uq_grade"),)
    id = Column(Integer, primary_key=True)
    assessment_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    score = Column(Float, nullable=True)
    note = Column(String(200), default="")
    by = Column(Integer, nullable=True)
    updated_at = Column(DateTime, default=now)


class UnitPost(HasOwner, Base):                           # محتوى/إعلان/رابط لوحدة (يراه طلابها)
    __tablename__ = "unit_posts"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)
    kind = Column(String(10), default="notice")           # notice | link | lesson | homework
    title = Column(String(140), default="")
    body = Column(Text, default="")
    url = Column(String(500), default="")
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    deleted = Column(Integer, default=0)


class SchemaMigration(Base):                              # سجل ترحيلات المخطط المنفَّذة (لا تُنفَّذ خطوة مرتين)
    __tablename__ = "schema_migrations"
    version = Column(Integer, primary_key=True, autoincrement=False)
    name = Column(String(120), default="")
    applied_at = Column(DateTime, default=now)



# ───────────────────────── وحدة المدرسة (المقررات، الجدول، النتائج، ملف الطالب، السلوك، الكادر)
class SchoolSubject(HasOwner, Base):                      # مقرر دراسي لصف (وبمسار اختياري للثانوي)
    __tablename__ = "school_subjects"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)                 # وحدة الصف (grade)
    name = Column(String(80), default="")
    track = Column(String(10), default="")                # "" عام | science | arts
    periods = Column(Integer, default=2)                  # حصص أسبوعية
    max_score = Column(Float, default=100)
    sort = Column(Integer, default=0)
    status = Column(String(10), default="active")


class TeachingAssignment(HasOwner, Base):                 # إسناد معلم لمقرر في شعبة
    __tablename__ = "teaching_assignments"
    __table_args__ = (UniqueConstraint("subject_id", "unit_id", name="uq_teach_assign"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    subject_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)                 # الشعبة
    teacher_id = Column(Integer, index=True)


class TimetableSlot(HasOwner, Base):
    __tablename__ = "timetable_slots"
    __table_args__ = (UniqueConstraint("unit_id", "day", "period", name="uq_tt_unit_slot"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)                 # الشعبة
    day = Column(Integer, default=0)
    period = Column(Integer, default=1)
    subject_id = Column(Integer, nullable=True)
    teacher_id = Column(Integer, nullable=True, index=True)
    room = Column(String(30), default="")


class ResultEntry(HasOwner, Base):                        # درجة طالب في مقرر لفصل دراسي
    __tablename__ = "result_entries"
    __table_args__ = (UniqueConstraint("student_id", "subject_id", "year", "term", name="uq_result"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    subject_id = Column(Integer, index=True)
    unit_id = Column(Integer, index=True)                 # شعبة الطالب وقت الإدخال
    year = Column(String(9), default="")
    term = Column(String(4), default="t1")                # t1 | t2
    work = Column(Float, nullable=True)                   # أعمال الفصل (من 40 افتراضياً)
    exam = Column(Float, nullable=True)                   # الامتحان (من 60 افتراضياً)
    by = Column(Integer, nullable=True)
    at = Column(DateTime, default=now)


class StudentProfile(HasOwner, Base):                     # ملف الطالب الرسمي
    __tablename__ = "student_profiles"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True, unique=True)
    reg_no = Column(String(30), default="")               # رقم القيد
    birth_date = Column(String(10), default="")
    birth_place = Column(String(80), default="")
    nationality = Column(String(40), default="")
    address = Column(String(200), default="")
    guardian_name = Column(String(100), default="")
    guardian_phone = Column(String(30), default="")
    prev_school = Column(String(120), default="")
    enrolled_on = Column(String(10), default="")
    status = Column(String(12), default="active", index=True)   # active | transferred | withdrawn | graduated
    status_on = Column(String(10), default="")
    status_note = Column(String(200), default="")
    health_note = Column(String(300), default="")
    special_need = Column(Integer, default=0)
    displaced = Column(Integer, default=0)                # نازح
    updated_at = Column(DateTime, default=now)


class Guardianship(HasOwner, Base):                       # ربط ولي أمر بطالب
    __tablename__ = "guardianships"
    __table_args__ = (UniqueConstraint("guardian_id", "student_id", name="uq_guardianship"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    guardian_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    relation = Column(String(20), default="father")


class BehaviorRecord(HasOwner, Base):
    __tablename__ = "behavior_records"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    student_id = Column(Integer, index=True)
    on_date = Column(String(10), default="")
    kind = Column(String(10), default="note")             # positive | violation | note
    title = Column(String(120), default="")
    action = Column(String(160), default="")              # الإجراء المتخذ
    by = Column(Integer, nullable=True)
    at = Column(DateTime, default=now)


class StaffRecord(HasOwner, Base):                        # ملف موظف/معلم
    __tablename__ = "staff_records"
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True, unique=True)
    qualification = Column(String(80), default="")
    specialization = Column(String(80), default="")
    category = Column(String(12), default="permanent")    # permanent | contract | volunteer
    job = Column(String(60), default="")
    weekly_load = Column(Integer, default=0)


class StaffAttendance(HasOwner, Base):
    __tablename__ = "staff_attendance"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_staff_att"),)
    id = Column(Integer, primary_key=True)
    institution_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    day = Column(String(10), index=True)
    status = Column(String(10), default="present")        # present | absent | late | excused
    by = Column(Integer, nullable=True)


class OversightScope(Base):                               # حساب إشراف وطني: وزارة | محافظة | مديرية (قراءة مجمّعة فقط)
    __tablename__ = "oversight_scopes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, unique=True)
    level = Column(String(12), default="district")        # ministry | governorate | district
    governorate = Column(String(40), default="")
    district = Column(String(80), default="")
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)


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


# ───────── مساعد المنصة الذكي (app/ai + app/routers/assistant.py) ─────────
class AiSource(Base):                                     # مصدر معرفة: يُفهرس عند الطلب؛ المسودة والمعطّل لا يُسترجعان
    __tablename__ = "ai_sources"
    id = Column(Integer, primary_key=True)
    skey = Column(String(60), unique=True, index=True)    # مفتاح ثابت للمقالات المدمجة؛ للمضاف يدوياً: u-<hex>
    kind = Column(String(14), default="guide")            # guide | procedure | troubleshoot | policy | faq | page
    title = Column(String(160), default="")
    body = Column(Text, default="")
    keywords = Column(String(400), default="")
    roles = Column(String(80), default="all")             # all | student,teacher,org,super,visitor
    url = Column(String(200), default="")                 # رابط داخلي من خريطة الصفحات فقط
    status = Column(String(10), default="published")      # published | draft | disabled
    origin = Column(String(8), default="builtin")         # builtin | admin
    confidentiality = Column(String(10), default="public")
    version = Column(Integer, default=1)
    updated_at = Column(DateTime, default=now)
    updated_by = Column(String(80), default="")


class AiConv(Base):                                       # محادثات خاصة بصاحبها
    __tablename__ = "ai_convs"
    id = Column(Integer, primary_key=True)
    uid = Column(String(32), unique=True, index=True)
    user_id = Column(Integer, index=True)
    title = Column(String(120), default="")
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now, index=True)


class AiMsg(Base):
    __tablename__ = "ai_msgs"
    id = Column(Integer, primary_key=True)
    conv_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    who = Column(String(10), default="user")              # user | assistant
    text = Column(Text, default="")
    meta = Column(Text, default="{}")                     # مصادر/روابط/نمط/لغة/زمن/مزود/unanswered (لا صور)
    feedback = Column(Integer, default=0)                 # 1 مفيدة | -1 غير مفيدة
    fb_reason = Column(String(40), default="")
    reported = Column(Integer, default=0)                 # أبلغ صاحبها بخطأ: وحدها ما يراه المسؤول
    report_note = Column(String(300), default="")
    created_at = Column(DateTime, default=now, index=True)


class AiAction(Base):                                     # إجراء إصلاح مقترح: لا يُنفَّذ إلا بنقرة موافقة صريحة من صاحبه
    __tablename__ = "ai_actions"
    id = Column(Integer, primary_key=True)
    token = Column(String(40), unique=True, index=True)
    user_id = Column(Integer, index=True)
    conv_id = Column(Integer, nullable=True)
    kind = Column(String(30))
    params = Column(Text, default="{}")
    status = Column(String(10), default="pending")        # pending | done | failed | cancelled
    result = Column(String(400), default="")
    created_at = Column(DateTime, default=now)
    done_at = Column(DateTime, nullable=True)


# ───────── الملف الشخصي (صورة + نبذة) ─────────
class Profile(HasOwner, Base):
    __tablename__ = "profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    bio = Column(String(300), default="")
    avatar = Column(String(120), default="")               # اسم الملف في التخزين (فارغ = بلا صورة)
    hidden = Column(Integer, default=0)                    # 1 = لا يظهر لزملائه في البحث
    updated_at = Column(DateTime, default=now)


# ───────── إشعارات الجوال (Web Push) ─────────
class PushSub(HasOwner, Base):
    __tablename__ = "push_subs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    endpoint = Column(String(600), unique=True, index=True)
    p256dh = Column(String(200), default="")
    auth = Column(String(80), default="")
    ua = Column(String(160), default="")
    created_at = Column(DateTime, default=now)


class FcmToken(HasOwner, Base):
    """رمز جهاز FCM (تطبيق الجوال). يُربط بالمستخدم الحالي ويُفكّ عند تسجيل الخروج."""
    __tablename__ = "fcm_tokens"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    token = Column(String(400), unique=True, index=True)
    platform = Column(String(16), default="")
    created_at = Column(DateTime, default=now)


# ───────── التواصل الاجتماعي (v10.4): صداقة • محادثات • مجموعات • مجتمع • محادثة المعيد ─────────
class Friendship(HasOwner, Base):
    __tablename__ = "soc_friends"
    id = Column(Integer, primary_key=True)
    pair = Column(String(24), unique=True, index=True)       # "الأصغر-الأكبر": يمنع تكرار الطلب ولو متبادلاً
    a_id = Column(Integer, index=True)                        # المرسل
    b_id = Column(Integer, index=True)                        # المستلم
    status = Column(String(10), default="pending")            # pending | accepted | declined | canceled
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class UserBlock(HasOwner, Base):
    __tablename__ = "soc_blocks"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    blocked_id = Column(Integer, index=True)
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("user_id", "blocked_id"),)


class SocPref(HasOwner, Base):
    __tablename__ = "soc_prefs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    req_from = Column(String(6), default="all")               # all | none  (من يستطيع إرسال طلب صداقة لي)
    msg_from = Column(String(8), default="friends")           # friends | none (من يستطيع مراسلتي)


class SocChat(HasOwner, Base):
    __tablename__ = "soc_chats"
    id = Column(Integer, primary_key=True)
    kind = Column(String(10), index=True)                     # dm | group | teacher | community
    pair = Column(String(30), unique=True, index=True, nullable=True)   # dm:الأصغر-الأكبر • t:رقم_الطالب
    title = Column(String(60), default="")
    descr = Column(String(300), default="")
    privacy = Column(String(8), default="public")             # للمجموعات: public | invite | private
    send_perm = Column(String(6), default="all")              # all | mods
    allow_links = Column(Integer, default=1)
    created_by = Column(Integer, index=True, nullable=True)
    disabled = Column(Integer, default=0)
    pinned_id = Column(Integer, default=0)
    status = Column(String(10), default="new")                # لمحادثة المعيد: new | replying | answered | closed
    staff_read_id = Column(Integer, default=0)                # آخر رسالة طالب قرأها المعيد
    archived = Column(Integer, default=0)                     # أرشفة المعيد لمحادثة الطالب
    created_at = Column(DateTime, default=now)
    last_at = Column(DateTime, default=now, index=True)


class SocMember(HasOwner, Base):
    __tablename__ = "soc_members"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    role = Column(String(8), default="member")                # owner | mod | member | pending (طلب انضمام)
    muted = Column(Integer, default=0)
    banned = Column(Integer, default=0)
    archived = Column(Integer, default=0)
    last_read_id = Column(Integer, default=0)
    joined_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("chat_id", "user_id"),)


class SocMsg(HasOwner, Base):
    __tablename__ = "soc_msgs"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, index=True)
    sender_id = Column(Integer, index=True)
    body = Column(Text, default="")
    client_id = Column(String(40), default="")                # يمنع تكرار الرسالة عند إعادة الإرسال
    deleted = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    __table_args__ = (Index("ix_soc_msgs_chat_id_id", "chat_id", "id"),)


class SocReport(HasOwner, Base):
    __tablename__ = "soc_reports"
    id = Column(Integer, primary_key=True)
    kind = Column(String(8))                                  # message | user | group
    ref_id = Column(Integer, index=True)
    chat_id = Column(Integer, nullable=True)
    reporter_id = Column(Integer, index=True)
    reason = Column(String(300), default="")
    status = Column(String(10), default="open", index=True)   # open | resolved | dismissed
    handled_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)


class SocLog(HasOwner, Base):                                 # سجل تغييرات إشراف المجموعات (بلا محتوى رسائل)
    __tablename__ = "soc_log"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, index=True)
    actor_id = Column(Integer)
    action = Column(String(20))
    target_id = Column(Integer, nullable=True)
    detail = Column(String(200), default="")
    at = Column(DateTime, default=now)


# ───────── الجنس والمرفقات (v10.4.1) — جداول جديدة بدل أعمدة (create_all لا يضيف أعمدة لجداول قائمة) ─────────
class GenderRec(HasOwner, Base):
    __tablename__ = "user_gender"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    gender = Column(String(1))                                # m (ذكر) | f (أنثى)؛ لا سجل = غير محدد
    set_by = Column(Integer, nullable=True)                   # المعيد الذي حدّده (الطالب لا يغيّر جنسه بنفسه)
    updated_at = Column(DateTime, default=now)


class SocChatMeta(HasOwner, Base):
    __tablename__ = "soc_chat_meta"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, unique=True, index=True)
    gender = Column(String(1), default="x")                   # m مجموعة شباب | f مجموعة بنات | x مختلطة


class SocChatStyle(HasOwner, Base):
    __tablename__ = "soc_chat_style"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, unique=True, index=True)
    bg = Column(String(16), default="")                       # اسم خلفية جاهزة من قائمة ثابتة (لا رفع ملفات)


class SocSaved(HasOwner, Base):
    __tablename__ = "soc_saved"
    __table_args__ = (UniqueConstraint("user_id", "msg_id", name="uq_soc_saved"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    msg_id = Column(Integer, index=True)
    created_at = Column(DateTime, default=now)


class SocAttach(HasOwner, Base):
    __tablename__ = "soc_attach"
    id = Column(Integer, primary_key=True)
    msg_id = Column(Integer, unique=True, index=True)
    chat_id = Column(Integer, index=True)
    kind = Column(String(6))                                  # image | audio
    name = Column(String(120))                                # مفتاح التخزين (لا يُكشف للعميل)
    mime = Column(String(40))
    size = Column(Integer, default=0)
    dur = Column(Integer, default=0)                          # ثوانٍ للصوت


class SocUpload(HasOwner, Base):
    """جلسة رفع مجزأ (فيديو/مستند): تُستكمل بعد الانقطاع. الأجزاء في التخزين، وتُجمَّع وتُفحص عند الإنهاء فقط."""
    __tablename__ = "soc_uploads"
    id = Column(Integer, primary_key=True)
    token = Column(String(40), unique=True, index=True)
    user_id = Column(Integer, index=True)
    chat_id = Column(Integer, index=True)
    kind = Column(String(6))                                  # video | file
    name = Column(String(200), default="")
    size = Column(Integer, default=0)
    total = Column(Integer, default=0)
    chunk = Column(Integer, default=0)
    parts = Column(Text, default="")                          # أرقام الأجزاء المستلمة (للمعلومية؛ الإنهاء يتحقق من التخزين نفسه)
    dur = Column(Integer, default=0)
    caption = Column(Text, default="")
    client_id = Column(String(40), default="", index=True)
    thumb = Column(String(120), default="")
    status = Column(String(10), default="uploading")          # uploading | done
    msg_id = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class SocAttachMeta(HasOwner, Base):
    """بيانات إضافية للمرفقات (اسم الملف الأصلي، الامتداد، الغلاف). جدول مستقل كي لا نعدّل soc_attach."""
    __tablename__ = "soc_attach_meta"
    id = Column(Integer, primary_key=True)
    attach_id = Column(Integer, unique=True, index=True)
    orig_name = Column(String(200), default="")
    ext = Column(String(8), default="")
    thumb_name = Column(String(120), default="")
    quality = Column(String(8), default="orig")
    status = Column(String(10), default="ready")


class SocMsgExt(HasOwner, Base):
    """امتداد الرسالة (رد/تعديل) — جدول مستقل كي لا نعدّل soc_msgs."""
    __tablename__ = "soc_msg_ext"
    id = Column(Integer, primary_key=True)
    msg_id = Column(Integer, unique=True, index=True)
    chat_id = Column(Integer, index=True)
    reply_to = Column(Integer, default=0)
    edited_at = Column(DateTime, nullable=True)


class SocReact(HasOwner, Base):
    """تفاعل واحد لكل مستخدم على الرسالة (إيموجي من قائمة ثابتة)."""
    __tablename__ = "soc_reacts"
    __table_args__ = (UniqueConstraint("msg_id", "user_id", name="uq_soc_react"),)
    id = Column(Integer, primary_key=True)
    msg_id = Column(Integer, index=True)
    chat_id = Column(Integer, index=True)
    user_id = Column(Integer, index=True)
    emoji = Column(String(8))


class SocChatPref(HasOwner, Base):
    """تفضيلات المستخدم الخاصة بمحادثة: تثبيت/أرشفة/خلفية شخصية (لا تؤثر على الآخرين)."""
    __tablename__ = "soc_chat_pref"
    __table_args__ = (UniqueConstraint("user_id", "chat_id", name="uq_soc_chat_pref"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    chat_id = Column(Integer, index=True)
    pinned = Column(Integer, default=0)
    pinned_at = Column(DateTime, nullable=True)
    archived = Column(Integer, default=0)
    bg = Column(String(16), default="")


class SocInvite(HasOwner, Base):
    """رابط دعوة لمجموعة: ينتهي بوقت و/أو عدد استخدامات، ويمكن إبطاله. الانضمام عبره يمرّ بكل فحوص الجنس والعدد والحظر."""
    __tablename__ = "soc_invites"
    id = Column(Integer, primary_key=True)
    token = Column(String(40), unique=True, index=True)
    chat_id = Column(Integer, index=True)
    created_by = Column(Integer, index=True)
    expires_at = Column(DateTime, nullable=True)
    max_uses = Column(Integer, default=0)                     # 0 = بلا حد
    uses = Column(Integer, default=0)
    revoked = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class SocGroupPerm(HasOwner, Base):
    """صلاحيات تفصيلية للمجموعة (تقييدية فقط): من يرسل الوسائط/الصوت ومن ينشئ روابط الدعوة."""
    __tablename__ = "soc_group_perm"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, unique=True, index=True)
    media = Column(String(5), default="all")                  # all | mods
    voice = Column(String(5), default="all")
    invite = Column(String(5), default="mods")


class SocMuteUntil(HasOwner, Base):
    """كتم بمدة: عند انتهاء الوقت يُلغى الكتم تلقائياً (until فارغ = دائم)."""
    __tablename__ = "soc_mute_until"
    __table_args__ = (UniqueConstraint("user_id", "chat_id", name="uq_soc_mute_until"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    chat_id = Column(Integer, index=True)
    until = Column(DateTime, nullable=True)


class SocNotifPref(HasOwner, Base):
    """إعدادات إشعارات التواصل لكل نوع (1 = مفعّل)."""
    __tablename__ = "soc_notif_pref"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    dm = Column(Integer, default=1)
    group = Column(Integer, default=1)
    teacher = Column(Integer, default=1)
    req = Column(Integer, default=1)


class SocChannel(HasOwner, Base):
    """قناة بث: مجموعة (SocChat kind=group) مُعلَّمة هنا. المعيد/المشرفون ينشرون والمشتركون يقرؤون ويتفاعلون فقط، وقائمة المشتركين مخفية عن المشتركين."""
    __tablename__ = "soc_channels"
    id = Column(Integer, primary_key=True)
    chat_id = Column(Integer, unique=True, index=True)


class SocStory(HasOwner, Base):
    """قصة تنتهي تلقائياً (افتراضي 24 ساعة). نص بخلفية لونية أو صورة (مفتاح التخزين لا يُكشف للعميل)."""
    __tablename__ = "soc_stories"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    kind = Column(String(5))                                  # text | image
    body = Column(String(400), default="")
    bg = Column(String(8), default="")
    name = Column(String(120), default="")
    size = Column(Integer, default=0)
    created_at = Column(DateTime, default=now, index=True)
    expires_at = Column(DateTime, index=True)


class SocStoryView(HasOwner, Base):
    __tablename__ = "soc_story_views"
    __table_args__ = (UniqueConstraint("story_id", "viewer_id", name="uq_soc_story_view"),)
    id = Column(Integer, primary_key=True)
    story_id = Column(Integer, index=True)
    viewer_id = Column(Integer, index=True)
    at = Column(DateTime, default=now)


class SocPrivacy(HasOwner, Base):
    """خصوصية التواصل: من يرى «آخر ظهور/متصل الآن»، وإيصالات القراءة (تبادلية: من أوقفها لا يرى إيصالات غيره)."""
    __tablename__ = "soc_privacy"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    last_seen = Column(String(6), default="peers")             # peers (من أراسلهم في الخاص) | none
    receipts = Column(Integer, default=1)


class UserSeen(HasOwner, Base):                               # آخر ظهور للمستخدم (يُحدَّث كل ≥5 دقائق لتخفيف الكتابة)
    __tablename__ = "user_seen"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    at = Column(DateTime, default=now, index=True)


class UsernameChange(HasOwner, Base):                         # سجل تغييرات اسم المستخدم (للحد: مرتان بفاصل 14 يوماً)
    __tablename__ = "username_changes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    old = Column(String(64))
    new = Column(String(64))
    at = Column(DateTime, default=now)

class Banner(HasOwner, Base):
    """بانر ترويجي للمعيد (عدة بنرات). الصورة في التخزين باسم banner_{tenant}_*."""
    __tablename__ = "banners"
    id = Column(Integer, primary_key=True)
    title = Column(String(120), default="")
    descr = Column(String(300), default="")
    image = Column(String(120), default="")
    alt = Column(String(120), default="")
    link = Column(String(600), default="")
    start_at = Column(DateTime, nullable=True)
    end_at = Column(DateTime, nullable=True)
    status = Column(String(12), default="draft", index=True)          # published | paused | draft
    sort_order = Column(Integer, default=0, index=True)
    size = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class PromoVideo(HasOwner, Base):
    """فيديو ترويجي واحد لكل معيد: ملف مرفوع (mp4/webm) أو رابط يوتيوب/فيميو."""
    __tablename__ = "promo_videos"
    id = Column(Integer, primary_key=True)
    kind = Column(String(10), default="upload")                       # upload | youtube | vimeo
    title = Column(String(120), default="")
    url = Column(String(600), default="")
    ref = Column(String(40), default="")                              # معرّف يوتيوب/فيميو
    file = Column(String(120), default="")
    cover = Column(String(120), default="")
    ext = Column(String(5), default="")
    size = Column(Integer, default=0)
    dur = Column(Integer, default=0)                                  # ثوانٍ، يُبلِّغ بها المتصفح (لا يتحقق منها الخادم)
    status = Column(String(12), default="published")
    created_at = Column(DateTime, default=now)


class UserPref(HasOwner, Base):
    """تفضيلات العرض لكل حساب (قالب عرض المواد...)."""
    __tablename__ = "user_prefs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    mat_tpl = Column(String(10), default="cards")                     # cards (الحالي) | list
    updated_at = Column(DateTime, default=now)


class AppWaitlist(Base):
    """من طلب إشعاره عند جاهزية تطبيق الجوال. جدول عام (ليس لمعيد بعينه)؛ يراه مدير المنصة فقط."""
    __tablename__ = "app_waitlist"
    id = Column(Integer, primary_key=True)
    email = Column(String(254), unique=True, index=True)
    user_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=now)
    notified_at = Column(DateTime, nullable=True)


class AiRequestLog(Base):
    """سجل محاولات النماذج (بلا أي محتوى رسائل أو هوية مستخدم): النموذج، النجاح، الزمن، نوع الخطأ، موضع التحويل."""
    __tablename__ = "ai_request_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now, index=True)
    model = Column(String(100), index=True)
    ok = Column(Integer, default=0)
    ms = Column(Integer, default=0)
    kind = Column(String(10), default="")
    pos = Column(Integer, default=0)                                  # 0 = النموذج الأساسي، >0 = احتياطي
    vision = Column(Integer, default=0)
    all_failed = Column(Integer, default=0)


class TelegramLink(Base):                                 # ربط حساب منصة بمحادثة تيليجرام خاصة (واحد لواحد)
    __tablename__ = "telegram_links"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, index=True)
    chat_id = Column(String(24), unique=True, index=True)
    conv_uid = Column(String(32), default="")             # محادثة المساعد الجارية (/reset تفرّغها)
    created_at = Column(DateTime, default=now)
    last_at = Column(DateTime, default=now)


class TelegramLinkToken(Base):                            # رمز ربط لمرة واحدة؛ تُخزَّن تجزئته فقط
    __tablename__ = "telegram_link_tokens"
    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), unique=True, index=True)
    user_id = Column(Integer, index=True)
    expires_at = Column(DateTime)
    used_at = Column(DateTime, nullable=True)


class MaterialFav(HasOwner, Base):                        # المفضلة: مادة (ملف/فيديو/رابط) يحفظها الطالب لنفسه
    __tablename__ = "material_favs"
    __table_args__ = (UniqueConstraint("user_id", "material_id", name="uq_material_fav"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    material_id = Column(Integer, index=True)
    created_at = Column(DateTime, default=now)
