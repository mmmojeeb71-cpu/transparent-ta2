/* لوحة مدير النظام: المعيدون والدكاترة، المؤسسات، الاشتراكات والفوترة، النسخ الاحتياطي، إعدادات المنصة، الأحداث. */
let ME = null;
const view = () => $('#view');
const TABS = [['ov', 'نظرة عامة', 'home'], ['te', 'المعيدون والدكاترة', 'users'], ['in', 'المؤسسات والطلبات', 'tree'], ['ns', 'الإشراف الوطني', 'chart'], ['bl', 'الاشتراكات والفوترة', 'card'], ['bk', 'البنية والنسخ الاحتياطي', 'db'], ['pf', 'إعدادات المنصة', 'gear'], ['ev', 'الأحداث', 'list'], ['ai', 'مساعد المنصة الذكي', 'chat'], ['pw', 'كلمة السر', 'lock']];
const fld = (id, label, v, extra = '') => `<label for="${id}">${esc(label)}</label><input id="${id}" value="${esc(v)}" ${extra}>`;
const ckb = (id, label, on) => `<label class="check"><input type="checkbox" id="${id}"${on ? ' checked' : ''}> ${esc(label)}</label>`;

function go(id) {
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, te, in: inst, ns, bl, bk, pf, ev, pw, ai: () => window.aiAdmin() }[id];
  Promise.resolve(f()).then(() => { a11y(view()); view().focus({ preventScroll: true }); }).catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
}
ACT.nav = d => go(d.id);

const storageCard = t => `<div class="card mt-4"><h2>تخزين الصور والملفات</h2>
  <p>${t.persistent ? '✅ دائم' : '⚠️ مؤقت (يُحذف عند إعادة بناء الاستضافة)'} — المزوّد النشط: <b>${esc(t.active_label)}</b></p>
  <ul class="flags">${t.providers.map(p => `<li>${esc(p.label)}: ${!p.configured ? '<span class="muted">غير مضبوط</span>' : p.ok ? '<b>يعمل ✓</b>' : '<b class="tx-danger">فشل: ' + esc(p.error) + '</b>'}${p.active ? ' ← النشط' : ''}</li>`).join('')}</ul>
  ${t.local_files && t.persistent ? `<p class="muted">ملفات على قرص الخادم: ${t.local_files} — يجري ترحيلها إلى المزوّد النشط (${t.migration.done} نُقل${t.migration.failed ? '، ' + t.migration.failed + ' فشل' : ''}).</p>` : ''}
  <p class="mt-3"><button class="btn" data-a="sttest">اختبار المزوّدين الآن</button></p></div>`;
ACT.sttest = async () => { const r = await act(() => api('/api/super/storage/test', { method: 'POST' }), 'تم الاختبار'); if (r) ov(); };

