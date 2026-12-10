/* أيقونات دلالية موحّدة لأزرار الموقع كلها (.btn).
   - يقرأ نص الزر (عربي أو إنجليزي) ويضيف أيقونة تعبّر عن فعله: حفظ، حذف، إرسال، تنزيل …
   - يعمل تلقائياً على كل الصفحات وعلى الأزرار التي تُبنى لاحقاً (MutationObserver).
   - لا يلمس زراً فيه أيقونة أصلاً، ولا أزرار الأيقونة وحدها، ولا ما يبدأ بعلامة (+ ← 📍)، ولا ما وُسم بـ data-no-ic.
   - الأيقونات خطية بسمك موحّد وتتبع لون الزر؛ أسهم السابق/التالي تنعكس تلقائياً مع اتجاه اللغة. */
(function () {
  'use strict';
  var P = {
    save: 'M19 21H5a2 2 0 01-2-2V5a2 2 0 012-2h11l5 5v11a2 2 0 01-2 2zM17 21v-8H7v8M7 3v5h8',
    trash: 'M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2m3 0v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6M10 11v6M14 11v6',
    x: 'M18 6L6 18M6 6l12 12',
    ban: 'M12 22a10 10 0 100-20 10 10 0 000 20zM4.9 4.9l14.2 14.2',
    edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4z',
    plus: 'M12 5v14M5 12h14',
    search: 'M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3',
    send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z',
    download: 'M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M7 10l5 5 5-5M12 15V3',
    upload: 'M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12',
    printer: 'M6 9V2h12v7M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2M6 14h12v8H6z',
    copy: 'M9 9h11v11H9zM5 15H4a1 1 0 01-1-1V4a1 1 0 011-1h10a1 1 0 011 1v1',
    link: 'M10 13a5 5 0 007 0l3-3a5 5 0 00-7-7l-1 1M14 11a5 5 0 00-7 0l-3 3a5 5 0 007 7l1-1',
    unlink: 'M18.8 13.1l1.8-1.8a5 5 0 00-7.1-7.1L12.4 5.3M5.2 10.9l-1.8 1.8a5 5 0 007.1 7.1l1.1-1.1M8 2v3M2 8h3M16 22v-3M22 16h-3',
    ext: 'M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6M15 3h6v6M10 14L21 3',
    refresh: 'M23 4v6h-6M1 20v-6h6M3.5 9a9 9 0 0114.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0020.5 15',
    undo: 'M1 4v6h6M3.5 15a9 9 0 102.1-9.4L1 10',
    check: 'M20 6L9 17l-5-5',
    checkc: 'M22 11.1V12a10 10 0 11-5.9-9.1M22 4L12 14l-3-3',
    checksq: 'M9 11l3 3L22 4M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11',
    login: 'M15 3h4a2 2 0 012 2v14a2 2 0 01-2 2h-4M10 17l5-5-5-5M15 12H3',
    logout: 'M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9',
    userplus: 'M16 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M8.5 11a4 4 0 100-8 4 4 0 000 8zM20 8v6M23 11h-6',
    usercheck: 'M16 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M8.5 11a4 4 0 100-8 4 4 0 000 8zM17 11l2 2 4-4',
    userx: 'M16 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M8.5 11a4 4 0 100-8 4 4 0 000 8zM18 8l5 5M23 8l-5 5',
    user: 'M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2M12 11a4 4 0 100-8 4 4 0 000 8z',
    users: 'M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM22 21v-2a4 4 0 00-3-3.9M16 3.1a4 4 0 010 7.8',
    building: 'M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6M9 10h.01M15 10h.01',
    prev: 'M5 12h14M12 5l7 7-7 7',
    next: 'M19 12H5M12 19l-7-7 7-7',
    home: 'M3 11l9-8 9 8M5 10v10h14V10',
    play: 'M5 3l14 9-14 9z',
    pause: 'M12 22a10 10 0 100-20 10 10 0 000 20zM10 15V9M14 15V9',
    power: 'M18.4 6.6a9 9 0 11-12.8 0M12 2v10',
    eye: 'M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8zM12 15a3 3 0 100-6 3 3 0 000 6z',
    eyeoff: 'M17.9 17.9A10.1 10.1 0 0112 20c-7 0-11-8-11-8a18.5 18.5 0 015.1-5.9M9.9 4.2A9.1 9.1 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.2 3.2M14.1 14.1a3 3 0 11-4.2-4.2M1 1l22 22',
    gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z',
    sliders: 'M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6',
    shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
    shieldoff: 'M19.7 14a6.9 6.9 0 00.3-2V5l-8-3-3.2 1.2M4.7 4.7L4 5v7c0 6 8 10 8 10a20.3 20.3 0 005.6-4.4M1 1l22 22',
    shieldalert: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM12 8v4M12 16h.01',
    key: 'M21 2l-2 2m-7.6 7.6a5 5 0 11-7 7 5 5 0 017-7zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4',
    unlock: 'M5 11h14v10H5zM8 11V7a4 4 0 017.9-1',
    phone: 'M7 2h10a2 2 0 012 2v16a2 2 0 01-2 2H7a2 2 0 01-2-2V4a2 2 0 012-2zM12 18h.01',
    clock: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 6v6l4 2',
    cal: 'M3 5h18v16H3zM3 10h18M8 3v4M16 3v4',
    chart: 'M3 3v18h18M7 15l4-4 3 3 5-6',
    award: 'M12 15a7 7 0 100-14 7 7 0 000 14zM8.2 13.9L7 23l5-3 5 3-1.2-9.1',
    book: 'M4 19.5A2.5 2.5 0 016.5 17H20V3H6.5A2.5 2.5 0 004 5.5v14zM20 17v4H6.5A2.5 2.5 0 014 18.5',
    cap: 'M22 10L12 5 2 10l10 5zM6 12v5c3 2 9 2 12 0v-5M22 10v6',
    pin: 'M21 10c0 7-9 13-9 13S3 17 3 10a9 9 0 1118 0zM12 13a3 3 0 100-6 3 3 0 000 6z',
    bell: 'M18 8A6 6 0 006 8c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0',
    life: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 16a4 4 0 100-8 4 4 0 000 8zM4.9 4.9l4.3 4.3M14.8 14.8l4.3 4.3M14.8 9.2l4.3-4.3M4.9 19.1l4.3-4.3',
    msg: 'M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z',
    reply: 'M9 14L4 9l5-5M20 20v-7a4 4 0 00-4-4H4',
    file: 'M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8zM14 2v6h6M16 13H8M16 17H8M10 9H8',
    table: 'M3 3h18v18H3zM3 9h18M3 15h18M9 3v18',
    code: 'M16 18l6-6-6-6M8 6l-6 6 6 6',
    zip: 'M21 8v13H3V8M1 3h22v5H1zM10 12h4',
    wa: 'M20 11.5A8 8 0 018.2 18.6L4 20l1.4-4A8 8 0 1120 11.5zM9 9c0 3 3 6 6 6l1.2-1.4-2-1-1 .6c-1-.4-1.8-1.2-2.2-2.2l.6-1-1-2z',
    tg: 'M21 4L3 11l6 2.2L11 20l3.2-4.2L19 19zM9 13.2L21 4',
    db: 'M12 8c4.4 0 8-1.3 8-3s-3.6-3-8-3-8 1.3-8 3 3.6 3 8 3zM4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
    cloud: 'M18 10h-1.3A8 8 0 109 20h9a5 5 0 000-10z',
    move: 'M5 9l-3 3 3 3M9 5l3-3 3 3M15 19l-3 3-3-3M19 9l3 3-3 3M2 12h20M12 2v20',
    clipcheck: 'M16 4h2a2 2 0 012 2v14a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2h2M9 2h6v4H9zM9 14l2 2 4-4',
    cliplist: 'M16 4h2a2 2 0 012 2v14a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2h2M9 2h6v4H9zM9 12h6M9 16h4',
    card: 'M2 5h20v14H2zM2 10h20',
    tag: 'M20.6 13.4l-7.2 7.2a2 2 0 01-2.8 0L2 12V2h10l8.6 8.6a2 2 0 010 2.8zM7 7h.01',
    calc: 'M4 2h16v20H4zM8 6h8M8 10h.01M12 10h.01M16 10h.01M8 14h.01M12 14h.01M16 14h.01M8 18h8',
    sparkle: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 16l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z',
    menu: 'M3 12h18M3 6h18M3 18h18',
    sun: 'M12 17a5 5 0 100-10 5 5 0 000 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
    info: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 16v-4M12 8h.01',
    warn: 'M10.3 3.9L1.8 18a2 2 0 001.7 3h17a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0zM12 9v4M12 17h.01',
    expand: 'M7 13l5 5 5-5M7 6l5 5 5-5',
    collapse: 'M17 11l-5-5-5 5M17 18l-5-5-5 5',
    globe: 'M12 22a10 10 0 100-20 10 10 0 000 20zM2 12h20M12 2a15 15 0 010 20 15 15 0 010-20z',
    list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
    activity: 'M22 12h-4l-3 9L9 3l-3 9H2',
    folder: 'M3 6a2 2 0 012-2h4l2 2h8a2 2 0 012 2v10a2 2 0 01-2 2H5a2 2 0 01-2-2z',
    help: 'M9 9a3 3 0 115 2c-1 1-2 1.5-2 3M12 18h.01M12 22a10 10 0 100-20 10 10 0 000 20z',
    video: 'M23 7l-7 5 7 5zM1 5h15v14H1z',
    star: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z'
  };
  var FLIP = { prev: 1, next: 1, reply: 1, login: 1, logout: 1, send: 0 };

  /* توحيد الكتابة العربية: ألف/ياء/تاء مربوطة/همزات + حذف التشكيل */
  function norm(s) {
    return String(s || '').replace(/[ً-ْـ]/g, '').replace(/[أإآ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي')
      .replace(/[…\.‏‎]+$/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
  }

  /* القواعد بترتيب الأولوية (الأخص أولاً). الأنماط مكتوبة بعد التوحيد. */
  var R = [
    [/^(الغاء (التحديد|الكل)|cancel all|deselect)/, 'x'],
    [/^(الغاء|cancel|ليس الان|لاحقا|later)/, 'x'],
    [/(حذف|ارشفه|ازاله|delete|remove|erase)/, 'trash'],
    [/^(رفض|reject|decline)|ابطال|revoke/, 'ban'],
    [/(سحب كل|سحب$|^سحب)/, 'shieldoff'],
    [/(^منح|منح كل|منح\/|^اسناد|grant)/, 'key'],
    [/(معاينه الطباعه|طباعه|print)/, 'printer'],
    [/(حفظ|save)/, 'save'],
    [/(كلمه (ال)?(سر|مرور)|بيانات دخول|password)/, 'key'],
    [/(اعاده الجهاز|الجهاز)/, 'phone'],
    [/^(فك|unlink|disconnect)/, 'unlink'],
    [/^(ربط|link|connect)/, 'link'],
    [/(واتساب|whatsapp)|ارسال رسمي/, 'wa'],
    [/(تيليجرام|telegram|webhook)/, 'tg'],
    [/(انشاء نسخه|نسخه احتياط|استعاده كامله|backup)/, 'db'],
    [/(نسخ الرابط|نسخ|copy)/, 'copy'],
    [/(فتح (خارجيا|الرابط)|في يوتيوب|open (link|external))/, 'ext'],
    [/(بدء الاستعاده|^استعاده|^استرداد|restore|refund)/, 'undo'],
    [/(تسجيل (جديد|معيد|حساب)|انشاء حساب|انشاء الحساب|قبول وانشاء حساب|ابدا الان|انشي حساب|اضافه طلاب|طلاب بالاسم|register|sign ?up|create account|^تسجيل$)/, 'userplus'],
    [/(تشغيل داخل|بدء الكويز|^بدء|^ابدا|start|^تشغيل)/, 'play'],
    [/فتح التحضير/, 'clipcheck'],
    [/فتح من جديد|reopen/, 'unlock'],
    [/(فتح (داخل|البوابه|معالج)|^فتح|open)/, 'folder'],
    [/(تسجيل (موسسه|مدرسه|جامعه)|سجل موسست|اضافه موسسه)/, 'building'],
    [/(تقديم (طلب|طالب)|التقديم|apply)/, 'cliplist'],
    [/(تسجيل الدخول|الذهاب لتسجيل|^دخول$|^دخول |log ?in|sign ?in)/, 'login'],
    [/^(خروج|تسجيل الخروج|log ?out|sign ?out)/, 'logout'],
    [/(تفعيل الحساب|^تفعيل|activate|enable)/, 'power'],
    [/(ايقاف|تعطيل|stop|disable|suspend)/, 'pause'],
    [/(متابعه طلب|عرض الحاله|track)/, 'search'],
    [/(^بحث|^ابحث|search|find)/, 'search'],
    [/(اختبار الاتصال بالسحاب|سحاب|cloud)/, 'cloud'],
    [/(^اختبار (المزود|البريد|الاتصال)|test (connection|email|providers))/, 'activity'],
    [/(مزامنه|تحديث|اعاده المحاوله|اعاده محاوله|اعاده ارسال|اعاده الدعوه|retry|refresh|sync|reload)/, 'refresh'],
    [/(اضافه|انشاء|^جديد|غرفه جديده|^add|^new|^create)/, 'plus'],
    [/(تغيير الحاله|تغيير الحالي|تطبيق علي المحدد)/, 'sliders'],
    [/(انهاء|فهمت|موافق|^تاكيد|قبول|اعتماد|تنفيذ|^ok$|confirm|accept|approve|^تعيين)/, 'check'],
    [/(ارسال|تسليم|send|submit)/, 'send'],
    [/(تعديل|^تغيير|تحرير|edit|change)/, 'edit'],
    [/^(excel|csv|تنزيل csv|تصدير csv|حزمه excel)|(excel|csv)/, 'table'],
    [/^json/, 'code'],
    [/(^pdf|pdf \()/, 'file'],
    [/(تحميل التطبيق|تثبيت التطبيق|install)/, 'phone'],
    [/(تنزيل|تحميل|تصدير|download|export)/, 'download'],
    [/(^رفع|رفع ملف|upload)/, 'upload'],
    [/^(رد|reply)$|^رد /, 'reply'],
    [/(السابق|prev|previous)/, 'prev'],
    [/(رجوع|العوده|^back)/, 'prev'],
    [/(التالي|next|حفظ ومتابعه|^متابعه$|continue)/, 'next'],
    [/(مركز التعليم|learning)/, 'cap'],
    [/(الر.يسيه|home)/, 'home'],
    [/(ترحيل|اغلاق وترحيل)/, 'send'],
    [/(اغلاق|close|dismiss)/, 'x'],
    [/(تسجيل الحضور|^حاضر|الكل حاضر|present)/, 'usercheck'],
    [/(الكل غايب|الكل غائب)/, 'userx'],
    [/(تحديد الكل|select all)/, 'checksq'],
    [/(توسيع الكل|expand)/, 'expand'],
    [/(طي الكل|collapse)/, 'collapse'],
    [/(غائب|غايب)/, 'userx'],
    [/(بعذر|معتذر)/, 'info'],
    [/(عرض على الخريطه|موقعي|الخريطه|map)/, 'pin'],
    [/(اخفاء|hide)/, 'eyeoff'],
    [/(النتايج|نتايج|النتائج|نتائج|كشف|احصاييات|احصائيات|تقارير|الدرجات|رصد|تحليل|ملخص|stats|report|analytics)/, 'chart'],
    [/(عرض|معاينه|التفاصيل|view|preview|details|ملخص)/, 'eye'],
    [/(طلب استكمال|مراجعه|review)/, 'clipcheck'],
    [/(تعليم الكل كمقروء|mark all read)/, 'check'],
    [/(الاشعارات|notification)/, 'bell'],
    [/(تذاكر|تذكره|الدعم|support|ticket)/, 'life'],
    [/(التعليقات|تعليق|comment)/, 'msg'],
    [/(شهاده|certificate)/, 'award'],
    [/(اقتراح|اقترح|suggest)/, 'sparkle'],
    [/(المراقبه|الخطر|السلوك)/, 'shieldalert'],
    [/(كويز|اختبار|واجب|quiz|exam)/, 'cliplist'],
    [/(المواد|مادهم|مقرر|الدليل|دليل|مادة|مادة|مادة|guide|course)/, 'book'],
    [/(الاعدادات|اعدادات|settings)/, 'gear'],
    [/(نقل|move)/, 'move'],
    [/(نشر|publish|share)/, 'globe'],
    [/(\+ ?5 دقاءق|دقائق|دقايق)/, 'clock'],
    [/(جدوله|استثناء|الدوام|schedule)/, 'cal'],
    [/(اشتراك|باقه|دفع|payment|subscription|plan)/, 'card'],
    [/(كوبون|coupon)/, 'tag'],
    [/(احسب|calculate)/, 'calc'],
    [/(القايمه|القائمه|menu)/, 'menu'],
    [/(تبديل المظهر|theme)/, 'sun'],
    [/(الملف|ملف الطالب|سجل الطالب|الطالب$)/, 'user'],
    [/(ملف)/, 'file'],
    [/(غرفه|شعبه|دفعه|محاضره|مجموعه|الغرفه)/, 'folder'],
    [/(المزيد|more|info)/, 'info']
  ];

  function iconFor(text) {
    var t = norm(text);
    if (!t || t.length > 46 || !/^[؀-ۿA-Za-z0-9]/.test(t) || /^[0-9+]/.test(t)) return '';
    for (var i = 0; i < R.length; i++) if (R[i][0].test(t)) return R[i][1];
    return '';
  }

  function svg(key) {
    return '<svg class="bi' + (FLIP[key] ? ' bi-flip' : '') + '" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="' + P[key] + '"/></svg>';
  }

  var SKIP = '[data-no-ic],[role="tab"],.bk-chip,.bk-tab,.bk-tile,.bk-sh,.mx-pill,.mx-chip,.pr-tab,summary';

  function label(el) {
    var t = '';
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3) t += n.nodeValue;
      else if (n.nodeType === 1 && !/^(svg|img|i)$/i.test(n.nodeName) && !n.classList.contains('bi')) t += n.textContent;
    }
    return t.trim();
  }

  function enhance(el) {
    if (el.nodeType !== 1 || !el.classList.contains('btn') || el.matches(SKIP)) return;
    var cur = el.querySelector(':scope > .bi');
    var key = el.getAttribute('data-ic');
    if (cur) return;
    if (key === '0') return;
    if (el.querySelector('svg,img,i,.ic') || /[←-⇿☀-➿\ud83c-\ud83e]/.test((el.textContent || '').slice(0, 3))) { el.setAttribute('data-ic', '0'); return; }
    var txt = label(el);
    if (!txt) return;                                   /* زر أيقونة فقط */
    if (!key || !P[key]) key = iconFor(txt);
    if (!key) { el.setAttribute('data-ic', '0'); return; }
    el.setAttribute('data-ic', key);
    el.insertAdjacentHTML('afterbegin', svg(key));
  }

  function scan(root) {
    if (root.nodeType !== 1) return;
    if (root.classList && root.classList.contains('btn')) enhance(root);
    var l = root.querySelectorAll ? root.querySelectorAll('.btn') : [];
    for (var i = 0; i < l.length; i++) enhance(l[i]);
  }

  if (typeof document === 'undefined') { if (typeof module !== 'undefined') module.exports = { iconFor: iconFor, norm: norm, P: P, R: R }; return; }

  /* الأنماط تُحمَّل من ملف مجاور (متوافق مع CSP) */
  var cs = document.currentScript || document.querySelector('script[src*="icons.js"]');
  var href = cs && cs.src ? cs.src.replace(/\/js\/icons\.js/, '/css/icons.css') : '/static/css/icons.css';
  if (!document.querySelector('link[href*="icons.css"]')) { var lk = document.createElement('link'); lk.rel = 'stylesheet'; lk.href = href; document.head.appendChild(lk); }

  var q = [], pending = false;
  function flush() { pending = false; var a = q; q = []; for (var i = 0; i < a.length; i++) scan(a[i]); }
  function push(n) { q.push(n); if (!pending) { pending = true; (window.requestAnimationFrame || setTimeout)(flush); } }
  function start() {
    scan(document.body);
    new MutationObserver(function (ms) {
      for (var i = 0; i < ms.length; i++) {
        var m = ms[i];
        if (m.type === 'childList') { for (var j = 0; j < m.addedNodes.length; j++) if (m.addedNodes[j].nodeType === 1) push(m.addedNodes[j]); if (m.target.nodeType === 1 && m.target.classList && m.target.classList.contains('btn')) push(m.target); }
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
  window.TTAIcons = { iconFor: iconFor, scan: scan };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
}());
