/* AL-MUJEEB · Transparent TA — أدوات الواجهة المشتركة (بدون أي style مضمّن) */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = s => { s = Math.max(0, Math.round(s)); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); };
const isStaff = r => r === 'admin' || r === 'teacher';
const ltr = s => `<span class="ltr">${esc(s)}</span>`;

/* ───── أيقونات SVG (sprite) ───── */
const ICONS = {
  home: 'M3 11l9-8 9 8M5 10v10h14V10',
  users: 'M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM22 21v-2a4 4 0 00-3-3.9M16 3.1a4 4 0 010 7.8',
  check: 'M20 6L9 17l-5-5',
  quiz: 'M9 9a3 3 0 115 2c-1 1-2 1.5-2 3M12 18h.01M12 22a10 10 0 100-20 10 10 0 000 20z',
  book: 'M4 19.5A2.5 2.5 0 016.5 17H20V3H6.5A2.5 2.5 0 004 5.5v14zM20 17v4H6.5A2.5 2.5 0 014 18.5',
  chart: 'M3 3v18h18M7 15l4-4 3 3 5-6',
  key: 'M21 2l-2 2m-7.6 7.6a5 5 0 11-7 7 5 5 0 017-7zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4',
  shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z',
  bell: 'M18 8A6 6 0 006 8c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0',
  sun: 'M12 17a5 5 0 100-10 5 5 0 000 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  out: 'M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  copy: 'M9 9h11v11H9zM5 15H4a1 1 0 01-1-1V4a1 1 0 011-1h10a1 1 0 011 1v1',
  chev: 'M6 9l6 6 6-6',
  lock: 'M5 11h14v10H5zM8 11V7a4 4 0 118 0v4',
  user: 'M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2M12 11a4 4 0 100-8 4 4 0 000 8z',
  link: 'M10 13a5 5 0 007 0l3-3a5 5 0 00-7-7l-1 1M14 11a5 5 0 00-7 0l-3 3a5 5 0 007 7l1-1',
  x: 'M18 6L6 18M6 6l12 12',
};
const ic = (n, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="${ICONS[n]}"/></svg>`;

const LOGO = `<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a855f7"/><stop offset="1" stop-color="#6b21a8"/></linearGradient></defs><rect x="3" y="3" width="42" height="42" rx="13" fill="#090d16" stroke="url(#lg)" stroke-width="2.5"/><path d="M14 25l7 7 13-15" fill="none" stroke="url(#lg)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const brand = cls => `<div class="${cls || 'nav-brand'}">${LOGO}<div><b>Transparent TA</b><small>AL-MUJEEB · تحضير المعيد الشفاف</small></div></div>`;

/* ───── إشعارات (منطقة حيّة) ───── */
function toast(msg, err) {
  let box = $('#toasts');
  if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'toasts'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
  const t = document.createElement('div');
  t.className = 'toast' + (err ? ' err' : ''); t.textContent = msg;
  if (err) t.setAttribute('role', 'alert');
  box.appendChild(t); setTimeout(() => t.remove(), err ? 6000 : 3200);
}

function logout(skipCall) {
  if (!skipCall) fetch('/api/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } }).catch(() => {});
  localStorage.removeItem('tta_token'); location.href = '/';
}

async function api(path, { method = 'GET', body, form } = {}) {
  const h = {}, t = localStorage.getItem('tta_token');
  if (t) h.Authorization = 'Bearer ' + t;
  if (body) h['Content-Type'] = 'application/json';
  const r = await fetch(path, { method, headers: h, body: form || (body ? JSON.stringify(body) : undefined) });
  if (r.status === 401 && !path.includes('/login')) { logout(true); return new Promise(() => {}); }
  let d = null; try { d = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(typeof d?.detail === 'string' ? d.detail : 'حدث خطأ غير متوقع');
  if (window.TTAds) TTAds.hook(method, path.split('?')[0]);
  return d;
}
async function act(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r === undefined ? true : r; } catch (e) { toast(e.message, true); } }
const soft = async (path, d = []) => { try { return await api(path); } catch (e) { return d; } };

async function download(path, name) {
  const r = await fetch(path, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } });
  if (!r.ok) return toast('تعذّر التنزيل', true);
  if (window.TTAds) TTAds.hook('GET', path.split('?')[0]);
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

function deviceId() {
  const m = document.cookie.match(/tta_dev=([\w-]+)/);
  let id = localStorage.getItem('tta_dev') || (m && m[1]);
  if (!id) { const a = new Uint8Array(16); crypto.getRandomValues(a); id = [...a].map(x => x.toString(16).padStart(2, '0')).join(''); }
  localStorage.setItem('tta_dev', id);
  document.cookie = 'tta_dev=' + id + ';max-age=315360000;path=/;SameSite=Lax';
  return id;
}

/* ───── حلقة العدّ: خصائص SVG (وليس style) ───── */
const RING_C = 2 * Math.PI * 54;
function ring(el, rem, total, label) {
  const p = total > 0 ? Math.max(0, Math.min(1, rem / total)) : 0, off = (RING_C * (1 - p)).toFixed(1);
  const cls = 'ringbox ' + (rem <= 0 ? 'ended' : rem <= 30 ? 'warn' : '');
  if (!el.firstChild) {
    el.innerHTML = `<svg viewBox="0 0 120 120" class="ring" aria-hidden="true"><circle cx="60" cy="60" r="54" class="rt"/><circle cx="60" cy="60" r="54" class="rp" stroke="#a855f7" stroke-dasharray="${RING_C.toFixed(1)}" stroke-dashoffset="${RING_C.toFixed(1)}"/></svg><div class="rc"><b></b><span></span></div>`;
  }
  el.className = cls;
  el.querySelector('.rp').setAttribute('stroke-dashoffset', off);
  const b = el.querySelector('.rc b'), s = el.querySelector('.rc span'), t = fmt(rem);
  if (b.textContent !== t) b.textContent = t; if (s.textContent !== (label || '')) s.textContent = label || '';
}

/* ───── أدوات عامة ───── */
const qs = o => Object.entries(o).filter(([, v]) => v !== '' && v != null && v !== 0).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
const BADGE = { 'حاضر': 'ok', 'متأخر': 'warn', 'غائب': 'bad', 'معتذر': '', 'ناجح': 'ok', 'راسب': 'bad', 'منتظم': 'ok', 'يحتاج متابعة': 'warn', 'نشط': 'ok', 'موقوف': 'bad', 'مربوط': 'ok', 'خطير': 'bad', 'تحذير': 'warn' };
const cell = x => (x in BADGE) ? `<span class="badge ${BADGE[x]}">${esc(x)}</span>` : esc(x);
const opts = (arr, sel, first) => (first != null ? `<option value="">${esc(first)}</option>` : '') + arr.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(sel) ? ' selected' : ''}>${esc(t)}</option>`).join('');

/* جدول متجاوب: أول عمود = العنوان الأساسي للبطاقة على الجوال، والعمود ذو العنوان الفارغ = الإجراءات.
   cols: ['اسم', ...] ؛ '#sel' عمود تحديد. rows: مصفوفات خلايا. raw=true لو الخلايا HTML جاهز. */
function tableHtml(cols, rows, raw) {
  const lab = cols.map(c => c === '#sel' ? '' : c);
  const head = cols.map(c => c === '#sel' ? `<th scope="col"><input type="checkbox" id="all" aria-label="تحديد الكل"></th>` : `<th scope="col">${esc(c)}</th>`).join('');
  const pi = cols.findIndex(c => c !== '#sel' && c !== '');
  const body = rows.map(r => {
    const tds = r.map((c, i) => {
      const k = cols[i], cls = k === '#sel' ? 'sel' : k === '' ? 'act' : i === pi ? 'p' : '';
      return `<td${cls ? ` class="${cls}"` : ''} data-label="${esc(lab[i])}">${raw ? c : cell(c)}</td>`;
    }).join('');
    return `<tr>${tds}<td class="exp-cell"><button type="button" class="btn sm exp" data-a="exp" aria-expanded="false">التفاصيل ${ic('chev')}</button></td></tr>`;
  }).join('') || `<tr><td class="p muted" colspan="${cols.length + 1}">لا توجد بيانات</td></tr>`;
  return `<table class="rt"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

