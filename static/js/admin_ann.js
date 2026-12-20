/* تبويب «إعلانات الطلاب»: بانر الرئيسية + إشعار جماعي (داخل المنصة + الجوال). للمعيد/الدكتور فقط. */
VIEWS.ann = async () => {
  const [st, bt] = await Promise.all([api('/api/admin/announce/status'), api('/api/batches').catch(() => [])]);
  const [bd, pm] = await Promise.all([api('/api/admin/banners').catch(() => ({ items: [], limits: {}, used: 0, quota: 1, quota_state: 'ok' })), api('/api/admin/promo').catch(() => ({ item: null, limits: {} }))]);
  html(`<div class="page-head"><h1>إعلانات الطلاب</h1><span class="muted">${st.students} طالب نشط</span></div>
  <div class="dual">${bnrCard(bd, pm)}
  <section class="card" aria-labelledby="ah"><h2 id="ah">📢 إرسال إشعار لطلابي</h2>
    <p class="muted">يصل لكل طلابك في جرس المنصة، ويظهر في ستارة إشعارات جوالهم لمن فعّل ذلك (${st.with_push} من ${st.students}). <b>حالة إشعارات الجوال:</b> ${esc(st.push_status)}.</p>
    ${st.push_enabled ? '' : '<p class="note warn">إشعارات الجوال غير مفعّلة على الخادم، فسيصل الإشعار داخل المنصة فقط حتى يضبط مدير المنصة مفاتيح VAPID.</p>'}
    <label for="atl">العنوان</label><input id="atl" maxlength="80" placeholder="مثال: تأجيل محاضرة الغد">
    <label for="abd" class="mt-2">النص (اختياري)</label><textarea id="abd" rows="3" maxlength="300"></textarea>
    <label for="abt" class="mt-2">المستلمون</label><select id="abt"><option value="0">كل طلابي</option>${(bt || []).map(b => `<option value="${b.id}">${esc(b.name)}</option>`).join('')}</select>
    <button class="btn pri mt-2" data-a="asend">إرسال الإشعار</button><p class="muted mt-2" id="amsg2" role="status"></p></section></div>
  <p class="muted mt-3">ملاحظة: عند رفع أي ملف أو رابط في «المواد» يصل إشعار تلقائي لكل الطلاب المعنيين، فلا تحتاج لإرسال إعلان لذلك.</p>`);
  window._bn = bd; window._pm = pm;
};
/* v10.9.0: إدارة عدة بنرات + فيديو ترويجي (الحدود يضبطها مدير المنصة وتُفرض في الخادم) */
const fmtMB = b => (b / 1048576).toFixed(b < 1048576 * 10 ? 1 : 0) + 'MB';
function bnrCard(bd, pm) {
  const L = bd.limits || {}, left = (L.max || 0) - bd.items.length, pct = Math.min(100, Math.round(100 * bd.used / Math.max(1, bd.quota)));
  const stl = { published: 'منشور', paused: 'متوقف', draft: 'مسودة' };
  const rows = bd.items.map((b, i) => `<li class="bn-row"><div><b>${esc(b.title || 'بدون عنوان')}</b> <span class="chip ${b.live ? 'ok' : ''}">${b.live ? 'يظهر الآن' : stl[b.status]}</span>
    <br><small class="muted">${b.start ? 'من ' + esc(b.start.replace('T', ' ')) : ''} ${b.end ? 'إلى ' + esc(b.end.replace('T', ' ')) : ''} · ${fmtMB(b.size)}</small></div>
    <div class="row"><button class="btn sm" data-a="bup" data-id="${b.id}" ${i ? '' : 'disabled'} aria-label="تقديم">↑</button><button class="btn sm" data-a="bdn" data-id="${b.id}" ${i < bd.items.length - 1 ? '' : 'disabled'} aria-label="تأخير">↓</button>
    <button class="btn sm" data-a="bedit" data-id="${b.id}">تعديل</button><button class="btn sm danger" data-a="bsdel" data-id="${b.id}">حذف</button></div></li>`).join('') || '<li class="muted">لا توجد بنرات. أضف أول بانر.</li>';
  const it = pm.item, pl = pm.limits || {};
  return `<section class="card" aria-labelledby="bh"><h2 id="bh">🖼 بنرات الصفحة الرئيسية للطلاب</h2>
    <p class="muted">حتى ${L.max} بنرات تظهر في شريط يتبدّل كل ${L.secs} ثوانٍ (يحدّد ذلك مدير المنصة). المقاس المناسب 1600×500 (يُصغَّر تلقائياً). المتبقي لك: ${Math.max(0, left)}.</p>
    <div class="bar" role="img" aria-label="المساحة المستخدمة ${pct}٪"><i style="width:${pct}%"></i></div><small class="muted">${fmtMB(bd.used)} من ${fmtMB(bd.quota)} ${bd.quota_state === 'full' ? '— الحصة ممتلئة' : bd.quota_state === 'near' ? '— اقتربت من الحصة' : ''}</small>
    <ul class="bn-list mt-2">${rows}</ul>
    <button class="btn pri mt-2" data-a="bnew" ${left <= 0 ? 'disabled' : ''}>＋ إضافة بانر</button>
    <h3 class="mt-4">🎬 الفيديو الترويجي</h3>
    ${pl.promo === false ? '<p class="note warn">عطّل مدير المنصة الفيديو الترويجي.</p>' : `<p class="muted">فيديو واحد يظهر تحت البانرات بلا تشغيل تلقائي. رفع MP4/WEBM حتى ${pl.promo_mb}MB و${pl.promo_sec} ثانية، أو رابط YouTube/Vimeo.</p>
    ${it ? `<p><b>${esc(it.title || 'فيديو تعريفي')}</b> — ${it.kind === 'upload' ? 'ملف ' + fmtMB(it.size) : esc(it.kind)} · ${it.status === 'published' ? 'منشور' : 'متوقف'}</p>` : '<p class="muted">لا يوجد فيديو.</p>'}
    <div class="row"><button class="btn" data-a="pmset">${it ? 'استبدال / تعديل' : 'إضافة فيديو'}</button>${it ? '<button class="btn danger" data-a="pmdel">حذف الفيديو</button>' : ''}</div>`}</section>`;
}
function bnrForm(b) {
  b = b || {};
  return `<label for="bt">العنوان (اختياري)</label><input id="bt" maxlength="120" value="${esc(b.title || '')}">
  <label for="bd2" class="mt-2">وصف قصير (اختياري)</label><input id="bd2" maxlength="300" value="${esc(b.descr || '')}">
  <label for="bfile" class="mt-2">الصورة ${b.id ? '(اتركها فارغة للإبقاء على الحالية)' : ''}</label><input id="bfile" type="file" accept="image/png,image/jpeg,image/webp">
  <label for="balt" class="mt-2">وصف الصورة (لذوي الإعاقة البصرية)</label><input id="balt" maxlength="120" value="${esc(b.alt || '')}">
  <label for="blink" class="mt-2">رابط عند النقر (اختياري)</label><input id="blink" dir="ltr" placeholder="https://…" value="${esc(b.link || '')}">
  <div class="dual"><div><label for="bst" class="mt-2">يبدأ (اختياري)</label><input id="bst" type="datetime-local" value="${esc(b.start || '')}"></div><div><label for="ben" class="mt-2">ينتهي (اختياري)</label><input id="ben" type="datetime-local" value="${esc(b.end || '')}"></div></div>
  <label for="bsx" class="mt-2">الحالة</label><select id="bsx"><option value="published" ${b.status === 'published' || !b.status ? 'selected' : ''}>منشور</option><option value="paused" ${b.status === 'paused' ? 'selected' : ''}>متوقف مؤقتاً</option><option value="draft" ${b.status === 'draft' ? 'selected' : ''}>مسودة</option></select>
  <p class="mt-3"><button class="btn pri" id="bgo">حفظ</button></p>`;
}
async function bnrSubmit(id) {
  const f = $('#bfile').files[0];
  if (!id && !f) return toast('اختر صورة أولاً', true);
  const fd = new FormData();
  if (f) { if (!/^image\/(png|jpeg|webp)$/.test(f.type)) return toast('الصورة يجب أن تكون JPG أو PNG أو WEBP', true); let blob; try { blob = await bnrShrink(f); } catch (e) { return toast('تعذّر قراءة الصورة', true); } fd.append('file', blob, 'banner.jpg'); }
  [['title', 'bt'], ['descr', 'bd2'], ['alt', 'balt'], ['link', 'blink'], ['start', 'bst'], ['end', 'ben'], ['status', 'bsx']].forEach(([k, e]) => fd.append(k, $('#' + e).value));
  return act(() => api(id ? `/api/admin/banners/${id}` : '/api/admin/banners', { method: 'POST', form: fd }), 'تم الحفظ');
}
ACT.bnew = () => { const m = modal(bnrForm(), { title: 'إضافة بانر' }); m.querySelector('#bgo').onclick = async () => { if (await bnrSubmit(0)) { m.close(); go('ann'); } }; };
ACT.bedit = d => { const b = window._bn.items.find(x => x.id == d.id); if (!b) return; const m = modal(bnrForm(b), { title: 'تعديل البانر' }); m.querySelector('#bgo').onclick = async () => { if (await bnrSubmit(b.id)) { m.close(); go('ann'); } }; };
ACT.bsdel = async d => { if (await ask('حذف هذا البانر نهائياً؟', { danger: true }) && await act(() => api(`/api/admin/banners/${d.id}`, { method: 'DELETE' }), 'تم الحذف')) go('ann'); };
const bmove = async (id, dir) => { const ids = window._bn.items.map(x => x.id), i = ids.indexOf(+id), j = i + dir; if (j < 0 || j >= ids.length) return; [ids[i], ids[j]] = [ids[j], ids[i]]; if (await act(() => api('/api/admin/banners-order', { method: 'POST', body: { ids } }), 'تم الترتيب')) go('ann'); };
ACT.bup = d => bmove(d.id, -1); ACT.bdn = d => bmove(d.id, 1);
ACT.pmset = () => {
  const it = (window._pm || {}).item || {};
  const m = modal(`<label for="pt">عنوان الفيديو (اختياري)</label><input id="pt" maxlength="120" value="${esc(it.title || '')}">
  <label for="pf" class="mt-2">ملف فيديو MP4/WEBM</label><input id="pf" type="file" accept="video/mp4,video/webm"><p class="muted">أو</p>
  <label for="pu">رابط YouTube / Vimeo</label><input id="pu" dir="ltr" placeholder="https://youtu.be/…" value="${esc(it.url || '')}">
  <label for="pc" class="mt-2">صورة غلاف (اختياري)</label><input id="pc" type="file" accept="image/png,image/jpeg,image/webp">
  <label for="ps" class="mt-2">الحالة</label><select id="ps"><option value="published" ${it.status !== 'paused' ? 'selected' : ''}>منشور</option><option value="paused" ${it.status === 'paused' ? 'selected' : ''}>متوقف</option></select>
  <p class="mt-3"><button class="btn pri" id="pgo">حفظ</button></p><p class="muted" id="pmsg" role="status"></p>`, { title: 'الفيديو الترويجي' });
  m.querySelector('#pgo').onclick = async () => {
    const fd = new FormData(), f = $('#pf').files[0], c = $('#pc').files[0];
    fd.append('title', $('#pt').value); fd.append('status', $('#ps').value);
    if (f) { fd.append('file', f); fd.append('dur', String(await vidDur(f))); } else if ($('#pu').value.trim()) fd.append('url', $('#pu').value.trim());
    if (c) { try { fd.append('cover', await bnrShrink(c), 'cover.jpg'); } catch (e) { return toast('تعذّر قراءة الغلاف', true); } }
    $('#pmsg').textContent = f ? 'جارٍ الرفع…' : '';
    if (await act(() => api('/api/admin/promo', { method: 'POST', form: fd }), 'تم الحفظ')) { m.close(); go('ann'); }
  };
};
function vidDur(f) { return new Promise(ok => { const v = document.createElement('video'), u = URL.createObjectURL(f); v.preload = 'metadata'; v.onloadedmetadata = () => { ok(Math.ceil(v.duration) || 0); URL.revokeObjectURL(u); }; v.onerror = () => ok(0); v.src = u; }); }
ACT.pmdel = async () => { if (await ask('حذف الفيديو الترويجي؟', { danger: true }) && await act(() => api('/api/admin/promo', { method: 'DELETE' }), 'تم الحذف')) go('ann'); };
function bnrShrink(f) {                                   // أقصى عرض 1600px، JPEG 0.86 (يزيل EXIF ويضمن < 1.5MB غالباً)
  return new Promise((ok, bad) => { const im = new Image(), u = URL.createObjectURL(f); im.onload = () => { const k = Math.min(1, 1600 / im.width), c = document.createElement('canvas'); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k); const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(u); c.toBlob(b => b ? ok(b) : bad(), 'image/jpeg', 0.86); }; im.onerror = () => { URL.revokeObjectURL(u); bad(); }; im.src = u; });
}
ACT.bsave = async () => {
  const f = $('#bfile').files[0]; if (!f) return toast('اختر صورة أولاً', true); if (!/^image\/(png|jpeg|webp)$/.test(f.type)) return toast('الصورة يجب أن تكون JPG أو PNG أو WEBP', true);
  let blob; try { blob = await bnrShrink(f); } catch (e) { return toast('تعذّر قراءة الصورة', true); }
  const fd = new FormData(); fd.append('file', blob, 'banner.jpg'); fd.append('alt', $('#balt').value); fd.append('link', $('#blink').value);
  if (await act(() => api('/api/admin/banner', { method: 'POST', form: fd }), 'تم حفظ البانر')) go('ann');
};
ACT.bdel = async () => { if (await ask('حذف البانر؟ لن يظهر للطلاب بعد الآن.', { danger: true }) && await act(() => api('/api/admin/banner', { method: 'DELETE' }), 'تم الحذف')) go('ann'); };
ACT.asend = async () => {
  const title = $('#atl').value.trim(); if (title.length < 3) return toast('اكتب عنواناً (3 أحرف على الأقل)', true);
  if (!await ask('إرسال الإشعار؟ سيصل لجميع المستلمين المحددين ولا يمكن سحبه.')) return;
  try { const r = await api('/api/admin/announce', { method: 'POST', body: { title, body: $('#abd').value, batch_id: +$('#abt').value } }); $('#amsg2').textContent = `أُرسل إلى ${r.count} طالب. إشعار الجوال: ${r.push ? 'قيد الإرسال' : 'غير مفعّل على الخادم'}.`; $('#atl').value = $('#abd').value = ''; toast('تم الإرسال'); } catch (e) { toast(e.message, true); }
};
