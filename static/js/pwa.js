/* تثبيت التطبيق (PWA): تسجيل الـ Service Worker + زر «تحميل التطبيق» + شريط التثبيت الذكي.
   - أندرويد/ويندوز/كروم/إيدج: مطالبة التثبيت الأصلية. آيفون: خطوات «إضافة إلى الشاشة الرئيسية». غير ذلك: صفحة /app.
   - لا يظهر داخل التطبيقات الأصلية (UA يحتوي TTAApp) ولا بعد التثبيت (display-mode: standalone). */
(function () {
  var UA = navigator.userAgent || '';
  var inApp = /TTAApp/.test(UA) || (window.matchMedia && matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var T = {
    ar: { install: 'تثبيت التطبيق', bar: 'ثبّت تطبيق Transparent TA لوصول أسرع', later: 'لاحقاً', iosT: 'التثبيت على الآيفون', i1: 'افتح هذا الموقع في متصفح Safari', i2: 'اضغط زر المشاركة', i3: 'اختر «إضافة إلى الشاشة الرئيسية»', ok: 'حسناً' },
    en: { install: 'Install app', bar: 'Install the Transparent TA app for faster access', later: 'Later', iosT: 'Install on iPhone', i1: 'Open this site in Safari', i2: 'Tap the Share button', i3: 'Choose "Add to Home Screen"', ok: 'OK' },
    fr: { install: "Installer l'app", bar: "Installez l'application Transparent TA pour un accès plus rapide", later: 'Plus tard', iosT: "Installer sur l'iPhone", i1: 'Ouvrez ce site dans Safari', i2: 'Touchez le bouton Partager', i3: 'Choisissez « Sur l’écran d’accueil »', ok: 'OK' },
    es: { install: 'Instalar la app', bar: 'Instala la app Transparent TA para acceder más rápido', later: 'Más tarde', iosT: 'Instalar en iPhone', i1: 'Abre este sitio en Safari', i2: 'Toca el botón Compartir', i3: 'Elige «Añadir a pantalla de inicio»', ok: 'Aceptar' },
    tr: { install: 'Uygulamayı yükle', bar: 'Daha hızlı erişim için Transparent TA uygulamasını yükleyin', later: 'Sonra', iosT: "iPhone'a yükle", i1: "Bu siteyi Safari'de açın", i2: 'Paylaş düğmesine dokunun', i3: '«Ana Ekrana Ekle» seçeneğini seçin', ok: 'Tamam' },
    ru: { install: 'Установить приложение', bar: 'Установите приложение Transparent TA для быстрого доступа', later: 'Позже', iosT: 'Установка на iPhone', i1: 'Откройте сайт в Safari', i2: 'Нажмите кнопку «Поделиться»', i3: 'Выберите «На экран “Домой”»', ok: 'ОК' },
    zh: { install: '安装应用', bar: '安装 Transparent TA 应用，访问更快捷', later: '稍后', iosT: '在 iPhone 上安装', i1: '用 Safari 打开本网站', i2: '点按“分享”按钮', i3: '选择“添加到主屏幕”', ok: '好的' },
    ur: { install: 'ایپ انسٹال کریں', bar: 'تیز رسائی کے لیے Transparent TA ایپ انسٹال کریں', later: 'بعد میں', iosT: 'آئی فون پر انسٹال کریں', i1: 'اس سائٹ کو Safari میں کھولیں', i2: 'شیئر بٹن دبائیں', i3: '«ہوم اسکرین میں شامل کریں» منتخب کریں', ok: 'ٹھیک ہے' }
  };
  function lang() { var l = (document.documentElement.getAttribute('lang') || 'ar').slice(0, 2); try { var s = localStorage.getItem('tta_lang'); if (s && T[s] && !document.documentElement.hasAttribute('data-ssr')) l = s; } catch (e) {} return T[l] ? l : 'ar'; }
  function t(k) { return T[lang()][k]; }
  var dp = null, iOS = /iPhone|iPad|iPod/.test(UA) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

  if ('serviceWorker' in navigator && location.protocol === 'https:' || location.hostname === 'localhost') {
    window.addEventListener('load', function () { navigator.serviceWorker.register('/sw.js').catch(function () {}); });
  }
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); dp = e; });
  window.addEventListener('appinstalled', function () { dp = null; hide(); try { localStorage.setItem('tta_installed', '1'); } catch (e) {} });

  var G = {
    ar: ['التثبيت من المتصفح', 'افتح قائمة المتصفح (⋮ أو ⋯)', 'اختر «تثبيت التطبيق» أو «إضافة إلى الشاشة الرئيسية»'],
    en: ['Install from the browser', 'Open the browser menu (⋮ or ⋯)', 'Choose "Install app" or "Add to Home screen"'],
    fr: ['Installer depuis le navigateur', 'Ouvrez le menu du navigateur (⋮ ou ⋯)', 'Choisissez « Installer l’application » ou « Ajouter à l’écran d’accueil »'],
    es: ['Instalar desde el navegador', 'Abre el menú del navegador (⋮ o ⋯)', 'Elige «Instalar app» o «Añadir a pantalla de inicio»'],
    tr: ['Tarayıcıdan yükle', 'Tarayıcı menüsünü açın (⋮ veya ⋯)', '«Uygulamayı yükle» veya «Ana ekrana ekle» seçin'],
    ru: ['Установка из браузера', 'Откройте меню браузера (⋮ или ⋯)', 'Выберите «Установить приложение» или «Добавить на главный экран»'],
    zh: ['从浏览器安装', '打开浏览器菜单（⋮ 或 ⋯）', '选择“安装应用”或“添加到主屏幕”'],
    ur: ['براؤزر سے انسٹال کریں', 'براؤزر مینو کھولیں (⋮ یا ⋯)', '«ایپ انسٹال کریں» یا «ہوم اسکرین میں شامل کریں» منتخب کریں']
  };
  function sheet(kind) {
    var d = document.createElement('dialog'); d.className = 'modal';
    var g = G[lang()], ttl = kind === 'ios' ? t('iosT') : g[0], l1 = kind === 'ios' ? [t('i1'), t('i2'), t('i3')] : [g[1], g[2]];
    d.innerHTML = '<div class="mbox"><div class="card pwa-sheet"><div class="mhead"><h2>' + ttl + '</h2></div><ol>' + l1.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ol><button type="button" class="btn pri block mt-4">' + t('ok') + '</button></div></div>';
    d.addEventListener('click', function (e) { if (e.target === d || e.target.tagName === 'BUTTON') d.close(); });
    d.addEventListener('close', function () { d.remove(); });
    document.body.appendChild(d); d.showModal();
  }
  /* تثبيت PWA فقط (مطالبة المتصفح، أو خطوات يدوية). */
  function pwa() {
    if (dp) { var p = dp; dp = null; p.prompt(); return p.userChoice.catch(function () {}); }
    sheet(iOS ? 'ios' : 'browser');
  }
  var infoP = null;
  function info() { return infoP || (infoP = fetch('/api/app/info', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).catch(function () { return null; })); }
  function direct(i) {
    if (!i) return null; var f = i.files || {};
    if (/Android/.test(UA)) return i.play || f.android;
    if (iOS) return i.ios;
    if (/Windows/.test(UA)) return f.windows;
    if (/Macintosh|Mac OS X/.test(UA)) return f.mac;
    return null;
  }
  /* الزر الذكي: تنزيل مباشر لما يناسب جهاز الزائر؛ وإلا PWA؛ وإلا صفحة /app. */
  function install() {
    return info().then(function (i) {
      var u = direct(i);
      if (u) { if (/^https?:\/\//.test(u) && u.indexOf(location.origin) !== 0) window.open(u, '_blank', 'noopener'); else location.href = u; return; }
      if (dp || iOS) return pwa();
      if (/\/app\/?$/.test(location.pathname)) return pwa();
      location.href = '/app';
    });
  }
  function hide() { [].forEach.call(document.querySelectorAll('[data-install]'), function (b) { b.classList.add('hide'); }); var bar = document.getElementById('pwaBar'); if (bar) bar.classList.remove('on'); }
  function wire() {
    [].forEach.call(document.querySelectorAll('[data-install]:not([data-w])'), function (b) {
      b.setAttribute('data-w', '1');
      if (inApp) { b.classList.add('hide'); return; }
      b.addEventListener('click', function (e) { if (b.hasAttribute('data-force-link')) return; e.preventDefault(); install(); });
    });
  }
  function bar() {
    if (inApp || !/landing|login|content/.test(document.body.getAttribute('data-page') || '')) return;
    if (!(matchMedia('(pointer: coarse)').matches)) return;
    try { if (localStorage.getItem('tta_installed') === '1') return; var d = +localStorage.getItem('tta_bar_dismiss') || 0; if (Date.now() - d < 7 * 864e5) return; } catch (e) {}
    var el = document.createElement('div'); el.id = 'pwaBar'; el.className = 'pwa-bar'; el.setAttribute('role', 'region'); el.setAttribute('data-no-i18n', '');
    el.innerHTML = '<img src="/static/img/icon-192.png" alt="" width="44" height="44"><p>' + t('bar') + '</p><button type="button" class="btn pri sm" data-x="i">' + t('install') + '</button><button type="button" class="btn sm" data-x="c">' + t('later') + '</button>';
    el.addEventListener('click', function (e) {
      var k = e.target.getAttribute && e.target.getAttribute('data-x'); if (!k) return;
      if (k === 'i') install(); else { try { localStorage.setItem('tta_bar_dismiss', String(Date.now())); } catch (x) {} }
      if (k === 'c') el.classList.remove('on');
    });
    document.body.appendChild(el); setTimeout(function () { el.classList.add('on'); }, 2500);
  }
  document.addEventListener('DOMContentLoaded', function () { wire(); bar(); });
  window.TTAApp = { install: install, pwa: pwa, inApp: inApp, ios: iOS, wire: wire };
})();
