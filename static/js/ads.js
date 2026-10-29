/* الإعلانات: لا يوجد أي كود إعلان هنا. تُضاف الأكواد من لوحة مدير النظام (/super ← الإعلانات).
   الأماكن: عناصر [data-ad="اسم_المكان"] تُملأ تلقائياً. اللحظات البينية (دخول/رفع/تنزيل/تعليق) تُعرض في نافذة بعدّاد.
   لا تُعرض إعلانات أثناء الكويز (document.body.dataset.noads) ولا نوافذ بينية في التحضير والكويز إطلاقاً. */
(function () {
  var cfg = { on: false, sub: null, slots: {}, moments: {} }, ready = false;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  function tok() { try { return localStorage.getItem('tta_token') || ''; } catch (e) { return ''; } }
  function put(el, code) {            // يحقن الكود ويُشغّل سكربتاته (شبكات الإعلانات تحتاج ذلك)
    el.textContent = '';
    try { el.appendChild(document.createRange().createContextualFragment(code)); } catch (e) {}
  }
  function fill(root) {
    if (!cfg.on) return;
    [].forEach.call((root || document).querySelectorAll('[data-ad]:not([data-filled])'), function (el) {
      var code = cfg.slots[el.getAttribute('data-ad')];
      if (!code) return;
      el.setAttribute('data-filled', '1');
      var lab = document.createElement('small'); lab.className = 'ad-label'; lab.textContent = 'إعلان';
      var box = document.createElement('div'); box.className = 'ad-box'; put(box, code);
      el.appendChild(lab); el.appendChild(box); el.classList.remove('hide');
    });
  }
  function mount(page) {
    var c = $('.container') || $('main'); if (!c || !page) return;
    function mk(n, where) { var a = document.createElement('aside'); a.className = 'ad-slot hide'; a.setAttribute('data-ad', n); a.setAttribute('aria-label', 'إعلان'); return a; }
    if (!$('[data-ad="' + page + '_top"]')) c.insertBefore(mk(page + '_top'), c.firstChild);
    if (!$('[data-ad="' + page + '_bottom"]')) c.appendChild(mk(page + '_bottom'));
    var nav = $('.nav'), foot = nav && $('.nav-foot', nav);
    if (nav && foot && !$('[data-ad="' + page + '_side"]')) nav.insertBefore(mk(page + '_side'), foot);
  }
  function count(k) { var n = 0; try { n = parseInt(localStorage.getItem('tta_adc_' + k) || '0', 10) + 1; localStorage.setItem('tta_adc_' + k, String(n)); } catch (e) { n = 1; } return n; }
  function dlg(html, label) {
    var d = document.createElement('dialog'); d.className = 'modal'; d.setAttribute('aria-label', label);
    d.innerHTML = '<div class="mbox"><div class="card">' + html + '</div></div>';
    d.addEventListener('close', function () { d.remove(); }); document.body.appendChild(d);
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
    return d;
  }
  function moment(k) {
    var m = cfg.on && cfg.moments[k]; if (!m || document.body.dataset.noads) return;
    if (count(k) % (m.every || 1) !== 0) return;
    var left = m.seconds || 5;
    var d = dlg('<div class="row between"><h2 class="fs-lg">إعلان</h2><span class="badge" role="timer" id="adT"></span></div><div class="ad-box ad-inter" id="adB"></div>' +
      '<div class="row mt-4"><button type="button" class="btn pri" id="adX" disabled>متابعة</button>' + (cfg.sub ? '<button type="button" class="btn gold" id="adS">' + (cfg.sub.label || 'اشترك بلا إعلانات') + '</button>' : '') + '</div>', 'إعلان');
    put($('#adB', d), m.code);
    var t = $('#adT', d), x = $('#adX', d);
    t.textContent = 'يمكنك المتابعة بعد ' + left + ' ث';
    var iv = setInterval(function () {
      left--; if (left <= 0) { clearInterval(iv); t.textContent = 'يمكنك المتابعة الآن'; x.disabled = false; x.focus(); } else t.textContent = 'يمكنك المتابعة بعد ' + left + ' ث';
    }, 1000);
    x.addEventListener('click', function () { d.close(); });
    var s = $('#adS', d); if (s) s.addEventListener('click', function () { d.close(); subscribe(); });
    d.addEventListener('cancel', function (e) { if (left > 0) e.preventDefault(); });      // لا إغلاق بـ Esc قبل انتهاء العدّاد
    d.addEventListener('close', function () { clearInterval(iv); });
  }
  function subscribe() {
    if (!cfg.sub) return;
    var d = dlg('<div class="row between"><h2 class="fs-lg">' + esc2(cfg.sub.label) + '</h2><button type="button" class="btn icon sm" id="sx" aria-label="إغلاق">✕</button></div>' +
      '<p class="muted mt-3">' + esc2(cfg.sub.note) + '</p><div id="sc" class="mt-4"></div>' + (cfg.sub.url ? '<p class="mt-4"><a class="btn gold" id="su" target="_blank" rel="noopener noreferrer">الدفع والاشتراك</a></p>' : ''), 'اشتراك');
    if (cfg.sub.code) put($('#sc', d), cfg.sub.code);
    var u = $('#su', d); if (u) u.href = cfg.sub.url;
    $('#sx', d).addEventListener('click', function () { d.close(); });
  }
  function esc2(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fab() {
    if (!cfg.sub || $('.ads-fab')) return;
    var b = document.createElement('button'); b.type = 'button'; b.className = 'btn gold sm ads-fab'; b.textContent = cfg.sub.label || 'اشترك بلا إعلانات';
    b.addEventListener('click', subscribe); document.body.appendChild(b);
  }
  function hook(method, path) {       // يُستدعى من api() بعد نجاح الطلب
    if (!ready) return;
    if (method === 'POST' && path === '/api/materials') moment('upload');
    else if (method === 'POST' && /^\/api\/materials\/\d+\/comments$/.test(path)) moment('comment_add');
    else if (method === 'DELETE' && /^\/api\/comments\/\d+$/.test(path)) moment('comment_delete');
    else if (method === 'GET' && /^\/api\/files\/\d+$/.test(path)) moment('download');
  }
  function init() {
    var page = document.body.getAttribute('data-page') || '';
    if (!page || page === 'report') return;
    var h = {}; if (tok()) h.Authorization = 'Bearer ' + tok();
    fetch('/api/ads/config', { headers: h }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (!d) return; cfg.sub = d.sub || null; ready = true;
      if (d.on) {
        cfg.on = true; cfg.slots = d.slots || {}; cfg.moments = d.moments || {};
        if (d.head) { var hd = document.createElement('div'); put(hd, d.head); [].slice.call(hd.childNodes).forEach(function (n) { document.head.appendChild(n); }); }
        mount(page); fill(document);
        new MutationObserver(function () { fill(document); }).observe(document.body, { childList: true, subtree: true });
        try { if (sessionStorage.getItem('tta_login_ad') === '1') { sessionStorage.removeItem('tta_login_ad'); if (page === 'admin' || page === 'student') moment('login'); } } catch (e) {}
      }
      if (page !== 'landing' && page !== 'login') fab();
    }).catch(function () {});
  }
  window.TTAds = { hook: hook, moment: moment, fill: fill, subscribe: subscribe, html: function (n) { return '<aside class="ad-slot hide" data-ad="' + n + '" aria-label="إعلان"></aside>'; } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
