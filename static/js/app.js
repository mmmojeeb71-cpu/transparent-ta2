/* صفحة /app: تعرض خيارات التحميل حسب الجهاز. تقرأ /api/app/info لروابط الملفات. */
(function () {
  var L = {
    ar: { theme: '☀', home: 'الرئيسية', h1: 'حمّل تطبيق Transparent TA', sub: 'نفس الموقع بالضبط، بتجربة تطبيق كاملة: أيقونة على جهازك، فتح فوري، ويعمل بملء الشاشة. اختر جهازك.', rec: 'مناسب لجهازك', and: 'أندرويد', ios: 'آيفون / آيباد', win: 'ويندوز', mac: 'ماك', lin: 'لينكس', dl: 'تحميل', inst: 'تثبيت الآن', soon: 'قريباً', pwa: 'تثبيت مباشر من المتصفح بدون ملفات', or: 'أو', apk: 'ملف APK',
      andS: ['حمّل الملف ثم افتحه', 'إن ظهر تنبيه «مصدر غير معروف» اسمح بالتثبيت من هذا المتصفح', 'اضغط تثبيت ثم افتح التطبيق'], iosS: ['افتح هذه الصفحة في Safari', 'اضغط زر المشاركة', 'اختر «إضافة إلى الشاشة الرئيسية» ثم «إضافة»'], winS: ['حمّل المثبّت وشغّله', 'إن ظهرت شاشة SmartScreen اختر «مزيد من المعلومات» ثم «تشغيل على أي حال»', 'افتح التطبيق من قائمة ابدأ'], macS: ['حمّل ملف DMG وافتحه', 'اسحب التطبيق إلى Applications', 'أول مرة: كليك يمين ثم «فتح»'], linS: ['حمّل ملف AppImage أو DEB', 'AppImage: اجعله قابلاً للتنفيذ ثم شغّله', 'DEB: sudo dpkg -i الملف'],
      note: 'جميع النسخ تتصل بنفس الحساب والبيانات تلقائياً عند أول تشغيل، ولا حاجة لإعدادات. التطبيق يستخدم اتصالك بالإنترنت.', na: 'الملف غير متاح بعد على هذا الخادم', nopwa: 'التثبيت المباشر غير مدعوم في هذا المتصفح' },
    en: { theme: '☀', home: 'Home', h1: 'Get the Transparent TA app', sub: 'The exact same site as a full app: an icon on your device, instant launch, full-screen. Pick your device.', rec: 'For your device', and: 'Android', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: 'Download', inst: 'Install now', soon: 'Coming soon', pwa: 'One-tap install from the browser, no files', or: 'or', apk: 'APK file',
      andS: ['Download the file and open it', 'If you see "unknown source", allow installs from this browser', 'Tap Install, then open the app'], iosS: ['Open this page in Safari', 'Tap the Share button', 'Choose "Add to Home Screen", then "Add"'], winS: ['Download the installer and run it', 'If SmartScreen appears choose "More info" then "Run anyway"', 'Open the app from the Start menu'], macS: ['Download the DMG and open it', 'Drag the app to Applications', 'First time: right-click then "Open"'], linS: ['Download the AppImage or DEB', 'AppImage: make it executable, then run it', 'DEB: sudo dpkg -i file'],
      note: 'Every version connects to the same account and data automatically on first launch — no setup. The app needs an internet connection.', na: 'File not available on this server yet', nopwa: 'Direct install is not supported in this browser' },
    fr: { theme: '☀', home: 'Accueil', h1: "Téléchargez l'app Transparent TA", sub: "Exactement le même site, en application complète : icône, lancement instantané, plein écran. Choisissez votre appareil.", rec: 'Pour votre appareil', and: 'Android', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: 'Télécharger', inst: 'Installer', soon: 'Bientôt', pwa: 'Installation en un geste depuis le navigateur', or: 'ou', apk: 'Fichier APK',
      andS: ['Téléchargez le fichier et ouvrez-le', 'Si « source inconnue » apparaît, autorisez l’installation depuis ce navigateur', 'Touchez Installer puis ouvrez l’app'], iosS: ['Ouvrez cette page dans Safari', 'Touchez le bouton Partager', 'Choisissez « Sur l’écran d’accueil » puis « Ajouter »'], winS: ['Téléchargez l’installateur et lancez-le', 'Si SmartScreen apparaît : « Informations complémentaires » puis « Exécuter quand même »', 'Ouvrez l’app depuis le menu Démarrer'], macS: ['Téléchargez le DMG et ouvrez-le', 'Glissez l’app dans Applications', 'Première fois : clic droit puis « Ouvrir »'], linS: ['Téléchargez AppImage ou DEB', 'AppImage : rendez-le exécutable puis lancez-le', 'DEB : sudo dpkg -i fichier'],
      note: 'Chaque version se connecte automatiquement au même compte dès le premier lancement. Une connexion Internet est requise.', na: 'Fichier pas encore disponible sur ce serveur', nopwa: "L'installation directe n'est pas prise en charge" },
    es: { theme: '☀', home: 'Inicio', h1: 'Descarga la app Transparent TA', sub: 'El mismo sitio como app completa: icono, apertura instantánea y pantalla completa. Elige tu dispositivo.', rec: 'Para tu dispositivo', and: 'Android', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: 'Descargar', inst: 'Instalar ahora', soon: 'Próximamente', pwa: 'Instalación directa desde el navegador', or: 'o', apk: 'Archivo APK',
      andS: ['Descarga el archivo y ábrelo', 'Si aparece «origen desconocido», permite instalar desde este navegador', 'Pulsa Instalar y abre la app'], iosS: ['Abre esta página en Safari', 'Pulsa el botón Compartir', 'Elige «Añadir a pantalla de inicio» y «Añadir»'], winS: ['Descarga el instalador y ejecútalo', 'Si aparece SmartScreen: «Más información» y «Ejecutar de todos modos»', 'Abre la app desde el menú Inicio'], macS: ['Descarga el DMG y ábrelo', 'Arrastra la app a Aplicaciones', 'La primera vez: clic derecho y «Abrir»'], linS: ['Descarga AppImage o DEB', 'AppImage: hazlo ejecutable y ejecútalo', 'DEB: sudo dpkg -i archivo'],
      note: 'Todas las versiones se conectan automáticamente a la misma cuenta en el primer inicio. Requiere conexión a Internet.', na: 'Archivo aún no disponible en este servidor', nopwa: 'Este navegador no admite la instalación directa' },
    tr: { theme: '☀', home: 'Ana sayfa', h1: 'Transparent TA uygulamasını indir', sub: 'Aynı site, tam uygulama deneyimiyle: cihazınızda simge, anında açılış, tam ekran. Cihazınızı seçin.', rec: 'Cihazınıza uygun', and: 'Android', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: 'İndir', inst: 'Şimdi yükle', soon: 'Yakında', pwa: 'Tarayıcıdan tek dokunuşla yükleme', or: 'veya', apk: 'APK dosyası',
      andS: ['Dosyayı indirip açın', '«Bilinmeyen kaynak» çıkarsa bu tarayıcıdan yüklemeye izin verin', 'Yükle’ye dokunun ve uygulamayı açın'], iosS: ["Bu sayfayı Safari'de açın", 'Paylaş düğmesine dokunun', '«Ana Ekrana Ekle» sonra «Ekle» seçin'], winS: ['Yükleyiciyi indirip çalıştırın', 'SmartScreen çıkarsa «Ek bilgi» sonra «Yine de çalıştır»', 'Uygulamayı Başlat menüsünden açın'], macS: ["DMG'yi indirip açın", "Uygulamayı Applications'a sürükleyin", 'İlk seferde: sağ tık ve «Aç»'], linS: ['AppImage veya DEB indirin', 'AppImage: çalıştırılabilir yapıp başlatın', 'DEB: sudo dpkg -i dosya'],
      note: 'Tüm sürümler ilk açılışta aynı hesaba otomatik bağlanır. İnternet bağlantısı gerekir.', na: 'Dosya bu sunucuda henüz yok', nopwa: 'Bu tarayıcı doğrudan yüklemeyi desteklemiyor' },
    ru: { theme: '☀', home: 'Главная', h1: 'Скачайте приложение Transparent TA', sub: 'Тот же сайт в виде полноценного приложения: значок, мгновенный запуск, полный экран. Выберите устройство.', rec: 'Для вашего устройства', and: 'Android', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: 'Скачать', inst: 'Установить', soon: 'Скоро', pwa: 'Установка в одно касание из браузера', or: 'или', apk: 'Файл APK',
      andS: ['Скачайте файл и откройте его', 'Если появится «неизвестный источник», разрешите установку из этого браузера', 'Нажмите «Установить» и откройте приложение'], iosS: ['Откройте страницу в Safari', 'Нажмите «Поделиться»', 'Выберите «На экран “Домой”», затем «Добавить»'], winS: ['Скачайте установщик и запустите', 'Если появится SmartScreen: «Подробнее» → «Выполнить в любом случае»', 'Откройте приложение из меню «Пуск»'], macS: ['Скачайте DMG и откройте', 'Перетащите приложение в «Программы»', 'В первый раз: правый клик → «Открыть»'], linS: ['Скачайте AppImage или DEB', 'AppImage: сделайте исполняемым и запустите', 'DEB: sudo dpkg -i файл'],
      note: 'Все версии при первом запуске автоматически подключаются к тому же аккаунту. Нужен доступ в Интернет.', na: 'Файл пока недоступен на этом сервере', nopwa: 'Этот браузер не поддерживает прямую установку' },
    zh: { theme: '☀', home: '首页', h1: '下载 Transparent TA 应用', sub: '与网站完全一致的完整应用体验：桌面图标、秒开、全屏。请选择您的设备。', rec: '适合您的设备', and: '安卓', ios: 'iPhone / iPad', win: 'Windows', mac: 'Mac', lin: 'Linux', dl: '下载', inst: '立即安装', soon: '即将推出', pwa: '无需文件，浏览器一键安装', or: '或', apk: 'APK 文件',
      andS: ['下载文件并打开', '如提示“未知来源”，请允许此浏览器安装', '点击安装并打开应用'], iosS: ['用 Safari 打开此页面', '点按“分享”按钮', '选择“添加到主屏幕”，再点“添加”'], winS: ['下载安装程序并运行', '如出现 SmartScreen，选择“更多信息”→“仍要运行”', '从开始菜单打开应用'], macS: ['下载 DMG 并打开', '将应用拖到“应用程序”', '首次：右键点击→“打开”'], linS: ['下载 AppImage 或 DEB', 'AppImage：设为可执行后运行', 'DEB：sudo dpkg -i 文件'],
      note: '所有版本首次启动时自动连接同一账户，无需设置。应用需要联网。', na: '此服务器上暂无该文件', nopwa: '此浏览器不支持直接安装' },
    ur: { theme: '☀', home: 'ہوم', h1: 'Transparent TA ایپ ڈاؤن لوڈ کریں', sub: 'بالکل وہی سائٹ مکمل ایپ کی صورت میں: آئیکن، فوری کھلنا، فل اسکرین۔ اپنا ڈیوائس منتخب کریں۔', rec: 'آپ کے ڈیوائس کے لیے', and: 'اینڈرائیڈ', ios: 'آئی فون / آئی پیڈ', win: 'ونڈوز', mac: 'میک', lin: 'لینکس', dl: 'ڈاؤن لوڈ', inst: 'ابھی انسٹال کریں', soon: 'جلد آ رہا ہے', pwa: 'براؤزر سے ایک ٹچ میں انسٹال', or: 'یا', apk: 'APK فائل',
      andS: ['فائل ڈاؤن لوڈ کر کے کھولیں', '«نامعلوم ذریعہ» آئے تو اس براؤزر سے انسٹال کی اجازت دیں', 'انسٹال دبائیں اور ایپ کھولیں'], iosS: ['اس صفحے کو Safari میں کھولیں', 'شیئر بٹن دبائیں', '«ہوم اسکرین میں شامل کریں» پھر «شامل کریں» منتخب کریں'], winS: ['انسٹالر ڈاؤن لوڈ کر کے چلائیں', 'SmartScreen آئے تو «مزید معلومات» پھر «پھر بھی چلائیں»', 'اسٹارٹ مینو سے ایپ کھولیں'], macS: ['DMG ڈاؤن لوڈ کر کے کھولیں', 'ایپ کو Applications میں گھسیٹیں', 'پہلی بار: رائٹ کلک پھر «Open»'], linS: ['AppImage یا DEB ڈاؤن لوڈ کریں', 'AppImage: قابلِ عمل بنا کر چلائیں', 'DEB: sudo dpkg -i فائل'],
      note: 'تمام ورژن پہلی بار چلانے پر خود بخود اسی اکاؤنٹ سے جڑ جاتے ہیں۔ انٹرنیٹ درکار ہے۔', na: 'یہ فائل اس سرور پر ابھی دستیاب نہیں', nopwa: 'یہ براؤزر براہ راست انسٹال کی حمایت نہیں کرتا' }
  };
  var RTL = { ar: 1, ur: 1 };
  var l = 'ar'; try { var s = localStorage.getItem('tta_lang'); if (s && L[s]) l = s; } catch (e) {}
  var q = (location.pathname.match(/^\/(en|fr|es|tr|ru|zh|ur)\//) || [])[1]; if (q) l = q;
  var S = L[l]; document.documentElement.lang = l; document.documentElement.dir = RTL[l] ? 'rtl' : 'ltr';
  [].forEach.call(document.querySelectorAll('[data-t]'), function (n) { var k = n.getAttribute('data-t'); if (S[k] && k !== 'theme') n.textContent = S[k]; });
  document.title = S.h1 + ' — Transparent TA';
  var note = document.getElementById('note'); if (note) note.textContent = S.note;
  var thm = document.getElementById('thm'); if (thm) thm.addEventListener('click', function () { var d = document.documentElement; var dark = d.getAttribute('data-theme') !== 'dark'; d.setAttribute('data-theme', dark ? 'dark' : 'light'); try { localStorage.setItem('tta_theme', dark ? 'dark' : 'light'); } catch (e) {} });

  var UA = navigator.userAgent || '';
  var os = /Android/.test(UA) ? 'and' : (/iPhone|iPad|iPod/.test(UA) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) ? 'ios' : /Windows/.test(UA) ? 'win' : /Mac/.test(UA) ? 'mac' : /Linux|X11/.test(UA) ? 'lin' : '';
  var ICON = {
    and: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/></svg>',
    ios: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="3"/><path d="M10 5h4"/></svg>',
    desk: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>'
  };
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function card(id, icon, title, steps, url, btn, info) {
    var rec = os === id, c = document.createElement('article');
    c.className = 'card ap-card' + (rec ? ' rec' : '') + (url ? '' : ' ap-soon');
    var act = url ? '<a class="btn pri block" href="' + esc(url) + '" rel="noopener"' + (/^\/download\//.test(url) ? ' download' : '') + '>' + esc(btn) + '</a>' : '<p class="ap-note">' + esc(info || S.na) + '</p>';
    c.innerHTML = (rec ? '<span class="ap-tag">' + esc(S.rec) + '</span>' : '') + '<h2>' + icon + esc(title) + '</h2><ol>' + steps.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ol>' + act;
    return c;
  }
  function render(info) {
    var g = document.getElementById('grid'); g.innerHTML = '';
    var f = (info && info.files) || {}, items = [
      ['and', ICON.and, S.and, S.andS, f.android, S.dl + ' ' + S.apk],
      ['ios', ICON.ios, S.ios, S.iosS, null, ''],
      ['win', ICON.desk, S.win, S.winS, f.windows, S.dl + ' .exe'],
      ['mac', ICON.desk, S.mac, S.macS, f.mac, S.dl + ' .dmg'],
      ['lin', ICON.desk, S.lin, S.linS, f.linux, S.dl + ' AppImage']
    ];
    items.forEach(function (it) {
      var c = card(it[0], it[1], it[2], it[3], it[4], it[5], it[0] === 'ios' ? S.pwa : '');
      if (it[0] === 'ios') { var a = document.createElement('button'); a.type = 'button'; a.className = 'btn pri block'; a.textContent = S.inst; a.setAttribute('data-install', ''); a.setAttribute('data-force-link', ''); a.addEventListener('click', function () { if (window.TTAApp) window.TTAApp.install(); }); c.querySelector('.ap-note') && c.querySelector('.ap-note').remove(); c.appendChild(a); }
      g.appendChild(c);
    });
    if (os && g.children.length) { var idx = { and: 0, ios: 1, win: 2, mac: 3, lin: 4 }[os]; if (idx > 0) g.insertBefore(g.children[idx], g.firstChild); }
    if (os !== 'ios') {
      var p = document.createElement('article'); p.className = 'card ap-card';
      p.innerHTML = '<h2>' + ICON.desk + 'PWA</h2><p>' + esc(S.pwa) + '</p>';
      var b = document.createElement('button'); b.type = 'button'; b.className = 'btn block'; b.textContent = S.inst; b.setAttribute('data-install', ''); b.setAttribute('data-force-link', '');
      b.addEventListener('click', function () { if (window.TTAApp) window.TTAApp.install(); });
      p.appendChild(b); g.appendChild(p);
    }
    if (window.TTAApp) window.TTAApp.wire();
  }
  render(null);
  fetch('/api/app/info', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(render).catch(function () {});
})();
