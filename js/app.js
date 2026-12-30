// UW food guide: list + map of one region, narrowed by scene, price, opening hours and search.
// Data: js/restaurants.js (hand-written) + js/dudu-updates.js (live info); opening times: js/hours.js

// === Utility ===
function escapeHTML(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
function $(sel) { return document.querySelector(sel); }
function $all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }
function shortDate(iso) {
  var p = String(iso).split("-");
  return p.length === 3 ? Number(p[1]) + "/" + Number(p[2]) : iso;
}
function toast(text) {
  var el = $("#toast");
  el.textContent = text;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(function () { el.classList.remove("show"); }, 2600);
}

// === Config ===
// Restaurants carry an optional `region` field: "ave" (default) or "bellevue".
// `core` (metres): the map opens on places this close to the center; the rest is one tap away.
var regionConfig = {
  ave: { name: "华大周边", city: "Seattle, WA", center: [47.6612, -122.3131], zoom: 16, core: 900, docTitle: "UW Ave 美食攻略 · 今天想吃点什么" },
  bellevue: { name: "Bellevue", city: "Bellevue, WA", center: [47.6101, -122.2015], zoom: 13, core: Infinity, docTitle: "Bellevue 美食攻略 · 今天想吃点什么" },
};
var categories = {
  chinese: { label: "中餐" },
  hotpot: { label: "火锅烤肉" },
  japanese: { label: "日料" },
  korean: { label: "韩餐" },
  southeast: { label: "东南亚" },
  western: { label: "西餐" },
  fastfood: { label: "快餐 / 咖啡轻食" },
  dessert: { label: "甜品奶茶" },
};
// Each scene is a shop on the street at the top of the page, with a drawing from art.js.
// A scene is a tag in a restaurant's `scenes`, unless it has its own `test`.
var scenes = [
  { id: "warm", label: "雨天暖胃", art: "stonepot" },
  { id: "sweet", label: "想吃甜口", art: "cake" },
  { id: "budget", label: "穷鬼套餐", art: "bento" },
  { id: "group", label: "聚餐请客", art: "hotpot" },
  { id: "solo", label: "一个人吃", art: "noodles" },
  { id: "ayce", label: "自助吃饱", art: "grill" },
  { id: "late", label: "赶due夜宵", art: "skewers", test: function (r) { return opensLate(r.live, clock); } },
  { id: "unvisited", label: "ZZ没去过", art: "dumpling", test: function (r) { return !r.visited; } },
];
var DUDU_STALE_DAYS = 45;

// === State ===
var currentRegion = "ave";
var filters = { scene: null, category: "", price: 0, open: false, visited: false, fav: false, query: "" };
var clock = null; // Seattle time, refreshed every minute
var openId = null; // the expanded card
var favs = loadFavs();

