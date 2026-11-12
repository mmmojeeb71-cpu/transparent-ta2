/* صفحة الاشتراك لصاحب الحساب أو مالك المؤسسة: الباقة الحالية والاستخدام والفواتير والترقية والكوبون وإبلاغ الدفع. */
let ME = null;
const view = () => $('#view');
const STL = { disabled: 'الاشتراكات غير مفعّلة', free: 'مجاني', trialing: 'فترة تجربة', active: 'نشط', past_due: 'متأخر السداد (مهلة سماح)', expired: 'منتهٍ', canceled: 'ملغي', incomplete: 'بانتظار الدفع' };
const INV = { open: 'مفتوحة', paid: 'مدفوعة', void: 'ملغاة', refunded: 'مستردة' };

async function load() {
  const b = await api('/api/billing/me');
  const p = await api('/api/billing/plans?audience=' + b.audience);
  const bars = Object.entries(b.limit_labels).map(([k, t]) => { const lim = b.limits[k], u = b.usage[k] || 0; if (lim == null) return `<li>${esc(t)}: <b>${u}</b> (بلا حد)</li>`; const pc = Math.min(100, Math.round(u * 100 / (lim || 1))); return `<li>${esc(t)}: <b>${u}</b> / ${lim}<progress max="100" value="${pc}" aria-label="${esc(t)}"></progress></li>`; }).join('');
  const prow = p.rows.map(x => `<div class="card"><h3>${esc(x.name)}</h3><p><b>${esc(x.price_label)}</b>${x.trial_days ? ` · تجربة ${x.trial_days} يوم` : ''}</p><p class="muted">${esc(x.description)}</p><ul class="flags">${Object.entries(x.limits).map(([k, v]) => `<li>${esc(b.limit_labels[k] || k)}: ${v}</li>`).join('')}${x.features.map(f => `<li>${esc(f)}</li>`).join('')}</ul>
    ${b.plan && b.plan.key === x.key ? '<p><b>باقتك الحالية</b></p>' : `<p class="row mt-3"><input id="cp_${esc(x.key)}" placeholder="كوبون" dir="ltr" class="grow"><button class="btn sm" data-a="quote" data-k="${esc(x.key)}">احسب</button><button class="btn pri" data-a="sub" data-k="${esc(x.key)}">${x.price ? 'اشترك / ترقية' : 'اختيار'}</button></p><p class="muted" id="q_${esc(x.key)}"></p>`}</div>`).join('');
  const irow = b.invoices.map(i => [`<b class="ltr">${esc(i.number)}</b><br><small>${esc(i.desc)}</small>`, esc(i.label), esc(INV[i.status] || i.status), esc(i.issued), i.status === 'open' ? (i.proof_sent ? 'أُرسل إشعار الدفع، بانتظار التأكيد' : `<button class="btn sm pri" data-a="proof" data-n="${esc(i.number)}">أبلغ عن الدفع</button>`) : '']);
  view().innerHTML = `<div class="page-head"><h1>الاشتراك</h1></div>
  ${b.enabled ? '' : '<p class="card muted">الاشتراكات غير مفعّلة حالياً؛ كل الميزات متاحة بلا حدود.</p>'}
  <div class="card"><ul class="flags"><li>الحالة: <b>${esc(STL[b.status] || b.status)}</b></li><li>الباقة: <b>${esc(b.plan ? b.plan.name : '—')}</b></li>${b.ends ? `<li>تنتهي: <b>${esc(b.ends)}</b></li>` : ''}${b.pending_plan ? `<li>تنتقل بعد انتهاء الفترة إلى: <b>${esc(b.pending_plan)}</b></li>` : ''}</ul>
  <h3 class="mt-3">الاستخدام</h3><ul class="flags">${bars}</ul>${b.ends ? `<p class="mt-3"><label class="check"><input type="checkbox" id="ar"${b.auto_renew ? ' checked' : ''} data-a="renew"> تجديد تلقائي (إصدار فاتورة عند الانتهاء)</label></p>` : ''}</div>
  <div class="card mt-4"><h2>الفواتير</h2><div class="scroll">${tableHtml(['الفاتورة', 'المبلغ', 'الحالة', 'التاريخ', ''], irow, true)}</div><p class="muted mt-3">الدفع يدوياً (حوالة/إيداع) ثم «أبلغ عن الدفع» برقم المرجع؛ يُفعَّل اشتراكك بعد تأكيد الإدارة.</p></div>
  <h2 class="mt-4">الباقات المتاحة</h2><div class="lp-grid">${prow}</div>`;
  const ar = $('#ar'); if (ar) ar.onchange = () => act(() => api('/api/billing/auto-renew?on=' + ar.checked, { method: 'POST' }), 'تم');
}
ACT.quote = async d => { const c = $('#cp_' + d.k).value; try { const q = await api(`/api/billing/quote?plan_key=${encodeURIComponent(d.k)}&coupon=${encodeURIComponent(c)}`); $('#q_' + d.k).textContent = 'الإجمالي: ' + q.label; } catch (e) { $('#q_' + d.k).textContent = e.message; } };
ACT.sub = async d => {
  const r = await act(() => api('/api/billing/subscribe', { method: 'POST', body: { plan_key: d.k, coupon: ($('#cp_' + d.k) || {}).value || '' } }));
  if (!r) return;
  toast(r.invoice ? `أُصدرت الفاتورة ${r.invoice} (${r.label})` : r.scheduled ? 'سيُطبَّق التغيير عند انتهاء فترتك الحالية' : r.trial ? 'بدأت فترة التجربة' : 'تم');
  load();
};
ACT.proof = d => {
  const m = modal(`<label for="pr">رقم مرجع الحوالة/الإيصال</label><input id="pr" dir="ltr" maxlength="120"><label for="pn">ملاحظة</label><input id="pn" maxlength="300"><p class="mt-3"><button class="btn pri" id="psv">إرسال</button></p>`, { title: 'إبلاغ عن دفع ' + d.n });
  m.querySelector('#psv').onclick = async () => { const r = await act(() => api(`/api/billing/invoices/${encodeURIComponent(d.n)}/proof`, { method: 'POST', body: { reference: $('#pr').value, note: $('#pn').value } }), 'أُرسل للتحقق'); if (r) { m.close(); load(); } };
};
(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  if (ME.role === 'student' || ME.role === 'super') return (location.href = ME.home || '/');
  const back = ME.home || '/admin';
  shell({ items: [{ id: 'bl', t: 'الاشتراك', i: 'card' }, { id: 'bk', t: 'رجوع', i: 'home', href: back }], who: `<b>${esc(ME.name)}</b>`, status: false });
  setActive('bl'); view().innerHTML = SKEL;
  load().catch(e => { view().innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; });
})();
