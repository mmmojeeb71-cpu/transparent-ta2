# حسابات الطالب (v10.8.0)

## متغيرات البيئة المستخدمة (لا أسرار هنا)
- البريد: Brevo (`BREVO_API_KEY`, `MAIL_FROM_EMAIL`) أو SMTP (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASS`) — كما في `mailer.py`.
- Google: `OAUTH_GOOGLE_ID`, `OAUTH_GOOGLE_SECRET`. عنوان إعادة التوجيه المسجَّل في Google Cloud: `{SITE_URL}/auth/google/callback`.
- `SITE_URL` (لروابط الرسائل)، `SESSION_DAYS` (افتراضي 7)، `APP_SECRET`.

## جداول جديدة (تُنشأ تلقائياً بـ create_all، دون تعديل جداول قائمة)
`student_emails`, `remember_tokens`. رجوع: عطّل الإصدار؛ الجدولان لا يؤثران على الباقي ويمكن تركهما.

## الإعدادات من لوحة المعيد (الإعدادات ← النظام)
- «طريقة توثيق بريد الطالب»: رمز / رابط / معاً.
- «تعدد الأجهزة» يفعّل خيار «تذكّر الجهاز» للطلاب.

## المسارات
`GET/POST /api/student/email`, `POST /api/student/email/verify`, رابط التحقق عبر `/verify?t=` (يُعالج في `/api/verify`)،
`GET/POST /api/login/remembered`, `GET/DELETE /api/account/devices[/id]`, `POST /api/logout?forget=1`.
الدخول: `/api/login` يقبل بريداً موثّقاً في حقل اسم المستخدم، وعلم `remember`.

## قيود معروفة
رمز جلسة واحد لكل حساب؛ لا تجديد منزلق للجلسة؛ لا تحقق إضافي (2FA) عند النشاط المريب؛ لم يُشغَّل كود الخادم هنا.