// === Data ===
// js/dudu-updates.js (written by the Dudu agent after the owner approves) holds live info
// per restaurant id. It never edits restaurants.js; it is merged over it here.
function applyDuduOverlay() {
  var updates = typeof duduUpdates !== "undefined" ? duduUpdates : {};
  restaurants.forEach(function (r) {
    var u = updates[r.id];
    u = u && typeof u === "object" ? u : null;
    r.dudu = u;
    if (u && typeof u.visited === "boolean") r.visited = u.visited; // set by the owner in the dashboard
    if (u && u.location) {
      r.address = u.location.address || r.address;
      r.dataAddr = u.location.dataAddr || r.dataAddr;
      r.lat = typeof u.location.lat === "number" ? u.location.lat : r.lat;
      r.lng = typeof u.location.lng === "number" ? u.location.lng : r.lng;
    }
  });
}
// Worked out once from the merged data; the filters read these
function deriveFields() {
  restaurants.forEach(function (r) {
    var u = r.dudu || {};
    r.live = {
      status: r.closed ? "permanently_closed" : u.status,
      hoursWeekly: u.hoursWeekly,
      holidayHours: Array.isArray(u.holidayHours) ? u.holidayHours : [],
    };
    r.maxPrice = maxPrice(r.price);
    r.searchText = [r.name, r.nameEn, r.address, categories[r.category].label]
      .concat(r.tags, r.dishes.map(function (d) { return d.name; }))
      .join(" ")
      .toLowerCase();
  });
}
// "$$ · $15-30" -> 30; "$50+" has no upper end
function maxPrice(text) {
  if (/\+\s*$/.test(text)) return Infinity;
  var numbers = String(text).match(/\d+(\.\d+)?/g);
  return numbers ? Math.max.apply(null, numbers.map(Number)) : Infinity;
}
function regionOf(r) { return regionConfig[r.region] ? r.region : "ave"; }
function byId(id) { return restaurants.filter(function (r) { return r.id === id; })[0]; }
function statusOf(r) {
  try {
    return openStatus(r.live, clock);
  } catch (e) { // malformed hours must never break the page
    return { state: "unknown", text: "营业时间待确认" };
  }
}
function isGone(r) { return r.live.status === "permanently_closed"; }
function regionRestaurants() {
  return restaurants.filter(function (r) { return regionOf(r) === currentRegion && !isGone(r); });
}
function inScene(r, id) {
  var scene = scenes.filter(function (s) { return s.id === id; })[0];
  return scene.test ? scene.test(r) : (r.scenes || []).indexOf(id) >= 0;
}
function matches(r) {
  var words = filters.query.toLowerCase().split(/\s+/).filter(Boolean);
  return (
    (!filters.scene || inScene(r, filters.scene)) &&
    (!filters.category || r.category === filters.category) &&
    (!filters.price || r.maxPrice <= filters.price) &&
    (!filters.open || isOpenState(statusOf(r).state)) &&
    (!filters.visited || r.visited) &&
    (!filters.fav || favs.indexOf(r.id) >= 0) &&
    words.every(function (w) { return r.searchText.indexOf(w) >= 0; })
  );
}
function filtersOn() {
  return !!(filters.scene || filters.category || filters.price || filters.open || filters.visited || filters.fav || filters.query);
}
function clearFilters() {
  filters = { scene: null, category: "", price: 0, open: false, visited: false, fav: false, query: "" };
  $("#search").value = "";
}
// ZZ's own picks first; otherwise the guide's order
function results() {
  var list = regionRestaurants().filter(matches);
  return list.filter(function (r) { return r.visited; }).concat(list.filter(function (r) { return !r.visited; }));
}

// === Favorites (this browser only) ===
function loadFavs() {
  try {
    var saved = JSON.parse(localStorage.getItem("uwfood.favs"));
    return Array.isArray(saved) ? saved : [];
  } catch (e) { return []; }
}
function toggleFav(id) {
  var i = favs.indexOf(id);
  if (i >= 0) favs.splice(i, 1);
  else favs.push(id);
  try {
    localStorage.setItem("uwfood.favs", JSON.stringify(favs));
  } catch (e) { /* private mode: kept until the page closes */ }
  toast(i >= 0 ? "已取消收藏" : "已收藏，只存在这个浏览器里");
}

// === Cards ===
function mapsLink(r) {
  var query = r.dataAddr || r.name + ", " + r.address + ", " + regionConfig[regionOf(r)].city;
  return "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(query);
}
function isZZ(note) { return /ZZ|个人最爱/.test(note || ""); }

// The one dish worth showing before the card is opened
function topDish(r) {
  function find(re) { return r.dishes.filter(function (d) { return re.test(d.note || ""); })[0]; }
  var d = find(/(ZZ.*(推荐|必点|常点))|个人最爱/);
  if (d) return { label: "ZZ 推荐", zz: true, name: d.name };
  d = find(/ZZ/);
  if (d) return { label: "ZZ 吃过", zz: true, name: d.name };
  d = find(/必点|必试/);
  if (d) return { label: "必点", name: d.name };
  d = find(/招牌/);
  if (d) return { label: "招牌", name: d.name };
  d = find(/推荐/) || r.dishes[0];
  return d ? { label: d.note && /推荐/.test(d.note) ? "推荐" : "", name: d.name } : null;
}

