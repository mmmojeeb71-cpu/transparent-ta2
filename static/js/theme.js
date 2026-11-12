/* يُحمَّل في <head> بشكل متزامن لتفادي وميض الثيم (CLS/FOUC). لا يستخدم أي style مضمّن. */
(function () {
  var t = null;
  try { t = localStorage.getItem('tta_theme'); } catch (e) {}
  if (t !== 'light' && t !== 'dark') {
    t = 'light';   // الأساس فاتح؛ الداكن اختيار صريح من المستخدم
  }
  document.documentElement.setAttribute('data-theme', t);
  window.setTheme = function (v) {
    document.documentElement.setAttribute('data-theme', v);
    try { localStorage.setItem('tta_theme', v); } catch (e) {}
  };
})();