async function ov() {
  const o = await api('/api/super/overview'), X = V10;
  const kpi = (cls, ico, v, l) => `<div class="kpi kc-${cls}"><span class="gi gi-${cls}">${ic(ico)}</span><div class="kb"><b>${esc(Number(v || 0).toLocaleString('en-US'))}</b><span>${esc(l)}</span></div></div>`;
  const hm = new Date().getHours(), greet = hm < 12 ? 'صباح الخير' : hm < 18 ? 'مساء الخير' : 'مساء النور';
  const oth = Math.max(0, o.teachers - o.teachers_active - o.teachers_pending);
  const tasks = [];
  if (o.high_24h) tasks.push(['ns', 'shield', `${o.high_24h} حدث عالي الخطورة خلال 24 ساعة`, 'راجع الإشراف والسجلات']);
  if (o.mail_failed) tasks.push(['ov', 'inbox', `${o.mail_failed} رسالة بريد فاشلة`, 'تحقق من مزوّد البريد']);
  if (o.teachers_pending) tasks.push(['te', 'users', `${o.teachers_pending} حساب بانتظار تأكيد البريد`, 'من المعيدون والدكاترة']);
  (o.warnings || []).slice(0, 3).forEach(w => tasks.push(['ov', 'gear', w, 'تحذير إعداد']));
  const taskRow = t => `<li><button type="button" class="task" data-a="nav" data-id="${t[0]}"><span class="gi gi-o">${ic(t[1])}</span><span><b>${esc(t[2])}</b><small>${esc(t[3])}</small></span></button></li>`;
  view().innerHTML = `<section class="banner" aria-label="ترحيب"><div class="bn-tx"><p class="bn-hi">${greet}</p><h1>أهلاً بك، ${esc(ME.name)}</h1>
    <div class="bn-meta"><span class="badge violet">مدير النظام</span><span class="bn-st">الإصدار ${esc(o.version)}</span></div>
    <div class="row mt-3"><button class="btn pri" data-a="nav" data-id="te">المعيدون والدكاترة</button><button class="btn" data-a="nav" data-id="in">المؤسسات والطلبات</button></div></div>
    <img class="bn-art" src="/static/img/art-admin.svg" alt="" width="420" height="180" loading="lazy" decoding="async"></section>
  <div class="kpis kpis4">${kpi('v', 'users', o.teachers, 'معيدون ودكاترة')}${kpi('b', 'user', o.students, 'طلاب')}${kpi('g', 'check', o.logins_24h, 'تسجيلات دخول (24 ساعة)')}${kpi('p', 'quiz', o.quizzes_24h, 'كويزات مسلّمة (24 ساعة)')}</div>
  <div class="dgrid3">
    <div class="card"><h2>حالة حسابات المعيدين</h2>${o.teachers ? X.donut([{ v: o.teachers_active, cls: 'ok', l: 'نشطة' }, { v: o.teachers_pending, cls: 'warn', l: 'بانتظار التأكيد' }, { v: oth, cls: 'bad', l: 'موقوفة/أخرى' }], String(o.teachers), 'حساب') : '<p class="muted">لا توجد حسابات بعد.</p>'}</div>
    <div class="card"><h2>مهام تحتاج انتباهك <span class="badge ${tasks.length ? 'warn' : 'ok'}">${tasks.length}</span></h2>${tasks.length ? `<ul class="tasks">${tasks.map(taskRow).join('')}</ul>` : '<p class="muted">لا شيء عاجل. كل شيء يسير بشكل جيد.</p>'}</div>
    <div class="card"><h2>مؤشرات سريعة</h2><div class="qtiles">
      <div class="qt"><span class="gi gi-v">${ic('shield')}</span><b>${esc(o.high_24h)}</b><span>أحداث عالية (24س)</span></div>
      <div class="qt"><span class="gi gi-b">${ic('inbox')}</span><b>${esc(o.mail_pending)}</b><span>بريد بالانتظار</span></div>
      <div class="qt"><span class="gi gi-g">${ic('check')}</span><b>${esc(o.teachers_active)}</b><span>حسابات نشطة</span></div>
      <div class="qt"><span class="gi gi-p">${ic('gear')}</span><b>${esc(o.mail_failed)}</b><span>بريد فاشل</span></div></div></div>
  </div>
  <div class="card mt-4"><h2>الحالة</h2><ul class="flags"><li>مزوّد البريد: ${esc(o.mail)}</li><li>رسائل بريد فاشلة: ${o.mail_failed}</li><li>الإصدار: <span class="ltr">${esc(o.version)}</span></li></ul>
  ${storageCard(o.storage)}
  ${o.warnings.length ? `<h3 class="mt-4">تحذيرات الإعداد</h3><ul class="flags">${o.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}</div>`;
}

async function te() {
  const st = $('#tst') ? $('#tst').value : '', q = $('#tq') ? $('#tq').value : '';
  const d = await api('/api/super/teachers?' + qs({ status: st, q }));
  const STAT = { active: 'نشط', pending: 'بانتظار التأكيد', suspended: 'موقوف' };
  const rows = d.map(t => [esc(t.name || t.username), ltr(t.username), esc(t.kind), esc(t.institution), STAT[t.status] || t.status, String(t.students), String(t.quizzes), esc(t.last_login || '—'),
    `<div class="row">${t.status === 'active' ? (t.primary ? '' : `<button class="btn sm" data-a="tst" data-id="${t.id}" data-s="suspended">إيقاف</button>`) : `<button class="btn sm pri" data-a="tst" data-id="${t.id}" data-s="active">تفعيل</button>`}<button class="btn sm" data-a="tmd" data-id="${t.id}" data-v="${t.multi_device ? 0 : 1}" title="سياسة أجهزة الطلاب">${t.multi_device ? 'أجهزة متعددة: مسموح' : 'جهاز واحد'}</button>${t.primary ? '' : `<button class="btn sm danger" data-a="tdel" data-id="${t.id}" data-n="${esc(t.username)}">حذف</button>`}</div>`]);
  view().innerHTML = `<div class="page-head"><h1>المعيدون والدكاترة</h1></div>
  <div class="card"><div class="row"><div class="grow"><label for="tq">بحث</label><input id="tq" value="${esc(q)}" placeholder="الاسم أو المستخدم أو البريد"></div>
  <div class="grow"><label for="tst">الحالة</label><select id="tst">${opts([['active', 'نشط'], ['pending', 'بانتظار التأكيد'], ['suspended', 'موقوف']], st, 'الكل')}</select></div>
  <button class="btn pri" data-a="tfind">بحث</button></div></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['الاسم', 'المستخدم', 'النوع', 'الجامعة', 'الحالة', 'طلاب', 'كويزات', 'آخر دخول', ''], rows, true)}</div></div>`;
}
ACT.tfind = () => te();
ACT.tmd = async d => { await act(() => api(`/api/super/teachers/${d.id}/multi-device`, { method: 'PUT', body: { allow: d.v === '1' } }), 'تم'); te(); };
ACT.tst = async d => { await act(() => api(`/api/super/teachers/${d.id}/status`, { method: 'PUT', body: { status: d.s } }), 'تم'); te(); };
ACT.tdel = async d => { if (await ask(`حذف الحساب «${d.n}» وكل طلابه وكويزاته ومواده نهائياً؟ لا يمكن التراجع.`, { danger: true, ok: 'حذف نهائي' })) { await act(() => api('/api/super/teachers/' + d.id, { method: 'DELETE' }), 'حُذف'); te(); } };

/* ───── المؤسسات: طلبات التسجيل (بوثائق) والمؤسسات المعتمدة وسياسة الوثائق ───── */
let INST = { st: 'review', q: '' };
async function inst() {
  const [a, l, p] = await Promise.all([api('/api/super/inst/applications?' + qs({ status: INST.st, q: INST.q, limit: 50 })), api('/api/super/inst/list?limit=50'), api('/api/super/inst/policy')]);
  const rows = a.rows.map(x => [`<b>${esc(x.name)}</b><br><small>${esc(x.ref)}</small>`, esc(x.type), esc(x.country), esc(x.contact), esc(x.label), esc(x.created), `<button class="btn sm pri" data-a="iopen" data-ref="${esc(x.ref)}">مراجعة</button>`]);
  const lrows = l.rows.map(i => [esc(i.name), esc(i.type), esc(i.country), esc(i.status === 'active' ? 'نشطة' : 'موقوفة' + (i.reason ? ' — ' + i.reason : '')), String(i.users),
    `<div class="row">${i.status === 'active' ? `<button class="btn sm danger" data-a="isus" data-id="${i.id}">إيقاف</button>` : `<button class="btn sm pri" data-a="iact" data-id="${i.id}">تفعيل</button>`}<button class="btn sm" data-a="iinv" data-id="${i.id}">إعادة إرسال الدعوة</button></div>`]);
  view().innerHTML = `<div class="page-head"><h1>المؤسسات والطلبات${a.pending ? ` <span class="badge">${a.pending} قيد المراجعة</span>` : ''}</h1></div>
  <div class="card"><div class="row"><div class="grow"><label for="ist">الحالة</label><select id="ist">${opts([['review', 'قيد المراجعة'], ['need_info', 'مطلوب استكمال'], ['approved', 'مقبول'], ['rejected', 'مرفوض']], INST.st, 'الكل')}</select></div><div class="grow"><label for="iq">بحث</label><input id="iq" value="${esc(INST.q)}"></div><button class="btn" data-a="ifind">بحث</button></div></div>
  <div class="card mt-4"><h2>طلبات التسجيل (${a.total})</h2><div class="scroll">${tableHtml(['المؤسسة', 'النوع', 'الدولة', 'المسؤول', 'الحالة', 'التاريخ', ''], rows, true)}</div></div>
  <div class="card mt-4"><h2>المؤسسات المعتمدة (${l.total})</h2><div class="scroll">${tableHtml(['المؤسسة', 'النوع', 'الدولة', 'الحالة', 'المستخدمون', ''], lrows, true)}</div></div>
  <div class="card mt-4"><h2>سياسة وثائق التسجيل</h2>${ckb('p_open', 'تسجيل المؤسسات مفتوح', p.inst_reg_open !== '0')}${fld('p_types', 'الأنواع المسموحة (pdf,jpg,png,webp)', p.inst_doc_types, 'dir="ltr"')}${fld('p_mb', 'أقصى حجم للملف (MB)', p.inst_doc_max_mb, 'type="number" min="1" max="25"')}${fld('p_cnt', 'أقصى عدد وثائق للطلب', p.inst_doc_max_count, 'type="number" min="1" max="20"')}${fld('p_lk', 'أقصى حجم لشعار المؤسسة (KB)', p.brand_logo_kb, 'type="number" min="50" max="10240"')}${fld('p_bk', 'أقصى حجم لبنر المؤسسة (KB)', p.brand_banner_kb, 'type="number" min="50" max="10240"')}<p class="mt-3"><button class="btn pri" data-a="ipol">حفظ السياسة</button></p></div>`;
}
ACT.ifind = () => { INST.st = $('#ist').value; INST.q = $('#iq').value; return inst(); };
ACT.ipol = async () => { await act(() => api('/api/super/inst/policy', { method: 'PUT', body: { inst_doc_types: $('#p_types').value, inst_doc_max_mb: +$('#p_mb').value, inst_doc_max_count: +$('#p_cnt').value, inst_reg_open: $('#p_open').checked, brand_logo_kb: +$('#p_lk').value, brand_banner_kb: +$('#p_bk').value } }), 'تم الحفظ'); };
ACT.imap = d => { const la = +d.lat, ln = +d.lng, e = 0.004; openLink('https://www.openstreetmap.org/export/embed.html?bbox=' + [ln - e, la - e, ln + e, la + e].join('%2C') + '&layer=mapnik&marker=' + la + '%2C' + ln, d.n); };
ACT.iopen = async d => {
  const a = await api('/api/super/inst/applications/' + encodeURIComponent(d.ref));
  const info = [['النوع', a.type], ['الاسم الرسمي', a.name], ['الدولة / المدينة', a.country + ' / ' + a.city], ['العنوان', a.address], ['الموقع', a.website], ['المسؤول', a.contact + ' — ' + a.title], ['البريد', a.email], ['الهاتف', a.phone], ['الطلاب المتوقع', a.students], ['الموظفون المتوقع', a.staff], ['الحالة', a.label]];
  const dm = modal(`<ul class="flags">${info.map(([k, v]) => `<li>${esc(k)}: <b>${esc(String(v || '—'))}</b></li>`).join('')}</ul>
  ${a.lat != null ? `<p class="mt-2">موقع المؤسسة: <span class="ltr">${a.lat}, ${a.lng}</span> <button class="btn sm" data-a="imap" data-lat="${a.lat}" data-lng="${a.lng}" data-n="${esc(a.name)}">عرض على الخريطة</button></p>` : '<p class="muted mt-2">لم يُحدَّد موقع (طلب قديم)</p>'}
  <h3 class="mt-3">الوثائق (${a.docs.length})</h3><ul class="flags">${a.docs.map(x => `<li>${esc(x.name)} · ${Math.round(x.size / 1024)}KB · <span class="ltr">${esc(x.sha256)}</span> <button class="btn sm" data-a="idoc" data-id="${x.id}" data-n="${esc(x.name)}">تنزيل</button></li>`).join('') || '<li>لا وثائق</li>'}</ul>
  ${(a.warnings || []).length ? `<h3 class="mt-3">⚠ تحذيرات الفحص المسبق (تجاوزها المتقدم)</h3><ul class="flags">${a.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
  ${a.internal ? `<h3 class="mt-3">ملاحظات داخلية</h3><pre class="muted">${esc(a.internal)}</pre>` : ''}
  ${['approved', 'cancelled'].includes(a.status) ? '' : `<label for="rn">ملاحظة لمقدم الطلب (إلزامية للرفض/الاستكمال)</label><textarea id="rn" rows="3" maxlength="600"></textarea><label for="ri">ملاحظة داخلية</label><textarea id="ri" rows="2" maxlength="2000"></textarea>
  <fieldset class="mt-2"><legend>عند «طلب استكمال»: ما الذي يُسمح للمتقدم بتعديله؟ (بلا تحديد = أي حقل)</legend><div class="row">${[['name', 'الاسم'], ['display_name', 'اسم العرض'], ['country', 'الدولة'], ['city', 'المدينة'], ['address', 'العنوان'], ['website', 'الموقع'], ['contact_name', 'اسم المسؤول'], ['contact_title', 'صفته'], ['email', 'البريد'], ['phone', 'الهاتف'], ['expected_students', 'عدد الطلاب'], ['expected_staff', 'عدد الموظفين'], ['location', 'موقع الخريطة']].map(([k, t]) => `<label class="check"><input type="checkbox" class="nf" value="${k}"> ${t}</label>`).join('')}</div></fieldset>
  <div class="row mt-3"><button class="btn pri" data-a="irev" data-ref="${esc(a.ref)}" data-x="approve">قبول وإرسال الدعوة</button><button class="btn" data-a="irev" data-ref="${esc(a.ref)}" data-x="need_info">طلب استكمال</button><button class="btn danger" data-a="irev" data-ref="${esc(a.ref)}" data-x="reject">رفض</button></div>`}`, { title: a.name });
  dm.dataset.ref = a.ref;
};
ACT.idoc = d => download('/api/super/inst/docs/' + d.id, d.n || 'document');
ACT.irev = async (d, el) => {
  if (d.x === 'approve' && !(await ask('قبول المؤسسة وإنشاء حساب مديرها وإرسال دعوة التفعيل؟', { ok: 'قبول' }))) return;
  const r = await act(() => api(`/api/super/inst/applications/${encodeURIComponent(d.ref)}/review`, { method: 'POST', body: { action: d.x, notes: $('#rn').value, internal: $('#ri').value, fields: [...document.querySelectorAll('.nf:checked')].map(c => c.value) } }), 'تم');
  if (r) {
    const dlg = el.closest('dialog'); if (dlg) dlg.close();
    if (r.invite_url) { const m = modal(`<p>تم قبول المؤسسة وأُنشئ حساب المدير. أُرسلت الدعوة إلى البريد، وهذا الرابط احتياطاً (صالح لمرة واحدة):</p><input readonly dir="ltr" id="ivu" value="${esc(r.invite_url)}"><p class="mt-3"><button class="btn pri" id="ivc">نسخ الرابط</button></p>`, { title: 'تم القبول' });
      m.querySelector('#ivc').onclick = () => { m.querySelector('#ivu').select(); try { navigator.clipboard.writeText(r.invite_url); toast('تم النسخ'); } catch (e) { /* ignore */ } }; }
    inst();
  }
};
ACT.isus = async d => { const why = prompt('سبب الإيقاف (يُسجَّل):'); if (!why) return; await act(() => api(`/api/super/inst/${d.id}/status`, { method: 'PUT', body: { status: 'suspended', reason: why } }), 'أُوقفت المؤسسة'); inst(); };
ACT.iact = async d => { await act(() => api(`/api/super/inst/${d.id}/status`, { method: 'PUT', body: { status: 'active' } }), 'فُعّلت'); inst(); };
ACT.iinv = async d => { await act(() => api(`/api/super/inst/${d.id}/resend-invite`, { method: 'POST' }), 'أُعيد إرسال الدعوة'); };

