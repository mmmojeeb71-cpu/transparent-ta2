/* الصفحة الترحيبية + نموذج التسجيل (معيد/دكتور). بلا أي style مضمّن. */
(function () {
  /* قائمة الهاتف */
  const bur = document.getElementById('hmburger'), hd = document.getElementById('hmhead');
  const menu = on => { hd.classList.toggle('open', on); bur.setAttribute('aria-expanded', String(on)); };
  bur.addEventListener('click', () => menu(!hd.classList.contains('open')));
  document.getElementById('hmnav').addEventListener('click', e => { if (e.target.closest('a')) menu(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && hd.classList.contains('open')) { menu(false); bur.focus(); } });
  const topBtn = document.getElementById('mxtop');
  const onScroll = () => { hd.classList.toggle('scrolled', window.scrollY > 8); if (topBtn) topBtn.classList.toggle('show', window.scrollY > 900); };
  onScroll(); window.addEventListener('scroll', onScroll, { passive: true });
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* شريط متحرك: نسخة مكررة لحلقة سلسة (للقارئات: النسخة مخفية) */
  const tr = document.getElementById('mxtrack');
  if (tr && !calm) { [...tr.children].forEach(n => { const c = n.cloneNode(true); c.setAttribute('aria-hidden', 'true'); tr.appendChild(c); }); }

  /* عرض توضيحي لرمز التحضير: أرقام تتبدّل كل 30 ثانية مع المؤقت (ليست بيانات فعلية) */
  const codeBox = document.getElementById('mxcode');
  if (codeBox && !calm) {
    setInterval(() => { const n = String(1000 + Math.floor(Math.random() * 9000)); [...codeBox.children].forEach((e, i) => { e.textContent = n[i]; }); }, 30000);
  }

  /* نصوص المؤسسات المتبدّلة */
  const cyc = [...document.querySelectorAll('#mxcyc li')];
  if (cyc.length > 1 && !calm) { let k = 0; setInterval(() => { cyc[k].classList.remove('on'); k = (k + 1) % cyc.length; cyc[k].classList.add('on'); }, 2800); }

  /* ميلان خفيف لحقل البطاقات مع حركة المؤشر (للأجهزة ذات الفأرة فقط) */
  const plane = document.getElementById('mxplane');
  if (plane && !calm && matchMedia('(hover: hover) and (min-width: 900px)').matches) {
    const hero = plane.closest('.mx-hero'); let raf = 0;
    hero.addEventListener('pointermove', e => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => { const r = hero.getBoundingClientRect(); const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5; plane.style.translate = `${(x * -26).toFixed(1)}px ${(y * -18).toFixed(1)}px`; });
    });
  }

  /* تبويبات اللقطات: تنقّل بالأسهم والصفحة */
  const tabs = [...document.querySelectorAll('.hm-tabs [role=tab]')];
  const pick = t => { tabs.forEach(x => { const on = x === t; x.setAttribute('aria-selected', String(on)); x.tabIndex = on ? 0 : -1; document.getElementById(x.getAttribute('aria-controls')).hidden = !on; }); };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => pick(t));
    t.addEventListener('keydown', e => {
      const d = e.key === 'ArrowLeft' ? 1 : e.key === 'ArrowRight' ? -1 : 0;     // RTL: اليسار = التالي
      if (!d) return; e.preventDefault(); const n = tabs[(i + d + tabs.length) % tabs.length]; pick(n); n.focus();
    });
  });

  /* ظهور هادئ للأقسام عند التمرير (يُعطَّل مع تقليل الحركة) */
  const els = document.querySelectorAll('.hm-row, .hm-steps li, .hm-layers li, .hm-sechead, .rv');
  if ('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.documentElement.classList.add('hm-anim', 'mx-anim');
    const io = new IntersectionObserver(es => es.forEach(x => { if (x.isIntersecting) { x.target.classList.add('in'); io.unobserve(x.target); } }), { rootMargin: '0px 0px -8% 0px' });
    els.forEach(e => io.observe(e));
  }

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
    const want = new URLSearchParams(location.search).get('kind');
    if (want) { const r = d.querySelector(`input[name="kind"][value="${CSS.escape(want)}"]`); if (r) r.checked = true; }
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
