# إشعارات FCM (دفع حقيقي والتطبيق مغلق) — 10.9.11

## كيف تعمل
كل إشعار يُنشأ في المنصة (رسالة، مادة، إعلان، تذكير...) يُرسَل تلقائياً بعد نجاح الحفظ إلى أجهزة صاحبه عبر FCM HTTP v1 (`app/fcm.py`، خيط خلفي). التطبيق يسجّل رمز جهازه عند الدخول (`/api/fcm/register`) ويفكّه عند الخروج أو إيقاف الإشعارات. إشعار الويب (VAPID) يعمل بشكل منفصل ولا يتكرر.

## الإعداد (مرة واحدة، من جهتك)
1. أنشئ مشروعاً في https://console.firebase.google.com وأضف تطبيق Android (اسم الحزمة `com.mujeeb.transparent_ta`) وتطبيق iOS إن لزم.
2. Android: نزّل `google-services.json` وضعه في `apps/flutter/firebase/` ثم شغّل `setup.sh` (ينسخه ويفعّل إضافة Gradle).
3. iOS: نزّل `GoogleService-Info.plist` إلى نفس المجلد، وارفع مفتاح APNs (.p8) في Firebase ← Cloud Messaging، وفعّل Push Notifications و Background Modes ← Remote notifications في Xcode (لا يمكن أتمتتها هنا).
4. الخادم (Render، على المضيفين معاً): Firebase ← Project settings ← Service accounts ← Generate new private key، ثم ضع محتوى JSON كاملاً في متغير `FCM_SERVICE_ACCOUNT` (أو base64 له). لا تضعه في الواجهة ولا في المستودع.
5. أعد بناء التطبيق (`flutter build apk --release --dart-define=APP_URL=...`).

## سلوك احتياطي
بلا `google-services.json` أو بلا `FCM_SERVICE_ACCOUNT` يبقى كل شيء يعمل: التطبيق يستطلع كل 45 ثانية ويعرض إشعاراً محلياً (لا يصل والتطبيق مغلق تماماً).

## حدود صادقة
- لم يُجمَّع Dart ولم يُشغَّل الخادم هنا؛ المنطق الصرف (JWT/الرسالة/التصنيف) فقط مُختبَر (`tools/test_fcm.py`).
- بعض هواتف أندرويد (شاومي/هواوي/أوبو...) توقف التطبيقات في الخلفية؛ على المستخدم السماح بـ«التشغيل التلقائي/بلا قيود البطارية» وإلا تأخرت الإشعارات حتى مع FCM.
- خروج إجباري بانتهاء الجلسة (401) لا يستطيع فك الرمز؛ يُفكّ عند أول دخول بحساب آخر أو خروج يدوي.
- تعديل Gradle تلقائي قد يحتاج تعديلاً يدوياً حسب قالب Flutter الذي يولّده جهازك.
