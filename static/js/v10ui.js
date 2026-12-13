/* مكوّنات لوحات القيادة v10: رسوم SVG خفيفة بلا مكتبات. تعرض بيانات حقيقية فقط؛ تُهرَّب كل النصوص. */
(() => {
  const E = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = v => (isFinite(+v) ? +v : 0);
  // منحنى ناعم (Catmull-Rom → Bézier)
  const smooth = pts => {
    if (pts.length < 2) return '';
    let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6], c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += ` C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
    }
    return d;
  };
  let uid = 0;
  // منحنى صغير داخل بطاقة المؤشر
  const spark = (vals, cls = 'v') => {
    const v = vals.map(num); if (v.length < 2) return '';
    const id = 'sp' + (++uid), W = 120, H = 36, mx = Math.max(...v, 1), mn = Math.min(...v, 0), r = (mx - mn) || 1;
    const pts = v.map((y, i) => [i * (W / (v.length - 1)), H - 3 - ((y - mn) / r) * (H - 8)]);
    const d = smooth(pts);
    return `<svg class="spark sp-${cls}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity=".35"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><path d="${d} L${W},${H} L0,${H}Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>`;
  };
  // رسم مساحي بنقاط وتلميح. pts: [{l: تسمية, v: 0..100, t: نص التلميح}]
  const area = (pts, label) => {
    if (pts.length < 2) return '<p class="muted">لا توجد بيانات كافية بعد. سيظهر الرسم بعد محاضرتين على الأقل.</p>';
    const id = 'ar' + (++uid), W = 640, H = 290, L = 40, R = 14, T = 14, B = 30, iw = W - L - R, ih = H - T - B;
    const xy = pts.map((p, i) => [L + i * (iw / (pts.length - 1)), T + ih - (Math.max(0, Math.min(100, num(p.v))) / 100) * ih]);
    const d = smooth(xy);
    const grid = [0, 25, 50, 75, 100].map(g => { const y = T + ih - g / 100 * ih; return `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" class="ch-grid"/><text x="${L - 8}" y="${y + 4}" text-anchor="end" class="ch-ax">${g}</text>`; }).join('');
    const step = Math.ceil(pts.length / 6);
    const xs = pts.map((p, i) => i % step === 0 || i === pts.length - 1 ? `<text x="${xy[i][0]}" y="${H - 8}" text-anchor="middle" class="ch-ax">${E(p.l)}</text>` : '').join('');
    const dots = xy.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="5" class="ch-dot" data-i="${i}" tabindex="0" role="img" aria-label="${E(pts[i].t)}"/>`).join('');
    return `<div class="chart" data-tips='${E(JSON.stringify(pts.map(p => p.t)))}'><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${E(label || '')}"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="var(--brand-hi)" stop-opacity=".5"/><stop offset="1" stop-color="var(--brand-hi)" stop-opacity="0"/></linearGradient></defs>${grid}${xs}<path d="${d} L${xy[xy.length - 1][0]},${T + ih} L${xy[0][0]},${T + ih}Z" fill="url(#${id})"/><path d="${d}" fill="none" class="ch-line"/>${dots}</svg><div class="ch-tip" hidden></div></div>`;
  };
  const bindCharts = root => root.querySelectorAll('.chart').forEach(c => {
    let tips; try { tips = JSON.parse(c.dataset.tips || '[]'); } catch (e) { tips = []; }
    const tip = c.querySelector('.ch-tip'), show = el => {
      const i = +el.dataset.i, b = c.getBoundingClientRect(), r = el.getBoundingClientRect();
      tip.textContent = tips[i] || ''; tip.hidden = false;
      tip.style.left = Math.min(Math.max(r.left - b.left + r.width / 2, 60), b.width - 60) + 'px'; tip.style.top = (r.top - b.top - 8) + 'px';
      c.querySelectorAll('.ch-dot.on').forEach(x => x.classList.remove('on')); el.classList.add('on');
    };
    c.querySelectorAll('.ch-dot').forEach(el => { ['pointerenter', 'focus', 'click'].forEach(ev => el.addEventListener(ev, () => show(el))); });
    c.addEventListener('pointerleave', () => { tip.hidden = true; c.querySelectorAll('.ch-dot.on').forEach(x => x.classList.remove('on')); });
    c.addEventListener('focusout', () => { tip.hidden = true; });
  });
  // دائري: parts [{v, cls, l}]
  const donut = (parts, center, sub) => {
    const tot = parts.reduce((a, p) => a + num(p.v), 0); const R = 52, C = 2 * Math.PI * R; let off = 0;
    const segs = tot ? parts.filter(p => num(p.v) > 0).map(p => { const len = num(p.v) / tot * C; const s = `<circle cx="70" cy="70" r="${R}" fill="none" class="dn-${p.cls}" stroke-width="14" stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}" stroke-dashoffset="${(-off).toFixed(2)}" transform="rotate(-90 70 70)"/>`; off += len; return s; }).join('') : '';
    return `<div class="donut"><svg viewBox="0 0 140 140" role="img" aria-label="${E(center)} ${E(sub || '')}"><circle cx="70" cy="70" r="${R}" fill="none" class="dn-bg" stroke-width="14"/>${segs}<text x="70" y="68" text-anchor="middle" class="dn-n">${E(center)}</text><text x="70" y="88" text-anchor="middle" class="dn-s">${E(sub || '')}</text></svg><ul class="legend">${parts.map(p => `<li><i class="lg-${p.cls}"></i><span>${E(p.l)}</span><b>${E(p.v)}</b></li>`).join('')}</ul></div>`;
  };
  const bar = (pct, cls = 'v') => `<div class="mbar mb-${cls}" role="img" aria-label="${E(Math.round(num(pct)))}%"><i style="width:${Math.max(0, Math.min(100, num(pct)))}%"></i></div>`;
  window.V10 = { spark, area, bindCharts, donut, bar, esc: E };
})();