function statusHTML(r) {
  var s = statusOf(r);
  return '<span class="status ' + s.state + '">' + escapeHTML(s.text) + "</span>";
}
function dishHTML(r) {
  var d = topDish(r);
  if (!d) return "";
  var label = d.zz ? '<span class="zz">' + d.label + "</span> " : d.label && d.label + "：";
  return '<span class="item-dish">' + label + escapeHTML(d.name) + "</span>";
}
function headHTML(r) {
  return (
    '<span class="item-text">' +
    '<span class="item-name">' + escapeHTML(r.name) + (r.nameEn && r.nameEn !== r.name ? " <small>" + escapeHTML(r.nameEn) + "</small>" : "") + "</span>" +
    '<span class="item-line">' + statusHTML(r) + "</span>" +
    '<span class="item-line">' + escapeHTML(r.tags.join(" / ")) + " · " + escapeHTML(r.price.replace(/^\$+ · /, "")) + "</span>" +
    dishHTML(r) +
    "</span>" +
    '<span class="item-art">' + artSVG(artKey(r)) + (r.visited ? '<span class="stamp">ZZ<br>探过</span>' : "") + "</span>"
  );
}
function itemHTML(r) {
  var open = r.id === openId;
  var fav = favs.indexOf(r.id) >= 0;
  return (
    '<article class="item' + (open ? " open" : "") + '" data-id="' + escapeHTML(r.id) + '" style="--bg: ' + ART[artKey(r)].bg + '">' +
    '<button type="button" class="item-head" aria-expanded="' + open + '">' + headHTML(r) + "</button>" +
    '<button type="button" class="fav" aria-pressed="' + fav + '" aria-label="收藏 ' + escapeHTML(r.name) + '">' + (fav ? "♥" : "♡") + "</button>" +
    (open ? detailHTML(r) : "") +
    "</article>"
  );
}

function detailHTML(r) {
  var badges = (r.badges || []).map(function (b) {
    return '<span class="badge' + (b.indexOf("⚠️") === 0 ? " warn" : "") + '">' + escapeHTML(b) + "</span>";
  }).join("");
  var dishes = r.dishes.map(function (d) {
    return "<li><span>" + escapeHTML(d.name) + "</span>" +
      (d.note ? "<span" + (isZZ(d.note) ? ' class="by-zz"' : "") + ">" + escapeHTML(d.note) + "</span>" : "") + "</li>";
  }).join("");
  var notes = (r.notes || []).map(function (n) {
    return '<p class="note' + (n.type === "caution" ? " caution" : "") + '">' + escapeHTML(n.text) + "</p>";
  }).join("");
  return (
    '<div class="detail">' +
    (badges ? '<div class="badges">' + badges + "</div>" : "") +
    (dishes ? '<ul class="dishes">' + dishes + "</ul>" : "") +
    notes +
    factsHTML(r) +
    '<div class="actions">' +
    '<a class="btn primary" href="' + escapeHTML(mapsLink(r)) + '" target="_blank" rel="noopener">导航过去</a>' +
    '<button type="button" class="btn" data-act="share">分享这家</button>' +
    '<button type="button" class="btn show-on-map" data-act="map">在地图上看</button>' +
    "</div></div>"
  );
}

// Keep "11:00–21:30" on one line on narrow phones.
function keepTimes(html) {
  return html.replace(/(\d{1,2}:\d{2}–\d{1,2}:\d{2})/g, '<span class="nowrap">$1</span>');
}

