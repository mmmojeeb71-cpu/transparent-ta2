/* مساعد المنصة الذكي — الواجهة. الخادم هو الحَكَم على الدور والروابط والصلاحيات؛ هنا عرض فقط.
   لا مفاتيح API هنا، لا DOM كامل ولا قيم حقول تُرسل أبداً (حدّد واسأل يرسل وصفاً قصيراً منقّى). */
(function () {
  'use strict';
  if (window.__ttaAI) return; window.__ttaAI = 1;
  var LANG = 'ar'; try { LANG = localStorage.getItem('tta_lang') || 'ar'; } catch (e) {}
  var EN = LANG !== 'ar';
  var T = EN ? {
    name: 'Smart Assistant', short: 'Assistant', title: 'Transparent TA Assistant', sub: 'Ask me anything about using the platform', new: 'New chat', hist: 'History', close: 'Close',
    ph: 'Type your question…', send: 'Send', stop: 'Stop', pick: 'Select the problem', pickOn: 'Click the element you have a problem with', attach: 'Attach image', style: 'Answer style', langs: 'Reply language',
    auto: 'Auto', thinking: 'Working…', retry: 'Retry', copy: 'Copy', copied: 'Copied', up: 'Helpful', down: 'Not helpful', report: 'Report an error', src: 'Source', ticket: 'Create a support ticket',
    offline: 'Could not reach the server.', cancel: 'Cancel', ask: 'Ask the assistant', selected: 'Selected element', problem: 'Describe the problem (optional)', del: 'Delete', delAll: 'Delete all',
    empty: 'No conversations yet.', mdl: 'Language model', kb: 'Direct knowledge mode', maint: 'Maintenance', sendT: 'Send ticket', subj: 'Subject', body: 'Details', created: 'Ticket created',
    loginT: 'Sign in to create a ticket.', run: 'Run', done: 'Done', why: 'What went wrong?', r_inaccurate: 'Inaccurate', r_unclear: 'Unclear', r_bad_link: 'Link broken', r_not_understood: 'Did not understand',
    r_too_long: 'Too long', r_too_short: 'Too short', r_other: 'Other', hide: 'Hide sensitive data (passwords, codes) before sending screenshots.', conf: 'Confirm', help: ['What does it do?', 'How do I use it?', 'Why is it not working?', 'Step by step', 'What does this message mean?', 'What should I do now?'],
    go: 'Open', noimg: 'Image analysis is not enabled.', toolong: 'Image too large (max 3MB after compression).', novis: 'Note: image analysis is not enabled on the server.', maxi: 'Max %n images per message.', badtype: 'Unsupported type (PNG, JPG, WEBP only)', badimg: 'Could not read the image (corrupt?)', reported: 'Thanks — reported.', myq: 'Open support page'
  } : {
    name: 'مساعد المنصة الذكي', short: 'المساعد', title: 'مساعد Transparent TA', sub: 'اسألني عن أي شيء يخص استخدام المنصة', new: 'محادثة جديدة', hist: 'السجل', close: 'إغلاق',
    ph: 'اكتب سؤالك…', send: 'إرسال', stop: 'إيقاف', pick: 'حدّد المشكلة', pickOn: 'انقر على العنصر الذي تواجه مشكلة معه', attach: 'إرفاق صورة', style: 'نمط الإجابة', langs: 'لغة الرد',
    auto: 'تلقائي', thinking: 'جارٍ المعالجة…', retry: 'إعادة المحاولة', copy: 'نسخ', copied: 'تم النسخ', up: 'مفيدة', down: 'غير مفيدة', report: 'الإبلاغ عن خطأ', src: 'المصدر', ticket: 'إنشاء تذكرة دعم',
    offline: 'تعذّر الاتصال بالخادم.', cancel: 'إلغاء', ask: 'اسأل المساعد', selected: 'العنصر المحدد', problem: 'صف المشكلة (اختياري)', del: 'حذف', delAll: 'حذف الكل',
    empty: 'لا توجد محادثات بعد.', mdl: 'نموذج لغوي', kb: 'وضع المعرفة المباشرة', maint: 'صيانة', sendT: 'إرسال التذكرة', subj: 'العنوان', body: 'التفاصيل', created: 'تم إنشاء التذكرة',
    loginT: 'سجّل دخولك لإنشاء تذكرة.', run: 'تنفيذ', done: 'تم', why: 'ما المشكلة؟', r_inaccurate: 'غير دقيقة', r_unclear: 'غير واضحة', r_bad_link: 'الرابط لا يعمل', r_not_understood: 'لم يفهم السؤال',
    r_too_long: 'طويلة أكثر من اللازم', r_too_short: 'مختصرة أكثر من اللازم', r_other: 'سبب آخر', hide: 'أخفِ البيانات الحساسة (كلمات المرور والرموز) قبل إرسال لقطات الشاشة.', conf: 'تأكيد', help: ['ما وظيفة هذا العنصر؟', 'كيف أستخدمه؟', 'لماذا لا يعمل؟', 'اشرح لي خطوة بخطوة', 'ما سبب ظهور هذه الرسالة؟', 'ما الإجراء الصحيح الآن؟'],
    go: 'افتح', noimg: 'تحليل الصور غير مفعّل.', toolong: 'الصورة كبيرة جداً (الحد بعد الضغط 3MB).', novis: 'تنبيه: تحليل الصور غير مفعّل على الخادم حالياً.', maxi: 'الحد الأقصى %n صور في الرسالة.', badtype: 'نوع غير مدعوم (المسموح PNG وJPG وWEBP)', badimg: 'تعذّر قراءة الصورة (ملف تالف؟)', reported: 'شكراً، تم الإبلاغ.', myq: 'افتح صفحة الدعم'
  };
  var STY = { short: 'مختصر', detailed: 'تفصيلي', steps: 'خطوة بخطوة', beginner: 'للمبتدئين', technical: 'تقني', compare: 'مقارنة', checklist: 'قائمة تحقق', solve: 'حل مشكلة', exec: 'ملخص تنفيذي' };
  var MAXI = 3, CFG = null, CONV = '', BUSY = false, CTRL = null, IMGS = [], HIST = [], LAST_Q = '', ELEM = null;
  try { CONV = sessionStorage.getItem('tta_ai_conv') || ''; } catch (e) {}
  var tok = function () { try { return localStorage.getItem('tta_token') || ''; } catch (e) { return ''; } };

  function h(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
  function api(path, opt) {
    opt = opt || {}; var hd = { 'Content-Type': 'application/json' }; if (tok()) hd.Authorization = 'Bearer ' + tok();
    return fetch(path, { method: opt.method || 'GET', headers: hd, body: opt.body ? JSON.stringify(opt.body) : undefined, signal: opt.signal }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { if (!r.ok) { var e = new Error(typeof d.detail === 'string' ? d.detail : T.offline); e.status = r.status; throw e; } return d; });
    });
  }
  var ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/><path d="M19 15l.8 1.9 1.9.8-1.9.8L19 20.4l-.8-1.9-1.9-.8 1.9-.8z"/></svg>';

  /* عرض آمن: نهرب كل شيء ثم نطبّق **غامق** وقوائم فقط */
  function render(box, text) {
    var lines = String(text || '').split('\n'), ul = null, ol = null;
    function inline(el, s) { s.split(/(\*\*[^*]+\*\*)/).forEach(function (p) { if (/^\*\*[^*]+\*\*$/.test(p)) { el.appendChild(h('b', '', p.slice(2, -2))); } else if (p) el.appendChild(document.createTextNode(p)); }); }
    lines.forEach(function (ln) {
      var t = ln.trim(); if (!t) { ul = ol = null; return; }
      var m = t.match(/^(?:[•\-]|☐)\s+(.*)$/), n = t.match(/^(\d+)[)\.]\s+(.*)$/);
      if (m) { if (!ul) { ul = h('ul'); box.appendChild(ul); } ol = null; var li = h('li'); inline(li, (t[0] === '☐' ? '☐ ' : '') + m[1]); ul.appendChild(li); }
      else if (n) { if (!ol) { ol = h('ol'); box.appendChild(ol); } ul = null; var l2 = h('li'); inline(l2, n[2]); ol.appendChild(l2); }
      else { ul = ol = null; var p = h('p'); inline(p, t); box.appendChild(p); }
    });
  }

  var P, MS, TA, SEND, STYSEL, LANGSEL, PICK, ATT, FILE, STAT, HISTBOX, NOTE, IMGBOX, BTN;
  function build() {
    P = h('div', 'ai-p'); P.setAttribute('role', 'dialog'); P.setAttribute('aria-label', T.title); P.setAttribute('data-no-i18n', ''); P.dir = EN ? 'ltr' : 'rtl';
    var hd = h('div', 'ai-h'); var bot = h('img', 'ai-bot'); bot.src = '/static/img/ai-bot.webp'; bot.alt = ''; bot.width = bot.height = 40; hd.appendChild(bot); var tt = h('div', 'ai-t'); tt.appendChild(h('b', '', T.title)); tt.appendChild(h('small', '', T.sub)); hd.appendChild(tt);
    function ib(sym, label, fn) { var b = h('button', 'ai-ib', sym); b.type = 'button'; b.setAttribute('aria-label', label); b.title = label; b.onclick = fn; return b; }
    hd.appendChild(ib('＋', T.new, newChat)); var hb = ib('☰', T.hist, openHist); hb.id = 'ai-hb'; hd.appendChild(hb); hd.appendChild(ib('✕', T.close, close)); P.appendChild(hd);
    STAT = h('div', 'ai-st'); P.appendChild(STAT);
    var tl = h('div', 'ai-tools');
    STYSEL = h('select'); STYSEL.setAttribute('aria-label', T.style); tl.appendChild(STYSEL);
    LANGSEL = h('select'); LANGSEL.setAttribute('aria-label', T.langs); [['', T.auto], ['ar', 'العربية'], ['en', 'English']].forEach(function (o) { var op = h('option', '', o[1]); op.value = o[0]; LANGSEL.appendChild(op); }); tl.appendChild(LANGSEL);
    PICK = h('button', '', '◎ ' + T.pick); PICK.type = 'button'; PICK.onclick = startPick; tl.appendChild(PICK);
        FILE = h('input'); FILE.type = 'file'; FILE.accept = 'image/png,image/jpeg,image/webp'; FILE.multiple = true; FILE.hidden = true; FILE.onchange = function () { addFiles(FILE.files); FILE.value = ''; }; tl.appendChild(FILE); P.appendChild(tl);
    MS = h('div', 'ai-m'); MS.setAttribute('role', 'log'); MS.setAttribute('aria-live', 'polite'); P.appendChild(MS);
    var c = h('div', 'ai-c'); IMGBOX = h('div', 'ai-img'); IMGBOX.style.display = 'none'; c.appendChild(IMGBOX);
    var inr = h('div', 'ai-in'); TA = h('textarea'); TA.rows = 1; TA.placeholder = T.ph; TA.setAttribute('aria-label', T.ph); TA.maxLength = 1500;
    TA.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } };
    TA.oninput = function () { TA.style.height = 'auto'; TA.style.height = Math.min(TA.scrollHeight, 140) + 'px'; };
    SEND = h('button', 'ai-send', EN ? '➤' : '➤'); SEND.type = 'button'; SEND.setAttribute('aria-label', T.send); SEND.onclick = function () { if (BUSY && CTRL) CTRL.abort(); else submit(); };
    ATT = h('button', 'ai-att', '📎'); ATT.type = 'button'; ATT.setAttribute('aria-label', T.attach); ATT.title = T.attach; ATT.onclick = function () { FILE.click(); }; inr.appendChild(ATT); inr.appendChild(TA); inr.appendChild(SEND);
    TA.addEventListener('paste', function (e) { var fs = e.clipboardData && e.clipboardData.files; if (fs && fs.length) { e.preventDefault(); addFiles(fs); } });
    P.addEventListener('dragover', function (e) { if (e.dataTransfer && [].indexOf.call(e.dataTransfer.types || [], 'Files') > -1) { e.preventDefault(); P.classList.add('drop'); } });
    P.addEventListener('dragleave', function (e) { if (e.target === P) P.classList.remove('drop'); });
    P.addEventListener('drop', function (e) { P.classList.remove('drop'); if (e.dataTransfer && e.dataTransfer.files.length) { e.preventDefault(); addFiles(e.dataTransfer.files); } }); c.appendChild(inr); NOTE = h('div', 'ai-note', T.hide); c.appendChild(NOTE); P.appendChild(c);
    HISTBOX = h('div', 'ai-hist'); P.appendChild(HISTBOX);
    P.addEventListener('keydown', function (e) { if (e.key === 'Escape') { if (HISTBOX.classList.contains('open')) HISTBOX.classList.remove('open'); else close(); } });
    document.body.appendChild(P);
  }

  function status() {
    STAT.textContent = ''; if (!CFG) return;
    var a = h('span', 'ai-chip', CFG.mode === 'llm' ? T.mdl : T.kb); STAT.appendChild(a);
    if (CFG.maintenance) STAT.appendChild(h('span', 'ai-chip warn', T.maint));
    STAT.appendChild(h('span', '', (EN ? 'Role: ' : 'الدور: ') + (CFG.role_ar || '')));
  }
  function loadCfg() {
    return api('/api/assistant/config').then(function (c) {
      CFG = c; STYSEL.textContent = '';
      Object.keys(c.styles).forEach(function (k) { var o = h('option', '', EN ? c.styles[k].en : c.styles[k].ar); o.value = k; if (k === c.default_style) o.selected = true; STYSEL.appendChild(o); });
      ATT.style.display = c.images ? '' : 'none'; MAXI = c.max_images || 3; document.getElementById('ai-hb').style.display = c.logged_in ? '' : 'none'; status();
      if (!c.enabled) { MS.textContent = ''; var b = h('div', 'ai-b a'); b.textContent = c.maintenance ? (EN ? 'The assistant is under maintenance.' : 'المساعد في وضع الصيانة حالياً.') : (EN ? 'The assistant is currently unavailable.' : 'المساعد غير متاح حالياً.'); MS.appendChild(b); TA.disabled = SEND.disabled = true; }
    });
  }
  function welcome() {
    MS.textContent = ''; var b = h('div', 'ai-b a'); b.textContent = CFG.welcome[EN ? 'en' : 'ar']; MS.appendChild(b);
    var s = h('div', 'ai-sug'); (CFG.suggest || []).forEach(function (q) { var x = h('button', '', q); x.type = 'button'; x.onclick = function () { TA.value = q; submit(); }; s.appendChild(x); }); MS.appendChild(s);
  }
  function scroll() { MS.scrollTop = MS.scrollHeight; }
  function userBubble(t, extra) { var b = h('div', 'ai-b u'); b.textContent = t; if (extra) { b.appendChild(h('div', 'ai-note', extra)); b.lastChild.style.color = '#fff'; b.lastChild.style.opacity = '.85'; } MS.appendChild(b); scroll(); }

  function botBubble(d, retryFn) {
    var b = h('div', 'ai-b a'); render(b, d.text);
    if (d.sources && d.sources.length) b.appendChild(h('div', 'ai-src', T.src + (EN ? ': ' : ': ') + d.sources.map(function (s) { return s.title; }).join(' • ')));
    var row = h('div', 'ai-row');
    (d.links || []).forEach(function (l) { var a = h('a', 'ai-lk', T.go + ' «' + l.label + '»'); a.href = l.url; a.title = l.where + (l.login ? (EN ? ' — requires sign-in' : ' — يتطلب تسجيل دخول') : ''); row.appendChild(a); });
    (d.actions || []).forEach(function (a) { row.appendChild(actionBtn(a)); });
    if (d.unanswered || d.llm_failed || (d.actions || []).length) row.appendChild(ticketBtn(d));
    if (row.childNodes.length) b.appendChild(row);
    var fb = h('div', 'ai-row');
    var cp = h('button', 'ai-sm', '⧉'); cp.type = 'button'; cp.title = T.copy; cp.setAttribute('aria-label', T.copy); cp.onclick = function () { (navigator.clipboard ? navigator.clipboard.writeText(d.text) : Promise.reject()).then(function () { cp.textContent = '✓'; setTimeout(function () { cp.textContent = '⧉'; }, 1200); }, function () {}); }; fb.appendChild(cp);
    if (d.msg_id) {
      var up = h('button', 'ai-sm', '👍'), dn = h('button', 'ai-sm', '👎'), rp = h('button', 'ai-sm', '⚑');
      [up, dn, rp].forEach(function (x) { x.type = 'button'; }); up.title = up.ariaLabel = T.up; dn.title = T.down; rp.title = T.report;
      up.setAttribute('aria-label', T.up); dn.setAttribute('aria-label', T.down); rp.setAttribute('aria-label', T.report);
      up.onclick = function () { api('/api/assistant/feedback', { method: 'POST', body: { msg_id: d.msg_id, value: 1 } }).then(function () { up.classList.add('on'); dn.classList.remove('on'); }); };
      dn.onclick = function () { reasonPicker(b, d.msg_id, dn, up); };
      rp.onclick = function () { var n = window.prompt(T.report + ' — ' + (EN ? 'what is wrong?' : 'ما الخطأ؟'), ''); if (n === null) return; api('/api/assistant/feedback', { method: 'POST', body: { msg_id: d.msg_id, value: -1, reason: 'inaccurate', report: true, note: n } }).then(function () { rp.classList.add('on'); toast(T.reported); }); };
      fb.appendChild(up); fb.appendChild(dn); fb.appendChild(rp);
    }
    if (retryFn) { var rt = h('button', 'ai-act', '↻ ' + T.retry); rt.type = 'button'; rt.onclick = retryFn; fb.appendChild(rt); }
    b.appendChild(fb); MS.appendChild(b); scroll(); return b;
  }
  function toast(m) { if (window.toast) window.toast(m); }
  function reasonPicker(b, id, dn, up) {
    var w = h('div', 'ai-form'); w.appendChild(h('b', '', T.why)); var s = h('select');
    ['inaccurate', 'unclear', 'bad_link', 'not_understood', 'too_long', 'too_short', 'other'].forEach(function (r) { var o = h('option', '', T['r_' + r]); o.value = r; s.appendChild(o); }); w.appendChild(s);
    var ok = h('button', 'ai-act ai-pri', T.conf); ok.type = 'button'; ok.onclick = function () { api('/api/assistant/feedback', { method: 'POST', body: { msg_id: id, value: -1, reason: s.value } }).then(function () { dn.classList.add('on'); up.classList.remove('on'); w.remove(); }); };
    w.appendChild(ok); b.appendChild(w);
  }

  function actionBtn(a) {
    var x = h('button', 'ai-act'); x.type = 'button'; x.appendChild(document.createTextNode('🛠 ' + (EN ? a.label_en : a.label))); x.appendChild(h('small', '', a.desc));
    x.onclick = function () {
      if (!window.confirm((EN ? a.label_en : a.label) + '\n\n' + a.desc)) return;     // موافقة صريحة
      x.disabled = true;
      if (a.runs === 'client' && !a.token) return clientAct('clear_cache_reload');
      api(`/api/assistant/actions/${encodeURIComponent(a.token)}/run`, { method: 'POST' }).then(function (r) {
        x.textContent = '✓ ' + T.done;
        if (r.facts) botBubble({ text: r.facts.map(function (f) { return '• ' + f; }).join('\n') });
        if (r.message) botBubble({ text: r.message });
        if (r.client) clientAct(r.client);
      }, function (e) { x.disabled = false; botBubble({ text: e.message }); });
    };
    return x;
  }
  function clientAct(k) {
    if (k === 'logout') { try { localStorage.removeItem('tta_token'); } catch (e) {} location.href = '/login'; return; }
    var p = [];
    if (navigator.serviceWorker && navigator.serviceWorker.getRegistrations) p.push(navigator.serviceWorker.getRegistrations().then(function (rs) { return Promise.all(rs.map(function (r) { return r.unregister(); })); }));
    if (window.caches && caches.keys) p.push(caches.keys().then(function (ks) { return Promise.all(ks.map(function (x) { return caches.delete(x); })); }));
    Promise.all(p).catch(function () {}).then(function () { location.reload(); });
  }
  function ticketBtn(d) {
    var x = h('button', 'ai-act', '🎫 ' + T.ticket); x.type = 'button';
    x.onclick = function () {
      if (!CFG.logged_in) { botBubble({ text: T.loginT }); return; }
      if (x.nextSibling && x.nextSibling.className === 'ai-form') return;
      var f = h('div', 'ai-form'), s = h('input'), b = h('textarea'), c = h('select');
      s.value = (LAST_Q || '').slice(0, 100); s.maxLength = 160; s.setAttribute('aria-label', T.subj);
      b.value = (EN ? 'Problem: ' : 'المشكلة: ') + LAST_Q + '\n' + (EN ? 'Page: ' : 'الصفحة: ') + location.pathname + location.hash + '\n' + (EN ? 'Tried: ' : 'ما جرّبته: ') + '' ; b.setAttribute('aria-label', T.body); b.maxLength = 1900;
      [['other', EN ? 'Other' : 'أخرى'], ['bug', EN ? 'Bug' : 'خطأ'], ['account', EN ? 'Account' : 'حساب'], ['quiz', EN ? 'Quiz' : 'كويز'], ['attendance', EN ? 'Attendance' : 'تحضير'], ['billing', EN ? 'Billing' : 'فوترة']].forEach(function (o) { var op = h('option', '', o[1]); op.value = o[0]; c.appendChild(op); });
      var go = h('button', 'ai-act ai-pri', T.sendT); go.type = 'button'; var cn = h('button', 'ai-act ai-sec', T.cancel); cn.type = 'button'; cn.onclick = function () { f.remove(); };
      go.onclick = function () { go.disabled = true; api('/api/assistant/ticket', { method: 'POST', body: { conv: CONV, subject: s.value, body: b.value, category: c.value } }).then(function (r) { f.remove(); botBubble({ text: T.created + ': ' + r.ref, links: [{ label: T.myq, url: r.url, where: '', login: true }] }); }, function (e) { go.disabled = false; botBubble({ text: e.message }); }); };
      var r = h('div', 'ai-row'); r.appendChild(go); r.appendChild(cn); [s, b, c, r].forEach(function (e) { f.appendChild(e); }); x.parentNode.insertBefore(f, x.nextSibling);
    };
    return x;
  }

  function submit(auto) {
    if (BUSY) return; var q = TA.value.trim(); if (!q && !IMGS.length) return; if (!q) q = EN ? 'Please look at this image.' : 'انظر إلى هذه الصورة.';
    LAST_Q = q; TA.value = ''; TA.style.height = 'auto'; var sug = MS.querySelector('.ai-sug'); if (sug) sug.remove();
    var el = ELEM, img = IMGS.map(function (x) { return x.b64; }); ELEM = null; var cnt = img.length;
    userBubble(q, el ? (T.selected + ': ' + (el.label || el.tag)) : (cnt ? '🖼 ×' + cnt : null)); send({ text: q, element: el, images: img });
  }
  function send(p) {
    BUSY = true; SEND.textContent = '■'; SEND.setAttribute('aria-label', T.stop); CTRL = new AbortController();
    var ty = h('div', 'ai-typing', T.thinking); MS.appendChild(ty); scroll();
    var body = { text: p.text, conv: CONV, style: STYSEL.value, lang: LANGSEL.value, page: location.pathname + location.hash, element: p.element || undefined, images: (p.images || []).map(function (b) { return { b64: b }; }) };
    api('/api/assistant/chat', { method: 'POST', body: body, signal: CTRL.signal }).then(function (d) {
      ty.remove(); if (d.conv) { CONV = d.conv; try { sessionStorage.setItem('tta_ai_conv', CONV); } catch (e) {} } clearImgs(); botBubble(d);
    }).catch(function (e) {
      ty.remove(); if (e.name === 'AbortError') { botBubble({ text: EN ? 'Stopped.' : 'تم الإيقاف.' }); return; }
      botBubble({ text: e.message || T.offline }, function () { send(p); });
    }).then(function () { BUSY = false; SEND.textContent = '➤'; SEND.setAttribute('aria-label', T.send); CTRL = null; });
  }
  function kb(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + 'MB' : Math.max(1, Math.round(n / 1024)) + 'KB'; }
  function clearImgs() { IMGS = []; drawImgs(); }
  function drawImgs() {
    IMGBOX.textContent = ''; if (!IMGS.length) { IMGBOX.style.display = 'none'; return; }
    IMGS.forEach(function (m, i) {
      var w = h('div', 'ai-th'), im = h('img'); im.src = m.url; im.alt = ''; w.appendChild(im); w.appendChild(h('span', '', m.name.slice(0, 18) + ' · ' + kb(m.size)));
      var x = h('button', 'ai-sm', '✕'); x.type = 'button'; x.setAttribute('aria-label', T.cancel); x.onclick = function () { IMGS.splice(i, 1); drawImgs(); }; w.appendChild(x); IMGBOX.appendChild(w);
    });
    if (CFG && !CFG.vision) IMGBOX.appendChild(h('span', 'ai-note', T.novis)); IMGBOX.style.display = 'flex';
  }
  function shrink(f) {                                      // تصغير لأقصى 1600px وإعادة ترميز JPEG: يحفظ وضوح النص ويقلل الحجم ويزيل بيانات EXIF
    return new Promise(function (ok, bad) {
      var u = URL.createObjectURL(f), im = new Image();
      im.onload = function () {
        var k = Math.min(1, 1600 / Math.max(im.width, im.height)), c = document.createElement('canvas'); c.width = Math.max(1, Math.round(im.width * k)); c.height = Math.max(1, Math.round(im.height * k));
        var cx = c.getContext('2d'); cx.fillStyle = '#fff'; cx.fillRect(0, 0, c.width, c.height); cx.drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(u);
        var d = c.toDataURL('image/jpeg', 0.88); ok({ b64: d.slice(d.indexOf(',') + 1), url: d, size: Math.round(d.length * 0.75) });
      };
      im.onerror = function () { URL.revokeObjectURL(u); bad(); }; im.src = u;
    });
  }
  function addFiles(fl) {
    var list = [].slice.call(fl || []), left = MAXI - IMGS.length;
    if (!list.length) return; if (left <= 0) { botBubble({ text: T.maxi.replace('%n', MAXI) }); return; }
    list.slice(0, left).forEach(function (f) {
      if (!/^image\/(png|jpeg|webp)$/.test(f.type)) { botBubble({ text: T.badtype + ': ' + f.name }); return; }
      if (f.size > 15000000) { botBubble({ text: T.toolong }); return; }
      shrink(f).then(function (m) { if (m.size > 3000000) { botBubble({ text: T.toolong }); return; } m.name = f.name || 'image'; IMGS.push(m); drawImgs(); })
        .catch(function () { botBubble({ text: T.badimg + ': ' + f.name }); });
    });
    if (list.length > left) botBubble({ text: T.maxi.replace('%n', MAXI) });
  }
  function newChat() { CONV = ''; try { sessionStorage.removeItem('tta_ai_conv'); } catch (e) {} clearImgs(); if (CFG) welcome(); }
  function openHist() {
    HISTBOX.textContent = ''; HISTBOX.classList.add('open'); var hd = h('div', 'ai-h'); var t = h('div', 'ai-t'); t.appendChild(h('b', '', T.hist)); hd.appendChild(t);
    var cb = h('button', 'ai-ib', '✕'); cb.type = 'button'; cb.setAttribute('aria-label', T.close); cb.onclick = function () { HISTBOX.classList.remove('open'); }; hd.appendChild(cb); HISTBOX.appendChild(hd);
    var m = h('div', 'ai-m'); HISTBOX.appendChild(m);
    api('/api/assistant/convs').then(function (rows) {
      if (!rows.length) { m.appendChild(h('div', 'ai-note', T.empty)); return; }
      rows.forEach(function (c) {
        var r = h('div', 'ai-hi'), o = h('button', 'o', c.title + ' · ' + c.at); o.type = 'button'; o.onclick = function () { loadConv(c.uid); }; var d = h('button', 'ai-sm', '🗑'); d.type = 'button'; d.setAttribute('aria-label', T.del);
        d.onclick = function () { api(`/api/assistant/convs/${c.uid}`, { method: 'DELETE' }).then(function () { r.remove(); if (CONV === c.uid) newChat(); }); }; r.appendChild(o); r.appendChild(d); m.appendChild(r);
      });
      var da = h('button', 'ai-act', T.delAll); da.type = 'button'; da.onclick = function () { if (window.confirm(T.delAll + '?')) api('/api/assistant/convs', { method: 'DELETE' }).then(function () { newChat(); HISTBOX.classList.remove('open'); }); }; m.appendChild(da);
    });
  }
  function loadConv(uid) {
    api(`/api/assistant/convs/${uid}`).then(function (c) {
      CONV = c.uid; try { sessionStorage.setItem('tta_ai_conv', CONV); } catch (e) {} MS.textContent = ''; HISTBOX.classList.remove('open');
      c.msgs.forEach(function (m) { if (m.who === 'user') userBubble(m.text); else botBubble({ text: m.text, sources: (m.meta || {}).sources, links: (m.meta || {}).links }); });
    });
  }

  /* ───── حدّد المشكلة واسأل المساعد ───── */
  var HL, BAR, PICKING = false;
  function labelOf(el) {
    var t = el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || '';
    if (!t && el.id) { var l = document.querySelector('label[for="' + (window.CSS && CSS.escape ? CSS.escape(el.id) : el.id) + '"]'); if (l) t = l.textContent; }
    var tag = el.tagName.toLowerCase(), isField = /^(input|textarea|select)$/.test(tag);
    if (!t && !isField && !el.closest('td,th') && el.textContent && el.textContent.length <= 120 && !el.querySelector('input,textarea,select')) t = el.textContent;
    return String(t || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  }
  function describe(el) {
    var tag = el.tagName.toLowerCase(), sec = el.closest('.card,section,form,.banner,.modal,dialog'), hd = sec && sec.querySelector('h1,h2,h3,h4');
    var st = []; if (el.disabled) st.push('disabled'); if (el.getAttribute('aria-expanded')) st.push('expanded=' + el.getAttribute('aria-expanded')); if (el.getAttribute('aria-disabled') === 'true') st.push('disabled');
    return { page: location.pathname + location.hash, tag: tag, type: el.getAttribute('type') || '', label: labelOf(el), section: hd ? hd.textContent.replace(/\s+/g, ' ').trim().slice(0, 80) : '', role_attr: el.getAttribute('role') || '', cid: el.getAttribute('data-a') || (el.id && !/\d{4,}/.test(el.id) ? el.id : ''), state: st.join(',') };
  }
  function inUI(t) { return t && t.closest && (t.closest('.ai-p') || t.closest('.ai-bar') || t.closest('.ai-btn') || t.closest('.ai-hl')); }
  function startPick() {
    if (PICKING) return stopPick(); PICKING = true; PICK.classList.add('on'); close(true); document.body.classList.add('ai-pick');
    HL = h('div', 'ai-hl'); HL.style.display = 'none'; document.body.appendChild(HL);
    BAR = h('div', 'ai-bar'); BAR.setAttribute('role', 'status'); BAR.setAttribute('data-no-i18n', ''); BAR.appendChild(h('b', '', T.pickOn)); var cn = h('button', 'ai-act ai-sec', '✕ ' + T.cancel); cn.type = 'button'; cn.onclick = stopPick; BAR.appendChild(cn); document.body.appendChild(BAR);
    document.addEventListener('mousemove', mv, true); document.addEventListener('click', pk, true); document.addEventListener('touchend', tp, { capture: true, passive: false }); document.addEventListener('keydown', kd, true);
  }
  function stopPick() {
    PICKING = false; if (PICK) PICK.classList.remove('on'); document.body.classList.remove('ai-pick');
    [HL, BAR].forEach(function (e) { if (e) e.remove(); }); HL = BAR = null;
    document.removeEventListener('mousemove', mv, true); document.removeEventListener('click', pk, true); document.removeEventListener('touchend', tp, true); document.removeEventListener('keydown', kd, true);
  }
  function box(el) { var r = el.getBoundingClientRect(); HL.style.display = 'block'; HL.style.left = r.left - 3 + 'px'; HL.style.top = r.top - 3 + 'px'; HL.style.width = r.width + 6 + 'px'; HL.style.height = r.height + 6 + 'px'; }
  function ok(t) { return t && t.nodeType === 1 && t !== document.body && t !== document.documentElement && !inUI(t); }
  function mv(e) { if (ok(e.target)) box(e.target); }
  function kd(e) { if (e.key === 'Escape') { stopPick(); return; } if ((e.key === 'Enter' || e.key === ' ') && ok(document.activeElement) && !HL.dataset.locked) { e.preventDefault(); e.stopPropagation(); choose(document.activeElement); } }
  function pk(e) { if (inUI(e.target)) return; if (!ok(e.target)) return; e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); choose(e.target); }
  function tp(e) { var t = e.changedTouches && document.elementFromPoint(e.changedTouches[0].clientX, e.changedTouches[0].clientY); if (inUI(t) || !ok(t)) return; e.preventDefault(); e.stopPropagation(); choose(t); }
  function choose(el) {
    var d = describe(el); box(el); HL.dataset.locked = '1';
    ['mousemove', 'click'].forEach(function (n) { document.removeEventListener(n, n === 'click' ? pk : mv, true); });
    BAR.textContent = ''; BAR.appendChild(h('b', '', T.selected)); BAR.appendChild(h('div', 'ai-el', '‹' + d.tag + (d.type ? ':' + d.type : '') + '› ' + (d.label || '—') + (d.section ? ' — ' + d.section : '')));
    var ta = h('textarea'); ta.placeholder = T.problem; ta.maxLength = 500; ta.setAttribute('aria-label', T.problem); BAR.appendChild(ta);
    var chips = h('div', 'ai-row'); T.help.forEach(function (x) { var c = h('button', 'ai-sm', x); c.type = 'button'; c.style.padding = '0 10px'; c.onclick = function () { ta.value = x; }; chips.appendChild(c); }); BAR.appendChild(chips);
    var r = h('div', 'ai-row'), go = h('button', 'ai-act ai-pri', T.ask), cn = h('button', 'ai-act ai-sec', T.cancel); go.type = cn.type = 'button';
    go.onclick = function () { stopPick(); ELEM = d; open(); TA.value = ta.value.trim() || (EN ? 'What is this element and how do I use it?' : 'ما وظيفة هذا العنصر وكيف أستخدمه؟'); submit(); };
    cn.onclick = stopPick; r.appendChild(go); r.appendChild(cn); BAR.appendChild(r); setTimeout(function () { ta.focus(); }, 30);
  }

  function open() { if (!P) init2(); P.classList.add('open'); if (BTN) BTN.setAttribute('aria-expanded', 'true'); setTimeout(function () { TA.focus(); }, 50); }
  function close(keepPick) { if (!P) return; P.classList.remove('open'); if (BTN) { BTN.setAttribute('aria-expanded', 'false'); if (keepPick !== true) BTN.focus(); } }
  var INIT = false;
  function init2() {
    if (INIT) return; INIT = true; build();
    loadCfg().then(function () { if (CFG.enabled) { if (CONV && CFG.logged_in) { api(`/api/assistant/convs/${CONV}`).then(function (c) { MS.textContent = ''; c.msgs.forEach(function (m) { if (m.who === 'user') userBubble(m.text); else botBubble({ text: m.text, sources: (m.meta || {}).sources, links: (m.meta || {}).links }); }); }, function () { CONV = ''; welcome(); }); } else welcome(); } }, function () { botBubble({ text: T.offline }); });
  }
  function mount() {
    BTN = h('button', 'ai-btn'); BTN.type = 'button'; BTN.setAttribute('data-no-i18n', ''); BTN.setAttribute('aria-haspopup', 'dialog'); BTN.setAttribute('aria-expanded', 'false'); BTN.setAttribute('aria-label', T.name);
    BTN.innerHTML = ICON + '<span class="ai-l"></span><span class="ai-s"></span>'; BTN.querySelector('.ai-l').textContent = T.name; BTN.querySelector('.ai-s').textContent = T.short; BTN.onclick = function () { P && P.classList.contains('open') ? close() : open(); };
    var host = document.querySelector('.lang-float');
    if (host) { host.classList.add('ai-host'); host.insertBefore(BTN, host.firstChild); }
    else { var slot = document.querySelector('[data-lang-switch]'); if (slot && slot.parentNode) slot.parentNode.insertBefore(BTN, slot); else { var f = h('div', 'ai-float'); f.setAttribute('data-no-i18n', ''); f.appendChild(BTN); document.body.appendChild(f); } }
  }
  window.TTA_ASSISTANT = { open: open, close: close, ask: function (t) { open(); var n = 0, w = setInterval(function () { if (CFG && CFG.enabled) { clearInterval(w); TA.value = t; submit(); } else if (++n > 40) clearInterval(w); }, 150); }, clientAct: clientAct };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();
