/* ───── المواد والمجتمع ───── */
const PLAT = [['discord', 'Discord'], ['telegram', 'Telegram'], ['whatsapp', 'WhatsApp'], ['other', 'أخرى']];
VIEWS.lms = async () => {
  const [subs, links, m] = await Promise.all([api('/api/subjects'), api('/api/links'), api('/api/materials')]);
  const sopts = subs.map(s => [s.id, s.name]);
  html(`<div class="page-head"><h1>المواد والمجتمع</h1></div><div class="grid">
   <div class="card"><h2>المواد الدراسية (المقررات)</h2><div class="chips">${subs.map(s => `<span class="chip">${esc(s.name)} <small class="muted">${esc(s.batch)}</small><button class="btn sm" data-a="delsub" data-id="${s.id}" aria-label="حذف المادة ${esc(s.name)}">${ic('x')}</button></span>`).join('') || '<span class="muted">لا توجد مواد</span>'}</div>
    <div class="two mt-3"><input id="sn" placeholder="اسم المادة"><input id="sc" placeholder="الرمز (اختياري)"></div>
    <div class="row mt-2"><select id="sb" class="grow" aria-label="الدفعة">${opts(BATCHES, '', 'كل الدفعات')}</select><button class="btn pri" data-a="sadd">إضافة مادة</button></div></div>
   <div class="card"><h2>رفع مادة</h2><label for="ms">المادة</label><select id="ms">${opts(sopts, '', 'بدون مادة')}</select><label for="mt">العنوان</label><input id="mt">
    <div class="row mt-2"><select id="mk" class="sm-in" aria-label="النوع">${opts([['youtube', 'فيديو يوتيوب'], ['file', 'ملف'], ['link', 'رابط']], 'youtube')}</select><input id="mu" dir="ltr" class="grow" placeholder="https://..."><input type="file" id="mf" class="grow hide" aria-label="الملف"></div>
    <label class="check"><input type="checkbox" id="md" checked>يسمح بتنزيله (لمن يملك صلاحية التنزيل)</label><button class="btn pri" id="madd" data-a="madd">رفع</button></div>
   <div class="card"><h2>روابط التواصل (Discord / Telegram)</h2><div class="two"><select id="lp" aria-label="المنصة">${opts(PLAT, 'discord')}</select><input id="lt" placeholder="العنوان"></div>
    <input id="lu" dir="ltr" class="mt-2" placeholder="https://discord.gg/..."><div class="row mt-2"><select id="ls" class="grow" aria-label="المادة">${opts(sopts, '', 'كل المواد')}</select><select id="lb" class="grow" aria-label="الدفعة">${opts(BATCHES, '', 'كل الدفعات')}</select><button class="btn pri" data-a="ladd">إضافة</button></div>
    <div class="mt-3">${links.map(l => `<div class="ev"><b>${esc(l.title)}</b> <span class="badge">${esc(l.platform)}</span> <span class="muted">${esc(l.subject)} ${esc(l.batch)}</span> <button class="btn sm danger" data-a="dellink" data-id="${l.id}" aria-label="حذف الرابط ${esc(l.title)}">${ic('x')}</button></div>`).join('')}</div></div></div>
  <div class="card mt-4"><h2>المواد المرفوعة</h2><div class="scroll">${tableHtml(['العنوان', 'المادة', 'النوع', 'الرافع', 'تنزيلات', 'تعليقات', 'التاريخ', ''], m.map(x => [esc(x.title), esc(x.subject), `<span class="badge">${esc(x.kind)}</span>`, esc(x.uploader), x.downloads, x.comments, `<span class="muted">${esc(x.date)}</span>`,
    `<div class="row"><button class="btn sm" data-a="showcm" data-id="${x.id}">التعليقات</button>${x.mine ? `<button class="btn sm danger" data-a="delmat" data-id="${x.id}">حذف</button>` : ''}</div>`]), true)}</div></div>`);
  $('#mk').onchange = () => { const f = $('#mk').value === 'file'; $('#mf').classList.toggle('hide', !f); $('#mu').classList.toggle('hide', f); };
};
ACT.sadd = async () => { if (await act(() => api('/api/subjects', { method: 'POST', body: { name: $('#sn').value, code: $('#sc').value, batch_id: +$('#sb').value || null } }), 'أُضيفت المادة')) go('lms'); };
ACT.madd = async () => {
  const f = new FormData(); f.append('title', $('#mt').value); f.append('kind', $('#mk').value); f.append('url', $('#mu').value);
  f.append('subject_id', $('#ms').value || 0); f.append('downloadable', $('#md').checked ? 1 : 0); if ($('#mf').files[0]) f.append('file', $('#mf').files[0]);
  const btn = $('#madd'); btn.disabled = true; const r = await act(() => api('/api/materials', { method: 'POST', form: f }), 'تم الرفع'); btn.disabled = false; if (r) go('lms');
};
ACT.ladd = async () => { if (await act(() => api('/api/links', { method: 'POST', body: { platform: $('#lp').value, title: $('#lt').value, url: $('#lu').value, subject_id: +$('#ls').value || null, batch_id: +$('#lb').value || null } }), 'أُضيف الرابط')) go('lms'); };
ACT.delsub = async d => { if (await ask('حذف المادة؟ (تبقى موادها بدون مقرر)', { danger: true, ok: 'حذف' })) { await act(() => api('/api/subjects/' + d.id, { method: 'DELETE' })); go('lms'); } };
ACT.dellink = async d => { await act(() => api('/api/links/' + d.id, { method: 'DELETE' })); go('lms'); };
ACT.delmat = async d => { if (await ask('حذف المادة وتعليقاتها؟', { danger: true, ok: 'حذف' })) { await act(() => api('/api/materials/' + d.id, { method: 'DELETE' }), 'تم الحذف'); go('lms'); } };
ACT.showcm = async d => {
  const r = await act(() => api(`/api/materials/${d.id}/comments`)); if (!r) return;
  modal(r.map(c => `<div class="ev"><b>${esc(c.user)}</b> <span class="muted">${esc(c.date)}</span>${c.can_delete ? ` <button class="btn sm danger" data-a="delcm" data-c="${c.id}" data-m="${d.id}">حذف</button>` : ''}<br>${esc(c.text)}</div>`).join('') || '<p class="muted">لا توجد تعليقات</p>', { title: 'التعليقات' });
};
ACT.delcm = async (d, el) => { await act(() => api('/api/comments/' + d.c, { method: 'DELETE' })); el.closest('dialog').close(); ACT.showcm({ id: d.m }); };

