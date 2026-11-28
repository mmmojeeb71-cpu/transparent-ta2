/* وحدة المدرسة: بيانات المدرسة، المقررات والإسناد، جدول الحصص، النتائج والشهادات، ملف الطالب، السلوك، الكادر، بوابة ولي الأمر */
const SC = { tab: 'pf', grade: 0, sec: 0, subj: 0, term: 't1', stu: 0 };
const DAYS = ['السبت', 'الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة'];
const RES_AR = { pass: 'ناجح', pass_auto: 'ناجح (ترفيع تلقائي)', second_round: 'دور ثانٍ', fail: 'راسب', incomplete: 'غير مكتمل' };
const BEH_AR = { positive: 'إيجابي', violation: 'مخالفة', note: 'ملاحظة' };
const ST_AR = { active: 'منتظم', transferred: 'منقول', withdrawn: 'منسحب', graduated: 'متخرّج' };
const CAT_AR = { permanent: 'دائم', contract: 'متعاقد', volunteer: 'متطوع' };
const scGrades = () => (typeof UN !== 'undefined' ? UN : []).filter(x => x.kind === 'grade' && x.status !== 'archived');
const scSecs = () => (typeof UN !== 'undefined' ? UN : []).filter(x => x.kind === 'section' && x.status !== 'archived');
const scMgr = () => has('school.manage');

function scTabs() {
  const t = [];
  if (scMgr()) t.push(['pf', 'بيانات المدرسة'], ['sj', 'المقررات والإسناد'], ['tt', 'جدول الحصص']);
  if (has('results.manage')) t.push(['rs', 'النتائج والشهادات']);
  if (scMgr()) t.push(['st', 'ملفات الطلاب'], ['sf', 'الكادر والدوام']);
  if (!scMgr() && has('results.manage')) t.push(['mt', 'جدولي']);
  return t;
}
const scNav = () => `<div class="row tabs" role="tablist">${scTabs().map(t => `<button class="btn${SC.tab === t[0] ? ' pri' : ''}" role="tab" aria-selected="${SC.tab === t[0]}" data-a="sctab" data-id="${t[0]}">${esc(t[1])}</button>`).join('')}</div>`;
ACT.sctab = d => { SC.tab = d.id; sc(); };
const scSel = (id, rows, sel, first) => `<select id="${id}" aria-label="${esc(first || '')}">${opts(rows.map(r => [r.id, r.name]), sel, first || '— اختر —')}</select>`;
const scBox = (title, body) => (view().innerHTML = `<div class="page-head"><h1>شؤون المدرسة</h1></div>${scNav()}<div class="card mt-3"><h2>${esc(title)}</h2>${body}</div>`);

async function sc() {
  if (O.institution.type !== 'school') { view().innerHTML = '<div class="card"><p class="muted">هذه الوحدة للمدارس فقط.</p></div>'; return; }
  if (typeof UN !== 'undefined' && !UN.length) UN = (await api('/api/org/units')).rows;
  const ok = scTabs().map(t => t[0]); if (!ok.includes(SC.tab)) SC.tab = ok[0];
  await ({ pf: scPf, sj: scSj, tt: scTt, rs: scRs, st: scSt, sf: scSf, mt: scMt }[SC.tab])();
}

