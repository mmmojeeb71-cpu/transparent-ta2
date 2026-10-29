/* لوحة مدير النظام: المعيدون والدكاترة، الإعلانات، الاشتراكات بلا إعلانات، إعدادات المنصة، الأحداث. */
let ME = null, AD = null;
const view = () => $('#view');
const TABS = [['ov', 'نظرة عامة', 'home'], ['te', 'المعيدون والدكاترة', 'users'], ['ad', 'الإعلانات', 'chart'], ['sub', 'اشتراكات بلا إعلانات', 'key'], ['pf', 'إعدادات المنصة', 'gear'], ['ev', 'الأحداث', 'bell'], ['pw', 'كلمة السر', 'lock']];
const fld = (id, label, v, extra = '') => `<label for="${id}">${esc(label)}</label><input id="${id}" value="${esc(v)}" ${extra}>`;
const ckb = (id, label, on) => `<label class="check"><input type="checkbox" id="${id}"${on ? ' checked' : ''}> ${esc(label)}</label>`;

function go(id) {
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, te, ad, sub, pf, ev, pw }[id];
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
