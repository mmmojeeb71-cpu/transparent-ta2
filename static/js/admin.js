let ME, META, BATCHES = [], timers = [], LIVE = null, liveAt = 0, SID = null, QDRAFT = [], ROWS = [], CUR = '';
const VIEWS = {};
const has = p => isStaff(ME.role) || ME.perms.includes(p);
const V = () => $('#view');
const mine = (fn, ms) => every(fn, ms, timers);
const html = h => { V().innerHTML = h; a11y(V()); };
const TABS = [
  ['dash', 'لوحة القيادة', 'home', () => has('reports.view')],
  ['students', 'الطلاب والدفعات', 'users', () => has('students.manage')],
  ['att', 'التحضير', 'check', () => has('attendance.manage')],
  ['quiz', 'الكويزات', 'quiz', () => has('quiz.manage')],
  ['lms', 'المواد والمجتمع', 'book', () => has('materials.upload'), 1],
  ['rep', 'التقارير', 'chart', () => has('reports.view'), 1],
  ['perm', 'الصلاحيات', 'key', () => isStaff(ME.role), 1],
  ['sec', 'الأمان والتدقيق', 'shield', () => isStaff(ME.role), 1],
  ['ann', 'إعلانات الطلاب', 'bell', () => isStaff(ME.role), 1],
  ['soc', 'تواصل الطلاب', 'msg', () => isStaff(ME.role), 1],
  ['set', 'الإعدادات', 'gear', () => isStaff(ME.role), 1],
];

async function go(id, focus) {
  timers.forEach(clearInterval); timers = []; LIVE = null; CUR = id;
  setActive(id); const t = TABS.find(x => x[0] === id); document.title = t[1] + ' — Transparent TA';
  html(SKEL);
  try { await VIEWS[id](); a11y(V()); } catch (e) { toast(e.message, true); }
  if (focus) V().focus({ preventScroll: true });
}
ACT.nav = d => go(d.id, true);

const evRow = e => `<div class="ev ${e.severity}${e.read ? ' dim' : ''}"><b>${esc(e.label)}</b> — ${esc(e.actor || e.target || '—')}${e.actor && e.target ? ' ← ' + esc(e.target) : ''}<br><span class="muted">${esc(e.detail)} • ${esc(e.at)} • ${ltr(e.ip)} ${e.node === 'cloud' ? '• سحابة' : ''}</span></div>`;

/* ───── مؤشرات الحالة الحيّة في الشريط ───── */
async function pollStatus() {
  let s; try { s = await api('/api/admin/status'); } catch (e) { setStatus('mode', 'غير متصل', 'bad'); return; }
  window.STATUS = s;
  setStatus('mode', (s.mode === 'cloud' ? 'سحابي' : 'محلي') + ' · ' + s.version, 'ok');
  if (s.sync) setStatus('sync', s.sync.error ? 'خطأ' : !s.sync.configured ? 'غير مضبوطة' : s.sync.pending ? 'بانتظار الرفع' : 'محدّثة', s.sync.error ? 'bad' : !s.sync.configured ? 'warn' : s.sync.pending ? 'warn' : 'ok');
  else setStatus('sync', 'تُدار من اللابتوب', '');
  const m = s.mail; if (!m) setStatus('mail', 'تُدار من المنصة', ''); else setStatus('mail', m.provider === 'none' ? 'غير مضبوط' : m.failed ? `${m.failed} فاشلة` : m.pending ? `${m.pending} بالطابور` : 'جاهز', m.provider === 'none' || m.failed ? 'bad' : m.pending ? 'warn' : 'ok');
  setStatus('alerts', s.alerts.count ? `${s.alerts.count} جديد` : 'لا جديد', s.alerts.high ? 'bad' : s.alerts.count ? 'warn' : 'ok');
  setStatus('att', s.attendance ? 'مفتوح ' + fmt(s.attendance.remaining) : 'مغلق', s.attendance ? 'live' : '');
  setStatus('quiz', s.quiz ? 'شغّال ' + fmt(s.quiz.remaining) : 'متوقف', s.quiz ? 'live' : '');
  const nb = $('#nb-sec'); if (nb) { nb.textContent = s.alerts.count; nb.classList.toggle('hide', !s.alerts.count); }
}