/* ───── النسخ بنقرة واحدة (تموّج + علامة صح). يعمل على http بالشبكة المحلية عبر بديل textarea ───── */
const copyBtn = (v, label) => `<button type="button" class="copy" data-a="copy" data-v="${esc(v)}" aria-label="نسخ ${esc(label || '')}">${ic('copy', 'i-cp')}<svg class="i-ok" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg></button>`;
const copyRow = (label, v) => `<div class="cred"><span>${esc(label)}</span><div class="copyrow"><code class="code">${esc(v)}</code>${copyBtn(v, label)}</div></div>`;
async function copyText(v) {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(v); return true; } } catch (e) {}
  const t = document.createElement('textarea'); t.value = v; t.setAttribute('readonly', ''); t.className = 'visually-hidden';
  document.body.appendChild(t); t.select(); let ok = false; try { ok = document.execCommand('copy'); } catch (e) {} t.remove(); return ok;
}

/* ───── نوافذ حوارية (dialog أصلي: حبس التركيز + Esc) ───── */
let _mid = 0;
function modal(html, { title = '' } = {}) {
  const d = document.createElement('dialog'), id = 'mt' + (++_mid);
  d.className = 'modal'; if (title) d.setAttribute('aria-labelledby', id);
  d.innerHTML = `<div class="mbox"><div class="card">${title ? `<div class="mhead"><h2 id="${id}">${esc(title)}</h2><button type="button" class="btn icon sm" data-a="mclose" aria-label="إغلاق">${ic('x')}</button></div>` : ''}${html}</div></div>`;
  d.addEventListener('click', e => { if (e.target === d) d.close(); });
  d.addEventListener('close', () => d.remove());
  document.body.appendChild(d); a11y(d); d.showModal(); return d;
}
function ask(msg, { ok = 'تأكيد', danger = false } = {}) {
  return new Promise(res => {
    const d = modal(`<p>${esc(msg)}</p><div class="row mt-4"><button type="button" class="btn ${danger ? 'danger solid' : 'pri'}" data-r="1">${esc(ok)}</button><button type="button" class="btn" data-r="0">إلغاء</button></div>`, { title: 'تأكيد' });
    let v = false; d.addEventListener('click', e => { const b = e.target.closest('[data-r]'); if (b) { v = b.dataset.r === '1'; d.close(); } });
    d.addEventListener('close', () => res(v));
  });
}

