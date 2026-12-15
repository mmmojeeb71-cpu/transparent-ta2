(async function boot() {
  try { ME = await api('/api/me'); } catch (e) { return; } mustChange(ME);
  META = await api('/api/meta');
  const tabs = TABS.filter(t => t[3]());
  if (!tabs.length) return (location.href = '/student');
  BATCHES = (await api('/api/batches')).map(b => [b.id, b.name]);
  const items = tabs.map(t => ({ id: t[0], t: t[1], i: t[2], sec: !!t[4], badge: t[0] === 'sec' }));
  if (ME.role === 'super') return (location.href = '/super');
  if (ME.role === 'admin' || ME.role === 'teacher') items.push({ id: 'bill', t: 'الاشتراك', i: 'card', href: '/billing', sec: true }, { id: 'bkp', t: 'النسخ الاحتياطي', i: 'db', href: '/backups', sec: true });
  if (!isStaff(ME.role)) items.push({ id: 'stu', t: 'صفحة الطالب', i: 'user', href: '/student', sec: true });
  shell({ items, who: `<b>${esc(ME.name)}</b>${ME.role === 'admin' ? 'المعيد الأصل' : (ME.kind || 'معيد')}`, status: true });
  if (isStaff(ME.role)) { pollStatus(); every(pollStatus, 15000); }
  go(tabs[0][0]);
  if (!isStaff(ME.role)) every(async () => { try { const m = await api('/api/me'); if (m.perms.slice().sort().join() !== ME.perms.slice().sort().join()) location.reload(); } catch (e) { } }, 30000);
})();
