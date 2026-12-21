/* استئناف الجلسة (مثل تيليجرام): من فتح الرابط وفيه جلسة صالحة يدخل لوحته مباشرة ولو أُغلق التبويب أو حُذف.
   الرمز محفوظ في localStorage؛ الخادم هو من يقرّر الصلاحية (/api/me). لا تحويل عند ?stay=1 أو عند اكتمال دخول SSO.
   الفشل (شبكة/401) يترك الصفحة كما هي؛ 401 لا يمسح الرمز هنا (تتولاه الواجهات الأخرى). */
(function () {
  var t = ''; try { t = localStorage.getItem('tta_token') || ''; } catch (e) { return; }
  if (!t || /[?&](stay|sso|sso_err)=/.test(location.search)) return;
  if (window.__tta_resume) return; window.__tta_resume = 1;
  var done = false;
  fetch('/api/me', { headers: { Authorization: 'Bearer ' + t }, cache: 'no-store' }).then(function (r) {
    if (r.status === 401) { try { localStorage.removeItem('tta_token'); } catch (e) {} return null; }
    return r.ok ? r.json() : null;
  }).then(function (m) {
    if (done || !m || typeof m.home !== 'string' || !/^\/[a-z]+$/.test(m.home)) return;
    done = true; location.replace(m.home);
  }).catch(function () {});
})();