/* ───── التقارير ───── */
VIEWS.rep = async () => {
  const [list, ses, qz, st] = await Promise.all([api('/api/reports'), soft('/api/admin/sessions'), soft('/api/admin/quizzes'), soft('/api/admin/students')]);
  const groups = [...new Set(list.map(r => r.group))], exp = has('reports.export');
  html(`<div class="page-head"><h1>التقارير</h1></div><div class="card"><h2>مركز التقارير</h2>
   <div class="two"><div><label for="rn">التقرير</label><select id="rn">${groups.map(g => `<optgroup label="${esc(g)}">${list.filter(r => r.group === g).map(r => `<option value="${esc(r.name)}">${esc(r.title)}</option>`).join('')}</optgroup>`).join('')}</select></div>
   <div><label for="rb">الدفعة</label><select id="rb">${opts(BATCHES, '', 'الكل')}</select></div>
   <div><label for="rs">المحاضرة</label><select id="rs">${opts(ses.map(s => [s.id, s.title]), '', 'الكل')}</select></div>
   <div><label for="rq">الكويز</label><select id="rq">${opts(qz.map(q => [q.id, q.title]), '', 'الكل')}</select></div>
   <div><label for="ru">الطالب</label><select id="ru">${opts(st.map(s => [s.id, s.name || s.username]), '', 'الكل')}</select></div>
   <div><label for="rf">من تاريخ</label><input type="date" id="rf"></div><div><label for="rt">إلى تاريخ</label><input type="date" id="rt"></div>
   ${isStaff(ME.role) ? `<div><label for="rv">الخطورة (سجل الأمان)</label><select id="rv">${opts([['high', 'خطير'], ['warn', 'تحذير'], ['info', 'معلومة']], '', 'الكل')}</select></div><div><label for="rk">نوع الحدث</label><select id="rk">${opts(Object.entries(META.kinds), '', 'الكل')}</select></div>` : ''}</div>
   <div class="row mt-4"><button class="btn pri" data-a="rshow">عرض</button>${exp ? `<button class="btn" data-a="rexp" data-f="csv">CSV</button><button class="btn" data-a="rexp" data-f="xlsx">Excel</button><button class="btn" data-a="rexp" data-f="json">JSON</button><button class="btn amber" data-a="rpdf">PDF (طباعة)</button><button class="btn" data-a="rbundle">حزمة Excel لكل التقارير</button>` : ''}</div></div>
   <div class="card mt-4" id="rout" aria-live="polite"><p class="muted">اختر تقريراً ثم اضغط عرض.</p></div>`);
};
const repParams = () => ({ batch_id: $('#rb').value, session_id: $('#rs').value, quiz_id: $('#rq').value, user_id: $('#ru').value, date_from: $('#rf').value, date_to: $('#rt').value, severity: $('#rv') ? $('#rv').value : '', kind: $('#rk') ? $('#rk').value : '' });
ACT.rshow = async () => {
  const d = await act(() => api(`/api/reports/${$('#rn').value}?${qs(repParams())}`)); if (!d) return;
  $('#rout').innerHTML = `<h2>${esc(d.title)} <span class="muted">(${d.rows.length} صف)</span></h2><div class="scroll">${tableHtml(d.columns, d.rows)}</div>`;
};
ACT.rexp = d => { const n = $('#rn').value; download(`/api/reports/${n}?${qs({ ...repParams(), fmt: d.f })}`, `${n}.${d.f}`); };
ACT.rpdf = () => window.open(`/report?${qs({ name: $('#rn').value, ...repParams(), print: 1 })}`);
ACT.rbundle = () => download(`/api/reports-bundle.xlsx?${qs(repParams())}`, 'all-reports.xlsx');

