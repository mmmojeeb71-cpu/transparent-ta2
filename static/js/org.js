/* بوابة المؤسسة: الهيكل، المستخدمون، تفويض الصلاحيات، سجل التدقيق. كل الصلاحيات تُفرض على الخادم؛ الإخفاء هنا للتيسير فقط. */
let ME = null, O = null, US = { role: '', q: '', unit: '' };
const view = () => $('#view');
const fld = (id, label, v = '', extra = '') => `<label for="${id}">${esc(label)}</label><input id="${id}" value="${esc(v)}" ${extra}>`;
const has = p => O.perms.includes(p);

function tabs() {
  const t = [['ov', 'نظرة عامة', 'home'], ['ch', 'الدردشة وغرف الاجتماع', 'chat']];
  if (has('units.manage') || O.whole || O.role === 'dept_head') t.push(['un', 'الهيكل', 'tree']);
  if (has('students.manage') || has('attendance.manage') || has('exams.manage') || has('content.manage')) t.push(['rs', 'طلاب فصلي', 'user']);
  if (has('attendance.manage')) t.push(['att', 'التحضير', 'cal']);
  if (has('exams.manage')) t.push(['ex', 'الاختبارات والدرجات', 'quiz']);
  if (has('content.manage')) t.push(['ct', 'المحتوى والتعاميم', 'folder']);
  if (O.institution.type === 'school' && (has('school.manage') || has('results.manage'))) t.push(['sc', 'شؤون المدرسة', 'folder']);
  if (O.institution.type === 'school' && O.role === 'guardian') t.push(['gd', 'أبنائي', 'user']);
  if (has('users.manage')) t.push(['us', 'المستخدمون', 'users']);
  if (has('reports.export') || ['owner', 'admin', 'dept_head'].includes(O.role)) t.push(['rp', 'الإحصائيات والتقارير', 'chart']);
  if (has('grants.delegate')) t.push(['gr', 'الصلاحيات', 'key']);
  if (has('admissions.manage')) t.push(['ad', 'طلبات القبول', 'inbox']);
  if (O.institution.type === 'quran' && has('quran.log')) t.push(['qr', 'متابعة الحفظ', 'book']);
  if (O.role === 'owner' || O.role === 'admin') t.push(['br', 'الهوية والموقع', 'image'], ['cf', 'الإعدادات والقوالب', 'gear'], ['au', 'سجل التدقيق', 'list']);
  if (has('backup.create') || has('backup.restore')) t.push(['bkp', 'النسخ الاحتياطي', 'db']);
  if (O.role === 'owner') t.push(['bl', 'الاشتراك', 'card']);
  t.push(['pw', 'كلمة السر', 'lock']);
  return t;
}
function go(id) {
  if (id === 'bl') return (location.href = '/billing');
  if (id === 'bkp') return (location.href = '/backups');
  CH.timers.forEach(clearInterval); CH.timers = [];
  setActive(id); view().innerHTML = SKEL;
  const f = { ov, un, us, gr, au, pw, ad, qr, cf, br, rp, ch, rs, att, ex, ct, sc, gd }[id];
  Promise.resolve(f()).then(() => { a11y(view()); view().focus({ preventScroll: true }); }).catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
}
ACT.nav = d => go(d.id);

async function ov() {
  const u = await api('/api/org/units'); const n = u.rows.length;
  const B = O.institution.brand || {};
  let st = null;
  if (has('reports.export') || ['owner', 'admin', 'dept_head'].includes(O.role)) { try { st = await api('/api/org/stats'); } catch (e) { st = null; } }
  const T = st && st.totals;
  const kc = ['v', 'b', 'g', 'p'], ki = ['tree', 'users', 'user', 'inbox'];
  const kp = (v, l, n) => `<div class="kpi kc-${kc[n]}"><span class="gi gi-${kc[n]}">${ic(ki[n])}</span><div class="kb"><b>${Number(v || 0).toLocaleString('en-US')}</b><span>${esc(l)}</span></div></div>`;
  const kpis = T ? `<section class="kpis kpis4" aria-label="أرقام المؤسسة">${kp(T.units, 'وحدات', 0)}${kp(T.students, 'طلاب', 1)}${kp(T.staff, 'كادر', 2)}${kp(T.invited, 'دعوات معلّقة', 3)}</section>` : '';
  const quick = tabs().filter(t => !['ov', 'pw'].includes(t[0])).slice(0, 8)
    .map(t => `<button class="card quick" data-a="nav" data-id="${t[0]}">${ic(t[2])}<b>${esc(t[1])}</b></button>`).join('');
  view().innerHTML = `${B.banner ? `<img class="inst-banner" src="${esc(B.banner)}" alt="">` : ''}<section class="banner" aria-label="المؤسسة"><div class="bn-tx inst-id">${B.logo ? `<img class="brand-logo" src="${esc(B.logo)}" alt="شعار المؤسسة">` : ''}<div><h1>${esc(O.institution.name)}</h1>${B.tagline ? `<p class="bn-st">${esc(B.tagline)}</p>` : ''}<div class="bn-meta"><span class="badge violet">${esc(O.role_label)}</span><span class="bn-st">${O.whole ? 'كل المؤسسة' : 'وحداتك وما تحتها'}</span></div></div></div><img class="bn-art" src="/static/img/art-org.svg" alt="" width="420" height="180" loading="lazy" decoding="async"></section>
  ${kpis}
  <h2 class="sec-h">اختصارات</h2><section class="grid quick-grid">${quick}</section>
  <div class="card"><ul class="flags"><li>دورك: <b>${esc(O.role_label)}</b></li><li>النطاق: <b>${O.whole ? 'كل المؤسسة' : 'وحداتك وما تحتها فقط'}</b></li><li>عدد الوحدات الظاهرة لك: <b>${n}</b></li><li>صلاحياتك: ${O.perms.map(p => esc(O.all_perms[p] || p)).join('، ') || 'لا شيء'}</li></ul>
  ${O.legacy_tools ? '<p class="mt-3"><a class="btn pri" href="/admin">أدوات الحضور والاختبارات والتقارير</a></p>' : ''}</div>`;
}

/* ───── الهوية والموقع ───── */
async function br() {
  const b = await api('/api/org/branding'); O.institution.brand = b; applyBrand(b);
  const img = (k, src, label) => `<div class="card mt-3"><h3>${label}</h3>${src ? `<img class="brand-prev" src="${esc(src)}" alt="${label}">` : '<p class="muted">لم يُرفع بعد</p>'}
    <div class="row mt-3"><label class="btn sm">رفع صورة<input type="file" id="f_${k}" accept="image/png,image/jpeg,image/webp" hidden data-ch="up" data-k="${k}"></label>${src ? `<button class="btn sm danger" data-a="brm" data-k="${k}">إزالة</button>` : ''}</div></div>`;
  view().innerHTML = `<div class="page-head"><h1>هوية المؤسسة وموقعها</h1></div>
  <div class="grid">${img('logo', b.logo, `الشعار (PNG/JPG/WEBP حتى ${b.limits.logo_kb} KB — أي مقاس، يُعرض كاملاً)`)}${img('banner', b.banner, `البنر (حتى ${b.limits.banner_kb} KB — أي مقاس، يُعرض كاملاً) — يظهر أعلى لوحة المؤسسة ويُطبع في ترويسة التقارير`)}</div>
  <div class="card mt-4"><h2>بيانات الترويسة والألوان</h2>
  ${fld('b_dn', 'الاسم المعروض', b.name, 'maxlength="120"')}${fld('b_tg', 'شعار نصي قصير (يظهر تحت الاسم)', b.tagline, 'maxlength="120"')}
  <div class="row"><div class="grow">${fld('b_ph', 'هاتف المؤسسة', b.phone, 'maxlength="40" dir="ltr"')}</div><div class="grow">${fld('b_em', 'بريد المؤسسة', b.email, 'maxlength="120" dir="ltr"')}</div></div>
  ${fld('b_web', 'الموقع الإلكتروني', b.website, 'maxlength="200" dir="ltr"')}${fld('b_ad', 'العنوان', b.address, 'maxlength="250"')}
  <label for="b_co">لون المؤسسة</label><input id="b_co" type="color" value="${esc(b.color || '#6b21a8')}">
  ${fld('b_ft', 'تذييل الطباعة (مثل: ختم/عنوان/ملاحظة رسمية)', b.print_footer, 'maxlength="200"')}
  <label class="check"><input type="checkbox" id="b_sl"${b.show_logo ? ' checked' : ''}> إظهار الشعار في التقارير المطبوعة</label>
  <label class="check"><input type="checkbox" id="b_sb"${b.show_banner ? ' checked' : ''}> إظهار البنر في التقارير المطبوعة</label></div>
  <fieldset class="geo mt-4"><legend>موقع المؤسسة على الخريطة</legend>
  <div class="row"><input id="gq" placeholder="ابحث عن مكان" aria-label="بحث"><button type="button" class="btn" id="gsearch">بحث</button><button type="button" class="btn" id="gme">استخدم موقعي الحالي</button></div>
  <ul id="gres" class="flags"></ul><div id="gmap" class="gmap"></div><p class="muted" id="gout"></p><input type="hidden" id="glat" value="${b.lat ?? ''}"><input type="hidden" id="glng" value="${b.lng ?? ''}"></fieldset>
  <p class="mt-3"><button class="btn pri" data-a="bsave">حفظ الهوية والموقع</button> <button class="btn" data-a="bprev">معاينة الطباعة</button></p>`;
  GeoMap.picker({ map: $('#gmap'), lat: $('#glat'), lng: $('#glng'), out: $('#gout'), q: $('#gq'), search: $('#gsearch'), me: $('#gme'), res: $('#gres') });
}
document.addEventListener('change', async e => {
  const el = e.target.closest('[data-ch="up"]'); if (!el || !el.files[0]) return;
  const lim = (O.institution.brand.limits || {})[el.dataset.k + '_kb'];
  if (lim && el.files[0].size > lim * 1024) { toast(`حجم الصورة ${Math.round(el.files[0].size / 1024)} KB أكبر من المسموح (${lim} KB). صغّرها ثم أعد الرفع`, true); el.value = ''; return; }
  const fd = new FormData(); fd.append('file', el.files[0]);
  try { await api('/api/org/branding/' + el.dataset.k, { method: 'POST', form: fd }); toast('تم الرفع'); br(); } catch (x) { toast(x.message, true); }
});
ACT.brm = async d => { if (!await ask('إزالة الصورة؟', { ok: 'إزالة' })) return; await act(() => api('/api/org/branding/' + d.k, { method: 'DELETE' }), 'أُزيلت'); br(); };
ACT.bsave = async () => {
  const r = await act(() => api('/api/org/branding', { method: 'PUT', body: { display_name: $('#b_dn').value, tagline: $('#b_tg').value, phone: $('#b_ph').value, email: $('#b_em').value, website: $('#b_web').value, address: $('#b_ad').value,
    color: $('#b_co').value, print_footer: $('#b_ft').value, show_logo: $('#b_sl').checked, show_banner: $('#b_sb').checked, lat: $('#glat').value ? +$('#glat').value : null, lng: $('#glng').value ? +$('#glng').value : null } }), 'تم الحفظ');
  if (r) { O.institution.brand = r; applyBrand(r); }
};
ACT.bprev = () => printDoc('معاينة ترويسة التقارير', '<p>هكذا ستظهر الترويسة في التقارير المطبوعة.</p>', O.institution.brand);

