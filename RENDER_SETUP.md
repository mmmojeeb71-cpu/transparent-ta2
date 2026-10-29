# إعداد Render خطوة بخطوة (النسخة 3.0)

## 1) إعدادات الخدمة
| الحقل | القيمة |
|---|---|
| Language | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path (Settings) | `/api/health` |
| Instance Type | Free |

## 2) Environment: المتغيرات المطلوبة (راجع render.env.example)
`APP_MODE=cloud` • `PYTHON_VERSION=3.11.9` • `DATABASE_URL` • `SYNC_API_KEY` • `ADMIN_USER` • `ADMIN_PASS` • `ADMIN_EMAIL` • `SITE_URL` • `BREVO_API_KEY` • `MAIL_FROM_EMAIL`

**جديد في 3.0:** `SUPER_USER` (مثل owner) • `SUPER_PASS` (12+ حرفاً، حساب مدير النظام ولوحة `/super`) • `SUPER_EMAIL` • `APP_SECRET` (اختياري). التسجيل يحتاج Brevo ليصل بريد التأكيد (أو يرحّله اللابتوب عند المزامنة).

بعد أي تعديل في Environment اضغط Save وانتظر إعادة النشر (Deploy) حتى يظهر Live.

## 3) البريد عبر Brevo
> قد تختلف أسماء القوائم في Brevo قليلاً عمّا يلي؛ المهم ثلاثة أشياء: مرسل موثّق، ومفتاح API، وتفعيل الإرسال.

1. أنشئ حساباً مجانياً في brevo.com.
2. من Senders (Settings → Senders, domains & dedicated IPs) أضف بريدك كمرسل واضغط رابط التفعيل الذي يصلك.
3. أنشئ مفتاح API من (SMTP & API → API Keys)، وانسخه فوراً (يبدأ بـ xkeysib-).
4. ضع المفتاح في `BREVO_API_KEY` والبريد الموثّق في `MAIL_FROM_EMAIL` على Render.
5. الحد المجاني نحو 300 رسالة يومياً.
6. من لوحة المعيد على الاستضافة: الإعدادات ← **اختبار البريد الآن**.

## 4) التحقق من الرابط
افتح `https://رابط-خدمتك/api/health` في المتصفح. يجب أن ترى `"ok":true,"mode":"cloud"`. إن رأيت غير ذلك فالخدمة لم تُنشر بشكل صحيح.

## 5) المزامنة من اللابتوب
ضع `CLOUD_URL` و`SYNC_API_KEY` في `.env` على اللابتوب، أعد تشغيل الخادم المحلي، ثم: الإعدادات ← **اختبار الاتصال بالسحابة**. كل خطوة تظهر ✓ أو ✗ مع السبب. بعد نجاحها اضغط **مزامنة الآن**.

## 6) ملاحظات الخطة المجانية
- الخدمة تنام بعد 15 دقيقة تقريباً بلا زيارات، وأول طلب بعدها قد يستغرق نحو دقيقة. افتح الموقع قبل المزامنة.
- رسائل الاستضافة تُرسل فقط وهي مستيقظة؛ ما بقي في الطابور يُرسل عند الاستيقاظ.
- القرص مؤقت: لا تعتمد على الملفات المرفوعة، واستخدم روابط يوتيوب/Drive للمواد المهمة.
