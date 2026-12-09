(function () {
  'use strict';
  var RM = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var LAB = { institutions: 'مؤسسة تعليمية', teachers: 'معيد ودكتور', students: 'طالب', attendance: 'تسجيل حضور', quizzes: 'اختبار' };
  var ORD = ['institutions', 'teachers', 'students', 'attendance', 'quizzes'];
  function fmt(n) { try { return n.toLocaleString('ar-EG'); } catch (e) { return String(n); } }
  function count(el, to) {
    if (RM || to < 20) { el.textContent = fmt(to); return; }
    var t0 = performance.now(), D = 1100;
    (function f(t) { var p = Math.min(1, (t - t0) / D), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt(Math.round(to * e)); if (p < 1) requestAnimationFrame(f); })(t0);
  }
  var live = document.getElementById('live'), ul = document.getElementById('prLive');
  if (live && ul) fetch('/api/public/stats').then(function (r) { return r.ok ? r.json() : {}; }).then(function (d) {
    var ks = ORD.filter(function (k) { return d[k] > 0; });
    if (!ks.length) return;
    ks.forEach(function (k) { var li = document.createElement('li'), b = document.createElement('b'), s = document.createElement('span'); b.textContent = '0'; s.textContent = LAB[k]; li.appendChild(b); li.appendChild(s); ul.appendChild(li); b._to = d[k]; });
    live.hidden = false;
    var run = function () { Array.prototype.forEach.call(ul.querySelectorAll('b'), function (b) { count(b, b._to); }); };
    if ('IntersectionObserver' in window) { var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { io.disconnect(); run(); } }); io.observe(live); } else run();
  }).catch(function () {});

  var seg = document.querySelector('.pr-seg');
  if (seg) {
    var tabs = Array.prototype.slice.call(seg.querySelectorAll('[role=tab]'));
    var sel = function (t, f) {
      tabs.forEach(function (x) { var on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; var p = document.getElementById(x.getAttribute('aria-controls')); p.hidden = !on; p.classList.toggle('on', on); });
      if (f) t.focus();
    };
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { sel(t); });
      t.addEventListener('keydown', function (e) {
        var d = e.key === 'ArrowLeft' ? 1 : e.key === 'ArrowRight' ? -1 : 0; /* RTL: اليسار = التالي */
        if (d) { e.preventDefault(); sel(tabs[(i + d + tabs.length) % tabs.length], true); }
      });
    });
    var h = (location.hash || '').replace('#', '');
    var m = { 'path-o': 'o', 'path-s': 's' }[h]; if (m) sel(document.getElementById('pt-' + m));
  }
})();

/* ── إضافات: شريط أرقام مصغّر، بحث، توهج تتبّع المؤشر، زر العودة للأعلى ── */
(function () {
  'use strict';
  var LAB = { institutions: 'مؤسسة', teachers: 'معيد ودكتور', students: 'طالب' };
  var minis = document.querySelectorAll('[data-live]');
  if (minis.length) fetch('/api/public/stats').then(function (r) { return r.ok ? r.json() : {}; }).then(function (d) {
    Object.keys(LAB).forEach(function (k) {
      if (!(d[k] > 0)) return;
      Array.prototype.forEach.call(minis, function (u) { var li = document.createElement('li'), b = document.createElement('b'); b.textContent = d[k].toLocaleString('ar-EG'); li.appendChild(b); li.appendChild(document.createTextNode(LAB[k])); u.appendChild(li); });
    });
  }).catch(function () {});

  function norm(s) { return (s || '').toLowerCase().replace(/[ً-ْـ]/g, '').replace(/[أإآ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه'); }
  var inp = document.getElementById('prSearch');
  if (inp) {
    var items = Array.prototype.slice.call(document.querySelectorAll('.sx-card, .hm-faq details'));
    var empty = document.getElementById('prEmpty');
    inp.addEventListener('input', function () {
      var q = norm(inp.value.trim()), n = 0;
      items.forEach(function (c) { var ok = !q || norm(c.textContent).indexOf(q) > -1; c.hidden = !ok; if (ok) n++; if (q && ok && c.tagName === 'DETAILS') c.open = true; });
      Array.prototype.forEach.call(document.querySelectorAll('.sx-group'), function (h) { var g = h.nextElementSibling, any = g && g.querySelector('.sx-card:not([hidden])'); h.hidden = !any; if (g) g.hidden = !any; });
      if (empty) empty.hidden = n > 0;
    });
  }

  if (!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) {
    var fx = document.querySelectorAll('.sx-card, .mx-b, .pr-card, .pr-live-list li');
    Array.prototype.forEach.call(fx, function (e) {
      e.classList.add('pr-fx');
      e.addEventListener('pointermove', function (ev) { var r = e.getBoundingClientRect(); e.style.setProperty('--mx', (ev.clientX - r.left) + 'px'); e.style.setProperty('--my', (ev.clientY - r.top) + 'px'); });
    });
  }

  if (document.body.scrollHeight > window.innerHeight * 2.2) {
    var t = document.createElement('button'); t.type = 'button'; t.className = 'pr-top'; t.setAttribute('aria-label', 'العودة للأعلى');
    t.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>';
    t.onclick = function () { window.scrollTo({ top: 0, behavior: 'smooth' }); }; document.body.appendChild(t);
    window.addEventListener('scroll', function () { t.classList.toggle('on', window.scrollY > window.innerHeight * 1.2); }, { passive: true });
  }
})();
