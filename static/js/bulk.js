/* معالج «إضافة الطلاب بالاسم فقط» + بيانات الدخول (تنزيل/مشاركة). يعمل في /admin و/org.
   BULK.open({ batches:[[id,name]], units:[unit], inst:bool })  |  BULK.reissue(ids)  */
const BULK = (function () {
  'use strict';
  const FMT = { pdf: 'PDF', xlsx: 'Excel (XLSX)', csv: 'CSV', txt: 'نص (TXT)', docx: 'Word (DOCX)' };
  const MODES = {
    auto: ['تلقائي', 'اسم مستخدم فريد قصير لكل طالب يُولَّد فوراً (مثل s7k3m9q2). الأسرع، ولا يعتمد على الاسم.'],
    name: ['حسب الاسم', 'يُشتق من اسم الطالب بحروف لاتينية (مثل mohammed.alomrani). يبقى الاسم الأصلي كما كتبته، ويُضاف رقم عند التشابه.'],
    prefix: ['بادئة مخصصة', 'بادئة تختارها (مثل رمز المقرر cs101) ثم رقم تسلسلي: cs10101، cs10102…'],
    manual: ['يدوي', 'تكتب اسم مستخدم لكل طالب بنفسك، ويُتحقق من تفرده وصلاحيته قبل الإنشاء.'],
  };
  const SORTS = [['input', 'ترتيب الإدخال'], ['alpha', 'أبجدي (أ ← ي)'], ['alpha_desc', 'أبجدي تنازلي'], ['username', 'حسب اسم المستخدم']];
  const CH = { sent: 'قُبلت للإرسال', failed: 'فشل', action: 'يتطلب إجراء', pending: 'قيد الإرسال' };
  let W = null;
  const sv = (d, x = '') => `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${x}>${d}</svg>`;
  const I = {
    adduser: sv('<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6.5 7-6.5s7 2.5 7 6.5M19 8v6M16 11h6"/>'),
    users: sv('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.7-6 6.5-6s6.5 2.4 6.5 6M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.4c2.2.6 3.5 2.4 3.5 5.6"/>'),
    kbd: sv('<rect x="2" y="6" width="20" height="12" rx="2.5"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>'),
    xls: sv('<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 8l8 8M16 8l-8 8"/>'),
    clip: sv('<rect x="5" y="4" width="14" height="17" rx="2.5"/><path d="M9 4h6v3H9zM9 12h6M9 16h4"/>'),
    check: sv('<path d="M4 12.5l5 5L20 6.5"/>'),
    dl: sv('<path d="M12 3v12m0 0l-4.5-4.5M12 15l4.5-4.5M4 20h16"/>'),
    zip: sv('<path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/><path d="M12 10v5M10.5 11.5h3"/>'),
    file: sv('<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>'),
    link: sv('<path d="M10 14a4 4 0 0 0 5.6 0l3-3A4 4 0 0 0 13 5.4l-1 1M14 10a4 4 0 0 0-5.6 0l-3 3A4 4 0 0 0 11 18.6l1-1"/>'),
    wa: sv('<path d="M20 11.5A8 8 0 0 1 8.2 18.6L4 20l1.4-4A8 8 0 1 1 20 11.5z"/><path d="M9 9c0 3 3 6 6 6l1.2-1.4-2-1-1 .6c-1-.4-1.8-1.2-2.2-2.2l.6-1-1-2z"/>'),
    tg: sv('<path d="M21 4L3 11l6 2.2L11 20l3.2-4.2L19 19z"/><path d="M9 13.2L21 4"/>'),
    eye: sv('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),
    copy: sv('<rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>'),
    shield: sv('<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5L15.5 10"/>'),
    spark: sv('<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>'),
  };
  const FI = { pdf: 'PDF', xlsx: 'Excel', csv: 'CSV', txt: 'TXT', docx: 'Word' };
  const uid = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, '') : Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join(''));
  const norm = s => String(s || '').normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase();
  const names = () => W.rows.map(r => ({ name: r.name, username: r.username || '' }));
  const dupSet = () => { const seen = {}, d = new Set(); W.rows.forEach((r, i) => { const k = norm(r.name); if (!k) return; if (seen[k] !== undefined) d.add(i); else seen[k] = i; }); return d; };
  const kb = n => n < 1024 ? n + ' بايت' : n < 1048576 ? (n / 1024).toFixed(1) + ' ك.ب' : (n / 1048576).toFixed(1) + ' م.ب';
  const body = () => document.getElementById('bkw');
  const STEP_T = ['إدخال الطلاب', 'إعداد الحسابات', 'المراجعة', 'التحميل والمشاركة'];
  const steps = n => `<ol class="bk-steps" aria-label="خطوات">${STEP_T.map((t, i) => `<li class="${i + 1 === n ? 'on' : i + 1 < n ? 'done' : ''}"${i + 1 === n ? ' aria-current="step"' : ''}><span class="c">${i + 1 < n ? I.check : i + 1}</span><span class="t">${t}</span></li>`).join('')}</ol>`;

  async function open(ctx) {
    const cfg = await act(() => api('/api/bulk/config'));
    if (!cfg) return;
    W = { cfg, ctx: ctx || {}, step: 1, rows: [], mode: cfg.modes.includes('auto') ? 'auto' : cfg.modes[0], prefix: '', sort: 'input', batch: '', units: [], force: cfg.force_change, idem: uid(), res: null, sel: new Set(), fmt: cfg.formats[0] || 'pdf', scope: 'all', t0: 0 };
    W.d = modal('<div id="bkw"></div>', { title: 'إضافة الطلاب بالاسم فقط' });
    W.d.classList.add('bulk-modal');
    render();
  }

  function render() {
    const b = body(); if (!b) return;
    ({ 1: s1, 2: s2, 3: s3, 4: s4 })[W.step](b);
    const f = b.querySelector('#bkn'); if (f && W.step === 1) f.focus({ preventScroll: true });
  }
  const foot = (back, next, nextLabel, dis) => `<div class="bk-foot">${back ? `<button type="button" class="btn" data-a="bkback">رجوع</button>` : '<span></span>'}${next ? `<button type="button" class="btn pri" data-a="${next}"${dis ? ' disabled' : ''}>${nextLabel}</button>` : ''}</div>`;

  /* ───── 1) الأسماء ───── */
  function listHtml() {
    const d = dupSet();
    return W.rows.map((r, i) => `<li class="${d.has(i) ? 'dup' : ''}"><span class="bk-n">${i + 1}</span><input class="bk-ed" data-i="${i}" value="${esc(r.name)}" maxlength="120" aria-label="اسم الطالب ${i + 1}">${d.has(i) ? '<span class="bk-tag">اسم مكرر؟</span>' : ''}<button type="button" class="btn icon sm" data-a="bkdel" data-i="${i}" aria-label="حذف">${ic('x')}</button></li>`).join('');
  }
  function s1(b) {
    const c = W.ctx, tab = W.tab || 'type';
    const where = c.inst
      ? `<label for="bku">الوحدة / الفصل (اختر وحدة واحدة أو أكثر)</label><select id="bku" multiple size="4">${(c.units || []).map(x => `<option value="${x.id}"${W.units.includes(String(x.id)) ? ' selected' : ''}>${esc((x.kind_label ? x.kind_label + ': ' : '') + x.name)}</option>`).join('')}</select>`
      : `<label for="bkb">الدفعة / المجموعة (اختياري)</label><select id="bkb">${opts(W.cfg.batches, W.batch, 'بدون دفعة')}</select>`;
    const tabs = [['type', I.kbd, 'بالاسم فقط'], ['file', I.xls, 'ملف Excel / CSV'], ['paste', I.clip, 'قائمة منسوخة']]
      .map(([k, ic2, t]) => `<button type="button" role="tab" aria-selected="${k === tab}" class="bk-tab${k === tab ? ' on' : ''}" data-a="bktab" data-t="${k}">${ic2}<span>${t}</span></button>`).join('');
    const pane = tab === 'type'
      ? `<label for="bkn" class="sr">اسم الطالب</label><div class="bk-add"><input id="bkn" maxlength="120" autocomplete="off" enterkeyhint="next" placeholder="اكتب اسم الطالب بأي لغة ثم اضغط «التالي»"><button type="button" class="btn pri" data-a="bkadd">التالي ←</button></div><p class="muted bk-hint">اكتب الاسم فقط. نحن نولّد اسم المستخدم وكلمة المرور.</p>`
      : tab === 'file'
        ? `<label class="bk-drop" id="bkdrop" for="bkfile">${I.xls}<b>اسحب الملف هنا أو اضغط للاختيار</b><small>Excel (xlsx) أو CSV أو TXT. يؤخذ عمود الاسم (أو العمود الأول)، حتى 2 م.ب.</small><input id="bkfile" type="file" accept=".xlsx,.xlsm,.csv,.txt,text/csv,text/plain" hidden></label>`
        : `<textarea id="bkp" dir="auto" placeholder="محمد أحمد&#10;فاطمة علي&#10;Ahmed Ali"></textarea><button type="button" class="btn pri" data-a="bkpaste">إضافة القائمة</button><p class="muted bk-hint">اسم في كل سطر؛ يمكنك اللصق من Excel أو Word أو واتساب.</p>`;
    b.innerHTML = `<div class="bk-hero"><span class="bk-hero-i">${I.adduser}</span><div><h3>إضافة الطلاب بسهولة واحترافية</h3><p>أضف طلابك بالاسم فقط، وسنقوم بتوليد بيانات الدخول تلقائياً.</p></div></div>
      ${steps(1)}<div class="bk-card"><h4 class="bk-h">${I.users} طريقة الإضافة</h4><div class="bk-tabs" role="tablist">${tabs}</div><div class="bk-pane">${pane}</div><div class="bk-ctx">${where}</div></div>
      <div class="bk-count"><span id="bkc">${W.rows.length} طالب</span><span class="muted">${W.rows.length} / ${W.cfg.max}</span></div>
      <ol class="bk-list" id="bkl">${listHtml()}</ol>${foot(false, 'bknext', 'متابعة: إعداد الحسابات ←', !W.rows.length)}`;
  }
  ACT.bktab = d => { W.tab = d.t; render(); };
  async function readFile(f) {
    if (!f) return;
    if (f.size > 2 * 1048576) return toast('الملف أكبر من 2 م.ب', true);
    const buf = new Uint8Array(await f.arrayBuffer()); let bin = '';
    for (let i = 0; i < buf.length; i += 8192) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 8192));
    const r = await act(() => api('/api/bulk/parse', { method: 'POST', body: { name: f.name, data: btoa(bin) } })); if (!r) return;
    const n = addNames(r.names); toast(n ? `أُضيف ${n} اسماً من الملف` : 'لم يُعثر على أسماء في الملف', !n);
  }
  document.addEventListener('change', e => { if (W && e.target && e.target.id === 'bkfile') readFile(e.target.files[0]); });
  ['dragover', 'drop'].forEach(ev => document.addEventListener(ev, e => {
    const z = W && e.target.closest && e.target.closest('#bkdrop'); if (!z) return; e.preventDefault();
    if (ev === 'dragover') z.classList.add('over'); else { z.classList.remove('over'); readFile(e.dataTransfer.files[0]); }
  }));
  const refreshList = () => { const l = document.getElementById('bkl'); if (l) l.innerHTML = listHtml(); const c = document.getElementById('bkc'); if (c) { c.textContent = W.rows.length + ' طالب'; if (c.nextElementSibling) c.nextElementSibling.textContent = W.rows.length + ' / ' + W.cfg.max; } const n = document.querySelector('[data-a="bknext"]'); if (n) n.disabled = !W.rows.length; };
  function addNames(arr) {
    let added = 0, over = 0;
    arr.forEach(x => { const n = x.replace(/^\s*[\d\u0660-\u0669]{1,4}\s*[.\-)\]:،]\s+/, '').replace(/\s+/g, ' ').trim(); if (!n) return; if (W.rows.length >= W.cfg.max) { over++; return; } W.rows.push({ name: n, username: '' }); added++; });
    if (over) toast(`بلغتَ الحد الأقصى (${W.cfg.max}). لم تُضف ${over} اسماً`, true);
    refreshList(); return added;
  }
  ACT.bkadd = () => { const i = document.getElementById('bkn'); if (!i) return; if (!i.value.trim()) return i.focus(); addNames([i.value]); i.value = ''; i.focus(); const l = document.getElementById('bkl'); if (l) l.scrollTop = l.scrollHeight; };
  ACT.bkpaste = () => { const t = document.getElementById('bkp'); const n = addNames(t.value.split(/\r?\n|;/)); if (n) { t.value = ''; toast(`أُضيف ${n} اسماً`); } };
  ACT.bkdel = d => { W.rows.splice(+d.i, 1); refreshList(); };
  document.addEventListener('keydown', e => { if (W && e.target && e.target.id === 'bkn' && e.key === 'Enter') { e.preventDefault(); ACT.bkadd(); } });
  document.addEventListener('change', e => {
    if (!W || !e.target) return; const t = e.target;
    if (t.classList.contains('bk-ed')) { const v = t.value.replace(/\s+/g, ' ').trim(); if (!v) { W.rows.splice(+t.dataset.i, 1); refreshList(); } else { W.rows[+t.dataset.i].name = v; refreshList(); } }
    else if (t.classList.contains('bk-un-in')) W.rows[+t.dataset.i].username = t.value.trim().toLowerCase();
    else if (t.id === 'bkb') W.batch = t.value;
    else if (t.id === 'bku') W.units = Array.from(t.selectedOptions).map(o => o.value);
  });
  ACT.bknext = () => {
    if (!W.rows.length) return;
    if (W.ctx.inst && !W.units.length) { const u = document.getElementById('bku'); W.units = u ? Array.from(u.selectedOptions).map(o => o.value) : []; if (!W.units.length) return toast('اختر وحدة واحدة على الأقل', true); }
    W.step = 2; render();
  };
  ACT.bkback = () => { W.step = Math.max(1, W.step - 1); render(); };

  /* ───── 2) إعداد الحسابات ───── */
  function s2(b) {
    const m = W.mode, c = W.cfg;
    const modeCards = c.modes.map(k => `<label class="bk-mode${k === m ? ' on' : ''}"><input type="radio" name="bkm" value="${k}"${k === m ? ' checked' : ''}><b>${MODES[k][0]}</b>${k === m ? `<small>${MODES[k][1]}</small>` : ''}</label>`).join('');
    const extra = m === 'prefix' ? `<label for="bkpx">البادئة (حروف لاتينية صغيرة وأرقام)</label><input id="bkpx" dir="ltr" maxlength="14" value="${esc(W.prefix)}" placeholder="cs101" autocapitalize="off">`
      : m === 'manual' ? `<p class="muted mt-3">اكتب اسم المستخدم لكل طالب (3–40 حرفاً: a-z و0-9 و . و _)</p><ol class="bk-list">${W.rows.map((r, i) => `<li><span class="bk-n">${i + 1}</span><span class="grow">${esc(r.name)}</span><input class="bk-un-in" data-i="${i}" value="${esc(r.username)}" maxlength="40" autocapitalize="off" aria-label="اسم مستخدم ${esc(r.name)}"></li>`).join('')}</ol>` : '';
    b.innerHTML = `${steps(2)}<h3>أسماء المستخدمين</h3><div class="bk-modes">${modeCards}</div>${extra}
      <label for="bks" class="mt-3">ترتيب القائمة والملفات</label><select id="bks">${SORTS.map(([v, t]) => `<option value="${v}"${v === W.sort ? ' selected' : ''}>${t}</option>`).join('')}</select>
      <p class="muted">يظهر هذا الترتيب في ملفات التصدير، ويمكنك العودة لترتيب الإدخال أو تغييره عند التنزيل.</p>
      <h3 class="mt-3">كلمات المرور</h3><p class="muted">تُولَّد كلمة مرور قوية وفريدة لكل طالب (${c.pw_len} خانة) بمولّد عشوائي آمن على الخادم، وتُخزَّن مجزَّأة (Hash) فقط، ولا تُسجَّل في أي سجل.</p>
      <label class="check"><input type="checkbox" id="bkf"${W.force ? ' checked' : ''}> إلزام الطالب بتغيير كلمة المرور عند أول دخول (موصى به)</label>${foot(true, 'bkprev', 'متابعة: المراجعة ←')}`;
  }
  document.addEventListener('change', e => {
    if (!W || !e.target) return; const t = e.target;
    if (t.name === 'bkm') { W.mode = t.value; render(); }
    else if (t.id === 'bks') W.sort = t.value;
    else if (t.id === 'bkf') W.force = t.checked;
    else if (t.id === 'bkpx') W.prefix = t.value;
  });
  document.addEventListener('input', e => { if (W && e.target && e.target.id === 'bkpx') W.prefix = e.target.value; });

  const payload = () => ({ names: names(), mode: W.mode, prefix: W.prefix, sort: W.sort, batch_id: +W.batch || null, unit_ids: W.units.map(Number), force_change: W.force, idem: W.idem });
  ACT.bkprev = async () => {
    const px = document.getElementById('bkpx'); if (px) W.prefix = px.value;
    const r = await act(() => api('/api/bulk/preview', { method: 'POST', body: payload() })); if (!r) return;
    W.prev = r; W.step = 3; render();
  };

  /* ───── 3) المراجعة ───── */
  function groupName() { const c = W.ctx; return c.inst ? (c.units || []).filter(x => W.units.includes(String(x.id))).map(x => x.name).join('، ') : (W.cfg.batches.find(x => String(x[0]) === String(W.batch)) || [0, ''])[1]; }
  function s3(b) {
    const p = W.prev, errs = new Map(p.errors.map(e => [e.n, e.error])), dups = new Set(p.dups.map(x => x.n));
    const rows = p.rows.map(r => `<li class="${errs.has(r.n) ? 'bad' : dups.has(r.n) ? 'dup' : ''}"><span class="bk-n">${r.seq}</span><span class="grow">${esc(r.name)}</span><span class="bk-un">${esc(r.username)}</span>${errs.has(r.n) ? `<span class="bk-tag err">${esc(errs.get(r.n))}</span>` : dups.has(r.n) ? '<span class="bk-tag">اسم مكرر؟</span>' : ''}</li>`).join('');
    const bad = p.errors.length > 0;
    b.innerHTML = `${steps(3)}<div class="bk-sum"><div><small>الدفعة / الوحدة</small><b>${esc(groupName() || 'بدون')}</b></div><div><small>عدد الطلاب</small><b>${p.rows.length}</b></div><div><small>أسماء المستخدمين</small><b>${MODES[W.mode][0]}</b></div><div><small>الترتيب</small><b>${esc(SORTS.find(x => x[0] === W.sort)[1])}</b></div><div><small>كلمات المرور</small><b>قوية وفريدة${W.force ? ' + تغيير عند أول دخول' : ''}</b></div></div>
      ${p.dups.length ? `<div class="bk-warn">تنبيه: ${p.dups.length} اسماً مكرراً. سيُنشأ لكل منهم حساب مستقل باسم مستخدم مختلف (الاسم ليس معرّفاً فريداً). عدّل الاسم إن كان إدخالاً مكرراً بالخطأ.</div>` : ''}
      ${p.blanks ? `<p class="muted">تم تجاهل ${p.blanks} سطراً فارغاً.</p>` : ''}${bad ? `<div class="bk-warn" role="alert">صحّح الأخطاء المعلَّمة قبل المتابعة (ارجع لإعداد الحسابات).</div>` : ''}
      <ol class="bk-list" id="bkl">${rows}</ol><p class="muted mt-2">بعد التأكيد تُنشأ الحسابات دفعة واحدة، وتظهر لك بيانات الدخول مرة واحدة للتنزيل والمشاركة.</p>
      <p id="bkerr" class="tx-danger hide" role="alert"></p><div id="bkprog" class="hide"><div class="bk-bar"><i></i></div><p class="muted">جارٍ إنشاء الحسابات وتوليد كلمات المرور… لا تُغلق النافذة.</p></div>${foot(true, 'bkgo', '✓ تأكيد إنشاء الحسابات وإضافة الطلاب', bad)}`;
  }
  ACT.bkgo = async (d, btn) => {
    if (W.busy) return; W.busy = true; btn.disabled = true;
    document.getElementById('bkprog').classList.remove('hide'); document.getElementById('bkerr').classList.add('hide');
    try {
      const r = await api('/api/bulk/create', { method: 'POST', body: payload() });
      W.res = r; W.t0 = Date.now(); W.step = 4; render(); if (window.reloadStudents) reloadStudents();
    } catch (e) {
      const er = document.getElementById('bkerr'); if (er) { er.textContent = e.message + ' — يمكنك إعادة المحاولة بأمان: لن تتكرر الحسابات.'; er.classList.remove('hide'); }
      document.getElementById('bkprog').classList.add('hide'); btn.disabled = false;
    } finally { W.busy = false; }
  };

  /* ───── 4) التنزيل والمشاركة ───── */
  const scopeIds = () => (W.scope === 'sel' && W.sel.size ? Array.from(W.sel).join(',') : '');
  const scopeCount = () => (W.scope === 'sel' && W.sel.size ? W.sel.size : W.res.count);
  const q = (o = {}) => qs({ fmt: W.fmt, ids: scopeIds(), sort: W.dlsort || W.sort, ...o });
  function s4(b) {
    const r = W.res, c = W.cfg, left = Math.max(0, c.ttl_min - Math.floor((Date.now() - W.t0) / 60000));
    W.dlsort = W.dlsort || W.sort;
    const ini = n => esc(Array.from(String(n || '?').trim())[0] || '?');
    const stu = r.rows.slice().sort((a, b2) => a.n - b2.n).map(x => `<li><label class="check"><input type="checkbox" class="bk-sel" value="${x.n}"${W.sel.has(x.n) ? ' checked' : ''} aria-label="تحديد ${esc(x.name)}"><span class="bk-av">${ini(x.name)}</span></label><div class="grow bk-who"><b>${esc(x.name)}</b><small class="ltr"><span>اسم المستخدم:</span> <code>${esc(x.username)}</code></small><small class="ltr"><span>كلمة المرور:</span> <code>${esc(x.password)}</code></small></div><button type="button" class="btn sm" data-a="bkcopy" data-n="${x.n}" title="نسخ بيانات الدخول">${I.copy}</button><button type="button" class="btn sm" data-a="bkone" data-n="${x.n}">ملف</button><button type="button" class="btn sm" data-a="bkstu" data-n="${x.n}">إرسال</button></li>`).join('');
    const chips = c.formats.map(f => `<button type="button" class="bk-chip${f === W.fmt ? ' on' : ''}" role="radio" aria-checked="${f === W.fmt}" data-a="bkfmt" data-f="${f}">${FI[f] || f}</button>`).join('');
    b.innerHTML = `${steps(4)}
      <div class="bk-done"><span class="bk-done-i">${I.check}</span><div><h3>${r.replay ? 'العملية منفَّذة سابقاً' : 'تم إنشاء الحسابات بنجاح!'}</h3><p>${r.replay ? 'لم تتكرر الحسابات.' : `أُنشئ ${r.count} حساباً وهي جاهزة للمشاركة.`}</p></div></div>
      <div class="bk-stats"><div>${I.users}<b>${r.count}</b><small>إجمالي الطلاب</small></div><div class="ok">${I.check}<b>${r.count}</b><small>تم إنشاؤه بنجاح</small></div><div>${I.file}<b>0</b><small>فشل في الإنشاء</small></div></div>
      <p class="muted bk-ttl">${I.shield}<span>بيانات الدخول متاحة لمدة <b>${left} دقيقة</b> فقط ثم تُمسح من الخادم. بعدها تُعاد إصدار كلمات جديدة من جدول الطلاب.</span></p>
      <div class="bk-warn">سرّي: هذه البيانات تخص طلابك. لا تنشرها عامةً، وسلّم كل طالب بياناته وحده. كل ملف موقّع رقمياً باسمك.</div>
      <section class="bk-card"><h4 class="bk-h">${I.dl} خيارات التحميل والمشاركة</h4>
        <div class="bk-fmts" role="radiogroup" aria-label="الصيغة">${chips}</div>
        <div class="bk-tiles">
          <button type="button" class="bk-tile pri" data-a="bkzip">${I.zip}<b>تحميل الكل</b><small>ZIP: ملف لكل طالب</small></button>
          <button type="button" class="bk-tile" data-a="bkfile">${I.file}<b>ملف واحد</b><small>الجميع في ملف</small></button>
          <button type="button" class="bk-tile" data-a="bklink">${I.link}<b>نسخ رابط مؤقت</b><small>يعمل ${c.link_min} دقيقة</small></button>
        </div>
        <p class="bk-status muted" id="bkst" role="status"></p>
        <div class="bk-share">
          <button type="button" class="bk-sh wa" data-a="bkwat">${I.wa}<span>إرسال عبر WhatsApp</span></button>
          <button type="button" class="bk-sh tgf" data-a="bktg"${c.tg.official ? '' : ' disabled'}>${I.tg}<span>${c.tg.linked ? 'تيليجرام: ملف واحد' : 'ربط تيليجرام'}</span></button>
          <button type="button" class="bk-sh tgz" data-a="bktgzip"${c.tg.official ? '' : ' disabled'}>${I.zip}<span>${c.tg.linked ? 'تيليجرام: ZIP لكل طالب' : 'ربط تيليجرام أولاً'}</span></button>
        </div>
        <p class="muted bk-hint">${c.wa.official ? 'واتساب الرسمي مفعّل: يُرسل رابط تنزيل آمن مؤقت.' : 'الإرسال الرسمي عبر واتساب غير مُفعَّل؛ يُفتح واتساب برسالة جاهزة.'} ${c.tg.official ? '' : 'بوت تيليجرام غير مُفعَّل من إدارة المنصة.'}</p>
        <details class="bk-adv"><summary>خيارات متقدمة: الترتيب ونطاق الطلاب</summary><div class="row"><div class="grow"><label for="bkds">الترتيب</label><select id="bkds">${SORTS.map(([v, t]) => `<option value="${v}"${v === W.dlsort ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
          <div class="grow"><label for="bksc">الطلاب</label><select id="bksc"><option value="all"${W.scope === 'all' ? ' selected' : ''}>الجميع (${r.count})</option><option value="sel"${W.scope === 'sel' ? ' selected' : ''}>المحدَّدون فقط (${W.sel.size})</option></select></div></div></details>
      </section>
      <details class="bk-acc"><summary>${I.eye} تفاصيل الحسابات (${r.count}) <small>حدّد طلاباً ثم اختر «المحدَّدون فقط» من الخيارات المتقدمة</small></summary><ul class="bk-stl bk-stl-big">${stu}</ul></details>
      <details class="bk-acc"><summary>سجل الإرسال</summary><ul class="bk-stl" id="bkhist"><li class="muted">لا عمليات إرسال بعد.</li></ul></details>
      <div class="bk-foot"><span></span><button type="button" class="btn pri" data-a="mclose">إنهاء</button></div>`;
    loadHist();
  }
  ACT.bkfmt = (d, el) => { W.fmt = d.f; $$('.bk-chip').forEach(x => { const on = x === el; x.classList.toggle('on', on); x.setAttribute('aria-checked', on); }); };
  ACT.bkcopy = async d => {
    const r = W.res.rows.find(x => x.n === +d.n);
    const t = `${r.name}\nاسم المستخدم: ${r.username}\nكلمة المرور: ${r.password}\n${location.origin}/login`;
    try { await navigator.clipboard.writeText(t); toast('تم نسخ بيانات الدخول'); } catch (e) { window.prompt('انسخ البيانات:', t); }
  };
  ACT.bklink = async () => {
    const l = await act(() => api(`/api/bulk/${W.res.job}/link`, { method: 'POST', body: { kind: 'zip', fmt: W.fmt, ids: scopeIds(), sort: W.dlsort } })); if (!l) return;
    try { await navigator.clipboard.writeText(l.url); toast(`نُسخ الرابط (يعمل ${l.minutes} دقيقة)`); } catch (e) { window.prompt('انسخ الرابط:', l.url); }
  };
  document.addEventListener('change', e => {
    if (!W || W.step !== 4 || !e.target) return; const t = e.target;
    if (t.id === 'bkds') W.dlsort = t.value; else if (t.id === 'bksc') W.scope = t.value;
    else if (t.classList.contains('bk-sel')) { t.checked ? W.sel.add(+t.value) : W.sel.delete(+t.value); const s = document.getElementById('bksc'); if (s) s.options[1].textContent = `المحدَّدون فقط (${W.sel.size})`; }
  });
  async function loadHist() {
    const h = document.getElementById('bkhist'); if (!h || !W.res) return;
    const rows = await soft(`/api/bulk/${W.res.job}/sends`);
    if (rows.length) h.innerHTML = rows.map(s => `<li><span class="bk-ch ${s.status}">${CH[s.status] || s.status}</span><span class="grow">${s.channel === 'whatsapp' ? 'واتساب' : 'تيليجرام'}${s.kind === 'zip' ? ' (ZIP)' : ''} · ${String(s.target).startsWith('teacher') ? 'إليّ' : 'طالب'} ${esc(s.mask)}</span><span class="muted">${esc(s.at)}</span>${s.error ? `<small class="tx-danger" style="flex-basis:100%">${esc(s.error)}</small>` : ''}</li>`).join('');
  }
  async function dl(path, fb) {
    const st = document.getElementById('bkst'); if (st) st.textContent = '⏳ جارٍ تجهيز الملف…';
    try {
      const r = await fetch(path, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } });
      if (!r.ok) { let m = 'تعذّر التنزيل'; try { m = (await r.json()).detail || m; } catch (e) { } throw new Error(m); }
      const cd = r.headers.get('Content-Disposition') || '', mm = /filename\*=UTF-8''([^;]+)/.exec(cd);
      const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = mm ? decodeURIComponent(mm[1]) : fb; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000); if (st) st.textContent = '✓ تم التنزيل';
    } catch (e) { if (st) st.textContent = '✗ ' + e.message; toast(e.message, true); }
  }
  /* نافذة تفاصيل قبل أي تنفيذ (لا يبدأ التوليد/الإرسال بمجرد اختيار الخيار) */
  function confirmBox(title, lines, okLabel) {
    return new Promise(res => {
      const d = modal(`<ul class="flags">${lines.map(l => `<li>${l}</li>`).join('')}</ul><div class="row mt-4"><button type="button" class="btn pri" data-r="1">${esc(okLabel)}</button><button type="button" class="btn" data-r="0">إلغاء</button></div>`, { title });
      let v = false; d.addEventListener('click', e => { const x = e.target.closest('[data-r]'); if (x) { v = x.dataset.r === '1'; d.close(); } }); d.addEventListener('close', () => res(v));
    });
  }
  const common = () => [`<b>الطلاب:</b> ${scopeCount()}`, `<b>المحتوى:</b> الاسم، اسم المستخدم، كلمة المرور الأولية، المجموعة، رابط الدخول`, `<b>الترتيب:</b> ${esc(SORTS.find(x => x[0] === W.dlsort)[1])}`];
  ACT.bkfile = async () => {
    const e = await soft(`/api/bulk/${W.res.job}/estimate?${q()}`, null);
    if (!(await confirmBox('تنزيل ملف واحد', [`<b>الصيغة:</b> ${FMT[W.fmt]}`, `<b>عدد الملفات:</b> 1`, ...common(), e ? `<b>الحجم التقريبي:</b> ${kb(e.single_bytes)}` : ''].filter(Boolean), 'تنزيل'))) return;
    dl(`/api/bulk/${W.res.job}/file?${q()}`, 'students.' + W.fmt);
  };
  ACT.bkzip = async () => {
    const e = await soft(`/api/bulk/${W.res.job}/estimate?${q()}`, null);
    if (!(await confirmBox('ملف مستقل لكل طالب (ZIP)', [`<b>الصيغة:</b> ${FMT[W.fmt]}`, `<b>عدد الملفات:</b> ${scopeCount()} باسم كل طالب (مثل: اسم الطالب.${W.fmt}) داخل ZIP باسم الدفعة`, '<b>الخصوصية:</b> كل ملف يحوي بيانات طالب واحد فقط، وموقّع رقمياً', ...common().slice(2), e ? `<b>الحجم التقريبي:</b> ${kb(e.zip_bytes)}` : ''].filter(Boolean), 'تنزيل ZIP'))) return;
    dl(`/api/bulk/${W.res.job}/zip?${q()}`, 'students.zip');
  };
  ACT.bkone = async d => {
    const n = +d.n, r = W.res.rows.find(x => x.n === n);
    if (!(await confirmBox('ملف مستقل للطالب', [`<b>الطالب:</b> ${esc(r.name)}`, `<b>الصيغة:</b> ${FMT[W.fmt]}`, '<b>المحتوى:</b> بيانات هذا الطالب وحده'], 'تنزيل'))) return;
    dl(`/api/bulk/${W.res.job}/one/1?${qs({ fmt: W.fmt, ids: String(n), sort: 'input' })}`, 'student.' + W.fmt);
  };

  /* ───── الإرسال ───── */
  const digits = p => String(p || '').replace(/[^\d+]/g, '').replace(/^00/, '+');
  const waNum = p => digits(p).replace(/^\+/, '');
  const okPhone = p => /^\+?[1-9]\d{7,14}$/.test(digits(p));
  function studentText(r) { return `مرحباً ${r.name}\nبيانات دخولك${W.res.group ? ' إلى ' + W.res.group : ''}:\nاسم المستخدم: ${r.username}\nكلمة المرور: ${r.password}\nرابط الدخول: ${location.origin}/login${W.res.must_change ? '\nسيُطلب منك تغيير كلمة المرور عند أول دخول.' : ''}`; }
  async function sendOfficial(body) {
    const r = await act(() => api(`/api/bulk/${W.res.job}/send`, { method: 'POST', body: { fmt: W.fmt, sort: W.dlsort, ids: scopeIds(), confirm: true, ...body } })); if (!r) return;
    toast(r.status === 'sent' ? (r.dup ? 'أُرسلت سابقاً (لم تتكرر)' : 'قبلت الخدمة الرسالة للإرسال (لا يعني أنها قُرئت)') : (r.error || 'لم تُرسل'), r.status !== 'sent'); loadHist();
  }
  ACT.bkwat = async () => {
    const c = W.cfg, d = modal(`<p>سيصلك <b>رابط تنزيل آمن</b> يعمل ${c.link_min} دقيقة فقط (لا كلمات مرور داخل الرسالة).</p>
      <label for="bkph">رقم واتساب (بالصيغة الدولية)</label><input id="bkph" dir="ltr" inputmode="tel" value="${esc(c.phone)}" placeholder="+9677XXXXXXXX">
      <div class="bk-warn">${c.wa.official ? 'الإرسال الرسمي: يرسل الخادم الرسالة عبر رقم المنصة المعتمد ويُسجَّل حالتها.' : 'الإرسال الرسمي غير مُفعَّل. سيفتح الزر واتساب برسالة جاهزة وتضغط أنت «إرسال»؛ لا نعلم هل أُرسلت فعلاً.'}</div>
      <div class="row mt-3">${c.wa.official ? '<button type="button" class="btn pri" data-r="off">إرسال رسمي</button>' : ''}<button type="button" class="btn${c.wa.official ? '' : ' pri'}" data-r="man">فتح واتساب (يدوي)</button><button type="button" class="btn" data-r="x">إلغاء</button></div>`, { title: 'إرسال الملف عبر واتساب' });
    d.addEventListener('click', async e => {
      const x = e.target.closest('[data-r]'); if (!x || x.dataset.r === 'x') { if (x) d.close(); return; }
      const ph = document.getElementById('bkph').value; if (!okPhone(ph)) return toast('رقم غير صالح. مثال: +9677XXXXXXXX', true);
      d.close();
      if (x.dataset.r === 'off') return sendOfficial({ channel: 'whatsapp', to: 'teacher', phone: digits(ph) });
      const l = await act(() => api(`/api/bulk/${W.res.job}/link`, { method: 'POST', body: { kind: 'file', fmt: W.fmt, ids: scopeIds(), sort: W.dlsort } })); if (!l) return;
      window.open(`https://wa.me/${waNum(ph)}?text=${encodeURIComponent('رابط تنزيل بيانات دخول الطلاب (يعمل ' + l.minutes + ' دقيقة):\n' + l.url)}`, '_blank', 'noopener');
    });
  };
  ACT.bkstu = d => {
    const r = W.res.rows.find(x => x.n === +d.n), c = W.cfg;
    const m = modal(`<p>الطالب: <b>${esc(r.name)}</b></p><label for="bksp">رقم واتساب الطالب</label><input id="bksp" dir="ltr" inputmode="tel" placeholder="+9677XXXXXXXX">
      <div class="bk-warn">تحذير: الرسالة تحوي اسم المستخدم وكلمة المرور. تأكد من الرقم قبل الإرسال، فمن يملك الرسالة يملك الحساب. ${c.wa.official ? '' : 'الإرسال الرسمي غير مُفعَّل: سيُفتح واتساب لتُرسل أنت يدوياً.'}</div>
      <label class="check"><input type="checkbox" id="bksc2"> تأكدتُ أن الرقم صحيح وأنه للطالب</label>
      <div class="row mt-3">${c.wa.official ? '<button type="button" class="btn pri" data-r="off">إرسال رسمي</button>' : ''}<button type="button" class="btn${c.wa.official ? '' : ' pri'}" data-r="man">فتح واتساب (يدوي)</button><button type="button" class="btn" data-r="x">إلغاء</button></div>`, { title: 'إرسال بيانات طالب' });
    m.addEventListener('click', e => {
      const x = e.target.closest('[data-r]'); if (!x) return; if (x.dataset.r === 'x') return m.close();
      const ph = document.getElementById('bksp').value;
      if (!okPhone(ph)) return toast('رقم غير صالح. مثال: +9677XXXXXXXX', true);
      if (!document.getElementById('bksc2').checked) return toast('أكّد صحة الرقم أولاً', true);
      m.close();
      if (x.dataset.r === 'off') return sendOfficial({ channel: 'whatsapp', to: 'student', seq: 1, phone: digits(ph), ids: String(r.n), sort: 'input' });
      window.open(`https://wa.me/${waNum(ph)}?text=${encodeURIComponent(studentText(r))}`, '_blank', 'noopener');
    });
  };
  async function tgReady() {
    const c = W.cfg;
    if (c.tg.linked) return true;
    const l = await act(() => api('/api/bulk-tg/link', { method: 'POST' })); if (!l) return false;
    window.open(l.url, '_blank', 'noopener'); toast('اضغط Start في تيليجرام ثم ارجع هنا…');
    for (let i = 0; i < 40; i++) { await new Promise(r => setTimeout(r, 3000)); if (!W) return false; const s = await soft('/api/bulk-tg/status', {}); if (s.linked) { c.tg.linked = true; toast('تم ربط تيليجرام ✓'); render(); return false; } }
    toast('لم يكتمل الربط. أعد المحاولة', true); return false;
  }
  ACT.bktg = async () => {
    if (!(await tgReady())) return;
    if (!(await confirmBox('إرسال الملف عبر تيليجرام', [`<b>المستلم:</b> حسابك المرتبط بالبوت`, `<b>الصيغة:</b> ${FMT[W.fmt]}`, '<b>المحتوى:</b> ملف واحد يضم الجميع', ...common()], 'إرسال'))) return;
    sendOfficial({ channel: 'telegram', to: 'teacher', kind: 'file' });
  };
  ACT.bktgzip = async () => {
    if (!(await tgReady())) return;
    if (!(await confirmBox('إرسال ZIP عبر بوت تيليجرام', [`<b>المستلم:</b> حسابك المرتبط بالبوت`, `<b>الصيغة:</b> ${FMT[W.fmt]}`, `<b>المحتوى:</b> ملف ZIP باسم الدفعة، بداخله ملف مستقل وموقّع رقمياً لكل طالب (${scopeCount()} ملفاً)`, ...common().slice(2)], 'إرسال ZIP'))) return;
    sendOfficial({ channel: 'telegram', to: 'teacher', kind: 'zip' });
  };

  /* ───── إعادة إصدار كلمات المرور لطلاب محدَّدين ───── */
  async function reissue(ids) {
    if (!ids.length) return toast('حدّد طلاباً أولاً', true);
    if (!(await ask(`إعادة إصدار كلمات المرور لـ ${ids.length} طالباً؟ كلمات المرور القديمة ستتوقف فوراً وتنتهي جلساتهم.`, { danger: true, ok: 'إصدار جديد' }))) return;
    const cfg = await act(() => api('/api/bulk/config')); if (!cfg) return;
    const r = await act(() => api('/api/bulk/reissue', { method: 'POST', body: { ids, idem: uid() } })); if (!r) return;
    W = { cfg, ctx: {}, step: 4, rows: [], res: r, sel: new Set(), fmt: cfg.formats[0] || 'pdf', scope: 'all', sort: 'input', t0: Date.now() };
    W.d = modal('<div id="bkw"></div>', { title: 'بيانات الدخول الجديدة' }); W.d.classList.add('bulk-modal'); render();
  }
  ACT.bkreissue = () => reissue($$('.ck:checked').map(c => +c.value));
  ACT.bkopen = () => open({});
  document.addEventListener('close', e => { if (W && e.target === W.d) W = null; }, true);
  return { open, reissue };
})();