/* ───── لوحة القيادة ───── */
VIEWS.dash = async () => {
  const adm = isStaff(ME.role), prim = ME.role === 'admin';
  const [ov, ev, sy, tr] = await Promise.all([api('/api/reports/overview'), adm ? api('/api/admin/events?min=warn&unread=1&limit=6') : { rows: [] }, prim ? api('/api/admin/sync/status') : null, api('/api/reports/trend').catch(() => ({ rows: [] }))]);
  const lab = (window.STATUS && STATUS.lab) || {}, S = window.STATUS || {};
  const M = {}; ov.rows.forEach(r => { M[r[0]] = r[1]; });
  const g = k => Number(M[k]) || 0, X = V10;
  const series = tr.rows.map(r => ({ l: r[1], v: Number(r[2]) || 0, t: `${r[0] || 'محاضرة'} — ${r[1]}: ${r[2]}% (${r[3]} من ${r[4]})` }));
  const last = series.length ? series[series.length - 1].v : null, prev = series.length > 1 ? series[series.length - 2].v : null;
  const delta = last != null && prev != null ? last - prev : null;
  const dl = delta == null ? '' : `<span class="delta ${delta >= 0 ? 'up' : 'dn'}" title="مقارنة بالمحاضرة السابقة">${delta >= 0 ? '↑' : '↓'} ${Math.abs(Math.round(delta * 10) / 10)}%</span>`;
  const att = g('نسبة الحضور الكلية %'), avg = g('متوسط نتائج الكويزات %'), pass = g('نسبة النجاح في الكويزات %'), atts = g('عدد المحاولات المسلّمة');
  const passN = Math.round(atts * pass / 100), failN = Math.max(0, atts - passN);
  const kpi = (cls, ico, val, lab_, extra) => `<div class="kpi kc-${cls}"><span class="gi gi-${cls}">${ic(ico)}</span><div class="kb"><b>${esc(val)}</b><span>${esc(lab_)}</span></div>${extra || ''}</div>`;
  const hm = new Date().getHours(), greet = hm < 12 ? 'صباح الخير' : hm < 18 ? 'مساء الخير' : 'مساء النور';
  const tasks = [];
  const al = g('تنبيهات أمنية غير مقروءة'); if (al && adm) tasks.push(['sec', 'shield', `${al} تنبيه أمني غير مقروء`, 'راجعها في الأمان والتدقيق']);
  const mp = g('رسائل بانتظار الإرسال'); if (mp) tasks.push(['set', 'gear', `${mp} رسالة بانتظار الإرسال`, 'تُرسل تلقائياً عند توفر الإنترنت']);
  const sus = g('طلاب موقوفون'); if (sus && has('students.manage')) tasks.push(['students', 'users', `${sus} طالب موقوف`, 'راجع حالتهم في الطلاب والدفعات']);
  const st = g('عدد الطلاب'), bound = g('طلاب أجهزتهم مربوطة'); if (st && bound < st && has('students.manage')) tasks.push(['students', 'users', `${st - bound} طالب لم يربط جهازه`, 'يُربط عند أول تسجيل دخول']);
  if (sy && sy.mode !== 'cloud' && sy.pending) tasks.push(['dash', 'db', 'تغييرات بانتظار الرفع للسحابة', 'استخدم «مزامنة الآن» أدناه']);
  const taskRow = t => `<li><button type="button" class="task" data-a="nav" data-id="${t[0]}"><span class="gi gi-o">${ic(t[1])}</span><span><b>${esc(t[2])}</b><small>${esc(t[3])}</small></span></button></li>`;
  html(`<section class="banner" aria-label="ترحيب">
    <div class="bn-tx"><p class="bn-hi">${greet}</p><h1>أهلاً بك، ${esc(ME.name || ME.username)}</h1>
      <div class="bn-meta"><span class="badge violet">${esc(ME.role === 'admin' ? 'المدير الرئيسي' : isStaff(ME.role) ? 'مساعد الإدارة' : 'معيد')}</span>
      <span class="bn-st">${S.alerts && S.alerts.count ? esc(S.alerts.count) + ' تنبيه جديد' : 'لا تنبيهات جديدة'}</span></div>
      <div class="row mt-3">${has('attendance.manage') ? '<button class="btn pri" data-a="nav" data-id="att">فتح التحضير</button>' : ''}${has('reports.view') ? '<button class="btn" data-a="nav" data-id="rep">التقارير</button>' : ''}</div></div>
    <img class="bn-art" src="/static/img/art-admin.svg" alt="" width="420" height="180" loading="lazy" decoding="async"></section>
  <div class="kpis kpis4">
    ${kpi('v', 'users', st, 'عدد الطلاب', `<small class="kmeta">${esc(g('عدد الدفعات'))} دفعة</small>`)}
    ${kpi('b', 'check', att + '%', 'نسبة الحضور الكلية', `<div class="kx">${dl}${X.spark(series.map(x => x.v), 'b')}</div>`)}
    ${kpi('g', 'quiz', avg + '%', 'متوسط نتائج الكويزات', X.bar(avg, 'g'))}
    ${kpi('p', 'chart', pass + '%', 'نسبة النجاح في الكويزات', X.bar(pass, 'p'))}
  </div>
  <div class="dgrid">
    <div class="card"><h2>اتجاه الحضور — آخر المحاضرات</h2>${X.area(series, 'اتجاه نسبة الحضور لآخر المحاضرات')}</div>
    <div class="card"><h2>نتائج الكويزات</h2>${atts ? X.donut([{ v: passN, cls: 'ok', l: 'ناجحون' }, { v: failN, cls: 'bad', l: 'غير ناجحين' }], pass + '%', 'نسبة النجاح') : '<p class="muted">لا توجد محاولات مسلّمة بعد.</p>'}</div>
  </div>
  <div class="dgrid3">
    <div class="card"><h2>أحدث التنبيهات</h2>${ev.rows.map(evRow).join('') || '<p class="muted">لا توجد تنبيهات.</p>'}</div>
    <div class="card"><h2>مهام تحتاج انتباهك <span class="badge ${tasks.length ? 'warn' : 'ok'}">${tasks.length}</span></h2>${tasks.length ? `<ul class="tasks">${tasks.map(taskRow).join('')}</ul>` : '<p class="muted">لا شيء عاجل. كل شيء يسير بشكل جيد.</p>'}</div>
    <div class="card"><h2>مؤشرات سريعة</h2><div class="qtiles">
      <div class="qt"><span class="gi gi-v">${ic('book')}</span><b>${esc(g('عدد المحاضرات'))}</b><span>محاضرة</span></div>
      <div class="qt"><span class="gi gi-b">${ic('quiz')}</span><b>${esc(g('عدد الكويزات'))}</b><span>كويز</span></div>
      <div class="qt"><span class="gi gi-g">${ic('check')}</span><b>${esc(atts)}</b><span>محاولة مسلّمة</span></div>
      <div class="qt"><span class="gi gi-p">${ic('shield')}</span><b>${esc(g('إجمالي الأحداث المسجلة'))}</b><span>حدث مسجّل</span></div></div></div>
  </div>
  <div class="dual">
  <div class="stack">${sy ? `<div class="card"><h2>المزامنة مع السحابة</h2>${sy.mode === 'cloud' ? '<p class="muted">هذه هي النسخة السحابية. المزامنة تُدار من اللابتوب.</p>' :
      `<p>الرابط: ${ltr(sy.cloud_url || 'غير مضبوط')}</p><p>آخر مزامنة: <b>${esc(sy.last_sync || '—')}</b> ${sy.pending ? '<span class="badge warn">تغييرات بانتظار الرفع</span>' : '<span class="badge ok">محدّث</span>'}</p>
      ${sy.url_problem ? `<p class="badge bad">${esc(sy.url_problem)}</p>` : ''}${sy.error ? `<p class="badge bad">${esc(sy.error)}</p>` : ''}<button class="btn pri mt-3" data-a="syncnow">مزامنة الآن</button>`}</div>` : ''}
  ${lab.local_url || lab.site_url || lab.ssid ? `<div class="card"><h2>بيانات المعمل للطلاب</h2>${lab.ssid ? copyRow('شبكة Wi-Fi', lab.ssid) : ''}${lab.local_url ? copyRow('رابط المعمل (داخل الشبكة)', lab.local_url) : ''}${lab.site_url ? copyRow('رابط المنصّة (من أي مكان)', lab.site_url) : ''}</div>` : ''}</div></div>`);
  X.bindCharts(V());
};
ACT.syncnow = async (d, b) => { b.disabled = true; await act(() => api('/api/admin/sync/now', { method: 'POST' }), 'تمت المزامنة'); go('dash'); };

