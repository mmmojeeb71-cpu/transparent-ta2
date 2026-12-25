/* AL-MUJEEB · Transparent TA — أدوات الواجهة المشتركة (بدون أي style مضمّن) */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = s => { s = Math.max(0, Math.round(s)); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); };
const isStaff = r => r === 'admin' || r === 'teacher';
const ltr = s => `<span class="ltr">${esc(s)}</span>`;

/* ───── أيقونات SVG (sprite) ───── */
const ICONS = {
  globe: 'M12 22a10 10 0 100-20 10 10 0 000 20zM2 12h20M12 2a15 15 0 010 20 15 15 0 010-20z',
  back: 'M9 6l6 6-6 6',
  play: 'M8 5l11 7-11 7z',
  file: 'M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8zM14 3v5h5M9 13h6M9 17h6',
  dl: 'M12 3v12m0 0l-4-4m4 4l4-4M5 21h14',
  app: 'M7 2h10a2 2 0 012 2v16a2 2 0 01-2 2H7a2 2 0 01-2-2V4a2 2 0 012-2zM11 18h2',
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
  chat: 'M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z',
  tree: 'M12 3v6M5 21v-6a2 2 0 012-2h10a2 2 0 012 2v6M3 21h4M10 21h4M17 21h4M9 3h6v4H9z',
  cal: 'M3 5h18v16H3zM3 10h18M8 3v4M16 3v4',
  edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4z',
  folder: 'M3 6a2 2 0 012-2h4l2 2h8a2 2 0 012 2v10a2 2 0 01-2 2H5a2 2 0 01-2-2z',
  inbox: 'M22 12h-6l-2 3h-4l-2-3H2M5.5 5h13l3.5 7v6a2 2 0 01-2 2H4a2 2 0 01-2-2v-6z',
  db: 'M12 8c4.4 0 8-1.3 8-3s-3.6-3-8-3-8 1.3-8 3 3.6 3 8 3zM4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  card: 'M2 5h20v14H2zM2 10h20',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  image: 'M3 3h18v18H3zM8.5 10a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM21 15l-5-5L5 21',
  star: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z',
};
const ic = (n, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="${ICONS[n]}"/></svg>`;

const LOGO = '<img class="brand-logo" src="/static/img/icon-192.png" width="44" height="44" alt="" decoding="async">';
const brand = cls => `<div class="${cls || 'nav-brand'}">${LOGO}<div><b>Transparent TA</b><small>AL-MUJEEB · تحضير المعيد الشفاف</small></div></div>`;

/* ───── إشعارات (منطقة حيّة) ───── */
let UPL_ERR = { m: '', t: 0 };
const e_dup = (msg, err) => err ? (msg === UPL_ERR.m && Date.now() - UPL_ERR.t < 2000) : (Date.now() - UPL_OK < 1500 && /^(تم|تمّ|أُرسل|رُفع|حُفظ)/.test(msg || '') && (msg || '').length < 24);
function toast(msg, err) {
  if (e_dup(msg, err)) return;
  let box = $('#toasts');
  if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'toasts'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
  const t = document.createElement('div');
  t.className = 'toast' + (err ? ' err' : ''); t.textContent = msg;
  if (err) t.setAttribute('role', 'alert');
  box.appendChild(t); setTimeout(() => t.remove(), err ? 6000 : 3200);
}

const _tmo = (ms) => new Promise(r => setTimeout(() => r(null), ms));
async function fcmDrop(tok) {                              // فك ربط جهاز التطبيق قبل الخروج كي لا تصله إشعارات هذا الحساب
  try {
    if (!inApp() || !tok) return;
    const ft = await Promise.race([window.flutter_inappwebview.callHandler('fcmToken'), _tmo(2000)]);
    if (ft) await Promise.race([fetch('/api/fcm/unregister', { method: 'POST', headers: { Authorization: 'Bearer ' + tok, 'Content-Type': 'application/json' }, body: JSON.stringify({ token: ft }) }), _tmo(2500)]);
  } catch (e) { }
}
function logout(skipCall) {
  const tok = localStorage.getItem('tta_token');
  const fin = () => { localStorage.removeItem('tta_token'); try { localStorage.removeItem('tta_g'); } catch (e) { } location.href = '/'; };
  const call = () => { if (!skipCall) fetch('/api/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + tok } }).catch(() => {}); };
  if (inApp() && !skipCall) { fcmDrop(tok).then(() => { call(); fin(); }, () => { call(); fin(); }); return; }
  call(); fin();
}

const NETERR = 'تعذّر الاتصال بالخادم. تحقق من الإنترنت وأعد المحاولة (قد يكون الخادم يعيد التشغيل أو الملف كبيراً).';
/* رفع ملفات مع شريط تقدّم ورسائل واضحة: جارٍ الرفع ← تمّ الرفع بنجاح / فشل الرفع + السبب */
let UPL = null, UPL_OK = 0;
function uplShow(msg, cls) {
  let box = $('#toasts'); if (!box) { toast(''); box = $('#toasts'); if (box.lastChild) box.lastChild.remove(); }
  if (!UPL || !UPL.isConnected) { UPL = document.createElement('div'); UPL.setAttribute('role', 'status'); box.appendChild(UPL); }
  UPL.className = 'toast upl ' + (cls || ''); UPL.textContent = msg; return UPL;
}
function uplEnd(el, msg, cls, ms) { uplShow(msg, cls); const t = UPL; UPL = null; setTimeout(() => t.remove(), ms); }
function xhrUpload(path, method, headers, form, onp) {
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest(); x.open(method, path); x.responseType = 'text'; x.timeout = 10 * 60 * 1000;
    Object.keys(headers).forEach(k => x.setRequestHeader(k, headers[k]));
    let size = 0; try { form.forEach(v => { if (v && v.size) size += v.size; }); } catch (e) {}
    const mb = size > 1048576 ? ' (' + (size / 1048576).toFixed(1) + ' MB)' : '';
    if (!onp) uplShow('⏳ جارٍ الرفع' + mb + '… 0%', 'busy');
    x.upload.onprogress = e => { if (e.lengthComputable && onp) onp(e.loaded / e.total); else if (e.lengthComputable) uplShow('⏳ جارٍ الرفع' + mb + '… ' + Math.round(e.loaded * 100 / e.total) + '%' + (e.loaded >= e.total ? ' — جارٍ الحفظ' : ''), 'busy'); };
    x.onload = () => { let d = null; try { d = JSON.parse(x.responseText); } catch (e) {}
      if (x.status >= 200 && x.status < 300) { (onp ? () => {} : uplEnd)(null, '✓ تمّ الرفع بنجاح', 'ok', 2500); UPL_OK = Date.now(); res({ status: x.status, d }); }
      else { const why = x.status === 413 ? 'الملف أكبر من الحد المسموح' : (d && typeof d.detail === 'string' ? d.detail : 'خطأ من الخادم (' + x.status + ')');
        UPL_ERR = { m: why, t: Date.now() }; (onp ? () => {} : uplEnd)(null, '✗ فشل الرفع: ' + why, 'err', 7000); res({ status: x.status, d, failed: true }); } };
    x.onerror = x.ontimeout = () => { UPL_ERR = { m: NETERR, t: Date.now() }; (onp ? () => {} : uplEnd)(null, '✗ فشل الرفع: ' + NETERR, 'err', 8000); rej(new Error(NETERR)); };
    x.send(form);
  });
}
function reportProblem(path, status, message, method) {      // يُبلغ المساعد (إن وُجد) بمشكلة ظهرت للمستخدم؛ لا يفعل شيئاً بدونه
  try { if (!/^\/api\/(assistant|notifications|profile\/\d)/.test(path)) window.dispatchEvent(new CustomEvent('tta:problem', { detail: { path, status, message, method } })); } catch (e) { }
}
/* لون الحساب حسب الجنس (ورديّ للبنات) — الخادم هو المصدر؛ نخزّن للتطبيق المبكر في theme.js فقط */
function applyGender(g) {
  g = g === 'f' ? 'f' : '';
  try { if (g) localStorage.setItem('tta_g', g); else localStorage.removeItem('tta_g'); } catch (e) { }
  if (g) document.documentElement.setAttribute('data-g', g); else document.documentElement.removeAttribute('data-g');
}
async function api(path, { method = 'GET', body, form, signal, onProgress } = {}) {
  const h = {}, t = localStorage.getItem('tta_token');
  if (t) h.Authorization = 'Bearer ' + t;
  if (body) h['Content-Type'] = 'application/json';
  let status, d = null, ok;
  if (form) {
    const r = await xhrUpload(path, method, h, form, onProgress); status = r.status; d = r.d; ok = status >= 200 && status < 300;
    if (status === 401 && !path.includes('/login')) { logout(true); return new Promise(() => {}); }
    if (!ok) { const e = new Error(status === 413 ? 'الملف أكبر من الحد المسموح' : typeof d?.detail === 'string' ? d.detail : 'حدث خطأ غير متوقع'); e.shown = true; e.status = status; reportProblem(path, status, e.message, method); throw e; }
    return d;
  }
  let r; try { r = await fetch(path, { method, headers: h, body: body ? JSON.stringify(body) : undefined, signal }); } catch (e) { if (e && e.name === 'AbortError') throw e; const ne = new Error(NETERR); ne.status = 0; reportProblem(path, 0, NETERR, method); throw ne; }
  if (r.status === 401 && !path.includes('/login')) { logout(true); return new Promise(() => {}); }
  try { d = await r.json(); } catch (e) {}
  if (!r.ok) { const e = new Error(typeof d?.detail === 'string' ? d.detail : 'حدث خطأ غير متوقع'); e.status = r.status; reportProblem(path, r.status, e.message, method); throw e; }
  if (path === '/api/me' && d && typeof d === 'object') applyGender(d.g);
  return d;
}
async function act(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r === undefined ? true : r; } catch (e) { toast(e.message, true); } }
const soft = async (path, d = []) => { try { return await api(path); } catch (e) { return d; } };

function dlName(cd, fallback, type) {
  let n = '';
  const m5 = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(cd || ''), m2 = /filename\s*=\s*"?([^";]+)"?/i.exec(cd || '');
  try { if (m5) n = decodeURIComponent(m5[1]); else if (m2) n = m2[1]; } catch (e) { n = ''; }
  n = (n || fallback || 'file').replace(/[\\/:*?"<>|]+/g, '_').trim() || 'file';
  if (!/\.[A-Za-z0-9]{1,6}$/.test(n)) {
    const X = { 'application/pdf': 'pdf', 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif', 'text/plain': 'txt', 'video/mp4': 'mp4', 'audio/mpeg': 'mp3', 'application/zip': 'zip', 'application/msword': 'doc', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx', 'application/vnd.ms-powerpoint': 'ppt', 'application/vnd.ms-excel': 'xls' };
    const e = X[(type || '').split(';')[0]]; if (e) n += '.' + e;
  }
  return n;
}
/* ───── سجل التنزيلات (المتصفح): اسم/حجم/وقت/حالة لكل تنزيل؛ الملف نفسه يحفظه المتصفح في مجلد التنزيلات. في التطبيق تُعرض قائمة التطبيق الأصلية ───── */
const DLLOG = { k: 'tta_dl_log', run: 0 };
function dlRead() { try { const a = JSON.parse(localStorage.getItem(DLLOG.k) || '[]'); return Array.isArray(a) ? a.filter(x => x && typeof x.n === 'string') : []; } catch (e) { return []; } }
function dlWrite(a) { try { localStorage.setItem(DLLOG.k, JSON.stringify(a.slice(0, 50))); } catch (e) { } }
function dlBadge() { const b = $('#tb-dl'); if (!b) return; let c = b.querySelector('.tb-badge'); if (!c) { c = document.createElement('span'); c.className = 'tb-badge hide'; b.appendChild(c); } c.textContent = String(DLLOG.run); c.classList.toggle('hide', !DLLOG.run); }
const dlKind = n => /\.(png|jpe?g|gif|webp|bmp|svg|heic)$/i.test(n) ? 'img' : /\.(mp4|webm|mov|mkv|avi|m4v|3gp)$/i.test(n) ? 'vid' : 'file';
function dlRec(id, patch) { const a = dlRead(), i = a.findIndex(x => x.id === id); if (i < 0) a.unshift({ id, n: '', at: Date.now(), st: 'run', sz: 0, ...patch }); else Object.assign(a[i], patch); dlWrite(a); }
const inApp = () => !!(window.flutter_inappwebview && typeof window.flutter_inappwebview.callHandler === 'function' && /TTAApp/.test(navigator.userAgent));
function dlOpen() {
  if (inApp()) { window.flutter_inappwebview.callHandler('downloads'); return; }
  const fmt = n => n < 1024 ? n + ' B' : n < 1048576 ? Math.round(n / 1024) + ' KB' : (n / 1048576).toFixed(1) + ' MB';
  const all = dlRead(), F = [['all', 'الكل'], ['file', 'الملفات'], ['img', 'الصور'], ['vid', 'الفيديو']];
  let cur = 'all';
  const draw = () => {
  const rows = cur === 'all' ? all : all.filter(x => dlKind(x.n) === cur);
  const body = rows.length ? `<ul class="dl-list" style="list-style:none;padding:0;margin:0">${rows.map(x => `<li class="dl-i" style="display:flex;gap:10px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line,#ddd)"><span aria-hidden="true">${x.st === 'done' ? { img: '🖼️', vid: '🎬', file: '📄' }[dlKind(x.n)] : x.st === 'fail' ? '⚠️' : '⏳'}</span><span style="flex:1;min-width:0"><b style="display:block;overflow-wrap:anywhere">${esc(x.n)}</b><small class="muted">${x.st === 'done' ? fmt(x.sz || 0) : x.st === 'fail' ? 'فشل التنزيل' : 'جارٍ التنزيل…'} · ${esc(new Date(x.at).toLocaleString('ar'))}</small></span></li>`).join('')}</ul>
    <p class="muted mt-3">تُحفظ الملفات في مجلد «التنزيلات» على جهازك (يحدّده المتصفح). افتحها من هناك أو من قائمة تنزيلات المتصفح.</p><p class="mt-2"><button type="button" class="btn" id="dlclr">مسح السجل</button></p>`
    : '<p class="muted">لا توجد تنزيلات بعد. عند تنزيل أي ملف من المنصة يظهر هنا.</p>';
  return body;
  };
  const m = modal('<div class="dl-f" role="tablist" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">' + F.map(f => `<button type="button" class="btn sm" role="tab" data-f="${f[0]}" aria-selected="${f[0] === 'all'}">${f[1]}</button>`).join('') + '</div><div id="dlbody"></div>', { title: 'التنزيلات' });
  const put = () => { m.querySelector('#dlbody').innerHTML = draw(); m.querySelectorAll('[data-f]').forEach(b => { const on = b.dataset.f === cur; b.setAttribute('aria-selected', on); b.classList.toggle('pri', on); }); const c = m.querySelector('#dlclr'); if (c) c.onclick = () => { dlWrite([]); m.close(); toast('تم مسح السجل'); }; };
  m.querySelectorAll('[data-f]').forEach(b => { b.onclick = () => { cur = b.dataset.f; put(); }; }); put();
}
async function download(path, name) {
  const id = 'd' + Date.now() + Math.random().toString(36).slice(2, 6); DLLOG.run++; dlBadge(); dlRec(id, { n: name || 'file' });
  toast('بدأ التنزيل…');
  const fin = (st, patch) => { DLLOG.run = Math.max(0, DLLOG.run - 1); dlBadge(); dlRec(id, { st, ...patch }); };
  try { await download0(path, name, id, fin); } catch (e) { fin('fail', {}); throw e; }
}
async function download0(path, name, id, fin) {
  const r = await fetch(path, { headers: { Authorization: 'Bearer ' + localStorage.getItem('tta_token') } });
  if (!r.ok) { fin('fail', {}); return toast('تعذّر التنزيل', true); }
  let b = await r.blob(), nm = dlName(r.headers.get('Content-Disposition'), name, b.type || r.headers.get('Content-Type'));
  if (!/\.[A-Za-z0-9]{1,6}$/.test(nm)) {            // بلا امتداد: نتعرّف عليه من بايتات الملف نفسه
    const h = new Uint8Array(await b.slice(0, 12).arrayBuffer()), t = String.fromCharCode(...h);
    const e = t.startsWith('%PDF') ? 'pdf' : t.startsWith('\x89PNG') ? 'png' : t.startsWith('\xff\xd8\xff') ? 'jpg' : t.startsWith('GIF8') ? 'gif' : t.startsWith('PK') ? 'zip' : t.startsWith('\xd0\xcf\x11\xe0') ? 'doc' : '';
    if (e) nm += '.' + e;
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(b);
  a.download = nm; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  fin('done', { n: nm, sz: b.size });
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
    el.innerHTML = `<svg viewBox="0 0 120 120" class="ring" aria-hidden="true"><circle cx="60" cy="60" r="54" class="rt"/><circle cx="60" cy="60" r="54" class="rp" stroke="currentColor" stroke-dasharray="${RING_C.toFixed(1)}" stroke-dashoffset="${RING_C.toFixed(1)}"/></svg><div class="rc"><b></b><span></span></div>`;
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

/* تصدير CSV آمن: تحييد خلايا النص التي تبدأ بـ = + - @ أو tab/CR (حقن صيغ Excel) + BOM لعرض العربية */
function csvOut(rows, name) {
  const cl = c => { let v = c == null ? '' : String(c); if (typeof c === 'string' && /^[=+\-@\t\r]/.test(v)) v = "'" + v; return '"' + v.replace(/"/g, '""') + '"'; };
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cl).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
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
  let pr = 0;
  const item = i => `<${i.href ? 'a href="' + esc(i.href) + '"' : 'button type="button"'} class="nav-item${!i.sec && pr++ >= 3 ? ' nav-x' : ''}" data-id="${i.id}"${i.sec ? ' data-sec="1"' : ''} data-tip="${esc(i.t)}" ${i.href ? '' : 'data-a="nav"'}>${ic(i.i)}<span class="nav-label">${esc(i.t)}</span>${i.badge ? `<span class="nav-badge hide" id="nb-${i.id}" aria-live="polite">0</span>` : ''}</${i.href ? 'a' : 'button'}>`;
  nav.innerHTML = `${brand()}<div class="nav-list">${items.map(item).join('')}${items.length > 3 ? `<button type="button" class="nav-item nav-more" data-a="more" data-tip="المزيد" aria-haspopup="dialog">${ic('more')}<span class="nav-label">المزيد</span></button>` : ''}</div>
   ${status ? `<details class="nav-status"><summary class="nav-h" id="sth"><span class="nav-sum-dot" aria-hidden="true"></span>حالة النظام الآن</summary><ul class="st-list" aria-labelledby="sth">${STATUS_ROWS.map(([k, t]) => `<li class="st" data-k="${k}" data-s=""><span class="dot" aria-hidden="true"></span><span class="st-k">${t}</span><span class="st-v">—</span></li>`).join('')}</ul></details>` : ''}
   <div class="nav-foot">${who ? `<p class="who">${who}</p>` : ''}${foot}<a href="/support" class="nav-item" data-tip="الدعم والإشعارات">${ic('bell')}<span class="nav-label">الدعم والإشعارات</span></a><button type="button" class="nav-item" data-a="theme" data-tip="الوضع الفاتح/الداكن" aria-pressed="false">${ic('sun')}<span class="nav-label">تبديل المظهر</span></button><button type="button" class="nav-item" data-a="logout" data-tip="تسجيل الخروج">${ic('out')}<span class="nav-label">خروج</span></button></div>`;
  document.body.prepend(nav);
  buildTopbar(items, who);
  addBack();
  const sk = document.createElement('a'); sk.className = 'skip'; sk.href = '#view'; sk.textContent = 'تخطي إلى المحتوى'; document.body.prepend(sk);
  ACT.more = () => {
    const d = modal(`<div class="sheet-list">${items.map(i => `<${i.href ? 'a href="' + esc(i.href) + '"' : 'button type="button" data-a="nav" data-sheet="1"'} class="nav-item" data-id="${i.id}">${ic(i.i)}<span class="nav-label">${esc(i.t)}</span></${i.href ? 'a' : 'button'}>`).join('')}<button type="button" class="nav-item" data-a="theme">${ic('sun')}<span class="nav-label">تبديل المظهر</span></button><button type="button" class="nav-item" data-a="logout">${ic('out')}<span class="nav-label">خروج</span></button></div>`, { title: 'القائمة' });
    d.addEventListener('click', e => { if (e.target.closest('[data-sheet]')) d.close(); });
  };
  return nav;
}

/* ── الشريط العلوي: مسار التنقل + عنوان الصفحة ووصفها + الإشعارات + قائمة الحساب (واجهة فقط؛ لا تغيّر أي منطق) ── */
const PAGE_DESC = {
  'لوحة القيادة': 'ملخص حي لمحاضراتك وطلابك وآخر التنبيهات.', 'الطلاب والدفعات': 'إدارة الدفعات والطلاب وحساباتهم.', 'التحضير': 'فتح بوابة التحضير ومتابعة الحاضرين لحظة بلحظة.',
  'الكويزات': 'إنشاء الاختبارات الإلكترونية وإدارتها ومراجعة المحاولات.', 'المواد والمجتمع': 'رفع المواد التعليمية وإدارة الروابط والمجتمع.', 'التقارير': 'تقارير الحضور والنتائج قابلة للتصدير والطباعة.',
  'الصلاحيات': 'منح الصلاحيات وسحبها ضمن حدود نطاقك.', 'الأمان والتدقيق': 'تنبيهات تحتاج مراجعة بشرية وسجل العمليات.', 'الإعدادات': 'إعدادات الحساب والبريد والمزامنة.',
  'نظرة عامة': 'ملخص مؤسستك وأحدث نشاطها.', 'الدردشة وغرف الاجتماع': 'تواصل داخلي بين الإدارة والموظفين وأولياء الأمور.', 'الهيكل': 'الأقسام والصفوف والوحدات وأعضاء كل وحدة.',
  'طلاب فصلي': 'كشف بطلاب الفصل أو الوحدة المسندة إليك.', 'الاختبارات والدرجات': 'الاختبارات والواجبات ورصد الدرجات ونشرها.', 'المحتوى والتعاميم': 'ما تنشره لطلاب وحدتك.', 'شؤون المدرسة': 'بيانات المدرسة والمقررات والجدول والنتائج والطلاب والكادر.', 'أبنائي': 'نتائج أبنائك وحضورهم وسلوكهم.',
  'المستخدمون': 'الموظفون والطلاب وأولياء الأمور في مؤسستك.', 'الإحصائيات والتقارير': 'أرقام حقيقية عن مؤسستك قابلة للطباعة.', 'طلبات القبول': 'مراجعة طلبات الالتحاق وقبولها أو رفضها.',
  'متابعة الحفظ': 'سجل الحفظ والمراجعة لكل طالب.', 'الهوية والموقع': 'الشعار والبنر والألوان وموقع المؤسسة على الخريطة.', 'الإعدادات والقوالب': 'إعدادات المؤسسة وقوالب الهياكل الجاهزة.',
  'سجل التدقيق': 'من فعل ماذا ومتى داخل مؤسستك.', 'النسخ الاحتياطي': 'إنشاء النسخ واستعادتها ضمن صلاحياتك.', 'الاشتراك': 'باقتك واستهلاكك وفواتيرك.', 'كلمة السر': 'تغيير كلمة مرور حسابك.',
  'المعمل': 'حضورك وكويز الحصة الجارية.', 'التحضير أونلاين': 'سجّل حضورك وأجب عن الكويز الجاري.', 'المواد': 'المواد التي نشرها أساتذتك.', 'المجتمع': 'روابط ومناقشات مقرراتك.', 'سجلّي': 'حضورك ونتائجك السابقة.', 'مؤسستي': 'درجاتك وحضورك وتعاميم فصلك.',
  'المعيدون والدكاترة': 'حسابات المعيدين والدكاترة على المنصة.', 'المؤسسات والطلبات': 'طلبات تسجيل المؤسسات ومراجعتها.', 'الاشتراكات والفوترة': 'الباقات والاشتراكات والفواتير والكوبونات.', 'البنية والنسخ الاحتياطي': 'حالة الخادم والنسخ الاحتياطي الكامل والاستعادة.', 'إعدادات المنصة': 'الإعدادات العامة للمنصة.', 'الأحداث': 'سجل أحداث المنصة.'
};
function pageRoleLabel(who) { const d = document.createElement('div'); d.innerHTML = who || ''; return { name: (d.querySelector('b') || {}).textContent || '', role: d.textContent.replace((d.querySelector('b') || {}).textContent || '', '').trim() }; }
function buildTopbar(items, who) {
  const main = document.getElementById('main'); if (!main || document.getElementById('topbar')) return;
  const u = pageRoleLabel(who), ini = (u.name || '؟').trim().charAt(0);
  const h = document.createElement('header'); h.id = 'topbar'; h.className = 'topbar';
  h.innerHTML = `<div class="tb-title"><nav class="crumbs" aria-label="مسار التنقل"><a href="/">الرئيسية</a><span aria-hidden="true">›</span><span id="tb-sec">${esc(document.title.split(' — ')[0] || '')}</span><span aria-hidden="true" class="tb-sep2" hidden>›</span><span id="tb-cur" hidden></span></nav><p id="tb-desc" class="tb-desc"></p></div>
  <div class="tb-tools"><button type="button" class="tb-btn" id="tb-dl" data-a="dls" aria-label="التنزيلات" data-tip="التنزيلات">${ic('dl')}</button><span class="tb-nw"><a class="tb-btn" href="/support" id="tb-bell" role="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="tb-nd" aria-label="الإشعارات" data-tip="الإشعارات">${ic('bell')}<span class="tb-badge hide" id="tb-cnt" aria-live="polite">0</span></a>
  <div class="nd" id="tb-nd" role="dialog" aria-label="الإشعارات" hidden></div></span>
  <div class="tb-user"><button type="button" class="tb-chip" id="tb-um" aria-haspopup="menu" aria-expanded="false"><span class="tb-av" aria-hidden="true">${esc(ini)}</span><span class="tb-who"><b>${esc(u.name)}</b><small>${esc(u.role)}</small></span></button>
  <div class="tb-menu" id="tb-menu" role="menu" hidden><a role="menuitem" href="/support">${ic('bell')}الدعم والإشعارات</a><button role="menuitem" type="button" data-a="dls">${ic('dl')}التنزيلات</button><button role="menuitem" type="button" data-a="tg">${ic('send')}ربط تيليجرام</button><button role="menuitem" type="button" data-a="lang">${ic('globe')}اللغة</button><button role="menuitem" type="button" data-a="theme">${ic('sun')}تبديل المظهر</button><button role="menuitem" type="button" data-a="logout">${ic('out')}تسجيل الخروج</button></div></div></div>`;
  main.insertBefore(h, main.firstChild);
  const um = h.querySelector('#tb-um'), mn = h.querySelector('#tb-menu');
  const close = () => { mn.hidden = true; um.setAttribute('aria-expanded', 'false'); };
  um.onclick = e => { e.stopPropagation(); const o = mn.hidden; mn.hidden = !o; um.setAttribute('aria-expanded', String(o)); if (o) mn.querySelector('a,button').focus(); };
  document.addEventListener('click', e => { if (!mn.hidden && !e.target.closest('.tb-user')) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !mn.hidden) { close(); um.focus(); } });
  const titles = {}; items.forEach(i => { titles[i.id] = i.t; });
  window.__tbTitles = titles;
  // عدّاد الإشعارات غير المقروءة (طلب خفيف؛ يتجاهل الفشل)
  const poll = () => { if (document.hidden) return; api('/api/notifications?limit=1').then(j => { const c = h.querySelector('#tb-cnt'); const n = (j && j.unread) || 0; c.textContent = n > 99 ? '99+' : n; c.classList.toggle('hide', !n); }).catch(() => {}); };
  poll(); setInterval(poll, 90000);
  initBell(h, poll);
  setTimeout(notifPrompt, 2500);
  setTimeout(() => window.ttaFcmSync && window.ttaFcmSync(), 1500);
}
function syncTopbar(id) {
  const t = (window.__tbTitles || {})[id]; if (!t) return;
  const sec = document.getElementById('tb-sec'); if (sec) sec.textContent = t;
  const d = document.getElementById('tb-desc'); if (d) d.textContent = PAGE_DESC[t] || '';
}
function setActive(id) {
  if (window.__cur === undefined) { window.__first = id; window.__cur = id; try { history.replaceState({ t: id }, '', '#' + id); } catch (e) {} }
  else if (id !== window.__cur) { window.__cur = id; if (!window.__pop) { try { history.pushState({ t: id }, '', '#' + id); } catch (e) {} } }
  syncBack(); syncTopbar(id);
  $$('.nav-item[data-id]').forEach(b => { if (b.dataset.id === id) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); }); }
/* ── زر الرجوع خطوة للخلف (يتتبع تنقل التبويبات أيضاً) ── */
function addBack() {
  const v = document.getElementById('view'); if (!v || document.getElementById('backbtn')) return;
  const b = document.createElement('button'); b.type = 'button'; b.id = 'backbtn'; b.className = 'btn sm back-btn'; b.dataset.a = 'back'; b.hidden = true;
  b.innerHTML = ic('back') + '<span>رجوع</span>'; b.setAttribute('aria-label', 'رجوع خطوة للخلف');
  v.parentNode.insertBefore(b, v);
  window.addEventListener('popstate', () => { const id = location.hash.slice(1) || window.__first; if (id && ACT.nav) { window.__pop = true; try { ACT.nav({ id }); } finally { setTimeout(() => { window.__pop = false; }, 0); } } });
}
function syncBack() { const b = document.getElementById('backbtn'); if (b) b.hidden = !(window.__cur && window.__cur !== window.__first) && history.length < 2; }
ACT.back = () => { if (window.__cur && window.__cur !== window.__first || history.length > 1) history.back(); else location.href = '/'; };
function setStatus(k, text, s) { const r = $(`.st[data-k="${k}"]`); if (!r) return; r.dataset.s = s || ''; const v = $('.st-v', r); if (v.textContent !== text) v.textContent = text; r.title = r.querySelector('.st-k').textContent + ': ' + text; }
const SKEL = '<div class="skel" aria-hidden="true"><i></i><i></i><i></i></div>';

/* استعلام دوري يتوقف عند إخفاء التبويب (يوفّر الشبكة ويمنع تراكم الطلبات) */
function every(fn, ms, bag) {
  const id = setInterval(() => { if (!document.hidden) fn(); }, ms + Math.floor(Math.random() * 400));
  if (bag) bag.push(id); return id;
}

/* ── فتح الروابط داخل المنصة مع خيار الفتح الخارجي ──
   المواقع التي تمنع العرض داخل صفحات أخرى (Discord وواتساب وتيليغرام وفيسبوك…) لا تُحمَّل في إطار؛ تظهر لها بطاقة بزر فتح خارجي.
   الإطار معزول (sandbox) وبلا مرجع (no-referrer)، ولا يُحمَّل أي رابط من أصل المنصة نفسه. وروابط غير http(s) تُرفض. */
const NOFRAME = /(^|\.)(discord\.com|discord\.gg|discordapp\.com|whatsapp\.com|wa\.me|t\.me|telegram\.me|telegram\.org|facebook\.com|fb\.com|instagram\.com|x\.com|twitter\.com|linkedin\.com|github\.com|zoom\.us|meet\.google\.com|teams\.microsoft\.com|tiktok\.com|snapchat\.com)$/i;
function safeUrl(u) { try { const x = new URL(String(u || ''), location.href); return /^https?:$/.test(x.protocol) ? x : null; } catch (e) { return null; } }
function embedUrl(x) {
  const h = x.hostname.replace(/^www\./, '');
  if (h === 'youtu.be' && x.pathname.length > 1) return 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(x.pathname.slice(1));
  if (/(^|\.)youtube\.com$/.test(h) && x.pathname === '/watch' && x.searchParams.get('v')) return 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(x.searchParams.get('v'));
  return x.href;
}
function openLink(url, title) {
  const x = safeUrl(url);
  if (!x) return toast('رابط غير صالح', true);
  const host = x.hostname.replace(/^www\./, ''), same = x.origin === location.origin, blocked = NOFRAME.test(host) || same;
  const ext = `<a class="btn pri" href="${esc(x.href)}" target="_blank" rel="noopener noreferrer">فتح خارجياً</a>`;
  const body = blocked
    ? `<p>هذا الموقع (<b class="ltr">${esc(host)}</b>) لا يسمح بعرضه داخل صفحات أخرى لأسباب أمنية، لذلك يُفتح في نافذة خارجية.</p><p class="mt-3">${ext}</p>`
    : `<div class="row between"><span class="muted ltr">${esc(host)}</span><span class="row">${ext}<button type="button" class="btn sm" data-a="olcopy" data-u="${esc(x.href)}">نسخ الرابط</button></span></div>
       <iframe class="linkframe mt-3" title="${esc(title || host)}" src="${esc(embedUrl(x))}" sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-presentation" referrerpolicy="no-referrer" loading="lazy" allowfullscreen></iframe>
       <p class="muted mt-2">إن ظهر الإطار فارغاً فالموقع يمنع العرض داخل المنصة؛ استخدم «فتح خارجياً».</p>`;
  const m = modal(body, { title: title || host });
  m.classList.add('wide');
  return m;
}
ACT.olink = d => openLink(d.u, d.t);
ACT.olcopy = d => { try { navigator.clipboard.writeText(d.u); toast('تم النسخ'); } catch (e) { toast('تعذّر النسخ', true); } };


/* ── هوية المؤسسة وطباعة التقارير بترويسة المؤسسة ── */
function applyBrand(b) {
  if (!b) return;
  const nb = document.querySelector('.nav-brand');
  if (nb && (b.logo || b.name)) nb.innerHTML = (b.logo ? `<img class="brand-logo" src="${esc(b.logo)}" alt="شعار ${esc(b.name)}">` : '') + `<div><b>${esc(b.name)}</b><small>${esc(b.tagline || 'Transparent TA')}</small></div>`;
  if (/^#[0-9a-fA-F]{6}$/.test(b.color || '')) { document.documentElement.style.setProperty('--brand', b.color); document.documentElement.dataset.instBrand = '1'; }
}

/* ───── عرض صور المؤسسة كاملة بلا قصّ، وتلوين جوانبها بلون حوافّ الصورة نفسها (دمج مع التصميم) ───── */
const FIT_SEL = 'img.inst-banner, img.brand-logo, img.brand-prev, img.pr-banner, img.pr-logo';
function edgeColors(img) {
  const w = 48, h = Math.max(8, Math.round(48 * (img.naturalHeight || 1) / (img.naturalWidth || 1))), c = document.createElement('canvas'); c.width = w; c.height = Math.min(h, 200);
  const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(img, 0, 0, c.width, c.height);
  const d = x.getImageData(0, 0, c.width, c.height).data, W = c.width, H = c.height;
  const avg = pts => { let r = 0, g = 0, b = 0, n = 0; pts.forEach(([px, py]) => { const k = (py * W + px) * 4; if (d[k + 3] > 40) { r += d[k]; g += d[k + 1]; b += d[k + 2]; n++; } }); return n ? `rgb(${Math.round(r / n)},${Math.round(g / n)},${Math.round(b / n)})` : ''; };
  const col = (x0, x1) => { const p = []; for (let i = x0; i < x1; i++) for (let j = 0; j < H; j++) p.push([i, j]); return p; };
  const row = (y0, y1) => { const p = []; for (let j = y0; j < y1; j++) for (let i = 0; i < W; i++) p.push([i, j]); return p; };
  const L = avg(col(0, 2)), R = avg(col(W - 2, W)), T = avg(row(0, 2)), B = avg(row(H - 2, H));
  return { l: L, r: R, t: T, b: B, all: avg([...col(0, 2), ...col(W - 2, W), ...row(0, 2), ...row(H - 2, H)]) };
}
function fitImg(img) {
  if (img.dataset.fit) return; img.dataset.fit = '1';
  img.addEventListener('error', () => { img.style.visibility = 'hidden'; });
  const go = () => {
    try {
      const key = 'edge:' + img.currentSrc; let e = null; try { e = JSON.parse(sessionStorage.getItem(key) || 'null'); } catch (z) {}
      if (!e) { e = edgeColors(img); try { sessionStorage.setItem(key, JSON.stringify(e)); } catch (z) {} }
      const bw = img.clientWidth || 1, bh = img.clientHeight || 1, wide = img.naturalWidth / img.naturalHeight > bw / bh;
      const a = wide ? (e.t || e.all) : (e.l || e.all), z = wide ? (e.b || e.all) : (e.r || e.all);
      img.style.objectFit = 'contain';
      if (a) img.style.background = a === z ? a : `linear-gradient(${wide ? 'to bottom' : 'to right'}, ${a}, ${z})`;
    } catch (err) { /* صورة من أصل آخر أو متصفح قديم: يبقى العرض الكامل بلا تلوين */ }
  };
  if (img.complete && img.naturalWidth) go(); else img.addEventListener('load', go, { once: true });
}
(function () {
  const scan = r => (r.matches && r.matches(FIT_SEL) ? [r] : []).concat([].slice.call(r.querySelectorAll ? r.querySelectorAll(FIT_SEL) : [])).forEach(fitImg);
  const start = () => { scan(document); new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && scan(n)))).observe(document.documentElement, { childList: true, subtree: true }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
function printDoc(title, html, b) {
  b = b || {}; $('#pr') && $('#pr').remove();
  const d = document.createElement('div'); d.id = 'pr'; d.className = 'print-sheet';
  const head = (b.show_banner && b.banner) ? `<img class="pr-banner" src="${esc(b.banner)}" alt="">` : '';
  d.innerHTML = `<header class="pr-head">${head}<div class="pr-id">${b.show_logo !== 0 && b.logo ? `<img class="pr-logo" src="${esc(b.logo)}" alt="">` : ''}<div><h1>${esc(b.name || '')}</h1><p>${esc([b.city, b.country].filter(Boolean).join(' — '))}${b.phone ? ' · ' + esc(b.phone) : ''}${b.email ? ' · ' + esc(b.email) : ''}</p></div></div><h2>${esc(title)}</h2><p class="pr-date">${new Date().toLocaleDateString('ar')}</p></header><div class="pr-body">${html}</div><footer class="pr-foot">${esc(b.print_footer || '')}</footer>`;
  document.body.appendChild(d); document.body.classList.add('printing');
  const done = () => { document.body.classList.remove('printing'); d.remove(); window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  const imgs = Array.from(d.querySelectorAll('img')).map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; }));
  Promise.all(imgs).then(() => setTimeout(() => window.print(), 100));
}

/* إلزام تغيير كلمة المرور عند أول دخول (حسابات الإضافة الجماعية): نافذة لا تُغلق قبل النجاح */
function mustChange(me) {
  if (!me || !me.must_change || document.getElementById('mcf')) return;
  const d = modal(`<p>لأمان حسابك، اختر كلمة مرور جديدة قبل المتابعة.</p><form id="mcf" autocomplete="off" novalidate>
    <label for="mco">كلمة المرور الحالية (التي استلمتها)</label><input id="mco" type="password" dir="ltr" autocomplete="current-password" required>
    <label for="mcn">كلمة المرور الجديدة (8 أحرف على الأقل)</label><input id="mcn" type="password" dir="ltr" autocomplete="new-password" minlength="8" required>
    <label for="mcr">أعد كتابتها</label><input id="mcr" type="password" dir="ltr" autocomplete="new-password" required>
    <p class="tx-danger hide" id="mce" role="alert"></p><button class="btn pri block mt-3" type="submit">حفظ ومتابعة</button></form>`, { title: 'تغيير كلمة المرور' });
  d.addEventListener('cancel', e => e.preventDefault());
  d.addEventListener('close', () => { if (me.must_change) setTimeout(() => mustChange(me), 0); });
  d.querySelector('[data-a="mclose"]')?.remove();
  d.querySelector('#mcf').onsubmit = async e => {
    e.preventDefault(); const er = d.querySelector('#mce'); er.classList.add('hide');
    if (d.querySelector('#mcn').value !== d.querySelector('#mcr').value) { er.textContent = 'كلمتا المرور غير متطابقتين'; return er.classList.remove('hide'); }
    try { await api('/api/change-password', { method: 'POST', body: { old: d.querySelector('#mco').value, new: d.querySelector('#mcn').value } }); me.must_change = false; d.close(); toast('تم تغيير كلمة المرور'); }
    catch (x) { er.textContent = x.message; er.classList.remove('hide'); }
  };
}

/* وسم ترويسة الصفحة التي يليها شريط مؤشرات بالصنف hero (بدل :has غير المدعوم في متصفحات قديمة) */
(() => {
  const mark = () => document.querySelectorAll('.page-head + .kpis').forEach(k => { const h = k.previousElementSibling; if (h && !h.classList.contains('hero')) h.classList.add('hero'); });
  const go = () => { mark(); new MutationObserver(() => mark()).observe(document.body, { childList: true, subtree: true }); };
  if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
})();

/* ── قائمة الإشعارات المنسدلة (بدل فتح صفحة منفصلة؛ «عرض الكل» يفتح الصفحة الكاملة) + تفعيل إشعارات الجوال ── */
const ND_ICON = { announce: '📢', material: '📚', quiz: '📝', attendance: '✅', grade: '🎓', support: '💬', billing: '💳', system: '⚙️', info: '🔔' };
function b64u(s) { const p = '='.repeat((4 - s.length % 4) % 4), r = atob((s + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from(r, c => c.charCodeAt(0)); }
async function pushState() {
  if (!('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)) return 'unsupported';
  if (Notification.permission === 'denied') return 'denied';
  try { const reg = await navigator.serviceWorker.getRegistration(); const s = reg && await reg.pushManager.getSubscription(); return s ? 'on' : 'off'; } catch (e) { return 'off'; }
}
async function pushToggle(on) {
  const reg = await navigator.serviceWorker.ready;
  if (!on) { const s = await reg.pushManager.getSubscription(); if (s) { await api('/api/push/unsubscribe', { method: 'POST', body: { endpoint: s.endpoint } }).catch(() => {}); await s.unsubscribe(); } return; }
  const k = await api('/api/push/key'); if (!k.enabled) throw new Error('إشعارات الجوال غير مفعّلة على الخادم بعد (على مدير المنصة ضبط مفاتيح VAPID)');
  if ((await Notification.requestPermission()) !== 'granted') throw new Error('لم تسمح بالإشعارات من إعدادات المتصفح');
  const s = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64u(k.key) });
  const j = s.toJSON(); await api('/api/push/subscribe', { method: 'POST', body: { endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth } });
}
/* ── نافذة «فعّل الإشعارات» بعد الدخول (مرة كل 3 أيام ما لم تُفعَّل أو تُحظر؛ لا تظهر إن كانت الميزة غير مفعّلة على الخادم) ── */
async function notifPrompt() {
  try {
    if (window.__npd) return; window.__npd = 1;
    const last = +(localStorage.getItem('tta_np') || 0); if (Date.now() - last < 3 * 864e5) return;
    let ready = false, app = inApp();
    if (app) { const r = await window.flutter_inappwebview.callHandler('notifState'); ready = r === 'off'; }
    else { const st = await pushState(); if (st !== 'off') return; const k = await api('/api/push/key'); ready = !!(k && k.enabled); }
    if (!ready) return;
    const m = modal(`<p style="font-size:1.05em">فعّل الإشعارات ليصلك فوراً: <b>رسائل الدردشة، المواد الجديدة، إعلانات المعيد، وتحديثات المنصة</b>.</p>
      <p class="muted">يمكنك إيقافها في أي وقت من زر الجرس.</p>
      <p class="mt-3"><button type="button" class="btn pri" id="npgo">🔔 تفعيل الإشعارات</button> <button type="button" class="btn" id="nplater">لاحقاً</button></p>
      <p class="mt-2" id="npmsg" role="status"></p>`, { title: 'لا يفوتك جديد' });
    const mark = () => { try { localStorage.setItem('tta_np', String(Date.now())); } catch (e) { } };
    m.querySelector('#nplater').onclick = () => { mark(); m.close(); };
    m.querySelector('#npgo').onclick = async () => {
      const msg = m.querySelector('#npmsg'); mark();
      try {
        if (app) { const r = await window.flutter_inappwebview.callHandler('enableNotifications'); if (r !== 'granted') throw new Error('لم تُمنح صلاحية الإشعارات. يمكنك السماح بها من إعدادات الجهاز ← التطبيقات ← الإشعارات'); if (window.ttaFcmSync) window.ttaFcmSync(); }
        else await pushToggle(true);
        m.close(); toast('تم تفعيل الإشعارات ✅');
      } catch (e) { msg.textContent = e.message || 'تعذّر التفعيل'; }
    };
  } catch (e) { }
}
function initBell(h, refresh) {
  const bell = h.querySelector('#tb-bell'), nd = h.querySelector('#tb-nd'); if (!bell || !nd) return;
  const close = () => { nd.hidden = true; bell.setAttribute('aria-expanded', 'false'); };
  async function draw() {
    nd.innerHTML = `<div class="nd-h"><b>الإشعارات</b><button type="button" class="nd-a" data-nd="all">تعليم الكل كمقروء</button></div><div class="nd-l" id="nd-l" aria-live="polite"><p class="nd-e">جارٍ التحميل…</p></div><div class="nd-f"><a href="/support" class="nd-all">عرض الكل والدعم ›</a><button type="button" class="nd-p" id="nd-p" hidden></button></div>`;
    try {
      const j = await api('/api/notifications?limit=10'), l = nd.querySelector('#nd-l');
      l.innerHTML = j.rows.length ? j.rows.map(n => `<button type="button" class="nd-i${n.read ? '' : ' un'}" data-nd="open" data-id="${n.id}" data-u="${esc(n.url || '')}"><span class="nd-ic" aria-hidden="true">${ND_ICON[n.kind] || '🔔'}</span><span class="nd-t"><b>${esc(n.title)}</b>${n.body ? `<small>${esc(n.body)}</small>` : ''}<time>${esc(n.at)}</time></span>${n.read ? '' : '<i class="nd-d" aria-label="غير مقروء"></i>'}</button>`).join('') : '<p class="nd-e">لا توجد إشعارات بعد</p>';
    } catch (e) { nd.querySelector('#nd-l').innerHTML = '<p class="nd-e">تعذّر تحميل الإشعارات</p>'; }
    const pb = nd.querySelector('#nd-p'); let st = await pushState();
    if (st === 'unsupported' && inApp()) { try { const r = await window.flutter_inappwebview.callHandler('notifState'); st = r === 'on' ? 'on' : r === 'denied' ? 'denied' : 'off'; } catch (e) { } }
    if (st === 'unsupported') return;
    pb.hidden = false; pb.dataset.on = st === 'on' ? '1' : '0';
    pb.textContent = st === 'on' ? '🔕 إيقاف إشعارات الجوال' : st === 'denied' ? '🚫 الإشعارات محظورة من المتصفح' : '🔔 تفعيل إشعارات الجوال'; pb.disabled = st === 'denied';
  }
  bell.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); const o = nd.hidden; if (!o) return close(); const mn = h.querySelector('#tb-menu'); if (mn) mn.hidden = true; nd.hidden = false; bell.setAttribute('aria-expanded', 'true'); draw(); });
  nd.addEventListener('click', async e => {
    e.stopPropagation(); const t = e.target.closest('[data-nd],#nd-p'); if (!t) return;
    if (t.id === 'nd-p') { t.disabled = true; try { if (inApp() && !('PushManager' in window)) { const r = await window.flutter_inappwebview.callHandler(t.dataset.on === '1' ? 'disableNotifications' : 'enableNotifications'); if (t.dataset.on !== '1' && r !== 'granted') throw new Error('لم تُمنح صلاحية الإشعارات من إعدادات الجهاز'); if (t.dataset.on === '1') await fcmDrop(localStorage.getItem('tta_token')); else if (window.ttaFcmSync) await window.ttaFcmSync(); } else await pushToggle(t.dataset.on !== '1'); } catch (er) { toast(er.message || 'تعذّر', true); } return draw(); }
    if (t.dataset.nd === 'all') { await api('/api/notifications/read', { method: 'POST', body: { ids: [] } }).catch(() => {}); refresh(); return draw(); }
    if (t.dataset.nd === 'open') { await api('/api/notifications/read', { method: 'POST', body: { ids: [+t.dataset.id] } }).catch(() => {}); refresh(); const u = t.dataset.u; close(); if (u && u.startsWith('/') && !u.startsWith('//')) { if (location.pathname === u.split('#')[0] && u.includes('#')) { location.hash = u.split('#')[1]; } else location.href = u; } else draw(); }
  });
  document.addEventListener('click', e => { if (!nd.hidden && !e.target.closest('.tb-nw')) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !nd.hidden) { close(); bell.focus(); } });
}


/* زر «تنزيل التطبيق»: إن كان جاهزاً يفتح الرابط، وإلا يعرض «تحت الصيانة» مع تسجيل البريد للإشعار */
ACT.dls = dlOpen;
window.ttaFcmSync = async () => {                          // يربط رمز جهاز FCM بالحساب الحالي (تطبيق الجوال فقط)
  try {
    if (!inApp() || !localStorage.getItem('tta_token')) return;
    const t = await Promise.race([window.flutter_inappwebview.callHandler('fcmToken'), _tmo(4000)]);
    if (t) await api('/api/fcm/register', { method: 'POST', body: { token: t, platform: /iPhone|iPad|iOS/.test(navigator.userAgent) ? 'ios' : 'android' } });
  } catch (e) { }
};
window.ttaDlBadge = n => { DLLOG.run = Math.max(0, n | 0); dlBadge(); };      // يستدعيها التطبيق الأصلي لعدد التنزيلات الجارية
ACT.lang = () => {
  const I = window.TTAI18n; if (!I || !I.LANGS) { toast('تبديل اللغة غير متاح'); return; }
  const cur = I.lang();
  const m = modal(`<div role="radiogroup" aria-label="اللغة" class="lang-list">${Object.keys(I.LANGS).map(k => `<button type="button" class="btn${k === cur ? ' pri' : ''} mt-2" role="radio" aria-checked="${k === cur}" data-l="${esc(k)}" lang="${esc(k)}" style="display:block;width:100%">${esc(I.LANGS[k][0])}</button>`).join('')}</div>`, { title: 'اللغة' });
  m.querySelectorAll('[data-l]').forEach(b => { b.onclick = () => { m.close(); I.set(b.dataset.l); }; });
};
ACT.tg = async () => {
  let st;
  try { st = await api('/api/telegram/status'); } catch (e) { return; }
  if (!st.available) { toast('بوت تيليجرام غير مفعّل حالياً من إدارة المنصة'); return; }
  if (!st.linkable) { toast('ربط تيليجرام متاح للطالب والمعيد فقط'); return; }
  const m = modal(`<p class="muted">اسأل المساعد واطّلع على موادك وإشعاراتك من تيليجرام. الرابط يعمل 10 دقائق ولمرة واحدة.</p>
    <p id="tgst">${st.linked ? 'حسابك مرتبط بتيليجرام منذ ' + esc(st.since) + ' ✅' : 'غير مرتبط بعد.'}</p>
    <p class="mt-3"><button type="button" class="btn pri" id="tggo">${st.linked ? 'إعادة الربط بمحادثة أخرى' : 'ربط الآن'}</button>
    ${st.linked ? '<button type="button" class="btn" id="tgun">فك الربط</button>' : ''}</p><p class="mt-2" id="tgmsg" role="status"></p>`, { title: 'ربط تيليجرام' });
  const msg = m.querySelector('#tgmsg');
  m.querySelector('#tggo').onclick = async () => {
    try {
      const r = await api('/api/telegram/link', { method: 'POST' });
      if (!/^https:\/\/t\.me\//.test(r.url || '')) throw new Error('رابط غير صالح');
      msg.innerHTML = `افتح الرابط ثم اضغط «Start» في تيليجرام: <a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">فتح تيليجرام</a>`;
    } catch (e) { msg.textContent = e.message || 'تعذّر إنشاء الرابط'; }
  };
  const un = m.querySelector('#tgun');
  if (un) un.onclick = async () => {
    try { await api('/api/telegram/link', { method: 'DELETE' }); m.close(); toast('تم فك الربط'); } catch (e) { msg.textContent = e.message || 'تعذّر فك الربط'; }
  };
};
ACT.getapp = async () => {
  let inf = { ready: false };
  try { inf = await api('/api/app/status'); } catch (e) { }
  if (inf.ready && /^(https?:\/\/|\/(?!\/))/.test(inf.url || '')) { window.open(inf.url, '_blank', 'noopener,noreferrer'); return; }
  const m = modal(`<p><b>التطبيق تحت الصيانة حالياً 🛠</b></p><p class="muted">اترك بريدك الإلكتروني وسنخبرك فور أن يعمل.</p>
    <label for="apem">بريدك الإلكتروني</label><input id="apem" type="email" dir="ltr" autocomplete="email" placeholder="name@example.com">
    <p class="mt-3"><button type="button" class="btn pri" id="apgo">أخبروني عند الجاهزية</button></p><p class="muted" id="apmsg" role="status"></p>`, { title: 'تنزيل التطبيق' });
  const go = m.querySelector('#apgo'), msg = m.querySelector('#apmsg');
  go.onclick = async () => {
    const em = m.querySelector('#apem').value.trim();
    if (!em) { msg.textContent = 'اكتب بريدك أولاً'; return; }
    go.disabled = true;
    try { await api('/api/app/notify', { method: 'POST', body: { email: em } }); msg.textContent = 'تم تسجيل بريدك. سنراسلك عند جاهزية التطبيق ✅'; go.hidden = true; }
    catch (e) { msg.textContent = e.message || 'تعذّر التسجيل'; go.disabled = false; }
  };
};
