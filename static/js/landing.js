/* الصفحة الترحيبية + نموذج التسجيل (معيد/دكتور). بلا أي style مضمّن. */
(function () {
  const FEAT = [
    ['check', 'تحضير برمز متغيّر', 'رمز من 4 أرقام يتغيّر كل 30 ثانية ويظهر على شاشتك فقط؛ لا يمكن إرساله لزميل غائب.'],
    ['quiz', 'كويزات احترافية', 'ارفع الأسئلة من Word/PDF أو الصقها، مع خلط الأسئلة والخيارات ووقت كلي أو لكل سؤال.'],
    ['shield', 'مراقبة وتقدير خطر', 'نبض اتصال، وتتبّع المخالفات، وكشف تشابه الإجابات الخاطئة، ودرجة خطر لكل طالب.'],
    ['users', 'طلابك ودفعاتك', 'أضف الطلاب بالبريد، وتُرسل لهم بيانات الدخول تلقائياً، وكل طالب مربوط بجهازه.'],
    ['book', 'مواد وروابط', 'ارفع المحاضرات وروابط يوتيوب وقنوات Discord/Telegram، وتحكّم بمن يحمّل ومن يعلّق.'],
    ['chart', 'تقارير فورية', 'نسب الحضور ونتائج الكويزات وتحليل الأسئلة، وتصدير Excel وCSV وطباعة PDF.'],
    ['bell', 'تنبيهات أمنية', 'بريد فوري عند أي نشاط مشبوه: جهاز مشترك، رمز خاطئ متكرر، مخالفات الكويز.'],
    ['lock', 'عزل كامل للبيانات', 'كل معيد يرى بياناته وطلابه فقط، ولا يمكن لأي حساب آخر الوصول إليها.'],
    ['link', 'يعمل من أي هاتف', 'بلا تثبيت: يدعم العربية بالكامل، الوضع الداكن والفاتح، ويناسب الشاشات الصغيرة.'],
  ];
  const AC = [
    'رمز تحضير يتغيّر كل 30 ثانية ويُتحقق منه على الخادم',
    'ربط كل طالب بجهاز واحد وبصمة جهاز لرصد تشابه الأجهزة',
    'كل إجابة تُحفظ فوراً على الخادم ولا تُقبل إجابة بعد انتهاء وقت سؤالها',
    'نبض اتصال أثناء الكويز: الانقطاع والتبديل بين النوافذ والتبويبات يُسجَّل',
    'كشف الإجابات الخاطئة المتطابقة بين الطلاب وتسليمهما المتقارب',
    'درجة خطر وأسبابها لكل محاولة، وإمكانية إبطال المحاولة بنقرة',
  ];
  const STEPS = [['سجّل حسابك', 'املأ النموذج وأكّد بريدك؛ يُفعَّل الحساب تلقائياً.'], ['أضف طلابك', 'ألصق بريداتهم فتُنشأ حساباتهم وتصلهم بيانات الدخول.'], ['ابدأ المحاضرة', 'افتح التحضير، اعرض الرمز المتغيّر، ثم شغّل الكويز وراقب مباشرة.']];
  const FAQ = [
    ['هل التسجيل مجاني؟', 'نعم. التسجيل وإنشاء الحساب مجاني، وقد تظهر إعلانات للمستخدمين غير المشتركين.'],
    ['من يمكنه التسجيل؟', 'المعيدون والدكاترة. أما الطلاب فيُضيفهم معيدهم ويصلهم بريد بالبيانات.'],
    ['هل بياناتي مشاركة مع معيد آخر؟', 'لا. كل حساب معيد مستقل عن غيره بالكامل في الطلاب والكويزات والمواد والتقارير.'],
    ['وصلتني رسالة التفعيل؟', 'افتح الرابط في الرسالة (صالح 24 ساعة) ثم اضغط «تفعيل الحساب». راجع مجلد السبام إن تأخرت، ويمكنك طلب إرسالها من جديد.'],
    ['هل يمنع النظام الغش تماماً؟', 'لا يوجد نظام ويب يضمن ذلك. المنصة تضيف طبقات تصعّب الغش وتكشفه وتعطيك الأدلة.'],
  ];
  $('#brand').innerHTML = brand('nav-brand lp-brand');
  $('#feat').innerHTML = FEAT.map(f => `<article class="lp-feat card">${ic(f[0], 'lp-ic')}<h3>${esc(f[1])}</h3><p class="muted">${esc(f[2])}</p></article>`).join('');
  $('#ac').innerHTML = AC.map(t => `<li>${ic('check', 'lp-ck')}<span>${esc(t)}</span></li>`).join('');
  $('#steps').innerHTML = STEPS.map((s, i) => `<li class="card"><span class="lp-n" aria-hidden="true">${i + 1}</span><h3>${esc(s[0])}</h3><p class="muted">${esc(s[1])}</p></li>`).join('');
  $('#faqs').innerHTML = FAQ.map(q => `<details class="lp-q"><summary>${esc(q[0])}</summary><p>${esc(q[1])}</p></details>`).join('');

  let canReg = true;
  fetch('/api/config').then(r => r.json()).then(c => {
    canReg = !!c.register;
    if (!canReg) $$('.reg-btn').forEach(b => b.classList.add('hide'));
  }).catch(() => {});
  if (localStorage.getItem('tta_token')) {
    api('/api/me').then(m => { const a = $('#loginTop'); a.textContent = 'متابعة إلى حسابي'; a.href = m.role === 'super' ? '/super' : m.role === 'student' ? '/student' : '/admin'; }).catch(() => {});
  }

  const form = `<form id="rf" autocomplete="off" novalidate>
    <fieldset class="seg"><legend class="muted">أنا</legend>
      <label class="check"><input type="radio" name="kind" value="معيد" checked> معيد</label>
      <label class="check"><input type="radio" name="kind" value="دكتور"> دكتور</label></fieldset>
    <label for="rn">الاسم الكامل</label><input id="rn" name="name" autocomplete="name" required>
    <label for="ru">اسم المستخدم (إنجليزي)</label><input id="ru" name="username" dir="ltr" autocapitalize="off" spellcheck="false" autocomplete="username" required>
    <label for="re">البريد الإلكتروني</label><input id="re" name="email" type="email" dir="ltr" autocomplete="email" required>
    <label for="ri">الجامعة / الكلية (اختياري)</label><input id="ri" name="institution" autocomplete="organization">
    <label for="rp">كلمة السر (8 أحرف على الأقل)</label><input id="rp" name="password" type="password" dir="ltr" autocomplete="new-password" required>
    <label for="rp2">تأكيد كلمة السر</label><input id="rp2" type="password" dir="ltr" autocomplete="new-password" required>
    <div class="visually-hidden" aria-hidden="true"><label for="rw">اترك هذا الحقل فارغاً</label><input id="rw" name="website" tabindex="-1" autocomplete="off"></div>
    <p class="tx-danger mt-3 hide" id="rerr" role="alert"></p>
    <button class="btn pri block mt-4 sticky-act" id="rgo" type="submit">إنشاء الحساب</button>
    <p class="muted mt-3">بتسجيلك تؤكد أنك معيد أو دكتور وأنك مسؤول عن طلابك وبياناتهم. ستصلك رسالة تفعيل على بريدك.</p></form>`;

  ACT.reg = () => {
    if (!canReg) return toast('التسجيل متاح على الموقع السحابي فقط', true);
    const d = modal(form, { title: 'تسجيل معيد / دكتور جديد' });
    const f = $('#rf', d), err = m => { const e = $('#rerr', d); e.textContent = m; e.classList.remove('hide'); };
    f.addEventListener('submit', async ev => {
      ev.preventDefault(); $('#rerr', d).classList.add('hide');
      const v = Object.fromEntries(new FormData(f));
      if (v.password !== $('#rp2', d).value) return err('كلمتا السر غير متطابقتين');
      const b = $('#rgo', d); b.disabled = true;
      try {
        await api('/api/register', { method: 'POST', body: v });
        d.close(); done(v.email);
      } catch (e) { err(e.message); b.disabled = false; }
    });
  };
  function done(email) {
    const d = modal(`<p>أرسلنا رسالة تفعيل إلى <b class="ltr">${esc(email)}</b>.</p><p class="muted mt-3">افتح الرابط في الرسالة ثم اضغط «تفعيل الحساب». الرابط صالح 24 ساعة. إن لم تصلك خلال دقائق فراجع السبام أو أعد الإرسال.</p>
      <div class="row mt-4"><button type="button" class="btn" data-a="resend" data-e="${esc(email)}">إعادة إرسال الرسالة</button><a class="btn pri" href="/login">الذهاب لتسجيل الدخول</a></div>`, { title: 'تحقق من بريدك' });
    return d;
  }
  ACT.resend = async (d, el) => { el.disabled = true; await act(() => api('/api/register/resend', { method: 'POST', body: { email: d.e } }), 'أُعيد الإرسال إن كان الطلب قائماً'); setTimeout(() => (el.disabled = false), 30000); };
  if (/[?&]reg=1/.test(location.search)) setTimeout(() => { if (canReg !== false) ACT.reg(); }, 400);
})();
