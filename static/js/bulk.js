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
  const uid = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, '') : Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join(''));
  const norm = s => String(s || '').normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase();
  const names = () => W.rows.map(r => ({ name: r.name, username: r.username || '' }));
  const dupSet = () => { const seen = {}, d = new Set(); W.rows.forEach((r, i) => { const k = norm(r.name); if (!k) return; if (seen[k] !== undefined) d.add(i); else seen[k] = i; }); return d; };
  const kb = n => n < 1024 ? n + ' بايت' : n < 1048576 ? (n / 1024).toFixed(1) + ' ك.ب' : (n / 1048576).toFixed(1) + ' م.ب';
  const body = () => document.getElementById('bkw');
  const steps = n => `<ol class="bk-steps" aria-label="خطوات">${['إدخال الأسماء', 'إعداد الحسابات', 'المراجعة', 'التنزيل والمشاركة'].map((t, i) => `<li class="${i + 1 === n ? 'on' : i + 1 < n ? 'done' : ''}"${i + 1 === n ? ' aria-current="step"' : ''}>${t}</li>`).join('')}</ol>`;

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
    const c = W.ctx;
    const where = c.inst
      ? `<label for="bku">الوحدة / الفصل (اختر وحدة واحدة أو أكثر)</label><select id="bku" multiple size="4">${(c.units || []).map(x => `<option value="${x.id}"${W.units.includes(String(x.id)) ? ' selected' : ''}>${esc((x.kind_label ? x.kind_label + ': ' : '') + x.name)}</option>`).join('')}</select>`
      : `<label for="bkb">الدفعة / المجموعة (اختياري)</label><select id="bkb">${opts(W.cfg.batches, W.batch, 'بدون دفعة')}</select>`;
    b.innerHTML = `${steps(1)}<div class="bk-ctx">${where}</div>
      <label for="bkn">اسم الطالب</label>
      <div class="bk-add"><input id="bkn" maxlength="120" autocomplete="off" enterkeyhint="next" placeholder="اكتب الاسم بأي لغة ثم اضغط «التالي»"><button type="button" class="btn pri" data-a="bkadd">التالي ←</button></div>
      <details class="bk-paste"><summary>لصق قائمة أسماء دفعة واحدة</summary><p class="muted">اسم في كل سطر. يمكنك لصقها من Excel أو Word أو واتساب، وتصحيحها قبل الاعتماد.</p><textarea id="bkp" dir="auto" placeholder="محمد أحمد&#10;فاطمة علي&#10;Ahmed Ali"></textarea><button type="button" class="btn" data-a="bkpaste">إضافة القائمة</button></details>
      <div class="bk-count"><span id="bkc">${W.rows.length} طالب</span><span class="muted">الحد الأقصى ${W.cfg.max} في العملية</span></div>
      <ol class="bk-list" id="bkl">${listHtml()}</ol>${foot(false, 'bknext', 'متابعة: إعداد الحسابات ←', !W.rows.length)}`;
  }
  const refreshList = () => { const l = document.getElementById('bkl'); if (l) l.innerHTML = listHtml(); const c = document.getElementById('bkc'); if (c) c.textContent = W.rows.length + ' طالب'; const n = document.querySelector('[data-a="bknext"]'); if (n) n.disabled = !W.rows.length; };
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
    const stu = r.rows.slice().sort((a, b2) => a.n - b2.n).map(x => `<li><label class="check grow"><input type="checkbox" class="bk-sel" value="${x.n}"${W.sel.has(x.n) ? ' checked' : ''}> ${esc(x.name)} <span class="ltr muted">${esc(x.username)}</span></label><button type="button" class="btn sm" data-a="bkone" data-n="${x.n}">ملف</button><button type="button" class="btn sm" data-a="bkstu" data-n="${x.n}">إرسال</button></li>`).join('');
    b.innerHTML = `${steps(4)}<p class="bk-ok">✓ ${r.replay ? 'العملية منفَّذة سابقاً (لم تتكرر الحسابات)' : `أُنشئ ${r.count} حساباً`}</p>
      <p class="muted">بيانات الدخول متاحة للتنزيل والمشاركة لمدة <b>${left} دقيقة</b> فقط ثم تُمسح من الخادم. بعدها لا يمكن استرجاعها، بل إعادة إصدار كلمات جديدة من جدول الطلاب.</p>
      <div class="bk-warn">سرّي: كل بيانات الدخول في هذه النافذة وملفاتها تخص طلابك. لا تنشرها عامةً، وسلّم كل طالب بياناته وحده.</div>
      <div class="bk-opts">
        <section class="bk-opt"><h3>1) ما الذي تريد تنزيله؟</h3><p>اختر الصيغة والترتيب ونطاق الطلاب، ثم أي إجراء أدناه (لن يبدأ شيء قبل أن تؤكد).</p>
          <div class="row"><div class="grow"><label for="bkfm">الصيغة</label><select id="bkfm">${c.formats.map(f => `<option value="${f}"${f === W.fmt ? ' selected' : ''}>${FMT[f]}</option>`).join('')}</select></div>
          <div class="grow"><label for="bkds">الترتيب</label><select id="bkds">${SORTS.map(([v, t]) => `<option value="${v}"${v === W.dlsort ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
          <div class="grow"><label for="bksc">الطلاب</label><select id="bksc"><option value="all"${W.scope === 'all' ? ' selected' : ''}>الجميع (${r.count})</option><option value="sel"${W.scope === 'sel' ? ' selected' : ''}>المحدَّدون فقط (${W.sel.size})</option></select></div></div></section>
        <section class="bk-opt"><h3>2) تنزيل مباشر</h3><p>ملف واحد يضم الجميع، أو ملف مستقل لكل طالب باسمه داخل ZIP باسم الدفعة، وكل ملف موقّع رقمياً باسمك.</p>
          <div class="row"><button type="button" class="btn pri" data-a="bkfile">ملف واحد للجميع</button><button type="button" class="btn" data-a="bkzip">ملف لكل طالب (ZIP)</button></div><p class="bk-status muted" id="bkst" role="status"></p></section>
        <section class="bk-opt"><h3>3) إرسالها إليّ</h3><p>${c.wa.official ? 'واتساب الرسمي مفعّل: يُرسل رابط تنزيل آمن مؤقت.' : 'الإرسال المباشر الرسمي عبر واتساب غير مُفعَّل بعد؛ المتاح فتح واتساب لإرسال الرابط يدوياً.'} ${c.tg.official ? '' : 'بوت تيليجرام غير مُفعَّل من إدارة المنصة.'}</p>
          <div class="row"><button type="button" class="btn" data-a="bkwat">واتساب</button><button type="button" class="btn" data-a="bktg"${c.tg.official ? '' : ' disabled'}>${c.tg.linked ? 'تيليجرام' : 'ربط تيليجرام'}</button></div></section>
        <section class="bk-opt"><h3>4) الطلاب (حدّد، أو نزّل/أرسل لطالب واحد)</h3><ul class="bk-stl">${stu}</ul></section>
        <section class="bk-opt"><h3>سجل الإرسال</h3><ul class="bk-stl" id="bkhist"><li class="muted">لا عمليات إرسال بعد.</li></ul></section>
      </div><div class="bk-foot"><span></span><button type="button" class="btn pri" data-a="mclose">إنهاء</button></div>`;
    loadHist();
  }
  document.addEventListener('change', e => {
    if (!W || W.step !== 4 || !e.target) return; const t = e.target;
    if (t.id === 'bkfm') W.fmt = t.value; else if (t.id === 'bkds') W.dlsort = t.value; else if (t.id === 'bksc') W.scope = t.value;
    else if (t.classList.contains('bk-sel')) { t.checked ? W.sel.add(+t.value) : W.sel.delete(+t.value); const s = document.getElementById('bksc'); if (s) s.options[1].textContent = `المحدَّدون فقط (${W.sel.size})`; }
  });
  async function loadHist() {
    const h = document.getElementById('bkhist'); if (!h || !W.res) return;
    const rows = await soft(`/api/bulk/${W.res.job}/sends`);
    if (rows.length) h.innerHTML = rows.map(s => `<li><span class="bk-ch ${s.status}">${CH[s.status] || s.status}</span><span class="grow">${s.channel === 'whatsapp' ? 'واتساب' : 'تيليجرام'} · ${s.target === 'teacher' ? 'إليّ' : 'طالب'} ${esc(s.mask)}</span><span class="muted">${esc(s.at)}</span>${s.error ? `<small class="tx-danger" style="flex-basis:100%">${esc(s.error)}</small>` : ''}</li>`).join('');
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
  ACT.bktg = async () => {
    const c = W.cfg;
    if (!c.tg.linked) {
      const l = await act(() => api('/api/bulk-tg/link', { method: 'POST' })); if (!l) return;
      window.open(l.url, '_blank', 'noopener'); toast('اضغط Start في تيليجرام ثم ارجع هنا…');
      for (let i = 0; i < 40; i++) { await new Promise(r => setTimeout(r, 3000)); if (!W) return; const s = await soft('/api/bulk-tg/status', {}); if (s.linked) { c.tg.linked = true; toast('تم ربط تيليجرام ✓'); render(); return; } }
      return toast('لم يكتمل الربط. أعد المحاولة', true);
    }
    if (!(await confirmBox('إرسال الملف عبر تيليجرام', [`<b>المستلم:</b> حسابك المرتبط بالبوت`, `<b>الصيغة:</b> ${FMT[W.fmt]}`, ...common()], 'إرسال'))) return;
    sendOfficial({ channel: 'telegram', to: 'teacher' });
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
