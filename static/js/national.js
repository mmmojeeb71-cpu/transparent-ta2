/* لوحة الإشراف الوطني: وزارة / محافظة / مديرية — إحصاءات مجمّعة فقط، بلا بيانات أفراد */
const view = () => document.getElementById("view");
const NA = { me: null, off: 0, q: '', gov: '' };
const pct = v => (v == null ? '—' : v + '%');
async function nOverview() {
  const [m, o] = await Promise.all([api('/api/national/me'), api('/api/national/overview')]); NA.me = m;
  const t = o.totals; const kpi = (l, v) => `<div class="card kpi"><b>${v}</b><span>${esc(l)}</span></div>`;
  const rows = o.groups.map(g => [esc(g.name), g.schools, g.students, g.girls, g.teachers, g.sections, pct(g.att_rate), g.ratio ?? '—']);
  view().innerHTML = `<div class="page-head"><h1>الإشراف على التعليم — ${esc(m.level_ar)}${m.governorate ? ' · ' + esc(m.governorate) : ''}${m.district ? ' · ' + esc(m.district) : ''}</h1>
  <div class="row"><button class="btn" data-a="nprint">طباعة</button> <button class="btn" data-a="ncsv">CSV</button> <button class="btn" data-a="nout">خروج</button></div></div>
  <section class="grid">${kpi('مدارس', t.schools)}${kpi('طلاب', t.students)}${kpi('طالبات', t.girls)}${kpi('معلمون', t.teachers)}${kpi('شعب', t.sections)}${kpi('حضور آخر 30 يوماً', pct(t.att_rate))}${kpi('طالب لكل معلم', t.ratio ?? '—')}</section>
  <div class="card mt-4"><h2>حسب ${esc(o.group_label)}</h2><div class="scroll" id="ntab">${tableHtml([o.group_label, 'المدارس', 'الطلاب', 'الطالبات', 'المعلمون', 'الشعب', 'الحضور', 'طالب/معلم'], rows, true)}</div></div>
  <div class="card mt-4"><h2>المدارس</h2><div class="row"><div class="grow"><label for="nq">بحث بالاسم أو رقم المدرسة</label><input id="nq" maxlength="60" value="${esc(NA.q)}"></div>
  ${m.level === 'ministry' ? `<div class="grow"><label for="ng">المحافظة</label><select id="ng">${opts(m.governorates.map(g => [g, g]), NA.gov, 'كل المحافظات')}</select></div>` : ''}
  <button class="btn" data-a="nfind">بحث</button></div><div id="nsch" class="mt-3"></div></div>`;
  window.__NG = o; nSchools();
}
async function nSchools() {
  const r = await api(`/api/national/schools?limit=50&offset=${NA.off}&q=${encodeURIComponent(NA.q)}&governorate=${encodeURIComponent(NA.gov)}`);
  const OW = { public: 'حكومية', private: 'أهلية', community: 'مجتمعية' }, GT = { boys: 'بنين', girls: 'بنات', mixed: 'مختلطة' };
  $('#nsch').innerHTML = `<p class="muted">${r.total} مدرسة</p><div class="scroll">${tableHtml(['المدرسة', 'الرقم', 'المحافظة', 'المديرية', 'الملكية', 'الجنس', 'الطلاب', 'المعلمون', 'الحضور', 'الحالة'],
    r.rows.map(x => [esc(x.name), esc(x.code || '—'), esc(x.governorate || '—'), esc(x.district || '—'), OW[x.ownership] || '', GT[x.gender_type] || '', x.students, x.teachers, pct(x.att_rate), x.status === 'active' ? 'نشطة' : 'موقوفة']), true)}</div>
    <p class="mt-3"><button class="btn" data-a="npg" data-v="-1"${NA.off ? '' : ' disabled'}>السابق</button> <button class="btn" data-a="npg" data-v="1"${NA.off + 50 < r.total ? '' : ' disabled'}>التالي</button></p>`;
  window.__NS = r;
}
ACT.nfind = () => { NA.q = $('#nq').value; NA.gov = $('#ng') ? $('#ng').value : ''; NA.off = 0; nSchools(); };
ACT.npg = d => { NA.off = Math.max(0, NA.off + 50 * +d.v); nSchools(); };
ACT.nprint = () => printDoc('تقرير الإشراف على التعليم', $('#ntab').innerHTML, {});
ACT.nout = () => logout();
ACT.ncsv = () => {
  const o = window.__NG; const rows = [[o.group_label, 'المدارس', 'الطلاب', 'الطالبات', 'المعلمون', 'الشعب', 'الحضور %', 'طالب/معلم'], ...o.groups.map(g => [g.name, g.schools, g.students, g.girls, g.teachers, g.sections, g.att_rate ?? '', g.ratio ?? ''])];
  const csv = '﻿' + rows.map(x => x.map(c => `"${String(c).replace(/"/g, '""').replace(/^([=+\-@])/, "'$1")}"`).join(',')).join('\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = 'national.csv'; a.click();
};
(async function boot() { try { await nOverview(); } catch (e) { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; } })();