// Address + Dudu's live info. Past holidays, expired deals and past events are hidden
// automatically, so old info drops off without a new approval.
function factsHTML(r) {
  var rows = [["地址", escapeHTML(r.address)]];
  var checked = "";
  try {
    checked = duduRows(r.dudu, rows);
  } catch (e) { // a malformed entry must never break the card: show the address only
    if (window.console) console.warn("Dudu entry skipped for", r.id, e);
    rows = rows.slice(0, 1);
  }
  return '<dl class="facts">' + rows.map(function (row) {
    return "<dt>" + row[0] + "</dt><dd>" + row[1] + "</dd>";
  }).join("") + "</dl>" + checked;
}
function duduRows(u, rows) {
  if (!u) return "";
  var today = clock.iso;
  function add(label, parts) {
    if (parts.length) rows.push([label, keepTimes(parts.map(escapeHTML).join("<br>"))]);
  }
  add("营业时间", u.hours ? u.hours.split("；") : []);
  add("节假日", (u.holidayHours || [])
    .filter(function (h) { return h.date >= today; })
    .sort(function (a, b) { return a.date < b.date ? -1 : 1; })
    .map(function (h) { return shortDate(h.date) + " " + h.text; }));
  add("新品 / 特色", (u.specials || []).length ? [u.specials.join("、")] : []);
  add("优惠", (u.deals || [])
    .filter(function (d) { return !d.until || d.until >= today; })
    .map(function (d) { return d.text + (d.until ? "（至 " + shortDate(d.until) + "）" : ""); }));
  add("活动", (u.events || [])
    .filter(function (e) { return !e.date || e.date >= today; })
    .map(function (e) { return (e.date ? shortDate(e.date) + " " : "") + e.text; }));
  add("近期评价", u.reviewSummary ? [u.reviewSummary] : []);
  if (!u.verifiedAt) return "";
  var days = Math.floor((new Date(today) - new Date(u.verifiedAt)) / 86400000);
  return '<p class="checked' + (days > DUDU_STALE_DAYS ? " stale" : "") + '">🐾 Dudu 最后核实于 ' + escapeHTML(shortDate(u.verifiedAt)) + "</p>";
}

// === List ===
function renderResults() {
  var list = results();
  var open = list.filter(function (r) { return isOpenState(statusOf(r).state); });
  var unknown = list.filter(function (r) { return statusOf(r).state === "unknown"; });
  var shut = list.filter(function (r) { return open.indexOf(r) < 0 && unknown.indexOf(r) < 0; });
  function group(title, items) {
    return items.length
      ? '<h2 class="group-title">' + title + '</h2><div class="cards">' + items.map(itemHTML).join("") + "</div>"
      : "";
  }
  $("#results").innerHTML = list.length
    ? group("现在营业", open) + group("现在没开", shut) + group("营业时间待确认", unknown)
    : '<div class="empty"><p>' + emptyText() + '</p><button type="button" class="btn" data-act="clear">清除筛选</button></div>';
  $("#result-count").textContent = list.length + " 家" + (open.length ? "，" + open.length + " 家正在营业" : "");
  $("#clear-filters").hidden = !filtersOn();
}
function emptyText() {
  if (filters.fav && !favs.length) return "还没有收藏。点店名旁边的 ♡ 就能收藏。";
  return filters.open ? "现在没有符合条件的店开着。" : "没有符合条件的店，少选几个条件试试。";
}

function renderControls() {
  var inRegion = regionRestaurants();
  $all("[data-region-switch]").forEach(function (b) {
    b.setAttribute("aria-pressed", String(b.dataset.regionSwitch === currentRegion));
  });
  $("#scenes").innerHTML = scenes.map(function (s) {
    var n = inRegion.filter(function (r) { return inScene(r, s.id); }).length;
    if (n < 2 && s.id !== filters.scene) return ""; // one place is not a choice
    return (
      '<button type="button" class="shop shop-' + s.id + '" data-scene="' + s.id + '" aria-pressed="' + (filters.scene === s.id) + '" aria-label="' + s.label + "，" + n + ' 家">' +
      '<span class="sign">' + s.label + "</span>" +
      '<span class="front"><span class="awning"></span><span class="window">' + artSVG(s.art) + "</span>" +
      '<span class="count">' + n + " 家</span></span></button>"
    );
  }).join("");
  var scene = scenes.filter(function (s) { return s.id === filters.scene; })[0];
  $("#scene-chip").hidden = !scene;
  $("#scene-chip").textContent = scene ? scene.label + " ×" : "";
  $("#category").innerHTML = '<option value="">全部菜系</option>' + Object.keys(categories).map(function (key) {
    var n = inRegion.filter(function (r) { return r.category === key; }).length;
    return n ? '<option value="' + key + '">' + categories[key].label + "（" + n + "）</option>" : "";
  }).join("");
  $("#category").value = filters.category;
  $("#category").classList.toggle("on", !!filters.category);
  $all("[data-toggle]").forEach(function (b) { b.setAttribute("aria-pressed", String(filters[b.dataset.toggle])); });
  $all("[data-price]").forEach(function (b) { b.setAttribute("aria-pressed", String(filters.price === Number(b.dataset.price))); });
}

