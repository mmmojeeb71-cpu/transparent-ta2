/* التواصل الاجتماعي للطالب: أصدقاء • محادثات خاصة • مجموعات • مجتمع • محادثة المعيد. يعتمد على api/toast/ask من common.js.
   الأمان: نصوص الرسائل تُعرض بـ textContent فقط (لا innerHTML)، وكل صلاحية تُتحقق في الخادم؛ الواجهة لا تفترض نجاحاً قبل ردّ الخادم. */
(function () {
  'use strict';
  var api = window.api, toast = window.toast, ask = window.ask;
  if (!localStorage.getItem('tta_token') || typeof api !== 'function') return;
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var el = function (t, c, h) { var x = document.createElement(t); if (c) x.className = c; if (h != null) x.innerHTML = h; return x; };
  var CFG = null, MD = null, BODY = null, TABS = null, TAB = 'chats', TH = null, POLL = null, URLS = {};
  var TAB_LIST = [['chats', 'المحادثات'], ['friends', 'الأصدقاء'], ['groups', 'المجموعات'], ['comm', 'المجتمع'], ['teacher', 'المعيد']];

  function ago(iso) {
    var d = new Date(iso), n = new Date(); if (isNaN(d)) return '';
    var t = d.toLocaleTimeString('ar', { hour: '2-digit', minute: '2-digit' });
    return d.toDateString() === n.toDateString() ? t : d.toLocaleDateString('ar', { day: 'numeric', month: 'short' }) + ' ' + t;
  }
  function avUrl(id, v) {
    var k = id + ':' + v; if (URLS[k]) return Promise.resolve(URLS[k]);
    return fetch('/api/profile/' + id + '/avatar', { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } })
      .then(function (r) { if (!r.ok) throw 0; return r.blob(); }).then(function (b) { return (URLS[k] = URL.createObjectURL(b)); });
  }
  function av(p, cls) {
    var b = el('div', 'pf-av' + (cls ? ' ' + cls : '')); b.setAttribute('aria-hidden', 'true'); b.textContent = ((p && p.name || '؟').trim().charAt(0)) || '؟';
    if (p && p.avatar) avUrl(p.id, p.v).then(function (u) { b.innerHTML = '<img alt="" src="' + u + '">'; }).catch(function () {});
    return b;
  }
  function btn(txt, cls, fn) { var b = el('button', (cls || '').indexOf('sc-lnk') >= 0 ? cls : 'btn sm ' + (cls || ''), txt); b.type = 'button'; if (fn) b.onclick = function () { if (b.disabled) return; b.disabled = true; Promise.resolve(fn(b)).catch(function (e) { toast(e.message || 'تعذّر التنفيذ', true); }).then(function () { b.disabled = false; }); }; return b; }
  function empty(t) { return el('p', 'sc-empty', esc(t)); }
  function post(p, body, m) { return api(p, { method: m || 'POST', body: body || {} }); }
  function confirmBox(msg, danger) { return typeof ask === 'function' ? ask(msg, { danger: !!danger }) : Promise.resolve(window.confirm(msg)); }

  /* ───── النقطة الحمراء + الاستطلاع الخفيف */
  var DOT = null, LASTN = 0;
  function dot(n) {
    LASTN = n; var um = document.getElementById('tb-um'); if (!um) return;
    if (!DOT) { DOT = el('span', 'sc-dot'); DOT.setAttribute('aria-hidden', 'true'); um.style.position = um.style.position || 'relative'; um.appendChild(DOT); }
    DOT.hidden = !n; var m = document.querySelector('[data-sc]'); if (m) { var b = m.querySelector('.sc-n'); if (b) { b.textContent = n > 99 ? '99+' : n; b.hidden = !n; } }
  }
  function tick() {
    if (document.hidden) return;
    api('/api/social/unread').then(function (r) { dot((r.n || 0) + (r.requests || 0)); }).catch(function () {});
  }

  /* ───── الإطار */
  function close() { stopPoll(); TH = null; if (MD) { MD.remove(); MD = null; document.removeEventListener('keydown', onKey); } tick(); }
  function onKey(e) { if (e.key === 'Escape') { if (TH) { back(); } else close(); } }
  function open(tab, deep) {
    close(); MD = el('div', 'pf-ov'); MD.onclick = function (e) { if (e.target === MD) close(); };
    var d = el('div', 'pf-d sc-d'); d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', 'التواصل');
    var hd = el('div', 'pf-h', '<b>التواصل</b>'), x = el('button', 'pf-x', '✕'); x.type = 'button'; x.setAttribute('aria-label', 'إغلاق'); x.onclick = close; hd.appendChild(x);
    TABS = el('div', 'pf-tabs sc-tabs'); TABS.setAttribute('role', 'tablist');
    TAB_LIST.forEach(function (t) {
      if (t[0] === 'comm' && !CFG.community) return; if (t[0] === 'teacher' && CFG.teacher.mode === 'closed') return;
      var b = el('button', '', t[1]); b.type = 'button'; b.dataset.t = t[0]; b.setAttribute('role', 'tab'); b.onclick = function () { stopPoll(); TH = null; show(t[0]); }; TABS.appendChild(b);
    });
    BODY = el('div', 'pf-b sc-b'); d.appendChild(hd); d.appendChild(TABS); d.appendChild(BODY); MD.appendChild(d); document.body.appendChild(MD); document.addEventListener('keydown', onKey); x.focus();
    if (deep && /^\d+$/.test(String(deep))) openChat(+deep); else show(deep === 'friends' ? 'friends' : (tab || 'chats'));
  }
  function show(t) {
    TAB = t; TABS.hidden = false; [].forEach.call(TABS.children, function (b) { var on = b.dataset.t === t; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    BODY.innerHTML = ''; BODY.classList.remove('sc-thread-b'); BODY.appendChild(empty('جارٍ التحميل…'));
    ({ chats: vChats, friends: vFriends, groups: vGroups, comm: vComm, teacher: vTeacher }[t] || vChats)().catch(function (e) { BODY.innerHTML = ''; BODY.appendChild(el('p', 'note warn', esc(e.message || 'تعذّر التحميل'))); });
  }
  function back() { stopPoll(); TH = null; show(TAB === 'comm' || TAB === 'teacher' ? 'chats' : TAB); }

  /* ───── المحادثات */
  function vChats() {
    return api('/api/social/chats').then(function (r) {
      BODY.innerHTML = '';
      if (!r.items.length) { BODY.appendChild(empty('لا توجد محادثات بعد. أضف زملاءك من «الأصدقاء» أو انضم لمجموعة.')); return; }
      r.items.forEach(function (c) {
        var row = el('button', 'pf-row sc-row'); row.type = 'button';
        row.appendChild(c.peer ? av(c.peer) : av({ name: c.kind === 'teacher' ? 'م' : c.title }));
        var t = el('div', 'pf-rt', '<b>' + esc(c.title) + (c.kind === 'group' ? ' <small>مجموعة</small>' : '') + (c.kind === 'teacher' ? ' <small>' + esc({ new: 'جديدة', replying: 'قيد الرد', answered: 'تم الرد', closed: 'مغلقة' }[c.status] || '') + '</small>' : '') + '</b><span>' + esc(c.last ? (c.last.mine ? 'أنت: ' : '') + c.last.body : 'لا رسائل') + '</span>');
        row.appendChild(t);
        if (c.unread) row.appendChild(el('span', 'sc-badge', c.unread > 99 ? '99+' : c.unread));
        row.onclick = function () { openChat(c.id); }; BODY.appendChild(row);
      });
    });
  }

  /* ───── شاشة المحادثة */
  function stopPoll() { if (POLL) { clearInterval(POLL); POLL = null; } }
  function openChat(id, opts) {
    stopPoll(); TH = { id: id, last: 0, role: '', kind: '', mine: {}, peerRead: 0, canSend: true, opts: opts || {} };
    TABS.hidden = true; BODY.innerHTML = ''; BODY.classList.add('sc-thread-b');
    var top = el('div', 'sc-top'), bk = btn('→', 'sc-back', function () { back(); }); bk.setAttribute('aria-label', 'رجوع');
    var ttl = el('b', 'sc-ttl', '…'), act = el('div', 'sc-act'); top.appendChild(bk); top.appendChild(ttl); top.appendChild(act);
    var list = el('div', 'sc-msgs'); list.setAttribute('role', 'log'); list.setAttribute('aria-live', 'polite');
    var more = btn('رسائل أقدم', 'sc-more', function () { return load(true); }); more.hidden = true;
    var pin = el('div', 'sc-pin'); pin.hidden = true;
    var comp = el('form', 'sc-comp'), ta = el('textarea'); ta.rows = 1; ta.maxLength = CFG.max_msg; ta.placeholder = 'اكتب رسالة…'; ta.setAttribute('aria-label', 'نص الرسالة');
    var sb = el('button', 'btn pri sc-send', 'إرسال'); sb.type = 'submit'; comp.appendChild(ta); comp.appendChild(sb);
    var note = el('div', 'sc-note'); note.hidden = true;
    BODY.appendChild(top); BODY.appendChild(pin); BODY.appendChild(more); BODY.appendChild(list); BODY.appendChild(note); BODY.appendChild(comp);
    TH.ui = { list: list, ttl: ttl, act: act, more: more, ta: ta, sb: sb, note: note, comp: comp, pin: pin };
    ta.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); comp.requestSubmit(); } };
    ta.oninput = function () { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 120) + 'px'; };
    comp.onsubmit = function (e) { e.preventDefault(); var t = ta.value.trim(); if (!t) return; ta.value = ''; ta.style.height = 'auto'; sendMsg(t); };
    return load(false).then(function () { POLL = setInterval(function () { if (!document.hidden && TH && TH.id === id) load(false, true); }, 4000); ta.focus(); });
  }
  function bubble(m) {
    var b = el('div', 'sc-m' + (m.mine ? ' mine' : '') + (m.deleted ? ' del' : '')); b.dataset.id = m.id;
    if (!m.mine && (TH.kind === 'group' || TH.kind === 'community')) b.appendChild(el('small', 'sc-from', esc(m.name)));
    var t = el('div', 'sc-t'); t.textContent = m.deleted ? 'تم حذف هذه الرسالة' : m.body; b.appendChild(t);
    var f = el('div', 'sc-f'), tm = el('span', '', esc(ago(m.at))); f.appendChild(tm);
    if (m.mine && (TH.kind === 'dm' || TH.kind === 'teacher')) f.appendChild(el('span', 'sc-tk', m.id <= TH.peerRead ? '✓✓' : '✓'));
    if (!m.deleted && m.id) {
      var canDel = m.mine || (TH.kind === 'group' && (TH.role === 'owner' || TH.role === 'mod'));
      if (canDel) f.appendChild(btn('حذف', 'sc-lnk', function () { return confirmBox('حذف هذه الرسالة؟', true).then(function (y) { if (!y) return; return post(`/api/social/messages/${m.id}`, null, 'DELETE').then(function () { m.deleted = true; m.body = ''; b.replaceWith(bubble(m)); }); }); }));
      if (!m.mine) f.appendChild(btn('إبلاغ', 'sc-lnk', function () { return reportDlg('message', m.id); }));
      if (TH.kind === 'group' && (TH.role === 'owner' || TH.role === 'mod')) f.appendChild(btn('تثبيت', 'sc-lnk', function () { return post(`/api/social/groups/${TH.id}/pin`, { msg_id: m.id }).then(function () { toast('تم التثبيت'); return refreshInfo(); }); }));
    }
    b.appendChild(f); return b;
  }
  function paintAll(items, prepend) {
    var u = TH.ui, nearBottom = u.list.scrollHeight - u.list.scrollTop - u.list.clientHeight < 80, h0 = u.list.scrollHeight;
    var frag = document.createDocumentFragment(); items.forEach(function (m) { if (u.list.querySelector('[data-id="' + m.id + '"]')) return; frag.appendChild(bubble(m)); TH.last = Math.max(TH.last, m.id); if (!TH.first || m.id < TH.first) TH.first = m.id; });
    if (prepend) { u.list.insertBefore(frag, u.list.firstChild); u.list.scrollTop += u.list.scrollHeight - h0; } else { u.list.appendChild(frag); if (nearBottom || !TH.shown) u.list.scrollTop = u.list.scrollHeight; }
    TH.shown = true;
  }
  function load(older, poll) {
    var id = TH.id, q = poll ? '?after=' + TH.last : (older ? '?before=' + (TH.first || 0) : '');
    return api(`/api/social/chats/${id}/messages` + q).then(function (r) {
      if (!TH || TH.id !== id) return;
      if (!poll && !older) { TH.kind = r.chat.kind; TH.role = r.role; TH.disabled = r.chat.disabled; header(r); }
      TH.peerRead = r.peer_read || 0;
      if (!poll && !older && !r.items.length) TH.ui.list.appendChild(el('p', 'sc-empty', 'ابدأ المحادثة بأول رسالة'));
      if (r.items.length) { var e = TH.ui.list.querySelector('.sc-empty'); if (e) e.remove(); }
      paintAll(r.items, !!older); if (!poll) TH.ui.more.hidden = !r.more;
      if (poll && r.items.length) refreshTicks();
      if (poll) refreshTicks();
      var theirs = r.items.some(function (m) { return !m.mine; });
      if (TH.last && (theirs || (!poll && !older))) post(`/api/social/chats/${id}/read`, { upto: TH.last }).catch(function () {});
    });
  }
  function refreshTicks() { if (!TH) return; [].forEach.call(TH.ui.list.querySelectorAll('.sc-m.mine .sc-tk'), function (t) { var id = +t.closest('.sc-m').dataset.id; t.textContent = id && id <= TH.peerRead ? '✓✓' : '✓'; }); }
  function header(r) {
    var u = TH.ui, c = r.chat; u.ttl.textContent = c.kind === 'dm' ? (TH.opts.title || 'محادثة خاصة') : (c.title || (c.kind === 'teacher' ? 'المعيد' : 'محادثة'));
    if (TH.opts.title) u.ttl.textContent = TH.opts.title;
    u.act.innerHTML = '';
    if (c.kind === 'group') u.act.appendChild(btn('المجموعة', '', function () { return groupInfo(TH.id); }));
    u.act.appendChild(btn('كتم', '', function (b) { var m = !TH.muted; return post(`/api/social/chats/${TH.id}/mute`, { muted: m }).then(function () { TH.muted = m; b.textContent = m ? 'إلغاء الكتم' : 'كتم'; toast(m ? 'تم الكتم' : 'أُلغي الكتم'); }); }));
    if (c.kind === 'teacher' && c.status) u.act.appendChild(el('span', 'sc-st', esc({ new: 'جديدة', replying: 'قيد الرد', answered: 'تم الرد', closed: 'مغلقة' }[c.status] || '')));
    var dis = c.disabled || (c.kind === 'community' && !CFG.community_post);
    if (dis) { u.comp.hidden = true; u.note.hidden = false; u.note.textContent = c.disabled ? 'هذه المحادثة معطّلة من الإدارة' : 'النشر في المجتمع للمعيد فقط حالياً'; }
    if (c.kind === 'teacher' && !CFG.teacher.open_now) { u.note.hidden = false; u.note.textContent = CFG.teacher.reason || 'التواصل مغلق الآن'; }
    if (c.kind === 'group') refreshInfo();
  }
  function refreshInfo() {
    if (!TH || TH.kind !== 'group') return Promise.resolve();
    return api(`/api/social/groups/${TH.id}`).then(function (g) {
      TH.muted = g.muted; var p = TH.ui.pin; p.hidden = !g.pinned; if (g.pinned) { p.innerHTML = '<b>📌 مثبّتة:</b> '; var s = el('span'); s.textContent = g.pinned.body; p.appendChild(s); }
      if (g.send_perm === 'mods' && g.role === 'member') { TH.ui.comp.hidden = true; TH.ui.note.hidden = false; TH.ui.note.textContent = 'الكتابة في هذه المجموعة للمشرفين فقط'; }
    }).catch(function () {});
  }
  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 8); }
  function sendMsg(text, cid, node) {
    var id = TH.id, client = cid || uid(), tmp = node || bubble({ id: 0, mine: true, body: text, at: new Date().toISOString(), name: '', deleted: false });
    if (!node) { TH.ui.list.appendChild(tmp); TH.ui.list.scrollTop = TH.ui.list.scrollHeight; }
    tmp.classList.add('pending'); tmp.classList.remove('fail');
    return api(`/api/social/chats/${id}/messages`, { method: 'POST', body: { body: text, client_id: client } }).then(function (r) {
      if (!TH || TH.id !== id) return; var real = bubble(r.message); tmp.replaceWith(real); TH.last = Math.max(TH.last, r.message.id); TH.ui.list.scrollTop = TH.ui.list.scrollHeight;
    }).catch(function (e) {
      tmp.classList.remove('pending'); tmp.classList.add('fail'); var f = tmp.querySelector('.sc-f'); if (f && !f.querySelector('.sc-rt')) { var rb = btn('فشل — إعادة', 'sc-lnk sc-rt', function () { return sendMsg(text, client, tmp); }); f.appendChild(rb); }
      toast(e.message || 'تعذّر الإرسال', true);
    });
  }
  function reportDlg(kind, ref) {
    return new Promise(function (done) {
      var ov = el('div', 'sc-ov'), bx = el('form', 'sc-bx'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-label', 'إبلاغ');
      bx.innerHTML = '<b>إبلاغ للمعيد</b><label>السبب<select name="r"><option>إساءة أو تنمّر</option><option>محتوى غير لائق</option><option>إزعاج أو رسائل مكررة</option><option>انتحال شخصية</option><option>أخرى</option></select></label><label>تفاصيل (اختياري)<textarea name="t" rows="2" maxlength="250"></textarea></label><p class="pf-n">يصل البلاغ للمعيد وحده، ويطّلع على المحتوى المُبلَّغ عنه فقط.</p>';
      var ok = el('button', 'btn pri', 'إرسال البلاغ'); ok.type = 'submit'; var no = btn('إلغاء', '', function () { ov.remove(); done(); });
      bx.appendChild(ok); bx.appendChild(no); ov.appendChild(bx); (MD || document.body).appendChild(ov); bx.r.focus();
      ov.onclick = function (e) { if (e.target === ov) { ov.remove(); done(); } };
      bx.onsubmit = function (e) { e.preventDefault(); ok.disabled = true; post('/api/social/report', { kind: kind, ref_id: ref, reason: (bx.r.value + (bx.t.value ? ' — ' + bx.t.value : '')).slice(0, 380) })
        .then(function () { toast('وصل بلاغك للمعيد'); ov.remove(); done(); }).catch(function (x) { toast(x.message, true); ok.disabled = false; }); };
    });
  }

  /* ───── الأصدقاء */
  function vFriends() {
    return api('/api/social/friends').then(function (r) {
      BODY.innerHTML = '';
      var sf = el('div', 'sc-search'), inp = el('input'); inp.type = 'search'; inp.placeholder = 'ابحث عن زميل بالاسم أو اسم المستخدم'; inp.setAttribute('aria-label', 'بحث عن زميل'); sf.appendChild(inp);
      var res = el('div', 'pf-res'); res.setAttribute('aria-live', 'polite'); BODY.appendChild(sf); BODY.appendChild(res);
      var tm; inp.oninput = function () { clearTimeout(tm); var q = inp.value.trim(); if (q.length < 2) { res.innerHTML = ''; return; } tm = setTimeout(function () { doSearch(q, res); }, 350); };
      function sec(t, arr, mk) { if (!arr.length) return; BODY.appendChild(el('h3', 'sc-h', esc(t) + ' <small>(' + arr.length + ')</small>')); arr.forEach(function (p) { BODY.appendChild(mk(p)); }); }
      sec('طلبات واردة', r.incoming, function (p) { return pRow(p, [btn('قبول', 'pri', function () { return post(`/api/social/friends/${p.id}/accept`).then(function () { toast('أصبحتما صديقين'); show('friends'); }); }), btn('رفض', '', function () { return post(`/api/social/friends/${p.id}/decline`).then(function () { show('friends'); }); })]); });
      sec('طلبات أرسلتها', r.outgoing, function (p) { return pRow(p, [btn('إلغاء الطلب', '', function () { return post(`/api/social/friends/${p.id}/cancel`).then(function () { show('friends'); }); })]); });
      sec('أصدقائي', r.friends, function (p) { return pRow(p, [btn('مراسلة', 'pri', function () { return post(`/api/social/dm/${p.id}`).then(function (d) { return openChat(d.chat_id, { title: p.name }); }); }), btn('إزالة', '', function () { return confirmBox('إزالة ' + p.name + ' من أصدقائك؟', true).then(function (y) { if (y) return post(`/api/social/friends/${p.id}`, null, 'DELETE').then(function () { show('friends'); }); }); }), btn('حظر', '', function () { return confirmBox('حظر ' + p.name + '؟ لن يستطيع مراسلتك أو إرسال طلبات.', true).then(function (y) { if (y) return post('/api/social/block', { user_id: p.id }).then(function () { toast('تم الحظر'); show('friends'); }); }); })]); });
      if (!r.friends.length && !r.incoming.length && !r.outgoing.length) BODY.appendChild(empty('لا أصدقاء بعد. ابحث عن زميل بالأعلى وأرسل له طلباً.'));
      sec('المحظورون', r.blocked, function (p) { return pRow(p, [btn('إلغاء الحظر', '', function () { return post(`/api/social/block/${p.id}`, null, 'DELETE').then(function () { show('friends'); }); })]); });
      BODY.appendChild(prefsBox());
    });
  }
  function pRow(p, actions) {
    var r = el('div', 'sc-pr'); r.appendChild(av(p)); var t = el('div', 'pf-rt', '<b>' + esc(p.name) + '</b><span dir="ltr">@' + esc(p.username) + (p.batch ? ' • ' + esc(p.batch) : '') + '</span>' + (p.bio ? '<span class="sc-bio">' + esc(p.bio) + '</span>' : '')); r.appendChild(t);
    var a = el('div', 'sc-pa'); actions.forEach(function (b) { a.appendChild(b); }); r.appendChild(a); return r;
  }
  function doSearch(q, res) {
    res.innerHTML = ''; res.appendChild(empty('جارٍ البحث…'));
    api('/api/social/search?q=' + encodeURIComponent(q)).then(function (r) {
      res.innerHTML = ''; if (!r.items.length) { res.appendChild(empty('لا نتائج مطابقة')); return; }
      r.items.forEach(function (p) {
        var b = p.rel === 'friend' ? btn('صديق ✓', '', function () { return post(`/api/social/dm/${p.id}`).then(function (d) { return openChat(d.chat_id, { title: p.name }); }); })
          : p.rel === 'sent' ? btn('بانتظار القبول', '') : p.rel === 'received' ? btn('قبول الطلب', 'pri', function () { return post(`/api/social/friends/${p.id}/accept`).then(function () { show('friends'); }); })
          : p.can_request ? btn('إضافة صديق', 'pri', function (x) { return post('/api/social/friends/request', { user_id: p.id }).then(function (d) { x.textContent = d.status === 'accepted' ? 'صديق ✓' : 'أُرسل الطلب'; toast(d.status === 'accepted' ? 'أصبحتما صديقين' : 'أُرسل الطلب'); }); }) : btn('لا يستقبل طلبات', '');
        if (p.rel === 'sent' || !p.can_request && p.rel === 'none') b.disabled = true; res.appendChild(pRow(p, [b]));
      });
    }).catch(function (e) { res.innerHTML = ''; res.appendChild(el('p', 'note warn', esc(e.message))); });
  }
  function prefsBox() {
    var d = el('details', 'sc-prefs', '<summary>الخصوصية</summary>'), p = CFG.prefs;
    var mk = function (lbl, key, opts) { var l = el('label', 'pf-ck', esc(lbl) + ' '), s = el('select'); opts.forEach(function (o) { var op = el('option', '', esc(o[1])); op.value = o[0]; s.appendChild(op); }); s.value = p[key]; s.onchange = function () { var b = { req_from: p.req_from, msg_from: p.msg_from }; b[key] = s.value; post('/api/social/prefs', b, 'PUT').then(function (r) { p.req_from = r.req_from; p.msg_from = r.msg_from; toast('تم الحفظ'); }).catch(function (e) { toast(e.message, true); s.value = p[key]; }); }; l.appendChild(s); return l; };
    d.appendChild(mk('من يستطيع إرسال طلب صداقة لي', 'req_from', [['all', 'كل زملائي'], ['none', 'لا أحد']]));
    d.appendChild(mk('من يستطيع مراسلتي', 'msg_from', [['friends', 'أصدقائي فقط'], ['none', 'لا أحد']])); return d;
  }

  /* ───── المجموعات */
  function vGroups() {
    return api('/api/social/groups/discover').then(function (r) {
      BODY.innerHTML = '';
      if (CFG.can_create_group) BODY.appendChild(btn('+ إنشاء مجموعة', 'pri', function () { return groupForm(); }));
      var sf = el('div', 'sc-search'), inp = el('input'); inp.type = 'search'; inp.placeholder = 'ابحث عن مجموعة'; inp.setAttribute('aria-label', 'بحث عن مجموعة'); sf.appendChild(inp); BODY.appendChild(sf);
      var box = el('div', 'pf-res'); BODY.appendChild(box);
      function paint(items) {
        box.innerHTML = ''; if (!items.length) { box.appendChild(empty('لا مجموعات متاحة للانضمام الآن')); return; }
        items.forEach(function (g) {
          var row = el('div', 'sc-pr'); row.appendChild(av({ name: g.title })); row.appendChild(el('div', 'pf-rt', '<b>' + esc(g.title) + '</b><span>' + g.members + ' عضو • ' + (g.privacy === 'invite' ? 'بطلب انضمام' : 'عامة') + '</span>' + (g.descr ? '<span class="sc-bio">' + esc(g.descr) + '</span>' : '')));
          var a = el('div', 'sc-pa');
          a.appendChild(g.state === 'member' ? btn('فتح', 'pri', function () { return openChat(g.id); }) : g.state === 'pending' ? (function () { var b = btn('بانتظار الموافقة', ''); b.disabled = true; return b; })() :
            btn(g.privacy === 'invite' ? 'طلب انضمام' : 'انضمام', 'pri', function () { return post(`/api/social/groups/${g.id}/join`).then(function (x) { toast(x.state === 'pending' ? 'أُرسل طلب الانضمام' : 'انضممت للمجموعة'); show('groups'); }); }));
          row.appendChild(a); box.appendChild(row);
        });
      }
      paint(r.items); var tm; inp.oninput = function () { clearTimeout(tm); tm = setTimeout(function () { api('/api/social/groups/discover?q=' + encodeURIComponent(inp.value.trim())).then(function (x) { paint(x.items); }); }, 350); };
      BODY.appendChild(el('p', 'pf-n', 'مجموعاتك التي انضممت إليها تظهر في «المحادثات».'));
    });
  }
  function groupForm(g) {
    BODY.innerHTML = ''; TABS.hidden = true;
    var f = el('form', 'sc-form'); f.innerHTML = '<h3 class="sc-h">' + (g ? 'إعدادات المجموعة' : 'مجموعة جديدة') + '</h3><label>الاسم<input name="name" maxlength="40" required></label><label>الوصف<textarea name="descr" maxlength="300" rows="2"></textarea></label>' +
      '<label>الخصوصية<select name="privacy"><option value="public">عامة — انضمام مباشر</option><option value="invite">بالدعوة — ظاهرة وبطلب موافقة</option><option value="private">خاصة — مخفية وبإضافة المشرف فقط</option></select></label>' +
      '<label>من يكتب<select name="send_perm"><option value="all">كل الأعضاء</option><option value="mods">المشرفون فقط</option></select></label><label class="pf-ck"><input type="checkbox" name="links" checked> السماح بالروابط</label>';
    if (g) { f.name.value = g.title; f.descr.value = g.descr; f.privacy.value = g.privacy; f.send_perm.value = g.send_perm; f.links.checked = g.allow_links; }
    var go = el('button', 'btn pri', 'حفظ'); go.type = 'submit'; var cx = btn('إلغاء', '', function () { if (g) return openChat(g.id); show('groups'); }); f.appendChild(go); f.appendChild(cx);
    f.onsubmit = function (e) { e.preventDefault(); go.disabled = true; var b = { name: f.name.value, descr: f.descr.value, privacy: f.privacy.value, send_perm: f.send_perm.value, allow_links: f.links.checked };
      (g ? post(`/api/social/groups/${g.id}`, b, 'PUT') : post('/api/social/groups', b)).then(function (r) { toast('تم الحفظ'); return openChat(g ? g.id : r.id); }).catch(function (x) { toast(x.message, true); go.disabled = false; }); };
    BODY.appendChild(f); f.name.focus();
  }
  function groupInfo(gid) {
    return api(`/api/social/groups/${gid}`).then(function (g) {
      stopPoll(); TH = null; BODY.innerHTML = ''; BODY.classList.remove('sc-thread-b'); TABS.hidden = true;
      var top = el('div', 'sc-top'); top.appendChild(btn('→', 'sc-back', function () { return openChat(gid); })); top.appendChild(el('b', 'sc-ttl', esc(g.title))); BODY.appendChild(top);
      if (g.descr) BODY.appendChild(el('p', 'sc-bio', esc(g.descr)));
      var mgr = g.role === 'owner' || g.role === 'mod', bar = el('div', 'sc-act');
      if (mgr) { bar.appendChild(btn('إعدادات', '', function () { return groupForm(g); })); bar.appendChild(btn('سجل الإشراف', '', function () { return groupLog(g); })); }
      bar.appendChild(btn('مغادرة', '', function () { return confirmBox('مغادرة المجموعة؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/leave`).then(function () { toast('غادرت المجموعة'); show('chats'); }); }); }));
      bar.appendChild(btn('إبلاغ', '', function () { return reportDlg('group', gid); })); BODY.appendChild(bar);
      if (g.pending.length) { BODY.appendChild(el('h3', 'sc-h', 'طلبات الانضمام')); g.pending.forEach(function (p) { BODY.appendChild(pRow(p, [btn('قبول', 'pri', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/approve', { ok: true }).then(function () { return groupInfo(gid); }); }), btn('رفض', '', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/approve', { ok: false }).then(function () { return groupInfo(gid); }); })])); }); }
      BODY.appendChild(el('h3', 'sc-h', 'الأعضاء <small>(' + g.members.length + '/' + g.max_members + ')</small>'));
      g.members.forEach(function (p) {
        var acts = []; if (mgr && p.role !== 'owner' && (g.role === 'owner' || p.role === 'member')) {
          if (g.role === 'owner') acts.push(btn(p.role === 'mod' ? 'إلغاء الإشراف' : 'ترقية لمشرف', '', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/role', { role: p.role === 'mod' ? 'member' : 'mod' }).then(function () { return groupInfo(gid); }); }));
          acts.push(btn('إزالة', '', function () { return confirmBox('إزالة ' + p.name + '؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/members/` + p.id, null, 'DELETE').then(function () { return groupInfo(gid); }); }); }));
          acts.push(btn('حظر', '', function () { return confirmBox('حظر ' + p.name + ' من المجموعة؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/members/` + p.id + '?ban=true', null, 'DELETE').then(function () { return groupInfo(gid); }); }); }));
        }
        var r = pRow(p, acts); r.querySelector('.pf-rt b').insertAdjacentHTML('beforeend', p.role === 'owner' ? ' <small>مالك</small>' : p.role === 'mod' ? ' <small>مشرف</small>' : ''); BODY.appendChild(r);
      });
      if (mgr) { BODY.appendChild(btn('+ إضافة صديق للمجموعة', 'pri', function () { return addFriend(gid); })); }
    });
  }
  function addFriend(gid) {
    return api('/api/social/friends').then(function (r) {
      var d = el('div', 'pf-res'); d.appendChild(el('h3', 'sc-h', 'اختر صديقاً لإضافته')); if (!r.friends.length) d.appendChild(empty('لا أصدقاء لإضافتهم'));
      r.friends.forEach(function (p) { d.appendChild(pRow(p, [btn('إضافة', 'pri', function () { return post(`/api/social/groups/${gid}/members`, { user_id: p.id }).then(function () { toast('تمت الإضافة'); return groupInfo(gid); }); })])); }); BODY.appendChild(d);
    });
  }
  function groupLog(g) {
    return api(`/api/social/groups/${g.id}/log`).then(function (r) {
      var A = { create: 'أنشأ المجموعة', join: 'انضم', leave: 'غادر', add: 'أضاف', remove: 'أزال', ban: 'حظر', role: 'غيّر دور', edit: 'عدّل الإعدادات', pin: 'ثبّت رسالة', unpin: 'ألغى التثبيت', approve: 'قبل طلب', reject: 'رفض طلب', del_msg: 'حذف رسالة', transfer: 'نقل الملكية' };
      var d = el('div', 'pf-res'); d.appendChild(el('h3', 'sc-h', 'سجل الإشراف')); if (!r.items.length) d.appendChild(empty('لا سجل'));
      r.items.forEach(function (x) { d.appendChild(el('p', 'sc-log', esc(ago(x.at)) + ' — <b>' + esc(x.actor) + '</b> ' + esc(A[x.action] || x.action) + (x.target ? ' <b>' + esc(x.target) + '</b>' : '') + (x.detail ? ' (' + esc(x.detail) + ')' : ''))); }); BODY.appendChild(d);
    });
  }

  /* ───── المجتمع ومحادثة المعيد */
  function vComm() { return post('/api/social/community/open').then(function (r) { return openChat(r.chat_id, { title: 'المجتمع' }); }); }
  function vTeacher() {
    return post('/api/social/teacher/open').then(function (r) { return openChat(r.chat_id, { title: 'المعيد' }); }).catch(function (e) {
      BODY.innerHTML = ''; BODY.appendChild(el('p', 'note warn', esc(e.message || 'التواصل مع المعيد غير متاح الآن')));
    });
  }

  /* ───── التهيئة */
  function addMenu() {
    var m = document.getElementById('tb-menu'); if (!m) return false; if (m.querySelector('[data-sc]')) return true;
    var b = el('button', '', '💬 التواصل <span class="sc-n" hidden></span>'); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.setAttribute('data-sc', '1');
    b.onclick = function () { m.hidden = true; open('chats'); }; m.insertBefore(b, m.firstChild); dot(LASTN); return true;
  }
  function init() {
    api('/api/social/config').then(function (c) {
      if (!c || c.role !== 'student' || !c.enabled) return; CFG = c;
      var tries = 0, iv = setInterval(function () { if (addMenu() || ++tries > 20) clearInterval(iv); }, 300);
      tick(); setInterval(tick, 30000); document.addEventListener('visibilitychange', tick);
      var q = new URLSearchParams(location.search).get('soc');
      if (q) { try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) { /* لا يهم */ } setTimeout(function () { open('chats', q); }, 600); }
      window.TTA_SOCIAL = { open: open };
    }).catch(function () {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}());
