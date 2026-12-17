/* تبويب «تواصل الطلاب» للمعيد: الإعدادات، صندوق محادثات الطلاب الخاصة معه، البلاغات، والمجموعات (بيانات وصفية فقط). */
const SOC_ST = { new: 'جديدة', replying: 'قيد الرد', answered: 'تم الرد', closed: 'مغلقة' };
let SOC = { tab: 'inbox', filter: '', open: 0, poll: null };
const socAt = iso => { const d = new Date(iso); return isNaN(d) ? '' : d.toLocaleString('ar', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };
VIEWS.soc = async () => {
  if (SOC.poll) { clearInterval(SOC.poll); SOC.poll = null; }
  const st = await api('/api/social/admin/stats').catch(() => ({ friends: 0, groups: 0, messages_7d: 0, open_reports: 0 }));
  html(`<div class="page-head"><h1>تواصل الطلاب</h1><span class="muted">${st.friends} صداقة • ${st.groups} مجموعة • ${st.messages_7d} رسالة آخر 7 أيام</span></div>
  <div class="sca-fil" role="tablist">${[['inbox', 'محادثات الطلاب معي'], ['reports', `البلاغات${st.open_reports ? ' (' + st.open_reports + ')' : ''}`], ['groups', 'المجموعات'], ['set', 'الإعدادات']].map(t => `<button class="btn sm ${SOC.tab === t[0] ? 'pri' : ''}" role="tab" aria-selected="${SOC.tab === t[0]}" data-a="soctab" data-t="${t[0]}">${t[1]}</button>`).join('')}</div>
  <div id="socb" aria-live="polite">جارٍ التحميل…</div>`);
  await ({ inbox: socInbox, reports: socReports, groups: socGroups, set: socSettings }[SOC.tab])();
};
ACT.soctab = d => { SOC.tab = d.t; SOC.open = 0; go('soc'); };

async function socInbox() {
  const r = await api('/api/social/teacher/inbox' + (SOC.filter === 'arch' ? '?archived=1' : SOC.filter ? '?status=' + SOC.filter : ''));
  $('#socb').innerHTML = `<div class="sca-fil">${[['', 'الكل'], ['new', 'جديدة'], ['replying', 'قيد الرد'], ['answered', 'تم الرد'], ['closed', 'مغلقة'], ['arch', 'الأرشيف']].map(f => `<button class="btn sm ${SOC.filter === f[0] ? 'pri' : ''}" data-a="socfil" data-f="${f[0]}">${f[1]}</button>`).join('')}</div>
  <div class="sca-grid"><div>${r.items.length ? r.items.map(c => `<div class="sca-th ${c.unread ? 'unread' : ''}"><div><b>${esc(c.student.name)}</b> <small class="muted" dir="ltr">@${esc(c.student.username)}${c.student.batch ? ' • ' + esc(c.student.batch) : ''}</small><br><span class="muted">${esc(c.last || '—')}</span><br><small>${esc(c.status_ar)} • ${esc(socAt(c.at))}${c.unread ? ' • <b>' + c.unread + ' جديدة</b>' : ''}</small></div><button class="btn sm pri" data-a="socopen" data-id="${c.id}" data-n="${esc(c.student.name)}">فتح</button></div>`).join('') : '<p class="muted">لا محادثات في هذا القسم.</p>'}</div>
  <div id="socth" class="card" ${SOC.open ? '' : 'hidden'}></div></div>`;
  if (SOC.open) socThread(SOC.open, SOC.name);
}
ACT.socfil = d => { SOC.filter = d.f; SOC.open = 0; go('soc'); };
ACT.socopen = d => { SOC.open = +d.id; SOC.name = d.n; socThread(SOC.open, SOC.name); };
async function socThread(id, name) {
  const box = $('#socth'); box.hidden = false;
  const draw = async (after) => {
    const r = await api(`/api/social/chats/${id}/messages` + (after ? '?after=' + after : '?limit=60'));
    const list = $('#socmsgs');
    if (!list) return r;
    r.items.forEach(m => { if (list.querySelector(`[data-id="${m.id}"]`)) return; const b = document.createElement('div'); b.className = 'sc-m' + (m.mine || m.name === ME.name ? ' mine' : ''); b.dataset.id = m.id; b.style.maxWidth = '92%'; b.style.marginBlock = '6px'; if (m.mine) b.style.marginInlineStart = 'auto';
      const t = document.createElement('div'); t.className = 'sc-t'; t.textContent = m.deleted ? 'تم حذف هذه الرسالة' : m.body; b.appendChild(t);
      const f = document.createElement('div'); f.className = 'sc-f'; f.textContent = socAt(m.at); if (!m.deleted) { const x = document.createElement('button'); x.className = 'sc-lnk'; x.type = 'button'; x.textContent = 'حذف'; x.onclick = async () => { if (await ask('حذف هذه الرسالة؟', { danger: true })) { await act(() => api(`/api/social/messages/${m.id}`, { method: 'DELETE' }), 'تم الحذف'); b.querySelector('.sc-t').textContent = 'تم حذف هذه الرسالة'; x.remove(); } }; f.appendChild(x); } b.appendChild(f); list.appendChild(b); list.dataset.last = Math.max(+list.dataset.last || 0, m.id); });
    if (!after || r.items.length) list.scrollTop = list.scrollHeight;
    return r;
  };
  box.innerHTML = `<h2>${esc(name || 'الطالب')}</h2><div class="row"><label for="socst" class="muted">الحالة</label><select id="socst">${Object.entries(SOC_ST).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select><button class="btn sm" data-a="socarch" data-id="${id}">${SOC.filter === 'arch' ? 'إلغاء الأرشفة' : 'أرشفة'}</button></div>
  <div id="socmsgs" class="sc-msgs" style="max-height:340px;min-height:160px" role="log"></div>
  <form id="socf" class="sc-comp" style="border:0;padding:8px 0"><textarea id="soct" rows="2" maxlength="1000" aria-label="ردّ على الطالب" placeholder="اكتب ردك…"></textarea><button class="btn pri" type="submit">إرسال</button></form>`;
  const r = await draw(0); $('#socst').value = r.chat.status || 'new';
  api(`/api/social/chats/${id}/read`, { method: 'POST', body: { upto: +$('#socmsgs').dataset.last || 0 } }).catch(() => {});
  $('#socst').onchange = e => act(() => api(`/api/social/teacher/${id}/status`, { method: 'POST', body: { status: e.target.value } }), 'تم تحديث الحالة');
  $('#socf').onsubmit = async e => { e.preventDefault(); const t = $('#soct').value.trim(); if (!t) return; const b = e.target.querySelector('button'); b.disabled = true; const ok = await act(() => api(`/api/social/chats/${id}/messages`, { method: 'POST', body: { body: t, client_id: Date.now().toString(36) + Math.random().toString(36).slice(2, 7) } })); b.disabled = false; if (ok) { $('#soct').value = ''; $('#socst').value = 'answered'; await draw(+$('#socmsgs').dataset.last || 0); } };
  if (SOC.poll) clearInterval(SOC.poll);
  SOC.poll = setInterval(() => { if (!document.hidden && $('#socmsgs')) draw(+$('#socmsgs').dataset.last || 0).then(r => { if (r && r.items.length) api(`/api/social/chats/${id}/read`, { method: 'POST', body: { upto: +$('#socmsgs').dataset.last } }).catch(() => {}); }).catch(() => {}); else if (!$('#socmsgs')) { clearInterval(SOC.poll); SOC.poll = null; } }, 5000);
}
ACT.socarch = async d => { if (await act(() => api(`/api/social/teacher/${d.id}/status`, { method: 'POST', body: { archived: SOC.filter === 'arch' ? 0 : 1 } }), 'تم')) { SOC.open = 0; go('soc'); } };

async function socReports() {
  const r = await api('/api/social/admin/reports?status=open');
  $('#socb').innerHTML = r.items.length ? `<p class="muted">تظهر هنا الرسائل المُبلَّغ عنها فقط، ويُسجَّل اطلاعك عليها. محتوى المحادثات الخاصة والمجموعات الأخرى غير متاح لك.</p>` + r.items.map(b => `<div class="card mt-2"><b>${{ message: 'رسالة', user: 'مستخدم', group: 'مجموعة' }[b.kind]}</b> • بلّغ: ${esc(b.reporter)} • <small class="muted">${esc(socAt(b.at))}</small>
    <p>السبب: ${esc(b.reason || '—')}</p>${b.kind === 'message' ? `<blockquote class="note">${esc(b.sender)}: ${esc(b.text)}</blockquote>` : ''}${b.kind === 'user' ? `<p>المبلَّغ عنه: ${esc(b.sender)}</p>` : ''}${b.chat ? `<small class="muted">المحادثة: ${esc(b.chat)}</small>` : ''}
    <div class="row mt-2">${b.kind === 'message' ? `<button class="btn sm danger" data-a="socrep" data-id="${b.id}" data-x="delete_message">حذف الرسالة</button>` : ''}${b.kind === 'group' ? `<button class="btn sm danger" data-a="socrep" data-id="${b.id}" data-x="disable_group">تعطيل المجموعة</button>` : ''}<button class="btn sm" data-a="socrep" data-id="${b.id}" data-x="resolve">تمت المعالجة</button><button class="btn sm" data-a="socrep" data-id="${b.id}" data-x="dismiss">تجاهل</button></div></div>`).join('') : '<p class="muted">لا بلاغات مفتوحة.</p>';
}
ACT.socrep = async d => { if (d.x !== 'dismiss' && d.x !== 'resolve' && !(await ask('تأكيد الإجراء؟', { danger: true }))) return; if (await act(() => api(`/api/social/admin/reports/${d.id}`, { method: 'POST', body: { action: d.x } }), 'تم')) go('soc'); };

async function socGroups() {
  const r = await api('/api/social/admin/groups');
  $('#socb').innerHTML = `<p class="muted">قائمة وصفية للمجموعات (الاسم والعدد والمالك). لا تُعرض رسائلها؛ تُفتح فقط عبر بلاغ.</p>` + (r.items.length ? `<div class="scroll">${tableHtml(['المجموعة', 'الخصوصية', 'الأعضاء', 'المالك', 'الحالة', ''], r.items.map(g => [esc(g.title), { public: 'عامة', invite: 'بالدعوة', private: 'خاصة' }[g.privacy], g.members, esc(g.owner), g.disabled ? 'معطّلة' : 'نشطة', `<button class="btn sm ${g.disabled ? '' : 'danger'}" data-a="socgd" data-id="${g.id}" data-d="${g.disabled ? 0 : 1}">${g.disabled ? 'تفعيل' : 'تعطيل'}</button>`]), true)}</div>` : '<p class="muted">لا مجموعات.</p>');
}
ACT.socgd = async d => { if (await act(() => api(`/api/social/admin/groups/${d.id}/disable`, { method: 'POST', body: { disabled: d.d === '1' } }), 'تم')) go('soc'); };

async function socSettings() {
  const s = await api('/api/admin/settings'), ck = (k, t) => `<label class="pf-ck"><input type="checkbox" id="s_${k}" ${s[k] === '1' ? 'checked' : ''}> ${t}</label>`, nm = (k, t, lo, hi) => `<label for="s_${k}">${t}</label><input id="s_${k}" type="number" min="${lo}" max="${hi}" value="${esc(s[k])}">`,
    sel = (k, t, o) => `<label for="s_${k}">${t}</label><select id="s_${k}">${o.map(x => `<option value="${x[0]}" ${s[k] === x[0] ? 'selected' : ''}>${x[1]}</option>`).join('')}</select>`;
  $('#socb').innerHTML = `<div class="dual"><section class="card"><h2>التشغيل</h2>${ck('social_enabled', 'تفعيل التواصل لطلابي (بحث الزملاء، الصداقة، المحادثات، المجموعات)')}${ck('social_dm', 'السماح بالمحادثات الخاصة بين الأصدقاء')}
    ${nm('social_req_per_hour', 'حد طلبات الصداقة لكل طالب في الساعة', 1, 200)}${nm('social_msg_per_min', 'حد الرسائل لكل طالب في الدقيقة', 1, 120)}${nm('social_msg_max', 'أقصى طول للرسالة (حرف)', 100, 4000)}</section>
  <section class="card"><h2>المجموعات والمجتمع</h2>${sel('social_group_create', 'من يستطيع إنشاء مجموعة', [['none', 'المعيد فقط (الطلاب لا ينشئون)'], ['teachers', 'المعيد فقط'], ['students', 'الطلاب أيضاً']])}${nm('social_max_groups', 'أقصى عدد مجموعات ينشئها الطالب', 1, 50)}${nm('social_group_members', 'أقصى عدد أعضاء للمجموعة', 2, 500)}
    ${ck('social_community', 'تفعيل «المجتمع» المفتوح لكل طلابي')}${ck('social_community_post', 'السماح للطلاب بالنشر في المجتمع (إن أُلغي: القراءة فقط)')}</section>
  <section class="card"><h2>التواصل الخاص معي</h2>${sel('social_teacher_chat', 'مراسلة الطلاب لي', [['closed', 'مغلقة'], ['open', 'مفتوحة دائماً'], ['hours', 'في أوقات محددة']])}
    <label for="s_social_teacher_hours">الأوقات (مثال: 09:00-12:00,16:00-20:00)</label><input id="s_social_teacher_hours" dir="ltr" value="${esc(s.social_teacher_hours)}" placeholder="09:00-17:00"><p class="muted">التوقيت حسب فرق التوقيت في «الإعدادات».</p></section></div>
  <button class="btn pri mt-3" data-a="socsave">حفظ الإعدادات</button>`;
}
ACT.socsave = async () => {
  const b = {}; ['social_enabled', 'social_dm', 'social_community', 'social_community_post'].forEach(k => { b[k] = $('#s_' + k).checked ? '1' : '0'; });
  ['social_req_per_hour', 'social_msg_per_min', 'social_msg_max', 'social_group_create', 'social_max_groups', 'social_group_members', 'social_teacher_chat', 'social_teacher_hours'].forEach(k => { b[k] = $('#s_' + k).value; });
  await act(() => api('/api/admin/settings', { method: 'PUT', body: b }), 'تم حفظ الإعدادات');
};