function renderRegion() {
  var cfg = regionConfig[currentRegion];
  var inRegion = regionRestaurants();
  document.title = cfg.docTitle;
  $all("[data-region]").forEach(function (el) { el.hidden = el.dataset.region !== currentRegion; });
  $("#region-summary").textContent =
    cfg.name + " " + inRegion.length + " 家，ZZ 亲自探过 " + inRegion.filter(function (r) { return r.visited; }).length + " 家。";

  var gone = restaurants.filter(function (r) { return regionOf(r) === currentRegion && isGone(r); });
  $("#closed-section").hidden = !gone.length;
  $("#closed-list").innerHTML = gone.map(function (r) {
    var note = r.closed && r.notes && r.notes[0] ? r.notes[0].text : "已歇业";
    return "<li><b>" + escapeHTML(r.name + (r.nameEn ? " " + r.nameEn : "")) + "</b><span>" + escapeHTML(note) + "</span></li>";
  }).join("");

  var dates = inRegion.map(function (r) { return (r.dudu && r.dudu.checkedOn && r.dudu.checkedOn.hours) || ""; }).sort();
  var newest = dates[dates.length - 1];
  $("#updated-at").textContent = newest ? " · 营业时间最近核实于 " + newest : "";
}

// The street at the top is lit after dark in Seattle
function renderSky() {
  document.body.dataset.sky = clock.minutes >= 7 * 60 && clock.minutes < 17 * 60 ? "day" : "night";
}

// Everything that depends on the filters
function render() {
  renderSky();
  renderControls();
  renderResults();
  renderMarkers();
}

// === Map ===
var foodMap = null; // stays null if Leaflet could not load: the list still works
var markerLayer = null;
var markers = {};
var peekId = null;

function initFoodMap() {
  if (typeof L === "undefined") {
    $("#map").className = "map-off";
    $("#map").textContent = "地图没加载出来，检查一下网络再刷新。列表可以照常用。";
    return;
  }
  var cfg = regionConfig[currentRegion];
  foodMap = L.map("map").setView(cfg.center, cfg.zoom);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    maxZoom: 19,
  }).addTo(foodMap);
  markerLayer = L.layerGroup().addTo(foodMap);
  foodMap.on("click", function () { setPeek(null); });
}

function renderMarkers() {
  if (!foodMap) return;
  markerLayer.clearLayers();
  markers = {};
  var list = results();
  list.forEach(function (r) {
    var open = isOpenState(statusOf(r).state);
    var icon = L.divIcon({
      className: "",
      html: '<div class="pin' + (open ? "" : " dim") + '" style="--bg: ' + ART[artKey(r)].bg + '">' + artSVG(artKey(r)) + "</div>",
      iconSize: [36, 36],
      iconAnchor: [18, 18],
    });
    markers[r.id] = L.marker([r.lat, r.lng], { icon: icon, title: r.name, alt: r.name, zIndexOffset: open ? 100 : 0 })
      .on("click", function () { onMarker(r.id); })
      .addTo(markerLayer);
  });
  if (peekId && !markers[peekId]) setPeek(null);
  highlight(openId || peekId);
}
function fitMap(all) {
  if (!foodMap) return;
  var cfg = regionConfig[currentRegion];
  var list = results();
  var near = list.filter(function (r) { return foodMap.distance(cfg.center, [r.lat, r.lng]) <= cfg.core; });
  var shown = all || !near.length ? list : near;
  foodMap.invalidateSize();
  if (shown.length) {
    foodMap.fitBounds(shown.map(function (r) { return [r.lat, r.lng]; }), { padding: [36, 36], maxZoom: 17, animate: false });
  } else {
    foodMap.setView(cfg.center, cfg.zoom, { animate: false });
  }
  var hidden = list.length - shown.length;
  $("#map-more").hidden = !hidden;
  $("#map-more").textContent = "还有 " + hidden + " 家在更远的地方，看全部";
}
function highlight(id) {
  Object.keys(markers).forEach(function (key) {
    var el = markers[key].getElement();
    if (el) el.firstChild.classList.toggle("active", key === id);
    markers[key].setZIndexOffset(key === id ? 1000 : 0);
  });
}
function isWide() { return window.matchMedia("(min-width: 900px)").matches; }