/* ───── الطلاب والدفعات ───── */
VIEWS.students = async () => {
  html(`<div class="page-head"><h1>الطلاب والدفعات</h1></div><div class="grid">
   <div class="card"><h2>الدفعات</h2><div class="chips" id="bch"></div><div class="row mt-3"><input id="bname" class="grow" placeholder="اسم دفعة جديدة"><button class="btn" data-a="addbatch">إضافة دفعة</button></div></div>
   <div class="card"><h2>إضافة طلاب</h2><button type="button" class="btn pri block" data-a="bkopen">إضافة طلاب بالاسم فقط (بدون بريد)</button><p class="muted mt-2">لا يلزم بريد إلكتروني. أو أضفهم بالبريد من الحقل التالي:</p><textarea id="emails" dir="ltr" placeholder="email@example.com, الاسم" aria-label="قائمة الإيميلات، سطر لكل طالب"></textarea>
     <div class="row mt-2"><select id="abatch" class="grow" aria-label="الدفعة"></select><input type="file" id="csvf" accept=".csv,.txt" class="grow" aria-label="ملف CSV"><button class="btn pri" data-a="addst">إضافة</button></div></div>
   <div class="card"><h2>بيانات الدخول</h2><p class="muted">تُوضع الرسائل في طابور البريد وتُرسل تلقائياً عند توفر الإنترنت. كلمات السر تُمسح بعد وضعها في الطابور.</p>
     <div class="row mt-3"><button class="btn amber" data-a="sendcred">إرسال بيانات الحسابات</button><button class="btn" data-a="showcred">عرض الجديدة ونسخها</button><button class="btn" data-a="csvcred">تنزيل CSV</button></div></div></div>
  <div class="card mt-4"><div class="row"><select id="fb" class="sm-in" aria-label="تصفية بالدفعة"></select><select id="fs" class="sm-in" aria-label="تصفية بالحالة"></select><select id="fa" class="sm-in" aria-label="تصفية بالنشاط"></select><select id="fd" class="sm-in" aria-label="مدة اعتبار الطالب نشطاً" title="الطالب نشط إن ظهر خلال"></select><input id="fq" class="grow" placeholder="بحث بالاسم أو المستخدم أو الإيميل" type="search"></div>
   <div class="row my-2"><select id="bulk" class="sm-in" aria-label="إجراء جماعي"><option value="">إجراء جماعي…</option><option value="suspend">إيقاف</option><option value="activate">تفعيل</option><option value="set_batch">نقل لدفعة</option>${ME.role === 'admin' ? '<option value="delete">حذف نهائي</option>' : ''}</select>
   <select id="bbatch" class="sm-in" aria-label="الدفعة المستهدفة"></select><button class="btn sm" data-a="bulk">تطبيق على المحدد</button><button class="btn sm" data-a="bkreissue">إصدار بيانات دخول جديدة للمحدد</button><span class="muted" id="cnt" role="status"></span></div>
   <div class="scroll" id="stt"></div></div>`);
  const fillBatches = () => {
    $('#bch').innerHTML = BATCHES.map(([id, n]) => `<span class="chip">${esc(n)}<button class="btn sm" data-a="delbatch" data-id="${id}" aria-label="حذف الدفعة ${esc(n)}">${ic('x')}</button></span>`).join('') || '<span class="muted">لا توجد دفعات</span>';
    $('#abatch').innerHTML = opts(BATCHES, '', 'بدون دفعة'); $('#bbatch').innerHTML = opts(BATCHES, '', 'الدفعة المستهدفة');
    const v = $('#fb').value; $('#fb').innerHTML = opts(BATCHES, v, 'كل الدفعات');
    $('#fs').innerHTML = opts([['active', 'نشط'], ['suspended', 'موقوف']], $('#fs').value, 'كل الحالات');
    $('#fa').innerHTML = opts([['active', 'نشطون'], ['inactive', 'غير نشطين'], ['never', 'لم يدخلوا بعد'], ['disabled', 'معطّلون (موقوفون)']], $('#fa').value, 'كل مستويات النشاط');
    if (!$('#fd').options.length) $('#fd').innerHTML = [3, 7, 14, 30, 60].map(d => `<option value="${d}">نشط = ظهر خلال ${d} يوم</option>`).join('');
  };
  const load = async () => {
    ROWS = await api('/api/admin/students?' + qs({ batch_id: $('#fb').value, status: $('#fs').value, act: $('#fa').value, q: $('#fq').value }));
    if (ROWS.length && !$('#fd').dataset.set) { $('#fd').value = String(ROWS[0].inactive_days); $('#fd').dataset.set = '1'; }
    const AC = { active: 'نشط', inactive: 'غير نشط', never: 'لم يدخل بعد', disabled: 'معطّل' };
    $('#cnt').textContent = `${ROWS.length} طالب` + (ROWS.length ? ` • ${ROWS.filter(s => s.online).length} متصل الآن` : '');
    $('#stt').innerHTML = tableHtml(['#sel', 'الاسم', 'المستخدم', 'الإيميل', 'الدفعة', 'الحالة', 'الجهاز', 'آخر ظهور', 'حضور', ''], ROWS.map(s => [
      `<input type="checkbox" class="ck" value="${s.id}" aria-label="تحديد ${esc(s.name || s.username)}">`, `${esc(s.name)} <small class="muted">${s.online ? '🟢 متصل' : AC[s.activity] || ''}</small>`, ltr(s.username), ltr(s.email), esc(s.batch),
      cell(s.status === 'active' ? 'نشط' : 'موقوف'), (s.bound ? cell('مربوط') : '<span class="badge">غير مربوط</span>') + (s.pending ? ' <span class="badge warn">لم تُرسل بياناته</span>' : ''),
      `<span class="badge ${s.activity === 'active' ? '' : 'warn'}">${s.online ? '🟢 متصل الآن' : AC[s.activity] || ''}</span> <span class="muted">${esc(s.last_seen || 'لم يدخل')} ${ltr(s.last_ip)}</span>`, s.present,
      `<div class="row"><button class="btn sm" data-a="stedit" data-id="${s.id}">تعديل</button><button class="btn sm" data-a="stpw" data-id="${s.id}">كلمة سر</button><button class="btn sm" data-a="stdev" data-id="${s.id}">إعادة الجهاز</button><a class="btn sm" href="/report?name=student_full&user_id=${s.id}" target="_blank" rel="noopener">ملف</a></div>`]), true);
    a11y(V());
  };
  window.reloadStudents = async () => { BATCHES = (await api('/api/batches')).map(b => [b.id, b.name]); fillBatches(); await load(); };
  fillBatches(); await load();
  ['fb', 'fs', 'fa'].forEach(i => $('#' + i).onchange = load);
  $('#fd').onchange = async () => { if (await act(() => api('/api/admin/settings', { method: 'PUT', body: { inactive_days: $('#fd').value } }), 'تم الحفظ')) load(); }; let tm; $('#fq').oninput = () => { clearTimeout(tm); tm = setTimeout(load, 300); };
  V().onchange = e => { if (e.target.id === 'all') $$('.ck').forEach(c => (c.checked = e.target.checked)); };
  $('#csvf').onchange = async e => { const f = e.target.files[0]; if (f) $('#emails').value += '\n' + await f.text(); };
};
ACT.addbatch = async () => { if (await act(() => api('/api/admin/batches', { method: 'POST', body: { name: $('#bname').value } }), 'أُضيفت الدفعة')) reloadStudents(); };
ACT.delbatch = async d => { if (await ask('حذف الدفعة؟ (لن يُحذف طلابها)', { danger: true, ok: 'حذف' })) { await act(() => api('/api/admin/batches/' + d.id, { method: 'DELETE' })); reloadStudents(); } };
ACT.addst = async () => {
  const r = await act(() => api('/api/admin/students', { method: 'POST', body: { emails: $('#emails').value.split('\n').filter(x => x.trim()), batch_id: +$('#abatch').value || null } })); if (!r) return;
  const L = (t, rows) => rows.length ? `<h3 class="mt-3">${t} (${rows.length})</h3><ul class="flags">${rows.map(x => `<li>${x}</li>`).join('')}</ul>` : '';
  const msg = `<p><b>${r.created ? `✓ أُضيف ${r.created} طالب جديد` : 'لم يُضف طلاب جدد'}</b></p>`
    + L('موجودون عندك مسبقاً (لم يتكرروا)', r.existing.map(x => `${esc(x.email)} ← اسم المستخدم: <b dir="ltr">${esc(x.username)}</b>`))
    + L('اسم المستخدم مأخوذ لدى معيد آخر فأُعطي اسماً مختلفاً (البريد نفسه يبقى كما هو)', r.renamed.map(x => `${esc(x.email)} ← <b dir="ltr">${esc(x.username)}</b>`))
    + L('لم يُضافوا', r.skipped.map(esc));
  if (r.existing.length || r.renamed.length || r.skipped.length) modal(msg, { title: 'نتيجة إضافة الطلاب' }); else toast(`أُضيف ${r.created} طالب`);
  $('#emails').value = ''; reloadStudents();
  if (r.created) ACT.showcred();
};
ACT.sendcred = async () => { const r = await act(() => api('/api/admin/send-credentials', { method: 'POST' })); if (r) { toast(`وُضع ${r.queued} إيميل في الطابور`); reloadStudents(); } };
ACT.csvcred = () => download('/api/admin/credentials.csv', 'credentials.csv');
ACT.showcred = async () => {
  const d = await act(() => api('/api/admin/credentials')); if (!d) return;
  const lab = (window.STATUS && STATUS.lab) || {};
  modal(`<p class="muted">حسابات لم تُرسل بياناتها بعد. القيم تُنسخ بنقرة واحدة.</p>
   ${lab.ssid ? copyRow('شبكة المعمل (Wi-Fi)', lab.ssid) : ''}${lab.local_url ? copyRow('رابط المعمل', lab.local_url) : ''}${lab.site_url ? copyRow('رابط المنصّة', lab.site_url) : ''}
   ${d.map(u => `<div class="divider-row"><b>${esc(u.name || u.username)}</b>${copyRow('اسم المستخدم', u.username)}${copyRow('كلمة السر', u.password)}</div>`).join('') || '<p class="muted">لا توجد حسابات بانتظار الإرسال.</p>'}`, { title: 'بيانات الدخول الجديدة' });
};
ACT.bulk = async () => {
  const ids = $$('.ck:checked').map(c => +c.value), a = $('#bulk').value;
  if (!ids.length || !a) return toast('حدّد طلاباً واختر إجراءً', true);
  if (a === 'delete' && !(await ask(`حذف ${ids.length} طالب وكل سجلاتهم نهائياً؟`, { danger: true, ok: 'حذف نهائي' }))) return;
  if (await act(() => api('/api/admin/students/bulk', { method: 'POST', body: { ids, action: a, batch_id: +$('#bbatch').value || null } }), 'تم التنفيذ')) reloadStudents();
};
ACT.stdev = async d => { if (await ask('إعادة ضبط جهاز الطالب؟')) { await act(() => api(`/api/admin/students/${d.id}/reset-device`, { method: 'POST' }), 'تمت إعادة الضبط'); reloadStudents(); } };
ACT.stpw = async d => {
  if (!(await ask('توليد كلمة سر جديدة؟ ستنتهي جلسة الطالب الحالية.'))) return;
  const send = await ask('هل تريد أيضاً إرسالها للطالب بالإيميل؟', { ok: 'نعم، أرسلها' });
  const r = await act(() => api(`/api/admin/students/${d.id}/reset-password`, { method: 'POST', body: { send } })); if (!r) return;
  modal(`${copyRow('اسم المستخدم', r.username)}${copyRow('كلمة السر الجديدة', r.password)}<p class="muted">تظهر هذه المرة فقط.</p>`, { title: 'كلمة سر جديدة' });
};
ACT.stedit = d => {
  const s = ROWS.find(x => x.id === +d.id);
  const m = modal(`<label for="en">الاسم</label><input id="en" value="${esc(s.name)}"><label for="ee">الإيميل</label><input id="ee" dir="ltr" value="${esc(s.email)}">
   <label for="eb">الدفعة</label><select id="eb">${opts(BATCHES, s.batch_id, 'بدون دفعة')}</select><label for="es">الحالة</label><select id="es">${opts([['active', 'نشط'], ['suspended', 'موقوف']], s.status)}</select>
   <div class="row mt-4"><button class="btn pri" id="esave">حفظ</button><button class="btn" data-a="mclose">إلغاء</button></div>`, { title: 'تعديل الطالب' });
  $('#esave', m).onclick = async () => { if (await act(() => api('/api/admin/students/' + d.id, { method: 'PUT', body: { name: $('#en', m).value, email: $('#ee', m).value, batch_id: +$('#eb', m).value || null, status: $('#es', m).value } }), 'تم الحفظ')) { m.close(); reloadStudents(); } };
};