/* ───── بيانات المدرسة ───── */
async function scPf() {
  const p = await api('/api/school/profile'); const adm = ['owner', 'admin'].includes(O.role);
  const dis = adm ? '' : ' disabled';
  const days = (p.working_days || '').split(',');
  scBox('البيانات الرسمية للمدرسة', `<div class="row"><div class="grow">${fld('p_code', 'الرقم الرسمي للمدرسة (وزارة التربية)', p.school_code, 'maxlength="30"' + dis)}</div>
    <div class="grow">${fld('p_year', 'العام الدراسي (2026-2027)', p.school_year, 'maxlength="9" dir="ltr"' + dis)}</div></div>
    <div class="row"><div class="grow"><label for="p_gov">المحافظة</label><select id="p_gov"${dis}>${opts(p.governorates.map(g => [g, g]), p.governorate, '— اختر —')}</select></div>
    <div class="grow">${fld('p_dis', 'المديرية', p.district, 'maxlength="80"' + dis)}</div></div>
    <div class="row"><div class="grow"><label for="p_own">الملكية</label><select id="p_own"${dis}>${opts(Object.entries(p.ownerships), p.ownership)}</select></div>
    <div class="grow"><label for="p_gen">الجنس</label><select id="p_gen"${dis}>${opts(Object.entries(p.genders), p.gender_type)}</select></div>
    <div class="grow"><label for="p_sh">الدوام</label><select id="p_sh"${dis}>${opts([['single', 'فترة واحدة'], ['double', 'فترتان (صباحية ومسائية)']], p.shifts)}</select></div></div>
    <fieldset class="mt-3"><legend>أيام الدراسة</legend><div class="row">${DAYS.map((d, i) => `<label class="check"><input type="checkbox" class="p_day" value="${i}"${days.includes(String(i)) ? ' checked' : ''}${dis}> ${d}</label>`).join('')}</div></fieldset>
    <div class="row"><div class="grow">${fld('p_per', 'عدد الحصص اليومية', p.periods_per_day, 'type="number" min="1" max="10"' + dis)}</div>
    <div class="grow">${fld('p_pass', 'درجة النجاح %', p.pass_mark, 'type="number" min="1" max="100" step="any"' + dis)}</div></div>
    ${fld('p_adr', 'العنوان', p.address, 'maxlength="250"' + dis)}
    ${adm ? '<p class="mt-3"><button class="btn pri" data-a="scpfsave">حفظ</button></p>' : '<p class="muted mt-3">التعديل لمدير المدرسة فقط.</p>'}
    <p class="muted mt-3">درجة النجاح ونسب الأعمال/الامتحان وقواعد الدور الثاني قيم افتراضية؛ طابقها مع لوائح وزارة التربية والتعليم قبل الاعتماد الرسمي.</p>`);
}
ACT.scpfsave = async () => {
  const b = { school_code: $('#p_code').value, school_year: $('#p_year').value, governorate: $('#p_gov').value, district: $('#p_dis').value, ownership: $('#p_own').value,
    gender_type: $('#p_gen').value, shifts: $('#p_sh').value, working_days: [...document.querySelectorAll('.p_day:checked')].map(x => x.value).join(','),
    periods_per_day: +$('#p_per').value, pass_mark: +$('#p_pass').value, address: $('#p_adr').value };
  await act(() => api('/api/school/profile', { method: 'PUT', body: b }), 'تم الحفظ');
};