function onMarker(id) {
  if (isWide()) openItem(id, { scroll: true });
  else setPeek(id);
}
// Phone: the chosen marker's card sits at the bottom of the map
function setPeek(id) {
  peekId = id;
  var box = $("#map-peek");
  box.hidden = !id;
  box.innerHTML = id
    ? '<article class="item" data-id="' + escapeHTML(id) + '" style="--bg: ' + ART[artKey(byId(id))].bg + '"><button type="button" class="item-head">' + headHTML(byId(id)) + "</button></article>"
    : "";
  highlight(id || openId);
}
function setView(view) {
  document.body.dataset.view = view;
  $("#view-toggle").textContent = view === "map" ? "看列表" : "看地图";
  if (view === "map") {
    scrollToToolbar();
    fitMap();
  }
}
function scrollToToolbar() {
  var top = $(".layout").getBoundingClientRect().top + window.scrollY;
  window.scrollTo(0, top);
}

// === Opening one restaurant ===
function itemEl(id) {
  return $all("#results .item").filter(function (el) { return el.dataset.id === id; })[0];
}
function replaceItem(id) {
  var el = itemEl(id);
  if (el) el.outerHTML = itemHTML(byId(id));
}
function openItem(id, opts) {
  var before = openId;
  openId = id;
  if (before && before !== id) replaceItem(before);
  if (id) replaceItem(id);
  highlight(id);
  if (!id) return;
  var r = byId(id);
  if (foodMap && isWide() && markers[id] && !foodMap.getBounds().pad(-0.05).contains([r.lat, r.lng])) {
    foodMap.setView([r.lat, r.lng], Math.max(foodMap.getZoom(), 15));
  }
  var el = itemEl(id);
  if (el && opts && opts.scroll) {
    el.scrollIntoView({ block: "start" });
    el.querySelector(".item-head").focus({ preventScroll: true });
  }
}
// Show a restaurant wherever it is, even if the current filters hide it
function reveal(id) {
  var r = byId(id);
  if (isGone(r)) return toast(r.name + " 已经关门了");
  if (!matches(r)) {
    clearFilters();
    render();
    fitMap();
  }
  setView("list");
  openItem(id, { scroll: true });
}

function share(r) {
  var url = location.origin + location.pathname + "#r/" + encodeURIComponent(r.id);
  var data = { title: r.name, text: r.name + (r.nameEn ? " " + r.nameEn : "") + "，" + r.address, url: url };
  if (navigator.share && !isWide()) {
    navigator.share(data).catch(function () { /* closed the share sheet */ });
    return;
  }
  var copied = navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject();
  copied.then(function () { toast("链接已复制"); }, function () { window.prompt("复制这个链接：", url); });
}

// === 帮我选一家 ===
var picked = []; // already offered, so 换一家 never repeats until all have had a turn
var pickId = null;
var pickTimer = null;

