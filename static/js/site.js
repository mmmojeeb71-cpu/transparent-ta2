/* صفحات المحتوى: مظهر، لغة، تقدّم القراءة، فهرس نشط، نموذج التواصل. بلا أي style مضمّن. */
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); }, $$ = function (s, r) { return [].slice.call((r || document).querySelectorAll(s)); };
  var th = $('#sxTheme');
  if (th) {
    var sync = function () { th.setAttribute('aria-pressed', document.documentElement.getAttribute('data-theme') === 'light' ? 'true' : 'false'); };
    sync(); th.addEventListener('click', function () { window.setTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light'); sync(); });
  }
  $$('.sx-langs a').forEach(function (a) { a.addEventListener('click', function () { try { localStorage.setItem('tta_lang', a.getAttribute('data-lang')); } catch (e) {} }); });
  document.addEventListener('click', function (e) { var d = $('.sx-lang[open]'); if (d && !d.contains(e.target)) d.removeAttribute('open'); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { var d = $('.sx-lang[open]'); if (d) { d.removeAttribute('open'); $('summary', d).focus(); } } });
  var hd = $('#sxhead'), bg = $('#sxburger');
  if (hd) {
    var scr = function () { hd.classList.toggle('scrolled', window.scrollY > 8); };
    scr(); window.addEventListener('scroll', scr, { passive: true });
    if (bg) {
      var setOpen = function (o) { hd.classList.toggle('open', o); bg.setAttribute('aria-expanded', o ? 'true' : 'false'); };
      bg.addEventListener('click', function () { setOpen(!hd.classList.contains('open')); });
      $$('#sxnav a').forEach(function (a) { a.addEventListener('click', function () { setOpen(false); }); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && hd.classList.contains('open')) { setOpen(false); bg.focus(); } });
    }
  }
  var bar = $('#sxp');
  if (bar) {
    var tick = function () { var h = document.documentElement; var m = h.scrollHeight - h.clientHeight; bar.style.transform = 'scaleX(' + (m > 0 ? Math.min(1, h.scrollTop / m) : 0) + ')'; };
    window.addEventListener('scroll', tick, { passive: true }); tick();
  }
  var links = $$('.sx-side .sx-toc a');
  if (links.length && 'IntersectionObserver' in window) {
    var map = {}; links.forEach(function (a) { map[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting && map[e.target.id]) { links.forEach(function (l) { l.classList.remove('on'); }); map[e.target.id].classList.add('on'); } }); }, { rootMargin: '-20% 0px -70% 0px' });
    $$('.sx-sec').forEach(function (s) { io.observe(s); });
  }
  var f = $('#cf');
  if (f) f.addEventListener('submit', function (e) {
    e.preventDefault(); var st = $('#cs'), b = $('button', f);
    var body = { name: $('#cn').value, email: $('#ce').value, message: $('#cm').value, website: $('#cw').value };
    b.disabled = true; st.textContent = '…';
    fetch('/api/contact', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) { st.textContent = x.ok ? (document.documentElement.getAttribute('data-ok') || '✓') : (typeof x.d.detail === 'string' ? x.d.detail : '✗'); if (x.ok) f.reset(); })
      .catch(function () { st.textContent = '✗'; }).then(function () { b.disabled = false; });
  });
})();