/* ───── الدردشة وغرف الاجتماع ───── */
let CH = { rooms: [], cur: null, last: 0, timers: [] };
const linkify = t => esc(t).replace(/https?:\/\/[^\s<>"']+/g, u0 => { const u = u0.replace(/[).,;!؟،]+$/, ''), tail = u0.slice(u.length); let h = ''; try { h = new URL(u.replace(/&amp;/g, '&')).hostname.replace(/^www\./, ''); } catch (e) { return u0; }
  return `<button type="button" class="lnk" data-a="olink" data-u="${u.replace(/&amp;/g, '&')}" data-t="${esc(h)}">${esc(h)} ↗</button>${tail}`; });
const msgHtml = m => `<div class="msg${m.mine ? ' mine' : ''}" data-id="${m.id}"><div class="mh"><b>${esc(m.name)}</b> <small>${esc(m.role)} · ${esc(m.at)}</small>${m.can_del ? `<button type="button" class="btn sm ghost" data-a="chdel" data-id="${m.id}" aria-label="حذف الرسالة">حذف</button>` : ''}</div><div class="mb">${m.deleted ? '<i class="muted">رسالة محذوفة</i>' : attHtml(m) + linkify(m.body)}</div></div>`;
const kb = n => n > 1048576 ? (n / 1048576).toFixed(1) + 'MB' : Math.max(1, Math.round(n / 1024)) + 'KB';
const attHtml = m => { if (!m.att) return ''; const u = `/api/chat/messages/${m.id}/file`;
  if (m.kind === 'image') return `<a href="${u}" target="_blank" rel="noopener"><img class="chat-img" src="${u}" alt="${esc(m.att.name)}" loading="lazy"></a>`;
  if (m.kind === 'voice') return `<audio class="chat-audio" controls preload="none" src="${u}"></audio>`;
  return `<a class="btn sm" href="${u}?dl=1" download>📎 ${esc(m.att.name)} · ${kb(m.att.size)}</a>`; };
