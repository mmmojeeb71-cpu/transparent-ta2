const TAB = Math.random().toString(36).slice(2, 12);
const FP = () => (window.ttaFp ? window.ttaFp() : '');
let ME, ST = null, stAt = 0, EX = null, MODE = 'local', CUR = 'lab', timers = [];
const V = () => $('#view');
const VIEW = {};
const html = h => { V().innerHTML = h; a11y(V()); };
const TITLES = { lab: 'التحضير والكويز', mat: 'المواد التعليمية', com: 'المجتمع', rec: 'سجلّي', ins: 'مؤسستي' };

(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; } mustChange(ME);
  if (isStaff(ME.role)) return (location.href = '/admin');
  if (ME.role === 'super') return (location.href = '/super');
  MODE = ME.mode;
  const items = [{ id: 'lab', t: MODE === 'cloud' ? 'التحضير أونلاين' : 'المعمل', i: 'check' }, { id: 'mat', t: 'المواد', i: 'book' }, { id: 'com', t: 'المجتمع', i: 'link', sec: 1 }, { id: 'rec', t: 'سجلّي', i: 'chart' }];
  if (ME.institution_id) items.splice(1, 0, { id: 'ins', t: 'مؤسستي', i: 'book' });
  const manage = ME.perms.some(p => p.endsWith('.manage') || p === 'materials.upload' || p.startsWith('reports'));
  if (manage) items.push({ id: 'adm', t: 'لوحة الإدارة', i: 'gear', href: '/admin', sec: 1 });
  items.push({ id: 'un', t: 'اسم المستخدم', i: 'user', sec: 1 });
  items.push({ id: 'pw', t: 'كلمة السر', i: 'lock', sec: 1 });
  shell({ items, who: `<b>${esc(ME.name)}</b>${esc(ME.batch || '')}`, status: true });
  setStatus('mode', MODE === 'cloud' ? 'سحابي' : 'محلي', 'ok');
  ['sync', 'mail', 'alerts'].forEach(k => $(`.st[data-k="${k}"]`).remove());
  const net = () => setStatus('mode', (MODE === 'cloud' ? 'سحابي' : 'محلي') + (navigator.onLine ? '' : ' · بلا اتصال'), navigator.onLine ? 'ok' : 'bad');
  addEventListener('online', net); addEventListener('offline', net);
  go('lab');
  every(async () => { try { const m = await api('/api/me'); if (!EX && m.perms.slice().sort().join() !== ME.perms.slice().sort().join()) location.reload(); } catch (e) { } }, 30000);
})();

/* عناصر التنقل: كلمة السر نافذة، والبقية تبويبات */
ACT.nav = d => { if (d.id === 'pw') return pwBox(); if (d.id === 'un') return unBox(); go(d.id, true); };
async function unBox() {
  let s; try { s = await api('/api/profile/username'); } catch (e) { return toast(e.message, true); }
  const can = s.left > 0 && !s.next_at;
  const m = modal(`<p>اسم المستخدم الحالي: <b dir="ltr">${esc(s.username)}</b></p><p class="muted">يمكن التغيير ${s.max} مرتين كحد أقصى، وبين التغييرين ${s.gap_days} يوماً. المتبقي: <b>${s.left}</b>${s.next_at ? ' • التغيير القادم بعد ' + esc(s.next_at) : ''}</p>${can ? `<label for="un">اسم المستخدم الجديد</label><input id="un" dir="ltr" maxlength="32" autocomplete="off" autocapitalize="none"><label for="unp">كلمة السر للتأكيد</label><input id="unp" type="password" dir="ltr" autocomplete="current-password">` : ''}
   <div class="row mt-4">${can ? '<button class="btn pri" id="unsv">تغيير</button>' : ''}<button class="btn" data-a="mclose">إغلاق</button></div>`, { title: 'تغيير اسم المستخدم' });
  const b = $('#unsv', m); if (b) b.onclick = async () => { if (await act(() => api('/api/profile/username', { method: 'POST', body: { username: $('#un', m).value, password: $('#unp', m).value } }), 'تم تغيير اسم المستخدم')) { m.close(); location.reload(); } };
}
function pwBox() {
  const m = modal(`<label for="po">كلمة السر الحالية</label><input id="po" type="password" autocomplete="current-password" dir="ltr"><label for="pn">الجديدة (6 أحرف على الأقل)</label><input id="pn" type="password" autocomplete="new-password" dir="ltr">
   <div class="row mt-4"><button class="btn pri" id="psv">تغيير</button><button class="btn" data-a="mclose">إلغاء</button></div>`, { title: 'تغيير كلمة السر' });
  $('#psv', m).onclick = async () => { if (await act(() => api('/api/change-password', { method: 'POST', body: { old: $('#po', m).value, new: $('#pn', m).value } }), 'تم تغيير كلمة السر')) m.close(); };
}
async function go(id, focus) {
  if (EX) return; CUR = id; timers.forEach(clearInterval); timers = [];
  setActive(id); document.title = TITLES[id] + ' — Transparent TA';
  html(SKEL);
  try { await VIEW[id](); a11y(V()); } catch (e) { toast(e.message, true); }
  if (focus) V().focus({ preventScroll: true });
}