/* ───── المقررات والإسناد ───── */
async function scSj() {
  const gs = scGrades(); if (!SC.grade && gs[0]) SC.grade = gs[0].id;
  const r = SC.grade ? await api('/api/school/subjects?unit_id=' + SC.grade) : { rows: [] };
  const secs = scSecs().filter(s => s.parent_id === SC.grade); if (!secs.find(s => s.id === SC.sec)) SC.sec = secs[0] ? secs[0].id : 0;
  const as = SC.sec ? await api('/api/school/assignments?unit_id=' + SC.sec) : { rows: [] };
  const tch = (await api('/api/school/teachers')).rows;
  const amap = Object.fromEntries(as.rows.map(a => [a.subject_id, a]));
  scBox('المقررات وإسناد المعلمين', `<div class="row"><div class="grow"><label for="sj_g">الصف</label>${scSel('sj_g', gs, SC.grade)}</div>
    <div class="grow"><label for="sj_s">الشعبة (للإسناد)</label>${scSel('sj_s', secs, SC.sec)}</div></div>
    <p class="mt-3"><button class="btn" data-a="scsjadd">+ مقرر</button> <button class="btn" data-a="scsjseed">اقتراح المقررات الافتراضية</button></p>
    <div class="scroll">${tableHtml(['المقرر', 'المسار', 'الحصص', 'العظمى', 'المعلم في الشعبة', ''], r.rows.map(s => {
      const a = amap[s.id];
      return [esc(s.name), s.track === 'science' ? 'علمي' : s.track === 'arts' ? 'أدبي' : 'عام', s.periods, s.max_score,
        SC.sec ? `<select data-ch="scas" data-sid="${s.id}" data-aid="${a ? a.id : ''}" aria-label="معلم ${esc(s.name)}">${opts(tch.map(t => [t.id, t.name]), a ? a.teacher_id : '', '— بلا —')}</select>` : '—',
        `<button class="btn sm danger" data-a="scsjdel" data-id="${s.id}">حذف</button>`];
    }), true)}</div>`);
  $('#sj_g').onchange = e => { SC.grade = +e.target.value; scSj(); };
  const ss = $('#sj_s'); if (ss) ss.onchange = e => { SC.sec = +e.target.value; scSj(); };
}
document.addEventListener('change', async e => {
  const el = e.target.closest('[data-ch="scas"]'); if (!el) return;
  if (!el.value) { if (el.dataset.aid) { await act(() => api('/api/school/assignments/' + el.dataset.aid, { method: 'DELETE' }), 'أُلغي الإسناد'); scSj(); } return; }
  await act(() => api('/api/school/assignments', { method: 'POST', body: { subject_id: +el.dataset.sid, unit_id: SC.sec, teacher_id: +el.value } }), 'تم الإسناد'); scSj();
});
ACT.scsjadd = () => {
  const m = modal(`${fld('sjn', 'اسم المقرر', '', 'maxlength="80"')}<div class="row"><div class="grow"><label for="sjt">المسار</label><select id="sjt">${opts([['', 'عام'], ['science', 'علمي'], ['arts', 'أدبي']], '')}</select></div>
    <div class="grow">${fld('sjp', 'الحصص أسبوعياً', '2', 'type="number" min="0" max="12"')}</div><div class="grow">${fld('sjm', 'الدرجة العظمى', '100', 'type="number" min="1"')}</div></div>
    <p class="mt-3"><button class="btn pri" id="sjsv">حفظ</button></p>`, { title: 'مقرر جديد' });
  m.querySelector('#sjsv').onclick = async () => { const r = await act(() => api('/api/school/subjects', { method: 'POST', body: { unit_id: SC.grade, name: $('#sjn').value, track: $('#sjt').value, periods: +$('#sjp').value, max_score: +$('#sjm').value } }), 'أُضيف'); if (r) { m.close(); scSj(); } };
};
ACT.scsjseed = async () => { const r = await act(() => api('/api/school/subjects/seed?unit_id=' + SC.grade, { method: 'POST' })); if (r) { toast(`أُضيف ${r.added} مقرر — راجعها مع منهج الوزارة`); scSj(); } };
ACT.scsjdel = async d => { if (!await ask('حذف المقرر؟ (إن كانت له نتائج يُؤرشف فقط)', { ok: 'حذف', danger: true })) return; await act(() => api('/api/school/subjects/' + d.id, { method: 'DELETE' }), 'تم'); scSj(); };

