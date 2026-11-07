// يفحص المعرّفات غير المعرَّفة في ملفات JS لكل صفحة (النطاق العام مشترك بين سكربتات الصفحة)
const fs = require('fs'), path = require('path');
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const BROWSER = new Set(('addEventListener removeEventListener dispatchEvent window document location navigator localStorage sessionStorage fetch FormData URL URLSearchParams setTimeout clearTimeout setInterval clearInterval alert confirm prompt history performance Notification caches indexedDB crypto matchMedia IntersectionObserver ResizeObserver MutationObserver AbortController Blob File FileReader Image Audio requestAnimationFrame cancelAnimationFrame getComputedStyle screen devicePixelRatio HTMLElement Event CustomEvent KeyboardEvent TextEncoder TextDecoder atob btoa structuredClone L GeoMap TTAds STATUS reloadStudents QCACHE XMLHttpRequest DOMParser self console Promise JSON Math Date Object Array String Number Boolean RegExp Error TypeError Set Map WeakMap WeakSet Symbol Intl parseInt parseFloat isNaN isFinite encodeURIComponent decodeURIComponent encodeURI decodeURI undefined NaN Infinity globalThis Uint8Array ArrayBuffer Headers Request Response WebSocket EventSource BroadcastChannel print open close getSelection scrollTo scrollBy innerWidth innerHeight requestIdleCallback queueMicrotask escape unescape Reflect Proxy Float32Array Int32Array Uint32Array DataView BigInt MessageChannel Worker SharedWorker ServiceWorker PushManager Option Node NodeList HTMLInputElement HTMLFormElement SpeechSynthesisUtterance speechSynthesis visualViewport customElements CSS DOMRect Range Selection ClipboardItem PerformanceObserver ReadableStream MediaRecorder RTCPeerConnection Intl.DateTimeFormat arguments').split(' '));
function parse(f) { return acorn.parse(fs.readFileSync(f, 'utf8'), { ecmaVersion: 'latest', sourceType: 'script', locations: true, allowHashBang: true }); }

function patNames(p, out) {
  if (!p) return out;
  switch (p.type) {
    case 'Identifier': out.push(p.name); break;
    case 'ObjectPattern': p.properties.forEach(x => patNames(x.type === 'RestElement' ? x.argument : x.value, out)); break;
    case 'ArrayPattern': p.elements.forEach(x => patNames(x, out)); break;
    case 'RestElement': patNames(p.argument, out); break;
    case 'AssignmentPattern': patNames(p.left, out); break;
  }
  return out;
}
class Scope { constructor(parent, fn) { this.p = parent; this.fn = fn; this.v = new Set(); }
  has(n) { for (let s = this; s; s = s.p) if (s.v.has(n)) return true; return false; }
  fscope() { let s = this; while (!s.fn && s.p) s = s.p; return s; } }

