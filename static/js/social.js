/* التواصل الاجتماعي للطالب: أصدقاء • محادثات خاصة • مجموعات • مجتمع • محادثة المعيد. يعتمد على api/toast/ask من common.js.
   الأمان: نصوص الرسائل تُعرض بـ textContent فقط (لا innerHTML)، وكل صلاحية تُتحقق في الخادم؛ الواجهة لا تفترض نجاحاً قبل ردّ الخادم. */
(function () {
  'use strict';
  var api = window.api, toast = window.toast, ask = window.ask;
  if (!localStorage.getItem('tta_token') || typeof api !== 'function') return;
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var el = function (t, c, h) { var x = document.createElement(t); if (c) x.className = c; if (h != null) x.innerHTML = h; return x; };
  var STAFFM = false, REC = null, CFG = null, MD = null, BODY = null, TABS = null, TAB = 'chats', TH = null, POLL = null, URLS = {};
  var STAFF_TABS = [['groups', 'المجموعات'], ['chats', 'محادثاتي'], ['comm', 'المجتمع']];
  var TAB_LIST = [['hub', 'التواصل'], ['chats', 'المحادثات'], ['friends', 'الأصدقاء'], ['groups', 'المجموعات'], ['comm', 'المجتمع'], ['teacher', 'المعيد']];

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
  var GI = { f: { t: 'بنات', ic: '🩷', c: 'sc-g-f' }, m: { t: 'شباب', ic: '💜', c: 'sc-g-m' }, x: { t: 'مختلطة', ic: '💬', c: 'sc-g-x' } };
  function gbadge(g) { var i = GI[g] || GI.x; return '<span class="sc-gb ' + i.c + '">' + i.ic + ' ' + i.t + '</span>'; }
  /* الروابط: نص آمن بعقد DOM (لا innerHTML)، وhttp/https فقط، وrel يمنع تسريب المصدر */
  var URL_RE = /https?:\/\/[^\s<>"'\u200f\u200e]+/gi;
  function linkify(node, text) {
    var last = 0, m; URL_RE.lastIndex = 0;
    while ((m = URL_RE.exec(text))) {
      var raw = m[0], u = raw, tr = (u.match(/[.,;:!?)\]\u060c\u061b\u061f]+$/) || [''])[0]; if (tr) u = u.slice(0, u.length - tr.length);
      if (m.index > last) node.appendChild(document.createTextNode(text.slice(last, m.index)));
      var ok = false; try { var pu = new URL(u); ok = pu.protocol === 'http:' || pu.protocol === 'https:'; } catch (e) { ok = false; }
      if (ok) { var a = document.createElement('a'); a.href = u; a.target = '_blank'; a.rel = 'noopener noreferrer nofollow'; a.className = 'sc-a'; a.textContent = u; node.appendChild(a); } else node.appendChild(document.createTextNode(u));
      if (tr) node.appendChild(document.createTextNode(tr));
      last = m.index + raw.length;
    }
    if (last < text.length) node.appendChild(document.createTextNode(text.slice(last)));
  }
  /* الوسائط: تُجلب بالتوكن كـ blob (لا رابط عام) وتُخزَّن مؤقتاً في الصفحة */
  var MEDIA = {};
  function mediaUrl(id, q) {
    var key = q ? id + '?' + q : id;
    if (MEDIA[key]) return MEDIA[key];
    return (MEDIA[key] = fetch('/api/social/media/' + id + (q ? '?' + q : ''), { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } })
      .then(function (r) { if (!r.ok) throw new Error('media'); return r.blob(); }).then(function (b) { return URL.createObjectURL(b); }).catch(function (e) { delete MEDIA[key]; throw e; }));
  }
  function fmtT(n) { n = Math.max(0, n | 0); return Math.floor(n / 60) + ':' + ('0' + (n % 60)).slice(-2); }
  function attNode(a) {
    if (a.kind === 'audio') {
      var w = el('div', 'sc-au'), b = el('button', 'sc-play', '▶'), t = el('span', 'sc-dur', fmtT(a.dur)), au = null; b.type = 'button'; b.setAttribute('aria-label', 'تشغيل الرسالة الصوتية');
      b.onclick = function () {
        if (au) { if (au.paused) au.play().catch(function () {}); else au.pause(); return; }
        b.disabled = true;
        mediaUrl(a.id).then(function (u) {
          au = new Audio(u); au.onplay = function () { b.textContent = '⏸'; b.setAttribute('aria-label', 'إيقاف مؤقت'); }; au.onpause = function () { b.textContent = '▶'; b.setAttribute('aria-label', 'تشغيل الرسالة الصوتية'); };
          au.onended = function () { b.textContent = '▶'; t.textContent = fmtT(a.dur); }; au.ontimeupdate = function () { t.textContent = fmtT(au.currentTime); };
          b.disabled = false; return au.play();
        }).catch(function () { b.disabled = false; toast('تعذّر تشغيل الصوت', true); });
      };
      w.appendChild(b); w.appendChild(el('span', 'sc-wave', '▁▃▅▇▅▃▁▃▅▃▁')); w.appendChild(t); return w;
    }
    if (a.kind === 'file') return docNode(a);
    if (a.kind === 'video') return vidNode(a);
    var bt = el('button', 'sc-img', ''); bt.type = 'button'; bt.setAttribute('aria-label', 'عرض الصورة'); var im = document.createElement('img'); im.alt = 'صورة مرسلة'; im.loading = 'lazy'; bt.appendChild(im);
    mediaUrl(a.id).then(function (u) { im.src = u; }).catch(function () { bt.textContent = '🖼 تعذّر تحميل الصورة'; });
    bt.onclick = function () { if (!im.src) return; var ov = el('div', 'sc-ov sc-view'), x = document.createElement('img'); x.alt = 'صورة مكبّرة'; x.src = im.src; ov.appendChild(x); ov.onclick = function () { ov.remove(); }; (MD || document.body).appendChild(ov); };
    return bt;
  }
  function confirmBox(msg, danger) { return typeof ask === 'function' ? ask(msg, { danger: !!danger }) : Promise.resolve(window.confirm(msg)); }

  /* ───── النقطة الحمراء + الاستطلاع الخفيف */
  var DOT = null, LASTN = 0;
  function dot(n) {
    LASTN = n; var um = document.getElementById('tb-um'); if (!um) return;
    if (!DOT) { DOT = el('span', 'sc-dot'); DOT.setAttribute('aria-hidden', 'true'); um.style.position = um.style.position || 'relative'; um.appendChild(DOT); }
    DOT.hidden = !n; var pn = document.querySelector('#tb-sc .sc-pn'); if (pn) { pn.textContent = n > 99 ? '99+' : n; pn.hidden = !n; } var m = document.querySelector('[data-sc]'); if (m) { var b = m.querySelector('.sc-n'); if (b) { b.textContent = n > 99 ? '99+' : n; b.hidden = !n; } }
  }
  function tick() {
    if (document.hidden || STAFFM) return;
    api('/api/social/unread').then(function (r) { dot((r.n || 0) + (r.requests || 0)); }).catch(function () {});
  }

  /* ───── الإطار (طالب: واجهة دردشة بتبويبات سفلية • معيد/إدارة: تبويبات علوية كما كانت) */
  var DLG = null, HD = null, NAV = null, KM = null;
  var VIEW_T = { hub: 'التواصل', friends: 'الأصدقاء', groups: 'المجموعات', comm: 'المجتمع', teacher: 'المعيد' };
  var IC = {
    dm: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 3H4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h3v4l5-4h8a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2z"/></svg>',
    group: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><circle cx="17" cy="9" r="2.4"/><path d="M16.5 14.6c2.6.2 4.5 2 4.5 5.4"/></svg>',
    community: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.6 4 5.6 4 9s-1.4 6.4-4 9c-2.6-2.6-4-5.6-4-9s1.4-6.4 4-9z"/></svg>',
    teacher: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11.5V16c0 1.4 2.7 3 6 3s6-1.6 6-3v-4.5"/></svg>',
    plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    more: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="5" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="12" cy="19" r="1.8"/></svg>',
    back: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    send: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 21 3l-5.5 18-4.2-7.3z"/></svg>',
    mic: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
    clip: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5 12 19.5a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.5 17a1.6 1.6 0 0 1-2.3-2.3L14.5 7.5"/></svg>'
  };
  function icBtn(cls, svg, label, fn) { var b = el('button', cls, svg); b.type = 'button'; b.setAttribute('aria-label', label); if (fn) b.onclick = fn; return b; }
  function close() { stopPoll(); recCancel(); TH = null; DLG = HD = NAV = KM = null; if (MD) { MD.remove(); MD = null; document.removeEventListener('keydown', onKey); } tick(); }
  function onKey(e) { if (e.key === 'Escape') { if (KM && !KM.hidden) { KM.hidden = true; return; } if (TH) { back(); } else if (!STAFFM && TAB !== 'hub') show('hub'); else close(); } }
  function menuItems() {
    var it = [['friends', 'الأصدقاء وطلبات الصداقة'], ['groups', 'المجموعات (إنشاء/انضمام)']];
    if (CFG.community) it.push(['comm', 'المجتمع']);
    if (CFG.teacher && CFG.teacher.mode !== 'closed') it.push(['teacher', 'مراسلة المعيد']);
    it.push(['saved', 'الرسائل المحفوظة']); it.push(['notif', 'تحكّم بالإشعارات']); it.push(['priv', 'الخصوصية والأجهزة']); return it;
  }
  function open(tab, deep) {
    close(); var stu = !STAFFM;
    MD = el('div', 'pf-ov sc-full'); MD.onclick = function (e) { if (e.target === MD) close(); };
    var d = DLG = el('div', 'pf-d sc-d' + (stu ? ' sc-wa' : '')); d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', 'التواصل');
    var hd = el('div', 'pf-h' + (stu ? ' sc-hd' : ''), '<b>التواصل</b>'), x = el('button', 'pf-x', '✕'); x.type = 'button'; x.setAttribute('aria-label', 'إغلاق'); x.onclick = close;
    if (stu) {
      var bk = icBtn('sc-hb sc-hback', IC.back, 'رجوع إلى المحادثات', function () { show('hub'); }); bk.hidden = true; hd.insertBefore(bk, hd.firstChild);
      var km = icBtn('sc-hb sc-kebab', IC.more, 'المزيد', function (e) { e.stopPropagation(); KM.hidden = !KM.hidden; }); km.setAttribute('aria-haspopup', 'menu');
      KM = el('div', 'sc-kmenu'); KM.setAttribute('role', 'menu'); KM.hidden = true;
      menuItems().forEach(function (m) { var b = el('button', 'sc-mi', esc(m[1])); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.dataset.t = m[0]; b.onclick = function () { KM.hidden = true; if (m[0] === 'saved') { HUB.f = 'saved'; show('hub'); } else if (m[0] === 'notif') notifDlg(); else if (m[0] === 'priv') privDlg(); else show(m[0]); }; KM.appendChild(b); });
      hd.appendChild(km); hd.appendChild(x); d.onclick = function () { if (KM) KM.hidden = true; };
      HD = { root: hd, t: hd.querySelector('b'), bk: bk };
    } else hd.appendChild(x);
    TABS = el('div', 'pf-tabs sc-tabs'); TABS.setAttribute('role', 'tablist');
    (STAFFM ? STAFF_TABS : TAB_LIST).forEach(function (t) {
      if (!STAFFM && t[0] === 'comm' && !CFG.community) return; if (!STAFFM && t[0] === 'teacher' && CFG.teacher.mode === 'closed') return;
      var b = el('button', '', t[1]); b.type = 'button'; b.dataset.t = t[0]; b.setAttribute('role', 'tab'); b.onclick = function () { stopPoll(); TH = null; show(t[0]); }; TABS.appendChild(b);
    });
    TABS.hidden = stu;
    BODY = el('div', 'pf-b sc-b'); d.appendChild(hd); if (stu) d.appendChild(KM); d.appendChild(TABS); d.appendChild(BODY);
    if (stu) {
      NAV = el('nav', 'sc-nav'); NAV.setAttribute('role', 'tablist'); NAV.setAttribute('aria-label', 'أقسام التواصل');
      HUB_SECS.forEach(function (k) {
        var b = el('button', 'sc-sec', '<span class="sc-ni">' + IC[k[0]] + '</span><span class="sc-nl">' + esc(k[1]) + '</span><i class="sc-nb" hidden></i>'); b.type = 'button'; b.dataset.s = k[0]; b.setAttribute('role', 'tab');
        b.onclick = function () { HUB.sec = k[0]; hubGo(); }; NAV.appendChild(b);
      }); d.appendChild(NAV);
    }
    MD.appendChild(d); document.body.appendChild(MD); document.addEventListener('keydown', onKey); d.tabIndex = -1; try { d.focus({ preventScroll: true }); } catch (e) { x.focus(); }
    if (deep && /^\d+$/.test(String(deep))) openChat(+deep); else show(deep === 'friends' ? 'friends' : (tab || 'chats'));
  }
  function head(t) {
    if (!HD) return; HD.root.hidden = false; HD.t.textContent = VIEW_T[t] || 'التواصل'; HD.bk.hidden = t === 'hub'; NAV.hidden = t !== 'hub'; DLG.dataset.v = t;
    var f = DLG.querySelector('.sc-fab'); if (f && t !== 'hub') f.remove();
  }
  function show(t) {
    if (!STAFFM && t === 'chats') t = 'hub';
    TAB = t; if (KM) KM.hidden = true; TABS.hidden = !STAFFM; head(t);
    [].forEach.call(TABS.children, function (b) { var on = b.dataset.t === t; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    BODY.classList.remove('sc-thread-b'); BODY.removeAttribute('data-gk');
    if (!(t === 'hub' && CH.items && HUB.f !== 'mention' && HUB.f !== 'saved')) { BODY.innerHTML = ''; BODY.appendChild(empty('جارٍ التحميل…')); }
    ({ hub: vHub, chats: vChats, friends: vFriends, groups: STAFFM ? vStaffGroups : vGroups, comm: vComm, teacher: vTeacher }[t] || vChats)().then(gnote).catch(function (e) { BODY.innerHTML = ''; BODY.appendChild(el('p', 'note warn', esc(e.message || 'تعذّر التحميل'))); });
  }
  function gnote() {                                                  // في وضع الفصل: تنبيه الطالب الذي لم يُحدَّد جنسه
    if (STAFFM || !CFG.sep || CFG.gender || !BODY || TAB === 'chats' || TAB === 'teacher') return;
    BODY.insertBefore(el('p', 'note warn', 'لم يحدد المعيد جنسك بعد، لذلك لا تظهر لك أسماء الزملاء ولا المجموعات الآن. سيظهر كل شيء بعد تحديده.'), BODY.firstChild);
  }
  function back() { stopPoll(); recCancel(); TH = null; BODY.removeAttribute('data-gk'); show(STAFFM ? (TAB === 'comm' || TAB === 'teacher' ? 'chats' : TAB) : (TAB === 'friends' || TAB === 'groups' ? TAB : 'hub')); }

  /* ───── المحادثات */
  function vChats() {
    return api('/api/social/chats').then(function (r) {
      BODY.innerHTML = '';
      if (!r.items.length) { BODY.appendChild(empty('لا توجد محادثات بعد. أضف زملاءك من «الأصدقاء» أو انضم لمجموعة.')); return; }
      r.items.forEach(function (c) {
        var row = el('button', 'pf-row sc-row'); row.type = 'button';
        row.appendChild(c.peer ? av(c.peer) : av({ name: c.kind === 'teacher' ? 'م' : c.title }));
        var t = el('div', 'pf-rt', '<b>' + esc(c.title) + (c.kind === 'group' ? ' ' + gbadge(c.gender) : '') + (c.kind === 'teacher' ? ' <small>' + esc({ new: 'جديدة', replying: 'قيد الرد', answered: 'تم الرد', closed: 'مغلقة' }[c.status] || '') + '</small>' : '') + '</b><span>' + esc(c.last ? (c.last.mine ? 'أنت: ' : '') + c.last.body : 'لا رسائل') + '</span>');
        row.appendChild(t);
        if (c.unread) row.appendChild(el('span', 'sc-badge', c.unread > 99 ? '99+' : c.unread));
        row.onclick = function () { openChat(c.id); }; BODY.appendChild(row);
      });
    });
  }

  /* ───── مركز التواصل: أقسام سفلية × شرائح تصفية × بحث (v10.9.12). القائمة تُعرض فوراً من الذاكرة ثم تُحدَّث بصمت */
  var HUB = { sec: 'dm', f: 'all', q: '', x: null };
  var CH = { items: null, sig: '' };
  var HUB_SECS = [['dm', 'الخاص'], ['group', 'المجموعات'], ['community', 'المجتمعات'], ['teacher', 'المحادثة العامة']];
  var HUB_FILTERS = [['all', 'الكل'], ['unread', 'غير المقروء'], ['read', 'المقروء'], ['new', 'الجديدة'], ['old', 'القديمة'], ['friends', 'الأصدقاء'], ['mention', 'المنشن'], ['saved', 'المحفوظات'], ['archived', 'المؤرشفة']];
  var HUB_NEW_DAYS = 3;
  function hubFilter(items, f) {
    var lim = Date.now() - HUB_NEW_DAYS * 864e5;
    return items.filter(function (c) {
      var t = Date.parse(c.at || '') || 0;
      if (f === 'archived') return !!c.archived; if (c.archived) return false;
      return f === 'unread' ? c.unread > 0 : f === 'read' ? !c.unread : f === 'new' ? t >= lim : f === 'old' ? t < lim : f === 'friends' ? c.kind === 'dm' : true;
    });
  }
  function hubChip(label, on, fn, cnt) {
    var b = el('button', 'sc-chip', esc(label) + (cnt ? ' <i>' + cnt + '</i>' : '')); b.type = 'button'; b.setAttribute('aria-pressed', String(!!on)); b.onclick = fn; return b;
  }
  function wtime(iso) {                                              // وقت مختصر: اليوم ← الساعة، أمس، يوم الأسبوع، ثم التاريخ
    var d = new Date(iso), n = new Date(); if (isNaN(d)) return '';
    var days = Math.round((new Date(n.getFullYear(), n.getMonth(), n.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    if (days <= 0) return d.toLocaleTimeString('ar', { hour: 'numeric', minute: '2-digit' });
    if (days === 1) return 'أمس'; if (days < 7) return d.toLocaleDateString('ar', { weekday: 'long' });
    return d.toLocaleDateString('ar', { day: 'numeric', month: 'numeric', year: '2-digit' });
  }
  function hubOpenRow(c) {
    var row = el('button', 'pf-row sc-row' + (c.unread ? ' unr' : '')); row.type = 'button'; row.appendChild(c.peer ? av(c.peer) : av({ name: c.kind === 'teacher' ? 'م' : c.title }));
    var rt = el('div', 'pf-rt'), r1 = el('div', 'sc-r1'), r2 = el('div', 'sc-r2'), pv = el('span', 'sc-pv');
    r1.appendChild(el('b', '', esc(c.title))); if (c.channel) r1.appendChild(el('span', 'sc-ch', '📢')); if (c.pinned) r1.appendChild(el('span', 'sc-pn', '📌')); if (c.kind === 'group') r1.insertAdjacentHTML('beforeend', gbadge(c.gender));
    r1.appendChild(el('time', 'sc-tm', esc(c.at ? wtime(c.at) : '')));
    pv.textContent = c.last ? (c.last.mine ? 'أنت: ' : '') + c.last.body : 'لا رسائل'; r2.appendChild(pv);
    if (c.unread) r2.appendChild(el('span', 'sc-badge', c.unread > 99 ? '99+' : c.unread));
    rt.appendChild(r1); rt.appendChild(r2); row.appendChild(rt);
    row.onclick = function () { if (row._lp) { row._lp = false; return; } openChat(c.id, c.kind === 'group' ? {} : { title: c.title, peer: c.peer }); };
    if (!(STAFFM && c.kind !== 'group') && c.kind !== 'teacher') {
      var tmr = null; row.addEventListener('contextmenu', function (e) { e.preventDefault(); rowMenu(c); });
      row.addEventListener('touchstart', function () { tmr = setTimeout(function () { row._lp = true; rowMenu(c); }, 550); }, { passive: true });
      ['touchend', 'touchmove', 'touchcancel'].forEach(function (n) { row.addEventListener(n, function () { clearTimeout(tmr); }, { passive: true }); });
    }
    return row;
  }
  function fetchChats() { return api('/api/social/chats').then(function (r) { var s = JSON.stringify(r.items); CH.items = r.items; var ch = s !== CH.sig; CH.sig = s; return ch; }); }
  function vHub() {
    var had = !!CH.items, plain = HUB.f !== 'mention' && HUB.f !== 'saved', s0 = CH.sig;
    if (had && plain) hubPaint(CH.items, null);
    return fetchChats().then(function (ch) {
      if (!MD || TAB !== 'hub' || TH) return;
      if (had && plain && !ch) return;
      return hubGo();
    });
  }
  function hubGo() {                                                  // يعيد الرسم من الذاكرة؛ المنشن/المحفوظات تحتاج طلباً خفيفاً
    if (!MD || TH) return Promise.resolve();
    var f = HUB.f; HUB.x = null;
    if ((f === 'mention' && !STAFFM) || f === 'saved') return api(f === 'saved' ? '/api/social/saved' : '/api/social/mentions').then(function (x) { HUB.x = x; hubPaint(CH.items || [], x); });
    hubPaint(CH.items || [], null); return Promise.resolve();
  }
  function hubPaint(all, extra) {
    var fr = BODY.querySelector('.sc-hubf'), si, fl, box;
    if (!fr) {
      BODY.innerHTML = ''; BODY.classList.remove('sc-thread-b'); BODY.removeAttribute('data-gk');
      fr = el('div', 'sc-hubf'); if (CFG.stories) { fr.appendChild(el('div', 'sc-stb')); storiesLoad(); } var sw = el('div', 'sc-hsearch'); si = document.createElement('input'); si.type = 'search'; si.placeholder = 'ابحث في المحادثات'; si.setAttribute('aria-label', 'بحث في المحادثات'); si.autocomplete = 'off'; si.value = HUB.q || '';
      si.oninput = function () { HUB.q = si.value.trim(); hubPaint(CH.items || [], HUB.x); gsDebounce(); }; sw.appendChild(si); fr.appendChild(sw);
      fl = el('div', 'sc-fil'); fl.setAttribute('aria-label', 'تصفية'); fr.appendChild(fl); box = el('div', 'sc-hl'); fr.appendChild(box); BODY.appendChild(fr);
    }
    fl = fr.querySelector('.sc-fil'); box = fr.querySelector('.sc-hl'); fl.innerHTML = ''; box.innerHTML = '';
    var q = (HUB.q || '').toLowerCase(), sect = all.filter(function (c) { return c.kind === HUB.sec; });
    var nUnr = sect.filter(function (c) { return c.unread > 0; }).length;
    HUB_FILTERS.forEach(function (k) { fl.appendChild(hubChip(k[1], HUB.f === k[0], function () { HUB.f = k[0]; hubGo(); }, k[0] === 'unread' ? nUnr : 0)); });
    if (NAV) [].forEach.call(NAV.children, function (b) {
      var on = b.dataset.s === HUB.sec, n = all.filter(function (c) { return c.kind === b.dataset.s; }).reduce(function (a, c) { return a + (c.unread || 0); }, 0), nb = b.querySelector('.sc-nb');
      b.classList.toggle('on', on); b.setAttribute('aria-selected', on); nb.textContent = n > 99 ? '99+' : n; nb.hidden = !n;
    });
    hubFab();
    if (extra) {
      var list = extra.items.filter(function (m) { return m.kind === HUB.sec && (!q || (m.title + ' ' + m.name + ' ' + m.body).toLowerCase().indexOf(q) >= 0); });
      if (!list.length) box.appendChild(empty(HUB.f === 'saved' ? 'لا رسائل محفوظة في هذا القسم. اضغط «حفظ» أسفل أي رسالة لتجدها هنا.' : 'لا أحد ذكرك (@' + 'اسم_المستخدم) في هذا القسم خلال آخر 30 يوماً.'));
      list.forEach(function (m) {
        var row = el('button', 'pf-row sc-row sc-hit'); row.type = 'button'; row.appendChild(av({ name: m.title }));
        row.appendChild(el('div', 'pf-rt', '<div class="sc-r1"><b>' + esc(m.title) + '</b></div><div class="sc-r2"><span class="sc-pv">' + esc(m.name) + ': ' + esc(m.body) + '</span></div>')); row.onclick = function () { openChat(m.chat_id); }; box.appendChild(row);
      }); return;
    }
    var items = hubFilter(sect, HUB.f).filter(function (c) { return !q || ((c.title || '') + ' ' + (c.last ? c.last.body : '')).toLowerCase().indexOf(q) >= 0; });
    if (HUB.f === 'friends' && HUB.sec !== 'dm') { box.appendChild(el('p', 'sc-bio', 'مرشّح «الأصدقاء» يخص المحادثات الخاصة فقط.')); return; }
    if (HUB.f === 'mention' && STAFFM) { box.appendChild(empty('المنشن متاح للطلاب فقط')); return; }
    var frag = document.createDocumentFragment(); items.forEach(function (c) { frag.appendChild(hubOpenRow(c)); }); box.appendChild(frag);
    if (!items.length) {
      var msg = { dm: 'لا محادثات خاصة هنا. ابدأ من «الأصدقاء».', group: 'لا مجموعات مطابقة.', community: 'لا مجتمعات مطابقة.', teacher: 'لا محادثة عامة مطابقة.' }[HUB.sec];
      if (!(HUB.gres && HUB.gres.q === (HUB.q || '') && HUB.gres.items.length)) box.appendChild(empty(q ? 'لا نتائج للبحث' : (HUB.f === 'all' ? msg : 'لا نتائج لهذا المرشّح')));
    }
    var gr = HUB.gres && HUB.gres.q === (HUB.q || '') ? HUB.gres.items : null;
    if (gr && gr.length) { var gh = el('h3', 'sc-h', 'نتائج في الرسائل'); box.appendChild(gh); gr.forEach(function (x) { box.appendChild(gsRow(x)); }); var em = box.querySelector('.sc-empty'); if (em) em.remove(); }
    if (HUB.f === 'all' && !q && HUB.sec === 'community' && CFG.community && !items.length) box.appendChild(btn('الدخول إلى المجتمع', 'pri', function () { return vComm(); }));
    if (HUB.f === 'all' && !q && HUB.sec === 'teacher' && CFG.teacher && CFG.teacher.mode !== 'closed' && !items.length) box.appendChild(btn('مراسلة المعيد', 'pri', function () { return vTeacher(); }));
  }
  function hubFab() {                                                 // زر عائم: يبدأ الإجراء المناسب للقسم (محادثة جديدة/مجموعة/…)
    if (!DLG) return; var f = DLG.querySelector('.sc-fab'), tgt = { dm: 'friends', group: 'groups', community: 'comm', teacher: 'teacher' }[HUB.sec];
    var ok = !(HUB.sec === 'community' && !CFG.community) && !(HUB.sec === 'teacher' && (!CFG.teacher || CFG.teacher.mode === 'closed'));
    if (!ok) { if (f) f.remove(); return; }
    if (!f) { f = icBtn('sc-fab', IC.plus, '', null); DLG.appendChild(f); }
    f.setAttribute('aria-label', { dm: 'محادثة جديدة', group: 'مجموعة جديدة', community: 'فتح المجتمع', teacher: 'مراسلة المعيد' }[HUB.sec]); f.onclick = function () { show(tgt); };
  }

  /* ───── شاشة المحادثة */
  function stopPoll() { if (POLL) { clearInterval(POLL); POLL = null; } }
  function openChat(id, opts) {
    stopPoll(); TH = { id: id, last: 0, role: '', kind: '', mine: {}, peerRead: 0, canSend: true, opts: opts || {} };
    TABS.hidden = true; if (HD) HD.root.hidden = true; if (NAV) NAV.hidden = true; if (DLG) { var fb = DLG.querySelector('.sc-fab'); if (fb) fb.remove(); DLG.dataset.v = 'thread'; } BODY.innerHTML = ''; BODY.classList.add('sc-thread-b');
    var top = el('div', 'sc-top'), bk = el('button', 'sc-back', IC.back); bk.type = 'button'; bk.onclick = function () { back(); }; bk.setAttribute('aria-label', 'رجوع');
    var ttl = el('b', 'sc-ttl', '…'), act = el('div', 'sc-act'), avw = el('span', 'sc-avw'), tcol = el('div', 'sc-tcol'); tcol.appendChild(ttl); top.appendChild(bk); top.appendChild(avw); top.appendChild(tcol); top.appendChild(act);
    var list = el('div', 'sc-msgs'); list.setAttribute('role', 'log'); list.setAttribute('aria-live', 'polite');
    var more = btn('رسائل أقدم', 'sc-more', function () { return load(true); }); more.hidden = true;
    var pin = el('div', 'sc-pin'); pin.hidden = true;
    var mc = null, comp = el('form', 'sc-comp'), pill = el('div', 'sc-pill'), ta = el('textarea'); ta.rows = 1; ta.maxLength = CFG.max_msg; ta.placeholder = 'مراسلة'; ta.setAttribute('aria-label', 'نص الرسالة');
    var sb = el('button', 'btn pri sc-send', IC.send); sb.type = 'submit'; sb.setAttribute('aria-label', 'إرسال');
    pill.appendChild(ta);
    if (CFG.images || CFG.files || CFG.video) {
      var pk = el('button', 'sc-tool', IC.clip); pk.type = 'button'; pk.setAttribute('aria-label', 'إرفاق صورة'); var fi = document.createElement('input'); fi.type = 'file'; fi.accept = 'image/jpeg,image/png,image/webp'; fi.hidden = true;
      pk.onclick = function () { if (CFG.files || CFG.video) attachMenu(pk, fi, ta); else fi.click(); }; fi.multiple = true; fi.onchange = function () { var l = fi.files ? [].slice.call(fi.files) : []; fi.value = ''; if (l.length) pickImage(l, ta); }; pill.appendChild(pk); pill.appendChild(fi);
    }
    if (CFG.voice && window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      mc = el('button', 'sc-tool sc-mic', IC.mic); mc.type = 'button'; mc.setAttribute('aria-label', 'تسجيل رسالة صوتية'); mc.onclick = function () { recStart(comp); }; comp.classList.add('vm');
    }
    comp.appendChild(pill); if (mc) comp.appendChild(mc); comp.appendChild(sb);
    var note = el('div', 'sc-note'); note.hidden = true;
    BODY.appendChild(top); BODY.appendChild(pin); BODY.appendChild(more); BODY.appendChild(list); BODY.appendChild(note); var rpb = el('div', 'sc-rpb'); rpb.hidden = true; BODY.appendChild(rpb); BODY.appendChild(comp);
    TH.ui = { rpb: rpb, tcol: tcol, avw: avw, top: top, list: list, ttl: ttl, act: act, more: more, ta: ta, sb: sb, note: note, comp: comp, pin: pin };
    ta.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); comp.requestSubmit(); } };
    ta.oninput = function () { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 120) + 'px'; comp.classList.toggle('has', !!ta.value.trim()); try { var k = 'tta_dr_' + id, v = ta.value; if (v.trim()) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (e) { /* التخزين غير متاح */ } };
    try { var dr = localStorage.getItem('tta_dr_' + id); if (dr) { ta.value = dr; comp.classList.add('has'); } } catch (e) { /* لا يهم */ }
    comp.onsubmit = function (e) { e.preventDefault(); var t = ta.value.trim(); if (!t) return; ta.value = ''; ta.style.height = 'auto'; comp.classList.remove('has'); try { localStorage.removeItem('tta_dr_' + id); } catch (e) { /* لا يهم */ } if (TH.edit) return doEdit(t); sendMsg(t); };
    if (MC[id]) { TH.fromCache = true; onMsgs(MC[id], id, false, false, true); }
    return load(false).then(function () { if (TH && TH.opts.jump) jumpTo(TH.opts.jump); POLL = setInterval(function () { if (!document.hidden && TH && TH.id === id) load(false, true); }, 4000); if (window.matchMedia && matchMedia('(pointer:fine)').matches) ta.focus(); });
  }
  function matCard(id) {
    var c = el('div', 'sc-mat'); c.style.cssText = 'border:1px solid var(--line,#ccd);border-radius:12px;padding:10px;margin-bottom:6px;background:rgba(127,127,127,.08)';
    c.innerHTML = '<small class="muted">↪ مادة محوّلة</small><div class="sc-mt">…</div>';
    api('/api/favorites/card/' + id).then(function (d) {
      var k = d.kind === 'youtube' ? '🎬 فيديو' : d.kind === 'link' ? '🔗 رابط' : '📄 ملف' + (d.ext ? ' ' + esc(d.ext) : '');
      var ok = /^https?:\/\//i.test(d.url || '');
      c.innerHTML = '<small class="muted">↪ مادة محوّلة</small><b style="display:block;overflow-wrap:anywhere">' + esc(d.title) + '</b><small class="muted">' + k + (d.subject ? ' · ' + esc(d.subject) : '') + (d.date ? ' · ' + esc(d.date) : '') + '</small>';
      var row = el('div', ''); row.style.marginTop = '6px';
      if (ok) { var a = el('a', 'btn sm pri', d.kind === 'youtube' ? 'مشاهدة' : 'فتح الرابط'); a.href = d.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; row.appendChild(a); }
      row.appendChild(btn('فتح في المواد', 'sm', function () { close(); location.hash = '#mat'; }));
      c.appendChild(row);
    }).catch(function () { c.innerHTML = '<small class="muted">↪ مادة محوّلة — غير متاحة لك</small>'; });
    return c;
  }
  function bubble(m) {
    var b = el('div', 'sc-m' + (m.mine ? ' mine' : '') + (m.deleted ? ' del' : '')); b.dataset.id = m.id; b.dataset.t = m.at || ''; b.dataset.d = dayKey(m.at);
    if (!m.mine && (TH.kind === 'group' || TH.kind === 'community')) b.appendChild(el('small', 'sc-from', esc(m.name)));
    if (m.reply && !m.deleted) b.appendChild(quoteNode(m.reply));
    if (m.att && !m.deleted) b.appendChild(m.att.local ? el('div', 'sc-up', m.att.local) : attNode(m.att));
    var fw = !m.deleted && /^\u27e6mat:(\d{1,9})\u27e7\n?([\s\S]*)$/.exec(m.body || '');
    if (fw) { b.appendChild(matCard(+fw[1])); m = Object.assign({}, m, { body: fw[2] || '' }); }
    var t = el('div', 'sc-t'); if (m.deleted) t.textContent = 'تم حذف هذه الرسالة'; else linkify(t, m.body || ''); if (!m.deleted && !m.body && m.att) t.hidden = true; b.appendChild(t);
    if (!m.deleted && m.react && Object.keys(m.react).length) b.appendChild(rxNode(m, b));
    var f = el('div', 'sc-f'), tm = el('span', '', esc(ago(m.at))); f.appendChild(tm); if (m.edited && !m.deleted) f.appendChild(el('span', 'sc-ed', 'معدّلة'));
    if (m.mine && (TH.kind === 'dm' || TH.kind === 'teacher')) f.appendChild(el('span', 'sc-tk' + (m.id && m.id <= TH.peerRead ? ' rd' : ''), m.id <= TH.peerRead ? '✓✓' : '✓'));
    if (!m.deleted && m.id) {
      f.appendChild(btn('ردّ', 'sc-lnk sc-lr', function () { setReply(m); }));
      f.appendChild(btn('😊', 'sc-lnk sc-lx', function () { rxPick(m, b); })); f.lastChild.setAttribute('aria-label', 'تفاعل');
      if (m.mine && CFG.edit_min && !m.att && (m.body || '').indexOf('\u27e6mat:') !== 0 && Date.now() - Date.parse(m.at) < CFG.edit_min * 60000) f.appendChild(btn('تعديل', 'sc-lnk sc-le', function () { setEdit(m, b); }));
      var canDel = m.mine || (TH.kind === 'group' && (TH.role === 'owner' || TH.role === 'mod'));
      if (canDel) f.appendChild(btn('حذف', 'sc-lnk', function () { return confirmBox('حذف هذه الرسالة؟', true).then(function (y) { if (!y) return; return post(`/api/social/messages/${m.id}`, null, 'DELETE').then(function () { m.deleted = true; m.body = ''; b.replaceWith(bubble(m)); }); }); }));
      if (!STAFFM) { var sv = btn(m.saved ? 'محفوظة ✓' : 'حفظ', 'sc-lnk', function () { return post(`/api/social/saved/${m.id}`).then(function (r) { m.saved = r.saved; sv.textContent = r.saved ? 'محفوظة ✓' : 'حفظ'; toast(r.saved ? 'حُفظت الرسالة' : 'أُزيلت من المحفوظات'); }); }); sv.setAttribute('aria-label', 'حفظ الرسالة'); f.appendChild(sv); }
      if (!m.mine) f.appendChild(btn('إبلاغ', 'sc-lnk', function () { return reportDlg('message', m.id); }));
      if (TH.kind === 'group' && (TH.role === 'owner' || TH.role === 'mod')) f.appendChild(btn('تثبيت', 'sc-lnk', function () { return post(`/api/social/groups/${TH.id}/pin`, { msg_id: m.id }).then(function () { toast('تم التثبيت'); return refreshInfo(); }); }));
    }
    b.appendChild(f); return b;
  }
  function dayKey(iso) { var d = new Date(iso); return isNaN(d) ? '' : d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }
  function dayLabel(iso) {
    var d = new Date(iso), n = new Date(), days = Math.round((new Date(n.getFullYear(), n.getMonth(), n.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    return days <= 0 ? 'اليوم' : days === 1 ? 'أمس' : days < 7 ? d.toLocaleDateString('ar', { weekday: 'long' }) : d.toLocaleDateString('ar', { day: 'numeric', month: 'long', year: 'numeric' });
  }
  function seps() {
    if (!TH) return; var list = TH.ui.list, last = '';
    [].forEach.call(list.querySelectorAll('.sc-day'), function (x) { x.remove(); });
    [].forEach.call(list.querySelectorAll('.sc-m'), function (n) { var k = n.dataset.d; if (k && k !== last) { list.insertBefore(el('div', 'sc-day', esc(dayLabel(n.dataset.t))), n); last = k; } });
  }
  function paintAll(items, prepend) {
    var u = TH.ui, nearBottom = u.list.scrollHeight - u.list.scrollTop - u.list.clientHeight < 80, h0 = u.list.scrollHeight;
    var frag = document.createDocumentFragment(); items.forEach(function (m) { if (u.list.querySelector('[data-id="' + m.id + '"]')) return; frag.appendChild(bubble(m)); TH.last = Math.max(TH.last, m.id); if (!TH.first || m.id < TH.first) TH.first = m.id; });
    if (prepend) { u.list.insertBefore(frag, u.list.firstChild); u.list.scrollTop += u.list.scrollHeight - h0; } else { u.list.appendChild(frag); if (nearBottom || !TH.shown) u.list.scrollTop = u.list.scrollHeight; }
    TH.shown = true; seps();
  }
  var MC = {};                                                        // آخر صفحة رسائل لكل محادثة: تُعرض فوراً عند الفتح ثم تُحدَّث
  function onMsgs(r, id, older, poll, cached) {
    if (!TH || TH.id !== id) return;
    if (!poll && !older) { TH.kind = r.chat.kind; TH.role = r.role; TH.disabled = r.chat.disabled; header(r); if (!cached && TH.fromCache) { TH.ui.list.innerHTML = ''; TH.first = 0; TH.last = 0; TH.shown = false; TH.fromCache = false; } }
    TH.peerRead = r.peer_read || 0;
    if (!poll && !older && !r.items.length) TH.ui.list.appendChild(el('p', 'sc-empty', 'ابدأ المحادثة بأول رسالة'));
    if (r.items.length) { var e = TH.ui.list.querySelector('.sc-empty'); if (e) e.remove(); }
    paintAll(r.items, !!older); if (!poll) TH.ui.more.hidden = !r.more;
    if (poll) refreshTicks();
    var theirs = r.items.some(function (m) { return !m.mine; });
    if (!cached && TH.last && (theirs || (!poll && !older))) post(`/api/social/chats/${id}/read`, { upto: TH.last }).catch(function () {});
  }
  function load(older, poll) {
    var id = TH.id, q = poll ? '?after=' + TH.last : (older ? '?before=' + (TH.first || 0) : '');
    return api(`/api/social/chats/${id}/messages` + q).then(function (r) {
      if (!poll && !older) { MC[id] = r; if (MC_KEYS.indexOf(id) < 0) { MC_KEYS.push(id); if (MC_KEYS.length > 12) delete MC[MC_KEYS.shift()]; } }
      onMsgs(r, id, older, poll, false);
    });
  }
  var MC_KEYS = [];
  function refreshTicks() { if (!TH) return; [].forEach.call(TH.ui.list.querySelectorAll('.sc-m.mine .sc-tk'), function (t) { var id = +t.closest('.sc-m').dataset.id; var rd = id && id <= TH.peerRead; t.textContent = rd ? '✓✓' : '✓'; t.classList.toggle('rd', !!rd); }); }
  function header(r) {
    var u = TH.ui, c = r.chat; u.ttl.textContent = c.kind === 'dm' ? (TH.opts.title || 'محادثة خاصة') : (c.title || (c.kind === 'teacher' ? 'المعيد' : 'محادثة'));
    if (TH.opts.title) u.ttl.textContent = TH.opts.title;
    u.act.innerHTML = ''; var nm = u.ttl.textContent; u.avw.innerHTML = ''; u.avw.appendChild(av(TH.opts.peer || { name: nm }));
    TH.groupBg = c.bg || ''; var bgx = c.my_bg || c.bg; if (bgx) u.list.setAttribute('data-bg', bgx); else u.list.removeAttribute('data-bg');
    u.tcol.onclick = function () { chatInfo(); }; u.tcol.style.cursor = 'pointer'; u.tcol.setAttribute('role', 'button'); u.tcol.setAttribute('aria-label', 'معلومات المحادثة'); u.avw.onclick = function () { chatInfo(); };
    u.act.appendChild(icBtn('sc-hb sc-hs', '🔍', 'بحث في المحادثة', function () { toggleSearch(); }));
    if (r.presence) TH.presence = r.presence;
    if (c.kind === 'dm') { var pr = TH.presence, tx = ''; if (pr && !pr.hidden) tx = pr.online ? 'متصل الآن' : (pr.at ? 'آخر ظهور ' + wtime(pr.at) : ''); var ps = u.top.querySelector('.sc-sub'); if (tx) { if (!ps) { ps = el('small', 'sc-sub'); u.ttl.insertAdjacentElement('afterend', ps); } ps.textContent = tx; ps.classList.toggle('on', !!(pr && pr.online)); } else if (ps) ps.remove(); }
    if (c.kind === 'group' && c.descr) { var ds = u.top.querySelector('.sc-sub'); if (!ds) { ds = el('small', 'sc-sub'); u.ttl.insertAdjacentElement('afterend', ds); } ds.textContent = c.descr; }
    if (c.kind === 'group') u.act.appendChild(btn('المجموعة', '', function () { return groupInfo(TH.id); }));
    if (c.kind === 'group') { var gk = (r.chat.gender || 'x'); BODY.setAttribute('data-gk', gk); u.ttl.insertAdjacentHTML('beforeend', ' ' + gbadge(gk)); } else BODY.removeAttribute('data-gk');
    if (!(STAFFM && c.kind !== 'group')) { var mb = btn(TH.muted ? 'إلغاء الكتم' : 'كتم', 'sc-mute', function () { return muteDlg(mb); }); u.act.appendChild(mb); }
    if (c.kind === 'teacher' && c.status) u.act.appendChild(el('span', 'sc-st', esc({ new: 'جديدة', replying: 'قيد الرد', answered: 'تم الرد', closed: 'مغلقة' }[c.status] || '')));
    var dis = c.disabled || (c.kind === 'community' && !CFG.community_post && !STAFFM);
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
    var id = TH.id, client = cid || uid(), rp = node ? node._rp : (TH.reply || null), tmp = node || bubble({ id: 0, mine: true, body: text, at: new Date().toISOString(), name: '', deleted: false, reply: rp ? { id: rp.id, name: rp.name, body: rp.body } : null });
    tmp._rp = rp; if (!node) clearBar();
    if (!node) { TH.ui.list.appendChild(tmp); seps(); TH.ui.list.scrollTop = TH.ui.list.scrollHeight; }
    tmp.classList.add('pending'); tmp.classList.remove('fail');
    return api(`/api/social/chats/${id}/messages`, { method: 'POST', body: { body: text, client_id: client, reply_to: rp ? rp.id : 0 } }).then(function (r) {
      if (!TH || TH.id !== id) return; var real = bubble(r.message); tmp.replaceWith(real); TH.last = Math.max(TH.last, r.message.id); TH.ui.list.scrollTop = TH.ui.list.scrollHeight;
    }).catch(function (e) {
      tmp.classList.remove('pending'); tmp.classList.add('fail'); var f = tmp.querySelector('.sc-f'); if (f && !f.querySelector('.sc-rt')) { var rb = btn('فشل — إعادة', 'sc-lnk sc-rt', function () { return sendMsg(text, client, tmp); }); f.appendChild(rb); }
      toast(e.message || 'تعذّر الإرسال', true);
    });
  }
  /* ───── إرسال صورة/صوت: رفع multipart مع تقدّم ونسبة، تحقق النوع والحجم في الخادم، وإعادة محاولة بنفس المعرّف (لا تكرار) */
  function sz(n) { return n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' ك.ب' : (n / 1048576).toFixed(1) + ' م.ب'; }
  function upAtt(blob, kind, dur, caption, client, onp, id) {
    var fd = new FormData(), name = kind === 'audio' ? 'voice' : 'image';
    fd.append('file', blob, name + (blob.type.indexOf('png') >= 0 ? '.png' : blob.type.indexOf('webp') >= 0 ? '.webp' : kind === 'audio' ? '.webm' : '.jpg')); fd.append('kind', kind); fd.append('dur', String(dur || 0)); fd.append('caption', caption || ''); fd.append('client_id', client);
    return api(`/api/social/chats/${id}/attach`, { method: 'POST', form: fd, onProgress: onp });
  }
  function landed(r, id) {                                            // يضيف الرسالة المؤكدة من الخادم مرة واحدة فقط (لا تكرار مع الاستطلاع)
    if (!TH || TH.id !== id) return null; var ex = TH.ui.list.querySelector('[data-id="' + r.message.id + '"]'); if (ex) return ex;
    var real = bubble(r.message); TH.ui.list.appendChild(real); seps(); TH.last = Math.max(TH.last, r.message.id); TH.ui.list.scrollTop = TH.ui.list.scrollHeight; return real;
  }
  function sendAttach(blob, kind, dur, caption, cid, node) {
    var id = TH.id, client = cid || uid(), label = kind === 'audio' ? '🎤 الرسالة الصوتية' : '🖼 الصورة', meta = (dur ? fmtT(dur) + ' • ' : '') + sz(blob.size);
    var tmp = node || bubble({ id: 0, mine: true, body: caption || '', at: new Date().toISOString(), name: '', deleted: false, att: { local: label + ' • ' + meta + ' — جارٍ الرفع… 0%' } });
    if (!node) { TH.ui.list.appendChild(tmp); seps(); TH.ui.list.scrollTop = TH.ui.list.scrollHeight; }
    tmp.classList.add('pending'); tmp.classList.remove('fail'); var up = tmp.querySelector('.sc-up'); if (up) up.textContent = label + ' • ' + meta + ' — جارٍ الرفع… 0%';
    return upAtt(blob, kind, dur, caption, client, function (f) { if (up) up.textContent = label + ' • ' + meta + ' — جارٍ الرفع… ' + Math.round(f * 100) + '%' + (f >= 1 ? ' (جارٍ الحفظ)' : ''); }, id).then(function (r) {
      if (!TH || TH.id !== id) return; var ex = TH.ui.list.querySelector('[data-id="' + r.message.id + '"]'); if (ex) { tmp.remove(); return; }
      var real = bubble(r.message); tmp.replaceWith(real); TH.last = Math.max(TH.last, r.message.id); TH.ui.list.scrollTop = TH.ui.list.scrollHeight;
    }).catch(function (e) {
      tmp.classList.remove('pending'); tmp.classList.add('fail'); if (up) up.textContent = label + ' • ' + meta + ' — ⚠ لم يُرسَل: ' + (e.message || 'تعذّر الإرسال');
      var f = tmp.querySelector('.sc-f'); if (f && !f.querySelector('.sc-rt')) { f.appendChild(btn('فشل — إعادة', 'sc-lnk sc-rt', function () { return sendAttach(blob, kind, dur, caption, client, tmp); })); }
      toast(e.message || 'تعذّر الإرسال', true);
    });
  }
  /* تصغير الصورة في المتصفح (≤1600px، JPEG) قبل الرفع لتوفير البيانات؛ الخادم يفحص النوع والحجم مرة أخرى */
  function shrink(file, maxKb) {
    return new Promise(function (ok, no) {
      var u = URL.createObjectURL(file), im = new Image();
      im.onerror = function () { URL.revokeObjectURL(u); no(new Error('تعذّرت قراءة الصورة')); };
      im.onload = function () {
        URL.revokeObjectURL(u); var w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, 1600 / Math.max(w, h)), q = 0.85, cv = document.createElement('canvas');
        cv.width = Math.max(1, Math.round(w * k)); cv.height = Math.max(1, Math.round(h * k)); var cx = cv.getContext('2d'); cx.fillStyle = '#fff'; cx.fillRect(0, 0, cv.width, cv.height); cx.drawImage(im, 0, 0, cv.width, cv.height);
        (function go() { cv.toBlob(function (b) { if (!b) return no(new Error('تعذّر تجهيز الصورة')); if (b.size > maxKb * 1024 && q > 0.4) { q -= 0.15; return go(); } if (b.size > maxKb * 1024) return no(new Error('الصورة كبيرة جداً')); ok(b); }, 'image/jpeg', q); })();
      };
      im.src = u;
    });
  }
  /* ───── تجهيز الصور قبل الإرسال: معاينة، حذف، إضافة، ترتيب، تعليق عام/لكل صورة، جودة أصلية أو مضغوطة، تقدّم لكل صورة وإعادة محاولة الفاشلة فقط */
  function pickImage(files, ta) { prepImages(files, ta); }
  function prepImages(files, ta) {
    if (!TH || !files || !files.length) return;
    var tid = TH.id, max = CFG.img_batch || 10, cap = (CFG.media_kb || 2500) * 1024, items = [], busy = false, gid = uid(), gsent = false;
    var ov = el('div', 'sc-ov sc-prep'), bx = el('div', 'sc-pp'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', 'تجهيز الصور للإرسال');
    var hd = el('div', 'sc-pph'), ttl = el('b', '', 'تجهيز الصور'), cnt = el('span', 'sc-ppc'), x = icBtn('sc-hb', '✕', 'إلغاء وإغلاق', function () { closeP(); });
    hd.appendChild(ttl); hd.appendChild(cnt); hd.appendChild(x);
    var grid = el('div', 'sc-ppg'), gen = document.createElement('textarea'); gen.rows = 2; gen.maxLength = CFG.max_msg; gen.placeholder = 'تعليق عام (اختياري) — يُرسل مع أول صورة'; gen.setAttribute('aria-label', 'تعليق عام'); gen.value = ta ? ta.value.trim() : ''; gen.className = 'sc-ppt';
    var qa = el('fieldset', 'sc-ppq'); qa.innerHTML = '<legend>الجودة</legend><label><input type="radio" name="pq" value="cmp" checked> مضغوطة <small data-e="cmp"></small></label><label><input type="radio" name="pq" value="orig"> الأصلية بلا ضغط <small data-e="orig"></small></label>';
    var info = el('p', 'sc-ppi'), bar = document.createElement('progress'); bar.max = 100; bar.value = 0; bar.hidden = true; bar.setAttribute('aria-label', 'تقدم الرفع');
    var ft = el('div', 'sc-ppf'), add = el('button', 'btn', '＋ إضافة صور'), go = el('button', 'btn pri', 'إرسال'), no = el('button', 'btn', 'إلغاء'); add.type = go.type = no.type = 'button';
    var fi = document.createElement('input'); fi.type = 'file'; fi.multiple = true; fi.accept = 'image/jpeg,image/png,image/webp'; fi.hidden = true;
    ft.appendChild(add); ft.appendChild(go); ft.appendChild(no); bx.appendChild(hd); bx.appendChild(grid); bx.appendChild(gen); bx.appendChild(qa); bx.appendChild(info); bx.appendChild(bar); bx.appendChild(ft); bx.appendChild(fi); ov.appendChild(bx); (MD || document.body).appendChild(ov);
    function mode() { return bx.querySelector('input[name=pq]:checked').value; }
    function closeP() { if (busy) return; items.forEach(function (i) { URL.revokeObjectURL(i.url); }); ov.remove(); }
    function addFiles(list) {
      var bad = '';
      [].forEach.call(list, function (f) {
        if (!/^image\/(jpeg|png|webp)$/.test(f.type)) { bad = bad || 'صيغة غير مدعومة (المسموح jpg وpng وwebp): ' + f.name; return; }
        if (items.length >= max) { bad = bad || 'الحد الأقصى ' + max + ' صور في الإرسال الواحد'; return; }
        var it = { id: uid(), file: f, url: URL.createObjectURL(f), cap: '', st: 'ready', pr: 0, err: '', blob: null };
        it.p = shrink(f, CFG.media_kb).then(function (b) { it.blob = b; est(); return b; }, function (e) { it.cerr = e.message; est(); return null; }); items.push(it);
      });
      if (bad) toast(bad, true); paint();
    }
    function est() {
      var o = items.reduce(function (a, i) { return a + i.file.size; }, 0), c = items.reduce(function (a, i) { return a + (i.blob ? i.blob.size : i.file.size); }, 0), done = items.every(function (i) { return i.blob || i.cerr; });
      bx.querySelector('[data-e=orig]').textContent = items.length ? '(' + sz(o) + ')' : ''; bx.querySelector('[data-e=cmp]').textContent = items.length ? (done ? '(≈ ' + sz(c) + ')' : '(جارٍ الحساب…)') : '';
    }
    function paint() {
      grid.innerHTML = ''; cnt.textContent = items.length + ' / ' + max;
      items.forEach(function (it, ix) {
        var c = el('div', 'sc-ppx' + (it.st === 'fail' ? ' fail' : it.st === 'ok' ? ' ok' : '')), im = document.createElement('img'); im.src = it.url; im.alt = 'صورة ' + (ix + 1) + ' من ' + items.length; im.loading = 'lazy';
        var tools = el('div', 'sc-ppt2');
        var up = icBtn('sc-hb', '▲', 'تقديم الصورة', function () { if (ix > 0) { var t = items[ix - 1]; items[ix - 1] = it; items[ix] = t; paint(); } }), dn = icBtn('sc-hb', '▼', 'تأخير الصورة', function () { if (ix < items.length - 1) { var t = items[ix + 1]; items[ix + 1] = it; items[ix] = t; paint(); } }), rm = icBtn('sc-hb', '🗑', 'حذف الصورة', function () { URL.revokeObjectURL(it.url); items.splice(ix, 1); paint(); });
        up.disabled = busy || ix === 0; dn.disabled = busy || ix === items.length - 1; rm.disabled = busy || it.st === 'ok'; tools.appendChild(up); tools.appendChild(dn); tools.appendChild(rm);
        var ci = document.createElement('input'); ci.type = 'text'; ci.maxLength = 300; ci.placeholder = 'وصف هذه الصورة (اختياري)'; ci.value = it.cap; ci.disabled = busy || it.st === 'ok'; ci.setAttribute('aria-label', 'وصف الصورة ' + (ix + 1)); ci.oninput = function () { it.cap = ci.value; };
        var stt = el('small', 'sc-pps', it.st === 'ok' ? '✓ أُرسلت' : it.st === 'up' ? 'جارٍ الرفع… ' + Math.round(it.pr * 100) + '%' : it.st === 'fail' ? '⚠ ' + it.err : sz(it.file.size));
        c.appendChild(im); c.appendChild(tools); c.appendChild(ci); c.appendChild(stt); grid.appendChild(c);
      });
      var left = items.filter(function (i) { return i.st !== 'ok'; }).length, fails = items.filter(function (i) { return i.st === 'fail'; }).length;
      go.disabled = busy || !left; add.disabled = busy || items.length >= max; no.disabled = busy; x.disabled = busy; go.textContent = busy ? 'جارٍ الإرسال…' : fails ? 'إعادة محاولة الفاشلة (' + fails + ')' : 'إرسال' + (left ? ' (' + left + ')' : ''); est();
      if (!items.length) closeP();
    }
    function captionOf(it, first) { return it.cap.trim() || (first && !gsent ? gen.value.trim() : ''); }
    async function sendAll() {
      busy = true; bar.hidden = false; info.textContent = ''; var total = items.filter(function (i) { return i.st !== 'ok'; }).length, done = 0; paint();
      var g = gen.value.trim(), firstPending = items.filter(function (i) { return i.st !== 'ok'; })[0];
      if (g && !gsent && firstPending && firstPending.cap.trim()) {       // الصورة الأولى لها وصف خاص: التعليق العام يُرسل كنص قبلها
        try { var rg = await api(`/api/social/chats/${tid}/messages`, { method: 'POST', body: { body: g, client_id: gid } }); landed(rg, tid); gsent = true; } catch (e) { info.textContent = 'تعذّر إرسال التعليق العام: ' + e.message; busy = false; bar.hidden = true; paint(); return; }
      }
      for (var k = 0; k < items.length; k++) {
        var it = items[k]; if (it.st === 'ok') continue; it.st = 'up'; it.pr = 0; it.err = ''; paint();
        try {
          var blob;
          if (mode() === 'orig') { blob = it.file; if (blob.size > cap) throw new Error('أكبر من الحد المسموح (' + sz(cap) + ') — اختر الضغط'); }
          else { blob = it.blob || await it.p; if (!blob) throw new Error(it.cerr || 'تعذّر تجهيز الصورة'); }
          var cp = captionOf(it, firstPending === it);
          var r = await upAtt(blob, 'image', 0, cp, it.id, function (f) { it.pr = f; var pe = grid.children[k] && grid.children[k].querySelector('.sc-pps'); if (pe) pe.textContent = 'جارٍ الرفع… ' + Math.round(f * 100) + '%'; bar.value = Math.round((done + f) * 100 / total); }, tid);
          if (firstPending === it && !it.cap.trim()) gsent = true; it.st = 'ok'; done++; bar.value = Math.round(done * 100 / total); landed(r, tid);
        } catch (e) { it.st = 'fail'; it.err = e.message || 'تعذّر الرفع'; }
        paint();
      }
      busy = false; var bad = items.filter(function (i) { return i.st === 'fail'; }).length;
      if (!bad) { if (ta && gen.value.trim() && ta.value.trim() === gen.value.trim()) { ta.value = ''; ta.dispatchEvent(new Event('input')); } toast('تم إرسال ' + total + (total === 1 ? ' صورة' : ' صور')); closeP(); }
      else { bar.hidden = true; info.textContent = 'فشلت ' + bad + ' من ' + total + '. يمكنك إعادة محاولة الفاشلة وحدها.'; paint(); }
    }
    add.onclick = function () { fi.click(); }; fi.onchange = function () { var l = fi.files; fi.value = ''; if (l && l.length) addFiles(l); };
    go.onclick = function () { if (!busy) sendAll(); }; no.onclick = closeP; ov.onclick = function (e) { if (e.target === ov) closeP(); };
    ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); closeP(); } });
    bx.querySelectorAll('input[name=pq]').forEach(function (r) { r.onchange = function () { info.textContent = r.value === 'orig' ? 'الجودة الأصلية: تُرسل الصور كما هي دون أي ضغط (قد تتجاوز الحد المسموح للصورة الواحدة).' : ''; }; });
    addFiles(files); (items.length ? go : x).focus();
  }

  /* ───── الفيديو والمستندات (v10.9.14): قائمة الإرفاق، شاشة تجهيز، رفع مجزّأ قابل للاستئناف، وبطاقات العرض */
  var DOC_BAD = /\.(exe|msi|bat|cmd|com|scr|apk|aab|jar|js|mjs|vbs|ps1|sh|html?|svg|php|dll|so|dmg|iso|lnk)$/i;
  function extOf(n) { var m = /\.([A-Za-z0-9]{1,8})$/.exec(n || ''); return m ? m[1].toLowerCase() : ''; }
  function attachMenu(pk, fi, ta) {
    var old = document.querySelector('.sc-am'); if (old) { old.remove(); return; }
    var m = el('div', 'sc-am'); m.setAttribute('role', 'menu');
    function item(label, cls, fn) { var b = el('button', 'sc-ami', label); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.dataset.t = cls; b.onclick = function () { m.remove(); fn(); }; m.appendChild(b); }
    function picker(accept, fn) { var i = document.createElement('input'); i.type = 'file'; i.accept = accept; i.hidden = true; i.onchange = function () { var f = i.files && i.files[0]; i.remove(); if (f) fn(f); }; document.body.appendChild(i); i.click(); }
    if (CFG.images) item('🖼 صورة', 'img', function () { fi.click(); });
    if (CFG.video) item('🎬 فيديو', 'vid', function () { picker('video/mp4,video/quicktime,video/webm', function (f) { prepFile(f, 'video', ta); }); });
    if (CFG.files) item('📄 مستند', 'doc', function () { picker((CFG.file_types || []).map(function (e) { return '.' + e; }).join(','), function (f) { prepFile(f, 'file', ta); }); });
    pk.parentNode.appendChild(m);
    setTimeout(function () { document.addEventListener('click', function h(e) { if (!m.contains(e.target)) { m.remove(); document.removeEventListener('click', h); } }); }, 0);
    var f1 = m.querySelector('button'); if (f1) f1.focus();
    m.addEventListener('keydown', function (e) { if (e.key === 'Escape') { m.remove(); pk.focus(); } });
  }
  function videoInfo(file) {                                          // المدة والغلاف من المتصفح نفسه (لا ضغط ولا تحويل)
    return new Promise(function (ok) {
      var u = URL.createObjectURL(file), v = document.createElement('video'), done = false;
      function fin(r) { if (done) return; done = true; clearTimeout(tm); URL.revokeObjectURL(u); v.removeAttribute('src'); ok(r); }
      var tm = setTimeout(function () { fin({ dur: 0, cover: null, url: null }); }, 6000);
      v.preload = 'metadata'; v.muted = true; v.playsInline = true;
      v.onerror = function () { fin({ dur: 0, cover: null, bad: true }); };
      v.onloadedmetadata = function () {
        var d = isFinite(v.duration) ? Math.round(v.duration) : 0; v.dataset.d = d;
        try { v.currentTime = Math.min(1, Math.max(0, (v.duration || 2) / 2)); } catch (e) { fin({ dur: d, cover: null }); }
      };
      v.onseeked = function () {
        var d = +v.dataset.d || 0;
        try {
          var k = Math.min(1, 480 / (v.videoWidth || 480)), cv = document.createElement('canvas'); cv.width = Math.max(1, Math.round(v.videoWidth * k)); cv.height = Math.max(1, Math.round(v.videoHeight * k));
          cv.getContext('2d').drawImage(v, 0, 0, cv.width, cv.height); cv.toBlob(function (b) { fin({ dur: d, cover: b && b.size <= 300 * 1024 ? b : null }); }, 'image/jpeg', 0.7);
        } catch (e) { fin({ dur: d, cover: null }); }
      };
      v.src = u;
    });
  }
  function putChunk(token, i, blob, onp, hold) {
    return new Promise(function (ok, no) {
      var x = new XMLHttpRequest(); hold.x = x; x.open('PUT', '/api/social/uploads/' + token + '/' + i); x.timeout = 120000;
      x.setRequestHeader('Authorization', 'Bearer ' + localStorage.getItem('tta_token')); x.setRequestHeader('Content-Type', 'application/octet-stream');
      x.upload.onprogress = function (e) { if (e.lengthComputable && onp) onp(e.loaded); };
      x.onload = function () { if (x.status >= 200 && x.status < 300) return ok(); var d = null; try { d = JSON.parse(x.responseText); } catch (e) {} var er = new Error(d && typeof d.detail === 'string' ? d.detail : 'خطأ من الخادم (' + x.status + ')'); er.status = x.status; no(er); };
      x.onerror = x.ontimeout = function () { var er = new Error('انقطع الاتصال'); er.status = 0; no(er); };
      x.onabort = function () { var er = new Error('أُوقف مؤقتاً'); er.aborted = true; no(er); };
      x.send(blob);
    });
  }
  function prepFile(file, kind, ta) {
    if (!TH || !file) return;
    var tid = TH.id, MB = 1048576, isV = kind === 'video', cap = (isV ? CFG.video_mb : CFG.file_mb) * MB, cid = uid(), chunk = CFG.chunk || MB;
    var ext = extOf(file.name), name = file.name, info = { dur: 0, cover: null }, token = null, got = {}, st = 'ready', hold = {}, paused = false, sentBytes = 0, thumbDone = false;
    var allowed = CFG.file_types || [];
    var bad = '';
    if (isV) { if (['mp4', 'mov', 'webm'].indexOf(ext) < 0) bad = 'صيغة الفيديو غير مدعومة (المسموح mp4 وmov وwebm)'; }
    else if (DOC_BAD.test(name) || allowed.indexOf(ext) < 0) bad = 'نوع الملف غير مسموح' + (ext ? ' (.' + ext + ')' : '') + ' — المسموح: ' + allowed.join('، ');
    if (!bad && file.size > cap) bad = 'الحجم ' + sz(file.size) + ' يتجاوز الحد المسموح (' + sz(cap) + ')';
    if (!bad && !file.size) bad = 'الملف فارغ';
    if (bad) { toast(bad, true); return; }
    var ov = el('div', 'sc-ov sc-prep'), bx = el('div', 'sc-pp sc-pf'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', isV ? 'تجهيز الفيديو للإرسال' : 'تجهيز المستند للإرسال');
    var hd = el('div', 'sc-pph'), ttl = el('b', '', isV ? 'تجهيز الفيديو' : 'تجهيز المستند'), x = icBtn('sc-hb', '✕', 'إلغاء وإغلاق', function () { cancel(); }); hd.appendChild(ttl); hd.appendChild(el('span', 'sc-ppc')); hd.appendChild(x);
    var card = el('div', 'sc-pfc'), cov = el('div', isV ? 'sc-pfv' : 'sc-pfe', isV ? '🎬' : esc((ext || 'FILE').toUpperCase())), meta = el('div', 'sc-pfm');
    meta.appendChild(el('b', 'sc-pfn', esc(name))); var sub = el('small', 'sc-pfs', sz(file.size)); meta.appendChild(sub); card.appendChild(cov); card.appendChild(meta);
    var cap2 = document.createElement('textarea'); cap2.rows = 2; cap2.maxLength = CFG.max_msg; cap2.className = 'sc-ppt'; cap2.placeholder = 'تعليق (اختياري)'; cap2.setAttribute('aria-label', 'تعليق'); cap2.value = ta ? ta.value.trim() : '';
    var q = null;
    if (isV) {
      q = el('fieldset', 'sc-ppq'); q.innerHTML = '<legend>الجودة</legend><label><input type="radio" name="vq" value="orig" checked> الأصلية (بلا تحويل)</label>'
        + '<label class="off"><input type="radio" name="vq" value="hd" disabled> عالية (720p)</label><label class="off"><input type="radio" name="vq" value="md" disabled> متوسطة (480p)</label><label class="off"><input type="radio" name="vq" value="lo" disabled> منخفضة (360p)</label>'
        + '<small class="sc-pfx">خيارات الضغط غير متاحة: ضغط الفيديو يحتاج ffmpeg على الخادم وغير مفعّل. يُرسل الفيديو بجودته الأصلية.</small>';
    }
    var msg = el('p', 'sc-ppi'), bar = document.createElement('progress'); bar.max = 100; bar.value = 0; bar.hidden = true; bar.setAttribute('aria-label', 'تقدم الرفع');
    var ft = el('div', 'sc-ppf'), go = el('button', 'btn pri', 'إرسال'), pz = el('button', 'btn', 'إيقاف مؤقت'), no = el('button', 'btn', 'إلغاء'); go.type = pz.type = no.type = 'button'; pz.hidden = true;
    ft.appendChild(go); ft.appendChild(pz); ft.appendChild(no); bx.appendChild(hd); bx.appendChild(card); bx.appendChild(cap2); if (q) bx.appendChild(q); bx.appendChild(msg); bx.appendChild(bar); bx.appendChild(ft); ov.appendChild(bx); (MD || document.body).appendChild(ov);
    if (isV) {
      go.disabled = true; msg.textContent = 'جارٍ قراءة الفيديو…';
      videoInfo(file).then(function (r) {
        info = r; go.disabled = false; msg.textContent = '';
        if (r.bad) { msg.textContent = '⚠ تعذّر قراءة الفيديو في هذا الجهاز؛ سيفحصه الخادم عند الرفع.'; }
        if (r.dur && r.dur > CFG.video_sec) { go.disabled = true; msg.textContent = 'مدة الفيديو ' + fmtT(r.dur) + ' تتجاوز الحد المسموح (' + fmtT(CFG.video_sec) + ')'; }
        if (r.dur) sub.textContent = fmtT(r.dur) + ' • ' + sz(file.size);
        if (r.cover) { var im = document.createElement('img'); im.alt = 'غلاف الفيديو'; im.src = URL.createObjectURL(r.cover); cov.textContent = ''; cov.appendChild(im); }
      });
    }
    function lock(b) { st = b ? 'up' : st; cap2.disabled = b; x.disabled = false; }
    function close() { ov.remove(); }
    async function cancel() {
      if (st === 'up' && !paused) { if (!(await confirmBox('إلغاء الرفع الجاري؟', true))) return; }
      paused = true; if (hold.x) hold.x.abort(); if (token) { try { await api('/api/social/uploads/' + token, { method: 'DELETE' }); } catch (e) {} } close();
    }
    function show(f) { bar.hidden = false; bar.value = Math.round(f * 100); msg.textContent = (paused ? 'متوقف مؤقتاً — ' : 'جارٍ الرفع… ') + Math.round(f * 100) + '%  (' + sz(Math.min(file.size, sentBytes)) + ' من ' + sz(file.size) + ')'; }
    function sizeOf(i) { return Math.min(chunk, file.size - i * chunk); }
    async function run() {
      st = 'up'; paused = false; go.hidden = true; pz.hidden = false; pz.textContent = 'إيقاف مؤقت'; lock(true); msg.textContent = 'جارٍ التحضير…'; bar.hidden = false;
      try {
        for (var round = 0; round < 3; round++) {
          var s = await api('/api/social/uploads', { method: 'POST', body: { chat_id: tid, kind: kind, name: name, size: file.size, chunk: chunk, dur: info.dur || 0, caption: cap2.value.trim(), client_id: cid } });
          if (s.done && s.message) { landed({ message: s.message }, tid); return finish(); }
          token = s.token; got = {}; (s.received || []).forEach(function (i) { got[i] = 1; });
          var total = s.total;
          for (var i = 0; i < total; i++) {
            if (got[i]) continue; if (paused) return pausedUi();
            sentBytes = Object.keys(got).reduce(function (a, k) { return a + sizeOf(+k); }, 0); show(sentBytes / file.size);
            var blob = file.slice(i * chunk, i * chunk + sizeOf(i)), tries = 0;
            while (true) {
              try { await putChunk(token, i, blob, function (l) { show((sentBytes + l) / file.size); }, hold); break; }
              catch (e) { if (e.aborted || paused) return pausedUi(); if (e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429) throw e; if (++tries >= 3) throw e; await new Promise(function (r) { setTimeout(r, 800 * tries); }); }
            }
            got[i] = 1;
          }
          sentBytes = file.size; show(1);
          if (isV && info.cover && !thumbDone) { try { var fd = new FormData(); fd.append('file', info.cover, 'cover.jpg'); await api('/api/social/uploads/' + token + '/thumb', { method: 'POST', form: fd, onProgress: function () {} }); thumbDone = true; } catch (e) { /* الغلاف اختياري */ } }
          msg.textContent = 'جارٍ الفحص والحفظ…'; pz.hidden = true;
          try { var r = await api('/api/social/uploads/' + token + '/finish', { method: 'POST' }); landed(r, tid); return finish(); }
          catch (e) { if (e.status === 409 && round < 2) { pz.hidden = false; continue; } throw e; }       // أجزاء ناقصة: نستكمل الناقص فقط
        }
      } catch (e) {
        st = 'fail'; lock(false); pz.hidden = true; go.hidden = false; go.disabled = false; go.textContent = e.status === 422 || e.status === 403 || e.status === 413 ? 'إعادة المحاولة' : 'استئناف الرفع';
        msg.textContent = '⚠ ' + (e.message || 'تعذّر الرفع') + (token && e.status !== 422 && e.status !== 403 ? ' — تم حفظ ما رُفع ويمكنك الاستئناف.' : '');
        if (e.status === 422 || e.status === 403 || e.status === 413) { token = null; cid = uid(); got = {}; thumbDone = false; }
      }
    }
    function pausedUi() { st = 'pause'; lock(false); pz.textContent = 'استئناف'; msg.textContent = 'متوقف مؤقتاً — ما رُفع محفوظ ويمكنك الاستئناف.'; }
    function finish() { if (ta && cap2.value.trim() && ta.value.trim() === cap2.value.trim()) { ta.value = ''; ta.dispatchEvent(new Event('input')); } toast(isV ? 'تم إرسال الفيديو' : 'تم إرسال المستند'); close(); }
    go.onclick = function () { if (st !== 'up') run(); };
    pz.onclick = function () { if (paused || st === 'pause') { run(); } else { paused = true; if (hold.x) hold.x.abort(); } };
    no.onclick = function () { cancel(); }; ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); cancel(); } });
    (go.disabled ? x : go).focus();
  }
  function docNode(a) {
    var b = el('button', 'sc-doc'); b.type = 'button'; var ex = (a.ext || 'file').toUpperCase().slice(0, 5), fn = a.fn || 'ملف';
    b.setAttribute('aria-label', 'تنزيل الملف ' + fn); b.innerHTML = '<span class="sc-dx">' + esc(ex) + '</span><span class="sc-dm"><b>' + esc(fn) + '</b><small>' + esc(ex) + ' • ' + sz(a.size || 0) + ' • اضغط للتنزيل</small></span>';
    b.onclick = function () {
      if (b.disabled) return; b.disabled = true; var sm = b.querySelector('small'), keep = sm.textContent; sm.textContent = 'جارٍ التنزيل…';
      mediaUrl(a.id).then(function (u) { var l = document.createElement('a'); l.href = u; l.download = fn; document.body.appendChild(l); l.click(); l.remove(); sm.textContent = keep; b.disabled = false; })
        .catch(function () { sm.textContent = 'تعذّر التنزيل — اضغط للمحاولة'; b.disabled = false; });
    };
    return b;
  }
  function vidNode(a) {
    var w = el('div', 'sc-vid'), b = el('button', 'sc-vp'); b.type = 'button'; b.setAttribute('aria-label', 'تشغيل الفيديو' + (a.dur ? ' (' + fmtT(a.dur) + ')' : ''));
    var im = document.createElement('img'); im.alt = 'غلاف الفيديو'; if (a.thumb) { mediaUrl(a.id, 'thumb=1').then(function (u) { im.src = u; }).catch(function () {}); } else im.hidden = true;
    b.appendChild(im); b.appendChild(el('span', 'sc-vpl', '▶')); b.appendChild(el('span', 'sc-vd', (a.dur ? fmtT(a.dur) + ' • ' : '') + sz(a.size || 0)));
    b.onclick = function () {
      if (b.disabled) return; b.disabled = true; var d = b.querySelector('.sc-vd'), keep = d.textContent; d.textContent = 'جارٍ التحميل…';
      mediaUrl(a.id).then(function (u) {
        var v = document.createElement('video'); v.controls = true; v.playsInline = true; v.preload = 'auto'; v.src = u; v.setAttribute('aria-label', 'مشغّل الفيديو'); w.replaceChild(v, b); v.play().catch(function () {});
      }).catch(function () { d.textContent = 'تعذّر التحميل — اضغط للمحاولة'; b.disabled = false; setTimeout(function () { d.textContent = keep; }, 3000); });
    };
    w.appendChild(b); return w;
  }

  /* ───── المرحلة 3: ردّ، تعديل، تفاعلات، بحث داخل المحادثة، قفز لرسالة، معلومات المحادثة والوسائط المشتركة، تثبيت/أرشفة */
  var RX = ['👍', '❤️', '😂', '😮', '😢', '🙏'];
  function quoteNode(r) {
    var q = el('button', 'sc-rq'); q.type = 'button'; q.setAttribute('aria-label', 'الانتقال إلى الرسالة الأصلية');
    var n = el('b', '', ''), t = el('span', '', ''); n.textContent = r.name || ''; t.textContent = r.deleted ? 'رسالة محذوفة' : (r.body || '📎 مرفق'); q.appendChild(n); q.appendChild(t);
    q.onclick = function () { jumpTo(r.id); }; return q;
  }
  function rxNode(m, b) {
    var w = el('div', 'sc-rcw');
    Object.keys(m.react || {}).forEach(function (e) {
      var c = el('button', 'sc-rc' + (m.my_react === e ? ' me' : ''), e + ' <i>' + m.react[e] + '</i>'); c.type = 'button'; c.setAttribute('aria-pressed', String(m.my_react === e)); c.setAttribute('aria-label', 'تفاعل ' + e + ' ' + m.react[e]);
      c.onclick = function () { rxSend(m, b, e); }; w.appendChild(c);
    }); return w;
  }
  function rxSend(m, b, e) {
    return api(`/api/social/messages/${m.id}/react`, { method: 'POST', body: { emoji: e } }).then(function (r) {
      m.react = r.react; m.my_react = r.my_react || ''; var old = b.querySelector('.sc-rcw'); if (old) old.remove();
      if (Object.keys(m.react).length) { var n = rxNode(m, b), f = b.querySelector('.sc-f'); b.insertBefore(n, f); }
    }).catch(function (er) { toast(er.message || 'تعذّر التفاعل', true); });
  }
  function rxPick(m, b) {
    var old = b.querySelector('.sc-rp'); if (old) { old.remove(); return; }
    var p = el('div', 'sc-rp'); p.setAttribute('role', 'menu');
    RX.forEach(function (e) { var x = el('button', 'sc-rpe', e); x.type = 'button'; x.setAttribute('aria-label', 'تفاعل ' + e); x.onclick = function () { p.remove(); rxSend(m, b, e); }; p.appendChild(x); });
    b.insertBefore(p, b.querySelector('.sc-f')); p.firstChild.focus();
  }
  function bar(txt, who, onx) {
    var r = TH.ui.rpb; r.innerHTML = ''; var t = el('div', 'sc-rpt'); var b = el('b', '', ''); b.textContent = who; var s = el('span', '', ''); s.textContent = txt; t.appendChild(b); t.appendChild(s);
    r.appendChild(t); r.appendChild(icBtn('sc-hb', '✕', 'إلغاء', onx)); r.hidden = false;
  }
  function clearBar() { if (!TH) return; TH.reply = null; if (TH.edit) { TH.edit = null; TH.ui.ta.value = ''; TH.ui.comp.classList.remove('has'); } TH.ui.rpb.hidden = true; TH.ui.rpb.innerHTML = ''; }
  function setReply(m) {
    if (TH.edit) clearBar(); TH.reply = { id: m.id, name: m.mine ? 'أنت' : m.name, body: (m.body || '').slice(0, 120) || '📎 مرفق' };
    bar(TH.reply.body, 'الردّ على ' + TH.reply.name, function () { clearBar(); }); TH.ui.ta.focus();
  }
  function setEdit(m, node) {
    TH.reply = null; TH.edit = { id: m.id, node: node, m: m }; bar(m.body, 'تعديل الرسالة', function () { clearBar(); });
    TH.ui.ta.value = m.body; TH.ui.ta.dispatchEvent(new Event('input')); TH.ui.ta.focus();
  }
  function doEdit(t) {
    var ed = TH.edit; if (!ed) return; if (t === ed.m.body) { clearBar(); return; }
    return api(`/api/social/messages/${ed.id}`, { method: 'PUT', body: { body: t } }).then(function (r) {
      var nb = bubble(r.message); ed.node.replaceWith(nb); TH.edit = null; TH.ui.rpb.hidden = true; TH.ui.rpb.innerHTML = ''; toast('تم تعديل الرسالة');
    }).catch(function (e) { TH.ui.ta.value = t; TH.ui.comp.classList.add('has'); toast(e.message || 'تعذّر التعديل', true); });
  }
  function flash(n) { n.scrollIntoView({ block: 'center' }); n.classList.add('hl'); setTimeout(function () { n.classList.remove('hl'); }, 1800); }
  function jumpTo(id) {
    if (!TH) return Promise.resolve(); var n = TH.ui.list.querySelector('[data-id="' + id + '"]'); if (n) { flash(n); return Promise.resolve(); }
    var tid = TH.id;
    return api(`/api/social/chats/${tid}/around/${id}`).then(function (r) {
      if (!TH || TH.id !== tid) return; TH.ui.list.innerHTML = ''; TH.first = 0; TH.last = 0; TH.shown = true; paintAll(r.items, false); TH.ui.more.hidden = !r.more;
      var x = TH.ui.list.querySelector('[data-id="' + id + '"]'); if (x) flash(x);
    }).catch(function (e) { toast(e.message || 'تعذّر الانتقال للرسالة', true); });
  }
  function toggleSearch() {
    var u = TH.ui, ex = u.top.parentNode.querySelector('.sc-sbar'); if (ex) { ex.remove(); return; }
    var w = el('div', 'sc-sbar'), i = document.createElement('input'); i.type = 'search'; i.placeholder = 'ابحث في هذه المحادثة'; i.setAttribute('aria-label', 'بحث في المحادثة'); i.autocomplete = 'off'; i.maxLength = 60;
    var res = el('div', 'sc-sres'); res.setAttribute('role', 'listbox'); w.appendChild(i); w.appendChild(res); u.top.insertAdjacentElement('afterend', w); i.focus(); var tm = null, tid = TH.id, seq = 0;
    i.oninput = function () {
      clearTimeout(tm); var q = i.value.trim(); res.innerHTML = ''; if (q.length < 2) return; var my = ++seq;
      tm = setTimeout(function () {
        api(`/api/social/chats/${tid}/search?q=` + encodeURIComponent(q)).then(function (r) {
          if (my !== seq || !TH || TH.id !== tid) return; res.innerHTML = '';
          if (!r.items.length) { res.appendChild(el('p', 'sc-empty', 'لا نتائج')); return; }
          r.items.forEach(function (x) { var b = el('button', 'sc-sr'); b.type = 'button'; b.setAttribute('role', 'option'); var h = el('b', '', ''); h.textContent = x.mine ? 'أنت' : x.name; var t = el('span', '', ''); t.textContent = x.body; var d = el('small', '', esc(ago(x.at))); b.appendChild(h); b.appendChild(t); b.appendChild(d); b.onclick = function () { w.remove(); jumpTo(x.id); }; res.appendChild(b); });
        }).catch(function (e) { res.innerHTML = ''; res.appendChild(el('p', 'sc-empty', esc(e.message || 'تعذّر البحث'))); });
      }, 350);
    };
    w.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); w.remove(); } });
  }
  function chatInfo() {
    if (!TH) return; var tid = TH.id, kind = TH.kind;
    var ov = el('div', 'sc-ov sc-prep'), bx = el('div', 'sc-pp sc-inf'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', 'معلومات المحادثة');
    var hd = el('div', 'sc-pph'), t = el('b', '', 'معلومات المحادثة'); hd.appendChild(t); hd.appendChild(el('span', 'sc-ppc')); hd.appendChild(icBtn('sc-hb', '✕', 'إغلاق', function () { ov.remove(); }));
    var top = el('div', 'sc-if1'), body = el('div', 'sc-ifb'); bx.appendChild(hd); bx.appendChild(top); bx.appendChild(body); ov.appendChild(bx); (MD || document.body).appendChild(ov);
    ov.onclick = function (e) { if (e.target === ov) ov.remove(); }; ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); ov.remove(); } });
    top.appendChild(el('p', 'sc-empty', 'جارٍ التحميل…'));
    api(`/api/social/chats/${tid}/info`).then(function (d) {
      top.innerHTML = ''; var nm = TH.opts.title || d.title || '';
      top.appendChild(av(d.peer || TH.opts.peer || { name: nm })); var h = el('b', 'sc-ifn', ''); h.textContent = d.peer ? d.peer.name : nm; top.appendChild(h);
      if (d.peer && d.peer.username) { var un = el('small', '', ''); un.textContent = '@' + d.peer.username; top.appendChild(un); }
      var bio = d.peer ? d.peer.bio : d.descr; if (bio) { var bp = el('p', 'sc-bio', ''); bp.textContent = bio; top.appendChild(bp); }
      if (d.kind === 'group') { top.appendChild(el('small', '', 'الأعضاء: ' + d.members_total)); }
      var canPref = !(STAFFM && d.kind !== 'group') && d.kind !== 'teacher';
      if (canPref) {
        var pr = el('div', 'sc-ifp'), pin = btn(d.pinned ? 'إلغاء التثبيت' : '📌 تثبيت المحادثة', '', function () { return pref({ pinned: d.pinned ? 0 : 1 }).then(function (r) { d.pinned = r.pinned; d.archived = r.archived; pin.textContent = r.pinned ? 'إلغاء التثبيت' : '📌 تثبيت المحادثة'; ar.textContent = r.archived ? 'إلغاء الأرشفة' : '🗄 أرشفة'; toast(r.pinned ? 'تم التثبيت' : 'أُلغي التثبيت'); }); }),
          ar = btn(d.archived ? 'إلغاء الأرشفة' : '🗄 أرشفة', '', function () { return pref({ archived: d.archived ? 0 : 1 }).then(function (r) { d.pinned = r.pinned; d.archived = r.archived; pin.textContent = r.pinned ? 'إلغاء التثبيت' : '📌 تثبيت المحادثة'; ar.textContent = r.archived ? 'إلغاء الأرشفة' : '🗄 أرشفة'; toast(r.archived ? 'أُرشفت المحادثة' : 'أُلغيت الأرشفة'); }); });
        pr.appendChild(pin); pr.appendChild(ar); body.appendChild(pr);
        var bgw = el('fieldset', 'sc-ifg'); bgw.innerHTML = '<legend>خلفية المحادثة (لك وحدك)</legend>';
        [''].concat(d.bgs).forEach(function (k) {
          var x = el('button', 'sc-sw' + ((d.my_bg || '') === k ? ' on' : ''), k ? '' : '↺'); x.type = 'button'; x.dataset.k = k; x.setAttribute('aria-label', k ? 'خلفية ' + k : 'الخلفية الافتراضية'); x.setAttribute('aria-pressed', String((d.my_bg || '') === k));
          if (k) { x.className += ' sc-sw-' + k; }
          x.onclick = function () { pref({ bg: k }).then(function (r) { d.my_bg = r.bg; [].forEach.call(bgw.querySelectorAll('.sc-sw'), function (z) { var on = z.dataset.k === r.bg; z.classList.toggle('on', on); z.setAttribute('aria-pressed', String(on)); }); var l = TH.ui.list; if (r.bg) l.setAttribute('data-bg', r.bg); else if (TH.groupBg) l.setAttribute('data-bg', TH.groupBg); else l.removeAttribute('data-bg'); }); };
          bgw.appendChild(x);
        });
        body.appendChild(bgw);
      }
      if (d.kind === 'group' && d.members && d.members.length) {
        var ml = el('div', 'sc-ifm'); d.members.forEach(function (m) { var r = el('div', 'sc-ifr'); r.appendChild(av(m)); var n = el('span', '', ''); n.textContent = m.name + (m.role === 'owner' ? ' (المنشئ)' : m.role === 'mod' ? ' (مشرف)' : ''); r.appendChild(n); ml.appendChild(r); }); body.appendChild(ml);
      }
      var tabs = el('div', 'sc-ift'); tabs.setAttribute('role', 'tablist'); var list = el('div', 'sc-ifl'); var TT = [['media', 'الوسائط'], ['files', 'الملفات'], ['links', 'الروابط'], ['audio', 'الصوتيات']], cur = '';
      TT.forEach(function (k) {
        var b = el('button', 'sc-itb', esc(k[1]) + ' <i>' + (d.counts[k[0]] || 0) + '</i>'); b.type = 'button'; b.setAttribute('role', 'tab'); b.dataset.k = k[0]; b.setAttribute('aria-selected', 'false');
        b.onclick = function () { cur = k[0]; [].forEach.call(tabs.children, function (z) { z.setAttribute('aria-selected', String(z === b)); }); loadTab(k[0], 0, true); }; tabs.appendChild(b);
      });
      body.appendChild(tabs); body.appendChild(list);
      function go(id) { ov.remove(); jumpTo(id); }
      function loadTab(tab, before, fresh) {
        if (fresh) list.innerHTML = ''; var mo = list.querySelector('.sc-more'); if (mo) mo.remove();
        return api(`/api/social/chats/${tid}/shared?tab=${tab}` + (before ? '&before=' + before : '')).then(function (r) {
          if (cur !== tab) return; if (!r.items.length && !before) { list.appendChild(el('p', 'sc-empty', 'لا شيء هنا بعد')); return; }
          if (tab === 'media' && !list.querySelector('.sc-ig')) list.appendChild(el('div', 'sc-ig'));
          r.items.forEach(function (x) {
            if (tab === 'media') {
              var c = el('button', 'sc-it'); c.type = 'button'; c.setAttribute('aria-label', x.att.kind === 'video' ? 'فيديو' : 'صورة'); var im = document.createElement('img'); im.alt = ''; im.loading = 'lazy'; c.appendChild(im);
              if (x.att.kind === 'image') mediaUrl(x.att.id).then(function (u) { im.src = u; }).catch(function () {}); else { c.appendChild(el('span', 'sc-vpl', '▶')); if (x.att.thumb) mediaUrl(x.att.id, 'thumb=1').then(function (u) { im.src = u; }).catch(function () {}); }
              c.onclick = function () { go(x.id); }; list.querySelector('.sc-ig').appendChild(c);
            } else if (tab === 'links') {
              x.links.forEach(function (u) { var ok = /^https?:\/\//i.test(u), a = el(ok ? 'a' : 'span', 'sc-il'); a.textContent = u; if (ok) { a.href = u; a.target = '_blank'; a.rel = 'noopener noreferrer nofollow'; } list.appendChild(a); });
            } else if (tab === 'files') { list.appendChild(docNode(Object.assign({}, x.att))); }
            else { list.appendChild(attNode(x.att)); }
          });
          if (r.more && r.items.length) list.appendChild(btn('عرض المزيد', 'sc-more', function () { return loadTab(tab, r.items[r.items.length - 1].id, false); }));
        }).catch(function (e) { list.appendChild(el('p', 'sc-empty', esc(e.message || 'تعذّر التحميل'))); });
      }
      if (d.counts.media) tabs.children[0].click(); else { var f = TT.findIndex(function (k) { return d.counts[k[0]]; }); if (f >= 0) tabs.children[f].click(); else list.appendChild(el('p', 'sc-empty', 'لا وسائط أو ملفات أو روابط مشتركة بعد')); }
    }).catch(function (e) { top.innerHTML = ''; top.appendChild(el('p', 'sc-empty', esc(e.message || 'تعذّر التحميل'))); });
    function pref(b) { return api(`/api/social/chats/${tid}/pref`, { method: 'POST', body: b }).then(function (r) { if (CH) CH.sig = ''; fetchChats().catch(function () {}); return r; }).catch(function (e) { toast(e.message || 'تعذّر الحفظ', true); throw e; }); }
  }
  function rowMenu(c) {
    var ov = el('div', 'sc-ov sc-perm'), bx = el('div', 'sc-pp sc-rm'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', 'خيارات المحادثة');
    var h = el('b', '', ''); h.textContent = c.title || 'محادثة'; bx.appendChild(h);
    function it(label, body, msg) { var b = el('button', 'btn', label); b.type = 'button'; b.onclick = function () { b.disabled = true; api(`/api/social/chats/${c.id}/pref`, { method: 'POST', body: body }).then(function () { ov.remove(); toast(msg); CH.sig = ''; return fetchChats().then(function () { hubGo(); }); }).catch(function (e) { b.disabled = false; toast(e.message || 'تعذّر الحفظ', true); }); }; bx.appendChild(b); }
    if (!c.archived) it(c.pinned ? 'إلغاء التثبيت' : '📌 تثبيت', { pinned: c.pinned ? 0 : 1 }, c.pinned ? 'أُلغي التثبيت' : 'تم التثبيت');
    it(c.archived ? 'إلغاء الأرشفة' : '🗄 أرشفة', { archived: c.archived ? 0 : 1 }, c.archived ? 'أُلغيت الأرشفة' : 'أُرشفت المحادثة');
    var x = el('button', 'btn', 'إغلاق'); x.type = 'button'; x.onclick = function () { ov.remove(); }; bx.appendChild(x); ov.appendChild(bx); (MD || document.body).appendChild(ov); ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
    ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); ov.remove(); } }); bx.querySelector('button').focus();
  }

  /* ───── المرحلة 4أ: دعوات المجموعات، صلاحيات، كتم بمدة، إعدادات الإشعارات، بحث شامل */
  function modal2(label, cls) {
    var ov = el('div', 'sc-ov sc-perm'), bx = el('div', 'sc-pp ' + (cls || 'sc-rm')); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', label);
    var h = el('b', '', ''); h.textContent = label; bx.appendChild(h); ov.appendChild(bx); (MD || document.body).appendChild(ov);
    ov.onclick = function (e) { if (e.target === ov) ov.remove(); }; ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); ov.remove(); } });
    return { ov: ov, bx: bx, close: function () { ov.remove(); } };
  }
  function closeBtn(d) { var x = el('button', 'btn', 'إغلاق'); x.type = 'button'; x.onclick = d.close; d.bx.appendChild(x); return x; }
  function inviteLanding(token) {
    if (!CFG || !CFG.enabled) return;
    api('/api/social/invites/' + encodeURIComponent(token)).then(function (v) {
      var d = modal2('دعوة للانضمام إلى مجموعة'); var t = el('p', 'sc-ifn', ''); t.textContent = v.title; d.bx.appendChild(t);
      if (v.descr) { var ds = el('p', 'sc-bio', ''); ds.textContent = v.descr; d.bx.appendChild(ds); }
      d.bx.appendChild(el('small', '', 'عدد الأعضاء: ' + v.members));
      if (v.state === 'member') { var o = el('button', 'btn pri', 'أنت عضو — فتح المجموعة'); o.type = 'button'; o.onclick = function () { d.close(); openChat(v.chat_id); }; d.bx.appendChild(o); }
      else if (v.state === 'full') d.bx.appendChild(el('p', 'note warn', 'المجموعة مكتملة العدد'));
      else { var j = el('button', 'btn pri', 'انضمام إلى المجموعة'); j.type = 'button'; j.onclick = function () { j.disabled = true; api('/api/social/invites/' + encodeURIComponent(token) + '/join', { method: 'POST' }).then(function (r) { d.close(); toast('تم الانضمام إلى المجموعة'); if (!MD) open('chats', String(r.chat_id)); else openChat(r.chat_id); }).catch(function (e) { j.disabled = false; toast(e.message || 'تعذّر الانضمام', true); }); }; d.bx.appendChild(j); }
      closeBtn(d);
      if (!MD) { /* يُفتح التواصل خلف النافذة عند الانضمام فقط */ }
    }).catch(function (e) { toast(e.message || 'الرابط غير صالح أو منتهٍ', true); });
  }
  function copyText(t) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(t).then(function () { toast('تم نسخ الرابط'); }).catch(function () { window.prompt('انسخ الرابط:', t); });
    window.prompt('انسخ الرابط:', t); return Promise.resolve();
  }
  function invitesDlg(g, mgr) {
    var d = modal2('روابط دعوة: ' + g.title, 'sc-pp sc-inv'), box = el('div', 'sc-ivl'), gid = g.id;
    var f = el('div', 'sc-ivf'); f.innerHTML = '<label>المدة <select class="iv-h"><option value="24">يوم</option><option value="168" selected>أسبوع</option><option value="720">30 يوماً</option><option value="0">بلا انتهاء</option></select></label><label>أقصى عدد استخدامات (0 = بلا حد) <input class="iv-n" type="number" min="0" max="500" value="0"></label>';
    var mk = el('button', 'btn pri', 'إنشاء رابط جديد'); mk.type = 'button'; f.appendChild(mk); d.bx.appendChild(f); d.bx.appendChild(box); closeBtn(d);
    function row(i) {
      var r = el('div', 'sc-ivr'), u = location.origin + i.path, t = el('small', 'sc-ivu', ''); t.textContent = u; t.dir = 'ltr';
      var meta = el('small', '', (i.live ? '' : 'منتهٍ • ') + 'الاستخدامات: ' + i.uses + (i.max_uses ? '/' + i.max_uses : '') + (i.expires ? ' • ينتهي ' + wtime(i.expires) : ' • بلا انتهاء'));
      var cp = el('button', 'btn sm', 'نسخ'); cp.type = 'button'; cp.onclick = function () { copyText(u); };
      var rv = el('button', 'btn sm', 'إبطال'); rv.type = 'button'; rv.onclick = function () { rv.disabled = true; api('/api/social/groups/' + gid + '/invites/' + i.id, { method: 'DELETE' }).then(function () { r.remove(); toast('أُبطل الرابط'); }).catch(function (e) { rv.disabled = false; toast(e.message || 'تعذّر الإبطال', true); }); };
      r.appendChild(t); r.appendChild(meta); r.appendChild(cp); r.appendChild(rv); return r;
    }
    function list() { if (!mgr) return; api('/api/social/groups/' + gid + '/invites').then(function (r) { box.innerHTML = ''; if (!r.items.length) box.appendChild(el('p', 'sc-empty', 'لا روابط فعّالة')); r.items.forEach(function (i) { box.appendChild(row(i)); }); }).catch(function () {}); }
    mk.onclick = function () { mk.disabled = true; api('/api/social/groups/' + gid + '/invites', { method: 'POST', body: { hours: +f.querySelector('.iv-h').value, max_uses: +f.querySelector('.iv-n').value || 0 } }).then(function (r) { mk.disabled = false; var e = box.querySelector('.sc-empty'); if (e) e.remove(); box.insertBefore(row(r.invite), box.firstChild); toast('تم إنشاء الرابط'); }).catch(function (e) { mk.disabled = false; toast(e.message || 'تعذّر الإنشاء', true); }); };
    list();
  }
  function permsDlg(g) {
    var d = modal2('صلاحيات المجموعة', 'sc-pp sc-inv'), f = el('div', 'sc-ivf');
    f.innerHTML = '<label>إرسال الصور والفيديو والملفات <select class="pm-m"><option value="all">كل الأعضاء</option><option value="mods">المشرفون فقط</option></select></label><label>إرسال الرسائل الصوتية <select class="pm-v"><option value="all">كل الأعضاء</option><option value="mods">المشرفون فقط</option></select></label><label>إنشاء روابط الدعوة <select class="pm-i"><option value="mods">المشرفون فقط</option><option value="all">كل الأعضاء</option></select></label><small>المشرفون والمعيد غير مقيّدين دائماً. هذه الخيارات تقييدية؛ الكتابة النصية تُضبط من «إعدادات» المجموعة.</small>';
    var sv = el('button', 'btn pri', 'حفظ'); sv.type = 'button'; d.bx.appendChild(f); d.bx.appendChild(sv); closeBtn(d); sv.disabled = true;
    api('/api/social/groups/' + g.id + '/perms').then(function (p) { f.querySelector('.pm-m').value = p.media; f.querySelector('.pm-v').value = p.voice; f.querySelector('.pm-i').value = p.invite; sv.disabled = false; }).catch(function (e) { toast(e.message || 'تعذّر التحميل', true); });
    sv.onclick = function () { sv.disabled = true; api('/api/social/groups/' + g.id + '/perms', { method: 'PUT', body: { media: f.querySelector('.pm-m').value, voice: f.querySelector('.pm-v').value, invite: f.querySelector('.pm-i').value } }).then(function () { toast('تم حفظ الصلاحيات'); d.close(); }).catch(function (e) { sv.disabled = false; toast(e.message || 'تعذّر الحفظ', true); }); };
  }
  function muteDlg(mb) {
    var d = modal2('كتم الإشعارات'), tid = TH.id;
    [['1 ساعة', 1], ['8 ساعات', 8], ['يوم', 24], ['أسبوع', 168], ['دائماً', 0]].forEach(function (o) { var b = el('button', 'btn', o[0]); b.type = 'button'; b.onclick = function () { setMute(o[1], b); }; d.bx.appendChild(b); });
    if (TH.muted) { var u = el('button', 'btn pri', 'إلغاء الكتم'); u.type = 'button'; u.onclick = function () { setMute(-1, u); }; d.bx.appendChild(u); }
    closeBtn(d); d.bx.querySelector('button').focus();
    function setMute(h, b) { b.disabled = true; api(`/api/social/chats/${tid}/mute_for`, { method: 'POST', body: { hours: h } }).then(function (r) { if (TH && TH.id === tid) { TH.muted = r.muted; mb.textContent = r.muted ? 'إلغاء الكتم' : 'كتم'; } toast(r.muted ? (r.until ? 'تم الكتم حتى ' + wtime(r.until) : 'تم الكتم') : 'أُلغي الكتم'); d.close(); }).catch(function (e) { b.disabled = false; toast(e.message || 'تعذّر الكتم', true); }); }
  }
  function notifDlg() {
    var d = modal2('إعدادات إشعارات التواصل', 'sc-pp sc-inv'), f = el('div', 'sc-ivf'); var K = [['dm', 'رسائل المحادثات الخاصة'], ['group', 'المجموعات (الإضافة والقبول)'], ['teacher', 'محادثة المعيد'], ['req', 'طلبات الصداقة']];
    K.forEach(function (k) { var l = el('label', 'sc-nl2'), c = document.createElement('input'); c.type = 'checkbox'; c.dataset.k = k[0]; c.checked = true; c.disabled = true; l.appendChild(c); l.appendChild(document.createTextNode(' ' + k[1])); f.appendChild(l); });
    f.appendChild(el('small', '', 'لإيقاف إشعار محادثة واحدة استعمل «كتم» من داخلها. الإيقاف هنا يشمل الإشعارات داخل المنصة وعلى الجوال.'));
    var sv = el('button', 'btn pri', 'حفظ'); sv.type = 'button'; sv.disabled = true; d.bx.appendChild(f); d.bx.appendChild(sv); closeBtn(d);
    api('/api/social/notif-prefs').then(function (p) { K.forEach(function (k) { var c = f.querySelector('[data-k=' + k[0] + ']'); c.checked = !!p[k[0]]; c.disabled = false; }); sv.disabled = false; }).catch(function (e) { toast(e.message || 'تعذّر التحميل', true); });
    sv.onclick = function () { var b = {}; K.forEach(function (k) { b[k[0]] = f.querySelector('[data-k=' + k[0] + ']').checked ? 1 : 0; }); sv.disabled = true; api('/api/social/notif-prefs', { method: 'PUT', body: b }).then(function () { toast('تم الحفظ'); d.close(); }).catch(function (e) { sv.disabled = false; toast(e.message || 'تعذّر الحفظ', true); }); };
  }
  var GS_T = null;
  function gsDebounce() {
    clearTimeout(GS_T); var q = HUB.q || ''; if (q.length < 2 || HUB.f === 'mention' || HUB.f === 'saved') { HUB.gres = null; return; }
    GS_T = setTimeout(function () {
      api('/api/social/gsearch?q=' + encodeURIComponent(q)).then(function (r) { if ((HUB.q || '') !== q || !MD || TH) return; HUB.gres = { q: q, items: r.items }; hubPaint(CH.items || [], HUB.x); }).catch(function () {});
    }, 400);
  }
  function gsRow(x) {
    var row = el('button', 'pf-row sc-row sc-hit'); row.type = 'button'; var c = (CH.items || []).filter(function (z) { return z.id === x.chat_id; })[0];
    row.appendChild(c && c.peer ? av(c.peer) : av({ name: x.title }));
    var rt = el('div', 'pf-rt'), r1 = el('div', 'sc-r1'), r2 = el('div', 'sc-r2'), b = el('b', '', ''); b.textContent = x.title; r1.appendChild(b); r1.appendChild(el('time', 'sc-tm', esc(wtime(x.at))));
    var pv = el('span', 'sc-pv', ''); pv.textContent = x.who + ': ' + x.body; r2.appendChild(pv); rt.appendChild(r1); rt.appendChild(r2); row.appendChild(rt);
    row.onclick = function () { openChat(x.chat_id, c && c.kind !== 'group' ? { title: c.title, peer: c.peer, jump: x.id } : { jump: x.id }); }; return row;
  }

  /* ───── المرحلة 4ب: القنوات والقصص */
  function channelDlg() {
    var d = modal2('إنشاء قناة بث', 'sc-pp sc-inv'), f = el('div', 'sc-ivf');
    f.innerHTML = '<label>اسم القناة<input class="ch-n" maxlength="40"></label><label>الوصف<textarea class="ch-d" rows="2" maxlength="300"></textarea></label><label>الجمهور<select class="ch-g"><option value="x">الجميع</option><option value="f">البنات فقط</option><option value="m">الشباب فقط</option></select></label><label>الانضمام<select class="ch-p"><option value="public">مفتوح</option><option value="invite">بطلب موافقة</option></select></label><small>النشر لك وللمشرفين فقط؛ المشتركون يقرؤون ويتفاعلون ولا يرون قائمة بعضهم.</small>';
    var sv = el('button', 'btn pri', 'إنشاء'); sv.type = 'button'; d.bx.appendChild(f); d.bx.appendChild(sv); closeBtn(d);
    sv.onclick = function () { sv.disabled = true; api('/api/social/channels', { method: 'POST', body: { name: f.querySelector('.ch-n').value.trim(), descr: f.querySelector('.ch-d').value.trim(), gender: f.querySelector('.ch-g').value, privacy: f.querySelector('.ch-p').value } }).then(function (r) { d.close(); toast('تم إنشاء القناة'); openChat(r.id); }).catch(function (e) { sv.disabled = false; toast(e.message || 'تعذّر الإنشاء', true); }); };
  }
  var ST = { items: [], hours: 24 }, SIMG = {};
  function storiesLoad() {
    if (!CFG.stories) return Promise.resolve();
    return api('/api/social/stories').then(function (r) { ST.items = r.items; ST.hours = r.hours; stPaint(); }).catch(function () {});
  }
  function stPaint() {
    var sb = BODY && BODY.querySelector('.sc-stb'); if (!sb) return; sb.innerHTML = ''; sb.setAttribute('role', 'list'); sb.setAttribute('aria-label', 'القصص');
    ST.items.forEach(function (g, gi) {
      var w = el('div', 'sc-sto'); w.setAttribute('role', 'listitem');
      var b = el('button', 'sc-sti' + (g.unseen ? ' un' : '') + (g.mine && !g.items.length ? ' empty' : '')); b.type = 'button';
      var nm = g.mine ? 'قصتي' : g.user.name; b.setAttribute('aria-label', g.mine && !g.items.length ? 'إضافة قصة' : 'قصة ' + nm + (g.unseen ? ' (جديدة)' : ''));
      var ring = el('span', 'sc-str'); ring.appendChild(av(g.user)); b.appendChild(ring); var l = el('small', '', ''); l.textContent = nm; b.appendChild(l);
      b.onclick = function () { if (g.mine && !g.items.length) stAdd(); else stView(gi); }; w.appendChild(b);
      if (g.mine && g.items.length) { var a = el('button', 'sc-stadd', '+'); a.type = 'button'; a.setAttribute('aria-label', 'إضافة قصة'); a.onclick = stAdd; w.appendChild(a); }
      sb.appendChild(w);
    });
  }
  function stAdd() {
    var d = modal2('قصة جديدة', 'sc-pp sc-inv'), mode = 'text', bg = 'p1', file = null;
    var tabs = el('div', 'sc-ift'); var tt = el('button', 'sc-itb', 'نص'), ti = el('button', 'sc-itb', 'صورة'); tt.type = ti.type = 'button'; tabs.appendChild(tt); tabs.appendChild(ti);
    var pn = el('div', 'sc-ivf'), pv = el('div', 'sc-stp sc-sbg-p1'), ta = document.createElement('textarea'); ta.maxLength = 400; ta.rows = 3; ta.placeholder = 'اكتب قصتك…'; ta.setAttribute('aria-label', 'نص القصة');
    var sw = el('div', 'sc-ifg'); ['p1', 'p2', 'p3', 'p4', 'p5', 'p6'].forEach(function (k) { var x = el('button', 'sc-sw sc-sbg-' + k + (k === bg ? ' on' : '')); x.type = 'button'; x.dataset.k = k; x.setAttribute('aria-label', 'لون ' + k); x.setAttribute('aria-pressed', String(k === bg)); x.onclick = function () { bg = k; [].forEach.call(sw.children, function (z) { z.classList.toggle('on', z === x); z.setAttribute('aria-pressed', String(z === x)); }); pv.className = 'sc-stp sc-sbg-' + k; }; sw.appendChild(x); });
    var fi = document.createElement('input'); fi.type = 'file'; fi.accept = 'image/jpeg,image/png,image/webp'; fi.setAttribute('aria-label', 'اختيار صورة'); var im = document.createElement('img'); im.alt = 'معاينة'; im.hidden = true; im.className = 'sc-stim';
    var cp = document.createElement('input'); cp.maxLength = 200; cp.placeholder = 'تعليق (اختياري)'; cp.setAttribute('aria-label', 'تعليق');
    var note = el('small', '', 'تختفي القصة بعد ' + ST.hours + ' ساعة. يراها أصدقاؤك فقط' + (STAFFM ? ' وطلابك' : '') + '.');
    var sv = el('button', 'btn pri', 'نشر'); sv.type = 'button';
    function setMode(m) { mode = m; tt.setAttribute('aria-selected', String(m === 'text')); ti.setAttribute('aria-selected', String(m === 'image')); pv.hidden = sw.hidden = ta.hidden = m !== 'text'; fi.hidden = cp.hidden = m !== 'image'; im.hidden = m !== 'image' || !file; }
    tt.onclick = function () { setMode('text'); }; ti.onclick = function () { setMode('image'); };
    fi.onchange = function () { file = fi.files && fi.files[0]; if (file) { if (im.src) URL.revokeObjectURL(im.src); im.src = URL.createObjectURL(file); im.hidden = false; } };
    pv.appendChild(ta); pn.appendChild(pv); pn.appendChild(sw); pn.appendChild(fi); pn.appendChild(im); pn.appendChild(cp); pn.appendChild(note); d.bx.appendChild(tabs); d.bx.appendChild(pn); d.bx.appendChild(sv); closeBtn(d); setMode('text');
    sv.onclick = function () {
      var p;
      if (mode === 'text') { if (!ta.value.trim()) { toast('اكتب نص القصة', true); return; } p = api('/api/social/stories/text', { method: 'POST', body: { body: ta.value.trim(), bg: bg } }); }
      else { if (!file) { toast('اختر صورة', true); return; } var fd = new FormData(); fd.append('file', file, file.name); p = api('/api/social/stories/image' + (cp.value.trim() ? '?caption=' + encodeURIComponent(cp.value.trim()) : ''), { method: 'POST', form: fd, onProgress: function () {} }); }
      sv.disabled = true; p.then(function () { if (im.src) URL.revokeObjectURL(im.src); d.close(); toast('تم نشر القصة'); storiesLoad(); }).catch(function (e) { sv.disabled = false; toast(e.message || 'تعذّر النشر', true); });
    };
  }
  function stImg(id) {
    if (SIMG[id]) return SIMG[id];
    return (SIMG[id] = fetch(`/api/social/stories/${id}/media`, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }).then(function (r) { if (!r.ok) throw new Error('media'); return r.blob(); }).then(function (b) { return URL.createObjectURL(b); }).catch(function (e) { delete SIMG[id]; throw e; }));
  }
  function stView(gi) {
    var g = ST.items[gi]; if (!g || !g.items.length) return; var idx = Math.max(0, g.items.findIndex(function (i) { return !i.viewed; })), tm = null, paused = false;
    var ov = el('div', 'sc-sv'); ov.setAttribute('role', 'dialog'); ov.setAttribute('aria-modal', 'true'); ov.setAttribute('aria-label', 'قصة ' + (g.mine ? 'قصتي' : g.user.name)); (MD || document.body).appendChild(ov); ov.tabIndex = -1;
    function done() { clearTimeout(tm); ov.remove(); storiesLoad(); }
    function go(n) { if (n < 0) n = 0; if (n >= g.items.length) { var nx = gi + 1; while (ST.items[nx] && !ST.items[nx].items.length) nx++; if (ST.items[nx] && !g.mine) { clearTimeout(tm); ov.remove(); stView(nx); } else done(); return; } idx = n; draw(); }
    function draw() {
      clearTimeout(tm); var it = g.items[idx]; ov.innerHTML = '';
      var pr = el('div', 'sc-spr'); g.items.forEach(function (_, k) { pr.appendChild(el('i', k < idx ? 'dn' : k === idx ? 'cur' : '')); }); ov.appendChild(pr);
      var hd = el('div', 'sc-svh'); hd.appendChild(av(g.user)); var nm = el('b', '', ''); nm.textContent = g.mine ? 'قصتي' : g.user.name; hd.appendChild(nm); hd.appendChild(el('small', '', esc(wtime(it.at))));
      hd.appendChild(el('span', 'sc-ppc'));
      var pz = icBtn('sc-hb', paused ? '▶' : '⏸', paused ? 'متابعة' : 'إيقاف مؤقت', function () { paused = !paused; if (paused) clearTimeout(tm); else arm(); pz.textContent = paused ? '▶' : '⏸'; pz.setAttribute('aria-label', paused ? 'متابعة' : 'إيقاف مؤقت'); }); hd.appendChild(pz);
      if (g.mine) {
        hd.appendChild(icBtn('sc-hb', '👁 ' + (it.views || 0), 'من شاهد قصتي (' + (it.views || 0) + ')', function () { paused = true; clearTimeout(tm); viewersDlg(it); }));
        hd.appendChild(icBtn('sc-hb', '🗑', 'حذف القصة', function () { return confirmBox('حذف هذه القصة؟', true).then(function (y) { if (!y) return; return api(`/api/social/stories/${it.id}`, { method: 'DELETE' }).then(function () { g.items.splice(idx, 1); toast('حُذفت القصة'); if (!g.items.length) done(); else go(Math.min(idx, g.items.length - 1)); }); }); }));
      } else hd.appendChild(icBtn('sc-hb', '⚑', 'إبلاغ عن القصة', function () { paused = true; clearTimeout(tm); return reportDlg('user', g.user.id); }));
      hd.appendChild(icBtn('sc-hb', '✕', 'إغلاق', done)); ov.appendChild(hd);
      var bd = el('div', 'sc-svb' + (it.kind === 'text' ? ' sc-sbg-' + (it.bg || 'p1') : ''));
      if (it.kind === 'text') { var tx = el('p', '', ''); tx.textContent = it.body; bd.appendChild(tx); }
      else { var im = document.createElement('img'); im.alt = it.body || 'صورة القصة'; bd.appendChild(im); stImg(it.id).then(function (u) { im.src = u; }).catch(function () { bd.appendChild(el('p', 'sc-empty', 'تعذّر تحميل الصورة')); }); if (it.body) { var c = el('p', 'sc-svc', ''); c.textContent = it.body; bd.appendChild(c); } }
      ov.appendChild(bd);
      var pv = el('button', 'sc-snav sc-sprev'); pv.type = 'button'; pv.setAttribute('aria-label', 'القصة السابقة'); pv.onclick = function () { go(idx - 1); };
      var nx = el('button', 'sc-snav sc-snext'); nx.type = 'button'; nx.setAttribute('aria-label', 'القصة التالية'); nx.onclick = function () { go(idx + 1); }; ov.appendChild(pv); ov.appendChild(nx);
      if (!g.mine && !it.viewed) { it.viewed = true; api(`/api/social/stories/${it.id}/view`, { method: 'POST' }).catch(function () {}); }
      if (!paused) arm();
    }
    function arm() { clearTimeout(tm); var it = g.items[idx]; tm = setTimeout(function () { go(idx + 1); }, it.kind === 'text' ? 6000 : 8000); }
    ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); done(); } else if (e.key === 'ArrowLeft') go(idx + 1); else if (e.key === 'ArrowRight') go(idx - 1); });
    draw(); ov.focus();
    function viewersDlg(it) {
      var d = modal2('من شاهد القصة', 'sc-pp sc-inv'), l = el('div', 'sc-ifm'); d.bx.appendChild(l); closeBtn(d); l.appendChild(el('p', 'sc-empty', 'جارٍ التحميل…'));
      api(`/api/social/stories/${it.id}/viewers`).then(function (r) { l.innerHTML = ''; if (!r.items.length) l.appendChild(el('p', 'sc-empty', 'لا مشاهدات بعد')); r.items.forEach(function (v) { var rw = el('div', 'sc-ifr'); rw.appendChild(av(v)); var n = el('span', '', ''); n.textContent = v.name + ' • ' + wtime(v.at); rw.appendChild(n); l.appendChild(rw); }); }).catch(function (e) { l.innerHTML = ''; l.appendChild(el('p', 'sc-empty', esc(e.message || 'تعذّر التحميل'))); });
    }
  }

  /* ───── المرحلة 5: الأجهزة وجلسات الدخول (نفس واجهة الحساب الموجودة، من داخل التواصل) */
  function privDlg() { var d = modal2('الخصوصية والأجهزة', 'sc-pp sc-inv'), b = prefsBox(); b.open = true; b.classList.add('sc-prvd'); d.bx.appendChild(b); closeBtn(d); }
  function devicesDlg() {
    var d = modal2('الأجهزة وجلسات الدخول', 'sc-pp sc-inv'), box = el('div', 'sc-ivl'); d.bx.appendChild(box); var all = el('button', 'btn', 'تسجيل الخروج من الأجهزة المتذكَّرة كلها'); all.type = 'button'; all.hidden = true; d.bx.appendChild(all); closeBtn(d);
    box.appendChild(el('p', 'sc-empty', 'جارٍ التحميل…'));
    function load() {
      api('/api/account/devices').then(function (r) {
        box.innerHTML = ''; if (!r.allowed) box.appendChild(el('p', 'note', 'تعدد الأجهزة غير مفعّل من المعيد؛ جلسة واحدة فقط لحسابك.'));
        if (!r.items.length) { box.appendChild(el('p', 'sc-empty', 'لا أجهزة متذكَّرة')); all.hidden = true; return; }
        all.hidden = false;
        r.items.forEach(function (x) {
          var row = el('div', 'sc-ivr'), t = el('b', '', ''); t.textContent = x.label + (x.current ? ' (هذا الجهاز)' : ''); var m = el('small', '', ''); m.textContent = 'آخر استخدام: ' + (x.last_used || '—') + ' • أُضيف: ' + x.created;
          var rv = el('button', 'btn sm', 'إزالة'); rv.type = 'button'; rv.onclick = function () { rv.disabled = true; api(`/api/account/devices/${x.id}`, { method: 'DELETE' }).then(function () { toast('أُزيل الجهاز'); load(); }).catch(function (e) { rv.disabled = false; toast(e.message || 'تعذّر', true); }); };
          row.appendChild(t); row.appendChild(m); row.appendChild(rv); box.appendChild(row);
        });
      }).catch(function (e) { box.innerHTML = ''; box.appendChild(el('p', 'sc-empty', esc(e.message || 'تعذّر التحميل'))); });
    }
    all.onclick = function () { confirmBox('إزالة كل الأجهزة المتذكَّرة؟ ستحتاج لتسجيل الدخول من جديد عليها.', true).then(function (y) { if (y) api('/api/account/devices', { method: 'DELETE' }).then(function () { toast('أُزيلت الأجهزة'); load(); }).catch(function (e) { toast(e.message || 'تعذّر', true); }); }); };
    load();
  }
  /* ───── الميكروفون: شرح قبل الطلب، طلب وقت الاستخدام فقط، ومسار واضح للرفض الدائم (داخل التطبيق) */
  function inApp2() { return /TTAApp/.test(navigator.userAgent) && !!(window.flutter_inappwebview && window.flutter_inappwebview.callHandler); }
  function hnd(n) { return Promise.resolve(window.flutter_inappwebview.callHandler(n)); }
  function infoDlg(title, text, okLabel, noLabel) {
    return new Promise(function (done) {
      var ov = el('div', 'sc-ov sc-perm'), bx = el('div', 'sc-bx'); bx.setAttribute('role', 'dialog'); bx.setAttribute('aria-modal', 'true'); bx.setAttribute('aria-label', title);
      bx.innerHTML = '<b>' + esc(title) + '</b><p class="pf-note">' + esc(text) + '</p>';
      var ok = el('button', 'btn pri', esc(okLabel)); ok.type = 'button'; ok.onclick = function () { ov.remove(); done(true); }; bx.appendChild(ok);
      if (noLabel) { var no = el('button', 'btn', esc(noLabel)); no.type = 'button'; no.onclick = function () { ov.remove(); done(false); }; bx.appendChild(no); }
      ov.appendChild(bx); (MD || document.body).appendChild(ov); ov.onclick = function (e) { if (e.target === ov) { ov.remove(); done(false); } }; ok.focus();
    });
  }
  var MIC_WHY = 'الميكروفون مطلوب لتسجيل الرسائل الصوتية (ولإجراء المكالمات إذا أُتيحت). لا يبدأ أي تسجيل إلا عندما تضغط زر التسجيل، ولا يُرفع شيء قبل أن تراجعه وتضغط إرسال.';
  var MIC_SET = 'رفضتَ إذن الميكروفون بشكل دائم، لذلك لا يستطيع التطبيق التسجيل. لتفعيله: إعدادات التطبيق ← الأذونات ← الميكروفون ← السماح. بقية التطبيق (الرسائل والصور والملفات) تعمل بدونه.';
  function micSettings() { return infoDlg('الميكروفون معطّل', MIC_SET, 'فتح إعدادات التطبيق', 'إلغاء').then(function (go) { if (go) hnd('openSettings'); return false; }); }
  function ensureMic() {
    if (!inApp2()) return Promise.resolve(true);                         // المتصفح يعرض نافذة الإذن بنفسه عند أول تسجيل
    return hnd('micStatus').then(function (st) {
      if (st === 'granted') return true;
      if (st === 'permanent') return micSettings();
      return infoDlg('السماح باستخدام الميكروفون', MIC_WHY, 'متابعة', 'ليس الآن').then(function (go) {
        if (!go) return false;
        return hnd('micRequest').then(function (r) {
          if (r === 'granted') return true;
          if (r === 'permanent') return micSettings();
          return infoDlg('لم يُمنح الإذن', 'لن نسجّل شيئاً دون إذنك. يمكنك المحاولة لاحقاً بالضغط على زر الميكروفون، وبقية التطبيق تعمل كالمعتاد.', 'حسناً', '').then(function () { return false; });
        });
      });
    }).catch(function () { return true; });
  }
  function recCancel() {
    if (!REC) return; var r = REC; REC = null; r.dead = true; clearInterval(r.tm);
    try { if (r.mr && r.mr.state !== 'inactive') r.mr.stop(); } catch (e) { /* لا يهم */ }
    try { r.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) { /* لا يهم */ }
    if (r.url) { try { URL.revokeObjectURL(r.url); } catch (e) { /* لا يهم */ } }
    r.blob = null; r.chunks = [];                                        // لا يبقى ملف مؤقت بعد الإلغاء/الإرسال
    if (r.bar) r.bar.remove(); if (r.comp) [].forEach.call(r.comp.children, function (c) { c.hidden = c.dataset.keep === 'h'; });
  }
  function recStart(comp) {
    if (REC || !TH) return;
    ensureMic().then(function (ok) { if (ok && TH && !REC) recGo(comp); });
  }
  function recGo(comp) {
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } }).then(function (stream) {
      if (!TH || REC) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
      var type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'].filter(function (t) { return MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t); })[0] || '';
      var mr; try { mr = type ? new MediaRecorder(stream, { mimeType: type, audioBitsPerSecond: 48000 }) : new MediaRecorder(stream); } catch (e) { stream.getTracks().forEach(function (t) { t.stop(); }); toast('هذا الجهاز لا يدعم التسجيل الصوتي', true); return; }
      var r = REC = { mr: mr, stream: stream, chunks: [], t0: Date.now(), comp: comp, limit: CFG.voice_sec || 120, state: 'rec', dur: 0 };
      mr.ondataavailable = function (e) { if (e.data && e.data.size) r.chunks.push(e.data); };
      mr.onerror = function () { if (REC === r) { recCancel(); toast('تعذّر التسجيل. حاول مرة أخرى', true); } };
      stream.getTracks().forEach(function (t) { t.onended = function () { if (REC === r && r.state === 'rec') { toast('انقطع الميكروفون', true); r.stopRec(); } }; });   // فقدان الإذن/الجهاز
      var bar = r.bar = el('div', 'sc-rec'); bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'تسجيل رسالة صوتية');
      [].forEach.call(comp.children, function (c) { c.dataset.keep = c.hidden ? 'h' : ''; c.hidden = true; }); comp.appendChild(bar);
      r.stopRec = function () {                                          // إيقاف → معاينة (الميكروفون يُحرَّر فوراً)
        if (REC !== r || r.state !== 'rec') return; r.dur = Math.round((Date.now() - r.t0) / 1000); clearInterval(r.tm); r.state = 'stopping';
        mr.onstop = function () {
          stream.getTracks().forEach(function (t) { t.stop(); }); if (r.dead || REC !== r) return;
          var mime = mr.mimeType || type || 'audio/webm'; r.blob = new Blob(r.chunks, { type: mime });
          if (r.dur < 1 || !r.blob.size) { toast('التسجيل قصير جداً', true); recCancel(); return; }
          r.url = URL.createObjectURL(r.blob); r.state = 'preview'; paint();
        };
        try { mr.stop(); } catch (e) { recCancel(); }
      };
      function paint() {
        bar.innerHTML = '';
        var del = icBtn('sc-tool sc-rx', '🗑', r.state === 'rec' ? 'إلغاء التسجيل' : 'حذف التسجيل', function () { recCancel(); });
        bar.appendChild(del);
        if (r.state === 'rec') {
          var tm = el('span', 'sc-rt-t', '● ' + fmtT(0) + ' / ' + fmtT(r.limit)), dot = el('span', 'sc-rdot'); dot.setAttribute('aria-hidden', 'true'); tm.setAttribute('aria-live', 'off');
          var stp = el('button', 'btn pri sc-rstop', '⏹ إيقاف'); stp.type = 'button'; stp.setAttribute('aria-label', 'إيقاف التسجيل'); stp.onclick = function () { r.stopRec(); };
          bar.appendChild(dot); bar.appendChild(tm); bar.appendChild(stp); stp.focus();
          r.tm = setInterval(function () { var sec = Math.floor((Date.now() - r.t0) / 1000); tm.textContent = '● ' + fmtT(sec) + ' / ' + fmtT(r.limit); if (sec >= r.limit) { toast('وصلت للحد الأقصى للتسجيل'); r.stopRec(); } }, 250);
        } else {
          var au = document.createElement('audio'); au.controls = true; au.preload = 'metadata'; au.src = r.url; au.className = 'sc-rau'; au.setAttribute('aria-label', 'معاينة التسجيل');
          var inf = el('span', 'sc-rinf', fmtT(r.dur) + ' • ' + (r.blob.size < 1048576 ? Math.max(1, Math.round(r.blob.size / 1024)) + ' ك.ب' : (r.blob.size / 1048576).toFixed(1) + ' م.ب'));
          var again = icBtn('sc-tool sc-ragain', '↻', 'إعادة التسجيل', function () { var c = r.comp; recCancel(); recStart(c); });
          var go = el('button', 'btn pri sc-rsend', 'إرسال'); go.type = 'button'; go.onclick = function () { var b = r.blob, d = r.dur; recCancel(); sendAttach(b, 'audio', d, ''); };
          bar.appendChild(au); bar.appendChild(inf); bar.appendChild(again); bar.appendChild(go); go.focus();
        }
      }
      paint(); mr.start(1000);
    }).catch(function (e) {
      var n = e && e.name;
      if (n === 'NotAllowedError' || n === 'SecurityError') { if (inApp2()) { micSettings(); } else toast('لم تسمح للمتصفح باستخدام الميكروفون. فعّل الإذن من إعدادات الموقع (رمز القفل بجانب العنوان).', true); }
      else toast(n === 'NotFoundError' ? 'لا يوجد ميكروفون في هذا الجهاز' : n === 'NotReadableError' ? 'الميكروفون مستخدم من تطبيق آخر' : 'تعذّر بدء التسجيل', true);
    });
  }
  document.addEventListener('visibilitychange', function () { if (document.hidden && REC && REC.state === 'rec') { toast('أُوقف التسجيل لأنك غادرت الشاشة. راجعه ثم أرسله'); REC.stopRec(); } });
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
    d.appendChild(mk('من يستطيع مراسلتي', 'msg_from', [['friends', 'أصدقائي فقط'], ['none', 'لا أحد']]));
    var pv = CFG.privacy || { last_seen: 'peers', receipts: 1 };
    var mk2 = function (lbl, key, opts) { var l = el('label', 'pf-ck', esc(lbl) + ' '), sl = el('select'); sl.dataset.k = key; opts.forEach(function (o) { var op = el('option', '', esc(o[1])); op.value = o[0]; sl.appendChild(op); }); sl.value = String(pv[key]); sl.onchange = function () { var b = { last_seen: pv.last_seen, receipts: pv.receipts }; b[key] = key === 'receipts' ? +sl.value : sl.value; api('/api/social/privacy', { method: 'PUT', body: b }).then(function (r) { pv.last_seen = r.last_seen; pv.receipts = r.receipts; CFG.privacy = pv; toast('تم الحفظ'); }).catch(function (e) { toast(e.message || 'تعذّر الحفظ', true); sl.value = String(pv[key]); }); }; l.appendChild(sl); return l; };
    d.appendChild(mk2('آخر ظهور ومتصل الآن', 'last_seen', [['peers', 'يراه من أراسلهم'], ['none', 'لا أحد']]));
    d.appendChild(mk2('إيصالات القراءة (✓✓ الزرقاء)', 'receipts', [['1', 'مفعّلة'], ['0', 'موقوفة']]));
    d.appendChild(el('small', 'pf-n', 'الإخفاء تبادلي: إن أخفيت آخر ظهورك أو أوقفت الإيصالات فلن ترى ذلك عند الآخرين أيضاً.'));
    if (!STAFFM) d.appendChild(btn('الأجهزة وجلسات الدخول', 'sc-devb', function () { return devicesDlg(); }));
    return d;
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
          var row = el('div', 'sc-pr ' + (GI[g.gender] || GI.x).c); row.appendChild(av({ name: g.title })); row.appendChild(el('div', 'pf-rt', '<b>' + (g.channel ? '📢 ' : '') + esc(g.title) + '</b> ' + gbadge(g.gender) + '<span>' + g.members + (g.channel ? ' مشترك • ' : ' عضو • ') + (g.privacy === 'invite' ? 'بطلب انضمام' : 'عامة') + '</span>' + (g.descr ? '<span class="sc-bio">' + esc(g.descr) + '</span>' : '')));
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
  function groupForm(g, pre) {
    BODY.innerHTML = ''; TABS.hidden = true;
    var f = el('form', 'sc-form'); f.innerHTML = '<h3 class="sc-h">' + (g ? 'إعدادات المجموعة' : 'مجموعة جديدة') + '</h3><label>الاسم<input name="name" maxlength="40" required></label><label>الوصف<textarea name="descr" maxlength="300" rows="2"></textarea></label>' +
      '<label>نوع المجموعة<select name="gender"></select></label><label>الخصوصية<select name="privacy"><option value="public">عامة — انضمام مباشر</option><option value="invite">بالدعوة — ظاهرة وبطلب موافقة</option><option value="private">خاصة — مخفية وبإضافة المشرف فقط</option></select></label>' +
      '<label>من يكتب<select name="send_perm"><option value="all">كل الأعضاء</option><option value="mods">المشرفون فقط</option></select></label><label class="pf-ck"><input type="checkbox" name="links" checked> السماح بالروابط</label>';
    var gs = f.gender, opts = STAFFM ? ['x', 'f', 'm'] : (CFG.sep ? [CFG.gender].filter(Boolean) : (CFG.gender ? ['x', CFG.gender] : ['x']));
    opts.forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = GI[k].ic + ' ' + (k === 'x' ? 'مختلطة (الشكل العادي)' : k === 'f' ? 'مجموعة بنات (وردية)' : 'مجموعة شباب (بنفسجية)'); gs.appendChild(o); });
    if (g) { gs.value = g.gender || 'x'; gs.disabled = true; gs.title = 'نوع المجموعة لا يتغير بعد إنشائها'; } else if (!opts.length) { gs.disabled = true; }
    if (!g && pre && opts.indexOf(pre) >= 0) gs.value = pre;
    var gsw = function () { f.setAttribute('data-gk', gs.value); }; gs.onchange = gsw; gsw();
    if (g) { f.name.value = g.title; f.descr.value = g.descr; f.privacy.value = g.privacy; f.send_perm.value = g.send_perm; f.links.checked = g.allow_links; }
    if (g) {
      var bgw = el('div', 'sc-bgp'); bgw.appendChild(el('span', 'sc-bgl', 'خلفية المحادثة'));
      [['', 'عادية'], ['mint', 'نعناع'], ['sky', 'سماوي'], ['sand', 'رملي'], ['rose', 'وردي'], ['dusk', 'غروب'], ['night', 'ليلي'], ['dots', 'نقاط'], ['waves', 'موجات']].forEach(function (k) {
        var sw = el('button', 'sc-bgs', esc(k[1])); sw.type = 'button'; sw.setAttribute('data-bg', k[0]); sw.setAttribute('aria-pressed', String((g.bg || '') === k[0]));
        sw.onclick = function () { post('/api/social/groups/' + g.id + '/style', { bg: k[0] }, 'PUT').then(function () { g.bg = k[0]; [].forEach.call(bgw.querySelectorAll('.sc-bgs'), function (x) { x.setAttribute('aria-pressed', String(x === sw)); }); toast('تم تغيير الخلفية'); }).catch(function (e) { toast(e.message, true); }); };
        bgw.appendChild(sw);
      }); f.appendChild(bgw);
    }
    var go = el('button', 'btn pri', 'حفظ'); go.type = 'submit'; var cx = btn('إلغاء', '', function () { if (g) return openChat(g.id); show('groups'); }); f.appendChild(go); f.appendChild(cx);
    f.onsubmit = function (e) { e.preventDefault(); go.disabled = true; var b = { name: f.name.value, descr: f.descr.value, privacy: f.privacy.value, send_perm: f.send_perm.value, allow_links: f.links.checked }; if (!g) b.gender = gs.value;
      (g ? post(`/api/social/groups/${g.id}`, b, 'PUT') : post('/api/social/groups', b)).then(function (r) { toast('تم الحفظ'); return openChat(g ? g.id : r.id); }).catch(function (x) { toast(x.message, true); go.disabled = false; }); };
    BODY.appendChild(f); f.name.focus();
  }
  function groupInfo(gid) {
    return api(`/api/social/groups/${gid}`).then(function (g) {
      stopPoll(); TH = null; BODY.innerHTML = ''; BODY.classList.remove('sc-thread-b'); TABS.hidden = true;
      var top = el('div', 'sc-top'); top.appendChild(btn('→', 'sc-back', function () { return openChat(gid); })); top.appendChild(el('b', 'sc-ttl', esc(g.title) + ' ' + gbadge(g.gender))); BODY.appendChild(top); BODY.setAttribute('data-gk', g.gender || 'x');
      if (g.descr) BODY.appendChild(el('p', 'sc-bio', esc(g.descr)));
      var mgr = g.role === 'owner' || g.role === 'mod', bar = el('div', 'sc-act');
      if (mgr) { bar.appendChild(btn('إعدادات', '', function () { return groupForm(g); })); bar.appendChild(btn('سجل الإشراف', '', function () { return groupLog(g); })); }
      bar.appendChild(btn('مغادرة', '', function () { return confirmBox('مغادرة المجموعة؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/leave`).then(function () { toast('غادرت المجموعة'); show('chats'); }); }); }));
      if (mgr) { bar.appendChild(btn('صلاحيات', 'sc-gp', function () { return permsDlg(g); })); bar.appendChild(btn('روابط الدعوة', 'sc-gi', function () { return invitesDlg(g, true); })); }
      else if (!STAFFM) api(`/api/social/groups/${gid}/perms`).then(function (pp) { if (pp.invite === 'all') bar.insertBefore(btn('رابط دعوة', 'sc-gi', function () { return invitesDlg(g, false); }), bar.firstChild); }).catch(function () {});
      bar.appendChild(btn('إبلاغ', '', function () { return reportDlg('group', gid); })); BODY.appendChild(bar);
      if (g.pending.length) { BODY.appendChild(el('h3', 'sc-h', 'طلبات الانضمام')); g.pending.forEach(function (p) { BODY.appendChild(pRow(p, [btn('قبول', 'pri', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/approve', { ok: true }).then(function () { return groupInfo(gid); }); }), btn('رفض', '', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/approve', { ok: false }).then(function () { return groupInfo(gid); }); })])); }); }
      if (g.channel && !mgr) { BODY.appendChild(el('h3', 'sc-h', '📢 قناة بث <small>(' + g.subscribers + ' مشترك)</small>')); BODY.appendChild(el('p', 'pf-n', 'النشر للمعيد والمشرفين فقط. قائمة المشتركين مخفية.')); return; }
      BODY.appendChild(el('h3', 'sc-h', (g.channel ? '📢 المشتركون' : 'الأعضاء') + ' <small>(' + g.members.length + '/' + g.max_members + ')</small>'));
      g.members.forEach(function (p) {
        var acts = []; if (mgr && p.role !== 'owner' && (g.role === 'owner' || p.role === 'member')) {
          if (g.role === 'owner') acts.push(btn(p.role === 'mod' ? 'إلغاء الإشراف' : 'ترقية لمشرف', '', function () { return post(`/api/social/groups/${gid}/members/` + p.id + '/role', { role: p.role === 'mod' ? 'member' : 'mod' }).then(function () { return groupInfo(gid); }); }));
          acts.push(btn('إزالة', '', function () { return confirmBox('إزالة ' + p.name + '؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/members/` + p.id, null, 'DELETE').then(function () { return groupInfo(gid); }); }); }));
          acts.push(btn('حظر', '', function () { return confirmBox('حظر ' + p.name + ' من المجموعة؟', true).then(function (y) { if (y) return post(`/api/social/groups/${gid}/members/` + p.id + '?ban=true', null, 'DELETE').then(function () { return groupInfo(gid); }); }); }));
        }
        var r = pRow(p, acts); r.querySelector('.pf-rt b').insertAdjacentHTML('beforeend', p.role === 'owner' ? ' <small>مالك</small>' : p.role === 'mod' ? ' <small>مشرف</small>' : ''); BODY.appendChild(r);
      });
      if (mgr) { BODY.appendChild(btn(STAFFM ? '+ إضافة طلاب' : '+ إضافة صديق للمجموعة', 'pri', function () { return addPicker(g); }));
        if (mgr && STAFFM) BODY.appendChild(btn('إضافة دفعة كاملة', '', function () { return addStudents(g); })); }
    });
  }
  /* قائمة منسدلة بكل من يمكن إضافته، مصنّفة بالجنس، مع تحديد متعدد وعلامة «أُضيف» لمن هو عضو */
  function addPicker(g) {
    var gid = g.id, pick = {}, tm;
    BODY.innerHTML = ''; BODY.setAttribute('data-gk', g.gender || 'x');
    var top = el('div', 'sc-top'); top.appendChild(btn('→', 'sc-back', function () { return groupInfo(gid); })); top.appendChild(el('b', 'sc-ttl', 'إضافة إلى ' + esc(g.title) + ' ' + gbadge(g.gender))); BODY.appendChild(top);
    var sw = el('div', 'sc-search'), inp = el('input'); inp.type = 'search'; inp.placeholder = 'ابحث بالاسم أو اسم المستخدم'; inp.setAttribute('aria-label', 'بحث'); sw.appendChild(inp); BODY.appendChild(sw);
    var list = el('div', 'sc-pick'); BODY.appendChild(list);
    var go = btn('إضافة المحدد', 'pri sc-pickgo', function () {
      var ids = Object.keys(pick).map(Number); if (!ids.length) { toast('حدد شخصاً واحداً على الأقل', true); return Promise.resolve(); }
      return post('/api/social/groups/' + gid + '/members/many', { user_ids: ids }).then(function (r) {
        var sk = Object.keys(r.skipped || {}).map(function (k) { return k + ' ' + r.skipped[k]; }).join('، ');
        toast('تمت إضافة ' + r.added + (sk ? ' • تُخطّي: ' + sk : '')); pick = {}; return load();
      });
    }); BODY.appendChild(go);
    function cnt() { var n = Object.keys(pick).length; go.textContent = n ? 'إضافة المحدد (' + n + ')' : 'إضافة المحدد'; }
    function load() {
      return api('/api/social/groups/' + gid + '/candidates?q=' + encodeURIComponent(inp.value.trim())).then(function (r) {
        list.innerHTML = ''; if (!r.items.length) { list.appendChild(empty(STAFFM ? 'لا طلاب مطابقون' : 'لا أصدقاء يمكن إضافتهم')); return; }
        [['f', '🩷 البنات'], ['m', '💜 الشباب'], ['x', 'غير محدد الجنس']].forEach(function (k) {
          var arr = r.items.filter(function (u) { return u.g === k[0]; }); if (!arr.length) return;
          var d = document.createElement('details'); d.className = 'sc-pg ' + (GI[k[0]] || GI.x).c; d.open = true;
          var sm = document.createElement('summary'); sm.textContent = k[1] + ' (' + arr.length + ')'; d.appendChild(sm);
          arr.forEach(function (u) {
            var row = el('label', 'sc-pk' + (u.member ? ' is-in' : '')), cb = el('input'); cb.type = 'checkbox'; cb.disabled = u.member || u.banned; cb.checked = !!pick[u.id];
            cb.onchange = function () { if (cb.checked) pick[u.id] = 1; else delete pick[u.id]; cnt(); };
            row.appendChild(cb); row.appendChild(av(u)); row.appendChild(el('span', 'sc-pkn', '<b>' + esc(u.name) + '</b><small dir="ltr">@' + esc(u.username) + '</small>'));
            if (u.member) row.appendChild(el('em', 'sc-in', '✓ أُضيف')); else if (u.banned) row.appendChild(el('em', 'sc-in', 'محظور'));
            d.appendChild(row);
          }); list.appendChild(d);
        }); cnt();
      }).catch(function (e) { list.innerHTML = ''; list.appendChild(el('p', 'note warn', esc(e.message))); });
    }
    inp.oninput = function () { clearTimeout(tm); tm = setTimeout(load, 300); };
    return load();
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

  /* ───── وضع المعيد: مجموعاتي، إضافة الطلاب (دفعة/جنس/بحث)، مجتمع كل جنس */
  function vStaffGroups() {
    return api('/api/social/chats').then(function (r) {
      BODY.innerHTML = ''; BODY.removeAttribute('data-gk');
      var bar = el('div', 'sc-gtypes');
      [['f', '🩷 مجموعة بنات'], ['m', '💜 مجموعة شباب'], ['x', '💬 مجموعة مختلطة']].forEach(function (k) { bar.appendChild(btn(k[1], 'pri sc-gt ' + GI[k[0]].c, function () { return groupForm(null, k[0]); })); });
      bar.appendChild(btn('📢 قناة بث', 'sc-newch', function () { return channelDlg(); })); BODY.appendChild(bar);
      var gs = r.items.filter(function (c) { return c.kind === 'group'; });
      if (!gs.length) { BODY.appendChild(empty('لم تُنشئ مجموعات بعد. اختر نوع المجموعة من الأزرار أعلاه.')); return; }
      gs.forEach(function (c) {
        var row = el('button', 'pf-row sc-row ' + (GI[c.gender] || GI.x).c); row.type = 'button'; row.appendChild(av({ name: c.title }));
        row.appendChild(el('div', 'pf-rt', '<b>' + (c.channel ? '📢 ' : '') + esc(c.title) + '</b> ' + gbadge(c.gender) + '<span>' + esc(c.last ? c.last.body : 'لا رسائل') + '</span>')); row.onclick = function () { openChat(c.id); }; BODY.appendChild(row);
      });
    });
  }
  function addStudents(g) {
    return Promise.all([api('/api/batches').catch(function () { return []; }), api('/api/social/groups/' + g.id)]).then(function (x) {
      var bs = Array.isArray(x[0]) ? x[0] : (x[0].items || x[0].rows || []), gi = x[1];
      BODY.innerHTML = ''; BODY.setAttribute('data-gk', gi.gender || 'x');
      var top = el('div', 'sc-top'); top.appendChild(btn('→', 'sc-back', function () { return groupInfo(g.id); })); top.appendChild(el('b', 'sc-ttl', 'إضافة طلاب إلى ' + esc(gi.title) + ' ' + gbadge(gi.gender))); BODY.appendChild(top);
      var f = el('form', 'sc-form'), sel = el('select'); sel.setAttribute('aria-label', 'الدفعة'); bs.forEach(function (b) { var o = document.createElement('option'); o.value = b.id; o.textContent = b.name; sel.appendChild(o); });
      f.appendChild(el('p', 'sc-bio', gi.gender === 'x' ? 'مجموعة مختلطة: يُضاف الجميع بحسب اختيارك.' : 'هذه مجموعة ' + (GI[gi.gender].t) + ': لا يُضاف إليها إلا من جنسه مطابق (ومن لم يحدَّد جنسه يُتخطّى).'));
      var l = el('label', '', 'الدفعة'); l.appendChild(sel); f.appendChild(l);
      var gl = el('label', '', 'الجنس'), gsel = el('select'); [['', 'الكل'], ['f', 'البنات فقط'], ['m', 'الشباب فقط']].forEach(function (o) { var op = document.createElement('option'); op.value = o[0]; op.textContent = o[1]; gsel.appendChild(op); });
      if (gi.gender !== 'x') { gsel.value = gi.gender; gsel.disabled = true; } gl.appendChild(gsel); f.appendChild(gl);
      var go = el('button', 'btn pri', 'إضافة كل الدفعة'); go.type = 'submit'; f.appendChild(go);
      f.onsubmit = function (e) { e.preventDefault(); if (!sel.value) { toast('اختر الدفعة', true); return; } go.disabled = true;
        post('/api/social/groups/' + g.id + '/members/bulk', { batch_id: +sel.value, gender: gsel.value }).then(function (r) { toast('أُضيف ' + r.added + (r.skipped ? ' وتُخطّي ' + r.skipped : '') + (r.full ? ' — المجموعة امتلأت' : '')); go.disabled = false; }).catch(function (er) { toast(er.message, true); go.disabled = false; }); };
      BODY.appendChild(f);
      BODY.appendChild(el('h3', 'sc-h', 'أو أضف طالباً بعينه'));
      var inp = el('input'); inp.type = 'search'; inp.placeholder = 'ابحث بالاسم أو اسم المستخدم'; inp.setAttribute('aria-label', 'بحث عن طالب'); var sw = el('div', 'sc-search'); sw.appendChild(inp); BODY.appendChild(sw); var res = el('div', 'pf-res'); BODY.appendChild(res); var tm;
      inp.oninput = function () { clearTimeout(tm); var q = inp.value.trim(); if (q.length < 2) { res.innerHTML = ''; return; } tm = setTimeout(function () {
        api('/api/social/admin/gender?q=' + encodeURIComponent(q)).then(function (r) { res.innerHTML = ''; if (!r.items.length) { res.appendChild(empty('لا نتائج')); return; }
          r.items.slice(0, 20).forEach(function (u) { var ok = gi.gender === 'x' || u.gender === gi.gender; res.appendChild(pRow({ id: u.id, name: u.name, username: u.username }, [ok ? btn('إضافة', 'pri', function () { return post('/api/social/groups/' + g.id + '/members', { user_id: u.id }).then(function () { toast('تمت الإضافة'); }); }) : (function () { var b = btn('جنسه لا يطابق', ''); b.disabled = true; return b; })()])); });
        }).catch(function (e) { res.innerHTML = ''; res.appendChild(el('p', 'note warn', esc(e.message))); }); }, 350); };
    });
  }

  /* ───── المجتمع ومحادثة المعيد */
  function vComm() {
    if (STAFFM) {
      BODY.innerHTML = ''; BODY.removeAttribute('data-gk'); BODY.appendChild(el('p', 'sc-bio', 'المجتمع المشترك للجميع عند إيقاف الفصل، ومجتمع منفصل لكل جنس عند تفعيل الفصل. اختر المجتمع الذي تريد المشاركة فيه:'));
      [['x', '💬 المجتمع العام'], ['f', '🩷 مجتمع البنات'], ['m', '💜 مجتمع الشباب']].forEach(function (k) { BODY.appendChild(btn(k[1], 'pri sc-gt ' + GI[k[0]].c, function () { return post('/api/social/community/open', { g: k[0] }).then(function (r) { return openChat(r.chat_id, { title: 'المجتمع' }); }); })); });
      return Promise.resolve();
    }
    return post('/api/social/community/open').then(function (r) { return openChat(r.chat_id, { title: 'المجتمع' }); });
  }
  function vTeacher() {
    return post('/api/social/teacher/open').then(function (r) { return openChat(r.chat_id, { title: 'المعيد' }); }).catch(function (e) {
      BODY.innerHTML = ''; BODY.appendChild(el('p', 'note warn', esc(e.message || 'التواصل مع المعيد غير متاح الآن')));
    });
  }

  /* ───── التهيئة */
  function addMenu() {
    var m = document.getElementById('tb-menu'); if (!m) return false; if (m.querySelector('[data-sc]')) return true;
    var b = el('button', '', '💬 التواصل <span class="sc-n" hidden></span>'); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.setAttribute('data-sc', '1');
    b.onclick = function () { m.hidden = true; open('chats'); }; m.insertBefore(b, m.firstChild);
    var tu = document.querySelector('.tb-user');
    if (tu && !document.getElementById('tb-sc') && !STAFFM) {
      var pb = el('button', 'tb-btn', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4 20-7z"/></svg><span class="sc-n sc-pn" hidden></span>');
      pb.id = 'tb-sc'; pb.type = 'button'; pb.setAttribute('aria-label', 'التواصل'); pb.setAttribute('data-tip', 'التواصل'); pb.onclick = function () { open('hub'); }; pb.addEventListener('pointerenter', warm); pb.addEventListener('touchstart', warm, { passive: true }); tu.parentNode.insertBefore(pb, tu);
    }
    dot(LASTN); return true;
  }
  function warm() { if (!STAFFM && CFG && !CH.items && !CH.busy) { CH.busy = true; fetchChats().catch(function () {}).then(function () { CH.busy = false; }); } }
  function init() {
    api('/api/social/config').then(function (c) {
      if (!c || !c.role || (c.role === 'student' && !c.enabled)) return; CFG = c;
      if (c.role === 'staff') { STAFFM = true; window.TTA_SOCIAL = { open: open }; return; }
      var tries = 0, iv = setInterval(function () { if (addMenu() || ++tries > 20) clearInterval(iv); }, 300);
      tick(); setInterval(tick, 30000); document.addEventListener('visibilitychange', tick);
      var q = new URLSearchParams(location.search).get('soc');
      if (q) { try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) { /* لا يهم */ } setTimeout(function () { open('chats', q); }, 600); }
      var iv = new URLSearchParams(location.search).get('invite');
      if (iv && !STAFFM) { try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) { /* لا يهم */ } setTimeout(function () { inviteLanding(iv); }, 700); }
      window.TTA_SOCIAL = { open: open, invite: inviteLanding };
    }).catch(function () {});
  }
  window.TTA_SC = { linkify: linkify, attNode: attNode };           // يستعملها تبويب المعيد لعرض الروابط والمرفقات بنفس الأمان
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}());
