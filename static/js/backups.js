/* صفحة النسخ الاحتياطي لكل مستخدم/مؤسسة: إنشاء، استعادة (دمج أو استبدال)، جدولة تلقائية. الصلاحيات تُفرض على الخادم. */
let ME = null, B = null, TIMER = null;
const view = () => $('#view');
const SZ = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
const KD = { manual: 'يدوية', auto: 'تلقائية', safety: 'أمان قبل استعادة' };
const ST = { queued: 'في الانتظار', running: 'جارية…', ok: 'جاهزة', failed: 'فشلت' };

async function load() {
  B = await api('/api/backup/me');
  const busy = B.items.some(i => i.status === 'queued' || i.status === 'running' || i.restore_state === 'running');
  clearTimeout(TIMER); if (busy) TIMER = setTimeout(() => load().catch(() => {}), 4000);
  const rows = B.items.map(i => [`<b>#${i.id}</b> ${esc(KD[i.kind] || i.kind)}${i.scoped ? ' <small>(بنطاق وحدتك)</small>' : ''}${i.files ? ' <small>+ملفات</small>' : ''}<br><small>${esc(i.note)}</small>`,
    esc(i.at), esc(ST[i.status] || i.status) + (i.detail ? `<br><small>${esc(i.detail)}</small>` : ''), i.size ? SZ(i.size) : '',
    (i.restore_state ? `<small>آخر استعادة: ${esc(i.restore_state === 'running' ? 'جارية…' : i.restore_detail)} ${esc(i.restore_at)}</small><br>` : '') +
    (i.status === 'ok' && B.can_restore ? `<button class="btn sm" data-a="rs" data-id="${i.id}" data-sc="${i.scoped ? 1 : 0}">استعادة</button> ` : '') +
    (B.can_create && i.status !== 'running' && i.status !== 'queued' ? `<button class="btn sm danger" data-a="rm" data-id="${i.id}">حذف</button>` : '')]);
  const au = B.auto || { every: 'off' };
  view().innerHTML = `<div class="page-head"><h1>النسخ الاحتياطي والاستعادة</h1></div>
  <div class="card"><ul class="flags"><li>النطاق: <b>${B.whole ? 'كل بياناتك' : 'وحداتك وما تحتها فقط'}</b></li><li>الاحتفاظ بآخر <b>${B.policy.keep}</b> نسخ يدوية</li>
  <li>الإنشاء: <b>${B.can_create ? 'مسموح' : 'غير مسموح'}</b> · الاستعادة: <b>${B.can_restore ? 'مسموحة' : 'غير مسموحة'}</b></li></ul>
  <p class="muted">الصلاحيات يحددها المسؤول الأعلى منك. النسخ مشفّرة وتُحفظ في أكثر من مكان على الخادم. قبل كل استعادة تؤخذ نسخة أمان تلقائياً.</p>
  ${B.can_create ? `<h3 class="mt-3">نسخة جديدة</h3><label for="bn">ملاحظة (اختياري)</label><input id="bn" maxlength="200">
  ${B.whole && B.policy.files ? '<label class="check"><input type="checkbox" id="bf"> تضمين الملفات المرفوعة (المواد)</label>' : ''}
  <p class="mt-3"><button class="btn pri" data-a="mk">إنشاء نسخة الآن</button></p>` : ''}</div>
  ${B.can_auto ? `<div class="card mt-4"><h3>النسخ التلقائي</h3><label for="ae">التكرار</label><select id="ae">${opts([['off', 'متوقف'], ['daily', 'يومياً'], ['weekly', 'أسبوعياً']], au.every)}</select>
  ${B.policy.files ? `<label class="check"><input type="checkbox" id="af"${au.files ? ' checked' : ''}> تضمين الملفات</label>` : ''}<p class="mt-3"><button class="btn" data-a="au">حفظ</button></p></div>` : ''}
  <div class="card mt-4"><h2>النسخ المحفوظة</h2><div class="scroll">${tableHtml(['النسخة', 'التاريخ', 'الحالة', 'الحجم', ''], rows, true)}</div></div>`;
}
ACT.mk = async () => { const r = await act(() => api('/api/backup/create', { method: 'POST', body: { note: $('#bn').value, files: !!($('#bf') && $('#bf').checked) } }), 'بدأ إنشاء النسخة'); if (r) load(); };
ACT.au = async () => { const r = await act(() => api('/api/backup/auto', { method: 'POST', body: { every: $('#ae').value, files: !!($('#af') && $('#af').checked) } }), 'تم الحفظ'); if (r) load(); };
ACT.rm = async d => { if (!await ask('حذف هذه النسخة نهائياً؟', { ok: 'حذف', danger: true })) return; const r = await act(() => api('/api/backup/' + d.id, { method: 'DELETE' }), 'تم'); if (r) load(); };
ACT.rs = d => {
  const full = B.whole && d.sc !== '1';
  const m = modal(`<p class="muted">ستُسترجع بياناتك من هذه النسخة. لا تُستعاد حسابات رتبتها مساوية لرتبتك أو أعلى، ولا حسابك أنت. تؤخذ نسخة أمان قبل البدء، وإن فشل أي شيء لا يتغير شيء.</p>
  <label for="rm_">الوضع</label><select id="rm_"><option value="merge">دمج: يُرجع المحذوف والمعدَّل ويُبقي كل جديد (الأسلم)</option>${full ? '<option value="replace">استبدال كامل: يعيد الحالة كما كانت ويحذف ما أُضيف بعدها</option>' : ''}</select>
  <label for="rp">كلمة مرورك للتأكيد</label><input id="rp" type="password" autocomplete="current-password">
  <label for="rc">اكتب: استعادة</label><input id="rc" autocomplete="off">
  <p class="mt-3"><button class="btn pri" id="rsv">بدء الاستعادة</button></p>`, { title: 'استعادة النسخة #' + d.id });
  m.querySelector('#rsv').onclick = async () => { const r = await act(() => api(`/api/backup/${d.id}/restore`, { method: 'POST', body: { mode: $('#rm_').value, password: $('#rp').value, confirm: $('#rc').value } }), 'بدأت الاستعادة'); if (r) { m.close(); load(); } };
};
(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  if (ME.role === 'student' || ME.role === 'super') return (location.href = ME.home || '/');
  shell({ items: [{ id: 'bk', t: 'النسخ الاحتياطي', i: 'key' }, { id: 'back', t: 'رجوع', i: 'home', href: ME.home || '/admin' }], who: `<b>${esc(ME.name)}</b>`, status: false });
  setActive('bk'); view().innerHTML = SKEL;
  load().catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
})();
