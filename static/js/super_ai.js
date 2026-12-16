/* لوحة إدارة مساعد المنصة (مدير النظام فقط): نظرة عامة، التحكم، إدارة المعرفة، معاينة الاسترجاع، مراجعة الجودة.
   لا تعرض محادثات المستخدمين الخاصة؛ فقط ما أبلغ عنه أصحابها، وأسئلة بلا إجابة مجمّعة بلا هوية. كل وصول مسجّل على الخادم. */
const AI = { rows: [], pages: {}, edit: null };
const AI_ST = { published: 'منشور', draft: 'مسودة', disabled: 'معطّل' };
const AI_ROLES = [['all', 'الجميع'], ['visitor', 'زائر'], ['student', 'طالب'], ['teacher', 'معيد/مدرس'], ['org', 'مسؤول مؤسسة'], ['super', 'مدير النظام']];
const AI_REASON = { inaccurate: 'غير دقيقة', unclear: 'غير واضحة', bad_link: 'رابط لا يعمل', not_understood: 'لم يفهم', too_long: 'طويلة', too_short: 'مختصرة', other: 'أخرى' };

async function aiAdmin() {
  const [o, s, q, c] = await Promise.all([api('/api/assistant/admin/overview'), api('/api/assistant/admin/sources'), api('/api/assistant/admin/quality'), api('/api/assistant/admin/settings')]);
  AI.rows = s.rows; AI.pages = s.pages;
  const k = (l, v, sub = '') => `<div class="kpi"><div class="kb"><b>${esc(String(v))}</b><span>${esc(l)}</span>${sub ? `<small class="muted">${esc(sub)}</small>` : ''}</div></div>`;
  const pv = o.provider, cv = c.values;
  const rs = Object.entries(o.reasons || {}).map(([r, n]) => `${esc(AI_REASON[r] || r)}: ${n}`).join(' • ') || '—';
  view().innerHTML = `
  <div class="page-head"><h1>مساعد المنصة الذكي</h1><p>إدارة المعرفة والسلوك والجودة. لا يُعرض هنا أي محادثة خاصة؛ ما يُبلَّغ عنه فقط.</p></div>
  <div class="card"><p>المزوّد: <b>${pv.configured ? esc(pv.provider) + ' / ' + esc(pv.model) : 'غير مضبوط — يعمل المساعد بوضع «المعرفة المباشرة» بلا توليد لغوي ولا تحليل صور'}</b></p>
  <p class="muted">لتفعيل النموذج اللغوي اضبط على الخادم: <code>ANTHROPIC_API_KEY</code> (أو <code>AI_PROVIDER=openai</code> مع <code>AI_API_KEY</code> و<code>AI_BASE_URL</code>) و<code>AI_MODEL</code>. المفاتيح لا تُحفظ في قاعدة البيانات ولا تصل للواجهة.</p>
  ${pv.configured ? `<p class="muted">الخادم: <b dir="ltr">${esc(pv.host || '')}</b> • تحليل الصور: <b>${pv.vision ? 'مدعوم' : 'غير مدعوم (اضبط AI_VISION_MODEL لنموذج رؤية)'}</b>${pv.last && pv.last.ok === false ? ` • <span class="note warn">آخر خطأ: ${esc(pv.last.error)}</span>` : ''}</p><p><button class="btn pri" data-a="ailt">اختبار الاتصال بالمزوّد الآن</button> <button class="btn" data-a="ailv">اختبار تحليل الصور</button></p><div id="ai_lt" role="status" aria-live="polite"></div>` : ''}</div>
  <div class="kpis kpis4 mt-4">${k('محادثات (30 يوماً)', o.convs)}${k('مستخدمون نشطون', o.users)}${k('إجابات', o.answers)}${k('بلا إجابة', o.unanswered, 'فجوات في المعرفة')}
  ${k('متوسط زمن الرد', o.avg_ms + ' ms')}${k('مفيدة / غير مفيدة', o.helpful + ' / ' + o.not_helpful, rs)}${k('أخطاء المزوّد', o.llm_failed)}${k('إجابات مُبلَّغ عنها', o.reported)}</div>
  <p class="muted">التكلفة: ${esc(o.cost_note)}</p>
  <div class="card mt-4"><h2>التحكم</h2><div class="grid2">
  ${ckb('ai_en', 'تفعيل المساعد', cv['ai.enabled'] === '1')}${ckb('ai_mt', 'وضع الصيانة', cv['ai.maintenance'] === '1')}${ckb('ai_im', 'استقبال الصور (يتطلب مزوّد رؤية)', cv['ai.images'] === '1')}${ckb('ai_vi', 'السماح للزوّار', cv['ai.visitors'] === '1')}</div>
  <div class="mt-3"><b>الأدوار المفعّلة:</b> <span class="ai-checks">${['visitor', 'student', 'teacher', 'org', 'super'].map(r => `<label class="check"><input type="checkbox" data-r="${r}" ${cv['ai.roles'].split(',').includes(r) ? 'checked' : ''}> ${esc(AI_ROLES.find(x => x[0] === r)[1])}</label>`).join('')}</span></div>
  <div class="grid2 mt-3">${fld('ai_dl', 'حد الرسائل اليومي للمستخدم', cv['ai.daily_limit'], 'type="number" min="5"')}${fld('ai_mc', 'أقصى طول للسؤال (حرف)', cv['ai.max_chars'], 'type="number" min="100"')}${fld('ai_rd', 'مدة الاحتفاظ بالمحادثات (يوم)', cv['ai.retention_days'], 'type="number" min="1"')}
  <div><label for="ai_ds">النمط الافتراضي</label><select id="ai_ds">${Object.entries({ short: 'مختصر', detailed: 'تفصيلي', steps: 'خطوة بخطوة', beginner: 'للمبتدئين', technical: 'تقني', compare: 'مقارنة', checklist: 'قائمة تحقق', solve: 'حل مشكلة', exec: 'ملخص تنفيذي' }).map(([a, b]) => `<option value="${a}"${cv['ai.default_style'] === a ? ' selected' : ''}>${b}</option>`).join('')}</select></div></div>
  <div class="mt-3"><label for="ai_sc">نطاق الإجابة</label><select id="ai_sc"><option value="open" ${cv['ai.scope'] !== 'platform' ? 'selected' : ''}>حر: يجيب عن أي موضوع (مع الأولوية لمسائل المنصة)</option><option value="platform" ${cv['ai.scope'] === 'platform' ? 'selected' : ''}>مقيّد بالمنصة: يعتذر عن الأسئلة الخارجية</option></select></div>
  <p class="mt-3"><button class="btn pri" data-a="aicfg">حفظ التحكم</button></p></div>
  <div class="card mt-4"><h2>معاينة الاسترجاع</h2><p class="muted">أي مقاطع سيسترجعها المساعد لسؤال ودور معيّنين (دون توليد). الحد الأدنى للاعتماد 3.0 (يظهر في النتيجة).</p>
  <div class="grid2">${fld('ai_pq', 'السؤال', '')}<div><label for="ai_pr">الدور</label><select id="ai_pr">${AI_ROLES.slice(1).map(r => `<option value="${r[0]}">${esc(r[1])}</option>`).join('')}</select></div></div>
  <p class="mt-3"><button class="btn" data-a="aiprev">معاينة</button></p><div id="ai_pv" class="mt-3"></div></div>
  <div class="card mt-4"><h2>إدارة المعرفة</h2>${aiConf(s.conflicts)}<div id="ai_form"></div><div class="scroll mt-3">${aiTable()}</div>
  <p class="mt-3"><button class="btn pri" data-a="aiadd">+ مصدر جديد</button></p></div>
  <div class="card mt-4"><h2>مراجعة الجودة</h2><h3>إجابات أبلغ عنها أصحابها</h3>${aiReported(q.reported)}<h3 class="mt-4">أسئلة بلا إجابة (تحسين المعرفة)</h3>${aiGaps(q.unanswered)}</div>`;
}
const aiConf = c => c.length ? `<div class="alert warn" role="status"><b>تنبيهات قبل النشر (${c.length}):</b><ul>${c.map(x => `<li>#${x.a}${x.b ? ' و #' + x.b : ''}: ${esc(x.why)}</li>`).join('')}</ul></div>` : '<p class="muted">لا تعارضات أو روابط معطوبة.</p>';
const aiTable = () => `<table class="rt"><thead><tr><th>#</th><th>العنوان</th><th>النوع</th><th>الأدوار</th><th>الحالة</th><th>إصدار</th><th>آخر تحديث</th><th></th></tr></thead><tbody>${AI.rows.map(r =>
  `<tr><td data-label="#">${r.id}</td><td data-label="العنوان" class="primary">${esc(r.title)}<small class="muted"> ${r.origin === 'builtin' ? '(مدمج)' : ''}</small></td><td data-label="النوع">${esc(r.kind)}</td><td data-label="الأدوار">${esc(r.roles)}</td>
  <td data-label="الحالة"><span class="badge">${esc(AI_ST[r.status] || r.status)}</span></td><td data-label="إصدار">${r.version}</td><td data-label="آخر تحديث">${esc(r.updated)} ${esc(r.by)}</td>
  <td><button class="btn sm" data-a="aiedit" data-id="${r.id}">تعديل</button> ${r.status === 'published' ? `<button class="btn sm" data-a="aist" data-id="${r.id}" data-s="disabled">تعطيل</button>` : `<button class="btn sm" data-a="aist" data-id="${r.id}" data-s="published">نشر</button>`}
  ${r.origin === 'admin' ? `<button class="btn sm danger" data-a="aidel" data-id="${r.id}">حذف</button>` : ''}</td></tr>`).join('')}</tbody></table>`;
