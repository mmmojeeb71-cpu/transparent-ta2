/* نظام اللغات (i18n) — لغات كاملة بقواميس منفصلة لكل لغة، وليس ترجمة المتصفح.
   - اللغة تُحدَّد من: بادئة الرابط (/en/...) ثم localStorage ثم الكوكي ثم العربية (الافتراضية).
   - الاتجاه (RTL/LTR) واللغة على <html> يُضبطان فوراً قبل رسم الصفحة.
   - القاموس: /static/i18n/<lang>.json يربط النص العربي الأصلي بنصّه في اللغة الهدف، ويُطبَّق على نصوص الصفحة
     والسمات (placeholder / aria-label / title / alt) وعلى كل ما يُضاف لاحقاً بالجافاسكربت (MutationObserver)، وعلى الرسائل (toast). */
(function () {
  var LANGS = { ar: ['العربية', 'rtl'], en: ['English', 'ltr'], fr: ['Français', 'ltr'], es: ['Español', 'ltr'], tr: ['Türkçe', 'ltr'],
                ru: ['Русский', 'ltr'], zh: ['简体中文', 'ltr'], ur: ['اردو', 'rtl'] };
  var de = document.documentElement, lang = 'ar', dict = null, keys = [], pats = [], busy = false;
  function pick() {
    var m = location.pathname.match(/^\/([a-z]{2})(\/|$)/);
    if (m && LANGS[m[1]]) return m[1];
    var v = null; try { v = localStorage.getItem('tta_lang'); } catch (e) {}
    if (!v) { var c = document.cookie.match(/(?:^|; )tta_lang=([a-z]{2})/); v = c && c[1]; }
    return LANGS[v] ? v : 'ar';
  }
  function remember(l) {
    try { localStorage.setItem('tta_lang', l); } catch (e) {}
    document.cookie = 'tta_lang=' + l + ';path=/;max-age=31536000;samesite=lax';
  }
  function apply(l) { lang = l; de.setAttribute('lang', l); de.setAttribute('dir', LANGS[l][1]); de.setAttribute('data-lang', l); }
  lang = pick(); apply(lang);
  var ssr = de.hasAttribute('data-ssr');                 // صفحات المحتوى تُرسَم من الخادم بلغتها الكاملة
  if (!ssr && lang !== 'ar') de.classList.add('i18n-wait');

  function tr(s) {
    if (!dict || !s) return s;
    var k = String(s).trim(); if (!k) return s;
    var v = dict[k]; if (v != null) return String(s).replace(k, v);
    for (var q = 0; q < pats.length; q++) {              // قوالب فيها {} (أرقام/أسماء): مطابقة بتعبير نمطي ثم ملء الفراغات بالترتيب
      var mm = k.match(pats[q][0]);
      if (mm) { var ix = 0; return String(s).replace(k, pats[q][1].replace(/\{\}/g, function () { return mm[++ix] != null ? mm[ix] : ''; })); }
    }
    var out = String(s), hit = false;                    // نصوص مركّبة (أرقام/أسماء بين العبارات): استبدال أجزاء معروفة
    for (var i = 0; i < keys.length; i++) {
      var kk = keys[i]; if (kk.length < 3 || out.indexOf(kk) < 0) continue;
      out = out.split(kk).join(dict[kk]); hit = true;
    }
    return hit ? out : s;
  }
  var ATTRS = ['placeholder', 'aria-label', 'title', 'alt', 'value'];
  function node(n) {
    if (n.nodeType === 3) { var p = n.parentNode && n.parentNode.nodeName; if (p === 'SCRIPT' || p === 'STYLE' || p === 'TEXTAREA') return;
      if (/[؀-ۿ]/.test(n.nodeValue)) { var t = tr(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; } return; }
    if (n.nodeType !== 1 || n.nodeName === 'SCRIPT' || n.nodeName === 'STYLE' || n.hasAttribute('data-no-i18n')) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var a = ATTRS[i]; if (!n.hasAttribute(a)) continue;
      if (a === 'value' && n.nodeName !== 'INPUT') continue;
      if (a === 'value' && !/^(button|submit)$/.test(n.type || '')) continue;
      var v = n.getAttribute(a); if (v && /[؀-ۿ]/.test(v)) { var t2 = tr(v); if (t2 !== v) n.setAttribute(a, t2); }
    }
    for (var c = n.firstChild; c; c = c.nextSibling) node(c);
  }
  function title() { if (/[؀-ۿ]/.test(document.title)) document.title = tr(document.title); }
  function run(root) { busy = true; try { node(root || document.body); title(); } finally { busy = false; } }
  function ready() { de.classList.remove('i18n-wait'); }

  function load() {
    var bust = (document.querySelector('script[src*="i18n.js"]') || {}).src || ''; bust = (bust.split('?v=')[1] || '1');
    fetch('/static/i18n/' + lang + '.json?v=' + bust).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
      dict = d; keys = Object.keys(d).filter(function (x) { return x.indexOf('{}') < 0; }).sort(function (a, b) { return b.length - a.length; });
      pats = Object.keys(d).filter(function (x) { return x.indexOf('{}') >= 0; }).sort(function (a, b) { return b.length - a.length; }).map(function (x) {
        return [new RegExp('^' + x.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{\}/g, '(.+?)') + '$'), d[x]]; });
      function go() {
        run(document.body); ready();
        new MutationObserver(function (ms) {
          if (busy) return; busy = true;
          try { ms.forEach(function (m) {
            if (m.type === 'characterData') node(m.target);
            else m.addedNodes.forEach(function (x) { node(x); });
          }); } finally { busy = false; }
        }).observe(document.body, { childList: true, subtree: true, characterData: true });
      }
      if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
    }).catch(function () { apply('ar'); ready(); });
    setTimeout(ready, 2500);
  }
  if (!ssr && lang !== 'ar') load();

  function switchTo(l) {
    if (!LANGS[l] || l === lang) return;
    remember(l);
    var m = location.pathname.match(/^\/([a-z]{2})(\/.*)?$/);
    if (ssr || m) { var rest = m ? (m[2] || '/') : location.pathname; location.href = (l === 'ar' ? '' : '/' + l) + (rest === '/' ? (l === 'ar' ? '/guide' : '') : rest) + location.search; }
    else location.reload();
  }
  function widget(host) {
    var s = document.createElement('select'); s.className = 'lang-sel'; s.setAttribute('aria-label', tr('اللغة') === 'اللغة' && lang !== 'ar' ? 'Language' : tr('اللغة'));
    Object.keys(LANGS).forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = LANGS[k][0]; o.lang = k; if (k === lang) o.selected = true; s.appendChild(o); });
    s.addEventListener('change', function () { switchTo(s.value); });
    host.appendChild(s); return s;
  }
  function mountAll() { [].forEach.call(document.querySelectorAll('[data-lang-switch]:not([data-ready])'), function (h) { h.setAttribute('data-ready', '1'); widget(h); }); }
  if (ssr) remember(lang);
  document.addEventListener('DOMContentLoaded', mountAll);
  window.TTAI18n = { lang: function () { return lang; }, set: switchTo, t: tr, LANGS: LANGS, mount: mountAll };
  window.T = tr;
})();