/* ───── الصلاحيات ───── */
VIEWS.perm = async () => {
  const [st, gr] = await Promise.all([api('/api/admin/students'), api('/api/admin/grants')]);
  html(`<div class="page-head"><h1>الصلاحيات</h1></div><div class="card"><h2>منح صلاحية</h2><p class="muted">الصلاحية تُمنح لشخص محدد، أو لدفعة كاملة، أو لكل الطلاب. يمكن جعلها مؤقتة.</p>
   <div class="two"><div><label for="gp">الصلاحية</label><select id="gp">${opts(Object.entries(META.perms), 'materials.download')}</select></div>
   <div><label for="gs">النطاق</label><select id="gs">${opts([['user', 'شخص محدد'], ['batch', 'دفعة كاملة'], ['all', 'كل الطلاب']], 'user')}</select></div>
   <div id="gu"><label for="gsu">الطالب</label><select id="gsu">${opts(st.map(s => [s.id, `${s.name} (${s.username})`]), '')}</select></div>
   <div id="gb" class="hide"><label for="gsb">الدفعة</label><select id="gsb">${opts(BATCHES, '')}</select></div>
   <div><label for="gh">مدة الصلاحية (ساعات، 0 = دائمة)</label><input id="gh" type="number" min="0" value="0"></div><div><label for="gn">ملاحظة</label><input id="gn"></div></div>
   <div class="row mt-4"><button class="btn pri" data-a="gadd">منح الصلاحية</button><button class="btn amber" data-a="gall">السماح لكل الطلاب بتنزيل الملفات</button></div></div>
  <div class="card mt-4"><h2>الصلاحيات الحالية</h2><div class="scroll">${tableHtml(['الصلاحية', 'النطاق', 'الممنوحة لـ', 'الانتهاء', 'ملاحظة', ''], gr.map(g => [esc(g.label), { user: 'شخص', batch: 'دفعة', all: 'الجميع' }[g.scope], esc(g.who), esc(g.expires), esc(g.note), `<button class="btn sm danger" data-a="revoke" data-id="${g.id}">سحب</button>`]), true)}</div></div>`);
  $('#gs').onchange = () => { const v = $('#gs').value; $('#gu').classList.toggle('hide', v !== 'user'); $('#gb').classList.toggle('hide', v !== 'batch'); };
};
const grantAdd = body => act(() => api('/api/admin/grants', { method: 'POST', body }), 'مُنحت الصلاحية').then(r => r && go('perm'));
ACT.gadd = () => grantAdd({ perm: $('#gp').value, scope: $('#gs').value, user_id: +$('#gsu').value || null, batch_id: +$('#gsb').value || null, hours: +$('#gh').value, note: $('#gn').value });
ACT.gall = () => grantAdd({ perm: 'materials.download', scope: 'all', hours: 0, note: 'تنزيل مفتوح للجميع' });
ACT.revoke = async d => { if (await ask('سحب هذه الصلاحية؟', { danger: true, ok: 'سحب' })) { await act(() => api('/api/admin/grants/' + d.id, { method: 'DELETE' }), 'سُحبت'); go('perm'); } };

