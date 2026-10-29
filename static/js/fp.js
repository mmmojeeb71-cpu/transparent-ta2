/* بصمة جهاز تقريبية (تعريف ناعم لا يغني عن ربط الجهاز): تُستخدم لرصد تشابه الأجهزة وتغيّرها أثناء الكويز */
(function () {
  function h(str, seed) {
    var h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
    for (var i = 0, ch; i < str.length; i++) { ch = str.charCodeAt(i); h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677); }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return ('00000000' + (h2 >>> 0).toString(16)).slice(-8) + ('00000000' + (h1 >>> 0).toString(16)).slice(-8);
  }
  window.ttaFp = function () {
    try {
      var n = navigator, s = screen, c = '';
      try { var cv = document.createElement('canvas'); cv.width = 120; cv.height = 30; var x = cv.getContext('2d'); x.textBaseline = 'top'; x.font = '14px Arial'; x.fillText('Transparent TA ✓ 123', 2, 2); c = cv.toDataURL().slice(-64); } catch (e) {}
      var raw = [n.userAgent, n.language, (n.languages || []).join(','), n.hardwareConcurrency || '', n.platform || '', s.width + 'x' + s.height + 'x' + s.colorDepth,
        new Date().getTimezoneOffset(), n.maxTouchPoints || 0, c].join('|');
      return h(raw, 1) + h(raw, 7) + h(raw, 13) + h(raw, 29);
    } catch (e) { return ''; }
  };
})();
