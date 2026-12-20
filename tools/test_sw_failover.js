// v10.9.3: اختبار منطق تحويل العامل (service worker) إلى خادم احتياطي بعامل وهمي (بلا متصفح).
const fs = require('fs'), vm = require('vm'), path = require('path');
let src = fs.readFileSync(path.join(__dirname, '..', 'static', 'sw.js'), 'utf8').replace(/__V__/g, 't');
let ok = 0, bad = 0; const chk = (n, c) => { if (c) ok++; else { bad++; console.log('FAIL', n); } };
function mk(net, cached) {
  const store = {}; if (cached) store['/__mirrors.json'] = JSON.stringify({ mirrors: cached });
  class Resp { constructor(b, o = {}) { this.b = b; this.status = o.status || 200; this.ok = this.status < 400; } json() { return Promise.resolve(JSON.parse(this.b)); } text() { return Promise.resolve(this.b); } static redirect(u, s) { const r = new Resp('', { status: s }); r.redirect = u; return r; } static error() { const r = new Resp('', { status: 0 }); r.err = 1; return r; } }
  const cache = { match: async k => store[k] ? new Resp(store[k]) : undefined, put: async (k, v) => { store[k] = await v.text(); } };
  const ctx = { self: { addEventListener() { }, location: { origin: 'https://a.onrender.com' }, skipWaiting() { }, clients: {} }, location: { origin: 'https://a.onrender.com' }, URL, Response: Resp, setTimeout, clearTimeout, Date, AbortController, console,
    caches: { open: async () => cache, match: async k => k.includes('offline') ? new Resp('offline') : undefined, keys: async () => [], delete: async () => 1 }, fetch: async (u, o) => net(typeof u === 'string' ? u : u.url, o) };
  vm.createContext(ctx); vm.runInContext(src + '\n;this.nav = navFailover;', ctx); return ctx;
}
const req = u => ({ url: u });
(async () => {
  let c = mk(u => ({ status: 200, ok: true, tag: 'main' }), ['https://b.onrender.com']);
  chk('200 passes through', (await c.nav(req('https://a.onrender.com/student'))).tag === 'main');
  c = mk(u => u.startsWith('https://a.') ? { status: 503, ok: false, tag: 'susp' } : { status: 200, ok: true, json: async () => ({ ok: true }) }, ['https://a.onrender.com', 'https://b.onrender.com']);
  let r = await c.nav(req('https://a.onrender.com/student?x=1'));
  chk('503 -> redirect to healthy mirror keeping path', r.redirect === 'https://b.onrender.com/student?x=1' && r.status === 302, r.redirect);
  c = mk(u => { if (u.startsWith('https://a.')) throw new Error('net'); return { status: 200, ok: true, json: async () => ({ ok: true }) }; }, ['https://b.onrender.com']);
  r = await c.nav(req('https://a.onrender.com/welcome')); chk('network error -> redirect', r.redirect === 'https://b.onrender.com/welcome');
  c = mk(u => { if (u.startsWith('https://a.')) throw new Error('net'); if (u.startsWith('https://b.')) return { status: 503, ok: false, json: async () => ({}) }; return { status: 200, ok: true, json: async () => ({ ok: true }) }; }, ['https://b.onrender.com', 'https://c.onrender.com']);
  r = await c.nav(req('https://a.onrender.com/')); chk('skips unhealthy mirror, takes next', r.redirect === 'https://c.onrender.com/');
  c = mk(u => { if (u.startsWith('https://a.')) return { status: 503, ok: false, tag: 'susp' }; throw new Error('down'); }, ['https://b.onrender.com']);
  r = await c.nav(req('https://a.onrender.com/')); chk('no healthy mirror -> original response', r.tag === 'susp');
  c = mk(u => { throw new Error('offline'); }, null);
  r = await c.nav(req('https://a.onrender.com/')); chk('offline + no list -> offline page', r.b === 'offline');
  c = mk(u => u.startsWith('https://a.') ? { status: 503, ok: false, tag: 's' } : { status: 200, ok: true, json: async () => ({ ok: true }) }, ['javascript:alert(1)', 'http://evil.com', 'https://a.onrender.com']);
  r = await c.nav(req('https://a.onrender.com/')); chk('unsafe/same-origin mirrors ignored', r.tag === 's');
  console.log(`${ok}/${ok + bad}`); process.exit(bad ? 1 : 0);
})();
