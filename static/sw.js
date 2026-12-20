/* Service Worker — Transparent TA. يخزّن هيكل الواجهة فقط؛ لا يخزّن أي استدعاء /api أبداً (بيانات الطلاب والدرجات). */
const V = 'tta-__V__';
const SHELL = ['/static/offline.html', '/static/css/mujeeb.css?v=__V__', '/static/css/ui26.css?v=__V__', '/static/css/night.css?v=__V__', '/static/css/v10.css?v=__V__', '/static/css/assistant.css?v=__V__', '/static/css/profile.css?v=__V__', '/static/css/social.css?v=__V__', '/static/css/pro.css?v=__V__', '/static/css/icons.css?v=__V__', '/static/js/icons.js?v=__V__', '/static/img/icon-192.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('tta-') && k !== V && k !== 'tta-mirrors').map(k => caches.delete(k)))).then(() => self.clients.claim()).then(() => refreshMirrors()));
});
/* خوادم احتياطية بنفس قاعدة البيانات: إن تعطّل هذا الخادم (موقوف/5xx/لا اتصال) نحوّل المتصفح إلى أول خادم سليم.
   القائمة تُحدَّث من /api/app/mirrors وتُحفظ محلياً (لا بيانات مستخدمين). الجلسة لكل نطاق: يلزم تسجيل دخول واحد على النطاق الجديد. */
const MK = 'tta-mirrors', MURL = '/__mirrors.json';
let _mt = 0;
async function refreshMirrors() {
  if (Date.now() - _mt < 6 * 3600e3) return; _mt = Date.now();
  try { const r = await fetch('/api/app/mirrors', { cache: 'no-store' }); if (r.ok) await (await caches.open(MK)).put(MURL, new Response(await r.text(), { headers: { 'content-type': 'application/json' } })); } catch (_) { }
}
async function mirrorFor(u) {
  let list = []; try { const h = await (await caches.open(MK)).match(MURL); if (h) list = (await h.json()).mirrors || []; } catch (_) { }
  for (const m of list) {
    if (!/^https:\/\/[a-z0-9.-]+$/.test(m) || m === location.origin) continue;
    try { const c = new AbortController(), t = setTimeout(() => c.abort(), 5000); const r = await fetch(m + '/api/app/health', { cache: 'no-store', signal: c.signal }); clearTimeout(t); const j = await r.json(); if (r.ok && j.ok) return m + u.pathname + u.search; } catch (_) { }
  }
  return null;
}
async function navFailover(r) {
  let res = null;
  try { res = await fetch(r); if (res.status < 502 || res.status > 504) { refreshMirrors(); return res; } } catch (_) { res = null; }
  const alt = await mirrorFor(new URL(r.url));
  if (alt) return Response.redirect(alt, 302);
  return res || (await caches.match('/static/offline.html')) || Response.error();
}
self.addEventListener('message', e => { if (e.data === 'skip') self.skipWaiting(); });
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.startsWith('/api/') || u.pathname.startsWith('/download/') || u.pathname === '/sw.js' || u.pathname.startsWith('/static/downloads/')) return;
  if (r.mode === 'navigate') {
    e.respondWith(navFailover(r));
    return;
  }
  if (u.pathname.startsWith('/static/')) {
    e.respondWith(caches.open(V).then(c => c.match(r).then(hit => {
      const net = fetch(r).then(res => { if (res.ok) c.put(r, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    })));
  }
});

/* إشعارات الجوال: تظهر في ستارة الإشعارات حتى والمنصة مغلقة. الحمولة {title, body, url, tag} من الخادم. */
self.addEventListener('push', e => {
  let d = {}; try { d = e.data ? e.data.json() : {}; } catch (_) { d = { body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Transparent TA', { body: d.body || '', icon: '/static/img/icon-192.png', badge: '/static/img/icon-192.png', tag: d.tag || 'tta', renotify: true, dir: 'rtl', lang: 'ar', data: { url: (d.url && String(d.url).startsWith('/') && !String(d.url).startsWith('//')) ? d.url : '/student' } }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close(); const url = (e.notification.data && e.notification.data.url) || '/student';
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(cs => { for (const c of cs) { if (new URL(c.url).origin === self.location.origin && 'focus' in c) { c.navigate(url).catch(() => {}); return c.focus(); } } return self.clients.openWindow(url); }));
});
