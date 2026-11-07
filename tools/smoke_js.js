/* اختبار دخان للواجهات بلا متصفح:  node tools/smoke_js.js
   يحمّل سكربتات كل صفحة (بترتيبها في HTML) داخل بيئة وهمية، يشغّل كل معالجات ACT وكل دوال العرض ببيانات وهمية،
   ويُبلغ عن: متغيرات/دوال غير معرّفة (ReferenceError كما في «un is not defined»)، وأخطاء TypeError وغيرها.
   لا يختبر المنطق ولا الشبكة؛ يكشف الأخطاء البرمجية الصريحة فقط. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const ROOT = path.join(__dirname, '..', 'static');
const PAGES = ['org', 'super', 'admin', 'student', 'billing', 'backups', 'support', 'join', 'institution', 'landing', 'login', 'report'];

function P() {                                   // كائن متساهل: أي خاصية/استدعاء يعيد كائناً مثله
  const f = function () {};
  const cbs = ['map', 'filter', 'find', 'forEach', 'some', 'every', 'reduce', 'flatMap', 'findIndex'];
  const px = new Proxy(f, {
    get(t, k) {
      if (k === 'then') return undefined;
      if (k === Symbol.iterator) return function* () { yield px; };
      if (k === Symbol.toPrimitive) return () => '';
      if (k === 'length') return 2;
      if (k === 'toString' || k === 'valueOf') return () => '';
      if (cbs.includes(k)) return (cb, ...r) => { const v = typeof cb === 'function' ? cb(px, 0, px) : undefined; return k === 'map' || k === 'filter' || k === 'flatMap' ? [v] : k === 'find' ? px : v; };
      if (k === 'rows' || k === 'items') return [px];
      return px;
    },
    set() { return true; }, apply() { return px; }, construct() { return px; }, has() { return true; },
  });
  return px;
}
const errors = [];
process.on('unhandledRejection', e => errors.push('وعد مرفوض: ' + (e && e.message)));
process.on('uncaughtException', e => errors.push('استثناء: ' + (e && e.message)));
const wait = (r, onErr) => Promise.race([Promise.resolve(r).catch(onErr), new Promise(res => setTimeout(res, 40))]);   // وعود تنتظر نقر المستخدم لا تعلّق الاختبار
function runPage(name) {
  const html = fs.readFileSync(path.join(ROOT, name + '.html'), 'utf8');
  const srcs = [...html.matchAll(/<script[^>]+src="\/static\/js\/([^"?]+)/g)].map(m => m[1]).filter(s => !/^(sw|ads|pwa|theme|i18n|fp|offline)\.js$/.test(s) || /^i18n/.test(s) === false);
  if (!srcs.length) return;
  const stub = P(), missing = new Set(), handlers = [];
  const base = {
    console: { log() {}, warn() {}, error() {}, info() {} }, setTimeout: () => 0, setInterval: () => 0, clearInterval() {}, clearTimeout() {},
    document: P(), localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    navigator: P(), location: { href: '', hash: '', search: '', origin: 'https://x.test', pathname: '/', replace() {}, assign() {}, reload() {} }, history: { replaceState() {}, pushState() {}, length: 1, back() {} },
    fetch: () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(stub), text: () => Promise.resolve(''), blob: () => Promise.resolve(stub), headers: { get: () => '' } }),
    FormData: function () { this.append = () => {}; }, URLSearchParams, URL: class extends URL { static createObjectURL() { return 'blob:x'; } static revokeObjectURL() {} }, Blob: function () {}, Event: function () {}, CustomEvent: function () {}, Image: function () {}, Intl, Math, JSON, Date, Promise, Array, Object, String, Number, RegExp, Set, Map, Error, Symbol, parseInt, parseFloat, isNaN, encodeURIComponent, decodeURIComponent,
    Boolean, Function, Uint8Array, ArrayBuffer, TextEncoder, TextDecoder, atob: () => '', btoa: () => '', prompt: () => '', screen: { width: 1000, height: 800 }, performance: { now: () => 0 }, structuredClone: x => x, queueMicrotask: f => f(), Notification: function () {}, requestAnimationFrame: () => 0, matchMedia: () => stub, getComputedStyle: () => stub, alert() {}, confirm: () => true, open() {}, print() {}, L: stub, ResizeObserver: function () {}, IntersectionObserver: function () {}, MutationObserver: function () {},
  };
  base.window = base; base.self = base; base.globalThis = base;
  base.document = new Proxy(P(), { get(t, k) { if (k === 'addEventListener') return (e, fn) => handlers.push([e, fn]); return P(); } });
  base.addEventListener = (e, fn) => handlers.push([e, fn]);
  const sandbox = new Proxy(base, {
    get(t, k) { if (k in t) return t[k]; if (typeof k === 'string' && !/^(Symbol|__)/.test(k)) missing.add(k); return undefined; },
    has(t, k) { return true; },
    set(t, k, v) { t[k] = v; return true; },
  });
  const ctx = vm.createContext(sandbox);
  let ACTobj = null;
  for (const s of srcs) {
    const code = fs.readFileSync(path.join(ROOT, 'js', s), 'utf8');
    try { vm.runInContext(code, ctx, { filename: s }); } catch (e) { errors.push(`[${name}] ${s}: خطأ تحميل: ${e.message}`); }
  }
  const run = async () => {
    await new Promise(r => setTimeout(r, 60));
    let ACT = null; try { ACT = vm.runInContext('typeof ACT==="object"?ACT:null', ctx); } catch (e) {}
    if (ACT) for (const k of Object.keys(ACT)) { try { const r = ACT[k](P(), P()); if (r && r.then) await wait(r, e => errors.push(`[${name}] ACT.${k}: ${e.message}`)); } catch (e) { errors.push(`[${name}] ACT.${k}: ${e.message}`); } }
    for (const [e, fn] of handlers.slice(0, 60)) { try { const r = fn(P()); if (r && r.then) await wait(r, () => {}); } catch (x) { if (/is not defined/.test(x.message)) errors.push(`[${name}] handler(${e}): ${x.message}`); } }
    // دوال العرض العليا (tabs) إن وُجدت
    for (const fnName of ['ov', 'un', 'us', 'gr', 'au', 'pw', 'ad', 'qr', 'cf', 'br', 'rp', 'ch', 'bl', 'ads', 'sub', 'bk', 'te', 'pf', 'ev', 'inst']) {
      if (typeof base[fnName] === 'function') { try { const r = base[fnName](); if (r && r.then) await wait(r, e => errors.push(`[${name}] ${fnName}(): ${e.message}`)); } catch (e) { errors.push(`[${name}] ${fnName}(): ${e.message}`); } }
    }
    const known = new Set(['ACT', 'reloadStudents', 'gtag', 'dataLayer', 'ym', 'clarity', 'ga', 'TTA', 'PUSH']);
    const real = [...missing].filter(n => !known.has(n) && !/^(on[A-Z]|webkit|moz)/.test(n));
    for (const n of real) errors.push(`[${name}] مرجع غير معرّف: ${n}`);
  };
  return run();
}
(async () => {
  for (const p of PAGES) { if (!fs.existsSync(path.join(ROOT, p + '.html'))) continue; try { await runPage(p); } catch (e) { errors.push(`[${p}] فشل الاختبار: ${e.message}`); } }
  const uniq = [...new Set(errors)];
  const hard = uniq.filter(e => /مرجع غير معرّف|is not defined|خطأ تحميل|فشل الاختبار/.test(e)), soft = uniq.filter(e => !hard.includes(e));
  if (soft.length) console.log('تنبيهات (غالباً بسبب بيانات وهمية، راجعها عند الشك):\n' + soft.join('\n') + '\n');
  if (hard.length) { console.log('أخطاء صريحة:\n' + hard.join('\n')); console.log(`\n${hard.length} خطأ`); process.exit(1); }
  console.log('✓ لا مراجع غير معرّفة ولا أخطاء في معالجات الواجهة');
})();
