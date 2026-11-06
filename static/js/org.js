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
  if (has('admissions.manage')) t.push(['ad', 'طلبات القبول', 'users']);
  if (O.institution.type === 'quran' && has('quran.log')) t.push(['qr', 'متابعة الحفظ', 'home']);
  if (O.role === 'owner' || O.role === 'admin') t.push(['cf', 'الإعدادات والقوالب', 'key'], ['au', 'سجل التدقيق', 'bell']);
  if (O.role === 'owner') t.push(['bl', 'الاشتراك', 'key']);
  t.push(['pw', 'كلمة السر', 'lock']);
  return t;
}
function go(id) {
  if (id === 'bl') return (location.href = '/billing');
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, un, us, gr, au, pw, ad, qr, cf }[id];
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

/* ───── طلبات القبول ───── */
let AD = { st: 'review', q: '' };
async function ad() {
  const d = await api('/api/org/admissions?' + qs({ status: AD.st, q: AD.q, limit: 100 }));
  const rows = d.rows.map(a => [`<b>${esc(a.name)}</b><br><small class="ltr">${esc(a.ref)}</small>`, esc(a.unit || '—'), esc(a.label), esc(a.created), `<button class="btn sm pri" data-a="aopen" data-ref="${esc(a.ref)}">مراجعة</button>`]);
  view().innerHTML = `<div class="page-head"><h1>طلبات القبول (${d.total})</h1></div>
  <div class="card"><div class="row"><div class="grow"><label for="ast">الحالة</label><select id="ast">${opts([['review', 'قيد المراجعة'], ['need_info', 'مطلوب استكمال'], ['approved', 'مقبول'], ['rejected', 'مرفوض']], AD.st, 'الكل')}</select></div><div class="grow"><label for="aq">بحث</label><input id="aq" value="${esc(AD.q)}"></div><button class="btn" data-a="afind">بحث</button></div>
  ${O.whole ? '<p class="muted mt-2">رابط التقديم للطلاب: <b class="ltr">' + esc(location.origin) + '/join</b></p>' : ''}</div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['المتقدم', 'الوحدة المطلوبة', 'الحالة', 'التاريخ', ''], rows, true)}</div></div>`;
}
ACT.afind = () => { AD.st = $('#ast').value; AD.q = $('#aq').value; return ad(); };
ACT.aopen = async d => {
  if (!UN.length) UN = (await api('/api/org/units')).rows;
  const a = await api('/api/org/admissions/' + encodeURIComponent(d.ref));
  const info = [['الاسم', a.name], ['البريد', a.email], ['الهاتف', a.phone], ['ولي الأمر', (a.guardian || '') + ' ' + (a.guardian_phone || '')], ['السابق', a.previous], ['ملاحظات', a.notes], ['المطلوب', a.unit], ['الحالة', a.label]];
  const done = a.status === 'approved';
  const m = modal(`<ul class="flags">${info.map(([k, v]) => `<li>${esc(k)}: <b>${esc(String(v || '—'))}</b></li>`).join('')}</ul>
  <h3 class="mt-3">الوثائق (${a.docs.length})</h3><ul class="flags">${a.docs.map(x => `<li>${esc(x.name)} · ${Math.round(x.size / 1024)}KB <button class="btn sm" data-a="adoc" data-id="${x.id}" data-n="${esc(x.name)}">تنزيل</button></li>`).join('') || '<li>لا وثائق</li>'}</ul>
  ${done ? '<p class="muted mt-3">قُبل الطلب.</p>' : `<label for="au_">الوحدة التي يُقبل فيها</label><select id="au_">${'<option value="">كما طُلب</option>' + UN.map(x => `<option value="${x.id}">${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select>
  ${a.email ? '' : fld('aun', 'اسم مستخدم للطالب (لا بريد له)', '', 'dir="ltr"')}
  <label for="an">ملاحظة لمقدم الطلب (إلزامية للرفض/الاستكمال)</label><textarea id="an" rows="2" maxlength="600"></textarea>
  <div class="row mt-3"><button class="btn pri" data-a="arev" data-ref="${esc(a.ref)}" data-x="approve">قبول وإنشاء حساب</button><button class="btn" data-a="arev" data-ref="${esc(a.ref)}" data-x="need_info">طلب استكمال</button><button class="btn danger" data-a="arev" data-ref="${esc(a.ref)}" data-x="reject">رفض</button></div>`}`, { title: a.name });
};
ACT.adoc = d => download('/api/org/admissions/docs/' + d.id, d.n || 'document');
ACT.arev = async (d, el) => {
  const body = { action: d.x, notes: $('#an').value, unit_id: $('#au_').value ? +$('#au_').value : null, username: $('#aun') ? $('#aun').value : '' };
  const r = await act(() => api(`/api/org/admissions/${encodeURIComponent(d.ref)}/review`, { method: 'POST', body }), 'تم');
  if (!r) return; el.closest('dialog').close();
  if (r.temp_password) modal(`<p>اسم المستخدم: <b class="ltr">${esc(r.username)}</b></p><p>كلمة السر المؤقتة: <b class="ltr">${esc(r.temp_password)}</b></p><p class="muted">تظهر مرة واحدة.</p>`, { title: 'بيانات دخول الطالب' });
  ad();
};

/* ───── متابعة الحفظ ───── */
async function qr() {
  const [su, us_] = await Promise.all([api('/api/org/quran/surahs'), api('/api/org/users?role=student&limit=100')]);
  window.__SU = su;
  view().innerHTML = `<div class="page-head"><h1>متابعة الحفظ والمراجعة</h1></div><div class="card">
  <label for="qs">الطالب</label><select id="qs">${us_.rows.map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}</select>
  <label for="qk">النوع</label><select id="qk">${opts(Object.entries(su.kinds), 'hifz')}</select>
  <label for="qsu">السورة</label><select id="qsu">${su.rows.map((n, i) => `<option value="${i + 1}">${i + 1}. ${esc(n)}</option>`).join('')}</select>
  ${fld('qf', 'من آية', '1', 'type="number" min="1" max="286"')}${fld('qt', 'إلى آية', '1', 'type="number" min="1" max="286"')}${fld('qq', 'التقييم (0–5)', '5', 'type="number" min="0" max="5"')}${fld('qn', 'ملاحظة')}
  <p class="mt-3 row"><button class="btn pri" data-a="qadd">تسجيل</button><button class="btn" data-a="qview">عرض سجل الطالب</button></p></div><div id="qout" class="card mt-4 hide"></div>`;
}
ACT.qadd = async () => { await act(() => api('/api/org/quran/logs', { method: 'POST', body: { student_id: +$('#qs').value, kind: $('#qk').value, surah: +$('#qsu').value, from_ayah: +$('#qf').value, to_ayah: +$('#qt').value, rating: +$('#qq').value, note: $('#qn').value } }), 'سُجّل'); };
ACT.qview = async () => {
  const d = await api('/api/org/quran/logs?student_id=' + $('#qs').value + '&limit=100'); const o = $('#qout'); o.classList.remove('hide');
  o.innerHTML = `<h2>${esc(d.student)} — سور بدأ حفظها: ${d.memorized_surahs}</h2><div class="scroll">${tableHtml(['التاريخ', 'النوع', 'السورة', 'من', 'إلى', 'التقييم', 'ملاحظة'], d.rows.map(r => [r.date, r.kind, r.surah, String(r.from), String(r.to), String(r.rating), r.note]))}</div>`;
};

/* ───── الإعدادات والقوالب ───── */
async function cf() {
  const [t, s, tm] = await Promise.all([api('/api/org/seed/templates'), api('/api/org/admissions/settings'), api('/api/org/terms')]);
  const school = t.school, type = O.institution.type;
  view().innerHTML = `<div class="page-head"><h1>الإعدادات والقوالب</h1></div>
  <div class="card"><h2>قوالب الهيكل</h2><p class="muted">تُنشئ الهيكل دفعةً واحدة ولا تكرّر الموجود.</p>
  ${t.rows.length ? `<label for="sT">القالب</label><select id="sT">${t.rows.map(r => `<option value="${esc(r.id)}">${esc(r.label)}</option>`).join('')}</select>` : '<p class="muted">لا قوالب لهذا النوع؛ استخدم الإضافة الجماعية.</p>'}
  ${school ? `${fld('sS', 'عدد الشُّعب لكل صف', '0', 'type="number" min="0" max="10"')}<label class="check"><input type="checkbox" id="sSp"> علمي/أدبي للثاني والثالث الثانوي (اليمن)</label>` : ''}
  ${t.rows.length ? '<p class="mt-3"><button class="btn pri" data-a="seed">إنشاء الهيكل</button></p>' : ''}</div>
  <div class="card mt-4"><h2>إضافة جماعية</h2><label for="bP">تحت الوحدة</label><select id="bP"><option value="">الجذر</option>${UN.concat([]).map(x => `<option value="${x.id}">${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select><label for="bN">الأسماء (اسم في كل سطر)</label><textarea id="bN" rows="5"></textarea><p class="mt-3"><button class="btn" data-a="bulk">إضافة</button></p></div>
  <div class="card mt-4"><h2>القبول وتقديم الطلاب</h2><label class="check"><input type="checkbox" id="cO"${s.open ? ' checked' : ''}> فتح باب التقديم للطلاب</label><label for="cD">الوثائق المطلوبة من المتقدم (نص يظهر له)</label><textarea id="cD" rows="3" maxlength="800">${esc(s.required_docs)}</textarea>${fld('cM', 'الحد الأدنى لعدد الوثائق', s.min_docs, 'type="number" min="0" max="10"')}<p class="mt-3"><button class="btn pri" data-a="csave">حفظ</button></p></div>
  <div class="card mt-4"><h2>الأعوام والفصول</h2>${fld('tN', 'الاسم (مثال: 2026/2027)')}<label for="tK">النوع</label><select id="tK"><option value="year">عام دراسي</option><option value="term">فصل</option></select>${fld('tS', 'البداية', '', 'type="date"')}${fld('tE', 'النهاية', '', 'type="date"')}<p class="mt-3"><button class="btn" data-a="tadd">إضافة</button></p>
  <div class="scroll mt-3">${tableHtml(['الاسم', 'النوع', 'من', 'إلى', ''], tm.rows.map(x => [esc(x.name), x.kind === 'year' ? 'عام' : 'فصل', x.starts, x.ends, x.current ? 'الحالي' : `<button class="btn sm" data-a="tcur" data-id="${x.id}">تعيين كحالي</button>`]), true)}</div></div>`;
}
ACT.seed = async () => { if (!(await ask('إنشاء الهيكل من القالب؟', { ok: 'إنشاء' }))) return; const r = await act(() => api('/api/org/seed', { method: 'POST', body: { template: $('#sT').value, sections: $('#sS') ? +$('#sS').value : 0, split_secondary: $('#sSp') ? $('#sSp').checked : false } })); if (r) { toast(`أُنشئ ${r.created} عنصراً`); UN = []; } };
ACT.bulk = async () => { const names = $('#bN').value.split('\n').map(x => x.trim()).filter(Boolean); const p = UN.find(x => String(x.id) === $('#bP').value); const kinds = (TREE[O.institution.type] || {})[p ? p.kind : ''] || []; if (!kinds.length || !names.length) return toast('اختر وحدة وأسماء', true); const r = await act(() => api('/api/org/units/bulk', { method: 'POST', body: { parent_id: p ? p.id : null, kind: kinds[0], names } })); if (r) { toast(`أُضيف ${r.created}`); UN = []; } };
ACT.csave = async () => { await act(() => api('/api/org/admissions/settings', { method: 'PUT', body: { open: $('#cO').checked, required_docs: $('#cD').value, min_docs: +$('#cM').value || 0 } }), 'حُفظ'); };
ACT.tadd = async () => { const r = await act(() => api('/api/org/terms', { method: 'POST', body: { name: $('#tN').value, kind: $('#tK').value, starts: $('#tS').value, ends: $('#tE').value } }), 'أُضيف'); if (r) cf(); };
ACT.tcur = async d => { await act(() => api(`/api/org/terms/${d.id}/current`, { method: 'PUT' }), 'عُيّن'); cf(); };

(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  if (!ME.institution_id) return (location.href = ME.home || '/admin');
  O = await api('/api/org/me');
  if (O.whole) UN = (await api('/api/org/units')).rows;
  shell({ items: tabs().map(t => ({ id: t[0], t: t[1], i: t[2] })), who: `<b>${esc(ME.name)}</b>${esc(O.role_label)}`, status: false });
  go('ov');
})();
