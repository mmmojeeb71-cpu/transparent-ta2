$('#brand').innerHTML = brand('auth-brand');
$('#pr').onclick = () => print(); $('#cl').onclick = () => close();
const u = new URLSearchParams(location.search), name = u.get('name'), auto = u.get('print');
u.delete('name'); u.delete('print'); u.set('fmt', 'json');
(async () => {
  try {
    const [d, me] = await Promise.all([api(`/api/reports/${encodeURIComponent(name)}?${u}`), api('/api/me')]);
    document.title = d.title; $('#t').textContent = d.title;
    $('#m').textContent = `Transparent TA — تحضير المعيد الشفاف • أُعدّ بواسطة ${me.name} • ${new Date().toLocaleString('ar-EG')} • ${d.rows.length} صف`;
    $('#b').innerHTML = tableHtml(d.columns, d.rows);
    if (auto) setTimeout(() => print(), 400);
  } catch (e) { $('#b').innerHTML = `<p class="tx-danger" role="alert">${esc(e.message)}</p>`; }
})();