/* ───── الأمان والتدقيق ───── */
let XOFF = 0;
VIEWS.sec = async () => {
  XOFF = 0;
  html(`<div class="page-head"><h1>الأمان والتدقيق</h1></div><div class="card"><h2>سجل الأمان والتدقيق</h2><div class="row"><select id="xs" class="sm-in" aria-label="الخطورة">${opts([['high', 'خطير'], ['warn', 'تحذير'], ['info', 'معلومة']], '', 'كل الخطورة')}</select>
   <select id="xk" class="sm-in" aria-label="نوع الحدث">${opts(Object.entries(META.kinds), '', 'كل الأحداث')}</select><label class="check"><input type="checkbox" id="xu">غير المقروء فقط</label>
   <button class="btn" data-a="xr">تحديث</button><button class="btn" data-a="xall">تعليم الكل كمقروء</button><button class="btn" data-a="xcsv">CSV</button><button class="btn amber" data-a="xpdf">PDF</button></div></div>
   <div class="card mt-4"><div id="xl" class="minh-lg" aria-live="polite"></div><div class="row center mt-3"><button class="btn sm" id="xp" data-a="xp">السابق</button><span class="muted" id="xi"></span><button class="btn sm" id="xn" data-a="xn">التالي</button></div></div>`);
  ['xs', 'xk', 'xu'].forEach(i => ($('#' + i).onchange = () => { XOFF = 0; loadSec(); }));
  await loadSec(); mine(loadSec, 15000);
};
async function loadSec() {
  if (!$('#xl')) return;
  const d = await act(() => api('/api/admin/events?' + qs({ severity: $('#xs').value, kind: $('#xk').value, unread: $('#xu').checked ? 1 : 0, limit: 50, offset: XOFF }))); if (!d || !$('#xl')) return;
  $('#xl').innerHTML = d.rows.map(e => `<div class="ev ${e.severity}${e.read ? ' dim' : ''}"><b>${esc(e.label)}</b> — ${esc(e.actor || '—')} ${e.target ? '← ' + esc(e.target) : ''}<br><span class="muted">${esc(e.detail)}</span><br><span class="muted">${esc(e.at)} • ${ltr(e.ip)} • ${esc(e.ua)} • ${e.node === 'cloud' ? 'سحابة' : 'لابتوب'}</span></div>`).join('') || '<p class="muted">لا توجد أحداث</p>';
  $('#xi').textContent = `${XOFF + 1}–${Math.min(XOFF + 50, d.total)} من ${d.total}`;
  $('#xp').disabled = XOFF === 0; $('#xn').disabled = XOFF + 50 >= d.total;
  const ids = d.rows.filter(e => !e.read && e.severity !== 'info').map(e => e.id);
  if (ids.length) api('/api/admin/events/read', { method: 'POST', body: { ids } }).then(pollStatus).catch(() => {});
}
ACT.xr = () => loadSec(); ACT.xp = () => { XOFF = Math.max(0, XOFF - 50); loadSec(); }; ACT.xn = () => { XOFF += 50; loadSec(); };
ACT.xall = async () => { await act(() => api('/api/admin/events/read', { method: 'POST', body: { all: true } }), 'تم'); loadSec(); pollStatus(); };
const secP = () => ({ severity: $('#xs').value, kind: $('#xk').value });
ACT.xcsv = () => download(`/api/reports/security_events?${qs({ ...secP(), fmt: 'csv' })}`, 'security_events.csv');
ACT.xpdf = () => window.open(`/report?${qs({ name: 'security_events', ...secP(), print: 1 })}`);

