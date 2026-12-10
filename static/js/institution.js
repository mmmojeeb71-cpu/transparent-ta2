(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); };
  var M = null, qs = new URLSearchParams(location.search);
  function show(id, on) { $(id).classList.toggle('hide', !on); }
  function err(m) { var n = $('err'); n.textContent = m; show('err', true); setTimeout(function () { show('err', false); }, 7000); }
  function ok(m) { var n = $('ok'); n.textContent = m; show('ok', true); }
  function upst(msg, cls) {
    var e = document.getElementById('upst');
    if (!e) { e = document.createElement('div'); e.id = 'upst'; e.setAttribute('role', 'status'); e.className = 'warnbox'; e.style.cssText = 'position:fixed;inset-inline:12px;bottom:12px;z-index:90;text-align:center;font-weight:600'; document.body.appendChild(e); }
    e.textContent = msg; e.style.display = msg ? '' : 'none'; e.style.borderColor = cls === 'err' ? '#c0392b' : cls === 'ok' ? '#1a9a5b' : '';
    clearTimeout(e._t); if (cls) e._t = setTimeout(function () { e.style.display = 'none'; }, cls === 'err' ? 8000 : 2500);
  }
  var NETERR = 'تعذّر الاتصال بالخادم. تحقق من الإنترنت وأعد المحاولة.';
  function post(u, body, json) {
    return new Promise(function (res, rej) {
      var x = new XMLHttpRequest(), up = !json && body && typeof FormData !== 'undefined' && body instanceof FormData, hasFile = false;
      if (up) { try { body.forEach(function (v) { if (v && v.size > 0) hasFile = true; }); } catch (e) {} }
      x.open('POST', u); if (json) x.setRequestHeader('Content-Type', 'application/json');
      if (hasFile) { upst('⏳ جارٍ الرفع… 0%'); x.upload.onprogress = function (e) { if (e.lengthComputable) upst('⏳ جارٍ الرفع… ' + Math.round(e.loaded * 100 / e.total) + '%' + (e.loaded >= e.total ? ' — جارٍ الحفظ' : '')); }; }
      x.onload = function () { var j = {}; try { j = JSON.parse(x.responseText); } catch (e) {}
        if (x.status >= 200 && x.status < 300) { if (hasFile) upst('✓ تمّ الرفع بنجاح', 'ok'); res(j); return; }
        var m = x.status === 413 ? 'الملف أكبر من الحد المسموح' : (typeof j.detail === 'string' ? j.detail : 'تحقق من البيانات المدخلة (' + x.status + ')');
        if (hasFile) upst('✗ فشل الرفع: ' + m, 'err'); rej(new Error(m)); };
      x.onerror = x.ontimeout = function () { if (hasFile) upst('✗ فشل الرفع: ' + NETERR, 'err'); rej(new Error(NETERR)); };
      x.timeout = 600000; x.send(json ? JSON.stringify(body) : body);
    });
  }
  function opt(sel, k, v) { var o = document.createElement('option'); o.value = k; o.textContent = v; sel.appendChild(o); }
  function tab(t) { show('fa', t === 'a'); show('fs', t === 's'); show('done', false); show('fi', t === 'i'); $('tA').classList.toggle('pri', t === 'a'); $('tS').classList.toggle('pri', t === 's'); }
  $('tA').onclick = function () { tab('a'); }; $('tS').onclick = function () { tab('s'); };

  fetch('/api/inst/meta').then(function (r) { return r.json(); }).then(function (m) {
    M = m;
    Object.keys(m.types).forEach(function (k) { opt($('type'), k, m.types[k]); });
    m.countries.forEach(function (c) { opt($('country'), c, c); });
    $('dpol').textContent = '(' + m.doc_types + ' — حتى ' + m.doc_max_mb + 'MB للملف، ' + m.doc_max_count + ' ملفات)';
    var want = qs.get('type'); if (want && m.types[want]) $('type').value = want;
    var h = function () { $('hint').textContent = 'المطلوب: ' + (m.hints[$('type').value] || ''); var t = $('typeh'); if (t) t.textContent = 'تسجيل ' + (m.types[$('type').value] || 'مؤسسة تعليمية'); }; $('type').onchange = h; h();
    if (!m.open) { $('go').disabled = true; err('تسجيل المؤسسات مغلق حالياً'); }
  }).catch(function () { err('تعذّر تحميل البيانات'); });

  $('fa').onsubmit = function (e) {
    e.preventDefault();
    var fd = new FormData();
    var map = { type: 'type', name: 'name', display_name: 'dn', country: 'country', city: 'city', address: 'addr', website: 'web', contact_name: 'cn', contact_title: 'ct', email: 'em', phone: 'ph', expected_students: 'es', expected_staff: 'ef', hp: 'hp' };
    Object.keys(map).forEach(function (k) { var v = $(map[k]).value; if (k.indexOf('expected') === 0 && !v) v = '0'; fd.append(k, v); });
    if (!$('glat').value) { err('حدّد موقع المؤسسة على الخريطة أولاً'); geoOpen(true); $('geo').scrollIntoView({ block: 'center' }); return; }
    fd.append('lat', $('glat').value); fd.append('lng', $('glng').value);
    fd.append('agree', $('ag').checked ? '1' : '');
    fd.append('ack', ACK ? '1' : '');
    Array.prototype.forEach.call($('docs').files, function (f) { fd.append('docs', f); });
    $('go').disabled = true;
    post('/api/inst/apply', fd).then(function (j) {
      if (j.ok === false && j.warnings) { warns('warnbox', 'warnl', j.warnings); return; }
      show('warnbox', false); show('fa', false); $('oref').textContent = j.ref; $('ocode').textContent = j.code; show('done', true);
    }).catch(function (x) { err(x.message); }).then(function () { $('go').disabled = false; });
  };
  var ACK = false;
  function warns(box, list, arr) {
    var ul = $(list); ul.textContent = ''; arr.forEach(function (w) { var li = document.createElement('li'); li.textContent = w; ul.appendChild(li); });
    show(box, true); $(box).scrollIntoView({ block: 'center' });
  }
  $('warnok').onclick = function () { ACK = true; $('fa').requestSubmit(); };
  Array.prototype.forEach.call($('fa').querySelectorAll('input,select'), function (el) { el.addEventListener('input', function () { ACK = false; show('warnbox', false); }); });

  /* الخريطة مخفية افتراضياً؛ لا يُحمَّل Leaflet ولا يُطلب إذن الموقع إلا عند النقر على الزر */
  var geoInit = false;
  function geoOpen(on) {
    var box = $('gbox'); if (!box) return;
    if (on === undefined) on = box.classList.contains('hide');
    show('gbox', on); $('gtoggle').setAttribute('aria-expanded', on ? 'true' : 'false');
    $('gtl').textContent = on ? 'إخفاء الخريطة' : ($('glat').value ? 'تعديل موقع المؤسسة' : 'تحديد موقع المؤسسة على الخريطة');
    if (on && !geoInit && window.GeoMap) { geoInit = true; GeoMap.picker({ map: $('gmap'), lat: $('glat'), lng: $('glng'), out: $('gout'), q: $('gq'), search: $('gsearch'), me: $('gme'), res: $('gres') }); }
    if (on) setTimeout(function () { box.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }, 60);
  }
  $('gtoggle').onclick = function () { geoOpen(); };
  var cur = null, NEED = [], ACK2 = false, RC = null;
  $('fs').onsubmit = function (e) {
    e.preventDefault();
    post('/api/inst/status', { ref: $('sr').value, code: $('sc').value }, true).then(function (j) {
      cur = j; show('sres', true); $('sl').textContent = j.name + ' — ' + j.label; $('sn').textContent = j.notes || '';
      $('sm').textContent = j.type + ' · قُدِّم ' + j.created + ' · آخر تحديث ' + j.updated + ' · الوثائق: ' + j.docs; show('sadd', j.can_add_docs); NEED = j.need || []; ACK2 = false; show('swarn', false); buildRev(j);
    }).catch(function (x) { show('sres', false); err(x.message); });
  };
  function buildRev(j) {
    var box = $('srevf'); box.textContent = ''; show('srev', NEED.length > 0);
    if (!NEED.length) return;
    $('srevn').textContent = j.need_all ? 'عدّل ما تراه ناقصاً أو خاطئاً (يمكنك أيضاً رفع وثائق إضافية أدناه).' : 'عدّل الحقول التالية فقط، أو أضف عليها (يمكنك أيضاً رفع وثائق إضافية أدناه).';
    NEED.forEach(function (f) {
      var l = document.createElement('label'); l.textContent = f.label; l.htmlFor = 'rv_' + f.key; box.appendChild(l);
      var el;
      if (f.key === 'country' && M) { el = document.createElement('select'); M.countries.forEach(function (c) { opt(el, c, c); }); }
      else if (f.key === 'location') { el = document.createElement('input'); el.placeholder = 'خط العرض,خط الطول (مثال: 15.3694,44.1910)'; el.dir = 'ltr'; }
      else { el = document.createElement('input'); el.type = f.key.indexOf('expected') === 0 ? 'number' : 'text'; if (f.key === 'email' || f.key === 'website' || f.key === 'phone') el.dir = 'ltr'; }
      el.id = 'rv_' + f.key; el.dataset.k = f.key; el.dataset.orig = f.value == null ? '' : String(f.value); el.value = el.dataset.orig; box.appendChild(el);
      el.addEventListener('input', function () { ACK2 = false; show('swarn', false); });
    });
  }
  function sendRev() {
    var fd = new FormData(), ch = {};
    fd.append('ref', $('sr').value); fd.append('code', $('sc').value);
    Array.prototype.forEach.call($('srevf').querySelectorAll('[data-k]'), function (el) { if (el.value !== el.dataset.orig) ch[el.dataset.k] = el.value; });
    fd.append('changes', JSON.stringify(ch)); fd.append('ack', ACK2 ? '1' : '');
    Array.prototype.forEach.call($('sf').files, function (f) { fd.append('docs', f); });
    $('srevgo').disabled = true;
    post('/api/inst/revise', fd).then(function (j) {
      if (j.ok === false && j.warnings) { warns('swarn', 'swarnl', j.warnings); return; }
      ok('أُرسلت تعديلاتك وأُعيد الطلب إلى المراجعة (لا يُقبل مباشرة)'); $('fs').requestSubmit();
    }).catch(function (x) { err(x.message); }).then(function () { $('srevgo').disabled = false; });
  }
  $('srevgo').onclick = sendRev; $('swarnok').onclick = function () { ACK2 = true; sendRev(); };
  $('sgo').onclick = function () {
    var fd = new FormData(); fd.append('ref', $('sr').value); fd.append('code', $('sc').value);
    Array.prototype.forEach.call($('sf').files, function (f) { fd.append('docs', f); });
    post('/api/inst/docs', fd).then(function () { ok('أُضيفت الوثائق وأُعيد الطلب للمراجعة'); $('fs').requestSubmit(); }).catch(function (x) { err(x.message); });
  };

  var inv = qs.get('invite');
  if (inv) {
    tab('i'); show('fa', false);
    fetch('/api/inst/invite?t=' + encodeURIComponent(inv)).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || 'رابط غير صالح'); return j; }); })
      .then(function (j) { $('iinfo').textContent = 'المؤسسة: ' + j.institution + ' — ' + j.email; }).catch(function (x) { show('fi', false); err(x.message); });
    $('fi').onsubmit = function (e) {
      e.preventDefault();
      post('/api/inst/accept', { t: inv, username: $('iu').value, password: $('ip').value }, true).then(function () { show('fi', false); ok('تم التفعيل. يمكنك تسجيل الدخول الآن.'); setTimeout(function () { location.href = '/login'; }, 2500); }).catch(function (x) { err(x.message); });
    };
  } else if (qs.get('ref') || location.hash === '#status') { tab('s'); if (qs.get('ref')) $('sr').value = qs.get('ref'); }
})();