/* ───── التحضير ───── */
VIEWS.att = async () => {
  const [ses, subs] = await Promise.all([api('/api/admin/sessions'), soft('/api/subjects')]);
  html(`<div class="page-head"><h1>التحضير</h1></div><div class="card"><div class="row"><select id="ssel" class="grow" aria-label="المحاضرة"></select><button class="btn danger sm" data-a="sdel">حذف المحاضرة</button></div>
   <div class="row mt-3"><input id="stitle" class="grow" placeholder="عنوان محاضرة جديدة، مثال: معمل 5"><select id="sbatch" class="sm-in" aria-label="الدفعة">${opts(BATCHES, '', 'كل الدفعات')}</select><select id="ssub" class="sm-in" aria-label="المادة">${opts(subs.map(s => [s.id, s.name]), '', 'بدون مادة')}</select><button class="btn pri" data-a="snew">إنشاء محاضرة</button></div></div>
  <div class="dual mt-4"><div class="stack"><div class="card"><h2>بوابة التحضير</h2><div id="aring" class="ringbox"></div><p class="muted center reserve" id="amode">&nbsp;</p>
    <div class="row center"><button class="btn pri" data-a="aopen">فتح التحضير…</button><button class="btn" data-a="aext">+5 دقائق</button><button class="btn danger" data-a="aclose">إغلاق</button></div>
    <p class="muted center mt-3" role="status">حاضر <b id="pc">0</b> من <b id="tc">0</b></p></div>
   <div class="card hide" id="codecard"><h2>رمز التحضير الحالي</h2><p class="muted">اعرضه على الشاشة فقط ولا ترسله للطلاب؛ يتغيّر كل 30 ثانية.</p><div class="codebox"><p class="bigcode" id="bigcode" aria-live="off">----</p><progress id="codebar" max="30" value="30" aria-label="الوقت المتبقي لتغيّر الرمز"></progress><span class="muted" id="codeleft"></span></div></div></div>
   <div class="stack"><div class="card"><h2>الحاضرون</h2><div class="list minh" id="plist"></div></div><div class="card"><h2>لم يحضروا بعد</h2><div class="list minh" id="mlist"></div></div></div></div>`);
  $('#ssel').innerHTML = ses.map(s => `<option value="${s.id}">${esc(s.title)} — ${esc(s.date)} (${esc(s.batch)})</option>`).join('') || '<option value="">أنشئ محاضرة أولاً</option>';
  if (SID && ses.some(s => s.id === +SID)) $('#ssel').value = SID; SID = $('#ssel').value || null;
  $('#ssel').onchange = () => { SID = $('#ssel').value; pollAtt(); };
  ring($('#aring'), 0, 0, '—');
  pollAtt(); mine(pollAtt, 3000); mine(tickAtt, 1000);
};
async function pollAtt() {
  if (!SID || CUR !== 'att') return; try { LIVE = await api(`/api/admin/sessions/${SID}/live`); liveAt = Date.now(); } catch (e) { return; }
  const cc = $('#codecard'); if (cc) { cc.classList.toggle('hide', !LIVE.code); if (LIVE.code) { $('#bigcode').textContent = LIVE.code.code; } }
  $('#pc').textContent = LIVE.present.length; $('#tc').textContent = LIVE.eligible;
  $('#amode').textContent = LIVE.att_total ? 'النمط: ' + ({ local: 'محلي', online: 'أونلاين', both: 'محلي + أونلاين' }[LIVE.mode] || '') : 'لم يُفتح بعد';
  $('#plist').innerHTML = LIVE.present.map(p => `<div><span>${esc(p.name)} ${cell(p.status)}</span><span class="muted">${esc(p.at)} • ${p.method === 'manual' ? 'يدوي' : p.source === 'cloud' ? 'أونلاين' : 'محلي'} <button class="btn sm danger" data-a="mk" data-u="${p.id}" data-s="none" aria-label="إلغاء حضور ${esc(p.name)}">${ic('x')}</button></span></div>`).join('') || '<p class="muted">لا أحد بعد</p>';
  $('#mlist').innerHTML = LIVE.missing.map(m => `<div><span>${esc(m.name)} ${m.status ? cell(m.status) : ''}</span><span class="row"><button class="btn sm" data-a="mk" data-u="${m.id}" data-s="present">حاضر</button><button class="btn sm" data-a="mk" data-u="${m.id}" data-s="excused">معتذر</button></span></div>`).join('') || '<p class="muted">حضر الجميع 👌</p>';
}
function tickAtt() {
  if (!LIVE || !$('#aring')) return;
  if (LIVE.code) { const l = Math.max(0, LIVE.code.left - Math.floor((Date.now() - liveAt) / 1000)); $('#codebar').value = l; $('#codeleft').textContent = 'يتغيّر خلال ' + l + ' ث'; if (l <= 0 && Date.now() - liveAt > 1500) pollAtt(); } const r = Math.max(0, LIVE.att_remaining - (Date.now() - liveAt) / 1000); ring($('#aring'), r, LIVE.att_total, r > 0 ? 'البوابة مفتوحة' : 'مغلقة'); }