/* ───── جدول الحصص ───── */
function ttGrid(r, edit) {
  const cell = (d, p) => { const x = r.rows.find(y => y.day === d && y.period === p);
    const t = x ? `<b>${esc(x.subject)}</b><br><small>${esc(x.teacher || '')}${x.room ? ' · ' + esc(x.room) : ''}</small>` : '<span class="muted">—</span>';
    return `<td>${edit ? `<button class="btn sm" data-a="sctt" data-d="${d}" data-p="${p}">${t}</button>` : t}</td>`; };
  return `<div class="scroll"><table class="tbl"><thead><tr><th>الحصة</th>${r.days.map(d => `<th>${DAYS[d]}</th>`).join('')}</tr></thead><tbody>${Array.from({ length: r.periods }, (_, i) => `<tr><th>${i + 1}</th>${r.days.map(d => cell(d, i + 1)).join('')}</tr>`).join('')}</tbody></table></div>`;
}
async function scTt() {
  const secs = scSecs(); if (!secs.find(s => s.id === SC.sec)) SC.sec = secs[0] ? secs[0].id : 0;
  if (!SC.sec) return scBox('جدول الحصص', '<p class="muted">أنشئ الشعب أولاً من تبويب الهيكل.</p>');
  const r = await api('/api/school/timetable?unit_id=' + SC.sec); SC.tt = r;
  scBox('جدول الحصص الأسبوعي', `<label for="tt_s">الشعبة</label>${scSel('tt_s', secs, SC.sec)}${ttGrid(r, true)}<p class="mt-3"><button class="btn" data-a="scttprint">طباعة</button></p>`);
  $('#tt_s').onchange = e => { SC.sec = +e.target.value; scTt(); };
}
ACT.scttprint = () => printDoc('جدول الحصص', ttGrid(SC.tt, false), O.institution.brand);
ACT.sctt = async d => {
  const sec = scSecs().find(s => s.id === SC.sec); const subs = (await api('/api/school/subjects?unit_id=' + SC.sec)).rows;
  const m = modal(`<label for="ts_">المقرر</label><select id="ts_">${opts(subs.map(s => [s.id, s.name]), '', '— فارغ (حذف الحصة) —')}</select>${fld('tr_', 'القاعة (اختياري)', '', 'maxlength="30"')}
    <p class="muted">المعلم يُؤخذ من الإسناد تلقائياً، ويُمنع تعارضه مع شعبة أخرى.</p><p class="mt-3"><button class="btn pri" id="tsv">حفظ</button></p>`, { title: `${DAYS[d.d]} — الحصة ${d.p}` });
  m.querySelector('#tsv').onclick = async () => { const r = await act(() => api('/api/school/timetable', { method: 'PUT', body: { unit_id: SC.sec, day: +d.d, period: +d.p, subject_id: $('#ts_').value ? +$('#ts_').value : null, room: $('#tr_').value } }), 'تم'); if (r) { m.close(); scTt(); } };
};
async function scMt() {
  const r = await api('/api/school/timetable/teacher');
  const days = [...new Set(r.rows.map(x => x.day))].sort(); const per = Math.max(6, ...r.rows.map(x => x.period));
  scBox('جدولي', `<div class="scroll"><table class="tbl"><thead><tr><th>الحصة</th>${days.map(d => `<th>${DAYS[d]}</th>`).join('')}</tr></thead><tbody>${Array.from({ length: per }, (_, i) => `<tr><th>${i + 1}</th>${days.map(d => { const x = r.rows.find(y => y.day === d && y.period === i + 1); return `<td>${x ? `<b>${esc(x.subject)}</b><br><small>${esc(x.unit)}</small>` : '—'}</td>`; }).join('')}</tr>`).join('')}</tbody></table></div>`);
}

