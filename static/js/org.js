/* بوابة المؤسسة: الهيكل، المستخدمون، تفويض الصلاحيات، سجل التدقيق. كل الصلاحيات تُفرض على الخادم؛ الإخفاء هنا للتيسير فقط. */
let ME = null, O = null, US = { role: '', q: '', unit: '' };
const view = () => $('#view');
const fld = (id, label, v = '', extra = '') => `<label for="${id}">${esc(label)}</label><input id="${id}" value="${esc(v)}" ${extra}>`;
const has = p => O.perms.includes(p);

function tabs() {
  const t = [['ov', 'نظرة عامة', 'home']];
  if (has('units.manage') || O.whole || O.role === 'dept_head') t.push(['un', 'الهيكل', 'users']);
  if (has('users.manage')) t.push(['us', 'المستخدمون', 'users']);
  if (has('grants.delegate')) t.push(['gr', 'الصلاحيات', 'key']);
  if (O.role === 'owner' || O.role === 'admin') t.push(['au', 'سجل التدقيق', 'bell']);
  t.push(['pw', 'كلمة السر', 'lock']);
  return t;
}
function go(id) {
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, un, us, gr, au, pw }[id];
  Promise.resolve(f()).then(() => { a11y(view()); view().focus({ preventScroll: true }); }).catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
}
ACT.nav = d => go(d.id);

async function ov() {
  const u = await api('/api/org/units'); const n = u.rows.length;
  view().innerHTML = `<div class="page-head"><h1>${esc(O.institution.name)}</h1></div>
  <div class="card"><ul class="flags"><li>دورك: <b>${esc(O.role_label)}</b></li><li>النطاق: <b>${O.whole ? 'كل المؤسسة' : 'وحداتك وما تحتها فقط'}</b></li><li>عدد الوحدات الظاهرة لك: <b>${n}</b></li><li>صلاحياتك: ${O.perms.map(p => esc(O.all_perms[p] || p)).join('، ') || 'لا شيء'}</li></ul>
  ${O.legacy_tools ? '<p class="mt-3"><a class="btn pri" href="/admin">أدوات الحضور والاختبارات والتقارير</a></p>' : ''}</div>`;
}

