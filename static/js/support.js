(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); };
  var tok = ''; try { tok = localStorage.getItem('tta_token') || ''; } catch (e) {}
  var role = '';
  var cur = '';
  function api(m, u, b) {
    return fetch(u, { method: m, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + tok }, body: b ? JSON.stringify(b) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.detail || 'خطأ'); return j; }); });
  }
  function err(e) { var n = $('err'); n.textContent = e && e.message ? e.message : String(e); n.classList.remove('hide'); setTimeout(function () { n.classList.add('hide'); }, 5000); }
  function li(parent, lines) { var l = document.createElement('li'); lines.forEach(function (t, i) { var s = document.createElement(i ? 'small' : 'b'); s.textContent = t; l.appendChild(s); l.appendChild(document.createElement('br')); }); parent.appendChild(l); return l; }
  if (!tok) { location.href = '/login'; return; }

  function tab(n) { $('pN').classList.toggle('hide', n !== 'n'); $('pT').classList.toggle('hide', n !== 't'); if (n === 't') tickets(); else notes(); }
  $('tabN').onclick = function () { tab('n'); }; $('tabT').onclick = function () { tab('t'); };

  function notes() {
    api('GET', '/api/notifications?limit=50').then(function (j) {
      var ul = $('nList'); ul.textContent = ''; $('cnt').textContent = j.unread ? '(' + j.unread + ')' : '';
      $('nEmpty').classList.toggle('hide', j.rows.length > 0);
      j.rows.forEach(function (n) { var e = li(ul, [(n.read ? '' : '● ') + n.title, n.body + ' · ' + n.at]); if (!n.read) e.onclick = function () { api('POST', '/api/notifications/read', { ids: [n.id] }).then(notes); }; });
    }).catch(err);
  }
  $('readAll').onclick = function () { api('POST', '/api/notifications/read', { ids: [] }).then(notes).catch(err); };

  var SL = { new: 'جديدة', open: 'قيد المعالجة', waiting: 'بانتظار المستخدم', solved: 'محلولة', closed: 'مغلقة' };
  function tickets() {
    $('tv').classList.add('hide'); $('tList').classList.remove('hide');
    api('GET', '/api/support/tickets?limit=50').then(function (j) {
      var ul = $('tList'); ul.textContent = ''; $('tEmpty').classList.toggle('hide', j.rows.length > 0);
      j.rows.forEach(function (t) { var e = li(ul, [t.ref + ' — ' + t.subject, (SL[t.status] || t.status) + ' · ' + t.updated + (role === 'super' ? ' · ' + t.user : '')]); e.onclick = function () { open_(t.ref); }; });
    }).catch(err);
  }
  function open_(ref) {
    api('GET', '/api/support/tickets/' + encodeURIComponent(ref)).then(function (t) {
      cur = ref; $('tList').classList.add('hide'); $('tv').classList.remove('hide');
      $('tvh').textContent = t.ref + ' — ' + t.subject + ' (' + (SL[t.status] || t.status) + ')';
      var ul = $('tvr'); ul.textContent = '';
      t.replies.forEach(function (r) { li(ul, [(r.staff ? 'الدعم' : r.author) + (r.internal ? ' (داخلي)' : ''), r.body + ' · ' + r.at]); });
      $('intL').classList.toggle('hide', role !== 'super');
    }).catch(err);
  }
  $('tBack').onclick = tickets;
  $('tClose').onclick = function () { api('PUT', '/api/support/tickets/' + cur + '/status', { status: 'closed' }).then(tickets).catch(err); };
  $('rf').onsubmit = function (e) { e.preventDefault(); api('POST', '/api/support/tickets/' + cur + '/reply', { body: $('rb').value, internal: $('rint').checked }).then(function () { $('rb').value = ''; open_(cur); }).catch(err); };
  $('tf').onsubmit = function (e) { e.preventDefault(); api('POST', '/api/support/tickets', { subject: $('ts').value, body: $('tb').value, category: $('tc').value, priority: $('tp').value }).then(function () { $('tf').reset(); tickets(); }).catch(err); };
  api('GET', '/api/me').then(function (m) { role = (m && m.role) || ''; $('back').href = role === 'student' ? '/student' : role === 'super' ? '/super' : '/admin'; notes(); }).catch(function () { location.href = '/login'; });
})();