ACT.mk = async d => { await act(() => api('/api/admin/attendance/manual', { method: 'POST', body: { session_id: +SID, user_id: +d.u, status: d.s } })); pollAtt(); };
ACT.snew = async () => { const r = await act(() => api('/api/admin/sessions', { method: 'POST', body: { title: $('#stitle').value, batch_id: +$('#sbatch').value || null, subject_id: +$('#ssub').value || null } })); if (r) { SID = r.id; go('att'); } };
ACT.sdel = async () => { if (SID && await ask('حذف المحاضرة مع الحضور والكويزات المرتبطة نهائياً؟', { danger: true, ok: 'حذف نهائي' })) { await act(() => api('/api/admin/sessions/' + SID, { method: 'DELETE' }), 'تم الحذف'); SID = null; go('att'); } };
ACT.aext = async () => { if (SID) { await act(() => api(`/api/admin/sessions/${SID}/attendance/extend`, { method: 'POST', body: { minutes: 5 } }), 'تم التمديد'); pollAtt(); } };
ACT.aclose = async () => { if (SID) { await act(() => api(`/api/admin/sessions/${SID}/attendance/close`, { method: 'POST' }), 'أُغلقت البوابة'); pollAtt(); } };
ACT.aopen = () => {
  if (!SID) return toast('أنشئ محاضرة أولاً', true);
  let mode = ME.mode === 'cloud' ? 'online' : 'local';
  const ch = (k, t, d) => `<button type="button" class="choice" data-k="${k}" aria-pressed="${mode === k}"${ME.mode === 'cloud' && k !== 'online' ? ' disabled' : ''}><b>${t}</b><small>${d}</small></button>`;
  const m = modal(`<div class="choices">${ch('local', 'تحضير محلي', 'على شبكة اللابتوب داخل المعمل')}${ch('online', 'تحضير أونلاين', 'على الموقع من أي مكان (يتطلب إنترنت)')}${ch('both', 'الاثنان معاً', 'محلي + أونلاين في نفس الوقت')}</div>
   <div class="two"><div><label for="om">مدة التحضير (دقائق)</label><input id="om" type="number" min="1" value="10"></div><div><label for="ol">يُحسب «متأخراً» بعد (دقائق، 0 = بدون)</label><input id="ol" type="number" min="0" value="0"></div></div>
   <label class="check"><input type="checkbox" id="orc" checked> اشتراط رمز التحضير المتغيّر (موصى به لمنع التحضير بالإنابة)</label>
   <p class="muted mt-2">التحضير المحلي يُرفع للسحابة تلقائياً ويبقى محفوظاً محلياً أيضاً.</p>
   <div class="row mt-4"><button class="btn pri" id="ook">فتح التحضير</button><button class="btn" data-a="mclose">إلغاء</button></div>`, { title: 'كيف تريد فتح التحضير؟' });
  $$('.choice', m).forEach(c => c.onclick = () => { mode = c.dataset.k; $$('.choice', m).forEach(x => x.setAttribute('aria-pressed', x === c)); });
  $('#ook', m).onclick = async () => {
    $('#ook', m).disabled = true;
    const r = await act(() => api(`/api/admin/sessions/${SID}/attendance/open`, { method: 'POST', body: { mode, minutes: +$('#om', m).value, late_after: +$('#ol', m).value, req_code: $('#orc', m).checked } }));
    m.close(); if (!r) return;
    if (r.cloud && !r.cloud.ok) toast('فُتح محلياً لكن تعذّر فتحه أونلاين: ' + r.cloud.msg, true); else toast('فُتحت البوابة');
    pollAtt(); pollStatus();
  };
};

