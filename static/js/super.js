/* لوحة مدير النظام: المعيدون والدكاترة، الإعلانات، الاشتراكات بلا إعلانات، إعدادات المنصة، الأحداث. */
let ME = null, AD = null;
const view = () => $('#view');
const TABS = [['ov', 'نظرة عامة', 'home'], ['te', 'المعيدون والدكاترة', 'users'], ['in', 'المؤسسات والطلبات', 'users'], ['bl', 'الاشتراكات والفوترة', 'key'], ['ad', 'الإعلانات', 'chart'], ['sub', 'اشتراكات بلا إعلانات', 'key'], ['bk', 'البنية والنسخ الاحتياطي', 'chart'], ['pf', 'إعدادات المنصة', 'gear'], ['ev', 'الأحداث', 'bell'], ['pw', 'كلمة السر', 'lock']];
const fld = (id, label, v, extra = '') => `<label for="${id}">${esc(label)}</label><input id="${id}" value="${esc(v)}" ${extra}>`;
const ckb = (id, label, on) => `<label class="check"><input type="checkbox" id="${id}"${on ? ' checked' : ''}> ${esc(label)}</label>`;

function go(id) {
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, te, in: inst, bl, ad, sub, bk, pf, ev, pw }[id];
  Promise.resolve(f()).then(() => { a11y(view()); view().focus({ preventScroll: true }); }).catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
}
ACT.nav = d => go(d.id);