/* ───── النتائج والشهادات ───── */
async function scRs() {
  const secs = scSecs(); if (!secs.find(s => s.id === SC.sec)) SC.sec = secs[0] ? secs[0].id : 0;
  if (!SC.sec) return scBox('النتائج', '<p class="muted">لا توجد شعب ضمن نطاقك.</p>');
  const sec = secs.find(s => s.id === SC.sec); const subs = (await api('/api/school/subjects?unit_id=' + SC.sec)).rows;
  if (!subs.find(s => s.id === SC.subj)) SC.subj = subs[0] ? subs[0].id : 0;
  scBox('النتائج والشهادات', `<div class="row"><div class="grow"><label for="rs_s">الشعبة</label>${scSel('rs_s', secs, SC.sec)}</div>
    <div class="grow"><label for="rs_j">المقرر</label>${scSel('rs_j', subs, SC.subj)}</div>
    <div class="grow"><label for="rs_t">الفصل</label><select id="rs_t">${opts([['t1', 'الفصل الأول'], ['t2', 'الفصل الثاني']], SC.term)}</select></div></div>
    <p class="mt-3"><button class="btn pri" data-a="scrsopen"${SC.subj ? '' : ' disabled'}>إدخال/تعديل الدرجات</button> <button class="btn" data-a="scrssum">كشف نتائج الشعبة</button> ${['owner', 'admin'].includes(O.role) ? '<button class="btn" data-a="scrspub" data-v="1">اعتماد النتائج للطلاب وأولياء الأمور</button> <button class="btn" data-a="scrspub" data-v="0">إخفاء النتائج</button>' : ''}</p>`);
  $('#rs_s').onchange = e => { SC.sec = +e.target.value; scRs(); };
  $('#rs_j').onchange = e => { SC.subj = +e.target.value; };
  $('#rs_t').onchange = e => { SC.term = e.target.value; };
}
ACT.scrspub = async d => { if (!await ask(d.v === '1' ? 'اعتماد النتائج؟ سيراها الطلاب وأولياء الأمور.' : 'إخفاء النتائج عن الطلاب وأولياء الأمور؟', { ok: 'تأكيد' })) return; await act(() => api('/api/school/results/publish', { method: 'PUT', body: { published: d.v === '1' } }), 'تم'); };
ACT.scrsopen = async () => {
  let r; try { r = await api(`/api/school/results/sheet?unit_id=${SC.sec}&subject_id=${SC.subj}&term=${SC.term}`); } catch (e) { toast(e.message, true); return; }
  const m = modal(`<p class="muted">أعمال الفصل من <b>${r.work_max}</b> · الامتحان من <b>${r.exam_max}</b> (اترك الخانة فارغة لغير المُقيَّم) · العام ${esc(r.year)}</p>
    <div class="scroll"><table class="tbl"><thead><tr><th>الطالب</th><th>أعمال</th><th>امتحان</th></tr></thead><tbody id="rsb">${r.rows.map(x => `<tr data-id="${x.student_id}"><td>${esc(x.name)}</td>
    <td><input class="rw" type="number" min="0" max="${r.work_max}" step="any" value="${x.work ?? ''}" aria-label="أعمال ${esc(x.name)}"></td>
    <td><input class="re" type="number" min="0" max="${r.exam_max}" step="any" value="${x.exam ?? ''}" aria-label="امتحان ${esc(x.name)}"></td></tr>`).join('')}</tbody></table></div><p class="mt-3"><button class="btn pri" id="rssv">حفظ</button></p>`, { title: 'رصد الدرجات' });
  m.classList.add('wide');
  const v = el => (el.value === '' ? null : +el.value);
  m.querySelector('#rssv').onclick = async () => { const rows = [...m.querySelectorAll('#rsb tr')].map(tr => ({ student_id: +tr.dataset.id, work: v(tr.querySelector('.rw')), exam: v(tr.querySelector('.re')) }));
    const x = await act(() => api('/api/school/results', { method: 'PUT', body: { unit_id: SC.sec, subject_id: SC.subj, term: SC.term, rows } }), 'تم حفظ الدرجات'); if (x) m.close(); };
};
function scSumHtml(r) {
  const head = ['#', 'الطالب', ...r.subjects.map(s => `${s.name} (${s.max})`), 'المجموع', '%', 'الترتيب', 'النتيجة', ''];
  return tableHtml(head, r.students.map((s, i) => [i + 1, esc(s.name), ...s.subjects.map(c => c.annual == null ? '—' : c.annual), `${s.total}/${s.max}`, s.percent ?? '—', s.rank ?? '—', RES_AR[s.result] || '',
    `<button class="btn sm" data-a="scrcard" data-id="${s.student_id}">شهادة</button>`]), true);
}
ACT.scrssum = async () => {
  const r = await api('/api/school/results/summary?unit_id=' + SC.sec); SC.sum = r;
  const m = modal(`<p class="muted">درجة النجاح ${r.pass_mark}% · العام ${esc(r.year)}${r.norepeat ? ' · صفوف 1–3: ترفيع تلقائي' : ''}</p><div class="scroll">${scSumHtml(r)}</div>
    <p class="mt-3"><button class="btn" id="rsp">طباعة الكشف</button> <button class="btn" id="rsc">CSV</button></p>`, { title: 'كشف نتائج ' + r.unit });
  m.classList.add('wide');
  m.querySelector('#rsp').onclick = () => printDoc('كشف نتائج ' + r.unit, scSumHtml(r).replace(/<button[^>]*>.*?<\/button>/g, ''), O.institution.brand);
  m.querySelector('#rsc').onclick = () => { const rows = [['الطالب', ...r.subjects.map(s => s.name), 'المجموع', 'النسبة', 'النتيجة'], ...r.students.map(s => [s.name, ...s.subjects.map(c => c.annual ?? ''), s.total, s.percent ?? '', RES_AR[s.result]])];
    csvOut(rows, 'results.csv'); };
};
async function scCard(id) {
  const c = await api('/api/school/report-card/' + id); const s = c.result;
  const body = `<h2 class="tc">شهادة نتيجة العام الدراسي ${esc(c.year)}</h2><p>المدرسة: <b>${esc(c.school)}</b> ${c.school_code ? '(' + esc(c.school_code) + ')' : ''} — ${esc(c.governorate)} ${esc(c.district)}</p>
    <p>الطالب: <b>${esc(s.name)}</b> ${s.reg_no ? '· رقم القيد ' + esc(s.reg_no) : ''} · الصف: ${esc(c.grade)} · الشعبة: ${esc(c.section)}</p>
    ${tableHtml(['المقرر', 'العظمى', 'الفصل الأول', 'الفصل الثاني', 'المعدل السنوي'], s.subjects.map(x => [esc(x.subject), x.max, x.t1 ?? '—', x.t2 ?? '—', x.annual ?? '—']), true)}
    <p>المجموع: <b>${s.total}</b> من ${s.max} · النسبة: <b>${s.percent ?? '—'}%</b>${s.rank ? ' · الترتيب: ' + s.rank : ''}</p><p>النتيجة: <b>${RES_AR[s.result] || ''}</b> (درجة النجاح ${c.pass_mark}%)</p>
    <p class="mt-5">ختم المدرسة والتوقيع: ____________________</p>`;
  return body;
}
ACT.scrcard = async d => printDoc('شهادة طالب', await scCard(d.id), O.institution.brand);

