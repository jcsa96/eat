(function () {
  "use strict";

  const restaurants = JSON.parse(document.getElementById("restaurants-data").textContent);
  const form = document.getElementById("filters");
  const list = document.getElementById("results");
  const count = document.getElementById("result-count");
  const search = document.querySelector("input[name='q']");
  const moreToggle = form.querySelector(".more-toggle");
  const moreFilters = document.getElementById("more-filters");
  const clearButton = form.querySelector(".clear-filters");
  const body = document.querySelector(".explore-body");
  const FILTERS = ["q", "city", "cuisine", "status", "price", "overall", "quality", "value", "service", "sort"];
  const MADRID = [40.4168, -3.7038];

  // ---------------------------------------------------------------- helpers

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "text") node.textContent = value;
      else if (key === "className") node.className = value;
      else node.setAttribute(key, value);
    }
    for (const child of children || []) if (child) node.append(child);
    return node;
  }

  // Grey stars with a gold copy clipped to the rating, so 4.3 shows 4⅓ stars.
  function starBar(value) {
    const fill = el("span", { className: "star-bar-fill" });
    fill.style.width = (Math.min(Math.max(value, 0), 5) / 5) * 100 + "%";
    return el("span", { className: "star-bar", role: "img", "aria-label": value.toFixed(1) + " out of 5" }, [fill]);
  }

  function fold(text) {
    return (text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  function mapsLink(r) {
    if (r.mapsUrl) return r.mapsUrl;
    if (r.lat !== null) return "https://www.google.com/maps/search/?api=1&query=" + r.lat + "," + r.lng;
    return null;
  }

  // ---------------------------------------------------------------- filters

  function readFilters() {
    const data = new FormData(form);
    const f = {};
    for (const key of FILTERS) f[key] = (data.get(key) || "").trim();
    return f;
  }

  function matches(r, f) {
    if (f.city && r.city !== f.city) return false;
    if (f.cuisine && !r.cuisines.includes(f.cuisine)) return false;
    if (f.status === "tried" && !r.tried) return false;
    if (f.status === "to-try" && r.tried) return false;
    if (f.price && (r.priceLevel === null || r.priceLevel > Number(f.price))) return false;
    for (const key of ["overall", "quality", "value", "service"]) {
      if (f[key] && (r[key] === null || r[key] < Number(f[key]))) return false;
    }
    if (f.q) {
      const haystack = fold([r.name, r.address, r.city, r.cuisines.join(" "), r.notes, r.recommendedBy].join(" "));
      if (!fold(f.q).split(/\s+/).every((word) => haystack.includes(word))) return false;
    }
    return true;
  }

  function sortResults(items, how) {
    const byName = (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
    if (how === "name") return items.sort(byName);
    if (how === "recent") return items.sort((a, b) => b.id - a.id);
    return items.sort((a, b) => (b.overall ?? -1) - (a.overall ?? -1) || byName(a, b));
  }

  // Keep the filters in the address bar so a filtered view can be shared.
  function syncUrl(f) {
    const params = new URLSearchParams();
    for (const key of FILTERS) {
      if (f[key] && !(key === "sort" && f[key] === "rating")) params.set(key, f[key]);
    }
    const query = params.toString();
    history.replaceState(null, "", query ? "?" + query : location.pathname);
  }

  function restoreFromUrl() {
    const params = new URLSearchParams(location.search);
    for (const key of FILTERS) {
      const field = form.elements[key];
      if (field && params.has(key)) field.value = params.get(key);
    }
    if (["quality", "value", "service"].some((key) => params.get(key))) showMore(true);
  }

  // ---------------------------------------------------------------- map

  const map = L.map("map", { scrollWheelZoom: true }).setView(MADRID, 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    // OpenStreetMap refuses tile requests without a Referer, and Django's default
    // Referrer-Policy (same-origin) sends none to other sites. Send just our
    // site's address (no path) for the tiles, and keep the strict policy elsewhere.
    referrerPolicy: "strict-origin-when-cross-origin",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const markerLayer = L.featureGroup().addTo(map);
  const markers = new Map();

  // A small pill with the score, centred on the spot. The icon itself has no
  // size; CSS centres the pill on it, so labels of any width line up.
  function markerIcon(r) {
    const label = r.overall !== null ? r.overall.toFixed(1) : r.tried ? "Tried" : "To try";
    return L.divIcon({
      className: "pin " + (r.overall !== null ? "pin-rated" : "pin-unrated"),
      html: "<span>" + label + "</span>",
      iconSize: [0, 0],
      popupAnchor: [0, -14],
    });
  }

  function popupContent(r) {
    const link = mapsLink(r);
    return el("div", { className: "popup" }, [
      el("strong", { text: r.name }),
      el("div", { className: "muted small", text: [r.cuisines.join(", "), r.price].filter(Boolean).join(" · ") }),
      r.overall !== null
        ? el("div", { className: "popup-rating" }, [starBar(r.overall), " " + r.overall.toFixed(1)])
        : el("div", { className: "popup-rating muted", text: r.tried ? "Not rated" : "To try" }),
      el("a", { href: "#r-" + r.id, className: "small", text: "Details" }),
      link ? el("span", { text: " · " }) : null,
      link ? el("a", { href: link, target: "_blank", rel: "noopener", className: "small", text: "Open in Google Maps" }) : null,
    ]);
  }

  for (const r of restaurants) {
    if (r.lat === null || r.lng === null) continue;
    const marker = L.marker([r.lat, r.lng], {
      icon: markerIcon(r), title: r.name, riseOnHover: true, zIndexOffset: r.overall !== null ? 100 : 0,
    });
    marker.bindPopup(() => popupContent(r));
    marker.on("click", () => highlight(r.id, { scroll: true }));
    markers.set(r.id, marker);
  }

  let firstFit = true;
  function updateMap(visible) {
    markerLayer.clearLayers();
    for (const r of visible) {
      const marker = markers.get(r.id);
      if (marker) markerLayer.addLayer(marker);
    }
    if (markerLayer.getLayers().length) {
      map.fitBounds(markerLayer.getBounds(), { padding: [40, 40], maxZoom: 15, animate: !firstFit });
    }
    firstFit = false;
  }

  // ---------------------------------------------------------------- list

  function ratingRow(label, value) {
    const fill = el("span", { className: "bar-fill" });
    if (value !== null) fill.style.width = (Math.min(Math.max(value, 0), 5) / 5) * 100 + "%";
    return el("div", { className: "rating-row" }, [
      el("span", { text: label }),
      el("span", { className: "bar", "aria-hidden": "true" }, [fill]),
      el("span", { className: "num" + (value === null ? " muted" : ""), text: value === null ? "–" : value.toFixed(1) }),
    ]);
  }

  function card(r) {
    const link = mapsLink(r);
    const meta = [r.cuisines.join(", "), r.price, r.city].filter(Boolean).join(" · ");
    const details = el("div", { className: "card-details" }, [
      [r.quality, r.value, r.service].some((v) => v !== null)
        ? el("div", { className: "rating-grid" }, [
            ratingRow("Quality", r.quality),
            ratingRow("Value for money", r.value),
            ratingRow("Service", r.service),
          ])
        : null,
      r.notes ? el("p", { className: "notes", text: r.notes }) : null,
      r.address ? el("p", { className: "small muted", text: r.address }) : null,
      r.recommendedBy ? el("p", { className: "small muted", text: "Recommended by " + r.recommendedBy }) : null,
      el("p", { className: "card-links small" }, [
        link ? el("a", { href: link, target: "_blank", rel: "noopener", text: "Open in Google Maps" }) : null,
        r.lat === null ? el("span", { className: "muted", text: "No map location yet" }) : null,
      ]),
    ]);

    const item = el("li", { id: "r-" + r.id, className: "result-card", "data-id": r.id, tabindex: "0" }, [
      el("div", { className: "card-head" }, [
        el("div", {}, [el("h2", { text: r.name }), el("div", { className: "muted small", text: meta })]),
        r.overall !== null
          ? el("span", { className: "score-number", title: "Overall rating", "aria-label": "Overall " + r.overall.toFixed(1) + " out of 5", text: r.overall.toFixed(1) })
          : el("span", { className: r.tried ? "badge badge-tried" : "badge", text: r.tried ? "Not rated" : "To try" }),
      ]),
      details,
    ]);

    item.addEventListener("click", (event) => {
      if (event.target.closest("a")) return;
      toggle(r.id);
    });
    item.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        toggle(r.id);
      }
    });
    return item;
  }

  function toggle(id) {
    const item = document.getElementById("r-" + id);
    const opening = !item.classList.contains("open");
    highlight(id, { scroll: false, open: opening });
    const marker = markers.get(id);
    if (opening && marker && markerLayer.hasLayer(marker)) {
      if (body.dataset.view === "list" && window.matchMedia("(max-width: 800px)").matches) return;
      map.setView(marker.getLatLng(), Math.max(map.getZoom(), 15));
      marker.openPopup();
    }
  }

  function highlight(id, options) {
    const opts = Object.assign({ scroll: false, open: true }, options);
    for (const node of list.querySelectorAll(".result-card.open")) {
      if (node.dataset.id !== String(id)) node.classList.remove("open");
    }
    const item = document.getElementById("r-" + id);
    if (!item) return;
    item.classList.toggle("open", opts.open);
    for (const [markerId, marker] of markers) {
      const icon = marker.getElement();
      if (icon) icon.classList.toggle("pin-active", opts.open && markerId === id);
    }
    if (opts.scroll) item.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // ---------------------------------------------------------------- render

  function render() {
    const f = readFilters();
    const visible = sortResults(restaurants.filter((r) => matches(r, f)), f.sort);
    list.replaceChildren(...visible.map(card));
    if (!visible.length) {
      list.append(el("li", { className: "muted empty", text: restaurants.length ? "Nothing matches these filters." : "No restaurants yet." }));
    }
    const onMap = visible.filter((r) => markers.has(r.id)).length;
    count.textContent =
      visible.length + " of " + restaurants.length + " restaurants" +
      (onMap < visible.length ? " (" + (visible.length - onMap) + " without a map location)" : "");
    updateMap(visible);
    syncUrl(f);
    markActiveFilters(f);
  }

  // A filter pill turns orange while it is set, and "Clear" shows once any is.
  function markActiveFilters(f) {
    for (const select of form.querySelectorAll(".chips-row select")) {
      select.classList.toggle("on", Boolean(select.value));
    }
    clearButton.hidden = !FILTERS.some((key) => key !== "sort" && f[key]);
  }

  function showMore(open) {
    moreFilters.hidden = !open;
    moreToggle.hidden = open;
    moreToggle.setAttribute("aria-expanded", String(open));
  }
  moreToggle.addEventListener("click", () => {
    showMore(true);
    moreFilters.querySelector("select").focus();
  });

  // "/" jumps to the search box, as on many sites.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target.closest("input, select, textarea, [contenteditable]")) return;
    event.preventDefault();
    search.focus();
  });

  form.addEventListener("input", render);
  form.addEventListener("change", render);
  // The search box sits in the top bar, outside the form, so listen to it directly.
  search.addEventListener("input", render);
  form.addEventListener("submit", (event) => event.preventDefault());
  form.addEventListener("reset", () => setTimeout(render, 0));

  // Phone layout: switch between list and map.
  for (const button of document.querySelectorAll(".view-toggle button")) {
    button.addEventListener("click", () => {
      body.dataset.view = button.dataset.view;
      for (const other of document.querySelectorAll(".view-toggle button")) {
        other.classList.toggle("active", other === button);
      }
      if (button.dataset.view === "map") {
        map.invalidateSize();
        if (markerLayer.getLayers().length) map.fitBounds(markerLayer.getBounds(), { padding: [40, 40], maxZoom: 15 });
      }
    });
  }

  // "Details" link inside a map popup.
  document.addEventListener("click", (event) => {
    const link = event.target.closest(".popup a[href^='#r-']");
    if (!link) return;
    event.preventDefault();
    const id = Number(link.getAttribute("href").slice(3));
    document.querySelector(".view-toggle button[data-view='list']").click();
    highlight(id, { scroll: true });
  });

  restoreFromUrl();
  render();
})();