/* ───── ARIA وربط الحقول بتسمياتها ───── */
let _fid = 0;
function a11y(root = document) {
  $$('label:not([for])', root).forEach(l => {
    if (l.querySelector('input,select,textarea')) return;
    let c = l.nextElementSibling; if (c && !c.matches('input,select,textarea')) c = c.querySelector('input,select,textarea');
    if (c) { if (!c.id) c.id = 'f' + (++_fid); l.setAttribute('for', c.id); }
  });
  $$('input,select,textarea', root).forEach(c => {
    if (c.type === 'hidden' || c.getAttribute('aria-label') || c.getAttribute('aria-labelledby')) return;
    if ((c.id && root.querySelector(`label[for="${CSS.escape(c.id)}"]`)) || c.closest('label')) return;
    const n = c.placeholder || c.title; if (n) c.setAttribute('aria-label', n);
  });
  $$('input[dir="ltr"],textarea[dir="ltr"]', root).forEach(c => c.setAttribute('autocapitalize', 'off'));
}

/* ───── أحداث مفوَّضة بدل onclick المضمّن ───── */
const ACT = {};
document.addEventListener('click', e => {
  const el = e.target.closest('[data-a]'); if (!el || el.disabled) return;
  const a = el.dataset.a;
  if (ACT[a]) { e.preventDefault(); try { const r = ACT[a](el.dataset, el); if (r && r.catch) r.catch(x => toast(x.message, true)); } catch (x) { toast(x.message, true); } }
});
ACT.mclose = (d, el) => el.closest('dialog').close();
ACT.exp = (d, el) => { const tr = el.closest('tr'), o = tr.classList.toggle('open'); el.setAttribute('aria-expanded', o); };
ACT.copy = async (d, el) => {
  const ok = await copyText(d.v);
  if (!ok) return toast('تعذّر النسخ تلقائياً: حدّد القيمة وانسخها', true);
  el.classList.remove('rip'); void el.offsetWidth; el.classList.add('rip', 'copied'); toast('تم النسخ ✓');
  clearTimeout(el._t); el._t = setTimeout(() => el.classList.remove('copied', 'rip'), 1600);
};
ACT.theme = () => { const n = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light'; window.setTheme(n); $$('[data-a="theme"]').forEach(b => b.setAttribute('aria-pressed', n === 'light')); };
ACT.logout = () => logout();

/* ───── هيكل التنقل: شريط 300px / رايل / دوك ───── */
const STATUS_ROWS = [['mode', 'النظام'], ['sync', 'المزامنة'], ['mail', 'البريد'], ['alerts', 'التنبيهات'], ['att', 'التحضير'], ['quiz', 'الكويز']];
function shell({ items, foot = '', who = '', status = true }) {
  const nav = document.createElement('nav'); nav.className = 'nav'; nav.setAttribute('aria-label', 'التنقل الرئيسي');
  const prim = items.filter(i => !i.sec), more = items.filter(i => i.sec);
  const item = i => `<${i.href ? 'a href="' + esc(i.href) + '"' : 'button type="button"'} class="nav-item" data-id="${i.id}"${i.sec ? ' data-sec="1"' : ''} data-tip="${esc(i.t)}" ${i.href ? '' : 'data-a="nav"'}>${ic(i.i)}<span class="nav-label">${esc(i.t)}</span>${i.badge ? `<span class="nav-badge hide" id="nb-${i.id}" aria-live="polite">0</span>` : ''}</${i.href ? 'a' : 'button'}>`;
  nav.innerHTML = `${brand()}<div class="nav-list">${items.map(item).join('')}${more.length ? `<button type="button" class="nav-item nav-more" data-a="more" data-tip="المزيد" aria-haspopup="dialog">${ic('more')}<span class="nav-label">المزيد</span></button>` : ''}</div>
   ${status ? `<div class="nav-status"><p class="nav-h" id="sth">حالة النظام الآن</p><ul class="st-list" aria-labelledby="sth">${STATUS_ROWS.map(([k, t]) => `<li class="st" data-k="${k}" data-s=""><span class="dot" aria-hidden="true"></span><span class="st-k">${t}</span><span class="st-v">—</span></li>`).join('')}</ul></div>` : ''}
   <div class="nav-foot">${who ? `<p class="who">${who}</p>` : ''}${foot}<button type="button" class="nav-item" data-a="theme" data-tip="الوضع الفاتح/الداكن" aria-pressed="false">${ic('sun')}<span class="nav-label">تبديل المظهر</span></button><button type="button" class="nav-item" data-a="logout" data-tip="تسجيل الخروج">${ic('out')}<span class="nav-label">خروج</span></button></div>`;
  document.body.prepend(nav);
  const sk = document.createElement('a'); sk.className = 'skip'; sk.href = '#view'; sk.textContent = 'تخطي إلى المحتوى'; document.body.prepend(sk);
  ACT.more = () => {
    const d = modal(`<div class="sheet-list">${items.map(i => `<${i.href ? 'a href="' + esc(i.href) + '"' : 'button type="button" data-a="nav" data-sheet="1"'} class="nav-item" data-id="${i.id}">${ic(i.i)}<span class="nav-label">${esc(i.t)}</span></${i.href ? 'a' : 'button'}>`).join('')}<button type="button" class="nav-item" data-a="theme">${ic('sun')}<span class="nav-label">تبديل المظهر</span></button><button type="button" class="nav-item" data-a="logout">${ic('out')}<span class="nav-label">خروج</span></button></div>`, { title: 'القائمة' });
    d.addEventListener('click', e => { if (e.target.closest('[data-sheet]')) d.close(); });
  };
  return nav;
}
function setActive(id) { $$('.nav-item[data-id]').forEach(b => { if (b.dataset.id === id) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); }); }
function setStatus(k, text, s) { const r = $(`.st[data-k="${k}"]`); if (!r) return; r.dataset.s = s || ''; const v = $('.st-v', r); if (v.textContent !== text) v.textContent = text; r.title = r.querySelector('.st-k').textContent + ': ' + text; }
const SKEL = '<div class="skel" aria-hidden="true"><i></i><i></i><i></i></div>';

/* استعلام دوري يتوقف عند إخفاء التبويب (يوفّر الشبكة ويمنع تراكم الطلبات) */
function every(fn, ms, bag) {
  const id = setInterval(() => { if (!document.hidden) fn(); }, ms + Math.floor(Math.random() * 400));
  if (bag) bag.push(id); return id;
}