/* ───── ملفات الطلاب والسلوك ───── */
async function scSt() {
  const secs = scSecs(); if (!secs.find(s => s.id === SC.sec)) SC.sec = secs[0] ? secs[0].id : 0;
  if (!SC.sec) return scBox('ملفات الطلاب', '<p class="muted">لا توجد شعب.</p>');
  const r = await api('/api/school/students?unit_id=' + SC.sec);
  scBox('ملفات الطلاب', `<label for="st_s">الشعبة</label>${scSel('st_s', secs, SC.sec)}<div class="scroll">${tableHtml(['الطالب', 'رقم القيد', 'الحالة', ''], r.rows.map(x => [esc(x.name), esc(x.reg_no || '—'), ST_AR[x.status] || esc(x.status),
    `<button class="btn sm" data-a="scstu" data-id="${x.id}">الملف</button> <button class="btn sm" data-a="scbeh" data-id="${x.id}">السلوك</button> <button class="btn sm" data-a="scrcard" data-id="${x.id}">شهادة</button>`]), true)}</div>`);
  $('#st_s').onchange = e => { SC.sec = +e.target.value; scSt(); };
}
ACT.scstu = async d => {
  const r = await api('/api/school/student/' + d.id); const p = r.profile;
  const cand = (await api('/api/school/guardians/candidates')).rows;
  const m = modal(`<div class="row"><div class="grow">${fld('f_reg', 'رقم القيد', p.reg_no)}</div><div class="grow">${fld('f_bd', 'تاريخ الميلاد', p.birth_date, 'type="date"')}</div><div class="grow">${fld('f_bp', 'مكان الميلاد', p.birth_place)}</div></div>
    <div class="row"><div class="grow">${fld('f_nat', 'الجنسية', p.nationality)}</div><div class="grow">${fld('f_en', 'تاريخ الالتحاق', p.enrolled_on, 'type="date"')}</div></div>
    ${fld('f_adr', 'العنوان', p.address)}<div class="row"><div class="grow">${fld('f_gn', 'اسم ولي الأمر', p.guardian_name)}</div><div class="grow">${fld('f_gp', 'هاتف ولي الأمر', p.guardian_phone, 'dir="ltr"')}</div></div>
    ${fld('f_ps', 'المدرسة السابقة', p.prev_school)}${fld('f_hn', 'ملاحظات صحية', p.health_note)}
    <label class="check"><input type="checkbox" id="f_sn"${p.special_need ? ' checked' : ''}> من ذوي الاحتياجات الخاصة</label><label class="check"><input type="checkbox" id="f_dp"${p.displaced ? ' checked' : ''}> نازح</label>
    <p class="mt-3"><button class="btn pri" id="fsv">حفظ</button></p><hr>
    <h3>أولياء الأمور المرتبطون</h3><ul class="flags">${r.guardians.map(g => `<li>${esc(g.name)} (${esc(g.relation)}) <button class="btn sm danger" data-a="scgun" data-id="${g.id}">فك</button></li>`).join('') || '<li class="muted">لا أحد</li>'}</ul>
    <div class="row"><select id="f_g" aria-label="ولي أمر">${opts(cand.map(c => [c.id, c.name]), '', '— اختر ولي أمر (أنشئه من المستخدمين بدور ولي أمر) —')}</select><select id="f_r" aria-label="الصلة">${opts([['father', 'أب'], ['mother', 'أم'], ['other', 'آخر']], 'father')}</select><button class="btn" id="fgl">ربط</button></div><hr>
    <h3>حالة الطالب: ${ST_AR[p.status] || ''}</h3><div class="row"><select id="f_st">${opts(Object.entries(ST_AR), p.status)}</select>${fld('f_sd', 'التاريخ', SDATE(), 'type="date"')}${fld('f_sno', 'سبب/ملاحظة', '', 'maxlength="200"')}<button class="btn" id="fss">تغيير الحالة</button></div>`, { title: r.name });
  m.classList.add('wide');
  m.querySelector('#fsv').onclick = async () => { const x = await act(() => api('/api/school/student/' + d.id, { method: 'PUT', body: { reg_no: $('#f_reg').value, birth_date: $('#f_bd').value, birth_place: $('#f_bp').value, nationality: $('#f_nat').value, enrolled_on: $('#f_en').value, address: $('#f_adr').value, guardian_name: $('#f_gn').value, guardian_phone: $('#f_gp').value, prev_school: $('#f_ps').value, health_note: $('#f_hn').value, special_need: $('#f_sn').checked, displaced: $('#f_dp').checked } }), 'تم الحفظ'); if (x) { m.close(); scSt(); } };
  m.querySelector('#fgl').onclick = async () => { if (!$('#f_g').value) return; const x = await act(() => api('/api/school/guardians', { method: 'POST', body: { student_id: +d.id, guardian_id: +$('#f_g').value, relation: $('#f_r').value } }), 'تم الربط'); if (x) { m.close(); ACT.scstu(d); } };
  m.querySelector('#fss').onclick = async () => { if (!await ask('تغيير حالة الطالب؟ (النقل والانسحاب يوقفان حسابه)', { ok: 'تأكيد' })) return; const x = await act(() => api(`/api/school/student/${d.id}/status`, { method: 'POST', body: { status: $('#f_st').value, on: $('#f_sd').value, note: $('#f_sno').value } }), 'تم'); if (x) { m.close(); scSt(); } };
};
ACT.scgun = async d => { await act(() => api('/api/school/guardians/' + d.id, { method: 'DELETE' }), 'تم'); document.querySelector('dialog[open]')?.close(); };
ACT.scbeh = async d => {
  const r = await api('/api/school/behavior?student_id=' + d.id);
  const m = modal(`<ul class="flags">${r.rows.map(x => `<li>${esc(x.date)} — <b>${BEH_AR[x.kind]}</b>: ${esc(x.title)} ${x.action ? '· الإجراء: ' + esc(x.action) : ''} <button class="btn sm danger" data-a="scbdel" data-id="${x.id}" data-s="${d.id}">حذف</button></li>`).join('') || '<li class="muted">لا سجلات</li>'}</ul><hr>
    <div class="row"><select id="b_k">${opts(Object.entries(BEH_AR), 'note')}</select>${fld('b_t', 'الوصف', '', 'maxlength="120"')}${fld('b_a', 'الإجراء المتخذ', '', 'maxlength="160"')}<button class="btn pri" id="b_sv">إضافة</button></div>`, { title: 'سجل السلوك' });
  m.querySelector('#b_sv').onclick = async () => { if (!$('#b_t').value.trim()) return; const x = await act(() => api('/api/school/behavior', { method: 'POST', body: { student_id: +d.id, kind: $('#b_k').value, title: $('#b_t').value, action: $('#b_a').value } }), 'أُضيف'); if (x) { m.close(); ACT.scbeh(d); } };
};
ACT.scbdel = async d => { if (!await ask('حذف السجل؟', { ok: 'حذف', danger: true })) return; await act(() => api('/api/school/behavior/' + d.id, { method: 'DELETE' }), 'تم'); document.querySelector('dialog[open]')?.close(); ACT.scbeh({ id: d.s }); };

