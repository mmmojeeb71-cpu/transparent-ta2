/* Service Worker — Transparent TA. يخزّن هيكل الواجهة فقط؛ لا يخزّن أي استدعاء /api أبداً (بيانات الطلاب والدرجات). */
const V = 'tta-__V__';
const SHELL = ['/static/offline.html', '/static/css/mujeeb.css?v=__V__', '/static/css/ui26.css?v=__V__', '/static/css/night.css?v=__V__', '/static/css/v10.css?v=__V__', '/static/css/assistant.css?v=__V__', '/static/css/profile.css?v=__V__', '/static/css/social.css?v=__V__', '/static/css/pro.css?v=__V__', '/static/css/icons.css?v=__V__', '/static/js/icons.js?v=__V__', '/static/img/icon-192.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('tta-') && k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('message', e => { if (e.data === 'skip') self.skipWaiting(); });
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.startsWith('/api/') || u.pathname.startsWith('/download/') || u.pathname === '/sw.js' || u.pathname.startsWith('/static/downloads/')) return;
  if (r.mode === 'navigate') {
    e.respondWith(fetch(r).catch(() => caches.match('/static/offline.html')));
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