/* ── المعمل / التحضير (يعمل في الوضعين المحلي والسحابي) ── */
VIEW.lab = async () => {
  html(`<div id="bnr"></div><div class="page-head"><h1>مرحباً ${esc(ME.name)}</h1><span class="muted">${esc(ME.batch || '')}</span></div>
   <div class="dual"><div class="card center"><h2 id="atitle">لا توجد محاضرة الآن</h2><div id="aring" class="ringbox"></div>
   <div class="hide mt-3" id="codewrap"><label for="acode">رمز التحضير (4 أرقام من شاشة المعيد)</label><input id="acode" class="codein" inputmode="numeric" pattern="[0-9]*" maxlength="4" autocomplete="one-time-code" dir="ltr"></div>
   <button class="btn pri minw-btn mt-2" id="abtn" data-a="attend" disabled>تسجيل الحضور</button><p class="muted mt-2" id="amsg" role="status"></p></div>
   <div class="card center hide" id="qcard"><h2 id="qtitle"></h2><p class="muted" id="qmeta"></p><button class="btn amber minw-btn mt-2" id="qbtn" data-a="qstart">بدء الكويز</button></div></div>`);
  ring($('#aring'), 0, 0, '—');
  banner();
  poll(); timers.push(setInterval(() => { if (!document.hidden) poll(); }, 4000 + Math.floor(Math.random() * 800))); timers.push(setInterval(render, 1000));
};
ACT.attend = async () => {
  const code = ($('#acode') || {}).value || '';
  if (await act(() => api('/api/student/attendance/' + ST.attendance.session_id, { method: 'POST', body: { code, fp: FP() } }), 'تم تسجيل حضورك')) { if ($('#acode')) $('#acode').value = ''; poll(); }
};
document.addEventListener('input', e => { if (e.target.id === 'acode') { e.target.value = e.target.value.replace(/\D/g, '').slice(0, 4); render(); } });
async function poll() { if (EX || CUR !== 'lab') return; try { ST = await api('/api/student/state'); stAt = Date.now(); render(); } catch (e) {} }
function render() {
  if (!ST || EX || CUR !== 'lab' || !$('#aring')) return; const el = (Date.now() - stAt) / 1000, a = ST.attendance;
  const live = a ? Math.max(0, a.remaining - el) : 0;
  setStatus('att', a ? (live > 0 ? 'مفتوح ' + fmt(live) : 'مغلق') : 'مغلق', a && live > 0 ? 'live' : '');
  setStatus('quiz', ST.quiz ? 'متاح' : 'لا يوجد', ST.quiz ? 'live' : '');
  if (a) {
    $('#atitle').textContent = a.title;
    ring($('#aring'), live, a.total, a.done ? a.status : live > 0 ? 'وقت التحضير' : 'مغلقة');
    const needCode = a.req_code && !a.done; $('#codewrap').classList.toggle('hide', !needCode);
    $('#abtn').disabled = a.done || live <= 0 || (needCode && ($('#acode').value || '').length !== 4); $('#abtn').textContent = a.done ? `تم تسجيل حضورك ✓ (${a.status})` : 'تسجيل الحضور';
    $('#amsg').textContent = a.done ? '' : live > 0 ? 'اضغط الزر قبل انتهاء الوقت' : 'البوابة مغلقة. تواصل مع المعيد إن كان لديك عذر.';
  }
  const q = ST.quiz; $('#qcard').classList.toggle('hide', !q);
  if (q) {
    const j = Math.max(0, q.join_remaining - el); $('#qtitle').textContent = q.title;
    $('#qmeta').textContent = q.submitted ? (q.score != null ? `تم التسليم — درجتك ${q.score} من ${q.total}` : 'تم التسليم — ستظهر النتيجة لاحقاً') :
      q.needs_attendance ? 'سجّل حضورك أولاً لتتمكن من دخول الكويز' : q.in_progress ? 'لديك محاولة قيد التنفيذ' :
      j > 0 ? `المدة ${q.minutes} دقيقة${q.time_mode === 'per_question' ? ' • وقت متساوٍ لكل سؤال بدون رجوع' : ''} • متبقي للدخول ${fmt(j)}` : 'انتهت مهلة الدخول';
    $('#qbtn').classList.toggle('hide', q.submitted); $('#qbtn').disabled = q.needs_attendance || (!q.in_progress && j <= 0);
    $('#qbtn').textContent = q.in_progress ? 'متابعة الكويز' : 'بدء الكويز';
  }
}

