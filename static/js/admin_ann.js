/* تبويب «إعلانات الطلاب»: بانر الرئيسية + إشعار جماعي (داخل المنصة + الجوال). للمعيد/الدكتور فقط. */
VIEWS.ann = async () => {
  const [st, bt] = await Promise.all([api('/api/admin/announce/status'), api('/api/batches').catch(() => [])]);
  const bnr = await api('/api/banner').catch(() => ({ has: false }));
  html(`<div class="page-head"><h1>إعلانات الطلاب</h1><span class="muted">${st.students} طالب نشط</span></div>
  <div class="dual"><section class="card" aria-labelledby="bh"><h2 id="bh">🖼 بانر الصفحة الرئيسية للطلاب</h2>
    <p class="muted">صورة تظهر بعرض كامل أعلى رئيسية كل طالب عندك. بدون صورة لا يظهر شيء. المقاس المناسب 1600×500 (يُصغَّر تلقائياً). JPG/PNG/WEBP.</p>
    <div id="bprev" class="bprev">${bnr.has ? '<span class="muted">جارٍ تحميل المعاينة…</span>' : '<span class="muted">لا يوجد بانر حالياً</span>'}</div>
    <label for="bfile" class="mt-2">اختر صورة</label><input id="bfile" type="file" accept="image/png,image/jpeg,image/webp">
    <label for="balt" class="mt-2">وصف الصورة (لذوي الإعاقة البصرية)</label><input id="balt" maxlength="120" placeholder="مثال: موعد اختبار منتصف الفصل">
    <label for="blink" class="mt-2">رابط عند النقر (اختياري)</label><input id="blink" dir="ltr" placeholder="https://…">
    <div class="row mt-2"><button class="btn pri" data-a="bsave">حفظ البانر</button>${bnr.has ? '<button class="btn danger" data-a="bdel">حذف البانر</button>' : ''}</div></section>
  <section class="card" aria-labelledby="ah"><h2 id="ah">📢 إرسال إشعار لطلابي</h2>
    <p class="muted">يصل لكل طلابك في جرس المنصة، ويظهر في ستارة إشعارات جوالهم لمن فعّل ذلك (${st.with_push} من ${st.students}). <b>حالة إشعارات الجوال:</b> ${esc(st.push_status)}.</p>
    ${st.push_enabled ? '' : '<p class="note warn">إشعارات الجوال غير مفعّلة على الخادم، فسيصل الإشعار داخل المنصة فقط حتى يضبط مدير المنصة مفاتيح VAPID.</p>'}
    <label for="atl">العنوان</label><input id="atl" maxlength="80" placeholder="مثال: تأجيل محاضرة الغد">
    <label for="abd" class="mt-2">النص (اختياري)</label><textarea id="abd" rows="3" maxlength="300"></textarea>
    <label for="abt" class="mt-2">المستلمون</label><select id="abt"><option value="0">كل طلابي</option>${(bt || []).map(b => `<option value="${b.id}">${esc(b.name)}</option>`).join('')}</select>
    <button class="btn pri mt-2" data-a="asend">إرسال الإشعار</button><p class="muted mt-2" id="amsg2" role="status"></p></section></div>
  <p class="muted mt-3">ملاحظة: عند رفع أي ملف أو رابط في «المواد» يصل إشعار تلقائي لكل الطلاب المعنيين، فلا تحتاج لإرسال إعلان لذلك.</p>`);
  if (bnr.has) { const r = await fetch('/api/banner/image?v=' + bnr.v, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }).catch(() => null); if (r && r.ok && $('#bprev')) $('#bprev').innerHTML = `<img src="${URL.createObjectURL(await r.blob())}" alt="معاينة البانر" style="width:100%;border-radius:12px">`; }
};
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
