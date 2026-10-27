(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; }
  META = await api('/api/meta');
  const tabs = TABS.filter(t => t[3]());
  if (!tabs.length) return (location.href = '/student');
  BATCHES = (await api('/api/batches')).map(b => [b.id, b.name]);
  const items = tabs.map(t => ({ id: t[0], t: t[1], i: t[2], sec: !!t[4], badge: t[0] === 'sec' }));
  if (ME.role !== 'admin') items.push({ id: 'stu', t: 'صفحة الطالب', i: 'user', href: '/student', sec: true });
  shell({ items, who: `<b>${esc(ME.name)}</b>${ME.role === 'admin' ? 'المعيد' : 'مندوب'}`, status: ME.role === 'admin' });
  if (ME.role === 'admin') { pollStatus(); every(pollStatus, 15000); }
  go(tabs[0][0]);
})();