/* ── الكويز ── */
ACT.qstart = async () => {
  if (!(await ask('سيبدأ العدّاد فور الدخول ولا يمكن إيقافه. هل أنت جاهز؟', { ok: 'نعم، ابدأ' }))) return;
  const r = await act(() => api(`/api/student/quiz/${ST.quiz.id}/start`, { method: 'POST', body: { tab_id: TAB, fp: FP() } })); if (!r) return poll();
  EX = { id: ST.quiz.id, qs: r.questions, ans: r.saved || {}, i: 0, t0: Date.now() - (r.elapsed || 0) * 1000, end: Date.now() + r.remaining * 1000, total: r.remaining, warns: r.violations, o: r.opts, qend: 0, done: false };
  $('#main > .container > #view').classList.add('hide'); $('.nav').classList.add('hide'); $('#exam').classList.remove('hide'); $('.main').classList.add('exam-mode');
  $('#etitle').textContent = ST.quiz.title; $('#ebar').max = EX.total * 1000;
  if (EX.o.time_mode === 'per_question') EX.i = Math.min(EX.qs.length - 1, Math.floor((r.elapsed || 0) / EX.o.per_q));
  showQ(); EX.hb = setInterval(heartbeat, 10000);
  try { document.documentElement.requestFullscreen?.(); } catch (e) {}
};
/* كل إجابة تُحفظ فوراً على الخادم (المرجع عند التسليم هو المحفوظ هناك) */
function saveAns(id, k, prev) {
  const pos = EX.i;
  api(`/api/student/quiz/${EX.id}/answer`, { method: 'POST', body: { tab_id: TAB, fp: FP(), id, k, pos, t: Date.now() - EX.t0 } }).then(r => {
    if (r && r.late) { toast('انتهى وقت هذا السؤال؛ لم تُحفظ الإجابة', true); if (prev === undefined) delete EX.ans[id]; else EX.ans[id] = prev; }
    if (r && r.kept && prev !== undefined) EX.ans[id] = prev;
  }).catch(e => { $('#ewarn').textContent = '⚠ ' + e.message; });
}
function heartbeat() {
  if (!EX || EX.done) return;
  api(`/api/student/quiz/${EX.id}/ping`, { method: 'POST', body: { tab_id: TAB, fp: FP() } }).catch(e => { $('#ewarn').textContent = '⚠ ' + e.message; });
}
function showQ() {
  const q = EX.qs[EX.i], last = EX.i === EX.qs.length - 1, pq = EX.o.time_mode === 'per_question';
  if (pq) EX.qend = Math.min(EX.end, EX.t0 + (EX.i + 1) * EX.o.per_q * 1000);
  $('#ecount').textContent = `السؤال ${EX.i + 1} من ${EX.qs.length} • أُجيب ${Object.keys(EX.ans).length}` + (pq ? ` • ${EX.o.per_q} ثانية لكل سؤال` : '');
  $('#eq').textContent = q.q;
  $('#eopts').innerHTML = q.options.map(o => `<button type="button" class="opt" role="radio" aria-checked="${EX.ans[q.id] === o.k}" data-k="${o.k}">${esc(o.t)}</button>`).join('');
  $$('.opt', $('#eopts')).forEach(b => b.onclick = () => { const k = +b.dataset.k, prev = EX.ans[q.id]; EX.ans[q.id] = k; $$('.opt', $('#eopts')).forEach(x => x.setAttribute('aria-checked', x === b)); saveAns(q.id, k, prev); $('#ecount').textContent = $('#ecount').textContent.replace(/أُجيب \d+/, 'أُجيب ' + Object.keys(EX.ans).length); });
  $('#eprev').classList.toggle('hide', !EX.o.allow_back); $('#eprev').disabled = EX.i === 0;
  $('#enext').classList.toggle('hide', last); $('#esubmit').classList.toggle('hide', !last);
  $('#eq').focus({ preventScroll: true });
}
$('#eprev').onclick = () => { EX.i--; showQ(); };
$('#enext').onclick = () => { EX.i++; showQ(); };
$('#esubmit').onclick = async () => { if (await ask('تسليم الإجابات الآن؟', { ok: 'تسليم' })) submitExam(false); };
let _announced = 0;
setInterval(() => {
  if (!EX || EX.done) return; const r = (EX.end - Date.now()) / 1000;
  const shown = EX.o.time_mode === 'per_question' ? Math.max(0, (EX.qend - Date.now()) / 1000) : r;
  const t = fmt(shown); if ($('#etimer').textContent !== t) $('#etimer').textContent = t;
  $('#ebar').value = Math.max(0, r) * 1000;
  if (r <= 60 && !_announced) { _announced = 1; toast('تبقّت دقيقة واحدة'); }
  if (r <= 0) return submitExam(true);
  if (EX.o.time_mode === 'per_question' && Date.now() >= EX.qend) { if (EX.i < EX.qs.length - 1) { EX.i++; showQ(); } else submitExam(true); }
}, 300);

