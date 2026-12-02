# الدخول والتسجيل عبر Google · Apple · Microsoft · GitHub (v8.8)

للمعيدين والدكاترة على **النسخة السحابية فقط**. تظهر أزرار المزوّدين الأربعة **دائماً**؛ غير المضبوط منها يظهر باهتاً ويشرح سبب عدم تفعيله عند الضغط، ويعمل فور ضبط مفاتيحه. الترتيب حسب جهاز الزائر
(آيفون/ماك: Apple أولاً · ويندوز: Microsoft أولاً · أندرويد/كروم‌بوك: Google أولاً · غيرها: Google ثم GitHub) مع إظهار كل الخيارات المفعَّلة.
الزر نفسه ينشئ حساباً جديداً أو يدخل حساباً قائماً. أزرار نصية بحرف المزوّد؛ إن أردت شعاراته الرسمية فأضفها وفق إرشادات كل مزوّد.

## عنوان العودة (Redirect URI) — استبدل النطاق بنطاقك
| المزوّد | العنوان |
|---|---|
| Google | `https://نطاقك/auth/google/callback` |
| Microsoft | `https://نطاقك/auth/microsoft/callback` |
| GitHub | `https://نطاقك/auth/github/callback` |
| Apple | `https://نطاقك/auth/apple/callback` (Return URL، ونطاقك في Domains) |

## المتغيرات (Render → Environment)
```
OAUTH_GOOGLE_ID / OAUTH_GOOGLE_SECRET        # console.cloud.google.com → Credentials → OAuth client (Web)
OAUTH_MICROSOFT_ID / OAUTH_MICROSOFT_SECRET  # portal.azure.com → App registrations (Accounts in any org directory + personal), Web
OAUTH_GITHUB_ID / OAUTH_GITHUB_SECRET        # github.com/settings/developers → OAuth Apps
OAUTH_APPLE_ID        # Services ID (مثل com.example.web)
OAUTH_APPLE_TEAM      # Team ID
OAUTH_APPLE_KEYID     # Key ID لمفتاح Sign in with Apple
OAUTH_APPLE_KEY       # محتوى ملف .p8 مع استبدال الأسطر الجديدة بـ \n
SITE_URL=https://نطاقك   # ضروري كي يطابق عنوان العودة المسجَّل تماماً
```

## الأمان
- state عشوائي أحادي الاستعمال + PKCE + nonce، وربط المتصفح بكوكي (يمنع «تسجيل الدخول المزوَّر»).
- التحقق من iss/aud/exp/nonce في رمز الهوية؛ رمز الاستبدال إلى جلسة المنصة عمره 90 ثانية ولمرة واحدة.
- الربط بحساب قائم **فقط ببريد موثَّق من المزوّد** (Google/Apple: email_verified، GitHub: بريد موثَّق، Microsoft: الحسابات الشخصية فقط). بريد حسابات العمل في Microsoft قابل للتزوير (nOAuth) فلا يُربط بحساب قائم ولا يُسجَّل في الحساب الجديد.
- لا يُربط أبداً حساب المدير/المشرف/الرقابة/الطالب/المدعوّ بمؤسسة؛ الدخول الاجتماعي لدور «معيد/دكتور» فقط.
- الهوية تُخزَّن بـ (provider, sub) الثابت، فتغيير بريد الحساب عند المزوّد لا يكسر الدخول.
- الحساب الجديد بكلمة سر عشوائية غير معروفة؛ يدخل دائماً عبر المزوّد.

## غير مُختبَر
كُتب دون إمكانية الاتصال بالمزوّدين من بيئة التطوير؛ جرّب كل مزوّد مرة بحساب حقيقي بعد الضبط. أخطاء العودة تظهر في صفحة الدخول برسالة عربية مفهومة.