/* ───── الكويزات ───── */
const optsForm = (o, p) => `<div class="two"><div><label for="${p}_tm">نمط الوقت</label><select id="${p}_tm">${opts([['total', 'وقت إجمالي للكويز'], ['per_question', 'وقت متساوٍ لكل سؤال']], o.time_mode)}</select></div>
 <div><label for="${p}_sr">عرض النتيجة للطالب</label><select id="${p}_sr">${opts([['immediate', 'فور التسليم'], ['after_close', 'بعد إيقاف الكويز'], ['never', 'لا تُعرض']], o.show_result)}</select></div>
 <div><label for="${p}_pp">نسبة النجاح %</label><input id="${p}_pp" type="number" min="0" max="100" value="${o.pass_percent}"></div>
 <div><label for="${p}_mv">مخالفات قبل التسليم التلقائي</label><input id="${p}_mv" type="number" min="1" value="${o.max_violations}"></div>
 <div><label for="${p}_jm">مهلة الدخول (دقائق، 0 = بقدر المدة)</label><input id="${p}_jm" type="number" min="0" value="${o.join_minutes}"></div></div>
 ${[['sq', 'خلط ترتيب الأسئلة', o.shuffle_q], ['so', 'خلط الخيارات', o.shuffle_opts], ['ab', 'السماح بالرجوع للسؤال السابق (يُعطَّل مع وقت لكل سؤال)', o.allow_back], ['ra', 'اشتراط تسجيل الحضور قبل الكويز', o.require_attendance], ['em', 'إرسال النتيجة للطالب بالإيميل', o.email_result]].map(([k, t, v]) => `<label class="check"><input type="checkbox" id="${p}_${k}"${v ? ' checked' : ''}>${t}</label>`).join('')}`;
const readOpts = (p, r = document) => ({ time_mode: $(`#${p}_tm`, r).value, show_result: $(`#${p}_sr`, r).value, pass_percent: +$(`#${p}_pp`, r).value, max_violations: +$(`#${p}_mv`, r).value, join_minutes: +$(`#${p}_jm`, r).value, shuffle_q: $(`#${p}_sq`, r).checked, shuffle_opts: $(`#${p}_so`, r).checked, allow_back: $(`#${p}_ab`, r).checked, require_attendance: $(`#${p}_ra`, r).checked, email_result: $(`#${p}_em`, r).checked });