function report(type) {
  if (!EX || EX.done) return;
  api(`/api/student/quiz/${EX.id}/event`, { method: 'POST', body: { tab_id: TAB, type } }).then(r => {
    if (!r || !['hidden', 'blur', 'fullscreen_exit'].includes(type)) return; EX.warns = r.violations;
    $('#ewarn').textContent = `⚠ مخالفة ${r.violations}/${EX.o.max_violations}: مغادرة صفحة الكويز مسجّلة. عند بلوغ الحد يُسلَّم الكويز تلقائياً.`;
    if (r.closed || r.violations >= EX.o.max_violations) submitExam(true);
  }).catch(() => {});
}
document.addEventListener('visibilitychange', () => document.hidden && report('hidden'));
window.addEventListener('blur', () => setTimeout(() => EX && !EX.done && !document.hasFocus() && !document.hidden && report('blur'), 400));
document.addEventListener('fullscreenchange', () => EX && !EX.done && !document.fullscreenElement && report('fullscreen_exit'));
document.addEventListener('keydown', e => {
  if (!EX || EX.done) return;
  const k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey;
  if (k === 'f12' || k === 'printscreen' || (c && ['c', 'v', 'x', 'u', 's', 'p', 'a'].includes(k)) || (c && e.shiftKey && ['i', 'j', 'c'].includes(k))) { e.preventDefault(); report('blocked_key'); }
});
document.addEventListener('contextmenu', e => { if (EX) { e.preventDefault(); report('contextmenu'); } });
['copy', 'paste', 'cut'].forEach(ev => document.addEventListener(ev, e => { if (EX && !EX.done) { e.preventDefault(); report(ev); } }));
window.addEventListener('beforeunload', e => { if (EX && !EX.done) { e.preventDefault(); e.returnValue = ''; } });

