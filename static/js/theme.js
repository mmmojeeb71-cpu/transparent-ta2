/* يُحمَّل في <head> بشكل متزامن لتفادي وميض الثيم (CLS/FOUC). لا يستخدم أي style مضمّن. */
(function () {
  var t = null;
  try { t = localStorage.getItem('tta_theme'); } catch (e) {}
  if (t !== 'light' && t !== 'dark') {
    t = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  }
  document.documentElement.setAttribute('data-theme', t);
  window.setTheme = function (v) {
    document.documentElement.setAttribute('data-theme', v);
    try { localStorage.setItem('tta_theme', v); } catch (e) {}
  };
})();