VIEWS.quiz = async () => {
  const ses = await api('/api/admin/sessions'); QDRAFT = [];
  const DEF = META.quiz_defaults;
  html(`<div class="page-head"><h1>الكويزات</h1></div><div class="dual"><div class="card"><h2>كويز جديد</h2>
    <label for="qs">المحاضرة</label><select id="qs">${opts(ses.map(s => [s.id, `${s.title} — ${s.date}`]), SID)}</select>
    <div class="row"><div class="grow"><label for="qt">العنوان</label><input id="qt" value="كويز سريع"></div><div class="w-s"><label for="qd">المدة (د)</label><input id="qd" type="number" min="1" value="5"></div><div class="w-m"><label for="qc">عدد الأسئلة</label><input id="qc" type="number" min="0" value="20" title="0 = كل الأسئلة"></div></div>
    <h2 class="mt-4">الإعدادات التفصيلية</h2>${optsForm(DEF, 'o')}</div>
   <div class="card"><h2>الأسئلة</h2><label for="qtext">ألصق الأسئلة (JSON / CSV / نص) أو ارفع ملفاً</label><textarea id="qtext" dir="auto" placeholder="Q: ...&#10;A) ...&#10;B) ...&#10;Answer: A"></textarea>
    <div class="row mt-2"><input type="file" id="qfile" accept=".json,.csv,.txt,.docx,.pdf" class="grow" aria-label="ملف الأسئلة"><button class="btn" data-a="qparse">إضافة من النص/الملف</button></div>
    <h2 class="mt-4">إضافة سؤال يدوياً</h2><input id="mq" placeholder="نص السؤال">
    <div class="two mt-2"><input id="m1" placeholder="الخيار 1"><input id="m2" placeholder="الخيار 2"><input id="m3" placeholder="الخيار 3"><input id="m4" placeholder="الخيار 4"></div>
    <div class="row mt-2"><select id="mc" class="sm-in" aria-label="رقم الإجابة الصحيحة">${opts([[1, 'الإجابة: 1'], [2, 'الإجابة: 2'], [3, 'الإجابة: 3'], [4, 'الإجابة: 4']], 1)}</select><button class="btn" data-a="qmadd">إضافة السؤال</button></div>
    <p class="muted">اترك الخيارات فارغة لسؤال صح/خطأ (الإجابة 1 = صح، 2 = خطأ).</p>
    <div id="qprev" class="mt-3"></div>
    <div class="row mt-3"><button class="btn pri" id="qsave" data-a="qsave" disabled>حفظ الكويز</button><span class="muted" id="qhint" role="status"></span></div></div></div>
  <div class="card mt-4"><h2>كل الكويزات</h2><div id="qlist"></div></div>`);
  ['qd', 'qc'].forEach(i => $('#' + i).oninput = qprev);
  qprev(); loadQ(); mine(loadQ, 5000);
};
function qprev() {
  if (!$('#qprev')) return;
  $('#qprev').innerHTML = QDRAFT.length ? `<p><b>${QDRAFT.length}</b> سؤال جاهز</p><div class="list">${QDRAFT.map((q, i) => `<div><span>${i + 1}. ${esc(q.q.slice(0, 70))} <span class="badge">${q.type === 'tf' ? 'صح/خطأ' : 'متعدد'}</span></span><button class="btn sm danger" data-a="qdel" data-i="${i}" aria-label="حذف السؤال ${i + 1}">${ic('x')}</button></div>`).join('')}</div>` : '';
  $('#qsave').disabled = !QDRAFT.length;
  const n = +$('#qc').value || QDRAFT.length;
  $('#qhint').textContent = QDRAFT.length ? `≈ ${Math.max(5, Math.round(+$('#qd').value * 60 / Math.max(1, n)))} ثانية لكل سؤال` : '';
}
ACT.qdel = d => { QDRAFT.splice(+d.i, 1); qprev(); };
ACT.qparse = async () => {
  const f = new FormData(); f.append('text', $('#qtext').value); if ($('#qfile').files[0]) f.append('file', $('#qfile').files[0]);
  const r = await act(() => api('/api/admin/quiz/parse', { method: 'POST', form: f })); if (!r) return;
  QDRAFT.push(...r.questions); $('#qtext').value = ''; $('#qfile').value = ''; toast(`أُضيف ${r.count} سؤال`); qprev();
};
ACT.qmadd = () => {
  const q = $('#mq').value.trim(), o = ['m1', 'm2', 'm3', 'm4'].map(i => $('#' + i).value.trim()).filter(Boolean), a = +$('#mc').value - 1;
  if (!q) return toast('اكتب نص السؤال', true);
  const tf = o.length < 2; if (a >= (tf ? 2 : o.length)) return toast('رقم الإجابة الصحيحة خارج الخيارات', true);
  QDRAFT.push({ q, type: tf ? 'tf' : 'mcq', options: tf ? ['صح', 'خطأ'] : o, answer: a });
  ['mq', 'm1', 'm2', 'm3', 'm4'].forEach(i => ($('#' + i).value = '')); qprev();
};
ACT.qsave = async () => {
  if (!$('#qs').value) return toast('اختر محاضرة', true);
  const r = await act(() => api('/api/admin/quizzes', { method: 'POST', body: { session_id: +$('#qs').value, title: $('#qt').value, duration_min: +$('#qd').value, count: +$('#qc').value, questions: QDRAFT, opts: readOpts('o') } }), 'تم حفظ الكويز');
  if (r) { QDRAFT = []; qprev(); loadQ(); }
};
async function loadQ() {
  if (!$('#qlist')) return; const d = await api('/api/admin/quizzes'); window.QCACHE = d; if (!$('#qlist')) return;
  $('#qlist').innerHTML = d.map(q => `<div class="divider-row"><div class="row"><b class="grow">${esc(q.title)}</b>${q.active ? '<span class="badge ok">شغّال</span>' : '<span class="badge">متوقف</span>'}</div>
   <p class="muted">${esc(q.session)} • ${q.questions} سؤال${q.count ? ` (يظهر ${q.count})` : ''} • ${q.minutes} د • سُلّم ${q.submitted} • ${q.opts.time_mode === 'per_question' ? 'وقت لكل سؤال' : 'وقت إجمالي'} • نجاح ${q.opts.pass_percent}%${q.active ? ` • متبقي للدخول ${fmt(q.remaining)}` : ''}</p>
   <div class="row">${q.active ? `<button class="btn sm danger" data-a="qa" data-id="${q.id}" data-x="stop">إيقاف</button>` : `<button class="btn sm pri" data-a="qa" data-id="${q.id}" data-x="start">بدء الكويز</button>`}
   <button class="btn sm" data-a="qres" data-id="${q.id}">النتائج</button><button class="btn sm" data-a="qmon" data-id="${q.id}">المراقبة والخطر</button><button class="btn sm" data-a="qset" data-id="${q.id}">الإعدادات</button>
   <a class="btn sm" href="/report?name=question_analysis&quiz_id=${q.id}" target="_blank" rel="noopener">تحليل الأسئلة</a>
   ${isStaff(ME.role) ? `<button class="btn sm danger" data-a="qdelete" data-id="${q.id}">حذف</button>` : ''}</div></div>`).join('') || '<p class="muted">لا توجد كويزات</p>';
}
ACT.qa = async d => { await act(() => api(`/api/admin/quizzes/${d.id}/${d.x}`, { method: 'POST' }), d.x === 'start' ? 'بدأ الكويز' : 'توقف الكويز'); loadQ(); pollStatus(); };
ACT.qdelete = async d => { if (await ask('حذف الكويز ونتائجه نهائياً؟', { danger: true, ok: 'حذف' })) { await act(() => api('/api/admin/quizzes/' + d.id, { method: 'DELETE' })); loadQ(); } };
ACT.qset = d => {
  const q = QCACHE.find(x => x.id === +d.id);
  const m = modal(`${optsForm(q.opts, 'e')}<div class="row mt-4"><button class="btn pri" id="esv">حفظ</button><button class="btn" data-a="mclose">إلغاء</button></div>`, { title: 'إعدادات: ' + q.title });
  $('#esv', m).onclick = async () => { if (await act(() => api(`/api/admin/quizzes/${d.id}/opts`, { method: 'PUT', body: { opts: readOpts('e', m) } }), 'تم الحفظ')) m.close(); };
};
ACT.qres = async d => {
  const r = await act(() => api(`/api/admin/quizzes/${d.id}/results`)); if (!r) return;
  document.querySelectorAll('dialog[data-res]').forEach(x => x.close());
  const m = modal(`<div class="scroll">${tableHtml(['الطالب', 'الدرجة', '%', 'النتيجة', 'الزمن', 'مخالفات', 'الخطر', ''], r.map(x => [esc(x.name), `${x.score}/${x.total}`, x.percent, cell(x.passed ? 'ناجح' : 'راسب'), fmt(x.seconds), `${x.violations}${x.auto ? ' <span class="badge warn">تلقائي</span>' : ''}`, `<span class="risk ${x.level}">${x.risk}</span>${x.invalid ? ' <span class="badge bad">مُبطلة</span>' : ''}`, `<div class="row"><button class="btn sm danger" data-a="qreset" data-q="${d.id}" data-u="${x.user_id}">إعادة المحاولة</button>${x.invalid ? '' : `<button class="btn sm" data-a="qinv" data-q="${d.id}" data-u="${x.user_id}">إبطال</button>`}</div>`]), true)}</div>`, { title: 'نتائج الكويز' });
  m.dataset.res = 1;
};
ACT.qreset = async d => { if (await ask('حذف محاولة الطالب ليعيد الكويز؟', { danger: true })) { await act(() => api(`/api/admin/quizzes/${d.q}/reset/${d.u}`, { method: 'POST' }), 'تمت إعادة المحاولة'); ACT.qres({ id: d.q }); } };