/* ───── الكادر ───── */
async function scSf() {
  if (!['owner', 'admin'].includes(O.role)) return scBox('الكادر', '<p class="muted">لمدير المدرسة فقط.</p>');
  const r = await api('/api/school/staff'); SC.staff = r.rows; const a = await api('/api/school/staff-attendance?day=' + (SC.day || ''));
  SC.day = a.day;
  const st = Object.fromEntries(a.rows.map(x => [x.id, x.status]));
  scBox('الكادر والدوام', `<div class="scroll">${tableHtml(['الاسم', 'الدور', 'المؤهل', 'التخصص', 'الفئة', 'الحصص', ''], r.rows.map(x => [esc(x.name), ROLE_AR_SC[x.role] || x.role, esc(x.qualification || '—'), esc(x.specialization || '—'), CAT_AR[x.category] || '', x.load,
    `<button class="btn sm" data-a="scsfe" data-id="${x.id}" data-n="${esc(x.name)}">تعديل</button>`]), true)}</div><h3 class="mt-4">دوام الكادر</h3>
    <div class="row">${fld('sa_d', 'اليوم', a.day, 'type="date"')}<button class="btn" data-a="scsaload">عرض</button></div>
    <div class="scroll"><table class="tbl"><tbody id="sab">${a.rows.map(x => `<tr data-id="${x.id}"><td>${esc(x.name)}</td><td><select class="sas" aria-label="حالة ${esc(x.name)}">${opts([['', '—'], ['present', 'حاضر'], ['absent', 'غائب'], ['late', 'متأخر'], ['excused', 'بعذر']], st[x.id] || '')}</select></td></tr>`).join('')}</tbody></table></div>
    <p class="mt-3"><button class="btn pri" data-a="scsasave">حفظ الدوام</button></p>`);
}
const ROLE_AR_SC = { owner: 'مالك', admin: 'مدير', dept_head: 'رئيس قسم', staff: 'إداري', teacher: 'معلم' };
ACT.scsaload = () => { SC.day = $('#sa_d').value; scSf(); };
ACT.scsasave = async () => { const rows = [...document.querySelectorAll('#sab tr')].map(tr => ({ id: +tr.dataset.id, status: tr.querySelector('.sas').value })).filter(x => x.status);
  await act(() => api('/api/school/staff-attendance', { method: 'PUT', body: { day: $('#sa_d').value, rows } }), 'تم حفظ الدوام'); };