/* ───── الاشتراكات والفوترة ───── */
const MONEY = n => (n / 100).toFixed(2);
async function bl() {
  const [st, sm, pl, sb, iv, cp] = await Promise.all([api('/api/super/billing/settings'), api('/api/super/billing/summary'), api('/api/super/billing/plans'), api('/api/super/billing/subscriptions?limit=40'), api('/api/super/billing/invoices?limit=40'), api('/api/super/billing/coupons')]);
  window.__PL = pl.rows; const L = pl.limit_labels;
  const subLbl = { active: 'نشط', trialing: 'تجربة', past_due: 'متأخر', expired: 'منتهٍ', canceled: 'ملغي', incomplete: 'غير مكتمل' };
  const prow = pl.rows.map(p => [`<b>${esc(p.name)}</b><br><small class="ltr">${esc(p.key)}</small>`, p.audience === 'institution' ? 'مؤسسة' : 'فرد', esc(p.price_label), Object.entries(p.limits).map(([k, v]) => `${L[k] || k}: ${v}`).join('، ') || 'بلا حدود', String(p.subscribers), esc(p.status), `<button class="btn sm" data-a="bplan" data-id="${p.id}">تعديل</button>`]);
  const srow = sb.rows.map(s => [`<b>${esc(s.owner)}</b><br><small>${s.owner_type === 'institution' ? 'مؤسسة' : 'فرد'} #${s.owner_id}</small>`, esc(s.plan), esc(subLbl[s.status] || s.status), esc(s.ends || '—'), esc(s.note || ''),
    `<div class="row"><button class="btn sm danger" data-a="bsub" data-id="${s.id}" data-s="canceled">إلغاء</button><button class="btn sm" data-a="bsub" data-id="${s.id}" data-s="active">تفعيل</button></div>`]);
  const irow = iv.rows.map(i => [`<b class="ltr">${esc(i.number)}</b><br><small>${esc(i.desc)}</small>`, esc(i.owner_type === 'institution' ? 'مؤسسة' : 'فرد') + ' #' + i.owner_id, esc(i.label), esc(i.status), esc(i.issued), i.pending.map(p => `<small>مرجع: <b class="ltr">${esc(p.reference)}</b> ${esc(p.note)}</small>`).join('<br>'),
    i.status === 'open' ? `<div class="row"><button class="btn sm pri" data-a="bpay" data-n="${esc(i.number)}" data-r="${esc((i.pending[0] || {}).reference || '')}">تأكيد الدفع</button><button class="btn sm danger" data-a="bvoid" data-n="${esc(i.number)}">إلغاء</button></div>` : i.status === 'paid' ? `<button class="btn sm danger" data-a="bref" data-n="${esc(i.number)}">استرداد</button>` : '']);
  const crow = cp.rows.map(c => [`<b class="ltr">${esc(c.code)}</b>`, c.kind === 'percent' ? c.value + '%' : MONEY(c.value) + ' ' + c.currency, `${c.used}/${c.limit || '∞'}`, esc(c.ends || '—'), esc(c.plans || 'الكل'), c.status === 'active' ? `<button class="btn sm" data-a="bcp" data-id="${c.id}" data-s="off">إيقاف</button>` : `<button class="btn sm pri" data-a="bcp" data-id="${c.id}" data-s="active">تفعيل</button>`]);
  view().innerHTML = `<div class="page-head"><h1>الاشتراكات والفوترة</h1></div>
  <div class="card"><h2>الإعدادات العامة</h2>${ckb('b_on', 'تفعيل نظام الاشتراكات (عند الإيقاف: لا حدود ولا فواتير)', st.billing_enabled)}${fld('b_cur', 'العملة الافتراضية (3 أحرف)', st.billing_currency, 'dir="ltr" maxlength="3"')}${fld('b_tax', 'الضريبة %', st.billing_tax, 'type="number" min="0" max="100" step="0.01"')}${fld('b_gr', 'مهلة السماح بعد الانتهاء (أيام)', st.billing_grace_days, 'type="number" min="0" max="90"')}${fld('b_rm', 'تذكير قبل الانتهاء (أيام، مفصولة بفاصلة)', st.billing_remind_days, 'dir="ltr"')}
  <p class="muted">مزوّدو الدفع المفعّلون عبر BILLING_WEBHOOK_SECRETS: ${esc(st.providers.join('، ') || 'لا يوجد (الدفع اليدوي فقط)')}. رابط الويب‑هوك: <span class="ltr">${esc(location.origin)}/api/billing/webhook/&lt;provider&gt;</span></p><p class="mt-3"><button class="btn pri" data-a="bset">حفظ</button></p></div>
  <div class="card mt-4"><h2>ملخص</h2><ul class="flags"><li>اشتراكات: ${Object.entries(sm.subs).map(([k, v]) => `${esc(subLbl[k] || k)}: <b>${v}</b>`).join(' · ') || '—'}</li><li>إيراد آخر 30 يوماً: <b>${esc(Object.values(sm.revenue_30d).join(' · ') || '—')}</b></li><li>إيراد شهري متكرر تقريبي: <b>${esc(Object.values(sm.mrr).join(' · ') || '—')}</b></li><li>فواتير مفتوحة: <b>${sm.open_invoices}</b> · إشعارات دفع بانتظار التأكيد: <b>${sm.pending_proofs}</b></li></ul></div>
  <div class="card mt-4"><div class="page-head"><h2>الباقات</h2><button class="btn pri" data-a="bplan" data-id="">+ باقة</button></div><div class="scroll">${tableHtml(['الباقة', 'الفئة', 'السعر', 'الحدود', 'مشتركون', 'الحالة', ''], prow, true)}</div></div>
  <div class="card mt-4"><div class="page-head"><h2>الاشتراكات (${sb.total})</h2><button class="btn" data-a="bassign">منح/تغيير اشتراك يدوياً</button></div><div class="scroll">${tableHtml(['المشترك', 'الباقة', 'الحالة', 'ينتهي', 'ملاحظة', ''], srow, true)}</div></div>
  <div class="card mt-4"><h2>الفواتير (${iv.total})</h2><div class="scroll">${tableHtml(['الفاتورة', 'المالك', 'المبلغ', 'الحالة', 'التاريخ', 'إشعارات الدفع', ''], irow, true)}</div></div>
  <div class="card mt-4"><div class="page-head"><h2>الكوبونات</h2><button class="btn pri" data-a="bcnew">+ كوبون</button></div><div class="scroll">${tableHtml(['الكود', 'الخصم', 'الاستخدام', 'ينتهي', 'الباقات', ''], crow, true)}</div></div>`;
}
ACT.bset = async () => { await act(() => api('/api/super/billing/settings', { method: 'PUT', body: { billing_enabled: $('#b_on').checked, billing_currency: $('#b_cur').value, billing_tax: +$('#b_tax').value || 0, billing_grace_days: +$('#b_gr').value || 0, billing_remind_days: $('#b_rm').value } }), 'حُفظت'); bl(); };
ACT.bplan = d => {
  const p = d.id ? window.__PL.find(x => String(x.id) === d.id) : { key: '', name: '', description: '', audience: 'individual', price: 0, currency: 'USD', period: 'month', trial_days: 0, limits: {}, features: [], status: 'active', sort: 0 };
  const L = { students: 'الطلاب', staff: 'الموظفون والمعلمون', units: 'الوحدات', quizzes: 'الاختبارات' };
  const m = modal(`${fld('pk', 'المفتاح (إنجليزي صغير و-)', p.key, 'dir="ltr"')}${fld('pn', 'الاسم', p.name)}${fld('pd', 'الوصف', p.description)}
  <label for="pa">الفئة</label><select id="pa">${opts([['individual', 'فرد'], ['institution', 'مؤسسة']], p.audience)}</select>
  ${fld('pp', 'السعر (بالعملة، مثال 19.99؛ 0 = مجانية)', MONEY(p.price), 'type="number" min="0" step="0.01"')}${fld('pc', 'العملة', p.currency, 'dir="ltr" maxlength="3"')}
  <label for="pe">الفترة</label><select id="pe">${opts([['month', 'شهري'], ['year', 'سنوي'], ['free', 'مجانية'], ['lifetime', 'مدى الحياة']], p.period)}</select>${fld('pt', 'أيام التجربة المجانية', p.trial_days, 'type="number" min="0"')}
  <h3 class="mt-3">الحدود (فارغ = بلا حد)</h3>${Object.entries(L).map(([k, t]) => fld('pl_' + k, t, p.limits[k] ?? '', 'type="number" min="0"')).join('')}
  <label for="pf">المزايا (سطر لكل ميزة)</label><textarea id="pf" rows="4">${esc(p.features.join('\n'))}</textarea>
  <label for="ps">الحالة</label><select id="ps">${opts([['active', 'ظاهرة'], ['hidden', 'مخفية'], ['archived', 'مؤرشفة']], p.status)}</select>${fld('po', 'الترتيب', p.sort, 'type="number"')}
  <p class="mt-3"><button class="btn pri" id="psv">حفظ</button></p>`, { title: p.id ? 'تعديل باقة' : 'باقة جديدة' });
  m.querySelector('#psv').onclick = async () => {
    const limits = {}; Object.keys(L).forEach(k => { const v = $('#pl_' + k).value; if (v !== '') limits[k] = +v; });
    const body = { key: $('#pk').value, name: $('#pn').value, description: $('#pd').value, audience: $('#pa').value, price: Math.round(parseFloat($('#pp').value || '0') * 100), currency: $('#pc').value, period: $('#pe').value, trial_days: +$('#pt').value || 0, limits, features: $('#pf').value.split('\n'), status: $('#ps').value, sort: +$('#po').value || 0 };
    const r = await act(() => api(p.id ? '/api/super/billing/plans/' + p.id : '/api/super/billing/plans', { method: p.id ? 'PUT' : 'POST', body }), 'حُفظت'); if (r) { m.close(); bl(); }
  };
};
ACT.bsub = async d => { if (await ask('تأكيد تغيير حالة الاشتراك؟')) { await act(() => api(`/api/super/billing/subscriptions/${d.id}/status?status=${d.s}`, { method: 'PUT' }), 'تم'); bl(); } };
ACT.bassign = () => {
  const m = modal(`<label for="at">النوع</label><select id="at"><option value="institution">مؤسسة</option><option value="user">فرد (معرّف حساب المعيد)</option></select>${fld('ao', 'المعرّف (رقم المؤسسة أو الحساب)', '', 'type="number"')}<label for="ap">الباقة</label><select id="ap">${window.__PL.map(p => `<option value="${esc(p.key)}">${esc(p.name)} (${p.audience === 'institution' ? 'مؤسسة' : 'فرد'})</option>`).join('')}</select>${fld('ad_', 'المدة بالأيام (0 = بلا انتهاء)', '30', 'type="number" min="0"')}${fld('an_', 'ملاحظة (سبب المنح)')}<p class="mt-3"><button class="btn pri" id="asv">منح</button></p>`, { title: 'منح اشتراك يدوي' });
  m.querySelector('#asv').onclick = async () => { const r = await act(() => api('/api/super/billing/assign', { method: 'POST', body: { owner_type: $('#at').value, owner_id: +$('#ao').value, plan_key: $('#ap').value, days: +$('#ad_').value || 0, note: $('#an_').value } }), 'تم'); if (r) { m.close(); bl(); } };
};
ACT.bpay = async d => { const ref = prompt('رقم مرجع الدفع (حوالة/إيصال):', d.r || ''); if (!ref) return; await act(() => api(`/api/super/billing/invoices/${d.n}/mark-paid`, { method: 'POST', body: { reference: ref } }), 'فُعّل الاشتراك'); bl(); };
ACT.bvoid = async d => { if (await ask('إلغاء الفاتورة؟', { danger: true })) { await act(() => api(`/api/super/billing/invoices/${d.n}/void`, { method: 'POST' }), 'أُلغيت'); bl(); } };
ACT.bref = async d => { if (await ask('تسجيل استرداد وإنهاء الاشتراك؟ (الاسترداد المالي الفعلي عند المزوّد/المصرف)', { danger: true })) { await act(() => api(`/api/super/billing/invoices/${d.n}/refund`, { method: 'POST' }), 'سُجّل'); bl(); } };
ACT.bcp = async d => { await act(() => api(`/api/super/billing/coupons/${d.id}/status?status=${d.s}`, { method: 'PUT' }), 'تم'); bl(); };
ACT.bcnew = () => {
  const m = modal(`${fld('ck', 'الكود', '', 'dir="ltr"')}<label for="cy">النوع</label><select id="cy"><option value="percent">نسبة %</option><option value="fixed">مبلغ ثابت</option></select>${fld('cv', 'القيمة (نسبة، أو مبلغ بالسنت للثابت)', '10', 'type="number" min="1"')}${fld('cu', 'عملة المبلغ الثابت', '', 'dir="ltr" maxlength="3"')}${fld('cd', 'صلاحية بالأيام (0 = بلا)', '0', 'type="number" min="0"')}${fld('cl', 'حد الاستخدام (0 = بلا)', '0', 'type="number" min="0"')}${fld('cp', 'مفاتيح الباقات (فارغ = الكل)', '', 'dir="ltr"')}<p class="mt-3"><button class="btn pri" id="csv">إنشاء</button></p>`, { title: 'كوبون جديد' });
  m.querySelector('#csv').onclick = async () => { const r = await act(() => api('/api/super/billing/coupons', { method: 'POST', body: { code: $('#ck').value, kind: $('#cy').value, value: +$('#cv').value, currency: $('#cu').value, days: +$('#cd').value || 0, usage_limit: +$('#cl').value || 0, plan_keys: $('#cp').value } }), 'أُنشئ'); if (r) { m.close(); bl(); } };
};