ACT.qinv = async d => { if (await ask('إبطال محاولة الطالب؟ تُصفَّر درجته ويبقى السجل للمراجعة.', { danger: true, ok: 'إبطال' })) { await act(() => api(`/api/admin/quizzes/${d.q}/invalidate/${d.u}`, { method: 'POST' }), 'أُبطلت المحاولة'); ACT.qres({ id: d.q }); } };

/* مراقبة حيّة: من يجيب الآن، آخر نبض، درجة الخطر وأسبابها، وأزواج تشابه الإجابات الخاطئة */
ACT.qmon = async d => {
  const m = modal('<div id="monb">' + SKEL + '</div>', { title: 'مراقبة الكويز' });
  const draw = async () => {
    const x = await api(`/api/admin/quizzes/${d.id}/monitor`); const b = $('#monb', m); if (!b) return;
    b.innerHTML = `<p class="muted">${x.active ? 'الكويز شغّال — يتحدّث كل 6 ثوانٍ' : 'الكويز متوقف'}. الخطر مؤشر وليس حكماً: راجع الأسباب قبل أي إجراء.</p>
    <div class="scroll">${tableHtml(['الطالب', 'الحالة', 'أجاب', 'آخر نبض', 'مخالفات', 'الخطر', ''], x.rows.map(t => [esc(t.name), t.invalid ? '<span class="badge bad">مُبطلة</span>' : t.done ? 'سلّم' : 'يجيب', String(t.answered), t.ping_ago == null ? '—' : t.ping_ago + ' ث', String(t.violations), `<span class="risk ${t.level}">${t.risk}</span>${t.flags.length ? `<ul class="flags">${t.flags.map(f => `<li>${esc(f.why)} (+${f.pts})</li>`).join('')}</ul>` : ''}`, t.invalid ? '' : `<button class="btn sm danger" data-a="qinv" data-q="${d.id}" data-u="${t.user_id}">إبطال</button>`]), true)}</div>
    <h3 class="mt-4">تشابه الإجابات الخاطئة</h3>${x.pairs.length ? `<div class="scroll">${tableHtml(['الطالب أ', 'الطالب ب', 'أخطاء مشتركة', 'النسبة %', 'تسليم متقارب', 'نفس الشبكة'], x.pairs.map(p => [esc(p.a_name), esc(p.b_name), String(p.shared), String(p.ratio), p.close_submit ? 'نعم' : 'لا', p.same_ip ? 'نعم' : 'لا']), true)}</div>` : '<p class="muted">لا تشابه مريب حتى الآن (يظهر بعد تسليم الطلاب).</p>'}`;
  };
  await draw(); const iv = setInterval(() => { if (!document.hidden) draw().catch(() => {}); }, 6000); m.addEventListener('close', () => clearInterval(iv));
};
