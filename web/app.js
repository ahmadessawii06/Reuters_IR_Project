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
function start() {
  clearSuggestions();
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
  const id = start();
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
    add(r, "h2", "Ranked articles");
    if (!j.hits.length) add(r, "p", "No matching articles.");
    j.hits.forEach((h, i) => {
      const d = add(r, "article", undefined, "hit");
      add(
        d,
        "div",
        `${i + 1} · ID ${h.id} · ${h.date} · score ${(h.score || 0).toFixed(4)}`,
        "meta",
      );
      add(d, "h3", h.title || "(Untitled article)");
      add(d, "p", h.content?.slice(0, 420) || "Title-only article");
      if (h.content?.length > 420) {
        const det = add(d, "details");
        add(det, "summary", "Full text");
        add(det, "p", h.content);
      }
      add(
        d,
        "div",
        `Location: ${h.geopoint_source} ${h.geopoint ? `(${h.geopoint.lat.toFixed(2)}, ${h.geopoint.lon.toFixed(2)})` : ""}`,
        "meta",
      );
      for (const t of (h.temporal_expressions || []).slice(0, 5))
        add(d, "span", `${t.text} → ${t.value}`, "tag");
      for (const g of (h.georeferences || []).slice(0, 5))
        add(d, "span", g.name, "tag");
    });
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
  const id = start();
  try {
    const j = await api("/analytics/places");
    if (!finish(id, "Top 10 · distinct article counts")) return;
    const p = $("results");
    add(p, "h2", "Geographic mentions");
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
            color: "#087c81",
            fillOpacity: 0.65,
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
async function timeline() {
  const id = start();
  try {
    const j = await api("/analytics/timeline?" + qs());
    if (!finish(id, j.filter_policy)) return;
    const p = $("results");
    add(p, "h2", "Articles per day");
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
      draw("line", { x1: 55, x2: 880, y1: y, y2: y, stroke: "#dce6e7" });
      draw("text", {
        x: 50,
        y: y + 4,
        "text-anchor": "end",
        "font-size": 12,
        fill: "#52707b",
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
      stroke: "#087c81",
      "stroke-width": 2,
    });
    [0, Math.floor(j.days.length / 2), j.days.length - 1].forEach((i, k) => {
      if (j.days[i])
        draw("text", {
          x: 55 + (i * 825) / Math.max(1, j.days.length - 1),
          y: 282,
          "text-anchor": ["start", "middle", "end"][k],
          "font-size": 12,
          fill: "#52707b",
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
  search();
});
$("timeline").onclick = timeline;
$("places").onclick = places;
ex.forEach((v, i) => {
  const b = add($("examples"), "button", `Q${i + 1}`, "secondary example");
  b.type = "button";
  b.onclick = () => {
    ["text", "temporal", "place"].forEach((k, n) => ($(k).value = v[n]));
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
        `${j.documents.toLocaleString()} indexed articles`),
  )
  .catch(
    (e) =>
      ($("health").textContent = "Index not available: run the indexer first."),
  );
