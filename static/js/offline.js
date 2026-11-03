(function () {
  var b = document.getElementById('retry'), a = document.getElementById('auto');
  function go() { location.replace('/welcome'); }
  b.addEventListener('click', go);
  window.addEventListener('online', go);
  var n = 15;
  var t = setInterval(function () { n--; a.textContent = 'إعادة محاولة تلقائية بعد ' + n + ' ثانية'; if (n <= 0) { clearInterval(t); go(); } }, 1000);
})();
