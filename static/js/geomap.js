/* منتقي موقع على الخريطة (Leaflet + OpenStreetMap). يُحمَّل Leaflet عند الحاجة فقط.
   الموقع الجغرافي من المتصفح يتطلب HTTPS وإذن المستخدم؛ البحث عبر Nominatim (الاستخدام العادل: طلب لكل نقرة بحث). */
(function () {
  var LJS = 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js', LCSS = 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css';
  var loading = null;
  function load() {
    if (window.L) return Promise.resolve();
    if (loading) return loading;
    loading = new Promise(function (ok, bad) {
      var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = LCSS; document.head.appendChild(l);
      var s = document.createElement('script'); s.src = LJS; s.onload = ok; s.onerror = function () { loading = null; bad(new Error('تعذّر تحميل الخريطة')); }; document.head.appendChild(s);
    });
    return loading;
  }
  function esc(t) { return String(t).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* picker: يربط عناصر الصفحة بخريطة لتحديد نقطة */
  function picker(o) {
    var map, mk;
    function set(lat, lng, zoom, fly) {
      lat = Math.round(lat * 1e6) / 1e6; lng = Math.round(lng * 1e6) / 1e6;
      o.lat.value = lat; o.lng.value = lng;
      o.out.textContent = 'الموقع المحدد: ' + lat + ' , ' + lng;
      if (!map) return;
      if (!mk) { mk = L.marker([lat, lng], { draggable: true }).addTo(map); mk.on('dragend', function () { var p = mk.getLatLng(); set(p.lat, p.lng); }); } else mk.setLatLng([lat, lng]);
      if (fly) map.setView([lat, lng], zoom || 16);
    }
    load().then(function () {
      var s0 = o.lat.value ? [+o.lat.value, +o.lng.value] : [20, 40];
      map = L.map(o.map, { scrollWheelZoom: false }).setView(s0, o.lat.value ? 16 : 4);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
      map.on('click', function (e) { set(e.latlng.lat, e.latlng.lng); });
      if (o.lat.value) set(+o.lat.value, +o.lng.value, 16, true);
      setTimeout(function () { map.invalidateSize(); }, 300);
    }).catch(function (e) { o.out.textContent = e.message + ' — يمكنك إدخال الموقع بالبحث أو بموقعك الحالي'; });
    o.me.onclick = function () {
      if (!navigator.geolocation) { o.out.textContent = 'متصفحك لا يدعم تحديد الموقع'; return; }
      o.out.textContent = 'اسمح للمتصفح بالوصول إلى موقعك…';
      navigator.geolocation.getCurrentPosition(function (p) { set(p.coords.latitude, p.coords.longitude, 17, true); },
        function (e) { o.out.textContent = e.code === 1 ? 'رفضتَ إذن الموقع. فعّله من إعدادات المتصفح، أو حدّده يدوياً على الخريطة.' : 'تعذّر تحديد موقعك. حدّده على الخريطة.'; },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
    };
    o.search.onclick = function () {
      var q = o.q.value.trim(); if (q.length < 2) return;
      o.res.innerHTML = '<li>جارٍ البحث…</li>';
      fetch('https://nominatim.openstreetmap.org/search?format=json&limit=6&accept-language=ar&q=' + encodeURIComponent(q)).then(function (r) { return r.json(); }).then(function (a) {
        o.res.innerHTML = a.length ? a.map(function (x, i) { return '<li><button type="button" class="btn sm" data-i="' + i + '">' + esc(x.display_name).slice(0, 120) + '</button></li>'; }).join('') : '<li>لا نتائج</li>';
        Array.prototype.forEach.call(o.res.querySelectorAll('button'), function (b) { b.onclick = function () { var x = a[+b.dataset.i]; set(+x.lat, +x.lon, 16, true); o.res.innerHTML = ''; }; });
      }).catch(function () { o.res.innerHTML = '<li>تعذّر البحث الآن</li>'; });
    };
    o.q.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); o.search.click(); } };
  }
  /* رابط عرض نقطة داخل المنصة (إطار OpenStreetMap) */
  function embed(lat, lng) {
    var d = 0.004;
    return 'https://www.openstreetmap.org/export/embed.html?bbox=' + [lng - d, lat - d, lng + d, lat + d].join('%2C') + '&layer=mapnik&marker=' + lat + '%2C' + lng;
  }
  function link(lat, lng) { return 'https://www.openstreetmap.org/?mlat=' + lat + '&mlon=' + lng + '#map=17/' + lat + '/' + lng; }
  window.GeoMap = { picker: picker, embed: embed, link: link };
})();