function pickPool() {
  var list = results().filter(function (r) { return !r.noPick && r.live.status !== "temporarily_closed"; });
  var meals = list.filter(function (r) { return r.category !== "dessert"; });
  if (meals.length && filters.category !== "dessert") list = meals; // "what to eat" is not a milk tea
  var open = list.filter(function (r) { return isOpenState(statusOf(r).state); });
  return { list: open.length ? open : list, open: open.length > 0 };
}
function pick() {
  var pool = pickPool();
  if (!pool.list.length) return toast("没有符合条件的店，先少选几个条件");
  var fresh = pool.list.filter(function (r) { return picked.indexOf(r.id) < 0; });
  if (!fresh.length) {
    picked = pool.list.length > 1 ? [pickId] : [];
    fresh = pool.list.filter(function (r) { return picked.indexOf(r.id) < 0; });
  }
  var r = fresh[Math.floor(Math.random() * fresh.length)];
  picked.push(r.id);
  pickId = r.id;

  $("#pick-lead").textContent = pool.open
    ? "从" + (filtersOn() ? "符合条件、" : "") + "正在营业的 " + pool.list.length + " 家里选"
    : "没查到现在开着的，从 " + pool.list.length + " 家里先选一家";
  $("#pick-body").innerHTML =
    '<p class="item-line">' + statusHTML(r) + "</p>" +
    '<p class="item-line">' + escapeHTML(r.tags.join(" / ")) + " · " + escapeHTML(r.price.replace(/^\$+ · /, "")) + "</p>" + dishHTML(r);
  $("#pick-art").innerHTML = artSVG(artKey(r)) + (r.visited ? '<span class="stamp">ZZ<br>探过</span>' : "");
  $("#pick-art").style.setProperty("--bg", ART[artKey(r)].bg);
  $('[data-pick="again"]').hidden = pool.list.length < 2;

  var dialog = $("#pick-dialog");
  if (!dialog.open) dialog.showModal();
  roll(r, pool.list);
}
// Names flick past for half a second before it settles
function roll(r, list) {
  clearInterval(pickTimer);
  var name = $("#pick-name");
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || list.length < 3;
  function settle() {
    clearInterval(pickTimer);
    name.textContent = r.name;
    $("#pick-dialog").classList.remove("rolling");
  }
  if (still) return settle();
  var left = 7;
  $("#pick-dialog").classList.add("rolling");
  pickTimer = setInterval(function () {
    if (!left--) return settle();
    name.textContent = list[Math.floor(Math.random() * list.length)].name;
  }, 70);
}

