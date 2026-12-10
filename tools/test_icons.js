// اختبار قاموس أيقونات الأزرار: تسميات أساسية يجب أن تطابق أيقونتها الدلالية، ولا يُلمس ما يبدأ بعلامة
const I = require('../static/js/icons.js');
const want = { 'حفظ': 'save', 'حذف': 'trash', 'إلغاء': 'x', 'إرسال': 'send', 'تنزيل': 'download', 'رفع': 'upload', 'طباعة': 'printer', 'بحث': 'search', 'إضافة': 'plus', 'تعديل': 'edit',
  'تسجيل الدخول': 'login', 'تسجيل جديد': 'userplus', 'تسجيل مؤسسة': 'building', 'السابق': 'prev', 'التالي': 'next', 'الرئيسية': 'home', 'تحديث': 'refresh', 'نسخ الرابط': 'copy',
  'إغلاق': 'x', 'إيقاف': 'pause', 'تفعيل': 'power', 'رفض': 'ban', 'إرسال رسمي': 'wa', 'حفظ كلمة السر': 'save', 'كلمة سر': 'key', 'فتح خارجياً': 'ext', 'بدء الكويز': 'play',
  'استعادة': 'undo', 'إنشاء نسخة الآن': 'db', 'تسجيل الحضور': 'usercheck', 'شهادة': 'award', 'Save': 'save', 'Delete': 'trash', 'Cancel': 'x', 'Download': 'download', 'Login': 'login' };
let bad = 0;
for (const [t, k] of Object.entries(want)) { const g = I.iconFor(t); if (g !== k) { console.log('✗', t, 'متوقع', k, 'فعلي', g || '—'); bad++; } }
for (const t of ['+ جديد', '← التالي', '📍 موقع', '+5 دقائق', '']) if (I.iconFor(t)) { console.log('✗ يجب تجاهل', t); bad++; }
for (const k of new Set(I.R.map(r => r[1]))) if (!I.P[k]) { console.log('✗ أيقونة ناقصة', k); bad++; }
if (bad) { console.log(bad + ' فشل'); process.exit(1); }
console.log('✓ test_icons: ' + (Object.keys(want).length + 5) + ' فحصاً');