async function ch() {
  CH.timers.forEach(clearInterval); CH.timers = [];
  const r = await api('/api/chat/rooms'); CH.rooms = r.rows;
  if (!CH.rooms.find(x => x.id === CH.cur)) CH.cur = CH.rooms[0] && CH.rooms[0].id;
  view().innerHTML = `<div class="page-head"><h1>الدردشة وغرف الاجتماع</h1>${r.can_manage ? '<div class="row"><button class="btn" data-a="chnew">غرفة جديدة</button>' + (CH.cur ? '<button class="btn" data-a="chset">إعدادات الغرفة</button>' : '') + '</div>' : ''}</div>
  <div class="chat"><aside class="chat-rooms" aria-label="الغرف">${CH.rooms.map(x => `<button type="button" class="room" data-a="chroom" data-id="${x.id}" aria-current="${x.id === CH.cur}"><span>${esc(x.name)}</span>${x.unread ? `<b class="badge">${x.unread}</b>` : ''}<small>${esc(x.kind === 'guardians' ? 'مع أولياء الأمور' : x.kind === 'staff' ? 'الموظفون والإدارة' : x.roles.join('، '))}</small></button>`).join('')}</aside>
  <section class="chat-main"><div id="msgs" class="msgs" role="log" aria-live="polite"></div>
  <form id="cf_" class="chat-in" autocomplete="off"><textarea id="cb" rows="2" maxlength="2000" placeholder="اكتب رسالة… الروابط (Discord، واتساب، يوتيوب…) تُفتح داخل المنصة" aria-label="الرسالة"></textarea><input type="file" id="cfile" class="hide" accept="image/*,.pdf,.docx,.xlsx,.pptx,.txt,.csv"><button class="btn" type="button" id="cattach" aria-label="إرفاق ملف أو صورة" title="إرفاق ملف أو صورة">📎</button><button class="btn" type="button" id="crec" aria-label="تسجيل رسالة صوتية" title="تسجيل رسالة صوتية">🎤</button><button class="btn pri" type="submit">إرسال</button></form><p class="muted hide" id="crecst" role="status"></p>
  <p class="muted">${CH.rooms.length ? 'تُعرض الروابط كأزرار تُفتح داخل المنصة مع خيار الفتح الخارجي.' : 'لا غرف متاحة لدورك.'}</p></section></div>`;
  if (!CH.cur) return;
  $('#cf_').onsubmit = async e => { e.preventDefault(); const b = $('#cb').value.trim(); if (!b) return; $('#cb').value = ''; try { await api(`/api/chat/rooms/${CH.cur}/messages`, { method: 'POST', body: { body: b } }); await chPoll(); } catch (x) { toast(x.message, true); $('#cb').value = b; } };
  $('#cattach').onclick = () => $('#cfile').click();
  $('#cfile').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (f) await chUpload(f, false); };
  $('#crec').onclick = chRecord;
  $('#cb').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#cf_').requestSubmit(); } };
  CH.last = 0; $('#msgs').innerHTML = ''; await chPoll(true);
  every(() => chPoll().catch(() => {}), 4000, CH.timers);
}
async function chUpload(blob, voice, name) {
  const fd = new FormData(); fd.append('file', blob, name || blob.name || 'file'); if (voice) fd.append('voice', '1');
  const cap = $('#cb').value.trim(); if (cap && !voice) { fd.append('caption', cap); $('#cb').value = ''; }
  const st = $('#crecst'); st.textContent = 'جارٍ الرفع…'; st.classList.remove('hide');
  try { await api(`/api/chat/rooms/${CH.cur}/upload`, { method: 'POST', form: fd }); await chPoll(); } catch (x) { toast(x.message, true); }
  st.classList.add('hide');
}
let REC = null;
async function chRecord() {
  const btn = $('#crec'), st = $('#crecst');
  if (REC) { REC.stop(); return; }
  if (!navigator.mediaDevices || !window.MediaRecorder) { toast('متصفحك لا يدعم التسجيل الصوتي؛ أرفق ملفاً صوتياً أو حدّث المتصفح', true); return; }
  let stream; try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { toast('لم يُسمح بالوصول إلى الميكروفون. اسمح به من إعدادات الموقع في المتصفح', true); return; }
  const chunks = []; const mr = new MediaRecorder(stream); const t0 = Date.now(); let cancel = false;
  const tick = setInterval(() => { const s = Math.floor((Date.now() - t0) / 1000); st.textContent = '● جارٍ التسجيل ' + s + 'ث — اضغط ⏹ للإرسال'; st.classList.remove('hide'); if (s >= 120) mr.stop(); }, 500);
  mr.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
  mr.onstop = async () => { clearInterval(tick); stream.getTracks().forEach(t => t.stop()); REC = null; btn.textContent = '🎤'; st.classList.add('hide');
    if (cancel || !chunks.length) return; const b = new Blob(chunks, { type: mr.mimeType || 'audio/webm' });
    if (b.size > 5 * 1048576) { toast('التسجيل أكبر من 5MB', true); return; } await chUpload(b, true, 'voice.webm'); };
  REC = mr; btn.textContent = '⏹'; mr.start();
}
async function chPoll(first) {
  const box = $('#msgs'); if (!box || !CH.cur) return;
  const r = await api(`/api/chat/rooms/${CH.cur}/messages${CH.last ? '?after=' + CH.last : ''}`);
  if (!r.rows.length) return;
  const near = box.scrollHeight - box.scrollTop - box.clientHeight < 80 || first;
  box.insertAdjacentHTML('beforeend', r.rows.map(msgHtml).join('')); CH.last = r.rows[r.rows.length - 1].id;
  if (near) box.scrollTop = box.scrollHeight;
}
ACT.chroom = d => { CH.cur = +d.id; ch(); };
ACT.chdel = async d => { if (!await ask('حذف الرسالة؟', { ok: 'حذف', danger: true })) return; await act(() => api('/api/chat/messages/' + d.id, { method: 'DELETE' })); const el = document.querySelector(`.msg[data-id="${d.id}"] .mb`); if (el) el.innerHTML = '<i class="muted">رسالة محذوفة</i>'; };
ACT.chset = () => {
  const r = CH.rooms.find(x => x.id === CH.cur); if (!r) return;
  const roles = Object.entries(O.roles).concat([[O.role, O.role_label]]), custom = r.kind === 'custom';
  const m = modal(`${fld('rn', 'اسم الغرفة', r.name)}${custom ? `<label>الأدوار المسموح لها</label><div class="checks">${roles.map(([k, v]) => `<label class="check"><input type="checkbox" class="rr" value="${esc(k)}"${(r.role_keys || []).includes(k) ? ' checked' : ''}> ${esc(v)}</label>`).join('')}</div>
  <label for="ru">تقييد بوحدة (اختياري)</label><select id="ru"><option value="">كل المؤسسة</option>${UN.map(x => `<option value="${x.id}"${r.unit_id === x.id ? ' selected' : ''}>${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select>` : '<p class="muted">الغرف الأساسية: يمكن تغيير الاسم فقط.</p>'}
  <div class="row mt-3"><button class="btn pri" id="rsv">حفظ</button>${custom ? '<button class="btn danger" id="rdel">حذف (أرشفة) الغرفة</button>' : ''}</div><p class="muted">إعدادات الغرف لإدارة المؤسسة فقط.</p>`, { title: 'إعدادات الغرفة' });
  m.querySelector('#rsv').onclick = async () => { const ok = await act(() => api('/api/chat/rooms/' + r.id, { method: 'PUT', body: { name: $('#rn').value, roles: custom ? [...document.querySelectorAll('.rr:checked')].map(x => x.value) : ['owner', 'admin'], unit_id: custom && $('#ru').value ? +$('#ru').value : null } }), 'حُفظت'); if (ok) { m.close(); ch(); } };
  const dl = m.querySelector('#rdel'); if (dl) dl.onclick = async () => { if (!await ask('أرشفة الغرفة؟ ستختفي لكل الأعضاء.', { ok: 'أرشفة', danger: true })) return; const ok = await act(() => api('/api/chat/rooms/' + r.id, { method: 'DELETE' }), 'أُرشفت'); if (ok) { m.close(); CH.cur = 0; ch(); } };
};
ACT.chnew = () => {
  const roles = Object.entries(O.roles).concat([[O.role, O.role_label]]);
  const m = modal(`${fld('rn', 'اسم الغرفة')}<label>الأدوار المسموح لها</label><div class="checks">${roles.map(([k, v]) => `<label class="check"><input type="checkbox" class="rr" value="${esc(k)}"> ${esc(v)}</label>`).join('')}</div>
  <label for="ru">تقييد بوحدة (اختياري)</label><select id="ru"><option value="">كل المؤسسة</option>${UN.map(x => `<option value="${x.id}">${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select><p class="mt-3"><button class="btn pri" id="rsv">إنشاء</button></p>`, { title: 'غرفة جديدة' });
  m.querySelector('#rsv').onclick = async () => { const r = await act(() => api('/api/chat/rooms', { method: 'POST', body: { name: $('#rn').value, roles: [...document.querySelectorAll('.rr:checked')].map(x => x.value), unit_id: $('#ru').value ? +$('#ru').value : null } }), 'أُنشئت'); if (r) { m.close(); CH.cur = r.id; ch(); } };
};

/* ───── الهيكل ───── */
const TREE = { school: { '': ['stage'], stage: ['grade'], grade: ['section', 'practical'] }, university: { '': ['faculty'], faculty: ['department'], department: ['specialization'], specialization: ['level'], level: ['group', 'practical'] }, college: { '': ['department'], department: ['specialization'], specialization: ['level'], level: ['group', 'practical'] }, institute: { '': ['program'], program: ['cohort'], cohort: ['group', 'practical'] }, quran: { '': ['track'], track: ['halaqa'] } };
let UN = [], TAB = 'all', OPEN = new Set();
const kidsOf = id => UN.filter(x => (x.parent_id || null) === (id || null));
const roots = () => kidsOf(null);
const ROOT_KIND = { school: 'stage', university: 'faculty', college: 'department', institute: 'program', quran: 'track' };
const canEdit = () => has('units.manage');
const subtree = x => UN.filter(y => y.path.startsWith(x.path));
const depthOf = x => x.path.match(/\//g).length - 2;
const uOpts = (sel, filter) => UN.filter(filter || (() => true)).map(x => `<option value="${x.id}"${String(sel) === String(x.id) ? ' selected' : ''}>${'— '.repeat(depthOf(x))}${esc(x.kind_label + ': ' + x.name)}</option>`).join('');

async function un() {
  UN = (await api('/api/org/units')).rows;
  const rs = roots();
  if (TAB !== 'all' && !rs.find(x => String(x.id) === String(TAB))) TAB = 'all';
  const rk = (TREE[O.institution.type] || {})[''] || [];
  const tabsH = `<div class="otabs" role="tablist" aria-label="أقسام الهيكل"><button type="button" role="tab" class="otab" aria-selected="${TAB === 'all'}" data-a="utab" data-id="all">الكل <span class="cnt">${UN.length}</span></button>${rs.map(x => `<button type="button" role="tab" class="otab" aria-selected="${String(TAB) === String(x.id)}" data-a="utab" data-id="${x.id}">${esc(x.name)} <span class="cnt">${subtree(x).length - 1}</span></button>`).join('')}</div>`;
  const shown = TAB === 'all' ? rs : rs.filter(x => String(x.id) === String(TAB));
  if (!OPEN.size && shown.length) shown.forEach(x => OPEN.add(x.id));
  const addMenu = canEdit() && O.whole ? `<details class="menu"><summary class="btn pri">+ إضافة</summary><div class="menu-list">
    <button type="button" data-a="uadd" data-id="">+ ${esc(O.kinds[rk[0]] || 'وحدة')} جديدة</button>
    <button type="button" data-a="uwiz" data-id="">قالب جاهز (اختيار الأقسام)</button>
    <button type="button" data-a="uclone" data-id="">نسخ هيكل قائم وتعديله</button></div></details>` : '';
  view().innerHTML = `<div class="page-head"><h1>الهيكل</h1><div class="row">${addMenu}<button class="btn" data-a="uexp" data-v="1">توسيع الكل</button><button class="btn" data-a="uexp" data-v="0">طيّ الكل</button><button class="btn" data-a="ustat" data-id="">إحصائيات</button></div></div>
  ${UN.length ? tabsH : ''}
  <div class="card otree" id="otree">${shown.length ? `<ul class="tree" role="tree">${shown.map(treeNode).join('')}</ul>` : `<div class="empty"><p>لا توجد وحدات بعد.</p>${canEdit() && O.whole ? '<p class="muted">ابدأ من «+ إضافة» ← «قالب جاهز» لإنشاء الأقسام التي تحتاجها فقط، أو أضف وحدة يدوياً.</p>' : ''}</div>`}</div>`;
}
function treeNode(x) {
  const ks = kidsOf(x.id), open = OPEN.has(x.id), child = (TREE[O.institution.type] || {})[x.kind] || [];
  const tog = ks.length ? `<button type="button" class="tg" data-a="utog" data-id="${x.id}" aria-expanded="${open}" aria-label="${open ? 'طيّ' : 'عرض'} ${esc(x.name)}"><span aria-hidden="true">${open ? '▾' : '▸'}</span></button>` : '<span class="tg tg0" aria-hidden="true">•</span>';
  const menu = `<details class="menu"><summary class="btn sm" aria-label="خيارات ${esc(x.name)}">⋯</summary><div class="menu-list">
    ${canEdit() && child.length ? `<button type="button" data-a="uadd" data-id="${x.id}">+ ${esc(O.kinds[child[0]])} فرعية</button><button type="button" data-a="ubulk" data-id="${x.id}">إضافة عدة عناصر فرعية</button>` : ''}
    ${canEdit() ? `<button type="button" data-a="unitedit" data-id="${x.id}">تعديل الاسم/الرمز/المدير</button><button type="button" data-a="uclone" data-id="${x.id}">نسخ هذه الوحدة</button><button type="button" data-a="umove" data-id="${x.id}">نقل هذه الوحدة إلى مكان آخر</button>` : ''}
    ${has('users.manage') ? `<button type="button" data-a="umem" data-id="${x.id}">نقل / إضافة أعضاء (نظري + عملي)</button>` : ''}
    <button type="button" data-a="ustat" data-id="${x.id}">إحصائيات الوحدة</button>
    ${canEdit() ? `<button type="button" class="danger" data-a="uarc" data-id="${x.id}">أرشفة</button>` : ''}</div></details>`;
  return `<li class="tn" role="treeitem" aria-expanded="${ks.length ? open : 'false'}" data-id="${x.id}"><div class="tn-row">${tog}<span class="tn-k">${esc(x.kind_label)}</span><b class="tn-n">${esc(x.name)}</b>${x.code ? `<small class="muted ltr">${esc(x.code)}</small>` : ''}
    <span class="tn-b">${ks.length ? `<span class="chip">${ks.length} فرعي</span>` : ''}${x.members ? `<span class="chip">${x.members} عضو</span>` : ''}${x.head ? `<span class="chip">المدير: ${esc(x.head)}</span>` : ''}</span>
    <span class="tn-a">${canEdit() && child.length ? `<button type="button" class="btn sm" data-a="uadd" data-id="${x.id}">+ ${esc(O.kinds[child[0]])}</button>` : ''}${menu}</span></div>
    ${ks.length ? `<ul class="tn-kids" role="group"${open ? '' : ' hidden'}>${ks.map(treeNode).join('')}</ul>` : ''}</li>`;
}
/* تمييز الوحدة وفروعها فقط عند المرور أو التركيز */
(function () {
  let cur = null;
  const set = li => { if (cur === li) return; if (cur) cur.classList.remove('hl'); cur = li; if (li) li.classList.add('hl'); };
  document.addEventListener('mouseover', e => { const r = e.target.closest && e.target.closest('.otree .tn'); if (r || cur) set(r); });
  document.addEventListener('focusin', e => { const r = e.target.closest && e.target.closest('.otree .tn'); if (r) set(r); });
  document.addEventListener('click', e => { document.querySelectorAll('details.menu[open]').forEach(d => { if (!d.contains(e.target)) d.removeAttribute('open'); }); });
})();
ACT.utab = d => { TAB = d.id; OPEN = new Set(); un(); };
ACT.utog = d => { const id = +d.id; OPEN.has(id) ? OPEN.delete(id) : OPEN.add(id); un(); };
ACT.uexp = d => { OPEN = d.v === '1' ? new Set(UN.map(x => x.id)) : new Set(); un(); };
function closeMenus() { document.querySelectorAll('details.menu[open]').forEach(d => d.removeAttribute('open')); }
ACT.uadd = d => {
  closeMenus();
  const parent = UN.find(x => String(x.id) === d.id); const kinds = (TREE[O.institution.type] || {})[parent ? parent.kind : ''] || [];
  if (!kinds.length) return toast('لا مستوى أدنى هنا', true);
  const m = modal(`${parent ? `<p class="muted">تحت: ${esc(parent.name)}</p>` : ''}<label for="uk">النوع</label><select id="uk">${kinds.map(k => `<option value="${k}">${esc(O.kinds[k])}</option>`).join('')}</select>${fld('un_', 'الاسم')}${fld('uc', 'الرمز (اختياري)')}
  <p class="mt-3"><button class="btn pri" id="usv">إضافة</button></p>`, { title: parent ? 'إضافة وحدة فرعية' : 'إضافة وحدة رئيسية' });
  m.querySelector('#usv').onclick = async () => { const r = await act(() => api('/api/org/units', { method: 'POST', body: { kind: $('#uk').value, name: $('#un_').value, code: $('#uc').value, parent_id: parent ? parent.id : null } }), 'أُضيفت'); if (r) { if (parent) OPEN.add(parent.id); m.close(); un(); } };
};
ACT.ubulk = d => {
  closeMenus();
  const parent = UN.find(x => String(x.id) === d.id), kinds = (TREE[O.institution.type] || {})[parent.kind] || [];
  const m = modal(`<p class="muted">تحت: ${esc(parent.name)} — اكتب كل اسم في سطر.</p><label for="bk_">النوع</label><select id="bk_">${kinds.map(k => `<option value="${k}">${esc(O.kinds[k])}</option>`).join('')}</select><label for="bn_">الأسماء</label><textarea id="bn_" rows="8"></textarea><p class="mt-3"><button class="btn pri" id="bsv">إضافة</button></p>`, { title: 'إضافة عدة عناصر' });
  m.querySelector('#bsv').onclick = async () => { const names = $('#bn_').value.split('\n').map(x => x.trim()).filter(Boolean); if (!names.length) return; const r = await act(() => api('/api/org/units/bulk', { method: 'POST', body: { parent_id: parent.id, kind: $('#bk_').value, names } }), 'أُضيفت'); if (r) { OPEN.add(parent.id); m.close(); un(); } };
};
ACT.unitedit = async d => {
  closeMenus();
  const x = UN.find(y => String(y.id) === d.id);
  const staff = O.role === 'owner' || O.role === 'admin' ? (await api('/api/org/users?limit=200')).rows.filter(t => t.role !== 'student') : [];
  const m = modal(`${fld('en', 'الاسم', x.name)}${fld('ec', 'الرمز', x.code)}${staff.length ? `<label for="eh">مدير الوحدة</label><select id="eh"><option value="">— بلا تغيير —</option>${staff.map(t => `<option value="${t.id}"${t.id === x.head_user_id ? ' selected' : ''}>${esc(t.name)} (${esc(t.role_label)})</option>`).join('')}</select>` : ''}<p class="mt-3"><button class="btn pri" id="esv">حفظ</button></p>`, { title: 'تعديل: ' + x.name });
  m.querySelector('#esv').onclick = async () => { const r = await act(() => api('/api/org/units/' + x.id, { method: 'PUT', body: { name: $('#en').value, code: $('#ec').value, head_user_id: $('#eh') && $('#eh').value ? +$('#eh').value : null } }), 'حُفظ'); if (r) { m.close(); un(); } };
};
ACT.umove = d => {
  closeMenus();
  const x = UN.find(y => String(y.id) === d.id); const ty = O.institution.type;
  const ok = y => ((TREE[ty] || {})[y.kind] || []).includes(x.kind) && !y.path.startsWith(x.path) && y.id !== x.parent_id;
  const rootOk = ((TREE[ty] || {})[''] || []).includes(x.kind) && x.parent_id;
  const m = modal(`<p>نقل «${esc(x.kind_label + ': ' + x.name)}» بكل فروعها وأعضائها. تُعرض الأماكن المسموح بها لنوعها فقط.</p>
  <label for="mvp">الوجهة</label><select id="mvp">${rootOk && O.whole ? '<option value="">المستوى الرئيسي</option>' : ''}${uOpts('', ok)}</select><p class="mt-3"><button class="btn pri" id="mvs">نقل</button></p>`, { title: 'نقل وحدة' });
  m.querySelector('#mvs').onclick = async () => { const r = await act(() => api(`/api/org/units/${x.id}/move`, { method: 'PUT', body: { parent_id: $('#mvp').value ? +$('#mvp').value : null } }), 'نُقلت'); if (r) { m.close(); un(); } };
};
ACT.umem = async d => {
  closeMenus();
  const x = UN.find(y => String(y.id) === d.id); const r = await api(`/api/org/users?unit_id=${x.id}&limit=100`);
  const rows = r.rows.filter(t => t.role !== 'owner' && t.role !== 'guardian');
  const m = modal(`<p>الأعضاء في «${esc(x.kind_label + ': ' + x.name)}» (${r.total}). اختر من تريد ثم الوجهة:</p>
  <div class="checks scroll" style="max-height:240px">${rows.map(t => `<label class="check"><input type="checkbox" class="mu" value="${t.id}"> ${esc(t.name)} <small class="muted">${esc(t.role_label)}</small></label>`).join('') || '<p class="muted">لا أعضاء</p>'}</div>
  <label for="mt">الوجهة</label><select id="mt">${uOpts('', y => y.id !== x.id)}</select>
  <label class="check"><input type="radio" name="mm" value="move" checked> نقل (يغادرون هذه الوحدة)</label>
  <label class="check"><input type="radio" name="mm" value="add"> إضافة مع الإبقاء (مثلاً طالب في شعبة نظرية وقسم عملي معاً)</label>
  <p class="mt-3"><button class="btn pri" id="mgo">تنفيذ</button></p>`, { title: 'نقل / إضافة أعضاء' });
  m.querySelector('#mgo').onclick = async () => {
    const ids = [...m.querySelectorAll('.mu:checked')].map(c => +c.value); if (!ids.length) { toast('اختر عضواً واحداً على الأقل', true); return; }
    const res = await act(() => api('/api/org/units/transfer', { method: 'POST', body: { user_ids: ids, to_unit_id: +$('#mt').value, from_unit_id: x.id, mode: m.querySelector('[name=mm]:checked').value } }), 'تم');
    if (res) { toast(`أُضيف ${res.added} · نُقل ${res.moved} · تُجوهل ${res.skipped}`); m.close(); un(); }
  };
};
ACT.uarc = async d => { closeMenus(); if (await ask('أرشفة الوحدة؟ تبقى سجلاتها ولا تُحذف.', { ok: 'أرشفة' })) { await act(() => api('/api/org/units/' + d.id, { method: 'PUT', body: { status: 'archived' } }), 'أُرشفت'); un(); } };
ACT.uclone = d => {
  closeMenus();
  const src = UN.find(x => String(x.id) === d.id);
  const m = modal(`<p class="muted">يُنسخ الهيكل (الأسماء والرموز والفروع) دون الأعضاء، لتعدّل عليه بعدها: عام جديد، كلية مشابهة، صف بشعب مثله…</p>
  <label for="cs">المصدر</label><select id="cs">${uOpts(src && src.id)}</select>${fld('cn_', 'اسم النسخة الجديدة', src ? src.name + ' (نسخة)' : '')}
  <label for="cp">مكان النسخة</label><select id="cp"><option value="same">نفس مكان المصدر</option>${O.whole ? '<option value="root">المستوى الرئيسي</option>' : ''}${uOpts('')}</select>
  <label class="check"><input type="checkbox" id="cc" checked> نسخ الفروع أيضاً</label><p class="mt-3"><button class="btn pri" id="csv">نسخ</button></p>`, { title: 'نسخ هيكل قائم' });
  m.querySelector('#csv').onclick = async () => { const pv = $('#cp').value; const body = { name: $('#cn_').value, with_children: $('#cc').checked, to_root: pv === 'root', parent_id: pv !== 'same' && pv !== 'root' ? +pv : null };
    const r = await act(() => api(`/api/org/units/${$('#cs').value}/clone`, { method: 'POST', body }), 'تم النسخ'); if (r) { m.close(); un(); } };
};
/* معالج القوالب: معاينة شجرة القالب واختيار ما يُنشأ فقط */
ACT.uwiz = async () => {
  closeMenus();
  const t = await api('/api/org/seed/templates'), type = O.institution.type, rk = ROOT_KIND[type];
  if (!t.rows.length) return toast('لا قوالب لهذا النوع', true);
  const m = modal(`<label for="wt">القالب (نظام تعليمي)</label><select id="wt">${t.rows.map(r => `<option value="${esc(r.id)}">${esc(r.label)}</option>`).join('')}</select>
  <div class="row">${type === 'school' ? `<div class="grow">${fld('wsec', 'عدد الشُّعب لكل صف (0 = بلا شعب)', '0', 'type="number" min="0" max="10"')}</div>` : ''}${type === 'institute' ? `<div class="grow">${fld('wsec', 'عدد المجموعات لكل دفعة', '0', 'type="number" min="0" max="10"')}</div><div class="grow">${fld('wco', 'اسم الدفعة', '')}</div>` : ''}
  ${t.uni ? `<div class="grow"><label for="wls">تسمية السنوات</label><select id="wls"><option value="levels">المستوى الأول…</option><option value="years">السنة الأولى…</option><option value="semesters">فصول دراسية</option><option value="us">Freshman…Senior</option></select></div><div class="grow">${fld('wlv', 'عدد السنوات (0 = حسب الكلية)', '0', 'type="number" min="0" max="8"')}</div>` : ''}</div>
  ${type === 'school' ? '<label class="check"><input type="checkbox" id="wkg"> إضافة رياض الأطفال</label><label class="check"><input type="checkbox" id="wsp"> تفريع الثانوي إلى مسارات (علمي/أدبي أو ما يقابله)</label>' : ''}
  <label for="wpar">إنشاء تحت</label><select id="wpar"><option value="">المستوى الرئيسي</option>${O.whole ? uOpts('', x => ((TREE[type] || {})[x.kind] || []).includes(rk)) : ''}</select>
  <p class="mt-3"><button class="btn" id="wpv">عرض المحتوى واختيار الأقسام</button></p><div id="wbox"></div>`, { title: 'إنشاء هيكل من قالب' });
  m.classList.add('wide');
  const body = extra => ({ template: $('#wt').value, sections: $('#wsec') ? +$('#wsec').value || 0 : 0, split_secondary: !!($('#wsp') && $('#wsp').checked), kg: !!($('#wkg') && $('#wkg').checked), levels: $('#wlv') ? +$('#wlv').value || 0 : 0, level_style: $('#wls') ? $('#wls').value : 'levels', cohort: $('#wco') ? $('#wco').value : '', parent_id: $('#wpar').value ? +$('#wpar').value : null, ...extra });
  const nodeHtml = n => `<li><div class="wn"><label class="check"><input type="checkbox" class="wk" data-k="${esc(n.k)}"${n.exists ? ' disabled' : ' checked'}> <span class="tn-k">${esc(n.label)}</span> <b>${esc(n.name)}</b>${n.exists ? ' <small class="muted">(موجود)</small>' : ''}</label></div>${n.kids.length ? `<ul class="wl">${n.kids.map(nodeHtml).join('')}</ul>` : ''}</li>`;
  m.querySelector('#wpv').onclick = async () => {
    const r = await act(() => api('/api/org/seed/preview', { method: 'POST', body: body() }));
    if (!r) return;
    const by = {}; r.nodes.forEach(n => { n.kids = []; by[n.k] = n; }); const top = []; r.nodes.forEach(n => (n.p === null ? top : by[n.p].kids).push(n));
    $('#wbox').innerHTML = `<p class="muted mt-3">${r.new} عنصراً جديداً من ${r.total}. اختر ما تريد إنشاءه (اختيار عنصر يضيف الأعلى منه تلقائياً).</p><div class="row"><button type="button" class="btn sm" id="wall">تحديد الكل</button><button type="button" class="btn sm" id="wnone">إلغاء الكل</button></div>
    <div class="wtree"><ul class="wl">${top.map(nodeHtml).join('')}</ul></div><p class="mt-3"><button class="btn pri" id="wgo">إنشاء المحدد</button></p>`;
    $('#wall').onclick = () => $('#wbox').querySelectorAll('.wk:not(:disabled)').forEach(c => { c.checked = true; });
    $('#wnone').onclick = () => $('#wbox').querySelectorAll('.wk').forEach(c => { c.checked = false; });
    $('#wbox').addEventListener('change', e => { const c = e.target.closest('.wk'); if (!c) return; c.closest('li').querySelectorAll('ul .wk:not(:disabled)').forEach(k => { k.checked = c.checked; }); });
    $('#wgo').onclick = async () => {
      const pick = [...$('#wbox').querySelectorAll('.wk:checked')].map(c => c.dataset.k);
      if (!pick.length) return toast('اختر عنصراً واحداً على الأقل', true);
      const x = await act(() => api('/api/org/seed', { method: 'POST', body: body({ pick }) }), 'أُنشئت العناصر المحددة');
      if (x) { m.close(); un(); }
    };
  };
};

/* ───── الإحصائيات والتقارير ───── */
let RP = { unit: '' }, LASTREP = null;
ACT.ustat = d => { closeMenus(); RP.unit = d.id || ''; go('rp'); };
const T2 = (cols, rows) => `<table><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${esc(String(c))}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}">—</td></tr>`}</tbody></table>`;
const kv = o => Object.entries(o || {}).map(([k, v]) => [k, v]);
function reportBody(d) {
  const t = d.totals, parts = [];
  parts.push(`<p>النطاق: <b>${esc(d.scope)}</b> — أُنشئ ${esc(d.generated)}</p>`);
  parts.push(T2(['المؤشر', 'القيمة'], [['الوحدات الفعّالة', t.units], ['الوحدات المؤرشفة', t.archived], ['إجمالي الأعضاء', t.users], ['الطلاب', t.students], ['الموظفون والهيئة', t.staff], ['بانتظار التفعيل', t.invited], ['الموقوفون', t.suspended]]));
  if (Object.keys(d.by_kind).length) parts.push('<h3>الوحدات حسب النوع</h3>' + T2(['النوع', 'العدد'], kv(d.by_kind)));
  if (Object.keys(d.roles).length) parts.push('<h3>الأعضاء حسب الدور</h3>' + T2(['الدور', 'العدد'], kv(d.roles)));
  if (Object.keys(d.growth).length) parts.push('<h3>الأعضاء الجدد (آخر 6 أشهر)</h3>' + T2(['الشهر', 'العدد'], kv(d.growth)));
  parts.push('<h3>تفصيل الوحدات</h3>' + T2(['الوحدة', 'النوع', 'التابعة لـ', 'الطلاب', 'الموظفون', 'الفروع'], d.units.map(x => ['— '.repeat(x.depth) + x.name, x.kind, x.parent || '—', x.students, x.staff, x.children])));
  if (d.admissions) parts.push('<h3>طلبات القبول</h3>' + T2(['الحالة', 'العدد'], kv(d.admissions.by_status).concat([['آخر 30 يوماً', d.admissions.last30]])));
  if (d.learning) { const l = d.learning; parts.push('<h3>التعلّم والحضور</h3>' + T2(['المؤشر', 'القيمة'], [['الدفعات', l.batches], ['الجلسات', l.sessions], ['سجلات الحضور', l.attendance_total], ...kv(l.attendance).map(([k, v]) => ['— ' + k, v]), ['الاختبارات', l.quizzes], ['محاولات الاختبار', l.attempts], ['متوسط الدرجات %', l.avg_score], ['المواد التعليمية', l.materials], ['الروابط', l.links], ['التعليقات', l.comments]])); }
  if (d.quran) parts.push('<h3>متابعة الحفظ</h3>' + T2(['المؤشر', 'القيمة'], [['إجمالي السجلات', d.quran.logs], ['الطلاب المتابَعون', d.quran.students], ['متوسط التقييم', d.quran.avg_rating], ...kv(d.quran.kinds).map(([k, v]) => ['— ' + k, v])]));
  if (d.activity) parts.push('<h3>النشاط خلال 30 يوماً</h3>' + T2(['الحدث', 'العدد'], d.activity.top.map(([k, c]) => [k, c])));
  if (d.chat) parts.push(`<p>رسائل غرفة الاجتماع: <b>${d.chat.messages}</b></p>`);
  return parts.join('');
}
async function rp() {
  if (!UN.length && O.whole) UN = (await api('/api/org/units')).rows;
  const d = await api('/api/org/stats' + (RP.unit ? '?unit_id=' + RP.unit : '')); LASTREP = d;
  const t = d.totals;
  const kpi = (n, l) => `<div class="card stat"><b>${n}</b><span>${esc(l)}</span></div>`;
  view().innerHTML = `<div class="page-head"><h1>الإحصائيات والتقارير</h1><div class="row"><button class="btn pri" data-a="rprint">طباعة بترويسة المؤسسة</button><button class="btn" data-a="rcsv">تصدير CSV</button></div></div>
  <div class="card"><label for="rsc">النطاق</label><select id="rsc" data-ch="rscope"><option value="">${O.whole ? 'كل المؤسسة' : 'كل وحداتي'}</option>${uOpts(RP.unit)}</select></div>
  <div class="grid mt-4">${kpi(t.units, 'وحدات')}${kpi(t.students, 'طلاب')}${kpi(t.staff, 'موظفون')}${kpi(t.invited, 'بانتظار التفعيل')}${d.learning ? kpi(d.learning.attendance_total, 'سجلات حضور') : ''}${d.admissions ? kpi(d.admissions.by_status.review || 0, 'قبول قيد المراجعة') : ''}</div>
  <div class="card mt-4 report-view">${reportBody(d)}</div>`;
}
document.addEventListener('change', e => { const el = e.target.closest('[data-ch="rscope"]'); if (el) { RP.unit = el.value; rp(); } });
ACT.rprint = () => LASTREP && printDoc('تقرير إحصائي — ' + LASTREP.scope, reportBody(LASTREP), O.institution.brand);
ACT.rcsv = () => {
  const d = LASTREP; if (!d) return;
  const rows = [['النطاق', d.scope], ['أُنشئ', d.generated], [], ['الوحدة', 'النوع', 'التابعة لـ', 'الطلاب', 'الموظفون', 'الفروع'], ...d.units.map(x => [x.name, x.kind, x.parent, x.students, x.staff, x.children]), [], ['الدور', 'العدد'], ...kv(d.roles)];
  csvOut(rows, 'report.csv');
};

/* ───── المستخدمون ───── */
async function us() {
  if (!UN.length) UN = (await api('/api/org/units')).rows;
  const d = await api('/api/org/users?' + qs({ role: US.role, q: US.q, unit_id: US.unit, limit: 100 }));
  const rows = d.rows.map(t => [`<b>${esc(t.name)}</b><br><small class="ltr">${esc(t.username || t.email)}</small>`, esc(t.role_label), esc(t.units.join('، ') || '—'), esc(t.status === 'invited' ? 'بانتظار التفعيل' : t.status === 'active' ? 'نشط' : 'موقوف'),
    `<div class="row">${t.status === 'invited' ? `<button class="btn sm" data-a="uinv" data-id="${t.id}">إعادة الدعوة</button>` : ''}${t.status === 'suspended' ? `<button class="btn sm pri" data-a="ust" data-id="${t.id}" data-s="active">تفعيل</button>` : `<button class="btn sm danger" data-a="ust" data-id="${t.id}" data-s="suspended">إيقاف</button>`}<button class="btn sm" data-a="uedit" data-id="${t.id}">تعديل</button></div>`]);
  view().innerHTML = `<div class="page-head"><h1>المستخدمون (${d.total})</h1><span class="row"><button class="btn" data-a="orgbulk">+ طلاب بالأسماء فقط</button><button class="btn pri" data-a="unew">+ مستخدم جديد</button></span></div>
  <div class="card"><div class="row"><div class="grow"><label for="fr">الدور</label><select id="fr">${opts(Object.entries(O.roles), US.role, 'الكل')}</select></div><div class="grow"><label for="fq">بحث</label><input id="fq" value="${esc(US.q)}"></div><button class="btn" data-a="ufind">بحث</button></div></div>
  <div class="card mt-4"><div class="scroll">${tableHtml(['الاسم', 'الدور', 'الوحدات', 'الحالة', ''], rows, true)}</div></div>`;
  window.__US = d.rows;
}
ACT.orgbulk = () => BULK.open({ inst: true, units: UN });
ACT.ufind = () => { US.role = $('#fr').value; US.q = $('#fq').value; return us(); };
const depth = x => Math.max(0, (x.path || '').split('/').filter(Boolean).length - 1);
const unitOpts = sel => UN.map(x => `<option value="${x.id}"${(sel || []).includes(x.id) ? ' selected' : ''}>${'— '.repeat(depth(x))}${esc(x.kind_label + ': ' + x.name)}</option>`).join('');
ACT.unew = () => {
  const perms = O.perms.filter(p => !['grants.delegate', 'backup.restore'].includes(p) || ['owner', 'admin'].includes(O.role));
  const m = modal(`<form id="nf" autocomplete="off" novalidate>
  <h3>البيانات الأساسية</h3>${fld('nn', 'الاسم الكامل')}
  <div class="row"><div class="grow"><label for="nr">الدور</label><select id="nr">${opts(Object.entries(O.roles), '')}</select></div><div class="grow"><label for="ng">الجنس</label><select id="ng"><option value="">—</option><option value="male">ذكر</option><option value="female">أنثى</option></select></div></div>
  <div class="f-emp"><div class="row"><div class="grow">${fld('njt', 'المسمى الوظيفي')}</div><div class="grow">${fld('nen', 'الرقم الوظيفي')}</div></div>
  <div class="row"><div class="grow">${fld('nph', 'الهاتف', '', 'dir="ltr" inputmode="tel"')}</div><div class="grow">${fld('nh', 'تاريخ التعيين', '', 'type="date"')}</div></div></div>
  <div class="f-stu hide"><div class="row"><div class="grow">${fld('sno', 'رقم القيد / الطالب')}</div><div class="grow">${fld('sbd', 'تاريخ الميلاد', '', 'type="date"')}</div></div>
  <div class="row"><div class="grow">${fld('sph', 'هاتف الطالب (اختياري)', '', 'dir="ltr" inputmode="tel"')}</div><div class="grow">${fld('sjd', 'تاريخ الالتحاق', '', 'type="date"')}</div></div>
  <div class="row"><div class="grow">${fld('sgn', 'اسم ولي الأمر')}</div><div class="grow">${fld('sgp', 'هاتف ولي الأمر', '', 'dir="ltr" inputmode="tel"')}</div></div>${fld('spv', 'المدرسة/الجهة السابقة (اختياري)')}
  <div class="row"><div class="grow"><label for="sgr">الصف / المستوى / الوحدة</label><select id="sgr"><option value="">— اختر —</option>${unitOpts()}</select></div><div class="grow"><label for="ssc">الشعبة (اختياري)</label><select id="ssc"><option value="">بدون / يحددها المعلم لاحقاً</option></select></div></div></div>
  <h3 class="mt-3">الدخول</h3>${fld('ne', 'البريد الإلكتروني', '', 'type="email" dir="ltr"')}
  <label class="check"><input type="checkbox" id="ni" checked> إرسال دعوة تفعيل بالبريد (مرة واحدة؛ يختار اسمه وكلمة سره)</label>
  <p class="muted">بدون دعوة: ${fld('nu', 'اسم المستخدم (اختياري)', '', 'dir="ltr"').replace('<label', '<label class="inl"')} وتُعرض كلمة سر مؤقتة مرة واحدة لتسلّمها له.</p>
  <div class="f-emp"><h3 class="mt-3">مكان العمل</h3><label for="nun">الوحدات (اختر واحدة أو أكثر؛ Ctrl للتعدد)</label><select id="nun" multiple size="6">${unitOpts()}</select>
  ${['owner', 'admin'].includes(O.role) ? '<label for="nhd">يكون مديراً للوحدات (اختياري)</label><select id="nhd" multiple size="4">' + unitOpts() + '</select>' : ''}
  <h3 class="mt-3">صلاحيات إضافية</h3><p class="muted">فوق صلاحيات دوره، ضمن ما تملكه أنت فقط.</p>
  <div class="row"><button type="button" class="btn sm" data-a="pall" data-v="1">تحديد الكل</button><button type="button" class="btn sm" data-a="pall" data-v="0">إلغاء الكل</button></div>
  <div class="checks">${perms.map(p => `<label class="check"><input type="checkbox" class="np" value="${esc(p)}"> ${esc((O.all_perms && O.all_perms[p]) || p)}</label>`).join('')}</div></div>
  <label for="nnt">ملاحظة داخلية</label><textarea id="nnt" rows="2" maxlength="300"></textarea>
  <p class="mt-3"><button class="btn pri" id="nsv" type="submit">إنشاء</button></p></form>`, { title: 'مستخدم جديد' });
  const isStu = () => $('#nr').value === 'student';
  const flip = () => { const st = isStu(); m.querySelectorAll('.f-emp').forEach(e => e.classList.toggle('hide', st)); m.querySelectorAll('.f-stu').forEach(e => e.classList.toggle('hide', !st)); };
  $('#nr').onchange = flip; flip();
  $('#sgr').onchange = () => { const p = UN.find(x => x.id === +$('#sgr').value); $('#ssc').innerHTML = '<option value="">بدون / يحددها المعلم لاحقاً</option>' + (p ? UN.filter(x => x.path.startsWith(p.path) && x.id !== p.id).map(x => `<option value="${x.id}">${'— '.repeat(depth(x) - depth(p) - 1)}${esc(x.kind_label + ': ' + x.name)}</option>`).join('') : ''); };
  m.querySelector('#nf').onsubmit = async e => {
    e.preventDefault();
    const sel = id => [...$(id).selectedOptions].map(o => +o.value);
    let body;
    if (isStu()) {
      const uid = +($('#ssc').value || $('#sgr').value) || 0;
      const note = [$('#sgn').value && 'ولي الأمر: ' + $('#sgn').value, $('#sgp').value && 'هاتفه: ' + $('#sgp').value, $('#spv').value && 'الجهة السابقة: ' + $('#spv').value, $('#sbd').value && 'الميلاد: ' + $('#sbd').value, $('#nnt').value].filter(Boolean).join(' · ');
      body = { name: $('#nn').value, role: 'student', gender: $('#ng').value, emp_no: $('#sno').value, phone: $('#sph').value, hired_on: $('#sjd').value, email: $('#ne').value, send_invite: $('#ni').checked, username: $('#nu').value, unit_ids: uid ? [uid] : [], head_unit_ids: [], perms: [], note };
    } else body = { name: $('#nn').value, role: $('#nr').value, gender: $('#ng').value, job_title: $('#njt').value, emp_no: $('#nen').value, phone: $('#nph').value, hired_on: $('#nh').value,
      email: $('#ne').value, send_invite: $('#ni').checked, username: $('#nu').value, unit_ids: sel('#nun'), head_unit_ids: $('#nhd') ? sel('#nhd') : [], perms: [...document.querySelectorAll('.np:checked')].map(x => x.value), note: $('#nnt').value };
    const r = await act(() => api('/api/org/users', { method: 'POST', body }));
    if (!r) return; m.close();
    if (r.temp_password) modal(`<p>اسم المستخدم: <b class="ltr">${esc(r.username)}</b></p><p>كلمة السر المؤقتة: <b class="ltr">${esc(r.temp_password)}</b></p><p class="muted">تظهر مرة واحدة فقط؛ سلّمها للمستخدم.</p>`, { title: 'بيانات الدخول' }); else toast('أُرسلت دعوة التفعيل مرة واحدة');
    us();
  };
};
ACT.pall = d => document.querySelectorAll('.np').forEach(c => (c.checked = d.v === '1'));
ACT.uedit = d => {
  const t = window.__US.find(x => String(x.id) === d.id);
  const m = modal(`${fld('en', 'الاسم', t.name)}<label for="er">الدور</label><select id="er">${opts(Object.entries(O.roles), t.role)}</select><label for="eun">الوحدات (للطالب: يمكن اختيار شعبة نظرية وقسماً عملياً معاً)</label><select id="eun" multiple size="6">${unitOpts(t.unit_ids)}</select><p class="mt-3"><button class="btn pri" id="esv">حفظ</button></p>`, { title: t.name });
  m.querySelector('#esv').onclick = async () => { const r = await act(() => api('/api/org/users/' + t.id, { method: 'PUT', body: { name: $('#en').value, role: $('#er').value, unit_ids: [...$('#eun').selectedOptions].map(o => +o.value) } }), 'حُفظ'); if (r) { m.close(); us(); } };
};
ACT.ust = async d => { await act(() => api('/api/org/users/' + d.id, { method: 'PUT', body: { status: d.s } }), 'تم'); us(); };
ACT.uinv = async d => { await act(() => api(`/api/org/users/${d.id}/reinvite`, { method: 'POST' }), 'أُعيدت الدعوة'); };

/* ───── الصلاحيات المفوَّضة ───── */
async function gr() {
  if (!UN.length) UN = (await api('/api/org/units')).rows;
  const [g, u] = await Promise.all([api('/api/org/grants'), api('/api/org/users?limit=100')]);
  const mine = O.perms.filter(p => p !== 'grants.delegate' || O.role === 'owner' || O.role === 'admin');
  const by = {}; g.rows.forEach(x => (by[x.user_id] = by[x.user_id] || { name: x.user, rows: [] }).rows.push(x));
  const groups = Object.entries(by).map(([id, v]) => `<details class="card mt-2"><summary><b>${esc(v.name)}</b> <span class="badge">${v.rows.length} صلاحية</span></summary>
    <ul class="flags">${v.rows.map(x => `<li>${esc(x.label)} <small>· ${esc(x.unit)} · ${esc(x.expires || 'دائمة')}</small> <button class="btn sm danger" data-a="gdel" data-id="${x.id}">سحب</button></li>`).join('')}</ul>
    <p><button class="btn sm danger" data-a="gdelall" data-id="${id}" data-n="${esc(v.name)}">سحب كل صلاحيات ${esc(v.name)}</button></p></details>`).join('');
  view().innerHTML = `<div class="page-head"><h1>الصلاحيات المفوَّضة</h1></div>
  <div class="card"><p class="muted">تمنح فقط ما تملكه أنت، لمن هم أدنى منك رتبةً وضمن نطاقك. اختر عدة صلاحيات دفعة واحدة.</p>
  <label for="gu">المستخدم</label><select id="gu">${u.rows.map(t => `<option value="${t.id}">${esc(t.name + ' — ' + t.role_label)}</option>`).join('')}</select>
  <div class="row mt-2"><b class="grow">الصلاحيات</b><button class="btn sm" data-a="gsel" data-v="1">تحديد الكل</button><button class="btn sm" data-a="gsel" data-v="0">إلغاء التحديد</button></div>
  <div class="checks">${mine.map(p => `<label class="check"><input type="checkbox" class="gp" value="${p}"> ${esc(O.all_perms[p])}</label>`).join('')}</div>
  <label for="gun">النطاق</label><select id="gun">${O.whole ? '<option value="">كل المؤسسة</option>' : ''}${unitOpts()}</select>${fld('gd', 'المدة بالأيام (0 = دائمة)', '0', 'type="number" min="0"')}
  <div class="row mt-3"><button class="btn pri" data-a="gadd">منح المحدد</button><button class="btn amber" data-a="gall">منح كل الصلاحيات</button></div></div>
  <h2 class="mt-4">الممنوحة حالياً</h2>${groups || '<p class="muted">لا صلاحيات مفوَّضة بعد.</p>'}`;
}
ACT.gsel = d => document.querySelectorAll('.gp').forEach(c => (c.checked = d.v === '1'));
const gbulk = async all => {
  const perms = [...document.querySelectorAll('.gp:checked')].map(c => c.value);
  if (!all && !perms.length) return toast('اختر صلاحية واحدة على الأقل', true);
  const r = await act(() => api('/api/org/grants/bulk', { method: 'POST', body: { user_id: +$('#gu').value, perms, all, unit_id: $('#gun').value ? +$('#gun').value : null, days: +$('#gd').value || 0 } }));
  if (r) { toast(`مُنحت ${r.granted} صلاحية` + (r.skipped.length ? ` · تعذّر ${r.skipped.length}` : '')); if (r.skipped.length) modal(`<ul class="flags">${r.skipped.map(x => `<li><b>${esc(x.label)}</b>: ${esc(x.why)}</li>`).join('')}</ul>`, { title: 'صلاحيات لم تُمنح' }); gr(); }
};
ACT.gadd = () => gbulk(false);
ACT.gall = async () => { if (await ask('منح كل الصلاحيات التي تملكها وتستطيع تفويضها لهذا المستخدم؟', { ok: 'منح الكل' })) gbulk(true); };
ACT.gdel = async d => { await act(() => api('/api/org/grants/' + d.id, { method: 'DELETE' }), 'سُحبت'); gr(); };
ACT.gdelall = async d => { if (!await ask('سحب كل صلاحيات ' + d.n + '؟', { ok: 'سحب الكل', danger: true })) return; await act(() => api('/api/org/grants/user/' + d.id, { method: 'DELETE' }), 'سُحبت كلها'); gr(); };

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
  (a.details || []).forEach(x => info.push(x));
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
  <div class="card"><h2>قوالب الهيكل</h2><p class="muted">قوالب لأنظمة تعليمية عالمية (يمني، خليجي، مصري، أمريكي K-12، بريطاني، IB، فرنسي، ألماني، تركي، هندي، وجامعات ومعاهد وتحفيظ). تختار القالب ثم تحدد الأقسام التي تريدها فقط.</p><p class="mt-3"><button class="btn pri" data-a="uwiz">فتح معالج القوالب</button></p></div>
  <div class="card mt-4"><h2>إضافة جماعية</h2><label for="bP">تحت الوحدة</label><select id="bP"><option value="">الجذر</option>${UN.concat([]).map(x => `<option value="${x.id}">${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select><label for="bN">الأسماء (اسم في كل سطر)</label><textarea id="bN" rows="5"></textarea><p class="mt-3"><button class="btn" data-a="bulk">إضافة</button></p></div>
  <div class="card mt-4"><h2>القبول وتقديم الطلاب</h2><label class="check"><input type="checkbox" id="cO"${s.open ? ' checked' : ''}> فتح باب التقديم للطلاب</label><label for="cD">الوثائق المطلوبة من المتقدم (نص يظهر له)</label><textarea id="cD" rows="3" maxlength="800">${esc(s.required_docs)}</textarea>${fld('cM', 'الحد الأدنى لعدد الوثائق', s.min_docs, 'type="number" min="0" max="10"')}<h3 class="mt-4">حقول نموذج التقديم</h3><p class="muted">لكل حقل: مخفي / اختياري / مطلوب.</p><div class="scroll"><table><tbody>${[...Object.entries(s.base).map(([k, l]) => [k, l, (s.fields[k] ?? 1)]), ...s.catalog.map(c => [c.key, c.label, (s.fields[c.key] ?? 0)])].map(([k, l, v]) => `<tr><td>${esc(l)}</td><td><select data-fk="${esc(k)}"><option value="0"${v == 0 ? ' selected' : ''}>مخفي</option><option value="1"${v == 1 ? ' selected' : ''}>اختياري</option><option value="2"${v == 2 ? ' selected' : ''}>مطلوب</option></select></td></tr>`).join('')}<tr><td>الصورة الشخصية</td><td><select id="cPh"><option value="0"${!s.photo ? ' selected' : ''}>مخفي</option><option value="1"${s.photo == 1 ? ' selected' : ''}>اختياري</option><option value="2"${s.photo == 2 ? ' selected' : ''}>مطلوب</option></select></td></tr></tbody></table></div>
  <label for="cQ">أسئلة إضافية من المؤسسة (سؤال في كل سطر؛ ضع * في أول السطر ليكون إلزامياً)</label><textarea id="cQ" rows="4" maxlength="1500">${esc((s.questions || []).map(q => (q.req ? '*' : '') + q.q).join('\n'))}</textarea><p class="mt-3"><button class="btn pri" data-a="csave">حفظ</button></p></div>
  <div class="card mt-4"><h2>الأعوام والفصول</h2>${fld('tN', 'الاسم (مثال: 2026/2027)')}<label for="tK">النوع</label><select id="tK"><option value="year">عام دراسي</option><option value="term">فصل</option></select>${fld('tS', 'البداية', '', 'type="date"')}${fld('tE', 'النهاية', '', 'type="date"')}<p class="mt-3"><button class="btn" data-a="tadd">إضافة</button></p>
  <div class="scroll mt-3">${tableHtml(['الاسم', 'النوع', 'من', 'إلى', ''], tm.rows.map(x => [esc(x.name), x.kind === 'year' ? 'عام' : 'فصل', x.starts, x.ends, x.current ? 'الحالي' : `<button class="btn sm" data-a="tcur" data-id="${x.id}">تعيين كحالي</button>`]), true)}</div></div>`;
}
ACT.bulk = async () => { const names = $('#bN').value.split('\n').map(x => x.trim()).filter(Boolean); const p = UN.find(x => String(x.id) === $('#bP').value); const kinds = (TREE[O.institution.type] || {})[p ? p.kind : ''] || []; if (!kinds.length || !names.length) return toast('اختر وحدة وأسماء', true); const r = await act(() => api('/api/org/units/bulk', { method: 'POST', body: { parent_id: p ? p.id : null, kind: kinds[0], names } })); if (r) { toast(`أُضيف ${r.created}`); UN = []; } };
ACT.csave = async () => { await act(() => api('/api/org/admissions/settings', { method: 'PUT', body: { open: $('#cO').checked, required_docs: $('#cD').value, min_docs: +$('#cM').value || 0, photo: +$('#cPh').value, fields: Object.fromEntries([...document.querySelectorAll('[data-fk]')].map(e => [e.dataset.fk, +e.value])), questions: $('#cQ').value.split('\n').map(x => x.trim()).filter(Boolean).map(x => ({ q: x.replace(/^\*/, '').trim(), req: x.startsWith('*') })) } }), 'حُفظ'); };
ACT.tadd = async () => { const r = await act(() => api('/api/org/terms', { method: 'POST', body: { name: $('#tN').value, kind: $('#tK').value, starts: $('#tS').value, ends: $('#tE').value } }), 'أُضيف'); if (r) cf(); };
ACT.tcur = async d => { await act(() => api(`/api/org/terms/${d.id}/current`, { method: 'PUT' }), 'عُيّن'); cf(); };

/* ───── أدوات المعلم: الطلاب، التحضير، الاختبارات، المحتوى (كما في الفصل الدراسي) ───── */
let TU = 0;
const unitSel = (id = 'tu') => { if (!TU || !UN.some(x => x.id === TU)) TU = UN[0] ? UN[0].id : 0;
  return UN.length ? `<label for="${id}">الفصل / الوحدة</label><select id="${id}">${UN.map(x => `<option value="${x.id}"${x.id === TU ? ' selected' : ''}>${'— '.repeat(Math.max(0, x.path.split('/').length - 3))}${esc(x.kind_label + ': ' + x.name)}</option>`).join('')}</select>` : ''; };
const noUnits = () => `<div class="card"><p class="muted">لم تُسنَد إليك أي وحدة بعد. اطلب من مدير المؤسسة إضافتك إلى فصل/وحدة أو منحك الصلاحية عليها.</p></div>`;
const pickUnit = reload => { const e = $('#tu'); if (e) e.onchange = () => { TU = +e.value; reload(); }; };
const SDATE = () => new Date().toISOString().slice(0, 10);
async function rs() {
  if (!UN.length) return (view().innerHTML = `<div class="page-head"><h1>طلاب فصلي</h1></div>` + noUnits());
  unitSel();
  const r = await api('/api/teach/roster?unit_id=' + TU);
  view().innerHTML = `<div class="page-head"><h1>طلاب فصلي</h1><button class="btn" data-a="rsprint">طباعة الكشف</button></div><div class="card">${unitSel()}<p class="muted mt-2">${r.rows.length} طالب في «${esc(r.unit.name)}» وما تحته.</p>
  <div class="scroll">${tableHtml(['#', 'الاسم', 'اسم المستخدم'], r.rows.map((x, i) => [String(i + 1), esc(x.name), `<span class="ltr">${esc(x.username)}</span>`]), true)}</div></div>`;
  pickUnit(rs); window.__rs = r;
}
ACT.rsprint = () => { const r = window.__rs; printDoc('كشف طلاب ' + r.unit.name, tableHtml(['#', 'الاسم', 'اسم المستخدم'], r.rows.map((x, i) => [String(i + 1), esc(x.name), esc(x.username)]), true), O.institution.brand); };
const ATS = [['present', 'حاضر'], ['absent', 'غائب'], ['late', 'متأخر'], ['excused', 'بعذر']];
async function att() {
  if (!UN.length) return (view().innerHTML = `<div class="page-head"><h1>التحضير</h1></div>` + noUnits());
  unitSel();
  const day = ($('#ad_') && $('#ad_').value) || SDATE();
  const r = await api(`/api/teach/attendance?unit_id=${TU}&day=${day}`);
  const row = x => `<tr data-id="${x.id}"><td>${esc(x.name)}</td><td class="seg">${ATS.map(([k, v]) => `<label class="check"><input type="radio" name="s${x.id}" value="${k}"${(x.status || '') === k ? ' checked' : ''}> ${v}</label>`).join('')}</td><td><input class="an" maxlength="200" value="${esc(x.note)}" aria-label="ملاحظة ${esc(x.name)}"></td></tr>`;
  view().innerHTML = `<div class="page-head"><h1>التحضير</h1><button class="btn" data-a="attsum">ملخص الحضور</button></div><div class="card"><div class="row"><div class="grow">${unitSel()}</div><div>${fld('ad_', 'التاريخ', day, 'type="date"')}</div></div>
  <p class="muted mt-2">${r.taken ? 'سبق تحضير هذا اليوم — التعديل يستبدل القيم.' : 'لم يُحضَّر هذا اليوم بعد.'}</p><div class="row mt-2"><button class="btn sm" data-a="attall" data-v="present">الكل حاضر</button><button class="btn sm" data-a="attall" data-v="absent">الكل غائب</button><button class="btn sm pri" data-a="onopen">فتح التحضير عبر الإنترنت</button></div>
  <div class="scroll"><table class="tbl"><thead><tr><th>الطالب</th><th>الحالة</th><th>ملاحظة</th></tr></thead><tbody id="attb">${r.rows.map(row).join('') || '<tr><td colspan="3" class="muted">لا طلاب في هذه الوحدة</td></tr>'}</tbody></table></div>
  <p class="mt-3"><button class="btn pri" data-a="attsave">حفظ التحضير</button></p></div>`;
  pickUnit(att); $('#ad_').onchange = att;
}
ACT.attall = d => document.querySelectorAll(`#attb input[value="${d.v}"]`).forEach(i => (i.checked = true));
ACT.attsave = async () => {
  const rows = [...document.querySelectorAll('#attb tr[data-id]')].map(tr => { const c = tr.querySelector('input[type=radio]:checked'); return c ? { student_id: +tr.dataset.id, status: c.value, note: tr.querySelector('.an').value } : null; }).filter(Boolean);
  if (!rows.length) return toast('حدّد حالة طالب واحد على الأقل', true);
  const r = await act(() => api('/api/teach/attendance', { method: 'POST', body: { unit_id: TU, day: $('#ad_').value, rows } }), 'تم حفظ التحضير'); if (r) att();
};
ACT.attsum = async () => {
  const r = await api(`/api/teach/attendance/summary?unit_id=${TU}`);
  const body = tableHtml(['الطالب', 'حاضر', 'غائب', 'متأخر', 'بعذر', 'نسبة الحضور'], r.rows.map(x => [esc(x.name), x.present, x.absent, x.late, x.excused, x.rate == null ? '—' : x.rate + '%']), true);
  const m = modal(`<p class="muted">عدد أيام التحضير: ${r.days}</p><div class="scroll">${body}</div><p class="mt-3"><button class="btn" id="spr">طباعة</button></p>`, { title: 'ملخص الحضور' });
  m.classList.add('wide'); m.querySelector('#spr').onclick = () => printDoc('ملخص الحضور', body, O.institution.brand);
};
const AK = { quiz: 'اختبار قصير', homework: 'واجب', midterm: 'نصفي', final: 'نهائي', activity: 'نشاط', oral: 'شفهي' };
async function ex() {
  if (!UN.length) return (view().innerHTML = `<div class="page-head"><h1>الاختبارات والدرجات</h1></div>` + noUnits());
  unitSel();
  const r = await api('/api/teach/assessments?unit_id=' + TU);
  view().innerHTML = `<div class="page-head"><h1>الاختبارات والدرجات</h1><div class="row"><button class="btn" data-a="onpanel">كويز أونلاين</button><button class="btn" data-a="gbook">سجل الدرجات</button><button class="btn pri" data-a="anew">+ اختبار/واجب</button></div></div>
  <div class="card">${unitSel()}<div class="scroll">${tableHtml(['العنوان', 'النوع', 'التاريخ', 'العظمى', 'رُصد', 'نشر للطلاب', ''], r.rows.map(a => [esc(a.title), AK[a.kind] || a.kind, esc(a.date), a.max, a.graded, a.published ? 'منشور' : 'مخفي',
    `<button class="btn sm" data-a="agr" data-id="${a.id}">رصد الدرجات</button> <button class="btn sm" data-a="apub" data-id="${a.id}" data-v="${a.published ? 0 : 1}">${a.published ? 'إخفاء' : 'نشر'}</button> <button class="btn sm danger" data-a="adel" data-id="${a.id}">حذف</button>`]), true)}</div></div>`;
  pickUnit(ex);
}
ACT.anew = () => {
  const m = modal(`${fld('at_', 'العنوان')}<div class="row"><div class="grow"><label for="ak_">النوع</label><select id="ak_">${opts(Object.entries(AK), 'quiz')}</select></div><div class="grow">${fld('am_', 'الدرجة العظمى', '100', 'type="number" min="1" max="1000" step="any"')}</div></div>
  <div class="row"><div class="grow">${fld('aw_', 'الوزن % (اختياري)', '0', 'type="number" min="0" max="100" step="any"')}</div><div class="grow">${fld('ae_', 'التاريخ', SDATE(), 'type="date"')}</div></div><p class="mt-3"><button class="btn pri" id="asv">إنشاء</button></p>`, { title: 'اختبار / واجب جديد' });
  m.querySelector('#asv').onclick = async () => { const r = await act(() => api('/api/teach/assessments', { method: 'POST', body: { unit_id: TU, title: $('#at_').value, kind: $('#ak_').value, max_score: +$('#am_').value, weight: +$('#aw_').value, on_date: $('#ae_').value } }), 'تم'); if (r) { m.close(); ex(); } };
};
ACT.adel = async d => { if (!await ask('حذف الاختبار وكل درجاته؟', { ok: 'حذف', danger: true })) return; const r = await act(() => api('/api/teach/assessments/' + d.id, { method: 'DELETE' }), 'تم'); if (r) ex(); };
ACT.apub = async d => { const r = await act(() => api('/api/teach/assessments/' + d.id, { method: 'PUT', body: { published: d.v === '1' } }), d.v === '1' ? 'نُشرت الدرجات للطلاب' : 'أُخفيت'); if (r) ex(); };
ACT.agr = async d => {
  const r = await api(`/api/teach/assessments/${d.id}/grades`);
  const m = modal(`<p class="muted">الدرجة العظمى: <b>${r.max}</b> (اترك الخانة فارغة لمن لم يُختبر)</p><div class="scroll"><table class="tbl"><thead><tr><th>الطالب</th><th>الدرجة</th><th>ملاحظة</th></tr></thead><tbody id="gb">${r.rows.map(x => `<tr data-id="${x.id}"><td>${esc(x.name)}</td><td><input class="gs" type="number" min="0" max="${r.max}" step="any" value="${x.score == null ? '' : x.score}" aria-label="درجة ${esc(x.name)}"></td><td><input class="gn" maxlength="200" value="${esc(x.note)}"></td></tr>`).join('')}</tbody></table></div>
  <p class="mt-3"><button class="btn pri" id="gsv">حفظ الدرجات</button></p>`, { title: r.title });
  m.classList.add('wide');
  m.querySelector('#gsv').onclick = async () => { const rows = [...m.querySelectorAll('#gb tr')].map(tr => ({ student_id: +tr.dataset.id, score: tr.querySelector('.gs').value === '' ? null : +tr.querySelector('.gs').value, note: tr.querySelector('.gn').value }));
    const x = await act(() => api(`/api/teach/assessments/${d.id}/grades`, { method: 'POST', body: { rows } }), 'تم حفظ الدرجات'); if (x) { m.close(); ex(); } };
};
ACT.gbook = async () => {
  const r = await api('/api/teach/gradebook?unit_id=' + TU);
  const body = tableHtml(['الطالب', ...r.assessments.map(a => `${esc(a.title)} (${a.max})`), 'النسبة'], r.rows.map(x => [esc(x.name), ...x.scores.map(v => v == null ? '—' : v), x.percent == null ? '—' : x.percent + '%']), true);
  const m = modal(`<div class="scroll">${body}</div><p class="mt-3"><button class="btn" id="gpr">طباعة</button></p>`, { title: 'سجل الدرجات' });
  m.classList.add('wide'); m.querySelector('#gpr').onclick = () => printDoc('سجل الدرجات', body, O.institution.brand);
};
const PK = { notice: 'إعلان', lesson: 'درس', homework: 'واجب', link: 'رابط' };
async function ct() {
  if (!UN.length) return (view().innerHTML = `<div class="page-head"><h1>المحتوى والتعاميم</h1></div>` + noUnits());
  unitSel();
  const r = await api('/api/teach/posts?unit_id=' + TU);
  view().innerHTML = `<div class="page-head"><h1>المحتوى والتعاميم</h1><button class="btn pri" data-a="pnew">+ جديد</button></div><div class="card">${unitSel()}<ul class="flags">${r.rows.map(p => `<li><b>${esc(p.title)}</b> <small>${PK[p.kind] || ''} · ${esc(p.at)}</small><br>${esc(p.body)}${p.url ? `<br><button class="btn sm" data-a="olink" data-u="${esc(p.url)}" data-t="${esc(p.title)}">فتح الرابط</button>` : ''} <button class="btn sm danger" data-a="pdel" data-id="${p.id}">حذف</button></li>`).join('') || '<li class="muted">لا محتوى بعد</li>'}</ul></div>`;
  pickUnit(ct);
}
ACT.pnew = () => {
  const m = modal(`<label for="pk_">النوع</label><select id="pk_">${opts(Object.entries(PK), 'notice')}</select>${fld('pt_', 'العنوان')}<label for="pb_">النص</label><textarea id="pb_" rows="4" maxlength="4000"></textarea>${fld('pu_', 'رابط (اختياري: Zoom، Drive، Discord، يوتيوب…)', '', 'type="url" dir="ltr"')}<p class="mt-3"><button class="btn pri" id="psv">نشر للطلاب</button></p>`, { title: 'محتوى جديد' });
  m.querySelector('#psv').onclick = async () => { const r = await act(() => api('/api/teach/posts', { method: 'POST', body: { unit_id: TU, kind: $('#pk_').value, title: $('#pt_').value, body: $('#pb_').value, url: $('#pu_').value } }), 'نُشر'); if (r) { m.close(); ct(); } };
};
ACT.pdel = async d => { if (!await ask('حذف المنشور؟', { ok: 'حذف', danger: true })) return; const r = await act(() => api('/api/teach/posts/' + d.id, { method: 'DELETE' }), 'تم'); if (r) ct(); };

/* ───── التحضير والكويز عبر الإنترنت (نفس فكرة المعيد/الدكتور الفردي) ───── */
let ONT = 0;
ACT.onopen = () => {
  const m = modal(`<p class="muted">يفتح بوابة تحضير يراها طلاب هذه الوحدة في صفحتهم فقط، وتُرحَّل النتيجة تلقائياً إلى سجل اليوم عند الإغلاق.</p>
  <div class="row"><div class="grow">${fld('om', 'مدة البوابة (دقائق)', '10', 'type="number" min="1" max="240"')}</div><div class="grow">${fld('ol', 'يُعدّ متأخراً بعد (دقائق، 0 = بدون)', '0', 'type="number" min="0" max="240"')}</div></div>
  <label class="check"><input type="checkbox" id="oc"> اشتراط رمز متغيّر (تقرؤه من شاشتك للطلاب الحاضرين)</label><p class="mt-3"><button class="btn pri" id="osv">فتح البوابة</button></p>`, { title: 'فتح التحضير عبر الإنترنت' });
  m.querySelector('#osv').onclick = async () => { const r = await act(() => api('/api/teach/online/open', { method: 'POST', body: { unit_id: TU, minutes: +$('#om').value || 10, late_after: +$('#ol').value || 0, req_code: $('#oc').checked } }), 'فُتحت البوابة'); if (r) { m.close(); ACT.onpanel(); } };
};
ACT.onpanel = async () => {
  let m;
  const draw = async () => {
    let r; try { r = await api('/api/teach/online/live?unit_id=' + TU); } catch (e) { return; }
    const s = r.session;
    const qz = (r.quizzes || []).map(q => `<li><b>${esc(q.title)}</b> <small>${q.questions} سؤال · ${q.minutes} د · سلّم ${q.submitted}</small> ${q.active ? '<span class="badge">يعمل الآن</span>' : ''}
      <button class="btn sm" data-a="oqact" data-id="${q.id}" data-v="${q.active ? 'stop' : 'start'}">${q.active ? 'إيقاف' : 'بدء'}</button> <button class="btn sm" data-a="oqres" data-id="${q.id}">النتائج</button> <button class="btn sm" data-a="oqgr" data-id="${q.id}">ترحيل للدرجات</button> <button class="btn sm danger" data-a="oqdel" data-id="${q.id}">حذف</button></li>`).join('');
    const html = `${s ? `<div class="kpis"><div class="kpi"><b>${s.open ? Math.floor(s.remaining / 60) + ':' + String(s.remaining % 60).padStart(2, '0') : 'مغلقة'}</b><span>البوابة</span></div><div class="kpi"><b>${r.present.length}/${r.eligible}</b><span>حضروا</span></div>${r.code ? `<div class="kpi"><b class="ltr">${esc(r.code.code)}</b><span>الرمز (${r.code.left} ث)</span></div>` : ''}</div>
      <div class="row mt-2">${s.open ? '<button class="btn sm" data-a="onext">+5 دقائق</button><button class="btn sm danger" data-a="oclose">إغلاق وترحيل للسجل</button>' : '<button class="btn sm pri" data-a="onopen">فتح من جديد</button><button class="btn sm" data-a="oclose">ترحيل النتيجة للسجل</button>'}</div>
      <h3 class="mt-3">لم يحضروا (${r.missing.length})</h3><ul class="flags">${r.missing.map(x => `<li>${esc(x.name)} <button class="btn sm" data-a="omk" data-id="${x.id}" data-v="present">حاضر</button> <button class="btn sm" data-a="omk" data-id="${x.id}" data-v="excused">بعذر</button></li>`).join('') || '<li class="muted">الجميع حضر</li>'}</ul>
      <h3 class="mt-3">حضروا</h3><ul class="flags">${r.present.map(x => `<li>${esc(x.name)} <small>${esc(x.status)} · ${esc(x.at)}</small></li>`).join('') || '<li class="muted">لا أحد بعد</li>'}</ul>` : '<p class="muted">لا توجد بوابة لهذه الوحدة بعد.</p><p><button class="btn pri" data-a="onopen">فتح التحضير عبر الإنترنت</button></p>'}
      <h3 class="mt-3">الكويزات</h3><ul class="flags">${qz || '<li class="muted">لا كويزات</li>'}</ul><p><button class="btn" data-a="oqnew">+ كويز جديد</button></p>`;
    const box = document.getElementById('onbox'); if (box) box.innerHTML = html;
  };
  ONT = Date.now();
  m = modal('<div id="onbox"><p class="muted">جارٍ التحميل…</p></div>', { title: 'التحضير والكويز عبر الإنترنت' }); m.classList.add('wide');
  const my = ONT, tm = setInterval(() => { if (!document.getElementById('onbox') || my !== ONT) return clearInterval(tm); if (!document.hidden) draw(); }, 4000);
  m.addEventListener('close', () => clearInterval(tm)); window.__ondraw = draw; draw();
};
const onSid = async () => (await api('/api/teach/online/live?unit_id=' + TU)).session;
ACT.onext = async () => { const s = await onSid(); await act(() => api(`/api/teach/online/${s.id}/extend`, { method: 'POST', body: { minutes: 5 } }), 'مُدِّدت'); window.__ondraw(); };
ACT.oclose = async () => { const s = await onSid(); const r = await act(() => api(`/api/teach/online/${s.id}/close`, { method: 'POST' })); if (r) { toast(`أُغلقت ورُحِّل ${r.saved} طالب إلى سجل التحضير`); window.__ondraw(); } };
ACT.omk = async d => { const s = await onSid(); await act(() => api(`/api/teach/online/${s.id}/mark?student_id=${d.id}&status=${d.v}`, { method: 'POST' })); window.__ondraw(); };
ACT.oqnew = () => {
  const m = modal(`${fld('qt_', 'عنوان الكويز')}${fld('qm_', 'المدة (دقائق)', '10', 'type="number" min="1" max="240"')}
  <label for="qx_">الأسئلة (الصق نصاً: سؤال، ثم الخيارات أ) ب) ج) د)، ثم «الإجابة: ب»)</label><textarea id="qx_" rows="8"></textarea>
  <label for="qf_">أو ارفع ملف (Word / PDF / نص)</label><input id="qf_" type="file" accept=".docx,.pdf,.txt"><p class="mt-3"><button class="btn pri" id="qsv">إنشاء الكويز</button></p>`, { title: 'كويز جديد' });
  m.querySelector('#qsv').onclick = async () => {
    const fd = new FormData(); fd.append('unit_id', TU); fd.append('title', $('#qt_').value); fd.append('minutes', $('#qm_').value || 10); fd.append('text', $('#qx_').value); if ($('#qf_').files[0]) fd.append('file', $('#qf_').files[0]);
    const r = await act(() => api('/api/teach/online/quiz', { method: 'POST', form: fd }), 'أُنشئ الكويز'); if (r) { m.close(); window.__ondraw && window.__ondraw(); }
  };
};
ACT.oqact = async d => { await act(() => api(`/api/teach/online/quiz/${d.id}/${d.v}`, { method: 'POST' }), d.v === 'start' ? 'بدأ الكويز لطلاب الوحدة' : 'أُوقف'); window.__ondraw(); };
ACT.oqdel = async d => { if (!await ask('حذف الكويز ونتائجه؟', { ok: 'حذف', danger: true })) return; await act(() => api('/api/teach/online/quiz/' + d.id, { method: 'DELETE' }), 'تم'); window.__ondraw(); };
ACT.oqgr = async d => { const r = await act(() => api(`/api/teach/online/quiz/${d.id}/to-grades`, { method: 'POST' }), 'رُحِّلت إلى سجل الدرجات (غير منشورة حتى تنشرها)'); if (r) ex(); };
ACT.oqres = async d => {
  const r = await api(`/api/teach/online/quiz/${d.id}/results`);
  const body = tableHtml(['الطالب', 'الدرجة', 'النسبة'], r.rows.map(x => [esc(x.name) + (x.invalid ? ' (مُبطَل)' : ''), `${x.score}/${x.total}`, x.percent + '%']), true);
  const m = modal(`<div class="scroll">${body}</div><p class="mt-3"><button class="btn" id="qpr">طباعة</button></p>`, { title: r.title }); m.querySelector('#qpr').onclick = () => printDoc(r.title, body, O.institution.brand);
};

(async function boot() {
  let un0;
  try { [ME, O, un0] = await Promise.all([api('/api/me'), api('/api/org/me').catch(() => null), api('/api/org/units').catch(() => ({ rows: [] }))]); } catch (e) { return; }
  mustChange(ME);
  if (!ME.institution_id || !O) return (location.href = ME.home || '/admin');
  UN = un0.rows;
  shell({ items: tabs().map(t => ({ id: t[0], t: t[1], i: t[2] })), who: `<b>${esc(ME.name)}</b>${esc(O.role_label)}`, status: false });
  applyBrand(O.institution.brand);
  go(location.hash.slice(1) && tabs().some(t => t[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'ov');
})();