/* ───── الإعدادات ───── */
VIEWS.set = async () => {
  const prim = ME.role === 'admin';
  const [s, sy, dg] = await Promise.all([api('/api/admin/settings'), prim ? api('/api/admin/sync/status') : null, prim ? api('/api/admin/diagnostics') : null]);
  const ed = k => s.editable.includes(k);
  const ck = (k, t) => `<label class="check"><input type="checkbox" id="k_${k}"${s[k] === '1' ? ' checked' : ''}>${t}</label>`;
  const prov = prim && { brevo: 'Brevo عبر HTTPS ✓', smtp: 'SMTP' + (dg.mode === 'cloud' ? ' (محجوب على Render المجاني)' : ''), none: 'غير مضبوط ✗' }[dg.mail_provider];
  html(`<div class="page-head"><h1>الإعدادات</h1></div><div class="grid">
   ${prim ? `<div class="card span-all"><h2>تشخيص النظام (الإصدار ${esc(dg.version)} — ${dg.mode === 'cloud' ? 'سحابية' : 'محلية'})</h2>
    ${dg.warnings.map(w => `<div class="ev high">${esc(w)}</div>`).join('') || '<div class="ev ok"><b>لا توجد مشاكل في الإعدادات ✓</b></div>'}
    <p class="muted">قاعدة البيانات: <b>${esc(dg.db)}</b> • البريد: <b>${prov}</b> • رسائل معلّقة: <b>${dg.outbox.pending}</b> • فاشلة: <b>${dg.outbox.failed}</b> • أُرسلت: <b>${dg.outbox.sent}</b></p>
    ${dg.outbox.errors.map(e => `<div class="ev warn"><b>${esc(e.subject)}</b> → ${ltr(e.to)}<br><span class="muted">${esc(e.error)} (محاولات: ${e.tries})</span></div>`).join('')}
    <div class="row mt-3"><input id="mto" dir="ltr" class="grow" placeholder="بريد لتجربة الإرسال (اتركه فارغاً لبريد المعيد)"><button class="btn pri" id="mtest" data-a="mtest">اختبار البريد الآن</button><button class="btn" data-a="mretry">إعادة محاولة الرسائل المعلّقة/الفاشلة</button></div></div>` : ''}
   <div class="card"><h2>الأمان والتنبيهات</h2>
    <label for="k_admin_email">بريد المعيد (حسابك)</label><input id="k_admin_email" dir="ltr" value="${esc(s.admin_email)}">
    <label for="k_alert_recipient">بريد استقبال التنبيهات (اتركه فارغاً لاستخدام بريد المعيد)</label><input id="k_alert_recipient" dir="ltr" value="${esc(s.alert_recipient)}" placeholder="name@example.com">
    <label for="k_login_alerts_mode">إيميل عند تسجيل الدخول</label><select id="k_login_alerts_mode">${opts([['always', 'عند كل دخول'], ['new_context', 'عند جهاز أو موقع جديد فقط'], ['off', 'متوقف']], s.login_alerts_mode)}</select>
    ${ck('alert_email_enabled', 'إرسال التنبيهات الأمنية المهمة إلى بريد المعيد')}
    <label for="k_alert_min_severity">أقل درجة خطورة تُرسل بالإيميل</label><select id="k_alert_min_severity">${opts([['high', 'خطير فقط'], ['warn', 'تحذير وأعلى'], ['info', 'كل الأحداث']], s.alert_min_severity)}</select>
    ${ed('block_shared_device') ? ck('block_shared_device', 'منع دخول جهاز مرتبط بحساب طالب آخر') + ck('same_ip_check', 'كشف التحضير من نفس IP لطالب آخر (المحلي)') : ''}
    ${ed('max_login_fails') ? `<div class="two"><div><label for="k_max_login_fails">محاولات الدخول الفاشلة قبل القفل</label><input id="k_max_login_fails" type="number" min="3" value="${esc(s.max_login_fails)}"></div><div><label for="k_lockout_minutes">مدة القفل (دقائق)</label><input id="k_lockout_minutes" type="number" min="1" value="${esc(s.lockout_minutes)}"></div></div>` : ''}</div>
   <div class="card"><h2>النظام</h2>${ck('comments_enabled', 'السماح للطلاب بالتعليق على المواد')}${ed('auto_sync') ? ck('auto_sync', 'مزامنة تلقائية مع السحابة عند تغيّر البيانات') + `<label for="k_tz_offset">فرق التوقيت عن UTC (ساعات) — للعرض في التقارير والإيميلات</label><input id="k_tz_offset" type="number" step="0.5" value="${esc(s.tz_offset)}">` : ''}
    <button class="btn pri mt-3" data-a="ksave">حفظ الإعدادات</button></div>
   ${prim ? `<div class="card span-all"><h2>المزامنة مع السحابة</h2>${sy.mode === 'cloud' ? '<p class="muted">هذه النسخة السحابية، والمزامنة تُشغَّل من اللابتوب.</p>' : `
     <p>الرابط: ${ltr(sy.cloud_url || 'غير مضبوط')} ${sy.url_problem ? `<span class="badge bad">${esc(sy.url_problem)}</span>` : ''}</p>
     <p>آخر مزامنة ناجحة: <b>${esc(sy.last_sync || '—')}</b> ${sy.pending ? '<span class="badge warn">تغييرات بانتظار الرفع</span>' : '<span class="badge ok">محدّث</span>'}</p>
     ${sy.error ? `<p class="badge bad">${esc(sy.error)}</p>` : ''}
     <div class="row"><button class="btn" id="ktest" data-a="ktest">اختبار الاتصال بالسحابة</button><button class="btn pri" id="ksync" data-a="ksync">مزامنة الآن</button></div><div id="ksteps" class="mt-3" aria-live="polite"></div>
     <div class="scroll mt-3">${tableHtml(['الوقت', 'النوع', 'النتيجة', 'التفاصيل'], sy.log.map(r => [r.at, { push: 'رفع', pull: 'سحب', test: 'اختبار' }[r.direction] || r.direction, r.ok ? 'ناجح' : 'فشل', r.detail]))}</div>`}</div>` : ''}
   <div class="card"><h2>تغيير كلمة سر المعيد</h2>${ME.init_pw ? `<div class="ev warn"><b>كلمة سرك الحالية (أُنشئ حسابك عبر مزوّد خارجي):</b> <code dir="ltr" class="ltr">${esc(ME.init_pw)}</code><br><span class="muted">احتفظ بها أو غيّرها الآن إلى كلمة تختارها. تختفي هذه الرسالة بعد التغيير.</span></div>` : ''}<label for="po">الحالية</label><input id="po" type="${ME.init_pw ? 'text' : 'password'}" dir="ltr" autocomplete="current-password" value="${esc(ME.init_pw || '')}"><label for="pn">الجديدة</label><input id="pn" type="password" autocomplete="new-password"><button class="btn mt-3" data-a="pchg">تغيير</button></div></div>`);
};
ACT.ksave = async () => {
  const b = { admin_email: $('#k_admin_email').value, alert_recipient: $('#k_alert_recipient').value };
  ['alert_email_enabled', 'block_shared_device', 'same_ip_check', 'comments_enabled', 'auto_sync'].forEach(k => { const e = $('#k_' + k); if (e) b[k] = e.checked ? '1' : '0'; });
  ['login_alerts_mode', 'alert_min_severity', 'max_login_fails', 'lockout_minutes', 'tz_offset'].forEach(k => { const e = $('#k_' + k); if (e) b[k] = e.value; });
  await act(() => api('/api/admin/settings', { method: 'PUT', body: b }), 'تم حفظ الإعدادات');
};
ACT.mtest = async (d, b) => { b.disabled = true; const r = await act(() => api('/api/admin/mail/test', { method: 'POST', body: { to: $('#mto').value } })); b.disabled = false; if (r) toast('وصلت رسالة الاختبار ✓ (تحقق من البريد وصندوق السبام)'); go('set'); };
ACT.mretry = async () => { const r = await act(() => api('/api/admin/mail/retry', { method: 'POST' })); if (r) { toast(`أُرسل ${r.sent} — فشل ${r.failed}`, r.failed > 0); go('set'); } };
ACT.ksync = async (d, b) => { b.disabled = true; await act(() => api('/api/admin/sync/now', { method: 'POST' }), 'تمت المزامنة'); go('set'); };
ACT.ktest = async (d, b) => {
  b.disabled = true; $('#ksteps').innerHTML = '<p class="muted">جارٍ الفحص… (قد يستغرق دقيقة إن كانت الخدمة نائمة)</p>';
  const r = await act(() => api('/api/admin/sync/test', { method: 'POST' })); b.disabled = false; if (!r) return;
  $('#ksteps').innerHTML = r.steps.map(x => `<div class="ev ${x.ok ? 'ok' : 'high'}">${x.ok ? '✓' : '✗'} <b>${esc(x.name)}</b> — ${esc(x.detail)}</div>`).join('');
};
ACT.pchg = async () => { if (await act(() => api('/api/change-password', { method: 'POST', body: { old: $('#po').value, new: $('#pn').value } }), 'تم تغيير كلمة السر')) { $('#po').value = $('#pn').value = ''; if (ME.init_pw) { ME.init_pw = ''; VIEWS.set(); } } };
