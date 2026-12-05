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
  if (tr && !calm) { [...tr.children].forEach(n => { const c = n.cloneNode(true); c.setAttribute('aria-hidden', 'true'); c.tabIndex = -1; c.removeAttribute('data-a'); if (c.dataset.kind) { c.dataset.a2 = 'reg'; c.setAttribute('role', 'presentation'); } tr.appendChild(c); }); }

  /* النسخة المكررة من الشريط تعمل أيضاً (تُفتح نافذة التسجيل بنوع الحساب المختار) */
  if (tr) tr.addEventListener('click', e => { const b = e.target.closest('[data-a2="reg"]'); if (b) { e.preventDefault(); ACT.reg({ kind: b.dataset.kind }); } });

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

  const SSO = [['google', 'g', 'G', 'Google'], ['apple', 'a', 'A', 'Apple'], ['microsoft', 'm', 'M', 'Microsoft'], ['github', 'h', 'H', 'GitHub']];
  const ssoOrder = () => { const u = navigator.userAgent.toLowerCase(); const pref = /iphone|ipad|ipod|macintosh|mac os/.test(u) ? ['apple', 'google', 'microsoft', 'github'] : /windows|xbox/.test(u) ? ['microsoft', 'google', 'github', 'apple'] : /android|cros/.test(u) ? ['google', 'microsoft', 'github', 'apple'] : ['google', 'github', 'microsoft', 'apple']; return pref.map(id => SSO.find(x => x[0] === id)); };
  const ssoHtml = () => `<div class="sso" id="rsso"><p class="sso-t">أنشئ حسابك بنقرة واحدة</p><div class="sso-list" id="rssol">${ssoOrder().map((x, i) => `<a class="sso-b ${x[1]}" data-p="${x[0]}" href="/auth/${x[0]}/start" rel="nofollow"><i aria-hidden="true">${x[2]}</i><span>${x[3]}</span>${i === 0 ? '<em>الأنسب لجهازك</em>' : ''}</a>`).join('')}</div><p class="sso-or"><span>أو أنشئ حساباً بالبريد</span></p></div>`;
  const form = ssoHtml() + `
  <form id="rf" autocomplete="off" novalidate>
    <fieldset class="seg"><legend class="muted">أنا</legend>
      <label class="check"><input type="radio" name="kind" value="معيد" checked> معيد</label>
      <label class="check"><input type="radio" name="kind" value="دكتور"> دكتور</label></fieldset>
    <label for="rn">الاسم الكامل</label><input id="rn" name="name" autocomplete="name" required aria-describedby="rn-h"><small class="fh" id="rn-h" aria-live="polite"></small>
    <label for="ru">اسم المستخدم (إنجليزي)</label><input id="ru" name="username" dir="ltr" autocapitalize="off" spellcheck="false" autocomplete="username" required aria-describedby="ru-h"><small class="fh" id="ru-h" aria-live="polite"></small>
    <label for="re">البريد الإلكتروني</label><input id="re" name="email" type="email" dir="ltr" autocomplete="email" required aria-describedby="re-h"><small class="fh" id="re-h" aria-live="polite"></small>
    <label for="ri">الجامعة / الكلية (اختياري)</label><input id="ri" name="institution" autocomplete="organization">
    <label for="rp">كلمة السر (8 أحرف على الأقل)</label><input id="rp" name="password" type="password" dir="ltr" autocomplete="new-password" required aria-describedby="rp-h"><small class="fh" id="rp-h" aria-live="polite"></small>
    <label for="rp2">تأكيد كلمة السر</label><input id="rp2" type="password" dir="ltr" autocomplete="new-password" required aria-describedby="rp2-h"><small class="fh" id="rp2-h" aria-live="polite"></small>
    <div class="visually-hidden" aria-hidden="true"><label for="rw">اترك هذا الحقل فارغاً</label><input id="rw" name="website" tabindex="-1" autocomplete="off"></div>
    <p class="tx-danger mt-3 hide" id="rerr" role="alert"></p>
    <button class="btn pri block mt-4 sticky-act" id="rgo" type="submit">إنشاء الحساب</button>
    <p class="muted mt-3">بتسجيلك تؤكد أنك معيد أو دكتور وأنك مسؤول عن طلابك وبياناتهم. ستصلك رسالة تفعيل على بريدك.</p></form>`;

  ACT.reg = (dd) => {
    if (!canReg) return toast('التسجيل متاح على الموقع السحابي فقط', true);
    const d = modal(form, { title: 'تسجيل معيد / دكتور جديد' });
    const want = (dd && dd.kind) || new URLSearchParams(location.search).get('kind');
    if (want) { const r = d.querySelector(`input[name="kind"][value="${CSS.escape(want)}"]`); if (r) r.checked = true; }
    setTimeout(() => fetch('/api/oauth/providers').then(r => r.json()).then(x => {
      (x.providers || []).forEach(p => { if (!p.on) { const a = $(`#rssol [data-p="${p.id}"]`, d); if (a) { a.classList.add('off'); a.dataset.why = p.why || ''; a.setAttribute('href', '#'); } } });
    }).catch(() => {}), 600);
    $('#rssol', d).addEventListener('click', e => { const a = e.target.closest('.sso-b.off'); if (a) { e.preventDefault(); const m = $('#rerr', d); m.textContent = a.dataset.why || 'هذا الخيار غير مفعّل بعد'; m.classList.remove('hide'); } });
    const f = $('#rf', d), err = m => { const e = $('#rerr', d); e.textContent = m; e.classList.remove('hide'); };
    const F = { n: $('#rn', d), u: $('#ru', d), e: $('#re', d), p: $('#rp', d), p2: $('#rp2', d) };
    const state = {}, touched = {};            // state[k] = {ok, msg, sug}
    let uEdited = false, seq = 0, tm = 0;
    // عرض حالة الحقل أسفله: خطأ بسبب واضح، أو تأكيد أخضر، أو صمت قبل أن يلمسه المستخدم
    const show = (k, ok, msg, sug) => {
      state[k] = Object.assign(state[k] || {}, { ok, msg });
      const h = $('#r' + k + '-h', d), i = F[k];
      if (!h) return;
      h.className = 'fh ' + (ok === true ? 'ok' : ok === false ? 'bad' : '');
      h.textContent = msg || '';
      if (ok === false && sug) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'fh-sug'; b.textContent = 'استخدم ' + sug;
        b.addEventListener('click', () => { F.u.value = sug; uEdited = true; vU(true); F.u.focus(); });
        h.append(' ', b);
      }
      i.setAttribute('aria-invalid', ok === false ? 'true' : 'false');
    };
    const slug = em => (em.split('@')[0] || '').toLowerCase().replace(/[^a-z0-9_.]/g, '').replace(/^[._]+|[._]+$/g, '').slice(0, 32);
    const vN = () => { const v = F.n.value.trim(); if (!touched.n && !v) return show('n', null, ''); show('n', v.length >= 3, v.length >= 3 ? '' : 'اكتب الاسم الكامل (3 أحرف على الأقل)'); };
    const vP = () => {
      const v = F.p.value; if (!touched.p && !v) return show('p', null, '');
      if (v.length < 8) show('p', false, 'كلمة السر قصيرة: ' + v.length + ' من 8 أحرف على الأقل');
      else if (v.toLowerCase() === F.u.value.trim().toLowerCase()) show('p', false, 'كلمة السر لا يجب أن تطابق اسم المستخدم');
      else if (/^(.)\1+$/.test(v) || /^(12345678|password|qwertyui)/i.test(v)) show('p', false, 'كلمة سر ضعيفة جداً، اختر كلمة يصعب تخمينها');
      else show('p', true, 'كلمة السر مقبولة');
      if (F.p2.value) vP2();
    };
    const vP2 = () => { const v = F.p2.value; if (!touched.p2 && !v) return show('p2', null, ''); show('p2', v === F.p.value, v === F.p.value ? 'متطابقتان' : 'كلمتا السر غير متطابقتين'); };
    // فحص الاسم والبريد: محلياً فوراً ثم مع الخادم (توفّر الاسم/البريد) بعد توقف الكتابة
    const remote = () => {
      clearTimeout(tm);
      tm = setTimeout(async () => {
        const my = ++seq, u = F.u.value.trim().toLowerCase(), e = F.e.value.trim().toLowerCase();
        const q = new URLSearchParams(); if (state.u && state.u.local && u) q.set('u', u); if (state.e && state.e.local && e) q.set('e', e);
        if (![...q.keys()].length) return;
        try {
          const r = await api('/api/register/check?' + q);
          if (my !== seq) return;
          if (q.has('u') && F.u.value.trim().toLowerCase() === u && r.u) show('u', r.u.ok, r.u.ok ? 'اسم المستخدم متاح ✓' : r.u.reason, r.u.suggest), state.u.local = true;
          if (q.has('e') && F.e.value.trim().toLowerCase() === e && r.e) show('e', r.e.ok, r.e.ok ? '' : r.e.reason), state.e.local = true;
        } catch (x) { if (my === seq) { if (q.has('u')) show('u', null, ''); } }
      }, 450);
    };
    const MAIL = /^[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s]{2,}$/;
    const vU = (now) => {
      const v = F.u.value.trim().toLowerCase();
      if (!v) { if (touched.u) show('u', false, 'اسم المستخدم مطلوب'); else show('u', null, ''); state.u.local = false; return; }
      let m = '';
      if (/[A-Z]/.test(F.u.value)) m = '';                       // نحوّله للصغير تلقائياً عند الإرسال
      if (/[^a-z0-9_.]/.test(v)) m = 'مسموح فقط: أحرف إنجليزية وأرقام و _ و . (بدون مسافات أو حروف عربية)';
      else if (v.length < 3) m = 'قصير: ' + v.length + ' من 3 أحرف على الأقل';
      else if (v.length > 32) m = 'طويل: الحد الأقصى 32 حرفاً';
      if (m) { show('u', false, m); state.u.local = false; return; }
      show('u', null, 'جارٍ التحقق من توفّر الاسم…'); state.u.local = true; remote();
    };
    const vE = (derive) => {
      const v = F.e.value.trim();
      if (!v) { if (touched.e) show('e', false, 'البريد الإلكتروني مطلوب'); else show('e', null, ''); state.e.local = false; return; }
      if (!MAIL.test(v)) { show('e', false, 'البريد غير صالح، مثال: name@example.com'); state.e.local = false; return; }
      show('e', null, ''); state.e.local = true;
      if (derive && !uEdited) { const g = slug(v); if (g.length >= 3) { F.u.value = g; vU(); } }   // استنتاج اسم المستخدم من البريد
      remote();
    };
    state.u = {}; state.e = {};
    F.n.addEventListener('input', () => { touched.n = true; vN(); });
    F.u.addEventListener('input', () => { uEdited = true; touched.u = true; vU(); if (F.p.value) vP(); });
    F.e.addEventListener('input', () => { touched.e = true; vE(true); });
    F.p.addEventListener('input', () => { touched.p = true; vP(); });
    F.p2.addEventListener('input', () => { touched.p2 = true; vP2(); });
    for (const k of Object.keys(F)) F[k].addEventListener('blur', () => { touched[k] = true; ({ n: vN, u: () => vU(), e: () => vE(), p: vP, p2: vP2 })[k](); });
    // أخطاء الخادم تُعرض تحت الحقل المعني لا في أسفل النموذج فقط
    const place = m => {
      const k = /اسم المستخدم/.test(m) ? 'u' : /البريد/.test(m) ? 'e' : /كلمة السر/.test(m) ? 'p' : /الاسم/.test(m) ? 'n' : '';
      if (k) { touched[k] = true; show(k, false, m); F[k].focus(); } else err(m);
    };
    f.addEventListener('submit', async ev => {
      ev.preventDefault(); $('#rerr', d).classList.add('hide');
      for (const k of Object.keys(F)) touched[k] = true;
      vN(); vU(); vE(); vP(); vP2();
      const bad = ['n', 'u', 'e', 'p', 'p2'].find(k => state[k] && state[k].ok === false || (state[k] && state[k].ok == null && !F[k].value.trim() && k !== 'u' ));
      if (bad) { err('راجع الحقول المعلَّمة بالأحمر أسفل كل حقل'); F[bad].focus(); return; }
      const v = Object.fromEntries(new FormData(f)); v.username = String(v.username || '').trim().toLowerCase();
      const b = $('#rgo', d); b.disabled = true;
      try {
        await api('/api/register', { method: 'POST', body: v });
        d.close(); done(v.email);
      } catch (e) { place(e.message); b.disabled = false; }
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
