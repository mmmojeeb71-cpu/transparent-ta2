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
  items.push({ id: 'em', t: 'البريد الإلكتروني', i: 'user', sec: 1 });
  if (ME.multi_device) items.push({ id: 'dv', t: 'أجهزتي المتذكَّرة', i: 'lock', sec: 1 });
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
ACT.nav = d => { if (d.id === 'pw') return pwBox(); if (d.id === 'un') return unBox(); if (d.id === 'em') return emBox(); if (d.id === 'dv') return dvBox(); go(d.id, true); };
async function unBox() {
  let s; try { s = await api('/api/profile/username'); } catch (e) { return toast(e.message, true); }
  const can = s.left > 0 && !s.next_at;
  const m = modal(`<p>اسم المستخدم الحالي: <b dir="ltr">${esc(s.username)}</b></p><p class="muted">يمكن التغيير ${s.max} مرتين كحد أقصى، وبين التغييرين ${s.gap_days} يوماً. المتبقي: <b>${s.left}</b>${s.next_at ? ' • التغيير القادم بعد ' + esc(s.next_at) : ''}</p>${can ? `<label for="un">اسم المستخدم الجديد</label><input id="un" dir="ltr" maxlength="32" autocomplete="off" autocapitalize="none"><label for="unp">كلمة السر للتأكيد</label><input id="unp" type="password" dir="ltr" autocomplete="current-password">` : ''}
   <div class="row mt-4">${can ? '<button class="btn pri" id="unsv">تغيير</button>' : ''}<button class="btn" data-a="mclose">إغلاق</button></div>`, { title: 'تغيير اسم المستخدم' });
  const b = $('#unsv', m); if (b) b.onclick = async () => { if (await act(() => api('/api/profile/username', { method: 'POST', body: { username: $('#un', m).value, password: $('#unp', m).value } }), 'تم تغيير اسم المستخدم')) { m.close(); location.reload(); } };
}
const EM_ST = { none: 'غير مضاف', pending: 'بانتظار التحقق', verified: 'موثّق', needs_update: 'يحتاج إلى توثيق' };
async function emBox() {
  let s; try { s = await api('/api/student/email'); } catch (e) { return toast(e.message, true); }
  const m = modal(`<p>الحالة: <b>${EM_ST[s.status] || ''}</b>${s.email ? ` — <span dir="ltr">${esc(s.email)}</span>` : ''}${s.pending ? ` <span class="muted">(قيد التحقق: <span dir="ltr">${esc(s.pending)}</span>)</span>` : ''}</p>
   <p class="muted">لا يُعتمد البريد إلا بعد إثبات ملكيته. بعد التوثيق تدخل به أو بحساب Google المطابق وتستعيد كلمة سرك عبره.</p>
   <label for="emi">البريد الإلكتروني</label><input id="emi" type="email" dir="ltr" autocomplete="email" autocapitalize="off">
   <div class="row mt-3"><button class="btn pri" id="ems">إرسال ${s.mode === 'link' ? 'رابط التحقق' : s.mode === 'both' ? 'الرمز والرابط' : 'رمز التحقق'}</button></div>
   <div id="emv" class="mt-4 ${s.pending ? '' : 'hide'}"><label for="emc">رمز التحقق (4 أرقام)</label><input id="emc" inputmode="numeric" maxlength="4" pattern="[0-9]*" dir="ltr" autocomplete="one-time-code"><div class="row mt-3"><button class="btn pri" id="emok">تأكيد</button></div>${s.mode === 'link' ? '<p class="muted">افتح الرابط المرسل إلى بريدك لإتمام التوثيق.</p>' : ''}</div>
   <div class="row mt-4"><button class="btn" data-a="mclose">إغلاق</button></div>`, { title: 'بريدي الإلكتروني' });
  $('#ems', m).onclick = async () => { const r = await act(() => api('/api/student/email', { method: 'POST', body: { email: $('#emi', m).value } }), 'إن كان البريد صالحاً فقد أُرسلت إليه رسالة التحقق'); if (r) { $('#emv', m).classList.remove('hide'); $('#emc', m).focus(); } };
  $('#emok', m).onclick = async () => { if (await act(() => api('/api/student/email/verify', { method: 'POST', body: { code: $('#emc', m).value } }), 'تم توثيق بريدك')) { m.close(); emBox(); } };
}
async function dvBox() {
  let s; try { s = await api('/api/account/devices'); } catch (e) { return toast(e.message, true); }
  const m = modal(`<p class="muted">الأجهزة التي حُفظ حسابك عليها للدخول بنقرة واحدة. ألغِ أي جهاز لا تعرفه.</p>
   ${s.items.map(x => `<div class="ev row between"><span><b>${esc(x.label)}</b>${x.current ? ' <span class="badge">هذا الجهاز</span>' : ''}<br><small class="muted">أُضيف ${esc(x.created)}${x.last_used ? ' • آخر استعمال ' + esc(x.last_used) : ''}</small></span><button class="btn sm danger" data-id="${x.id}">إلغاء</button></div>`).join('') || '<p class="muted">لا أجهزة متذكَّرة.</p>'}
   <div class="row mt-4">${s.items.length ? '<button class="btn danger" id="dvall">إلغاء الكل</button>' : ''}<button class="btn" data-a="mclose">إغلاق</button></div>`, { title: 'أجهزتي المتذكَّرة' });
  m.querySelectorAll('button[data-id]').forEach(b => b.onclick = async () => { if (await act(() => api('/api/account/devices/' + b.dataset.id, { method: 'DELETE' }), 'أُلغي الجهاز')) { m.close(); dvBox(); } });
  const al = $('#dvall', m); if (al) al.onclick = async () => { if (await act(() => api('/api/account/devices', { method: 'DELETE' }), 'أُلغيت كل الأجهزة')) m.close(); };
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
const FAVS = new Set();
VIEW.mat = async () => {
  const subs = await api('/api/subjects');
  FAVS.clear(); try { (await api('/api/favorites/ids')).ids.forEach(i => FAVS.add(i)); } catch (e) { }
  let favOnly = false;
  html(`<div class="page-head"><h1>المواد التعليمية</h1><button type="button" class="btn sm" data-a="mfavview" aria-pressed="false">★ المفضلة فقط</button><div class="tplsw" role="group" aria-label="قالب العرض"><button type="button" class="btn sm" data-a="mtpl" data-t="cards" aria-pressed="true">بطاقات</button><button type="button" class="btn sm" data-a="mtpl" data-t="list" aria-pressed="false">قائمة</button></div></div><div class="card"><label for="sf">المادة</label><select id="sf">${opts(subs.map(s => [s.id, `${s.name}${s.code ? ' (' + s.code + ')' : ''} — د. ${s.owner}`]), '', 'كل المواد')}</select></div><div class="mt-4" id="mgrid" aria-live="polite"></div>`);
  const kb = n => !n ? '' : n < 1024 ? n + ' ب' : n < 1048576 ? (n / 1024).toFixed(0) + ' ك.ب' : (n / 1048576).toFixed(1) + ' م.ب';
  const likeBtn = m => m.likes_on ? `<button class="btn sm like${m.liked ? ' on' : ''}" data-a="mlike" data-id="${m.id}" aria-pressed="${m.liked}" aria-label="أعجبني">${m.liked ? '♥' : '♡'} <span>${m.likes}</span></button>` : '';
  const favBtn = m => `<button type="button" class="btn sm fav${FAVS.has(m.id) ? ' on' : ''}" data-a="mfav" data-id="${m.id}" aria-pressed="${FAVS.has(m.id)}" aria-label="المفضلة">${FAVS.has(m.id) ? '★' : '☆'} المفضلة</button>`;
  const fwdBtn = m => `<button type="button" class="btn sm" data-a="mfwd" data-id="${m.id}" aria-label="إعادة توجيه لزميل">↪ توجيه</button>`;
  const cmBtn = m => `<button class="btn sm" data-a="cm" data-id="${m.id}" aria-expanded="false">${ic('chat')} التعليقات (${m.comments})</button>`;
  const dlBtn = m => m.can_download ? `<button class="btn sm pri" data-a="dl" data-id="${m.id}" data-t="${esc(m.title)}">${ic('dl')} تنزيل</button>` : '<span class="badge">التنزيل غير مسموح — اطلب الصلاحية من المعيد</span>';
  const wide = m => `<div id="pl${m.id}" class="mc-wide"></div><div id="cm${m.id}" class="mc-wide"></div>`;
  const ytBtns = m => `<button class="btn sm pri" data-a="playin" data-id="${m.id}" data-v="${esc(ytId(m.url) || '')}">${ic('play')} تشغيل هنا</button><a class="btn sm" href="${esc(m.url)}" target="_blank" rel="noopener" data-m="${m.id}">يوتيوب</a>`;
  const lnBtns = m => `<button class="btn sm pri" data-a="olink" data-m="${m.id}" data-u="${esc(m.url)}" data-t="${esc(m.filename || m.title)}">${ic('link')} فتح هنا</button><a class="btn sm" href="${esc(m.url)}" target="_blank" rel="noopener noreferrer" data-m="${m.id}">خارجياً</a>`;
  const card = m => {
    const k = m.kind === 'youtube' ? ['b', 'play', 'فيديو'] : m.kind === 'link' ? ['g', 'link', 'رابط'] : ['v', 'file', 'ملف'];
    const acts = m.kind === 'youtube' ? ytBtns(m) : m.kind === 'link' ? lnBtns(m) : dlBtn(m);
    return `<article class="mcard"><span class="gi gi-${k[0]}">${ic(k[1])}</span><div class="mc-b"><h3 class="mc-t">${esc(m.title)}</h3>
      <div class="mc-meta"><span class="badge">${k[2]}</span><span class="muted">${esc(m.date)}</span></div></div>
      <div class="mc-act">${acts}${likeBtn(m)}${favBtn(m)}${fwdBtn(m)}${cmBtn(m)}</div>${wide(m)}</article>`;
  };
  const fileCard = m => `<article class="mcard mfile"><span class="ext-b" aria-label="نوع الملف ${esc(m.ext || 'ملف')}">${esc(m.ext || 'FILE')}</span><div class="mc-b"><h3 class="mc-t">${esc(m.title)}</h3>
      <div class="mc-meta"><span class="muted" dir="ltr">${esc(m.filename)}</span>${m.size ? `<span class="muted">${kb(m.size)}</span>` : ''}<span class="muted">${esc(m.date)}</span></div></div>
      <div class="mc-act">${dlBtn(m)}${likeBtn(m)}${favBtn(m)}${fwdBtn(m)}${cmBtn(m)}</div>${wide(m)}</article>`;
  const vidCard = m => `<article class="mcard mvid"><button type="button" class="vthumb" data-a="playin" data-id="${m.id}" data-v="${esc(ytId(m.url) || '')}" aria-label="تشغيل ${esc(m.title)}">
      ${m.yt ? `<img src="https://i.ytimg.com/vi/${esc(m.yt)}/hqdefault.jpg" alt="" loading="lazy" decoding="async" width="480" height="360">` : '<span class="vph" aria-hidden="true"></span>'}<span class="vplay" aria-hidden="true">▶</span></button>
      <div class="mc-b"><h3 class="mc-t">${esc(m.title)}</h3><div class="mc-meta"><span class="muted">${esc(m.subject || '')}</span><span class="muted">${esc(m.date)}</span></div></div>
      <div class="mc-act">${ytBtns(m)}${likeBtn(m)}${favBtn(m)}${fwdBtn(m)}${cmBtn(m)}</div>${wide(m)}</article>`;
  const lnkCard = m => `<article class="mcard"><span class="gi gi-g">${ic('link')}</span><div class="mc-b"><h3 class="mc-t">${esc(m.title)}</h3>
      <div class="mc-meta"><span class="badge" dir="ltr">${esc(m.domain || 'رابط')}</span><span class="muted">${esc(m.date)}</span></div><p class="muted mc-warn">سيُفتح موقع خارجي لا تديره المنصة؛ لا تُدخل كلمات سرّ أو بيانات حساسة فيه.</p></div>
      <div class="mc-act">${lnBtns(m)}${likeBtn(m)}${favBtn(m)}${fwdBtn(m)}${cmBtn(m)}</div>${wide(m)}</article>`;
  const TABS = [['all', 'الجميع', null, card], ['file', 'الملفات', 'file', fileCard], ['youtube', 'الفيديوهات', 'youtube', vidCard], ['link', 'الروابط', 'link', lnkCard]];
  const EMPTY = { all: 'لا توجد مواد في هذه المادة', file: 'لا ملفات في هذه المادة', youtube: 'لا فيديوهات في هذه المادة', link: 'لا روابط في هذه المادة' };
  const tabState = {};
  let DATA = [];
  const paint = () => {
    const groups = new Map(); DATA.filter(m => !favOnly || FAVS.has(m.id)).forEach(m => { const g = m.subject || 'مواد عامة'; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(m); });
    $('#mgrid').innerHTML = [...groups].map(([g, list], gi) => {
      const cur = tabState[g] || 'all';
      const tabs = TABS.map(t => { const n = t[2] ? list.filter(m => m.kind === t[2]).length : list.length; return `<button type="button" role="tab" class="mtab" id="mt${gi}${t[0]}" aria-selected="${cur === t[0]}" tabindex="${cur === t[0] ? 0 : -1}" data-a="mtab" data-g="${esc(g)}" data-t="${t[0]}">${t[1]} <i>${n}</i></button>`; }).join('');
      const def = TABS.find(t => t[0] === cur), items = def[2] ? list.filter(m => m.kind === def[2]) : list;
      return `<section class="mgroup"><h2 class="mg-h">${esc(g)}</h2><div class="mtabs" role="tablist" aria-label="أقسام ${esc(g)}">${tabs}</div>
        <div class="mlist${def[2] === 'youtube' ? ' mvgrid' : ''}" role="tabpanel">${items.map(def[3]).join('') || `<p class="muted">${EMPTY[cur]}</p>`}</div></section>`;
    }).join('') || '<p class="muted">لا توجد مواد بعد</p>';
  };
  ACT.mfavview = (d, b) => { favOnly = !favOnly; b.setAttribute('aria-pressed', String(favOnly)); b.classList.toggle('pri', favOnly); paint(); };
  ACT.mfav = async (d, b) => {
    const id = +d.id, on = !FAVS.has(id);
    const r = await act(() => api('/api/favorites/' + id, { method: on ? 'POST' : 'DELETE' })); if (!r) return;
    if (on) FAVS.add(id); else FAVS.delete(id);
    if (favOnly) return paint();
    b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); b.innerHTML = (on ? '★' : '☆') + ' المفضلة'; toast(on ? 'أُضيفت إلى المفضلة' : 'أُزيلت من المفضلة');
  };
  ACT.mfwd = async d => {
    const r = await act(() => api('/api/favorites/targets')); if (!r) return;
    if (!r.enabled) return toast('إعادة التوجيه غير مفعّلة من معيدك', true);
    const m = DATA.find(x => x.id === +d.id);
    if (!r.rows.length) return toast(r.why || 'لا يوجد زميل من نفس جنسك في قائمة أصدقائك. أضف أصدقاء أولاً', true);
    const w = modal(`<p class="muted">اختر زميلاً من نفس جنسك ليصله «${esc(m ? m.title : '')}» في المحادثة الخاصة.</p>
      <ul class="fw-l" style="list-style:none;padding:0;margin:0">${r.rows.map(c => `<li><button type="button" class="btn" data-u="${c.id}" style="display:block;width:100%;text-align:start;margin-top:6px">${esc(c.name)} <span class="muted" dir="ltr">@${esc(c.username)}</span></button></li>`).join('')}</ul>
      <label class="fld mt-3"><span>ملاحظة (اختياري)</span><input id="fwn" maxlength="300"></label>`, { title: 'إعادة توجيه لزميل' });
    w.querySelectorAll('[data-u]').forEach(b => { b.onclick = async () => {
      const x = await act(() => api(`/api/favorites/${d.id}/forward`, { method: 'POST', body: { to: +b.dataset.u, note: w.querySelector('#fwn').value } }), 'تم الإرسال إلى زميلك'); if (x) w.close(); }; });
  };
  ACT.mtab = d => { tabState[d.g] = d.t; paint(); const b = document.querySelector(`.mtab[data-t="${d.t}"][aria-selected="true"]`); if (b) b.focus(); };
  const load = async () => { DATA = await api('/api/materials?' + qs({ subject_id: $('#sf').value })); paint(); };
  const setTpl = t => { $('#mgrid').dataset.tpl = t; document.querySelectorAll('[data-a="mtpl"]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.t === t))); };
  ACT.mtpl = d => { setTpl(d.t); api('/api/account/prefs', { method: 'PUT', body: { mat_tpl: d.t } }).catch(() => toast('تعذّر حفظ التفضيل', true)); };
  api('/api/account/prefs').then(r => setTpl(r.mat_tpl)).catch(() => setTpl('cards'));
  const grid = $('#mgrid');
  grid.addEventListener('click', e => { const a = e.target.closest('a[data-m]'); if (a) api(`/api/materials/${a.dataset.m}/event`, { method: 'POST', body: { ev: a.textContent.includes('يوتيوب') ? 'video_open' : 'link_click' } }).catch(() => {}); });
  grid.addEventListener('keydown', e => { const t = e.target.closest('.mtab'); if (!t || !/Arrow(Left|Right)/.test(e.key)) return; const all = [...t.parentNode.children]; const n = all[(all.indexOf(t) + (e.key === 'ArrowLeft' ? 1 : -1) + all.length) % all.length]; n.click(); });
  $('#sf').onchange = load; await load();
};
ACT.mlike = async (d, btn) => { const r = await act(() => api(`/api/materials/${d.id}/like`, { method: 'POST' })); if (!r) return; btn.classList.toggle('on', r.liked); btn.setAttribute('aria-pressed', String(r.liked)); btn.innerHTML = (r.liked ? '♥' : '♡') + ' <span>' + r.likes + '</span>'; };
const _olink = ACT.olink; ACT.olink = (d, b) => { if (d.m) api(`/api/materials/${d.m}/event`, { method: 'POST', body: { ev: 'link_click' } }).catch(() => {}); return _olink(d, b); };
ACT.playin = d => { api(`/api/materials/${d.id}/event`, { method: 'POST', body: { ev: 'video_open' } }).catch(() => {}); $('#pl' + d.id).innerHTML = d.v ? `<iframe class="yt" title="مشغّل الفيديو" src="https://www.youtube.com/embed/${esc(d.v)}" allowfullscreen loading="lazy"></iframe>` : '<p class="muted">رابط غير صالح</p>'; };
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

/* v10.9.0: عدة بنرات في شريط دوّار (مؤشرات/أسهم/إيقاف مؤقت/احترام تقليل الحركة) + فيديو ترويجي عند الطلب */
const authFetch = u => fetch(u, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } });
const linkOk = l => /^(https?:\/\/|\/(?!\/))/.test(l || '');
async function banner() {
  const box = $('#bnr'); if (!box) return;
  try {
    const d = await api('/api/banners');
    const items = d.items || [];
    if (items.length) {
      const imgs = await Promise.all(items.map(async b => { try { const r = await authFetch(`/api/banners/${b.id}/image?v=${b.v}`); return r.ok ? URL.createObjectURL(await r.blob()) : ''; } catch (e) { return ''; } }));
      const ok = items.map((b, i) => ({ b, u: imgs[i] })).filter(x => x.u);
      if (ok.length && $('#bnr') === box) buildCarousel(box, ok, d);
    }
  } catch (e) { /* لا شيء يظهر عند الفشل */ }
  promoBox(box);
}
function buildCarousel(box, list, d) {
  const n = list.length, reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const sec = document.createElement('section'); sec.className = 'bcar'; sec.dataset.anim = reduce ? 'none' : (d.anim || 'fade');
  sec.setAttribute('aria-roledescription', 'carousel'); sec.setAttribute('aria-label', 'إعلانات المعيد');
  const slides = list.map(({ b, u }, i) => {
    const f = document.createElement('figure'); f.className = 'bslide'; f.setAttribute('role', 'group'); f.setAttribute('aria-roledescription', 'slide'); f.setAttribute('aria-label', `${i + 1} من ${n}`);
    const img = document.createElement('img'); img.src = u; img.alt = b.alt || b.title || 'إعلان من المعيد'; img.width = 1600; img.height = 500;
    let el = img;
    if (linkOk(b.link)) { const a = document.createElement('a'); a.href = b.link; if (/^https?:/.test(b.link)) { a.target = '_blank'; a.rel = 'noopener noreferrer'; } a.appendChild(img); el = a; }
    f.appendChild(el);
    if (b.title || b.descr) { const c = document.createElement('figcaption'); if (b.title) { const h = document.createElement('b'); h.textContent = b.title; c.appendChild(h); } if (b.descr) { const p = document.createElement('span'); p.textContent = b.descr; c.appendChild(p); } f.appendChild(c); }
    sec.appendChild(f); return f;
  });
  let cur = 0, timer = null, paused = false, hold = false;
  const dots = [];
  const show = i => { cur = (i + n) % n; slides.forEach((f, k) => { const on = k === cur; f.classList.toggle('on', on); f.setAttribute('aria-hidden', on ? 'false' : 'true'); f.querySelectorAll('a').forEach(a => a.tabIndex = on ? 0 : -1); }); dots.forEach((b, k) => b.setAttribute('aria-current', k === cur ? 'true' : 'false')); };
  const stop = () => { clearInterval(timer); timer = null; };
  const run = () => { stop(); if (d.auto && !reduce && n > 1 && !paused && !hold) timer = setInterval(() => show(cur + 1), Math.max(2, d.secs || 6) * 1000); };
  if (n > 1) {
    const bar = document.createElement('div'); bar.className = 'bctl';
    const mk = (t, lab, fn) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = t; b.setAttribute('aria-label', lab); b.addEventListener('click', fn); return b; };
    const prev = mk('›', 'البانر السابق', () => { show(cur - 1); run(); }), next = mk('‹', 'البانر التالي', () => { show(cur + 1); run(); });
    prev.className = 'bnav bprev'; next.className = 'bnav bnext';
    const dw = document.createElement('div'); dw.className = 'bdots'; dw.setAttribute('role', 'group'); dw.setAttribute('aria-label', 'اختيار البانر');
    for (let i = 0; i < n; i++) { const b = mk('', `الانتقال إلى البانر ${i + 1}`, () => { show(i); run(); }); dots.push(b); dw.appendChild(b); }
    const pp = mk('⏸', 'إيقاف التبديل التلقائي مؤقتاً', () => { paused = !paused; pp.textContent = paused ? '▶' : '⏸'; pp.setAttribute('aria-label', paused ? 'تشغيل التبديل التلقائي' : 'إيقاف التبديل التلقائي مؤقتاً'); run(); });
    pp.className = 'bpp'; if (!d.auto || reduce) pp.hidden = true;
    bar.append(dw, pp); sec.append(prev, next, bar);
    sec.addEventListener('mouseenter', () => { hold = true; stop(); }); sec.addEventListener('mouseleave', () => { hold = false; run(); });
    sec.addEventListener('focusin', () => { hold = true; stop(); }); sec.addEventListener('focusout', () => { hold = false; run(); });
    sec.addEventListener('keydown', e => { if (e.key === 'ArrowLeft') { show(cur + 1); run(); } else if (e.key === 'ArrowRight') { show(cur - 1); run(); } });
    document.addEventListener('visibilitychange', () => { document.hidden ? stop() : run(); });
  }
  box.prepend(sec); show(0); run();
}
async function promoBox(box) {
  try {
    const d = await api('/api/promo'); if (!d.enabled || !d.item) return; const it = d.item;
    const w = document.createElement('section'); w.className = 'promo'; w.setAttribute('aria-label', 'فيديو تعريفي من المعيد');
    const poster = document.createElement('button'); poster.type = 'button'; poster.className = 'ppost'; poster.setAttribute('aria-label', 'تشغيل الفيديو: ' + (it.title || 'فيديو تعريفي'));
    if (it.has_cover) { try { const r = await authFetch('/api/promo/cover?v=' + it.v); if (r.ok) poster.style.backgroundImage = `url(${URL.createObjectURL(await r.blob())})`; } catch (e) { } }
    const pl = document.createElement('span'); pl.className = 'vplay'; pl.textContent = '▶'; poster.appendChild(pl);
    if (it.title) { const t = document.createElement('span'); t.className = 'ptitle'; t.textContent = it.title; poster.appendChild(t); }
    poster.addEventListener('click', async () => {
      poster.disabled = true; pl.textContent = '…';
      try {
        let el;
        if (it.kind === 'upload') { const r = await authFetch('/api/promo/file?v=' + it.v); if (!r.ok) throw 0; el = document.createElement('video'); el.controls = true; el.playsInline = true; el.preload = 'metadata'; el.src = URL.createObjectURL(await r.blob()); }
        else { el = document.createElement('iframe'); el.src = it.kind === 'youtube' ? `https://www.youtube-nocookie.com/embed/${encodeURIComponent(it.ref)}?autoplay=1&rel=0` : `https://player.vimeo.com/video/${encodeURIComponent(it.ref)}?autoplay=1`; el.allow = 'autoplay; fullscreen; picture-in-picture'; el.allowFullscreen = true; el.referrerPolicy = 'strict-origin-when-cross-origin'; el.title = it.title || 'فيديو تعريفي'; }
        el.className = 'pvid'; poster.replaceWith(el); if (el.play) el.play().catch(() => { });
      } catch (e) { poster.disabled = false; pl.textContent = '▶'; toast('تعذّر تشغيل الفيديو', true); }
    });
    w.appendChild(poster); if ($('#bnr') === box) box.appendChild(w);
  } catch (e) { /* بلا فيديو */ }
}
/* بانر المعيد (النسخة القديمة، محفوظة): صورة بعرض كامل أعلى الرئيسية؛ لا يظهر شيء إن لم يرفع المعيد صورة */
async function banner_legacy() {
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

/* تسجيل الخروج: إن كان الجهاز متذكَّراً نسأل: الخروج فقط أم نسيان الجهاز أيضاً (بحسب اختيار الطالب) */
ACT.logout = async () => {
  let has = false;
  if (ME && ME.multi_device) { try { const r = await api('/api/account/devices'); has = r.items.some(x => x.current); } catch (e) { } }
  if (!has) return logout();
  const m = modal(`<p>هذا الجهاز محفوظ للدخول بنقرة واحدة. هل تريد نسيانه عند الخروج؟</p><div class="row mt-4"><button class="btn pri" id="lo1">خروج فقط</button><button class="btn danger" id="lo2">خروج ونسيان هذا الجهاز</button><button class="btn" data-a="mclose">إلغاء</button></div>`, { title: 'تسجيل الخروج' });
  $('#lo1', m).onclick = () => logout();
  $('#lo2', m).onclick = async () => { try { await fetch('/api/logout?forget=1', { method: 'POST', headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }); } catch (e) { } logout(true); };
};
