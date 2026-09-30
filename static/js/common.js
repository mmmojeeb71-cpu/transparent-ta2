const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = s => { s = Math.max(0, Math.round(s)); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); };

function toast(msg, err) {
  const t = document.createElement('div');
  t.className = 'toast' + (err ? ' err' : ''); t.textContent = msg; t.setAttribute('role', 'status');
  document.body.appendChild(t); setTimeout(() => t.remove(), 3200);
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
  return d;
}
async function act(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r; } catch (e) { toast(e.message, true); } }

// معرّف الجهاز: يعمل حتى على http (بدون crypto.randomUUID) ويُحفظ في localStorage + cookie
function deviceId() {
  const m = document.cookie.match(/tta_dev=([\w-]+)/);
  let id = localStorage.getItem('tta_dev') || (m && m[1]);
  if (!id) { const a = new Uint8Array(16); crypto.getRandomValues(a); id = [...a].map(x => x.toString(16).padStart(2, '0')).join(''); }
  localStorage.setItem('tta_dev', id);
  document.cookie = 'tta_dev=' + id + ';max-age=315360000;path=/;SameSite=Lax';
  return id;
}

// حلقة العدّ التنازلي
function ring(el, rem, total, label) {
  const C = 2 * Math.PI * 54, p = total > 0 ? Math.max(0, Math.min(1, rem / total)) : 0;
  el.className = 'ringbox ' + (rem <= 0 ? 'ended' : rem <= 30 ? 'warn' : '');
  el.innerHTML = `<svg viewBox="0 0 120 120" class="ring" aria-hidden="true"><circle cx="60" cy="60" r="54" class="rt"/><circle cx="60" cy="60" r="54" class="rp" style="stroke-dasharray:${C};stroke-dashoffset:${C * (1 - p)}"/></svg><div class="rc"><b>${fmt(rem)}</b><span>${esc(label || '')}</span></div>`;
}

const LOGO = `<svg viewBox="0 0 48 48" aria-hidden="true"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ee0d0"/><stop offset="1" stop-color="#f6bb5c"/></linearGradient></defs><circle cx="24" cy="24" r="20" fill="rgba(214,244,250,.08)" stroke="url(#g)" stroke-width="2.5"/><path d="M15 25l6 6 12-13" fill="none" stroke="url(#g)" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const brand = () => `<div class="brand">${LOGO}<div><b>Transparent TA</b><small>تحضير المعيد الشفاف</small></div></div>`;

// ───────── أدوات v2 ─────────
async function download(path, name) {
  const r = await fetch(path, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } });
  if (!r.ok) { let m = 'تعذّر التنزيل'; try { m = (await r.json()).detail || m; } catch (e) {} return toast(m, true); }
  let fn = name; const cd = r.headers.get('Content-Disposition') || '', m = cd.match(/filename\*=UTF-8''([^;]+)/) || cd.match(/filename="?([^";]+)/);
  if (m) try { fn = decodeURIComponent(m[1]); } catch (e) { fn = m[1]; }
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = fn; document.body.appendChild(a); a.click(); a.remove();
}

function modal(html, opts = {}) {
  const bg = document.createElement('div'); bg.className = 'modal-bg';
  bg.innerHTML = `<div class="modal ${opts.wide ? 'wide' : ''}" role="dialog" aria-modal="true"><button class="x" aria-label="إغلاق">✕</button>${html}</div>`;
  const close = () => bg.remove();
  bg.onclick = e => { if (e.target === bg) close(); };
  bg.querySelector('.x').onclick = close;
  document.body.appendChild(bg);
  bg.close = close; return bg;
}

const BADGE = { 'حاضر': 'ok', 'ناجح': 'ok', 'فعّال': 'ok', 'فعّالة': 'ok', 'معتمدة': 'ok', 'نجاح': 'ok', 'منتظم': 'ok', 'مربوط': 'ok', 'مسموح': 'ok',
  'غائب': 'bad', 'راسب': 'bad', 'حرج': 'bad', 'معطّل': 'bad', 'ملاغاة': 'bad', 'فشل': 'bad', 'ممنوع': 'bad', 'معرَّض للحرمان': 'bad',
  'متأخر': 'warn', 'تحذير': 'warn', 'بانتظار الموافقة': 'warn', 'معذور': 'info', 'ملغاة': 'bad' };
function cell(v) { const s = String(v ?? ''); return BADGE[s] ? `<span class="badge ${BADGE[s]}">${esc(s)}</span>` : esc(s); }

function tbl(cols, rows, { max = 500, raw = false } = {}) {
  if (!rows.length) return '<p class="muted">لا توجد بيانات</p>';
  const shown = rows.slice(0, max);
  return `<div class="scroll"><table><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>` +
    shown.map(r => `<tr>${r.map(v => `<td>${raw ? v : cell(v)}</td>`).join('')}</tr>`).join('') + '</tbody></table></div>' +
    (rows.length > max ? `<p class="muted">يعرض أول ${max} من ${rows.length} صف. التصدير يشمل الكل.</p>` : `<p class="muted">${rows.length} صف</p>`);
}

const LVL = { info: ['عادي', ''], warning: ['تحذير', 'warn'], critical: ['حرج', 'bad'] };
const lvlBadge = l => `<span class="badge ${LVL[l]?.[1] || ''}">${LVL[l]?.[0] || l}</span>`;
const sel = (id, opts, cur, ph) => `<select id="${id}">${ph ? `<option value="">${ph}</option>` : ''}${opts.map(o => `<option value="${o[0]}" ${String(o[0]) === String(cur) ? 'selected' : ''}>${esc(o[1])}</option>`).join('')}</select>`;