const aiReported = r => r.length ? `<div class="scroll"><table class="rt"><thead><tr><th>السؤال</th><th>الإجابة</th><th>ملاحظة المستخدم</th><th>السبب</th><th>التاريخ</th></tr></thead><tbody>${r.map(x => `<tr><td data-label="السؤال">${esc(x.q)}</td><td data-label="الإجابة">${esc(x.a.slice(0, 220))}</td><td data-label="ملاحظة">${esc(x.note)}</td><td data-label="السبب">${esc(AI_REASON[x.reason] || x.reason)}</td><td data-label="التاريخ">${esc(x.at)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">لا بلاغات.</p>';
const aiGaps = g => g.length ? `<ul>${g.map(x => `<li>${esc(x.q)} <b>×${x.n}</b></li>`).join('')}</ul>` : '<p class="muted">لا أسئلة بلا إجابة.</p>';

function aiForm(r) {
  const cur = r || { id: 0, title: '', body: '', kind: 'faq', roles: 'all', url: '', keywords: '', status: 'draft' }, rs = cur.roles.split(','), ks = (cur.url || '').split(',');
  AI.edit = cur.id;
  $('#ai_form').innerHTML = `<div class="card mt-3"><h3>${cur.id ? 'تعديل المصدر #' + cur.id : 'مصدر جديد'}</h3>
  ${fld('ai_t', 'العنوان', cur.title)}<label for="ai_b">المحتوى (فقرات مفصولة بسطر فارغ؛ لا تكتب ميزة لم تتحقق منها)</label><textarea id="ai_b" rows="8">${esc(cur.body)}</textarea>
  ${fld('ai_k', 'كلمات مفتاحية (فصحى ولهجة وإنجليزي)', cur.keywords)}
  <div><b>الأدوار المسموح لها:</b> <span class="ai-checks">${AI_ROLES.map(x => `<label class="check"><input type="checkbox" data-ar="${x[0]}" ${rs.includes(x[0]) ? 'checked' : ''}> ${esc(x[1])}</label>`).join('')}</span></div>
  <div class="mt-3"><b>روابط مسموح عرضها (من خريطة الصفحات المعتمدة فقط):</b> <span class="ai-checks">${Object.entries(AI.pages).map(([k, l]) => `<label class="check"><input type="checkbox" data-ak="${k}" ${ks.includes(k) ? 'checked' : ''}> ${esc(l)}</label>`).join('')}</span></div>
  <div class="grid2 mt-3"><div><label for="ai_kd">النوع</label><select id="ai_kd">${['guide', 'procedure', 'troubleshoot', 'policy', 'faq', 'page'].map(x => `<option${cur.kind === x ? ' selected' : ''}>${x}</option>`).join('')}</select></div>
  <div><label for="ai_s">الحالة</label><select id="ai_s">${Object.entries(AI_ST).map(([a, b]) => `<option value="${a}"${cur.status === a ? ' selected' : ''}>${b}</option>`).join('')}</select></div></div>
  <p class="mt-3"><button class="btn pri" data-a="aisave">حفظ</button> <button class="btn" data-a="aicancel">إلغاء</button></p></div>`;
  $('#ai_form').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}
ACT.aiadd = () => aiForm(null);
ACT.aicancel = () => { $('#ai_form').innerHTML = ''; };
ACT.aiedit = d => aiForm(AI.rows.find(r => r.id === +d.id));
ACT.aisave = async () => {
  const body = { title: $('#ai_t').value, body: $('#ai_b').value, keywords: $('#ai_k').value, kind: $('#ai_kd').value, status: $('#ai_s').value,
    roles: $$('[data-ar]:checked').map(x => x.dataset.ar).join(',') || 'all', url: $$('[data-ak]:checked').map(x => x.dataset.ak).join(',') };
  const r = await act(() => AI.edit ? api('/api/assistant/admin/sources/' + AI.edit, { method: 'PUT', body }) : api('/api/assistant/admin/sources', { method: 'POST', body }), 'تم الحفظ'); if (r) aiAdmin();
};
ACT.aist = async d => { if (await act(() => api(`/api/assistant/admin/sources/${d.id}/status?status=${d.s}`, { method: 'POST' }), 'تم')) aiAdmin(); };
ACT.aidel = async d => { if (await ask('حذف هذا المصدر نهائياً؟', { danger: true, ok: 'حذف' })) { if (await act(() => api('/api/assistant/admin/sources/' + d.id, { method: 'DELETE' }), 'حُذف')) aiAdmin(); } };
ACT.aiprev = async () => {
  const r = await act(() => api('/api/assistant/admin/preview', { method: 'POST', body: { q: $('#ai_pq').value, role: $('#ai_pr').value } })); if (!r) return;
  $('#ai_pv').innerHTML = r.hits.length ? `<ol>${r.hits.map(h => `<li><b>${esc(h.title)}</b> — ${h.score} ${h.score >= r.threshold ? '✓ فوق الحد' : '<span class="muted">(تحت الحد: لن يُعتمد)</span>'}<br><small class="muted">${esc(h.text)}</small></li>`).join('')}</ol>` : '<p class="muted">لا نتائج: سيجيب المساعد «لا أملك معلومة موثقة».</p>';
};
ACT.aicfg = async () => {
  const values = { 'ai.scope': $('#ai_sc').value, 'ai.enabled': $('#ai_en').checked ? '1' : '0', 'ai.maintenance': $('#ai_mt').checked ? '1' : '0', 'ai.images': $('#ai_im').checked ? '1' : '0', 'ai.visitors': $('#ai_vi').checked ? '1' : '0',
    'ai.roles': $$('[data-r]:checked').map(x => x.dataset.r).join(','), 'ai.daily_limit': $('#ai_dl').value, 'ai.max_chars': $('#ai_mc').value, 'ai.retention_days': $('#ai_rd').value, 'ai.default_style': $('#ai_ds').value };
  await act(() => api('/api/assistant/admin/settings', { method: 'PUT', body: { values } }), 'تم الحفظ');
};
window.aiAdmin = aiAdmin;

const aiTest = async vis => {
  const b = $('#ai_lt'); b.textContent = 'جارٍ الاختبار…';
  try {
    const r = await api(vis ? '/api/assistant/admin/llm-test-vision' : '/api/assistant/admin/llm-test', { method: 'POST' });
    b.innerHTML = r.ok ? `<p class="note">✅ يعمل: ردّ النموذج «${esc(r.reply)}» خلال ${r.ms}ms (${esc(r.model)})</p>` : `<p class="note warn">❌ فشل: <span dir="ltr">${esc(r.error)}</span></p><p><b>الحل المقترح:</b> ${esc(r.hint)}</p>`;
  } catch (e) { b.innerHTML = `<p class="note warn">${esc(e.message)}</p>`; }
};

ACT.ailt = () => aiTest(false);
ACT.ailv = () => aiTest(true);
