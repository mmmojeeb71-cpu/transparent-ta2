(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); };
  var M = null, qs = new URLSearchParams(location.search);
  function show(id, on) { $(id).classList.toggle('hide', !on); }
  function err(m) { var n = $('err'); n.textContent = m; show('err', true); setTimeout(function () { show('err', false); }, 7000); }
  function ok(m) { var n = $('ok'); n.textContent = m; show('ok', true); }
  function post(u, body, json) {
    return fetch(u, { method: 'POST', headers: json ? { 'Content-Type': 'application/json' } : undefined, body: json ? JSON.stringify(body) : body })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'تحقق من البيانات المدخلة'); return j; }); });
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
    if (!$('glat').value) { err('حدّد موقع المؤسسة على الخريطة أولاً'); $('gmap').scrollIntoView({ block: 'center' }); return; }
    fd.append('lat', $('glat').value); fd.append('lng', $('glng').value);
    fd.append('agree', $('ag').checked ? '1' : '');
    Array.prototype.forEach.call($('docs').files, function (f) { fd.append('docs', f); });
    $('go').disabled = true;
    post('/api/inst/apply', fd).then(function (j) { show('fa', false); $('oref').textContent = j.ref; $('ocode').textContent = j.code; show('done', true); })
      .catch(function (x) { err(x.message); }).then(function () { $('go').disabled = false; });
  };

  if (window.GeoMap) GeoMap.picker({ map: $('gmap'), lat: $('glat'), lng: $('glng'), out: $('gout'), q: $('gq'), search: $('gsearch'), me: $('gme'), res: $('gres') });
  var cur = null;
  $('fs').onsubmit = function (e) {
    e.preventDefault();
    post('/api/inst/status', { ref: $('sr').value, code: $('sc').value }, true).then(function (j) {
      cur = j; show('sres', true); $('sl').textContent = j.name + ' — ' + j.label; $('sn').textContent = j.notes || '';
      $('sm').textContent = j.type + ' · قُدِّم ' + j.created + ' · آخر تحديث ' + j.updated + ' · الوثائق: ' + j.docs; show('sadd', j.can_add_docs);
    }).catch(function (x) { show('sres', false); err(x.message); });
  };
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