async function bk() {
  const [b, sy, po] = await Promise.all([api('/api/super/backups'), api('/api/super/system'), api('/api/super/backups/policy')]);
  const KIND = { daily: 'يومية', weekly: 'أسبوعية', monthly: 'شهرية', manual: 'يدوية', safety: 'أمان قبل استعادة' };
  const mb = n => n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' KB' : (n / 1048576).toFixed(n > 1048576 * 10 ? 0 : 1) + ' MB';
  const c = b.conf;
  const rows = b.items.map(r => [esc(r.at.replace('T', ' ').slice(0, 16)), KIND[r.kind] || r.kind, r.ok ? (r.verified ? 'ناجحة ✓ ومُختبرة' : 'ناجحة (غير مُختبرة)') : 'فشلت/محذوفة', mb(r.size), String(r.rows),
    r.dests.map(d => d.ok ? '✓ ' + esc(d.name) : '<span class="bad">✗ ' + esc(d.name) + '</span><br><small class="muted ltr">' + esc(d.error || '') + '</small>').join('<br>') || esc(r.detail),
    r.ok && r.name ? `<button class="btn sm" data-a="bkdl" data-n="${esc(r.name)}">تنزيل</button> <button class="btn sm danger" data-a="bkrs" data-n="${esc(r.name)}">استعادة كاملة</button>` : '']);
  const pol = (k, p) => `<div class="row">${ckb(`pc_${k}`, 'إنشاء', p.create)}${ckb(`pr_${k}`, 'استعادة', p.restore)}${ckb(`pa_${k}`, 'جدولة تلقائية', p.auto)}${ckb(`pf_${k}`, 'تضمين الملفات', p.files)}</div>
    <div class="row"><div class="grow">${fld(`pk_${k}`, 'عدد النسخ اليدوية المحفوظة', p.keep, 'type="number" min="1" max="30"')}</div><div class="grow">${fld(`pm_${k}`, 'أقصى حجم ملفات (MB)', p.max_mb, 'type="number" min="5" max="2000"')}</div></div>`;
  const ov = po.overrides.map(o => [o.kind === 'user' ? 'معيد/دكتور' : 'مؤسسة', `${esc(o.name)} <small class="ltr">#${o.id}</small>`, esc(Object.entries(o.policy).map(([k, v]) => k + '=' + v).join(' · ')), `<button class="btn sm danger" data-a="ovrm" data-k="${esc(o.kind)}" data-id="${o.id}">إزالة</button>`]);
  const top = po.top.map(t => [esc(t.name) + ` <small class="ltr">#${t.owner}</small>`, String(t.count), mb(t.size)]);
  view().innerHTML = `<div class="page-head"><h1>البنية والنسخ الاحتياطي</h1><span><button class="btn" data-a="bkrsfile">استعادة من ملف / قسرية</button> <button class="btn pri" data-a="bkrun"${b.running ? ' disabled' : ''}>${b.running ? 'جارٍ النسخ…' : 'نسخة احتياطية الآن'}</button></span></div>
  <div class="grid"><div class="card stat"><b>${esc(sy.db)}</b><span>قاعدة البيانات</span></div><div class="card stat"><b>${esc(sy.cache)}</b><span>الكاش وحدود المعدل</span></div>
  <div class="card stat"><b>${b.destinations.length}</b><span>وجهات النسخ</span></div><div class="card stat"><b>${b.last_verified ? 'نعم' : 'لا'}</b><span>اختُبرت استعادة نسخة</span></div></div>
  <div class="card mt-4"><h2>جدولة النسخ الكامل (تحكّم الإدارة العامة)</h2>${ckb('k_en', 'تفعيل النسخ التلقائي', c.bk_enabled === '1')}
  <div class="row"><div class="grow">${fld('k_ev', 'كل كم ساعة', c.bk_every, 'type="number" min="0.25" max="720" step="0.25"')}</div><div class="grow">${fld('k_hr', 'الساعة المفضلة UTC (-1 = أي وقت)', c.bk_hour, 'type="number" min="-1" max="23"')}</div></div>
  <div class="row"><div class="grow">${fld('k_d', 'يومية محفوظة', c.bk_daily, 'type="number" min="1" max="60"')}</div><div class="grow">${fld('k_w', 'أسبوعية محفوظة', c.bk_weekly, 'type="number" min="0" max="52"')}</div><div class="grow">${fld('k_m', 'شهرية محفوظة', c.bk_monthly, 'type="number" min="0" max="36"')}</div></div>
  ${ckb('k_up', 'تضمين الملفات المرفوعة في النسخة الكاملة', c.bk_uploads === '1')}
  <p class="mt-3"><button class="btn pri" data-a="bkconf">حفظ الجدولة</button></p>
  <ul class="flags mt-3">${b.destinations.map(d => `<li>${esc(d.name)} <span class="muted">(${d.type === 's3' ? 'تخزين سحابي S3' : 'مجلد'})</span></li>`).join('')}<li>التشفير: AES-256 بمفتاح من ${esc(b.encrypted_with)}</li><li>آخر نسخة ناجحة: ${esc(b.last_ok ? b.last_ok.replace('T', ' ').slice(0, 16) : '—')}</li></ul>
  <p class="muted">الاستعادة الكاملة تستبدل كل بيانات المنصة بمحتوى النسخة داخل معاملة واحدة بعد نسخة أمان تلقائية، وتحتاج كلمة مرورك وكتابة «استعادة كاملة». وإن كانت القاعدة نفسها تالفة تماماً فاستخدم <span class="ltr">python tools/restore.py</span> على قاعدة جديدة.</p></div>
  <div class="card mt-4"><h2>صلاحيات النسخ للمستخدمين</h2><p class="muted">الافتراضي لكل المعيدين/الدكاترة المستقلين، وللمؤسسات؛ ويمكنك استثناء حساب أو مؤسسة بعينها. داخل المؤسسة يفوّض المالك الصلاحية للأسفل ضمن حدود ما تسمح به هنا.</p>
  <div class="grid"><div><h3>المعيدون المستقلون</h3>${pol('user', po.user)}<p class="mt-3"><button class="btn" data-a="polsave" data-k="user">حفظ</button></p></div>
  <div><h3>المؤسسات</h3>${pol('inst', po.inst)}<p class="mt-3"><button class="btn" data-a="polsave" data-k="inst">حفظ</button></p></div></div>
  <h3 class="mt-4">استثناءات</h3><div class="scroll">${tableHtml(['النوع', 'الحساب', 'السياسة', ''], ov, true)}</div><p class="mt-3"><button class="btn" data-a="ovadd">إضافة استثناء</button></p>
  <h3 class="mt-4">أكثر الحسابات استهلاكاً للنسخ</h3><div class="scroll">${tableHtml(['الحساب', 'عدد النسخ', 'الحجم'], top, true)}</div></div>
  ${sy.warnings.length ? `<div class="card mt-4"><h2>تحذيرات</h2><ul class="flags">${sy.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
  <div class="card mt-4"><h2>آخر النسخ الكاملة</h2><div class="scroll">${tableHtml(['الوقت', 'النوع', 'الحالة', 'الحجم', 'الصفوف', 'الوجهات', ''], rows, true)}</div></div>`;
}
const polRead = k => ({ create: $('#pc_' + k).checked, restore: $('#pr_' + k).checked, auto: $('#pa_' + k).checked, files: $('#pf_' + k).checked, keep: +$('#pk_' + k).value, max_mb: +$('#pm_' + k).value });
ACT.bkconf = async () => { const r = await act(() => api('/api/super/backups/settings', { method: 'POST', body: { bk_enabled: $('#k_en').checked, bk_every: +$('#k_ev').value, bk_hour: +$('#k_hr').value, bk_daily: +$('#k_d').value, bk_weekly: +$('#k_w').value, bk_monthly: +$('#k_m').value, bk_uploads: $('#k_up').checked } }), 'تم حفظ الجدولة'); if (r) bk(); };
ACT.polsave = async d => { const r = await act(() => api('/api/super/backups/policy', { method: 'POST', body: { kind: d.k, policy: polRead(d.k) } }), 'تم الحفظ'); if (r) bk(); };
ACT.ovrm = async d => { if (!await ask('إزالة الاستثناء؟')) return; const r = await act(() => api('/api/super/backups/policy', { method: 'POST', body: { kind: d.k, ident: +d.id, policy: null } }), 'تمت الإزالة'); if (r) bk(); };
ACT.ovadd = () => {
  const m = modal(`<label for="ok_">النوع</label><select id="ok_"><option value="user">معيد/دكتور (معرّف الحساب)</option><option value="inst">مؤسسة (رقم المؤسسة)</option></select>${fld('oi_', 'المعرّف', '', 'type="number" min="1"')}
  <div class="row">${ckb('oc_', 'إنشاء', true)}${ckb('or_', 'استعادة', true)}${ckb('oa_', 'جدولة', true)}${ckb('of_', 'ملفات', true)}</div>
  <div class="row"><div class="grow">${fld('ok2', 'عدد النسخ', '5', 'type="number" min="1" max="30"')}</div><div class="grow">${fld('om_', 'أقصى حجم MB', '200', 'type="number" min="5" max="2000"')}</div></div>
  <p class="mt-3"><button class="btn pri" id="osv">حفظ</button></p>`, { title: 'استثناء نسخ احتياطي' });
  m.querySelector('#osv').onclick = async () => { const r = await act(() => api('/api/super/backups/policy', { method: 'POST', body: { kind: $('#ok_').value, ident: +$('#oi_').value, policy: { create: $('#oc_').checked, restore: $('#or_').checked, auto: $('#oa_').checked, files: $('#of_').checked, keep: +$('#ok2').value, max_mb: +$('#om_').value } } }), 'تم'); if (r) { m.close(); bk(); } };
};
ACT.bkdl = d => download('/api/super/backups/download/' + encodeURIComponent(d.n), d.n);
ACT.bkrs_classic = d => {
  const m = modal(`<p class="tx-danger"><b>تحذير:</b> سيُستبدل كل ما في المنصة (حسابات، مؤسسات، فواتير…) بمحتوى النسخة <span class="ltr">${esc(d.n)}</span>. تؤخذ نسخة أمان أولاً، وإن فشل أي إدخال تُلغى العملية بلا تغيير. قد يُنهى تسجيل دخول المستخدمين.</p>
  <label for="sp">كلمة مرورك</label><input id="sp" type="password" autocomplete="current-password"><label for="sc">اكتب: استعادة كاملة</label><input id="sc" autocomplete="off">
  ${ckb('su', 'استعادة الملفات المرفوعة أيضاً (إن وُجدت)', true)}<p class="mt-3"><button class="btn danger solid" id="ssv">استعادة كاملة</button></p>`, { title: 'استعادة كاملة للنظام' });
  m.querySelector('#ssv').onclick = async () => { const r = await act(() => api('/api/super/backups/restore', { method: 'POST', body: { name: d.n, password: $('#sp').value, confirm: $('#sc').value, uploads: $('#su').checked } })); if (r) { m.close(); toast('تمت الاستعادة: ' + (r.detail || '') + ' — أعد تسجيل الدخول'); setTimeout(() => location.href = '/login', 2500); } };
};
/* ───── الاستعادة القسرية (v10.8.1): تعمل في الخلفية؛ تُتابَع برمز المهمة؛ تقبل نسخة مسجّلة أو ملفاً بأي اسم ───── */
function forceModal(name) {
  const m = modal(`<p class="tx-danger"><b>تحذير:</b> سيُستبدل ما في المنصة بمحتوى ${name ? 'النسخة <span class="ltr">' + esc(name) + '</span>' : 'الملف الذي ترفعه'}.
  تعمل الاستعادة في الخلفية (لا تنتهي مهلة الطلب)، وتتخطّى الصفوف التالفة وتبلّغ عنها، وإن انقطع الاتصال في منتصفها تُلغى كلها وتبقى البيانات كما كانت.</p>
  ${name ? '' : '<label for="ff">ملف النسخة (أي اسم: .ttabak أو tar.gz أو zip أو جدول jsonl.gz)</label><input id="ff" type="file">'}
  <label for="sp">كلمة مرورك الحالية</label><input id="sp" type="password" autocomplete="current-password">
  <label for="sc">اكتب: استعادة كاملة</label><input id="sc" autocomplete="off">
  <label for="sph">عبارة سر النسخة القديمة (اختياري — إن فشل فك التشفير)</label><input id="sph" type="password" autocomplete="off" dir="ltr">
  ${ckb('su', 'استعادة الملفات المرفوعة أيضاً (إن وُجدت)', true)}${ckb('sk', 'تخطّي نسخة الأمان (أسرع؛ استخدمه إن كانت قاعدتك الجديدة فارغة)', false)}${ckb('sw', 'تفريغ الجداول الموجودة في النسخة قبل الإدخال', true)}
  <p class="mt-3"><button class="btn danger solid" id="ssv">ابدأ الاستعادة</button></p><div id="spg" aria-live="polite"></div>`, { title: 'استعادة قسرية' });
  const box = m.querySelector('#spg'), btn = m.querySelector('#ssv');
  const paint = j => {
    box.innerHTML = '';
    const bar = document.createElement('progress'); bar.max = 100; bar.value = j.progress || 0; bar.style.width = '100%'; box.appendChild(bar);
    const p = document.createElement('p'); p.textContent = j.msg || ''; p.className = j.state === 'failed' ? 'tx-danger' : ''; p.setAttribute('role', j.state === 'failed' ? 'alert' : 'status'); box.appendChild(p);
    const pre = document.createElement('pre'); pre.className = 'ltr'; pre.style.cssText = 'max-height:180px;overflow:auto;font-size:12px'; pre.textContent = (j.log || []).join('\n'); box.appendChild(pre);
    if (j.state === 'done') { const sk = Object.entries(j.tables || {}).filter(([, v]) => v.skipped); if (sk.length) { const d = document.createElement('pre'); d.style.cssText = 'font-size:12px'; d.className = 'ltr'; d.textContent = 'صفوف متخطّاة:\n' + sk.map(([k, v]) => k + ': ' + v.skipped + ' — ' + (v.errors || [])[0]).join('\n'); box.appendChild(d); } }
  };
  const poll = async tok => {
    let fails = 0;
    for (;;) {
      await new Promise(r => setTimeout(r, 1500));
      try {
        const r = await fetch('/api/super/backups/restore/status?job=' + encodeURIComponent(tok), { cache: 'no-store' });
        const j = await r.json(); fails = 0;
        if (j.state === 'none') { box.textContent = 'انتهت المتابعة (أُعيد تشغيل الخادم أو انتهت المهمة). سجّل الدخول وتحقق من البيانات.'; return; }
        paint(j);
        if (j.state === 'done') { toast('اكتملت الاستعادة — سجّل الدخول من جديد بحساب النسخة'); btn.textContent = 'تسجيل الدخول من جديد'; btn.disabled = false; btn.onclick = () => { try { localStorage.removeItem('tta_token'); } catch (e) { } location.href = '/login'; }; return; }
        if (j.state === 'failed') { btn.disabled = false; btn.textContent = 'إعادة المحاولة'; return; }
      } catch (e) { if (++fails > 40) { box.textContent = 'انقطع الاتصال بالخادم. قد تكون الاستعادة ما زالت تعمل؛ حدّث الصفحة بعد دقيقة.'; return; } }
    }
  };
  btn.onclick = async () => {
    const pw = $('#sp').value, cf = $('#sc').value;
    if (!pw || !cf) { toast('أدخل كلمة المرور واكتب «استعادة كاملة»', true); return; }
    const f = name ? null : $('#ff').files[0];
    if (!name && !f) { toast('اختر ملف النسخة', true); return; }
    btn.disabled = true; btn.textContent = 'جارٍ البدء…';
    try {
      let r;
      if (name) r = await api('/api/super/backups/restore/force', { method: 'POST', body: { name, password: pw, confirm: cf, passphrase: $('#sph').value, uploads: $('#su').checked, skip_safety: $('#sk').checked, wipe: $('#sw').checked } });
      else { const fd = new FormData(); fd.append('file', f); fd.append('password', pw); fd.append('confirm', cf); fd.append('passphrase', $('#sph').value); fd.append('uploads', $('#su').checked ? '1' : '0'); fd.append('skip_safety', $('#sk').checked ? '1' : '0'); fd.append('wipe', $('#sw').checked ? '1' : '0'); r = await api('/api/super/backups/restore/upload', { method: 'POST', form: fd }); }
      btn.textContent = 'قيد التنفيذ…'; paint({ progress: 2, msg: 'بدأت المهمة في الخلفية', log: [] }); poll(r.token);
    } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = 'ابدأ الاستعادة'; }
  };
}
ACT.bkrs = d => forceModal(d.n);
ACT.bkrsfile = () => forceModal('');
ACT.bkrun = async () => { const r = await act(() => api('/api/super/backups/run', { method: 'POST' }), 'بدأت النسخة؛ حدّث الصفحة بعد دقيقة'); if (r) setTimeout(bk, 4000); };

async function pf() {
  const p = await api('/api/super/platform'), bs = await soft('/api/super/bulk/status', {});
  const BD = { telegram_enabled: '1', bulk_enabled: '1', bulk_roles: 'admin,teacher', bulk_max: '300', bulk_formats: 'pdf,xlsx,csv,txt,docx', bulk_ttl_min: '60', bulk_link_min: '30', bulk_pw_len: '12', bulk_force_change: '1', bulk_modes: 'auto,name,prefix,manual', bulk_daily_send: '100', wa_enabled: '0', wa_tpl_link: '', wa_tpl_cred: '', wa_lang: 'ar', tg_enabled: '0' };
  const bv = k => (p[k] === undefined || p[k] === null || p[k] === '' ? BD[k] : p[k]);
  const chk = (cls, all, cur) => all.map(([v, t]) => `<label class="check"><input type="checkbox" class="${cls}" value="${v}"${cur.split(',').includes(v) ? ' checked' : ''}> ${t}</label>`).join('');
  view().innerHTML = `<div class="page-head"><h1>إعدادات المنصة</h1></div><div class="card">
  ${ckb('p_reg', 'السماح بتسجيل معيدين/دكاترة جدد', p.reg_open !== '0')}
  ${fld('p_ms', 'الحد الأقصى للطلاب لكل معيد', p.max_students, 'type="number" min="1"')}${fld('p_mu', 'الحد الأقصى لحجم الملف المرفوع (MB)', p.max_upload_mb, 'type="number" min="1"')}
  ${fld('p_tz', 'فرق التوقيت عن UTC (ساعات)', p.tz_offset, 'type="number" step="0.5"')}${fld('p_lf', 'محاولات الدخول الفاشلة قبل القفل', p.max_login_fails, 'type="number" min="1"')}${fld('p_lm', 'مدة القفل (دقائق)', p.lockout_minutes, 'type="number" min="1"')}
  ${ckb('p_bd', 'منع الجهاز المشترك بين حسابين', p.block_shared_device === '1')}
  <h2 class="mt-4">البنرات والفيديو الترويجي</h2>
  ${fld('p_bm', 'أقصى عدد بنرات لكل معيد (1–20)', p.banner_max, 'type="number" min="1" max="20"')}${fld('p_bs', 'ثواني بقاء كل بانر (2–30)', p.banner_secs, 'type="number" min="2" max="30"')}
  <label for="p_ba">حركة الانتقال</label><select id="p_ba">${opts([['fade', 'تلاشٍ'], ['slide', 'انزلاق'], ['none', 'بلا حركة']], p.banner_anim || 'fade')}</select>
  ${ckb('p_bo', 'تبديل البنرات تلقائياً', p.banner_auto !== '0')}${ckb('p_pe', 'السماح بالفيديو الترويجي', p.promo_enabled !== '0')}
  ${fld('p_pm', 'أقصى حجم للفيديو الترويجي (MB)', p.promo_max_mb, 'type="number" min="1" max="500"')}${fld('p_ps', 'أقصى مدة للفيديو (ثانية، يبلّغ بها المتصفح)', p.promo_max_sec, 'type="number" min="5" max="600"')}
  ${fld('p_sq', 'حصة تخزين البنرات والفيديو لكل معيد (MB)', p.storage_quota_mb, 'type="number" min="10"')}
  <h2 class="mt-4">أمان الجلسة</h2>
  ${fld('p_idle', 'إنهاء الجلسة عند الخمول (دقائق، 0 = معطّل، الحد الأدنى 10)', p.idle_timeout_min || '0', 'type="number" min="0" max="43200"')}
  <h2 class="mt-4">المظهر (نهاري / ليلي)</h2>
  <label for="p_tm">المظاهر المتاحة للمستخدمين</label><select id="p_tm">${opts([['both', 'الاثنان معاً (يبدّل المستخدم بينهما)'], ['light', 'النهاري فقط'], ['dark', 'الليلي فقط']], p.theme_mode || 'both')}</select>
  <label for="p_td">المظهر الرئيسي (يظهر لمن لم يختر بنفسه)</label><select id="p_td">${opts([['light', 'النهاري'], ['dark', 'الليلي']], p.theme_default || 'light')}</select>
  <p class="muted">عند اختيار مظهر واحد يُخفى زر التبديل ويُفرض المظهر على الجميع. التغيير يصل للمستخدمين خلال دقيقة تقريباً.</p>
  <h2 class="mt-4">إضافة الطلاب بالاسم فقط (جماعياً)</h2>
  ${ckb('bk_en', 'تفعيل الميزة', bv('bulk_enabled') === '1')}
  <p class="muted mb-1">الأدوار المسموح لها</p>${chk('bk_roles', [['admin', 'المعيد الأصل'], ['teacher', 'معيد/دكتور/معلم مؤسسة'], ['student', 'طالب مفوَّض']], bv('bulk_roles'))}
  ${fld('bk_max', 'الحد الأقصى للطلاب في العملية الواحدة', bv('bulk_max'), 'type="number" min="1" max="2000"')}${fld('bk_pw', 'طول كلمة المرور المولَّدة (8–20)', bv('bulk_pw_len'), 'type="number" min="8" max="20"')}
  ${ckb('bk_fc', 'إلزام تغيير كلمة المرور عند أول دخول (افتراضياً)', bv('bulk_force_change') === '1')}
  <p class="muted mb-1">أنماط أسماء المستخدمين المسموحة</p>${chk('bk_modes', [['auto', 'تلقائي'], ['name', 'حسب الاسم'], ['prefix', 'بادئة مخصصة'], ['manual', 'يدوي']], bv('bulk_modes'))}
  <p class="muted mb-1">صيغ الملفات المسموحة</p>${chk('bk_fmts', [['pdf', 'PDF'], ['xlsx', 'XLSX'], ['csv', 'CSV'], ['txt', 'TXT'], ['docx', 'DOCX']], bv('bulk_formats'))}
  ${fld('bk_ttl', 'مدة بقاء بيانات الدخول المؤقتة بعد الإنشاء (دقيقة)', bv('bulk_ttl_min'), 'type="number" min="5" max="1440"')}${fld('bk_lnk', 'مدة صلاحية روابط التنزيل المؤقتة (دقيقة)', bv('bulk_link_min'), 'type="number" min="5" max="1440"')}${fld('bk_ds', 'الحد اليومي لرسائل الإرسال لكل معيد', bv('bulk_daily_send'), 'type="number" min="1" max="2000"')}
  <h3 class="mt-3">واتساب الرسمي (WhatsApp Business Platform)</h3>
  <p class="muted">المفاتيح (WA_TOKEN وWA_PHONE_ID) متغيرات بيئة على الخادم فقط. الحالة: <b>${bs.wa_env ? 'المفاتيح مضبوطة' : 'غير مضبوطة'}</b>. تحتاج رقماً معتمداً وقوالب موافَقاً عليها من Meta، وقد تترتب تكلفة. لا تُفعّله قبل الاختبار.</p>
  ${ckb('bk_wa', 'تفعيل الإرسال الرسمي عبر واتساب', bv('wa_enabled') === '1')}
  ${fld('bk_wtl', 'اسم قالب «رابط الملف» (متغيران: الاسم، الرابط)', bv('wa_tpl_link'), 'dir="ltr"')}${fld('bk_wtc', 'اسم قالب «بيانات الطالب» (3 متغيرات: الاسم، المستخدم، كلمة المرور)', bv('wa_tpl_cred'), 'dir="ltr"')}${fld('bk_wl', 'رمز لغة القالب (ar أو en_US)', bv('wa_lang'), 'dir="ltr"')}
  <h3 class="mt-3">بوت تيليجرام</h3>
  <p class="muted">المفاتيح (TG_BOT_TOKEN وTG_BOT_USERNAME) متغيرات بيئة. الحالة: <b>${bs.tg_env ? 'مضبوطة' : 'غير مضبوطة'}</b>. بعد ضبطها وتفعيل الخيار اضغط «تسجيل Webhook» مرة واحدة (يتطلب SITE_URL بـ https).</p>
  ${ckb('bk_tg', 'تفعيل إرسال الملفات عبر تيليجرام', bv('tg_enabled') === '1')}<p><button class="btn" data-a="tgwh">تسجيل Webhook للبوت</button> <button class="btn" data-a="tgchk">فحص البوت</button></p>
  <p class="muted">البوت الذكي (المساعد على تيليجرام) يستعمل البوت والـ Webhook نفسيهما. يربط الطالب/المعيد حسابه من قائمة الحساب ← «ربط تيليجرام».</p>
  ${ckb('bk_tgai', 'تفعيل المساعد الذكي عبر تيليجرام', bv('telegram_enabled') !== '0')}
  <p class="mt-4"><button class="btn pri" data-a="pfsave">حفظ</button></p></div><div class="card mt-4" id="appdl" aria-live="polite"></div>`;
  appCard();
}
ACT.tgchk = async () => {
  let d; try { d = await api('/api/super/telegram'); } catch (e) { return; }
  const w = d.webhook || {}, ok = d.configured && w.set && w.same_host;
  const rows = [
    ['رمز البوت (TG_BOT_TOKEN)', d.has_token ? '✅ مضبوط' : '❌ غير مضبوط في بيئة الاستضافة'],
    ['اسم البوت', d.bot ? '✅ @' + esc(d.bot) : '❌ تعذّر معرفته'],
    ['Webhook مسجَّل', w.error ? '⚠️ ' + esc(w.error) : w.set ? '✅ ' + esc(w.host || '') : '❌ غير مسجَّل'],
    ['يشير إلى هذا الموقع', w.set ? (w.same_host ? '✅ نعم' : '❌ لا — يشير إلى موقع آخر (' + esc(w.host || '') + '). اضغط «تسجيل Webhook للبوت» من هذا الموقع') : '—'],
    ['رسائل معلّقة لدى تيليجرام', esc(String(w.pending ?? '—'))],
    ['آخر خطأ من تيليجرام', esc(w.last_error || 'لا يوجد')],
    ['المساعد الذكي عبر البوت', d.enabled ? '✅ مفعّل' : '⏸️ معطّل'],
    ['الحسابات المرتبطة', esc(String(d.links))]];
  modal(`<table class="tbl"><tbody>${rows.map(r => `<tr><th scope="row">${r[0]}</th><td>${r[1]}</td></tr>`).join('')}</tbody></table>
    <p class="note ${ok ? '' : 'warn'} mt-3">${ok ? 'البوت جاهز: اربط حسابك من قائمة الحساب ← ربط تيليجرام ثم أرسل /start.' : 'تيليجرام يسمح بـ Webhook واحد فقط لكل بوت: سجّله من الموقع الذي تريده أن يستقبل الرسائل (الحالي: ' + esc(d.expected_host || '') + ').'}</p>`, { title: 'فحص بوت تيليجرام' });
};
ACT.tgwh = () => act(() => api('/api/super/bulk/tg-webhook', { method: 'POST' }), 'تم تسجيل Webhook');
const csvOf = c => $$('.' + c + ':checked').map(x => x.value).join(',');
const bulkBody = () => { const g = id => $('#' + id); return { bulk_enabled: g('bk_en').checked ? '1' : '0', bulk_roles: csvOf('bk_roles'), bulk_max: g('bk_max').value, bulk_pw_len: g('bk_pw').value, bulk_force_change: g('bk_fc').checked ? '1' : '0', bulk_modes: csvOf('bk_modes'), bulk_formats: csvOf('bk_fmts'), bulk_ttl_min: g('bk_ttl').value, bulk_link_min: g('bk_lnk').value, bulk_daily_send: g('bk_ds').value, wa_enabled: g('bk_wa').checked ? '1' : '0', wa_tpl_link: g('bk_wtl').value.trim(), wa_tpl_cred: g('bk_wtc').value.trim(), wa_lang: g('bk_wl').value.trim() || 'ar', tg_enabled: g('bk_tg').checked ? '1' : '0' }; };
ACT.pfsave = () => { const g = id => $('#' + id); return act(() => api('/api/super/platform', { method: 'PUT', body: { reg_open: g('p_reg').checked ? '1' : '0', max_students: g('p_ms').value, max_upload_mb: g('p_mu').value, tz_offset: g('p_tz').value, max_login_fails: g('p_lf').value, lockout_minutes: g('p_lm').value, block_shared_device: g('p_bd').checked ? '1' : '0', banner_max: g('p_bm').value, banner_secs: g('p_bs').value, banner_anim: g('p_ba').value, banner_auto: g('p_bo').checked ? '1' : '0', promo_enabled: g('p_pe').checked ? '1' : '0', promo_max_mb: g('p_pm').value, promo_max_sec: g('p_ps').value, storage_quota_mb: g('p_sq').value, idle_timeout_min: g('p_idle').value, telegram_enabled: g('bk_tgai').checked ? '1' : '0', theme_mode: g('p_tm').value, theme_default: g('p_td').value, ...bulkBody() } }), 'تم الحفظ'); };

async function ev() {
  const sv = $('#esv') ? $('#esv').value : '';
  const d = await api('/api/super/events?' + qs({ severity: sv, limit: 150 }));
  view().innerHTML = `<div class="page-head"><h1>أحداث المنصة</h1></div><div class="card"><div class="row"><div class="grow"><label for="esv">الخطورة</label><select id="esv">${opts([['warn', 'تحذير'], ['high', 'خطير']], sv, 'الكل')}</select></div><button class="btn" data-a="evr">تحديث</button></div></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['الوقت', 'الحدث', 'المستخدم', 'التفاصيل', 'IP'], d.map(e => [e.at, e.kind, e.actor || '—', e.detail, e.ip]))}</div></div>`;
}
ACT.evr = () => ev();

async function pw() {
  view().innerHTML = `<div class="page-head"><h1>تغيير كلمة السر</h1></div><div class="card"><label for="o">الحالية</label><input id="o" type="password" dir="ltr" autocomplete="current-password"><label for="n">الجديدة (12 حرفاً على الأقل)</label><input id="n" type="password" dir="ltr" autocomplete="new-password"><p class="mt-4"><button class="btn pri" data-a="pwsave">تغيير</button></p></div>`;
}
ACT.pwsave = () => { if ($('#n').value.length < 12) return toast('كلمة السر الجديدة قصيرة', true); return act(() => api('/api/change-password', { method: 'POST', body: { old: $('#o').value, new: $('#n').value } }), 'تم التغيير'); };

(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  if (ME.role !== 'super') return (location.href = ME.role === 'student' ? '/student' : '/admin');
  shell({ items: TABS.map(t => ({ id: t[0], t: t[1], i: t[2] })), who: `<b>${esc(ME.name)}</b>مدير النظام`, status: false });
  go('ov');
})();

/* ───── حسابات الإشراف الوطني (وزارة/محافظة/مديرية) ───── */
const NS_LV = [['ministry', 'الوزارة (كل المحافظات)'], ['governorate', 'مكتب تربية محافظة'], ['district', 'مديرية']];
async function ns() {
  const r = await api('/api/national/accounts');
  view().innerHTML = `<div class="page-head"><h1>الإشراف الوطني</h1></div>
  <div class="card"><p class="muted">حسابات للوزارة ومكاتب المحافظات والمديريات تطّلع على <b>إحصاءات مجمّعة فقط</b> عن مدارس نطاقها (أعداد ونسب)، بلا أسماء طلاب ولا درجات فردية. كل اطلاع يُدقَّق.</p></div>
  <div class="card mt-4"><h2>حساب جديد</h2><div class="row"><div class="grow">${fld('n_u', 'اسم المستخدم', '', 'dir="ltr" maxlength="32"')}</div><div class="grow">${fld('n_n', 'اسم الجهة/المسؤول', '', 'maxlength="100"')}</div></div>
  <div class="row"><div class="grow"><label for="n_l">المستوى</label><select id="n_l">${opts(NS_LV, 'governorate')}</select></div><div class="grow">${fld('n_g', 'المحافظة (للمحافظة/المديرية)', '', 'maxlength="40"')}</div><div class="grow">${fld('n_d', 'المديرية (للمديرية)', '', 'maxlength="80"')}</div></div>
  <p class="mt-3"><button class="btn pri" data-a="nsadd">إنشاء الحساب</button></p><p class="muted">اسم المحافظة كما في القائمة الرسمية (مثل: صنعاء، عدن، تعز، حضرموت…). تُعرض كلمة السر المؤقتة مرة واحدة.</p></div>
  <div class="card mt-4"><h2>الحسابات (${r.rows.length})</h2><div class="scroll">${tableHtml(['المستخدم', 'الاسم', 'المستوى', 'المحافظة', 'المديرية', 'الحالة', ''], r.rows.map(x => [esc(x.username), esc(x.name), esc(x.level_ar), esc(x.governorate || '—'), esc(x.district || '—'), x.status === 'active' ? 'نشط' : 'موقوف',
    `<button class="btn sm ${x.status === 'active' ? 'danger' : 'pri'}" data-a="nsst" data-id="${x.id}" data-v="${x.status === 'active' ? 'suspended' : 'active'}">${x.status === 'active' ? 'إيقاف' : 'تفعيل'}</button>`]), true)}</div></div>`;
}
ACT.nsadd = async () => {
  const r = await act(() => api('/api/national/accounts', { method: 'POST', body: { username: $('#n_u').value, name: $('#n_n').value, level: $('#n_l').value, governorate: $('#n_g').value.trim(), district: $('#n_d').value } }), 'تم إنشاء الحساب');
  if (r) { modal(`<p>اسم المستخدم: <b dir="ltr">${esc(r.username)}</b></p><p>كلمة السر المؤقتة (تُعرض مرة واحدة): <b dir="ltr">${esc(r.temp_password)}</b></p><p class="muted">سلّمها للجهة بقناة آمنة ويُطلب منها تغييرها فوراً.</p>`, { title: 'بيانات الدخول' }); ns(); }
};
ACT.nsst = async d => { await act(() => api('/api/national/accounts/' + d.id, { method: 'PUT', body: { status: d.v } }), 'تم'); ns(); };

/* تطبيق الجوال: حالة الزر (صيانة/جاهز) + قائمة المنتظرين + إشعارهم */
async function appCard() {
  const box = $('#appdl'); if (!box) return;
  const d = await api('/api/super/app').catch(() => null); if (!d) { box.textContent = 'تعذّر تحميل بيانات التطبيق'; return; }
  box.innerHTML = `<h2>زر «تنزيل التطبيق»</h2><p class="muted">في وضع «صيانة» يرى المستخدم رسالة ويترك بريده. عند «جاهز» يفتح الزر رابط التنزيل.</p>
  <label for="ap_m">الحالة</label><select id="ap_m">${opts([['maintenance', 'تحت الصيانة'], ['ready', 'جاهز للتنزيل']], d.mode)}</select>
  <label for="ap_u" class="mt-2">رابط التنزيل (اختياري؛ بلا رابط يفتح صفحة /app الحالية)</label><input id="ap_u" dir="ltr" value="">
  <p class="mt-2"><button class="btn pri" data-a="apsave">حفظ</button></p>
  <h3 class="mt-4">روابط الخوادم الاحتياطية للتطبيق والموقع</h3>
  <p class="muted">رابط لكل سطر (https فقط، عنوان الموقع بلا مسار). الأول هو الأصلي. إن تعطّل الأول ينتقل التطبيق تلقائياً إلى أول رابط يعمل. <b>يجب أن تشير كل الخوادم إلى قاعدة البيانات نفسها.</b> على الرابط الجديد يلزم تسجيل الدخول مرة واحدة (الجلسة تُحفظ لكل نطاق).</p>
  <label for="ap_mr">الروابط</label><textarea id="ap_mr" dir="ltr" rows="4" spellcheck="false"></textarea>
  <p class="mt-2"><button class="btn pri" data-a="apmsave">حفظ الروابط</button> <button class="btn" data-a="apmtest">اختبار الروابط الآن</button></p><ul class="flags" id="ap_mt" aria-live="polite"></ul>
  <h3 class="mt-4">المنتظرون: ${d.total} (لم يُشعَروا: ${d.pending})</h3>
  <div class="row"><button class="btn" data-a="apnotify" ${d.pending ? '' : 'disabled'}>إشعار المنتظرين الآن</button><a class="btn" href="#" data-a="apexp">تنزيل القائمة CSV</a></div>
  <ul class="flags mt-2" id="apl"></ul>`;
  $('#ap_u').value = d.url || ''; $('#ap_mr').value = d.mirrors || '';
  const ul = $('#apl'); d.items.slice(0, 100).forEach(r => { const li = document.createElement('li'); li.textContent = `${r.email} — ${r.at}${r.notified ? ' ✓ أُشعر' : ''}`; ul.appendChild(li); });
  if (!d.items.length) ul.innerHTML = '<li class="muted">لا أحد بعد</li>';
}
ACT.apsave = async () => { if (await act(() => api('/api/super/app', { method: 'PUT', body: { mode: $('#ap_m').value, url: $('#ap_u').value } }), 'تم الحفظ')) appCard(); };
ACT.apnotify = async () => { if (await ask('إرسال «التطبيق جاهز» لكل من لم يُشعَر بعد؟')) { const r = await act(() => api('/api/super/app/notify-all', { method: 'POST' }), 'أُرسلت الرسائل'); if (r !== false) appCard(); } };
ACT.apexp = async (d, el, ev) => { if (ev && ev.preventDefault) ev.preventDefault(); const r = await fetch('/api/super/app/export', { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }); if (!r.ok) return toast('تعذّر التنزيل', true); const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = 'app_waitlist.csv'; a.click(); };

ACT.apmsave = async () => { const r = await act(() => api('/api/super/app/mirrors', { method: 'PUT', body: { text: $('#ap_mr').value } }), 'حُفظت الروابط'); if (r) $('#ap_mr').value = r.mirrors.join('\n'); };
ACT.apmtest = async () => {
  const ul = $('#ap_mt'); ul.innerHTML = '';
  const list = $('#ap_mr').value.split(/[\s,;]+/).map(x => x.trim().replace(/\/+$/, '')).filter(x => /^https:\/\//.test(x));
  if (!list.length) { ul.innerHTML = '<li class="muted">لا روابط</li>'; return; }
  for (const u of list) {
    const li = document.createElement('li'); li.textContent = u + ' … جارٍ الفحص'; ul.appendChild(li);
    const t0 = performance.now();
    try { const c = new AbortController(), tm = setTimeout(() => c.abort(), 8000); const r = await fetch(u + '/api/app/health', { signal: c.signal, cache: 'no-store' }); clearTimeout(tm); const j = await r.json(); li.textContent = `${u} — ${r.ok && j.ok ? '✅ يعمل' : '❌ استجابة غير سليمة (' + r.status + ')'} (${Math.round(performance.now() - t0)}ms${j.v ? ' • الإصدار ' + j.v : ''})`; }
    catch (e) { li.textContent = `${u} — ❌ لا يعمل أو لا يسمح بالفحص من المتصفح (قد يكون موقوفاً أو بإصدار أقدم بلا هذه الميزة)`; }
  }
};