async function ov() {
  const o = await api('/api/super/overview');
  const st = (n, t) => `<div class="card stat"><b>${n}</b><span>${esc(t)}</span></div>`;
  view().innerHTML = `<div class="page-head"><h1>نظرة عامة على المنصة</h1></div>
  <div class="grid">${st(o.teachers, 'معيدون ودكاترة')}${st(o.teachers_active, 'حسابات نشطة')}${st(o.teachers_pending, 'بانتظار تأكيد البريد')}${st(o.students, 'طلاب')}${st(o.logins_24h, 'تسجيلات دخول (24 س)')}${st(o.quizzes_24h, 'كويزات سُلّمت (24 س)')}${st(o.high_24h, 'تنبيهات خطيرة (24 س)')}${st(o.mail_pending, 'رسائل بريد معلّقة')}</div>
  <div class="card mt-4"><h2>الحالة</h2><ul class="flags"><li>الإعلانات: ${o.ads_on ? 'مفعّلة' : 'متوقفة (فعّلها من تبويب الإعلانات)'}</li><li>مزوّد البريد: ${esc(o.mail)}</li><li>رسائل بريد فاشلة: ${o.mail_failed}</li><li>الإصدار: <span class="ltr">${esc(o.version)}</span></li></ul>
  ${o.warnings.length ? `<h3 class="mt-4">تحذيرات الإعداد</h3><ul class="flags">${o.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}</div>`;
}

async function te() {
  const st = $('#tst') ? $('#tst').value : '', q = $('#tq') ? $('#tq').value : '';
  const d = await api('/api/super/teachers?' + qs({ status: st, q }));
  const STAT = { active: 'نشط', pending: 'بانتظار التأكيد', suspended: 'موقوف' };
  const rows = d.map(t => [esc(t.name || t.username), ltr(t.username), esc(t.kind), esc(t.institution), STAT[t.status] || t.status, String(t.students), String(t.quizzes), esc(t.last_login || '—'),
    `<div class="row">${t.status === 'active' ? (t.primary ? '' : `<button class="btn sm" data-a="tst" data-id="${t.id}" data-s="suspended">إيقاف</button>`) : `<button class="btn sm pri" data-a="tst" data-id="${t.id}" data-s="active">تفعيل</button>`}${t.primary ? '' : `<button class="btn sm danger" data-a="tdel" data-id="${t.id}" data-n="${esc(t.username)}">حذف</button>`}</div>`]);
  view().innerHTML = `<div class="page-head"><h1>المعيدون والدكاترة</h1></div>
  <div class="card"><div class="row"><div class="grow"><label for="tq">بحث</label><input id="tq" value="${esc(q)}" placeholder="الاسم أو المستخدم أو البريد"></div>
  <div class="grow"><label for="tst">الحالة</label><select id="tst">${opts([['active', 'نشط'], ['pending', 'بانتظار التأكيد'], ['suspended', 'موقوف']], st, 'الكل')}</select></div>
  <button class="btn pri" data-a="tfind">بحث</button></div></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['الاسم', 'المستخدم', 'النوع', 'الجامعة', 'الحالة', 'طلاب', 'كويزات', 'آخر دخول', ''], rows, true)}</div></div>`;
}
ACT.tfind = () => te();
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
  <div class="card mt-4"><h2>سياسة وثائق التسجيل</h2>${ckb('p_open', 'تسجيل المؤسسات مفتوح', p.inst_reg_open !== '0')}${fld('p_types', 'الأنواع المسموحة (pdf,jpg,png,webp)', p.inst_doc_types, 'dir="ltr"')}${fld('p_mb', 'أقصى حجم للملف (MB)', p.inst_doc_max_mb, 'type="number" min="1" max="25"')}${fld('p_cnt', 'أقصى عدد وثائق للطلب', p.inst_doc_max_count, 'type="number" min="1" max="20"')}<p class="mt-3"><button class="btn pri" data-a="ipol">حفظ السياسة</button></p></div>`;
}
ACT.ifind = () => { INST.st = $('#ist').value; INST.q = $('#iq').value; return inst(); };
ACT.ipol = async () => { await act(() => api('/api/super/inst/policy', { method: 'PUT', body: { inst_doc_types: $('#p_types').value, inst_doc_max_mb: +$('#p_mb').value, inst_doc_max_count: +$('#p_cnt').value, inst_reg_open: $('#p_open').checked } }), 'تم الحفظ'); };
ACT.iopen = async d => {
  const a = await api('/api/super/inst/applications/' + encodeURIComponent(d.ref));
  const info = [['النوع', a.type], ['الاسم الرسمي', a.name], ['الدولة / المدينة', a.country + ' / ' + a.city], ['العنوان', a.address], ['الموقع', a.website], ['المسؤول', a.contact + ' — ' + a.title], ['البريد', a.email], ['الهاتف', a.phone], ['الطلاب المتوقع', a.students], ['الموظفون المتوقع', a.staff], ['الحالة', a.label]];
  const dm = modal(`<ul class="flags">${info.map(([k, v]) => `<li>${esc(k)}: <b>${esc(String(v || '—'))}</b></li>`).join('')}</ul>
  <h3 class="mt-3">الوثائق (${a.docs.length})</h3><ul class="flags">${a.docs.map(x => `<li>${esc(x.name)} · ${Math.round(x.size / 1024)}KB · <span class="ltr">${esc(x.sha256)}</span> <button class="btn sm" data-a="idoc" data-id="${x.id}" data-n="${esc(x.name)}">تنزيل</button></li>`).join('') || '<li>لا وثائق</li>'}</ul>
  ${a.internal ? `<h3 class="mt-3">ملاحظات داخلية</h3><pre class="muted">${esc(a.internal)}</pre>` : ''}
  ${['approved', 'cancelled'].includes(a.status) ? '' : `<label for="rn">ملاحظة لمقدم الطلب (إلزامية للرفض/الاستكمال)</label><textarea id="rn" rows="3" maxlength="600"></textarea><label for="ri">ملاحظة داخلية</label><textarea id="ri" rows="2" maxlength="2000"></textarea>
  <div class="row mt-3"><button class="btn pri" data-a="irev" data-ref="${esc(a.ref)}" data-x="approve">قبول وإرسال الدعوة</button><button class="btn" data-a="irev" data-ref="${esc(a.ref)}" data-x="need_info">طلب استكمال</button><button class="btn danger" data-a="irev" data-ref="${esc(a.ref)}" data-x="reject">رفض</button></div>`}`, { title: a.name });
  dm.dataset.ref = a.ref;
};
ACT.idoc = d => download('/api/super/inst/docs/' + d.id, d.n || 'document');
ACT.irev = async (d, el) => {
  if (d.x === 'approve' && !(await ask('قبول المؤسسة وإنشاء حساب مديرها وإرسال دعوة التفعيل؟', { ok: 'قبول' }))) return;
  const r = await act(() => api(`/api/super/inst/applications/${encodeURIComponent(d.ref)}/review`, { method: 'POST', body: { action: d.x, notes: $('#rn').value, internal: $('#ri').value } }), 'تم');
  if (r) { el.closest('dialog').close(); inst(); }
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

async function ad() {
  const r = await api('/api/super/ads'); AD = r;
  const c = r.config, pages = {};
  Object.entries(r.slots).forEach(([k, v]) => (pages[v.page] = pages[v.page] || []).push([k, v.label]));
  const PG = { landing: 'الصفحة الترحيبية', login: 'تسجيل الدخول', admin: 'لوحة المعيد', student: 'بوابة الطالب', materials: 'المواد والتعليقات' };
  const slotHtml = ([k, l]) => `<div class="slotrow"><div class="row between">${ckb('so_' + k, l, c.slots[k].on)}<code class="code ltr">${esc(k)}</code></div><textarea id="sc_${k}" aria-label="كود ${esc(l)}" spellcheck="false" placeholder="الصق كود الإعلان هنا">${esc(c.slots[k].code)}</textarea></div>`;
  const momHtml = ([k, l]) => { const m = c.moments[k]; return `<div class="slotrow"><div class="row">${ckb('mo_' + k, l, m.on)}<div class="grow"><label for="me_${k}">يظهر كل (مرة)</label><input id="me_${k}" type="number" min="1" max="50" value="${m.every}"></div><div class="grow"><label for="ms_${k}">عدّاد (ثانية)</label><input id="ms_${k}" type="number" min="3" max="30" value="${m.seconds}"></div></div><textarea id="mc_${k}" aria-label="كود ${esc(l)}" spellcheck="false" placeholder="الصق كود الإعلان البيني هنا">${esc(m.code)}</textarea></div>`; };
  view().innerHTML = `<div class="page-head"><h1>الإعلانات</h1><button class="btn pri" data-a="adsave">حفظ كل الإعدادات</button></div>
  <div class="card"><h2>كيف تربط شبكة الإعلانات؟</h2><ol class="flags"><li>سجّل في شبكة (مثل Google AdSense) وأضف موقعك، وانسخ ملف <span class="ltr">ads.txt</span> الذي يعطيك إياه المزوّد إلى حقل «محتوى ads.txt» أدناه (يُخدَم على <span class="ltr">/ads.txt</span>).</li><li>إن أعطاك المزوّد «سكربت عام» يوضع مرة واحدة في رأس الصفحات فضعه في حقل «السكربت العام».</li><li>أنشئ وحدات إعلانية، والصق كود كل وحدة في المكان الذي تريده من القوائم أدناه. لا حاجة لتعديل أي ملف.</li><li>فعّل «تشغيل الإعلانات» ثم احفظ. أي مكان فارغ لا يظهر.</li></ol>
  <p class="muted">لا تظهر الإعلانات داخل الكويز ولا في نافذة التحضير؛ لأن الإعلان يسرق تركيز الصفحة فيُسجَّل كمخالفة ويفسد معيار منع الغش.</p></div>
  <div class="card mt-4 adcfg"><h2>عام</h2>${ckb('a_en', 'تشغيل الإعلانات على كل المنصة', c.enabled)}
  <label for="a_head">السكربت العام للشبكة (اختياري)</label><textarea id="a_head" spellcheck="false">${esc(c.head_code)}</textarea>
  <label for="a_txt">محتوى ads.txt</label><textarea id="a_txt" spellcheck="false">${esc(c.ads_txt)}</textarea>
  <h3 class="mt-4">من يرى الإعلانات؟</h3><div class="row">${ckb('r_guest', 'الزوار', c.roles.guest)}${ckb('r_student', 'الطلاب', c.roles.student)}${ckb('r_admin', 'المعيد الأصل', c.roles.admin)}${ckb('r_teacher', 'المعيدون/الدكاترة الجدد', c.roles.teacher)}</div></div>
  <div class="card mt-4 adcfg"><h2>أماكن البانرات</h2>${Object.entries(pages).map(([p, arr]) => `<h3 class="mt-3">${esc(PG[p] || p)}</h3>${arr.map(slotHtml).join('')}`).join('')}</div>
  <div class="card mt-4 adcfg"><h2>الإعلانات البينية (نافذة بعدّاد)</h2>${Object.entries(r.moments).map(momHtml).join('')}</div>
  <div class="card mt-4 adcfg"><h2>زر الاشتراك بلا إعلانات</h2>${ckb('s_on', 'إظهار زر الاشتراك للمستخدمين', c.sub_on)}${fld('s_label', 'نص الزر', c.sub_label)}${fld('s_note', 'ملاحظة تظهر في نافذة الاشتراك', c.sub_note)}${fld('s_url', 'رابط دفع مباشر (اختياري)', c.sub_url, 'dir="ltr"')}
  <label for="s_code">كود المحفظة / زر الدفع (HTML)</label><textarea id="s_code" spellcheck="false" placeholder="الصق كود محفظتك هنا">${esc(c.sub_code)}</textarea>
  <p class="muted mt-3">بعد دفع المستخدم، فعّل له الاشتراك من تبويب «اشتراكات بلا إعلانات».</p></div>
  <p class="mt-4"><button class="btn pri" data-a="adsave">حفظ كل الإعدادات</button></p>`;
}
ACT.adsave = async () => {
  const g = id => $('#' + id), slots = {}, moments = {};
  Object.keys(AD.slots).forEach(k => (slots[k] = { on: g('so_' + k).checked, code: g('sc_' + k).value }));
  Object.keys(AD.moments).forEach(k => (moments[k] = { on: g('mo_' + k).checked, every: +g('me_' + k).value || 1, seconds: +g('ms_' + k).value || 5, code: g('mc_' + k).value }));
  const body = { enabled: g('a_en').checked, head_code: g('a_head').value, ads_txt: g('a_txt').value, slots, moments,
    roles: { guest: g('r_guest').checked, student: g('r_student').checked, admin: g('r_admin').checked, teacher: g('r_teacher').checked },
    sub_on: g('s_on').checked, sub_label: g('s_label').value, sub_note: g('s_note').value, sub_url: g('s_url').value, sub_code: g('s_code').value };
  await act(() => api('/api/super/ads', { method: 'PUT', body }), 'تم حفظ إعدادات الإعلانات');
};

async function sub() {
  view().innerHTML = `<div class="page-head"><h1>اشتراكات بلا إعلانات</h1></div>
  <div class="card"><label for="uq">ابحث عن مستخدم (اسم/مستخدم/بريد)</label><div class="row"><input class="grow" id="uq" placeholder="حرفان على الأقل"><button class="btn pri" data-a="ufind">بحث</button></div></div><div id="ures" class="card mt-4"><p class="muted">ابحث لمنح اشتراك أو إلغائه.</p></div>`;
}
ACT.ufind = async () => {
  const d = await api('/api/super/users?q=' + encodeURIComponent($('#uq').value));
  $('#ures').innerHTML = `<div class="scroll">${tableHtml(['الاسم', 'المستخدم', 'الدور', 'اشتراك حتى', ''], d.map(u => [esc(u.name || u.username), ltr(u.username), esc(u.role), esc(u.ad_free || '—'),
    `<div class="row"><button class="btn sm pri" data-a="adf" data-id="${u.id}" data-d="30">+30 يوماً</button><button class="btn sm" data-a="adf" data-id="${u.id}" data-d="365">+سنة</button><button class="btn sm danger" data-a="adf" data-id="${u.id}" data-d="0">إلغاء</button></div>`]), true)}</div>`;
};
ACT.adf = async d => { const r = await act(() => api(`/api/super/users/${d.id}/adfree`, { method: 'POST', body: { days: +d.d } }), 'تم'); if (r) ACT.ufind(); };

async function bk() {
  const [b, sy] = await Promise.all([api('/api/super/backups'), api('/api/super/system')]);
  const KIND = { daily: 'يومية', weekly: 'أسبوعية', monthly: 'شهرية', manual: 'يدوية' };
  const mb = n => (n / 1048576).toFixed(n > 1048576 * 10 ? 0 : 1) + ' MB';
  const rows = b.items.map(r => [esc(r.at.replace('T', ' ').slice(0, 16)), KIND[r.kind] || r.kind, r.ok ? (r.verified ? 'ناجحة ✓ ومُختبرة' : 'ناجحة (غير مُختبرة)') : 'فشلت/محذوفة', mb(r.size), String(r.rows),
    esc(r.dests.map(d => (d.ok ? '✓ ' : '✗ ') + d.name).join(' · ') || r.detail)]);
  view().innerHTML = `<div class="page-head"><h1>البنية والنسخ الاحتياطي</h1><button class="btn pri" data-a="bkrun"${b.running ? ' disabled' : ''}>${b.running ? 'جارٍ النسخ…' : 'نسخة احتياطية الآن'}</button></div>
  <div class="grid"><div class="card stat"><b>${esc(sy.db)}</b><span>قاعدة البيانات</span></div><div class="card stat"><b>${esc(sy.cache)}</b><span>الكاش وحدود المعدل</span></div>
  <div class="card stat"><b>${b.destinations.length}</b><span>وجهات النسخ</span></div><div class="card stat"><b>${b.last_verified ? 'نعم' : 'لا'}</b><span>اختُبرت استعادة نسخة</span></div></div>
  <div class="card mt-4"><h2>الوجهات والتشفير</h2><ul class="flags">${b.destinations.map(d => `<li>${esc(d.name)} <span class="muted">(${d.type === 's3' ? 'تخزين سحابي S3' : 'مجلد'})</span></li>`).join('')}
  <li>التشفير: AES-256 بمفتاح من ${esc(b.encrypted_with)}</li><li>الجدولة: كل ${b.every_hours} ساعة ${b.enabled ? '' : '(متوقفة)'} · آخر نسخة ناجحة: ${esc(b.last_ok ? b.last_ok.replace('T', ' ').slice(0, 16) : '—')}</li></ul>
  <p class="muted">الاستعادة تتم بأمر <span class="ltr">python tools/restore.py</span> (راجع BACKUP_GUIDE.md) وليس من الواجهة، لتفادي الاستعادة الخاطئة فوق بيانات حية.</p></div>
  ${sy.warnings.length ? `<div class="card mt-4"><h2>تحذيرات</h2><ul class="flags">${sy.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
  <div class="card mt-4"><h2>آخر النسخ</h2><div class="scroll">${tableHtml(['الوقت', 'النوع', 'الحالة', 'الحجم', 'الصفوف', 'الوجهات'], rows)}</div></div>`;
}
ACT.bkrun = async () => { const r = await act(() => api('/api/super/backups/run', { method: 'POST' }), 'بدأت النسخة؛ حدّث الصفحة بعد دقيقة'); if (r) setTimeout(bk, 4000); };

async function pf() {
  const p = await api('/api/super/platform');
  view().innerHTML = `<div class="page-head"><h1>إعدادات المنصة</h1></div><div class="card">
  ${ckb('p_reg', 'السماح بتسجيل معيدين/دكاترة جدد', p.reg_open !== '0')}
  ${fld('p_ms', 'الحد الأقصى للطلاب لكل معيد', p.max_students, 'type="number" min="1"')}${fld('p_mu', 'الحد الأقصى لحجم الملف المرفوع (MB)', p.max_upload_mb, 'type="number" min="1"')}
  ${fld('p_tz', 'فرق التوقيت عن UTC (ساعات)', p.tz_offset, 'type="number" step="0.5"')}${fld('p_lf', 'محاولات الدخول الفاشلة قبل القفل', p.max_login_fails, 'type="number" min="1"')}${fld('p_lm', 'مدة القفل (دقائق)', p.lockout_minutes, 'type="number" min="1"')}
  ${ckb('p_bd', 'منع الجهاز المشترك بين حسابين', p.block_shared_device === '1')}
  <p class="mt-4"><button class="btn pri" data-a="pfsave">حفظ</button></p></div>`;
}
ACT.pfsave = () => { const g = id => $('#' + id); return act(() => api('/api/super/platform', { method: 'PUT', body: { reg_open: g('p_reg').checked ? '1' : '0', max_students: g('p_ms').value, max_upload_mb: g('p_mu').value, tz_offset: g('p_tz').value, max_login_fails: g('p_lf').value, lockout_minutes: g('p_lm').value, block_shared_device: g('p_bd').checked ? '1' : '0' } }), 'تم الحفظ'); };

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
