(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); }, qs = new URLSearchParams(location.search), IID = 0, timer = 0;
  function show(id, on) { $(id).classList.toggle('hide', !on); }
  function err(m) { var n = $('err'); n.textContent = m; show('err', true); setTimeout(function () { show('err', false); }, 7000); }
  function ok(m) { $('ok').textContent = m; show('ok', true); }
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
  function tab(t) { show('pick', t === 'p'); show('fa', t === 'a'); show('fs', t === 's'); show('done', false); show('fi', t === 'i'); $('tA').classList.toggle('pri', t !== 's'); $('tS').classList.toggle('pri', t === 's'); }
  $('tA').onclick = function () { tab('p'); }; $('tS').onclick = function () { tab('s'); };

  var SEC = { school: 'المدارس المسجلة', university: 'الجامعات المسجلة', college: 'الكليات المسجلة', institute: 'المعاهد المسجلة', quran: 'دور التحفيظ المسجلة' };
  function list() {
    fetch('/api/join/institutions?' + new URLSearchParams({ q: $('q').value, type: $('ty').value, limit: 200 })).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'تعذّر التحميل'); return j; }); }).then(function (j) {
      var ul = $('ilist'); ul.textContent = ''; show('iempty', !j.rows.length);
      Object.keys(SEC).forEach(function (k) {
        var rows = j.rows.filter(function (i) { return i.tkey === k; }); if (!rows.length) return;
        var h = document.createElement('li'); h.className = 'muted'; var b0 = document.createElement('b'); b0.textContent = SEC[k] + ' (' + rows.length + ')'; h.appendChild(b0); ul.appendChild(h);
        rows.forEach(function (i) { var li = document.createElement('li'), b = document.createElement('button'); b.type = 'button'; b.className = 'btn block'; b.textContent = i.name + ' — ' + i.country + (i.city ? '، ' + i.city : ''); b.onclick = function () { choose(i.id); }; li.appendChild(b); ul.appendChild(li); });
      });
    }).catch(function (e) { err(e.message || 'تعذّر التحميل'); });
  }
  $('q').oninput = function () { clearTimeout(timer); timer = setTimeout(list, 350); }; $('ty').onchange = list;
  function choose(id) {
    fetch('/api/join/institutions/' + id).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || 'غير متاح'); return j; }); }).then(function (j) {
      IID = id; $('ih').textContent = j.name;
      var lg = $('ilogo'); if (lg) { if (j.logo) { lg.src = j.logo; lg.alt = 'شعار ' + j.name; lg.classList.remove('hide'); } else lg.classList.add('hide'); }
      var base = { em: 'email', ph: 'phone', gn: 'guardian_name', gp: 'guardian_phone', pv: 'previous' };
      Object.keys(base).forEach(function (id2) { var m = (j.base || {})[base[id2]]; var el = $(id2); var lab = el.previousElementSibling; el.classList.toggle('hide', m === 0); if (lab) lab.classList.toggle('hide', m === 0); el.required = m === 2; });
      var xf = $('xf'); xf.textContent = '';
      (j.form || []).forEach(function (f) {
        var l = document.createElement('label'); l.htmlFor = 'x_' + f.key; l.textContent = f.label + (f.mode === 2 ? ' *' : ''); xf.appendChild(l);
        var el;
        if (f.type === 'select') { el = document.createElement('select'); var o0 = document.createElement('option'); o0.value = ''; o0.textContent = '— اختر —'; el.appendChild(o0); f.options.forEach(function (op) { var o = document.createElement('option'); o.value = op; o.textContent = op; el.appendChild(o); }); }
        else if (f.type === 'textarea') { el = document.createElement('textarea'); el.rows = 2; el.maxLength = 300; }
        else { el = document.createElement('input'); el.type = f.type === 'date' ? 'date' : f.type === 'email' ? 'email' : 'text'; el.maxLength = 120; if (f.type === 'tel' || f.type === 'email') el.dir = 'ltr'; }
        el.id = 'x_' + f.key; el.dataset.k = f.key; el.required = f.mode === 2; xf.appendChild(el);
      });
      (j.questions || []).forEach(function (q) {
        var l = document.createElement('label'); l.htmlFor = 'q_' + q.i; l.textContent = q.q + (q.req ? ' *' : ''); xf.appendChild(l);
        var el = document.createElement('textarea'); el.rows = 2; el.maxLength = 400; el.id = 'q_' + q.i; el.dataset.q = q.i; el.required = !!q.req; xf.appendChild(el);
      });
      show('xphoto', j.photo > 0); $('photo').required = j.photo === 2; $('phm').textContent = j.photo === 2 ? '(مطلوبة)' : '(اختيارية)'; $('idocs').textContent = j.required_docs ? 'المطلوب: ' + j.required_docs : '';
      $('dpol').textContent = '(حد أدنى ' + j.min_docs + ' وثيقة)';
      var s = $('unit'); s.textContent = ''; var o0 = document.createElement('option'); o0.value = '0'; o0.textContent = 'بدون تحديد'; s.appendChild(o0);
      j.units.forEach(function (u) { var o = document.createElement('option'); o.value = u.id; o.textContent = u.name; s.appendChild(o); });
      show('pick', false); show('fa', true);
    }).catch(function (x) { err(x.message); });
  }
  $('fa').onsubmit = function (e) {
    e.preventDefault(); var fd = new FormData();
    [['institution_id', IID], ['unit_id', $('unit').value], ['name', $('name').value], ['email', $('em').value], ['phone', $('ph').value], ['guardian_name', $('gn').value], ['guardian_phone', $('gp').value], ['previous', $('pv').value], ['notes', $('nt').value], ['hp', $('hp').value], ['agree', $('ag').checked ? '1' : '']].forEach(function (p) { fd.append(p[0], p[1]); });
    var ex = { q: {} };
    Array.prototype.forEach.call($('xf').querySelectorAll('[data-k]'), function (el) { if (el.value) ex[el.dataset.k] = el.value; });
    Array.prototype.forEach.call($('xf').querySelectorAll('[data-q]'), function (el) { if (el.value) ex.q[el.dataset.q] = el.value; });
    fd.append('extra', JSON.stringify(ex));
    if ($('photo').files[0]) fd.append('photo', $('photo').files[0]);
    Array.prototype.forEach.call($('docs').files, function (f) { fd.append('docs', f); });
    $('go').disabled = true;
    post('/api/join/apply', fd).then(function (j) { show('fa', false); $('oref').textContent = j.ref; $('ocode').textContent = j.code; show('done', true); }).catch(function (x) { err(x.message); }).then(function () { $('go').disabled = false; });
  };
  $('fs').onsubmit = function (e) {
    e.preventDefault();
    post('/api/join/status', { ref: $('sr').value, code: $('sc').value }, true).then(function (j) { show('sres', true); $('sl').textContent = j.institution + ' — ' + j.label; $('sn').textContent = j.notes || ''; show('sadd', j.can_add_docs); }).catch(function (x) { show('sres', false); err(x.message); });
  };
  $('sgo').onclick = function () {
    var fd = new FormData(); fd.append('ref', $('sr').value); fd.append('code', $('sc').value); Array.prototype.forEach.call($('sf').files, function (f) { fd.append('docs', f); });
    post('/api/join/docs', fd).then(function () { ok('أُضيفت الوثائق'); $('fs').requestSubmit(); }).catch(function (x) { err(x.message); });
  };
  var inv = qs.get('invite');
  if (inv) {
    tab('i'); show('pick', false);
    fetch('/api/inst/invite?t=' + encodeURIComponent(inv)).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || 'رابط غير صالح'); return j; }); }).then(function (j) { $('iinfo').textContent = j.institution; }).catch(function (x) { show('fi', false); err(x.message); });
    $('fi').onsubmit = function (e) { e.preventDefault(); post('/api/inst/accept', { t: inv, username: $('iu').value, password: $('ip').value }, true).then(function () { show('fi', false); ok('تم التفعيل. سجّل الدخول الآن.'); setTimeout(function () { location.href = '/login'; }, 2500); }).catch(function (x) { err(x.message); }); };
  } else if (qs.get('ref')) { tab('s'); $('sr').value = qs.get('ref'); } else list();
})();