async function submitExam(auto) {
  if (EX.done) return; EX.done = true; clearInterval(EX.hb);
  let body;
  try {
    const r = await api(`/api/student/quiz/${EX.id}/submit`, { method: 'POST', body: { tab_id: TAB, fp: FP(), answers: EX.ans, auto } });
    body = r.score != null ? `<div class="ringbox"><div class="rc"><b>${r.score}/${r.total}</b><span>${r.passed ? 'ناجح' : 'راسب'} • ${r.percent}%</span></div></div>` : '<p>تم استلام إجاباتك. ستظهر النتيجة لاحقاً حسب إعداد المعيد.</p>';
    body = `<h2>تم تسليم الكويز ${auto ? '(تلقائياً)' : ''}</h2>` + body;
  } catch (e) { body = `<h2>تعذّر التسليم</h2><p class="muted">${esc(e.message)}</p>`; }
  $('#exam').innerHTML = `<div class="card center" role="alert">${body}<button class="btn pri mt-3" data-a="reload">العودة</button></div>`;
  if (document.fullscreenElement) document.exitFullscreen?.();
}
ACT.reload = () => location.reload();

/* ── المواد ── */
const ytId = u => (u.match(/(?:v=|youtu\.be\/|embed\/|shorts\/)([\w-]{11})/) || [])[1];
VIEW.mat = async () => {
  const subs = await api('/api/subjects');
  html(`<div class="page-head"><h1>المواد التعليمية</h1></div><div class="card"><label for="sf">المادة</label><select id="sf">${opts(subs.map(s => [s.id, `${s.name}${s.code ? ' (' + s.code + ')' : ''} — د. ${s.owner}`]), '', 'كل المواد')}</select></div><div class="mt-4" id="mgrid" aria-live="polite"></div>`);
  const card = m => {
    const k = m.kind === 'youtube' ? ['b', 'play', 'فيديو'] : m.kind === 'link' ? ['g', 'link', 'رابط'] : ['v', 'file', 'ملف'];
    const acts = m.kind === 'youtube' ? `<button class="btn sm pri" data-a="playin" data-id="${m.id}" data-v="${esc(ytId(m.url) || '')}">${ic('play')} تشغيل هنا</button><a class="btn sm" href="${esc(m.url)}" target="_blank" rel="noopener">يوتيوب</a>` :
      m.kind === 'link' ? `<button class="btn sm pri" data-a="olink" data-u="${esc(m.url)}" data-t="${esc(m.filename || m.title)}">${ic('link')} فتح هنا</button><a class="btn sm" href="${esc(m.url)}" target="_blank" rel="noopener noreferrer">خارجياً</a>` :
      m.can_download ? `<button class="btn sm pri" data-a="dl" data-id="${m.id}" data-t="${esc(m.title)}">${ic('dl')} تنزيل</button>` : '<span class="badge">التنزيل غير مسموح — اطلب الصلاحية من المعيد</span>';
    return `<article class="mcard"><span class="gi gi-${k[0]}">${ic(k[1])}</span><div class="mc-b"><h3 class="mc-t">${esc(m.title)}</h3>
      <div class="mc-meta"><span class="badge">${k[2]}</span><span class="muted">${esc(m.date)}</span></div></div>
      <div class="mc-act">${acts}<button class="btn sm" data-a="cm" data-id="${m.id}" aria-expanded="false">${ic('chat')} التعليقات (${m.comments})</button></div>
      <div id="pl${m.id}" class="mc-wide"></div><div id="cm${m.id}" class="mc-wide"></div></article>`;
  };
  const load = async () => {
    const d = await api('/api/materials?' + qs({ subject_id: $('#sf').value }));
    // تجميع حسب المادة مع حفظ ترتيب المعيد داخل كل مجموعة وترتيب ظهور المجموعات
    const groups = new Map(); d.forEach(m => { const g = m.subject || 'مواد عامة'; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(m); });
    $('#mgrid').innerHTML = [...groups].map(([g, list]) => `<section class="mgroup"><h2 class="mg-h">${esc(g)} <span class="badge">${list.length}</span></h2><div class="mlist">${list.map(card).join('')}</div></section>`).join('') || '<p class="muted">لا توجد مواد بعد</p>';
  };
  $('#sf').onchange = load; await load();
};
ACT.playin = d => { $('#pl' + d.id).innerHTML = d.v ? `<iframe class="yt" title="مشغّل الفيديو" src="https://www.youtube.com/embed/${esc(d.v)}" allowfullscreen loading="lazy"></iframe>` : '<p class="muted">رابط غير صالح</p>'; };
ACT.dl = d => download('/api/files/' + d.id, d.t);
ACT.cm = async (d, btn) => {
  const box = $('#cm' + d.id); if (box.innerHTML) { box.innerHTML = ''; btn.setAttribute('aria-expanded', 'false'); return; }
  const r = await act(() => api(`/api/materials/${d.id}/comments`)); if (!r) return; btn.setAttribute('aria-expanded', 'true');
  box.innerHTML = `<div class="mt-2">${r.map(c => `<div class="ev"><b>${esc(c.user)}</b> <span class="muted">${esc(c.date)}</span>${c.can_delete ? ` <button class="btn sm danger" data-a="rmc" data-c="${c.id}" data-id="${d.id}">حذف</button>` : ''}<br>${esc(c.text)}</div>`).join('')}
   <div class="row"><input id="ct${d.id}" class="grow" placeholder="اكتب ملاحظتك أو استفسارك…" maxlength="1000" aria-label="تعليق جديد"><button class="btn sm pri" data-a="sendc" data-id="${d.id}">إرسال</button></div></div>`;
};
ACT.sendc = async d => { const t = $('#ct' + d.id).value; if (t.trim() && await act(() => api(`/api/materials/${d.id}/comments`, { method: 'POST', body: { text: t } }))) { $('#cm' + d.id).innerHTML = ''; ACT.cm(d, $(`[data-a="cm"][data-id="${d.id}"]`)); } };
ACT.rmc = async d => { await act(() => api('/api/comments/' + d.c, { method: 'DELETE' })); $('#cm' + d.id).innerHTML = ''; ACT.cm(d, $(`[data-a="cm"][data-id="${d.id}"]`)); };