/* ───── الهيكل ───── */
const TREE = { school: { '': ['stage'], stage: ['grade'], grade: ['section'] }, university: { '': ['faculty'], faculty: ['department'], department: ['specialization'], specialization: ['level'], level: ['group'] }, college: { '': ['department'], department: ['specialization'], specialization: ['level'], level: ['group'] }, institute: { '': ['program'], program: ['cohort'], cohort: ['group'] }, quran: { '': ['track'], track: ['halaqa'] } };
let UN = [];
async function un() {
  UN = (await api('/api/org/units')).rows;
  const depth = x => (x.path.match(/\//g).length - 2);
  const rows = UN.map(x => [`<span class="ind${Math.min(depth(x), 5)}">${esc(x.kind_label)}: <b>${esc(x.name)}</b></span>`, esc(x.code || '—'), esc(x.head || '—'), String(x.members),
    `<div class="row">${(TREE[O.institution.type] || {})[x.kind] ? `<button class="btn sm" data-a="uadd" data-id="${x.id}">+ إضافة تحتها</button>` : ''}<button class="btn sm" data-a="uarc" data-id="${x.id}">أرشفة</button></div>`]);
  view().innerHTML = `<div class="page-head"><h1>الهيكل</h1>${O.whole && has('units.manage') ? '<button class="btn pri" data-a="uadd" data-id="">+ إضافة وحدة رئيسية</button>' : ''}</div>
  <div class="card"><div class="scroll">${tableHtml(['الوحدة', 'الرمز', 'المدير', 'الأعضاء', ''], rows, true)}</div></div>`;
}
ACT.uadd = d => {
  const parent = UN.find(x => String(x.id) === d.id); const kinds = (TREE[O.institution.type] || {})[parent ? parent.kind : ''] || [];
  if (!kinds.length) return toast('لا مستوى أدنى هنا', true);
  const m = modal(`${parent ? `<p class="muted">تحت: ${esc(parent.name)}</p>` : ''}<label for="uk">النوع</label><select id="uk">${kinds.map(k => `<option value="${k}">${esc(O.kinds[k])}</option>`).join('')}</select>${fld('un_', 'الاسم')}${fld('uc', 'الرمز (اختياري)')}<p class="mt-3"><button class="btn pri" id="usv">حفظ</button></p>`, { title: 'إضافة وحدة' });
  m.querySelector('#usv').onclick = async () => { const r = await act(() => api('/api/org/units', { method: 'POST', body: { kind: $('#uk').value, name: $('#un_').value, code: $('#uc').value, parent_id: parent ? parent.id : null } }), 'أُضيفت'); if (r) { m.close(); un(); } };
};
ACT.uarc = async d => { if (await ask('أرشفة الوحدة؟ تبقى سجلاتها ولا تُحذف.', { ok: 'أرشفة' })) { await act(() => api('/api/org/units/' + d.id, { method: 'PUT', body: { status: 'archived' } }), 'أُرشفت'); un(); } };

/* ───── المستخدمون ───── */
async function us() {
  if (!UN.length) UN = (await api('/api/org/units')).rows;
  const d = await api('/api/org/users?' + qs({ role: US.role, q: US.q, unit_id: US.unit, limit: 100 }));
  const rows = d.rows.map(t => [`<b>${esc(t.name)}</b><br><small class="ltr">${esc(t.username || t.email)}</small>`, esc(t.role_label), esc(t.units.join('، ') || '—'), esc(t.status === 'invited' ? 'بانتظار التفعيل' : t.status === 'active' ? 'نشط' : 'موقوف'),
    `<div class="row">${t.status === 'invited' ? `<button class="btn sm" data-a="uinv" data-id="${t.id}">إعادة الدعوة</button>` : ''}${t.status === 'suspended' ? `<button class="btn sm pri" data-a="ust" data-id="${t.id}" data-s="active">تفعيل</button>` : `<button class="btn sm danger" data-a="ust" data-id="${t.id}" data-s="suspended">إيقاف</button>`}<button class="btn sm" data-a="uedit" data-id="${t.id}">تعديل</button></div>`]);
  view().innerHTML = `<div class="page-head"><h1>المستخدمون (${d.total})</h1><button class="btn pri" data-a="unew">+ مستخدم جديد</button></div>
  <div class="card"><div class="row"><div class="grow"><label for="fr">الدور</label><select id="fr">${opts(Object.entries(O.roles), US.role, 'الكل')}</select></div><div class="grow"><label for="fq">بحث</label><input id="fq" value="${esc(US.q)}"></div><button class="btn" data-a="ufind">بحث</button></div></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['الاسم', 'الدور', 'الوحدات', 'الحالة', ''], rows, true)}</div></div>`;
  window.__US = d.rows;
}
ACT.ufind = () => { US.role = $('#fr').value; US.q = $('#fq').value; return us(); };
const unitOpts = sel => UN.map(x => `<option value="${x.id}"${(sel || []).includes(x.id) ? ' selected' : ''}>${esc(x.kind_label + ': ' + x.name)}</option>`).join('');
ACT.unew = () => {
  const m = modal(`${fld('nn', 'الاسم الكامل')}<label for="nr">الدور</label><select id="nr">${opts(Object.entries(O.roles), '')}</select>${fld('ne', 'البريد (يُرسل دعوة تفعيل). اتركه فارغاً للطلاب فيُنشأ اسم مستخدم وكلمة سر مؤقتة', '', 'type="email" dir="ltr"')}${fld('nu', 'اسم المستخدم (عند عدم وجود بريد)', '', 'dir="ltr"')}<label for="nun">الوحدات</label><select id="nun" multiple size="6">${unitOpts()}</select><p class="mt-3"><button class="btn pri" id="nsv">إنشاء</button></p>`, { title: 'مستخدم جديد' });
  m.querySelector('#nsv').onclick = async () => {
    const r = await act(() => api('/api/org/users', { method: 'POST', body: { name: $('#nn').value, role: $('#nr').value, email: $('#ne').value, username: $('#nu').value, unit_ids: [...$('#nun').selectedOptions].map(o => +o.value) } }));
    if (!r) return; m.close();
    if (r.temp_password) modal(`<p>اسم المستخدم: <b class="ltr">${esc(r.username)}</b></p><p>كلمة السر المؤقتة: <b class="ltr">${esc(r.temp_password)}</b></p><p class="muted">تظهر مرة واحدة فقط؛ سلّمها للمستخدم.</p>`, { title: 'بيانات الدخول' }); else toast('أُرسلت دعوة التفعيل');
    us();
  };
};
ACT.uedit = d => {
  const t = window.__US.find(x => String(x.id) === d.id);
  const m = modal(`${fld('en', 'الاسم', t.name)}<label for="er">الدور</label><select id="er">${opts(Object.entries(O.roles), t.role)}</select><label for="eun">الوحدات</label><select id="eun" multiple size="6">${unitOpts(t.unit_ids)}</select><p class="mt-3"><button class="btn pri" id="esv">حفظ</button></p>`, { title: t.name });
  m.querySelector('#esv').onclick = async () => { const r = await act(() => api('/api/org/users/' + t.id, { method: 'PUT', body: { name: $('#en').value, role: $('#er').value, unit_ids: [...$('#eun').selectedOptions].map(o => +o.value) } }), 'حُفظ'); if (r) { m.close(); us(); } };
};
ACT.ust = async d => { await act(() => api('/api/org/users/' + d.id, { method: 'PUT', body: { status: d.s } }), 'تم'); us(); };
ACT.uinv = async d => { await act(() => api(`/api/org/users/${d.id}/reinvite`, { method: 'POST' }), 'أُعيدت الدعوة'); };

/* ───── الصلاحيات المفوَّضة ───── */
async function gr() {
  if (!UN.length) UN = (await api('/api/org/units')).rows;
  const [g, u] = await Promise.all([api('/api/org/grants'), api('/api/org/users?limit=100')]);
  const mine = O.perms.filter(p => p !== 'grants.delegate' || O.role === 'owner' || O.role === 'admin');
  const rows = g.rows.map(x => [esc(x.user), esc(x.label), esc(x.unit), esc(x.expires || 'دائمة'), `<button class="btn sm danger" data-a="gdel" data-id="${x.id}">سحب</button>`]);
  view().innerHTML = `<div class="page-head"><h1>الصلاحيات المفوَّضة</h1></div>
  <div class="card"><p class="muted">تمنح فقط ما تملكه أنت، لمن هم أدنى منك رتبةً وضمن نطاقك.</p>
  <label for="gu">المستخدم</label><select id="gu">${u.rows.map(t => `<option value="${t.id}">${esc(t.name + ' — ' + t.role_label)}</option>`).join('')}</select>
  <label for="gp">الصلاحية</label><select id="gp">${mine.map(p => `<option value="${p}">${esc(O.all_perms[p])}</option>`).join('')}</select>
  <label for="gun">النطاق</label><select id="gun">${O.whole ? '<option value="">كل المؤسسة</option>' : ''}${unitOpts()}</select>${fld('gd', 'المدة بالأيام (0 = دائمة)', '0', 'type="number" min="0"')}
  <p class="mt-3"><button class="btn pri" data-a="gadd">منح</button></p></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['المستخدم', 'الصلاحية', 'النطاق', 'تنتهي', ''], rows, true)}</div></div>`;
}
ACT.gadd = async () => { await act(() => api('/api/org/grants', { method: 'POST', body: { user_id: +$('#gu').value, perm: $('#gp').value, unit_id: $('#gun').value ? +$('#gun').value : null, days: +$('#gd').value || 0 } }), 'مُنحت'); gr(); };
ACT.gdel = async d => { await act(() => api('/api/org/grants/' + d.id, { method: 'DELETE' }), 'سُحبت'); gr(); };

async function au() {
  const d = await api('/api/org/audit?limit=150');
  view().innerHTML = `<div class="page-head"><h1>سجل التدقيق</h1></div><div class="card"><div class="scroll">${tableHtml(['الوقت', 'الحدث', 'المستخدم', 'الهدف', 'التفاصيل'], d.rows.map(e => [e.at, e.kind, e.actor || '—', e.target, e.detail]))}</div></div>`;
}
async function pw() {
  view().innerHTML = `<div class="page-head"><h1>تغيير كلمة السر</h1></div><div class="card"><label for="o">الحالية</label><input id="o" type="password" dir="ltr" autocomplete="current-password"><label for="n">الجديدة (10 أحرف على الأقل)</label><input id="n" type="password" dir="ltr" autocomplete="new-password"><p class="mt-4"><button class="btn pri" data-a="pwsave">تغيير</button></p></div>`;
}
ACT.pwsave = () => { if ($('#n').value.length < 10) return toast('كلمة السر الجديدة قصيرة', true); return act(() => api('/api/change-password', { method: 'POST', body: { old: $('#o').value, new: $('#n').value } }), 'تم التغيير'); };

(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  if (!ME.institution_id) return (location.href = ME.home || '/admin');
  O = await api('/api/org/me');
  shell({ items: tabs().map(t => ({ id: t[0], t: t[1], i: t[2] })), who: `<b>${esc(ME.name)}</b>${esc(O.role_label)}`, status: false });
  go('ov');
})();
