const $ = (id) => document.getElementById(id),
  ex = [
    ["cocoa harvest", "February 1987", "Brazil"],
    ["oil prices OPEC", "last week of March 1987", "Persian Gulf"],
    ["interest rates", "", "Tokyo"],
    ["grain exports", "April 1987", ""],
    ["", "15 June 1987", "London"],
  ];
let current = 0,
  suggestionVersion = 0,
  timer,
  map;
function node(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
function add(parent, tag, text, cls) {
  const e = node(tag, text, cls);
  parent.append(e);
  return e;
}
function qs() {
  return new URLSearchParams(
    Object.fromEntries(
      ["text", "temporal", "place", "variant"].map((k) => [k, $(k).value]),
    ),
  );
}
async function api(path) {
  const r = await fetch(path);
  const j = await r.json();
  if (!r.ok) throw new Error(j.detail || r.statusText);
  return j;
}
function clearSuggestions() {
  clearTimeout(timer);
  ++suggestionVersion;
  $("suggest").replaceChildren();
}
function start(view) {
  clearSuggestions();
  for (const b of document.querySelectorAll(".controls button")) {
    const on = b.id === view;
    b.classList.toggle("active", on);
    if (b.classList.contains("ghost") || b.classList.contains("go"))
      b.setAttribute("aria-pressed", String(on));
  }
  const id = ++current;
  $("status").className = "status";
  $("status").textContent = "Loading…";
  if (map) {
    map.remove();
    map = null;
  }
  $("results").replaceChildren();
  $("results").hidden = true;
  return id;
}
function finish(id, message) {
  if (id !== current) return false;
  $("status").textContent = message;
  $("results").hidden = false;
  return true;
}
function fail(id, e) {
  if (id === current) {
    $("status").textContent = e.message;
    $("status").className = "status error";
  }
}
async function search() {
  const id = start("search");
  try {
    const j = await api("/search?" + qs());
    if (
      !finish(
        id,
        `${j.hits.length} results · ${j.took_ms} ms · variant ${j.variant}\nResolved: ${j.query.time_range?.join(" to ") || "Any date"} | ${j.query.place?.name || "Any place"}`,
      )
    )
      return;
    const r = $("results");
    add(r, "h2", "Ranked dispatches");
    if (!j.hits.length) add(r, "p", "No matching articles.");
    j.hits.forEach((h, i) => {
      const d = add(r, "article", undefined, "hit");
      const bd = add(d, "div", undefined, "badge"),
        dt = new Date((h.date || "").slice(0, 10) + "T00:00:00Z");
      add(bd, "span", isNaN(dt) ? "–" : String(dt.getUTCDate()), "d");
      add(
        bd,
        "span",
        isNaN(dt)
          ? ""
          : dt.toLocaleString("en", { month: "short", timeZone: "UTC" }),
        "m",
      );
      add(bd, "span", "#" + (i + 1), "r");
      const mt = add(d, "div", undefined, "meta");
      add(mt, "span", `ID ${h.id} · ${(h.date || "").slice(0, 10)}`);
      const sc = add(mt, "span", undefined, "bar-score"),
        bar = add(sc, "i");
      add(bar, "b").style.width =
        Math.max(2, Math.min(100, (h.score || 0) * 100)) + "%";
      add(sc, "span", (h.score || 0).toFixed(3));
      add(d, "h3", h.title || "(Untitled article)");
      add(d, "p", h.content?.slice(0, 420) || "Title-only article");
      if (h.content?.length > 420) {
        const det = add(d, "details");
        add(det, "summary", "Full text");
        add(det, "p", h.content);
      }
      if (h.geopoint)
        add(
          mt,
          "span",
          `${h.geopoint_source} · ${h.geopoint.lat.toFixed(1)}, ${h.geopoint.lon.toFixed(1)}`,
        );
      const tg = add(d, "div", undefined, "tags");
      for (const t of (h.temporal_expressions || []).slice(0, 5))
        add(tg, "span", `${t.text} → ${t.value}`, "tag time");
      for (const g of [
        ...new Map((h.georeferences || []).map((x) => [x.name, x])).values(),
      ].slice(0, 5))
        add(tg, "span", g.name, "tag geo");
    });
    if (j.hits.length) add(r, "div", "- 30 -", "endmark");
  } catch (e) {
    fail(id, e);
  }
}
function table(p, title, rows) {
  add(p, "h3", title);
  const t = add(p, "table"),
    tr = add(t, "tr");
  add(tr, "th", "Place");
  add(tr, "th", "Documents");
  rows.forEach((b) => {
    const tr = add(t, "tr");
    add(tr, "td", b.name);
    add(tr, "td", b.documents);
  });
}
async function places() {
  const id = start("places");
  try {
    const j = await api("/analytics/places");
    if (!finish(id, "Top 10 · distinct article counts")) return;
    const p = $("results");
    add(p, "h2", "Where the wire looked");
    const m = add(p, "div");
    m.id = "map";
    if (window.L) {
      map = L.map(m).setView([20, 10], 2);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
      }).addTo(map);
      j.georeferences
        .filter((x) => x.location)
        .forEach((b) => {
          const label = node("span", `${b.name}: ${b.documents}`);
          L.circleMarker([b.location.lat, b.location.lon], {
            radius: Math.min(22, 5 + Math.log1p(b.documents)),
            color: "#131313",
            fillColor: "#e03a1e",
            weight: 1.5,
            fillOpacity: 0.8,
          })
            .addTo(map)
            .bindPopup(label);
        });
    } else {
      m.style.height = "auto";
      add(m, "p", "Map library unavailable. Coordinates:");
      j.georeferences.forEach((b) =>
        add(m, "p", `${b.name}: ${b.location?.lat}, ${b.location?.lon}`),
      );
    }
    const two = add(p, "div", undefined, "two");
    table(add(two, "div"), "Extracted georeferences", j.georeferences);
    table(add(two, "div"), "Reuters labels", j.reuters_labels);
  } catch (e) {
    fail(id, e);
  }
}
async function heatmap() {
  const id = start("heatmap");
  try {
    const j = await api("/analytics/heatmap?precision=2");
    if (!finish(id, "Articles per geohash cell, precision 2")) return;
    const p = $("results");
    add(p, "h2", "Where the articles are");
    const m = add(p, "div");
    m.id = "map";
    if (window.L) {
      map = L.map(m).setView([20, 10], 2);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
      }).addTo(map);
      const max = Math.max(1, ...j.cells.map((c) => c.documents));
      j.cells
        .filter((c) => c.location)
        .forEach((c) => {
          L.circleMarker([c.location.lat, c.location.lon], {
            radius: 6 + 22 * Math.sqrt(c.documents / max),
            stroke: false,
            fillColor: "#e03a1e",
            fillOpacity: 0.15 + 0.6 * Math.sqrt(c.documents / max),
          })
            .addTo(map)
            .bindPopup(`${c.cell}: ${c.documents} articles`);
        });
    } else {
      add(m, "p", "Map library unavailable.");
    }
  } catch (e) {
    fail(id, e);
  }
}
async function timeline() {
  const id = start("timeline");
  try {
    const j = await api("/analytics/timeline?" + qs());
    if (!finish(id, j.filter_policy)) return;
    const p = $("results");
    add(p, "h2", "Dispatches per day");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 900 300");
    svg.setAttribute("class", "chart");
    p.append(svg);
    const max = Math.max(1, ...j.days.map((d) => d.count));
    function draw(tag, a) {
      const e = document.createElementNS(svg.namespaceURI, tag);
      Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v));
      svg.append(e);
      return e;
    }
    for (let i = 0; i <= 4; i++) {
      const y = 260 - i * 55;
      draw("line", { x1: 55, x2: 880, y1: y, y2: y, stroke: "#c9c3b3" });
      draw("text", {
        x: 50,
        y: y + 4,
        "text-anchor": "end",
        "font-size": 12,
        fill: "#6a655a",
      }).textContent = Math.round((max * i) / 4);
    }
    const pts = j.days
      .map(
        (d, i) =>
          `${55 + (i * 825) / Math.max(1, j.days.length - 1)},${260 - (d.count / max) * 220}`,
      )
      .join(" ");
    draw("polyline", {
      points: pts,
      fill: "none",
      stroke: "#131313",
      "stroke-width": 2,
    });
    [0, Math.floor(j.days.length / 2), j.days.length - 1].forEach((i, k) => {
      if (j.days[i])
        draw("text", {
          x: 55 + (i * 825) / Math.max(1, j.days.length - 1),
          y: 282,
          "text-anchor": ["start", "middle", "end"][k],
          "font-size": 12,
          fill: "#6a655a",
        }).textContent = j.days[i].date;
    });
    add(
      p,
      "p",
      `${j.days.reduce((s, d) => s + d.count, 0)} articles in the selected series.`,
      "meta",
    );
  } catch (e) {
    fail(id, e);
  }
}
$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  $("suggest").replaceChildren();
  clearExamples();
  search();
});
$("timeline").onclick = timeline;
$("places").onclick = places;
$("heatmap").onclick = heatmap;
function clearExamples() {
  for (const e of document.querySelectorAll("button.example.active"))
    e.classList.remove("active");
}
ex.forEach((v, i) => {
  const b = add($("examples"), "button", `Q${i + 1}`, "secondary example");
  b.type = "button";
  b.title = v.filter(Boolean).join(" | ");
  b.onclick = () => {
    ["text", "temporal", "place"].forEach((k, n) => ($(k).value = v[n]));
    clearExamples();
    b.classList.add("active");
    search();
  };
});
$("text").addEventListener("input", () => {
  clearTimeout(timer);
  const v = ++suggestionVersion;
  const q = $("text").value;
  $("suggest").replaceChildren();
  if (q.trim().length < 3) return;
  timer = setTimeout(async () => {
    try {
      const j = await api("/autocomplete?q=" + encodeURIComponent(q));
      if (v !== suggestionVersion) return;
      j.forEach((h) => {
        const b = add($("suggest"), "button", h.title);
        b.type = "button";
        b.onclick = () => {
          $("text").value = h.title;
          clearSuggestions();
          search();
        };
      });
    } catch {}
  }, 250);
});
document.addEventListener("click", (e) => {
  if (!$("suggest").contains(e.target) && e.target !== $("text"))
    clearSuggestions();
});
api("/health")
  .then(
    (j) =>
      ($("health").textContent =
        `${j.documents.toLocaleString()} dispatches online`),
  )
  .catch(
    (e) =>
      ($("health").textContent = "Index not available: run the indexer first."),
  );

(function () {
  const el = $("typed");
  if (!el) return;
  const lines = ex.map((v) => v.filter(Boolean).join("  |  "));
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.textContent = lines[1];
    return;
  }
  let i = 1,
    k = 0,
    dir = 1;
  (function tick() {
    const t = lines[i];
    k += dir;
    el.textContent = t.slice(0, k);
    let wait = dir > 0 ? 55 : 22;
    if (k >= t.length) {
      dir = -1;
      wait = 1800;
    } else if (k <= 0) {
      dir = 1;
      i = (i + 1) % lines.length;
      wait = 400;
    }
    setTimeout(tick, wait);
  })();
})();
