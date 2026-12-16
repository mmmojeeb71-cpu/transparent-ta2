/* الملف الشخصي: صورة + نبذة، ودليل الزملاء (إن فعّله المعيد). يعتمد على api/esc/toast من common.js. لا يعرض بريداً أو هاتفاً لأحد. */
(function () {
  'use strict';
  var api = window.api, toast = window.toast;
  if (!localStorage.getItem('tta_token') || typeof api !== 'function') return;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  var ME = null, URLS = {}, MD = null;
  var T = function (a, e) { return (localStorage.getItem('tta_lang') === 'en') ? e : a; };
  function el(t, c, h) { var x = document.createElement(t); if (c) x.className = c; if (h != null) x.innerHTML = h; return x; }
  function init(n) { return esc(((n || '؟').trim().charAt(0)) || '؟'); }
  function avUrl(id, v) {                                   // الصورة تحتاج ترويسة الدخول ← نجلبها كـ blob ونخزنها مؤقتاً
    var k = id + ':' + v; if (URLS[k]) return Promise.resolve(URLS[k]);
    return fetch('/api/profile/' + id + '/avatar', { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } })
      .then(function (r) { if (!r.ok) throw 0; return r.blob(); }).then(function (b) { return (URLS[k] = URL.createObjectURL(b)); });
  }
  function paint(box, p, big) {                              // يرسم دائرة الصورة أو الحرف الأول
    box.className = 'pf-av' + (big ? ' big' : ''); box.innerHTML = init(p.name); box.setAttribute('aria-hidden', 'true');
    if (p.avatar) avUrl(p.id, p.v).then(function (u) { box.innerHTML = '<img alt="" src="' + u + '">'; }).catch(function () {});
  }
  function chip() { var a = document.querySelector('.tb-av'); if (a && ME) { a.className = 'tb-av'; if (ME.avatar) avUrl(ME.id, ME.v).then(function (u) { a.innerHTML = '<img alt="" src="' + u + '" style="width:100%;height:100%;border-radius:inherit;object-fit:cover">'; }).catch(function () {}); } }
  function addMenu() {
    var m = document.getElementById('tb-menu'); if (!m || m.querySelector('[data-pf]')) return !!m;
    var b = el('button', '', '👤 ' + T('ملفي الشخصي', 'My profile')); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.setAttribute('data-pf', '1');
    b.onclick = function () { m.hidden = true; open('me'); }; m.insertBefore(b, m.firstChild); return true;
  }
  function load() { return api('/api/profile/me').then(function (p) { ME = p; chip(); return p; }); }

  function shrink(file) {                                    // قصّ مربع 320px + JPEG: يزيل EXIF ويصغّر الحجم
    return new Promise(function (ok, bad) {
      var im = new Image(), u = URL.createObjectURL(file);
      im.onload = function () {
        var s = Math.min(im.width, im.height), c = document.createElement('canvas'); c.width = c.height = 320;
        c.getContext('2d').drawImage(im, (im.width - s) / 2, (im.height - s) / 2, s, s, 0, 0, 320, 320); URL.revokeObjectURL(u);
        c.toBlob(function (b) { b ? ok(b) : bad(); }, 'image/jpeg', 0.86);
      };
      im.onerror = function () { URL.revokeObjectURL(u); bad(); }; im.src = u;
    });
  }
  function close() { if (MD) { MD.remove(); MD = null; document.removeEventListener('keydown', esc_); } }
  function esc_(e) { if (e.key === 'Escape') close(); }
  function open(tab) {
    close(); MD = el('div', 'pf-ov'); MD.onclick = function (e) { if (e.target === MD) close(); };
    var d = el('div', 'pf-d'); d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', T('الملف الشخصي', 'Profile'));
    var hd = el('div', 'pf-h', '<b>' + T('الملف الشخصي', 'Profile') + '</b>'); var x = el('button', 'pf-x', '✕'); x.type = 'button'; x.setAttribute('aria-label', T('إغلاق', 'Close')); x.onclick = close; hd.appendChild(x);
    var tabs = el('div', 'pf-tabs'); tabs.setAttribute('role', 'tablist'); var body = el('div', 'pf-b');
    function tb(id, t) { var b = el('button', '', t); b.type = 'button'; b.setAttribute('role', 'tab'); b.dataset.t = id; b.onclick = function () { go(id); }; tabs.appendChild(b); return b; }
    tb('me', T('ملفي', 'Mine')); if (ME && ME.can_search) tb('find', T('الزملاء', 'Directory'));
    function go(id) { [].forEach.call(tabs.children, function (b) { var on = b.dataset.t === id; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); }); body.innerHTML = ''; (id === 'me' ? mine : find)(body); }
    d.appendChild(hd); if (tabs.children.length > 1) d.appendChild(tabs); d.appendChild(body); MD.appendChild(d); document.body.appendChild(MD); document.addEventListener('keydown', esc_);
    go(tab === 'find' && tabs.children.length > 1 ? 'find' : 'me'); x.focus();
  }
  function mine(box) {
    var p = ME, top = el('div', 'pf-top'), av = el('div'); paint(av, p, true);
    var ac = el('div', 'pf-ac'), up = el('button', 'btn sm', T('تغيير الصورة', 'Change photo')), rm = el('button', 'btn sm', T('حذف الصورة', 'Remove')), f = el('input');
    up.type = rm.type = 'button'; f.type = 'file'; f.accept = 'image/png,image/jpeg,image/webp'; f.hidden = true; up.onclick = function () { f.click(); };
    f.onchange = function () {
      var file = f.files[0]; f.value = ''; if (!file) return; if (!/^image\//.test(file.type)) return toast(T('اختر صورة', 'Choose an image'), true);
      up.disabled = true; up.textContent = T('جارٍ الرفع…', 'Uploading…');
      shrink(file).then(function (b) { var fd = new FormData(); fd.append('file', b, 'avatar.jpg'); return api('/api/profile/me/avatar', { method: 'POST', form: fd }); })
        .then(function () { return load(); }).then(function () { toast(T('تم تحديث الصورة', 'Photo updated')); box.innerHTML = ''; mine(box); })
        .catch(function (e) { toast((e && e.message) || T('تعذّر رفع الصورة', 'Upload failed'), true); up.disabled = false; up.textContent = T('تغيير الصورة', 'Change photo'); });
    };
    rm.onclick = function () { api('/api/profile/me/avatar', { method: 'DELETE' }).then(load).then(function () { box.innerHTML = ''; mine(box); }).catch(function () { toast(T('تعذّر الحذف', 'Failed'), true); }); };
    rm.hidden = !p.avatar; ac.appendChild(up); ac.appendChild(rm); ac.appendChild(f);
    top.appendChild(av); var nm = el('div', 'pf-nm', '<b>' + esc(p.name) + '</b><small dir="ltr">@' + esc(p.username) + '</small>' + (p.batch ? '<small>' + esc(p.batch) + '</small>' : '')); top.appendChild(nm); box.appendChild(top); box.appendChild(ac);
    var lb = el('label', 'pf-l', T('نبذة قصيرة عنك', 'Short bio')); lb.htmlFor = 'pf-bio'; var ta = el('textarea'); ta.id = 'pf-bio'; ta.maxLength = 200; ta.rows = 4; ta.value = p.bio || ''; ta.placeholder = T('عرّف بنفسك: تخصصك، اهتماماتك…', 'Tell others about yourself…');
    var cn = el('small', 'pf-c'); var upd = function () { cn.textContent = ta.value.length + '/200'; }; ta.oninput = upd; upd();
    box.appendChild(lb); box.appendChild(ta); box.appendChild(cn);
    var hid = el('label', 'pf-ck'); var ck = el('input'); ck.type = 'checkbox'; ck.checked = !!p.hidden; hid.appendChild(ck); hid.appendChild(document.createTextNode(' ' + T('إخفاء ملفي عن زملائي في البحث', 'Hide my profile from classmates')));
    if (p.role === 'student') box.appendChild(hid);
    var sv = el('button', 'btn primary', T('حفظ', 'Save')); sv.type = 'button'; sv.onclick = function () {
      sv.disabled = true; api('/api/profile/me', { method: 'PUT', body: { bio: ta.value, hidden: ck.checked } }).then(function () { ME.bio = ta.value; ME.hidden = ck.checked; toast(T('تم الحفظ', 'Saved')); })
        .catch(function (e) { toast((e && e.message) || T('تعذّر الحفظ', 'Failed'), true); }).then(function () { sv.disabled = false; });
    };
    box.appendChild(sv); box.appendChild(el('p', 'pf-n', T('الصورة والنبذة يراها زملاؤك فقط إن فعّل المعيد الدليل ولم تُخفِ ملفك. بريدك وهاتفك لا يظهران لأحد.', 'Only classmates can see this, and only if your instructor enabled the directory and you have not hidden it. Your email and phone are never shown.')));
  }
  function card(p, onclick) {
    var b = el('button', 'pf-row'); b.type = 'button'; var av = el('div'); paint(av, p); b.appendChild(av);
    b.appendChild(el('div', 'pf-rt', '<b>' + esc(p.name) + '</b><small dir="ltr">@' + esc(p.username) + '</small>' + (p.batch ? '<small>' + esc(p.batch) + '</small>' : '') + (p.bio ? '<span>' + esc(p.bio.slice(0, 90)) + (p.bio.length > 90 ? '…' : '') + '</span>' : '')));
    b.onclick = onclick; return b;
  }
  function find(box) {
    var lb = el('label', 'pf-l', T('ابحث بالاسم أو باسم المستخدم', 'Search by name or username')); lb.htmlFor = 'pf-q'; var q = el('input'); q.id = 'pf-q'; q.type = 'search'; q.autocomplete = 'off'; q.placeholder = T('اكتب حرفين على الأقل…', 'At least 2 characters…');
    var res = el('div', 'pf-res'); res.setAttribute('aria-live', 'polite'); box.appendChild(lb); box.appendChild(q); box.appendChild(res); var tm = null, seq = 0;
    function show(p) {
      res.innerHTML = ''; var bk = el('button', 'btn sm', '→ ' + T('رجوع', 'Back')); bk.type = 'button'; bk.onclick = function () { run(); }; var tp = el('div', 'pf-top'), av = el('div'); paint(av, p, true);
      tp.appendChild(av); tp.appendChild(el('div', 'pf-nm', '<b>' + esc(p.name) + '</b><small dir="ltr">@' + esc(p.username) + '</small>' + (p.batch ? '<small>' + esc(p.batch) + '</small>' : '')));
      res.appendChild(bk); res.appendChild(tp); res.appendChild(el('p', 'pf-bio', p.bio ? esc(p.bio).replace(/\n/g, '<br>') : '<i>' + T('لم يكتب نبذة بعد', 'No bio yet') + '</i>'));
    }
    function run() {
      var v = q.value.trim(), me = ++seq; res.innerHTML = '';
      if (v.length < 2) { res.appendChild(el('p', 'pf-n', T('اكتب حرفين على الأقل من الاسم أو اسم المستخدم.', 'Type at least 2 characters.'))); return; }
      res.appendChild(el('p', 'pf-n', T('جارٍ البحث…', 'Searching…')));
      api('/api/profile/search?q=' + encodeURIComponent(v)).then(function (j) {
        if (me !== seq) return; res.innerHTML = ''; if (!j.items.length) { res.appendChild(el('p', 'pf-n', T('لا نتائج مطابقة.', 'No results.'))); return; }
        j.items.forEach(function (p) { res.appendChild(card(p, function () { show(p); })); });
      }).catch(function (e) { if (me === seq) { res.innerHTML = ''; res.appendChild(el('p', 'pf-n', (e && e.message) || T('تعذّر البحث', 'Search failed'))); } });
    }
    q.oninput = function () { clearTimeout(tm); tm = setTimeout(run, 300); }; run(); q.focus();
  }
  window.openProfile = open;
  var tries = 0, t = setInterval(function () { if (addMenu() || ++tries > 40) { clearInterval(t); if (tries <= 40) load().catch(function () {}); } }, 150);
})();
