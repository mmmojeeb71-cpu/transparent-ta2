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
  var TILES = [
    ['https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }],
    ['https://{s}.basemaps.cartocdn.com/rasterTiles/voyager/{z}/{x}/{y}.png', { maxZoom: 19, subdomains: 'abcd', attribution: '© OpenStreetMap © CARTO' }],
    ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', { maxZoom: 18, attribution: 'Tiles © Esri' }]
  ];
  var HOW = 'لتفعيل الموقع: اضغط أيقونة القفل بجوار عنوان الموقع ← إعدادات الموقع (Site settings) ← الموقع الجغرافي ← سماح (Allow)، ثم اضغط «استخدم موقعي الحالي».';

  /* picker: يربط عناصر الصفحة بخريطة لتحديد نقطة */
  function picker(o) {
    var map, mk, ti = 0, tl, errs = 0;
    function useTiles(i) {
      if (tl) map.removeLayer(tl);
      ti = i; errs = 0;
      tl = L.tileLayer(TILES[i][0], TILES[i][1]).addTo(map);
      tl.on('tileerror', function () { if (++errs === 4 && ti + 1 < TILES.length) useTiles(ti + 1); });   /* مزوّد الخريطة محجوب/بطيء ← بديل تلقائي */
    }
    function set(lat, lng, zoom, fly) {
      lat = Math.round(lat * 1e6) / 1e6; lng = Math.round(lng * 1e6) / 1e6;
      o.lat.value = lat; o.lng.value = lng;
      o.out.textContent = 'الموقع المحدد: ' + lat + ' , ' + lng;
      if (!map) return;
      if (!mk) { mk = L.marker([lat, lng], { draggable: true }).addTo(map); mk.on('dragend', function () { var p = mk.getLatLng(); set(p.lat, p.lng); }); } else mk.setLatLng([lat, lng]);
      if (fly) map.setView([lat, lng], zoom || 16);
    }
    function locate(auto) {
      if (!navigator.geolocation) { o.out.textContent = 'متصفحك لا يدعم تحديد الموقع. حدّده بالبحث أو بالنقر على الخريطة.'; return; }
      o.out.textContent = '📍 سيظهر إشعار من المتصفح يطلب إذن الموقع — اضغط «سماح / Allow» ليُحدَّد موقع مؤسستك تلقائياً.';
      navigator.geolocation.getCurrentPosition(function (p) { set(p.coords.latitude, p.coords.longitude, 17, true); },
        function (e) {
          if (e.code === 1) o.out.textContent = '⚠️ الموقع غير مسموح لهذا الموقع. ' + HOW + ' أو حدّد المكان يدوياً على الخريطة.';
          else if (e.code === 3) o.out.textContent = 'انتهت مهلة تحديد الموقع. أعد المحاولة أو حدّده على الخريطة.';
          else o.out.textContent = 'تعذّر تحديد موقعك (تأكد من تفعيل خدمة الموقع في جهازك). حدّده على الخريطة.';
        }, { enableHighAccuracy: false, timeout: 20000, maximumAge: 120000 });
    }
    load().then(function () {
      var s0 = o.lat.value ? [+o.lat.value, +o.lng.value] : [20, 40];
      map = L.map(o.map, { scrollWheelZoom: true, tap: true }).setView(s0, o.lat.value ? 16 : 4);
      useTiles(0);
      map.on('click', function (e) { set(e.latlng.lat, e.latlng.lng); });
      if (o.lat.value) set(+o.lat.value, +o.lng.value, 16, true);
      var fix = function () { map.invalidateSize(); };
      setTimeout(fix, 200); setTimeout(fix, 900);
      if (window.ResizeObserver) new ResizeObserver(fix).observe(o.map);          /* عند ظهور الحاوية لاحقاً (خطوة/تبويب) */
      window.addEventListener('resize', fix);
      /* أطلب الإذن فور فتح الخريطة إن لم يحدَّد موقع بعد */
      if (!o.lat.value) {
        if (navigator.permissions && navigator.permissions.query) navigator.permissions.query({ name: 'geolocation' }).then(function (st) {
          if (st.state === 'denied') o.out.textContent = '⚠️ الموقع محجوب لهذا الموقع. ' + HOW;
          else locate(true);
        }).catch(function () { locate(true); }); else locate(true);
      }
    }).catch(function (e) { o.out.textContent = e.message + ' — يمكنك البحث باسم المكان أو استخدام موقعك الحالي'; });
    o.me.onclick = function () { locate(false); };
    function show(list) {
      o.res.innerHTML = list.length ? list.map(function (x, i) { return '<li><button type="button" class="btn sm" data-i="' + i + '">' + esc(x.name).slice(0, 120) + '</button></li>'; }).join('') : '<li>لا نتائج</li>';
      Array.prototype.forEach.call(o.res.querySelectorAll('button'), function (b) { b.onclick = function () { var x = list[+b.dataset.i]; set(x.lat, x.lon, 16, true); o.res.innerHTML = ''; }; });
    }
    function tmo(u) { var c = new AbortController(), t = setTimeout(function () { c.abort(); }, 9000); return fetch(u, { signal: c.signal }).then(function (r) { clearTimeout(t); if (!r.ok) throw 0; return r.json(); }); }
    o.search.onclick = function () {
      var q = o.q.value.trim(); if (q.length < 2) return;
      o.res.innerHTML = '<li>جارٍ البحث…</li>';
      tmo('https://nominatim.openstreetmap.org/search?format=json&limit=6&accept-language=ar&q=' + encodeURIComponent(q))
        .then(function (a) { return a.map(function (x) { return { name: x.display_name, lat: +x.lat, lon: +x.lon }; }); })
        .catch(function () {                                                       /* بديل: Photon */
          return tmo('https://photon.komoot.io/api/?limit=6&q=' + encodeURIComponent(q)).then(function (j) {
            return (j.features || []).map(function (f) { var p = f.properties || {}; return { name: [p.name, p.street, p.city, p.state, p.country].filter(Boolean).join('، '), lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }; });
          });
        })
        .then(show).catch(function () { o.res.innerHTML = '<li>تعذّر البحث الآن — انقر على الخريطة أو استخدم موقعك الحالي</li>'; });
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