ACT.scsfe = d => {
  const cur = (SC.staff || []).find(x => String(x.id) === String(d.id)) || {};
  const m = modal(`${fld('e_q', 'المؤهل', cur.qualification || '', 'maxlength="80"')}${fld('e_sp', 'التخصص', cur.specialization || '', 'maxlength="80"')}${fld('e_j', 'الوظيفة', cur.job || '', 'maxlength="60"')}<label for="e_c">الفئة</label><select id="e_c">${opts(Object.entries(CAT_AR), cur.category || 'permanent')}</select>
    <p class="mt-3"><button class="btn pri" id="esv">حفظ</button></p>`, { title: d.n });
  m.querySelector('#esv').onclick = async () => { const x = await act(() => api('/api/school/staff/' + d.id, { method: 'PUT', body: { qualification: $('#e_q').value, specialization: $('#e_sp').value, job: $('#e_j').value, category: $('#e_c').value, weekly_load: 0 } }), 'تم'); if (x) { m.close(); scSf(); } };
};

/* ───── بوابة ولي الأمر ───── */
async function gd() {
  const r = await api('/api/school/guardian/children');
  view().innerHTML = `<div class="page-head"><h1>أبنائي</h1></div>` + (r.rows.map(c => `<div class="card mt-3"><h2>${esc(c.name)}</h2><p><button class="btn" data-a="gdv" data-id="${c.id}">الحضور والسلوك</button> <button class="btn pri" data-a="scrcard" data-id="${c.id}">شهادة النتيجة</button></p></div>`).join('') || '<div class="card"><p class="muted">لم يُربط بحسابك أي طالب بعد. راجع إدارة المدرسة.</p></div>');
}
ACT.gdv = async d => { const r = await api('/api/school/guardian/child/' + d.id); const A = { present: 'حضور', absent: 'غياب', late: 'تأخر', excused: 'بعذر' };
  modal(`<p>${Object.entries(r.attendance).map(([k, v]) => `${A[k] || k}: <b>${v}</b>`).join(' · ') || 'لا بيانات حضور'}</p><ul class="flags">${r.behavior.map(b => `<li>${esc(b.date)} — ${BEH_AR[b.kind]}: ${esc(b.title)}</li>`).join('') || '<li class="muted">لا سجلات سلوك</li>'}</ul>`, { title: 'الحضور والسلوك (آخر 60 يوماً)' }); };