function hoist(body, scope, fscope) {            // var/function تُرفع؛ let/const/class لنطاق الكتلة
  const visit = (n, top) => {
    if (!n || typeof n.type !== 'string') return;
    switch (n.type) {
      case 'VariableDeclaration': n.declarations.forEach(d => { if (n.kind === 'var') patNames(d.id, []).forEach(x => fscope.v.add(x)); else if (top) patNames(d.id, []).forEach(x => scope.v.add(x)); }); break;
      case 'FunctionDeclaration': if (top) scope.v.add(n.id.name); else fscope.v.add(n.id.name); return;
      case 'ClassDeclaration': if (top) scope.v.add(n.id.name); return;
      case 'IfStatement': visit(n.consequent); visit(n.alternate); return;
      case 'ForStatement': visit(n.init); visit(n.body); return;
      case 'ForInStatement': case 'ForOfStatement': visit(n.left); visit(n.body); return;
      case 'WhileStatement': case 'DoWhileStatement': case 'LabeledStatement': visit(n.body); return;
      case 'BlockStatement': n.body.forEach(x => visit(x)); return;
      case 'TryStatement': visit(n.block); if (n.handler) visit(n.handler.body); visit(n.finalizer); return;
      case 'SwitchStatement': n.cases.forEach(c => c.consequent.forEach(x => visit(x))); return;
    }
  };
  body.forEach(x => visit(x, true));
}
module.exports = function check(file, globals) {
  const ast = parse(file), bad = [];
  const top = new Scope(null, true);
  const ref = (name, node, sc) => { if (!sc.has(name) && !globals.has(name) && !BROWSER.has(name)) bad.push(name + ' @' + node.loc.start.line); };
  function fn(n, sc) {
    const s = new Scope(sc, true);
    if (n.type === 'FunctionExpression' && n.id) s.v.add(n.id.name);
    n.params.forEach(p => patNames(p, []).forEach(x => s.v.add(x)));
    n.params.forEach(p => { if (p.type === 'AssignmentPattern') expr(p.right, s); });
    s.v.add('arguments');
    if (n.body.type === 'BlockStatement') { hoist(n.body.body, s, s); n.body.body.forEach(x => stmt(x, s)); } else expr(n.body, s);
  }
  function expr(n, sc) { stmt(n, sc); }
  function stmt(n, sc) {
    if (!n) return;
    switch (n.type) {
      case 'Identifier': return ref(n.name, n, sc);
      case 'Literal': case 'ThisExpression': case 'Super': case 'EmptyStatement': case 'BreakStatement': case 'ContinueStatement': case 'MetaProperty': return;
      case 'FunctionDeclaration': case 'FunctionExpression': case 'ArrowFunctionExpression': return fn(n, sc);
      case 'ClassDeclaration': case 'ClassExpression': { const s = new Scope(sc, false); if (n.id) s.v.add(n.id.name); stmt(n.superClass, s); n.body.body.forEach(m => { if (m.computed) stmt(m.key, s); stmt(m.value, s); }); return; }
      case 'VariableDeclaration': n.declarations.forEach(d => { pat(d.id, sc); stmt(d.init, sc); }); return;
      case 'BlockStatement': { const s = new Scope(sc, false); hoist(n.body, s, s.fscope()); n.body.forEach(x => stmt(x, s)); return; }
      case 'ForStatement': { const s = new Scope(sc, false); if (n.init && n.init.type === 'VariableDeclaration' && n.init.kind !== 'var') n.init.declarations.forEach(d => patNames(d.id, []).forEach(x => s.v.add(x))); stmt(n.init, s); stmt(n.test, s); stmt(n.update, s); stmt(n.body, s); return; }
      case 'ForInStatement': case 'ForOfStatement': { const s = new Scope(sc, false); if (n.left.type === 'VariableDeclaration' && n.left.kind !== 'var') n.left.declarations.forEach(d => patNames(d.id, []).forEach(x => s.v.add(x))); if (n.left.type === 'VariableDeclaration') n.left.declarations.forEach(d => pat(d.id, s)); else pat(n.left, s); stmt(n.right, s); stmt(n.body, s); return; }
      case 'TryStatement': stmt(n.block, sc); if (n.handler) { const s = new Scope(sc, false); if (n.handler.param) patNames(n.handler.param, []).forEach(x => s.v.add(x)); stmt(n.handler.body, s); } stmt(n.finalizer, sc); return;
      case 'SwitchStatement': { stmt(n.discriminant, sc); const s = new Scope(sc, false); n.cases.forEach(c => hoist(c.consequent, s, s.fscope())); n.cases.forEach(c => { stmt(c.test, s); c.consequent.forEach(x => stmt(x, s)); }); return; }
      case 'MemberExpression': stmt(n.object, sc); if (n.computed) stmt(n.property, sc); return;
      case 'Property': if (n.computed) stmt(n.key, sc); stmt(n.value, sc); return;
      case 'ObjectExpression': n.properties.forEach(p => p.type === 'SpreadElement' ? stmt(p.argument, sc) : stmt(p, sc)); return;
      case 'LabeledStatement': return stmt(n.body, sc);
      case 'TemplateLiteral': n.expressions.forEach(x => stmt(x, sc)); return;
      case 'TaggedTemplateExpression': stmt(n.tag, sc); stmt(n.quasi, sc); return;
      case 'AssignmentExpression': pat(n.left, sc); stmt(n.right, sc); return;
      case 'UpdateExpression': case 'UnaryExpression': case 'SpreadElement': case 'AwaitExpression': case 'YieldExpression': case 'ThrowStatement': case 'ReturnStatement': case 'ChainExpression': case 'ParenthesizedExpression': return stmt(n.argument || n.expression, sc);
      case 'ExpressionStatement': return stmt(n.expression, sc);
      case 'ImportExpression': return stmt(n.source, sc);
      default:
        for (const k of Object.keys(n)) { if (k === 'loc' || k === 'type') continue; const v = n[k]; if (Array.isArray(v)) v.forEach(x => x && typeof x.type === 'string' && stmt(x, sc)); else if (v && typeof v.type === 'string') stmt(v, sc); }
    }
  }
  function pat(p, sc) {
    if (!p) return;
    if (p.type === 'Identifier') return ref(p.name, p, sc);
    if (p.type === 'MemberExpression') return stmt(p, sc);
    if (p.type === 'ObjectPattern') p.properties.forEach(x => { if (x.type === 'RestElement') pat(x.argument, sc); else { if (x.computed) stmt(x.key, sc); pat(x.value, sc); } });
    else if (p.type === 'ArrayPattern') p.elements.forEach(x => pat(x, sc));
    else if (p.type === 'RestElement') pat(p.argument, sc);
    else if (p.type === 'AssignmentPattern') { pat(p.left, sc); stmt(p.right, sc); }
  }
  hoist(ast.body, top, top);
  ast.body.forEach(x => stmt(x, top));
  return bad;
};
module.exports.topNames = function (file) { const ast = parse(file), s = new Scope(null, true); hoist(ast.body, s, s); return s.v; };