// === Region and links: #ave, #bellevue, #r/<restaurant id> ===
function readHash() {
  var h = (location.hash || "").replace(/^#/, "");
  if (h.indexOf("r/") === 0) {
    try {
      var r = byId(decodeURIComponent(h.slice(2)));
      if (r) return { region: regionOf(r), id: r.id };
    } catch (e) { /* a broken link opens the default page */ }
  }
  return { region: regionConfig[h.toLowerCase()] ? h.toLowerCase() : "ave" };
}
function applyHash() {
  var target = readHash();
  if (target.region !== currentRegion || !applyHash.done) {
    if (applyHash.done) window.scrollTo(0, 0);
    applyHash.done = true;
    currentRegion = target.region;
    openId = null;
    picked = [];
    setPeek(null);
    clearFilters();
    renderRegion();
    render();
    fitMap();
  }
  if (target.id) reveal(target.id);
}

// === Events ===
function setFilter(change) {
  change();
  if (openId && !matches(byId(openId))) openId = null;
  render();
  fitMap();
  // A shorter list must not leave the reader at the footer
  var top = $(".layout").getBoundingClientRect().top + window.scrollY;
  if (window.scrollY > top) window.scrollTo(0, top);
}

function initEvents() {
  // The sticky bar wraps to different heights; opened cards must land below it
  function measure() {
    document.documentElement.style.setProperty("--toolbar-h", $("#toolbar").offsetHeight + "px");
  }
  measure();
  if (window.ResizeObserver) new ResizeObserver(measure).observe($("#toolbar"));

  $(".regions").addEventListener("click", function (e) {
    var b = e.target.closest("[data-region-switch]");
    if (b) location.hash = b.dataset.regionSwitch; // the hash is the source of truth
  });
  window.addEventListener("hashchange", applyHash);

  $("#scenes").addEventListener("click", function (e) {
    var b = e.target.closest("[data-scene]");
    if (!b) return;
    var id = b.dataset.scene;
    setFilter(function () {
      filters.scene = filters.scene === id ? null : id;
      if (filters.scene === "unvisited") filters.visited = false; // the two exclude each other
    });
    var again = $('[data-scene="' + id + '"]');
    if (again) again.focus(); // the chips were redrawn
  });
  $("#category").addEventListener("change", function (e) {
    setFilter(function () { filters.category = e.target.value; });
  });
  $("#search").addEventListener("input", function (e) {
    setFilter(function () { filters.query = e.target.value.trim(); });
  });
  $(".filters").addEventListener("click", function (e) {
    var b = e.target.closest(".chip");
    if (!b) return;
    setFilter(function () {
      if (b.id === "scene-chip") {
        filters.scene = null;
      } else if (b.dataset.price) {
        var cap = Number(b.dataset.price);
        filters.price = filters.price === cap ? 0 : cap;
      } else {
        filters[b.dataset.toggle] = !filters[b.dataset.toggle];
        if (filters.visited && filters.scene === "unvisited") filters.scene = null;
      }
    });
  });
  $("#clear-filters").addEventListener("click", function () { setFilter(clearFilters); });

  $("#results").addEventListener("click", function (e) {
    if (e.target.closest('[data-act="clear"]')) return setFilter(clearFilters);
    var item = e.target.closest(".item");
    if (!item) return;
    var id = item.dataset.id;
    if (e.target.closest(".item-head")) {
      openItem(openId === id ? null : id);
      if (itemEl(id)) itemEl(id).querySelector(".item-head").focus({ preventScroll: true });
    } else if (e.target.closest(".fav")) {
      toggleFav(id);
      if (filters.fav) setFilter(function () {});
      else replaceItem(id);
      if (itemEl(id)) itemEl(id).querySelector(".fav").focus({ preventScroll: true });
    } else if (e.target.closest('[data-act="share"]')) {
      share(byId(id));
    } else if (e.target.closest('[data-act="map"]')) {
      showOnMap(id);
    }
  });
  // Pointing at a card shows where it is
  $("#results").addEventListener("mouseover", function (e) {
    var item = e.target.closest(".item");
    if (item) highlight(item.dataset.id);
  });
  $("#results").addEventListener("mouseleave", function () { highlight(openId); });

  $("#map-peek").addEventListener("click", function () { if (peekId) reveal(peekId); });
  $("#map-more").addEventListener("click", function () { fitMap(true); });
  $("#view-toggle").addEventListener("click", function () {
    setView(document.body.dataset.view === "map" ? "list" : "map");
    if (document.body.dataset.view === "list") scrollToToolbar();
  });

  $("#pick-btn").addEventListener("click", function () { picked = []; pick(); });
  $("#pick-dialog").addEventListener("click", function (e) {
    var act = e.target.dataset.pick;
    if (e.target === this || act === "close") this.close();
    else if (act === "again") pick();
    else if (act === "go") {
      this.close();
      reveal(pickId);
    }
  });
  $("#pick-dialog").addEventListener("close", function () { clearInterval(pickTimer); });
}
function showOnMap(id) {
  var r = byId(id);
  if (!isWide()) {
    setView("map");
    setPeek(id);
  }
  if (foodMap) foodMap.setView([r.lat, r.lng], 17, { animate: false });
}

// Opening states change while the page stays open
function tick() {
  var next = seattleClock();
  if (next.iso === clock.iso && next.minutes === clock.minutes) return;
  clock = next;
  if ($("#results").contains(document.activeElement)) return; // do not redraw under the reader's fingers
  render();
}

// === Bootstrap ===
document.addEventListener("DOMContentLoaded", function () {
  clock = seattleClock();
  applyDuduOverlay();
  deriveFields();
  initFoodMap();
  initEvents();
  applyHash();
  setInterval(tick, 20000);
});
