// الاستخدام: node --expose-internals tools/lint_js.js .
// يكشف المعرّفات غير المعرَّفة في كل صفحة (يلتقط أخطاء لا يلتقطها node --check، كتعليق غير مغلق يبتلع دوالاً).
const fs = require('fs'), path = require('path'), check = require('./lint_js_core.js');
const ROOT = process.argv[2];
const pages = fs.readdirSync(ROOT + '/static').filter(f => f.endsWith('.html'));
let total = 0;
const seenFiles = new Set();
for (const pg of pages) {
  const html = fs.readFileSync(ROOT + '/static/' + pg, 'utf8');
  const srcs = [...html.matchAll(/<script[^>]*\ssrc="\/static\/(js\/[^"?]+)/g)].map(m => ROOT + '/static/' + m[1]).filter(f => fs.existsSync(f));
  const globals = new Set(); srcs.forEach(f => { try { require('./lint_js_core.js').topNames(f).forEach(x => globals.add(x)); } catch (e) { console.log('PARSE', f, e.message); } });
  for (const f of srcs) { let bad = []; try { bad = check(f, globals); } catch (e) { console.log('ERR', f, e.message); } seenFiles.add(f); if (bad.length) { console.log(pg, path.basename(f), [...new Set(bad)].join(', ')); total += bad.length; } }
}
const rest = fs.readdirSync(ROOT + '/static/js').map(f => ROOT + '/static/js/' + f).filter(f => !seenFiles.has(f));
console.log('غير مرتبطة بصفحة:', rest.map(f => path.basename(f)).join(' '));
console.log('المجموع', total);
process.exit(total ? 1 : 0);
