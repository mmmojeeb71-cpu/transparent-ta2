/* يُحمَّل في <head> بشكل متزامن لتفادي وميض الثيم (CLS/FOUC). لا يستخدم أي style مضمّن.
   الخادم يسبق هذا الملف بـ TTA_THEME = { mode: both|light|dark, def: light|dark } من إعدادات مدير المنصة.
   mode=both: للمستخدم التبديل (اختياره المحفوظ يغلب)، وإن لم يختر فالرئيسي def. mode=light/dark: مظهر واحد مفروض وتُخفى أزرار التبديل. */
(function () {
  var C = (typeof TTA_THEME !== 'undefined' && TTA_THEME) || { mode: 'both', def: 'light' };
  var mode = C.mode === 'light' || C.mode === 'dark' ? C.mode : 'both', def = C.def === 'dark' ? 'dark' : 'light';
  var t = null;
  if (mode === 'both') {
    try { t = localStorage.getItem('tta_theme'); } catch (e) {}
    if (t !== 'light' && t !== 'dark') t = def;
  } else {
    t = mode;
    document.documentElement.setAttribute('data-theme-lock', '1');
  }
  document.documentElement.setAttribute('data-theme', t);
  try { if (localStorage.getItem('tta_g') === 'f' && localStorage.getItem('tta_token')) document.documentElement.setAttribute('data-g', 'f'); } catch (e) {}
  window.setTheme = function (v) {
    if (mode !== 'both') return;
    document.documentElement.setAttribute('data-theme', v);
    try { localStorage.setItem('tta_theme', v); } catch (e) {}
  };
})();
