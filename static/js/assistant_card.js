/* فقاعة المشكلة التلقائية: عند فشل طلب أو خطأ في الصفحة تظهر بطاقة صغيرة تشرح ما حدث وما يفعله المستخدم (بلا تدخل منه، تختفي وحدها).
   الحل يأتي من الخادم (/api/assistant/problem: حتمي ومن دليل المنصة)، ولا تدّعي البطاقة أنها نفّذت شيئاً؛ التنفيذ يتطلب نقرة وموافقة. */
(function () {
  'use strict';
  var api = window.api;
  if (typeof api !== 'function') return;
  var EN = localStorage.getItem('tta_lang') === 'en', RECENT = [], LAST = 0, SEEN = {}, CARD = null, TM = null, JS_AT = 0;
  var T = EN ? { t: 'Transparent TA assistant', fix: 'Problem detected', happened: 'What happened', steps: 'What to do', ask: 'Ask the assistant', close: 'Close', ok: 'Did this help?', run: 'Run', done: 'Done', thanks: 'Thanks!' }
             : { t: 'مساعد Transparent TA الذكي', fix: 'تم رصد مشكلة', happened: 'ما حدث', steps: 'ما العمل', ask: 'اسأل المساعد', close: 'إغلاق', ok: 'هل حل مشكلتك؟', run: 'تنفيذ', done: 'تم', thanks: 'شكراً!' };
  var LOCAL = { title: EN ? 'No connection to the server' : 'لا يوجد اتصال بالخادم', steps: EN ? ['Check your internet and retry.', 'Reload the page.'] : ['تأكد أن الإنترنت يعمل ثم أعد المحاولة.', 'حدّث الصفحة (Ctrl+F5).'] };
  function h(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function hide() { if (CARD) { CARD.remove(); CARD = null; } clearTimeout(TM); }
  function arm() { clearTimeout(TM); TM = setTimeout(function () { if (CARD && !CARD.matches(':hover') && !CARD.contains(document.activeElement)) hide(); else arm(); }, 30000); }
  function show(d, msg) {
    hide(); var c = h('aside', 'pb'); c.setAttribute('role', 'status'); c.setAttribute('aria-live', 'polite'); c.setAttribute('data-no-i18n', ''); c.dir = EN ? 'ltr' : 'rtl';
    var hd = h('div', 'pb-h'), im = h('img'); im.src = '/static/img/ai-bot.webp'; im.alt = ''; im.width = im.height = 36; hd.appendChild(im); hd.appendChild(h('b', '', T.t));
    var x = h('button', 'pb-x', '✕'); x.type = 'button'; x.setAttribute('aria-label', T.close); x.onclick = hide; hd.appendChild(x); c.appendChild(hd);
    var b = h('div', 'pb-b'); b.appendChild(h('p', 'pb-t', '✅ ' + T.fix + ': ' + d.title));
    if (d.happened) { var w = h('p', 'pb-w'); w.appendChild(h('b', '', T.happened + ': ')); w.appendChild(document.createTextNode(d.happened)); b.appendChild(w); }
    if (d.steps && d.steps.length) { b.appendChild(h('b', 'pb-s', T.steps + ':')); var ol = h('ol'); d.steps.forEach(function (s) { ol.appendChild(h('li', '', s)); }); b.appendChild(ol); }
    var row = h('div', 'pb-r');
    (d.actions || []).forEach(function (a) {
      var ab = h('button', 'pb-a', '🛠 ' + a.label); ab.type = 'button'; ab.title = a.desc;
      ab.onclick = function () {
        if (!window.confirm(a.label + '\n\n' + a.desc)) return; ab.disabled = true;
        if (a.runs === 'client' && !a.token) { window.TTA_ASSISTANT && window.TTA_ASSISTANT.clientAct('clear_cache_reload'); return; }
        api(`/api/assistant/actions/${encodeURIComponent(a.token)}/run`, { method: 'POST' }).then(function (r) { ab.textContent = '✓ ' + T.done; if (r.client && window.TTA_ASSISTANT) window.TTA_ASSISTANT.clientAct(r.client); }, function (e) { ab.disabled = false; ab.textContent = e.message; });
      };
      row.appendChild(ab);
    });
    var ak = h('button', 'pb-a pri', T.ask); ak.type = 'button'; ak.onclick = function () { hide(); if (window.TTA_ASSISTANT) window.TTA_ASSISTANT.ask((EN ? 'I had this problem: ' : 'واجهتني هذه المشكلة: ') + (msg || d.title)); }; row.appendChild(ak); b.appendChild(row);
    var f = h('div', 'pb-f', T.ok), y = h('button', '', '👍'), n = h('button', '', '👎'); [y, n].forEach(function (k) { k.type = 'button'; k.onclick = function () { f.textContent = T.thanks; }; f.appendChild(k); }); b.appendChild(f);
    c.appendChild(b); c.addEventListener('mouseleave', arm); document.body.appendChild(c); CARD = c; arm();
  }
  function handle(dt) {
    var now = Date.now(); RECENT = RECENT.filter(function (t) { return now - t < 120000; }); RECENT.push(now);
    var st = +dt.status || 0, strong = st === 0 || st >= 500 || st === 403 || st === 413 || st === 429 || st === -1;
    if (!strong && RECENT.length < 2) return;                          // أخطاء التحقق العادية لا تُزعج إلا إذا تكررت
    var key = dt.path + ':' + st; if (SEEN[key] && now - SEEN[key] < 300000) return; if (now - LAST < 45000) return;
    if (document.querySelector('.ai-p.open')) return;
    SEEN[key] = LAST = now;
    api('/api/assistant/problem', { method: 'POST', body: { status: st < 0 ? 0 : st, message: String(dt.message || '').slice(0, 300), path: String(dt.path || '').slice(0, 120), page: location.pathname } })
      .then(function (d) { show(d, dt.message); }, function () { if (!navigator.onLine || st === 0) show({ title: LOCAL.title, steps: LOCAL.steps, happened: dt.message, actions: [] }, dt.message); });
  }
  window.addEventListener('tta:problem', function (e) { handle(e.detail || {}); });
  window.addEventListener('error', function (e) { if (!e.filename || e.filename.indexOf(location.origin) !== 0) return; var n = Date.now(); if (n - JS_AT < 600000) return; JS_AT = n; handle({ status: 500, path: '#js', message: 'خطأ في الصفحة' }); });
  window.addEventListener('offline', function () { handle({ status: 0, path: '#offline', message: EN ? 'Connection lost' : 'انقطع الاتصال بالإنترنت' }); });
})();
