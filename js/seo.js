// Small helper for the search-engine pages (library, city, area, near-me).
// Plain script, no modules: these pages must work fast on any phone.
(function () {
  "use strict";
  var BASE = new URL("..", (document.currentScript && document.currentScript.src) || location.href).pathname;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  var slug = function (s) { return String(s).toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); };
  var inr = function (n) { return "₹" + Number(n || 0).toLocaleString("en-IN"); };
  function km(a, b) {
    if (!a || !b || a.lat == null || b.lat == null) return null;
    var R = 6371, r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLng = (b.lng - a.lng) * r;
    var h = Math.pow(Math.sin(dLat / 2), 2) + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.pow(Math.sin(dLng / 2), 2);
    return 2 * R * Math.asin(Math.sqrt(h));
  }
  var fmtKm = function (d) { return d == null ? "" : d < 1 ? Math.round(d * 1000) + " m" : d.toFixed(1) + " km"; };
  function locate() {
    return new Promise(function (res, rej) {
      if (!navigator.geolocation) return rej(new Error("Location isn't available in this browser."));
      navigator.geolocation.getCurrentPosition(function (p) { res({ lat: p.coords.latitude, lng: p.coords.longitude }); },
        function () { rej(new Error("Location permission was denied. Pick your city below instead.")); }, { timeout: 12000, maximumAge: 600000 });
    });
  }
  var dataP;
  function data() { return dataP || (dataP = fetch(BASE + "seo/data.json").then(function (r) { return r.json(); })); }
  function nearestCity(pos, cities) {
    var best = null, bd = 1e9;
    Object.keys(cities || {}).forEach(function (c) {
      var p = cities[c]; if (!p || p[0] == null) return;
      var d = km(pos, { lat: p[0], lng: p[1] }); if (d < bd) { bd = d; best = c; }
    });
    return bd < 60 ? best : null;
  }

  // Mobile menu
  var mt = $("#menu-toggle");
  if (mt) mt.addEventListener("click", function () {
    var n = $("#site-nav"), open = n.classList.toggle("open");
    mt.setAttribute("aria-expanded", String(open));
  });

  // "You're in Jaipur" hint, from the city the visitor picked in the app or located here
  function cityHint() {
    var c = store.get("ss_city");
    $$("[data-city-hint]").forEach(function (el) {
      if (!c) { el.innerHTML = ""; return; }
      el.innerHTML = '<div class="notice">Looking in <strong>' + esc(c) + '</strong>? <a href="' + BASE + "libraries/" + slug(c) + '/">See study libraries in ' + esc(c) + "</a></div>";
    });
  }
  cityHint();
  // Remember the city of the page being read, so the app and other pages can use it
  var pageCity = document.body.getAttribute("data-city");
  if (pageCity) store.set("ss_city", pageCity);

  // Sort a static list by distance
  $$("[data-near]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      btn.disabled = true; btn.textContent = "Finding you…";
      locate().then(function (pos) {
        $$("[data-sortable]").forEach(function (ul) {
          var items = $$("li.lib-row", ul).map(function (li) {
            var d = km(pos, { lat: parseFloat(li.dataset.lat), lng: parseFloat(li.dataset.lng) });
            var s = $(".dist", li); if (s) s.textContent = d != null && !isNaN(d) ? " · " + fmtKm(d) + " away" : "";
            return { li: li, d: d == null || isNaN(d) ? 1e9 : d };
          });
          items.sort(function (a, b) { return a.d - b.d; }).forEach(function (x) { ul.appendChild(x.li); });
        });
        btn.textContent = "Sorted by distance";
      }).catch(function (e) { btn.disabled = false; btn.textContent = "Sort by distance from me"; alertInline(btn, e.message); });
    });
  });
  function alertInline(after, msg) {
    var p = document.createElement("p"); p.className = "small warn"; p.textContent = msg; after.insertAdjacentElement("afterend", p);
  }

  // Library-near-me finder
  var app = $("#near-app");
  if (app) {
    var st = { pos: null, f: {} }, results = $("[data-results]", app), status = $("[data-status]", app);
    var card = function (l, d) {
      var pct = l.totalSeats ? Math.round(l.taken / l.totalSeats * 100) : 0;
      var facs = (l.facilities || []).slice(0, 5).map(function (f) { return "<span>" + esc(f) + "</span>"; }).join("");
      var cover = l.photos && l.photos[0];
      return '<li class="lib-row' + (cover ? " has-photo" : "") + '">' +
        (cover ? '<a href="' + BASE + l.path + '" class="lib-thumb" tabindex="-1" aria-hidden="true"><img src="' + esc(cover.thumb || cover.url) + '" alt="" loading="lazy" referrerpolicy="no-referrer"></a>' : "") +
        '<a href="' + BASE + l.path + '" class="lib-main"><h3>' + esc(l.name) + (l.gbp ? ' <span class="chip chip-paid">Verified on Google</span>' : "") + "</h3>" +
        '<p class="muted">' + esc(l.area) + (l.area ? ", " : "") + esc(l.city) + (d != null ? " · <strong>" + fmtKm(d) + " away</strong>" : "") + "</p>" +
        '<p class="small">' + esc(l.hours) + '</p><p class="facs">' + facs + "</p></a>" +
        '<div class="lib-side"><p class="price">' + (l.minPrice ? inr(l.minPrice) : "—") + "<small>/month from</small></p>" +
        '<div class="occ"><span style="width:' + pct + '%"></span></div>' +
        '<p class="small">' + (l.free ? "<strong>" + l.free + "</strong> of " + l.totalSeats + " seats free" : "Full — join the waitlist") + "</p>" +
        '<a class="btn small" href="' + BASE + "#/lib/" + encodeURIComponent(l.id) + '">View seats</a></div></li>';
    };
    var render = function () {
      data().then(function (d) {
        var libs = d.libraries || [];
        var list = libs.map(function (l) { return { l: l, d: st.pos ? km(st.pos, l) : null }; }).filter(function (x) {
          var l = x.l, f = st.f;
          return (!f.ac || l.ac) && (!f.h24 || l.open24) && (!f.girls || l.girls) && (!f.free || l.free > 0) && (!f.budget || (l.minPrice && l.minPrice <= 1000));
        });
        if (st.pos) list.sort(function (a, b) { return (a.d == null ? 1e9 : a.d) - (b.d == null ? 1e9 : b.d); });
        else list.sort(function (a, b) { return (b.l.free > 0) - (a.l.free > 0) || (a.l.minPrice || 1e9) - (b.l.minPrice || 1e9); });
        if (st.pos) list = list.filter(function (x) { return x.d != null && x.d <= 50; });
        results.innerHTML = list.length ? list.slice(0, 30).map(function (x) { return card(x.l, x.d); }).join("") :
          '<li class="empty"><p>' + (libs.length ? (st.pos ? "No listed library matches within 50 km of you yet." : "No library matches these filters.") : "No libraries are listed yet.") +
          '</p><p class="small muted">Run a study library? <a href="' + BASE + 'for-library-owners/">List it free</a>.</p></li>';
      }).catch(function () { results.innerHTML = '<li class="empty"><p>Couldn\'t load libraries. Check your connection and try again.</p></li>'; });
    };
    $("[data-locate]", app).addEventListener("click", function (ev) {
      var b = ev.currentTarget; b.disabled = true; status.textContent = "Finding you…";
      locate().then(function (pos) {
        st.pos = pos; b.textContent = "Nearest first"; status.textContent = "Showing libraries within 50 km, nearest first.";
        data().then(function (d) { var c = nearestCity(pos, d.cities); if (c) { store.set("ss_city", c); cityHint(); } });
        render();
      }).catch(function (e) { b.disabled = false; status.textContent = e.message; });
    });
    $$("[data-f]", app).forEach(function (b) {
      b.addEventListener("click", function () {
        var k = b.dataset.f; st.f[k] = !st.f[k]; b.setAttribute("aria-pressed", String(!!st.f[k])); render();
      });
    });
    render();
  }
})();