/* ── المجتمع ── */
VIEW.com = async () => {
  const d = await api('/api/links');
  html(`<div class="page-head"><h1>المجتمع</h1></div><div class="grid">${d.map(l => `<div class="card"><h2>${esc(l.title)} <span class="badge">${esc(l.platform)}</span></h2><p class="muted">${esc(l.subject)} ${esc(l.batch)}</p><div class="row"><button class="btn pri" data-a="olink" data-u="${esc(l.url)}" data-t="${esc(l.title)}">فتح داخل المنصة</button><a class="btn" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">فتح خارجياً</a></div></div>`).join('') || '<p class="muted">لم تُضف روابط بعد</p>'}</div>`);
};

/* ── السجل ── */
VIEW.rec = async () => {
  const d = await api('/api/student/records');
  const att = d.filter(s => s.status === 'حاضر' || s.status === 'متأخر').length;
  html(`<div class="page-head"><h1>سجلّي</h1></div><div class="kpis"><div class="kpi"><b>${d.length ? Math.round(100 * att / d.length) : 0}%</b><span>نسبة حضورك</span></div><div class="kpi"><b>${att}/${d.length}</b><span>محاضرات حضرتها</span></div></div>
   <div class="card scroll">${tableHtml(['المحاضرة', 'التاريخ', 'الحضور', 'الكويز'], d.map(s => [s.title, s.date, s.status, s.quizzes.map(q => q.score != null ? `${q.title}: ${q.score}/${q.total} (${q.percent}%)` : `${q.title}: بانتظار النتيجة`).join(' | ') || '—']))}</div>`);
};

/* ── مؤسستي: درجاتي وحضوري وتعاميم فصلي (للطلاب المرتبطين بمؤسسة) ── */
VIEW.ins = async () => {
  const d = await api('/api/teach/my');
  const A = d.attendance, tot = A.present + A.absent + A.late + A.excused, ok = A.present + A.late;
  const PK = { notice: 'إعلان', lesson: 'درس', homework: 'واجب', link: 'رابط' };
  const gr = d.grades.reduce((a, g) => ({ s: a.s + g.score, m: a.m + g.max }), { s: 0, m: 0 });
  html(`<div class="page-head"><h1>مؤسستي</h1><span class="muted">${esc(d.units.map(x => x.name).join('، ') || 'لم تُضف إلى فصل بعد')}</span></div>
   <div class="kpis"><div class="kpi"><b>${tot ? Math.round(100 * ok / tot) : 0}%</b><span>نسبة حضورك</span></div><div class="kpi"><b>${A.absent}</b><span>أيام الغياب</span></div><div class="kpi"><b>${A.late}</b><span>تأخر</span></div><div class="kpi"><b>${gr.m ? Math.round(100 * gr.s / gr.m) + '%' : '—'}</b><span>معدل درجاتك</span></div></div>
   <div class="card mt-4"><h2>درجاتي</h2><div class="scroll">${tableHtml(['المادة/الاختبار', 'الفصل', 'التاريخ', 'الدرجة'], d.grades.map(g => [g.title, g.unit, g.date, `${g.score} / ${g.max}`]))}</div></div>
   <div class="card mt-4"><h2>تعاميم ودروس</h2><ul class="flags">${d.posts.map(p => `<li><b>${esc(p.title)}</b> <small>${PK[p.kind] || ''} · ${esc(p.unit)} · ${esc(p.at)}</small><br>${esc(p.body)}${p.url ? `<br><button class="btn sm" data-a="olink" data-u="${esc(p.url)}" data-t="${esc(p.title)}">فتح الرابط</button>` : ''}</li>`).join('') || '<li class="muted">لا إعلانات</li>'}</ul></div>`);
};

/* بانر المعيد: صورة بعرض كامل أعلى الرئيسية؛ لا يظهر شيء إن لم يرفع المعيد صورة */
async function banner() {
  const box = $('#bnr'); if (!box) return;
  try {
    const b = await api('/api/banner'); if (!b.has) return;
    const r = await fetch('/api/banner/image?v=' + b.v, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }); if (!r.ok) return;
    const url = URL.createObjectURL(await r.blob()), ok = /^(https?:\/\/|\/(?!\/))/.test(b.link || '');
    const img = `<img src="${url}" alt="${esc(b.alt || 'إعلان من المعيد')}" width="1600" height="500">`;
    if ($('#bnr') !== box) return;
    box.innerHTML = `<figure class="bnr">${ok ? `<a href="${esc(b.link)}" ${/^https?:/.test(b.link) ? 'target="_blank" rel="noopener noreferrer"' : ''}>${img}</a>` : img}</figure>`;
  } catch (e) { /* لا شيء يظهر عند الفشل */ }
}
