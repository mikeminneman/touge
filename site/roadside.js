import { drawHorizon } from "./horizon-map.js";
const $ = id => document.getElementById(id);
const el = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
const link = (title, href) => Object.assign(el("a", title), {href});
const external = (title, href) => Object.assign(link(title, href), {target: "_blank", rel:"noopener"});
const inspect = r => "scenery.html?" + new URLSearchParams({category: r.category, id: r.id});
const distance = r => r.start_m == null ? "Unregistered" : r.start_m.toFixed(1) + "–" + r.end_m.toFixed(1);
const get = async file => {
  const response = await fetch("generated/" + file, {cache:"no-store"});
  if (!response.ok) throw Error("Missing " + file);
  return response;
};

function inventory(rows) {
  const table = document.querySelector("tbody");
  const update = () => {
    table.replaceChildren();
    for (const r of rows) {
      const placed = r.status === "placed";
      const provisional = r.inferred || r.offset_max_m > 0 || r.omitted_m > 0;
      if (($("open").checked && placed && !provisional) || ($("kind").value && r.category !== $("kind").value)) continue;
      const tr = table.insertRow();
      tr.classList.toggle("open", !placed || provisional);
      tr.insertCell().append(link(distance(r), inspect(r)));
      for (const value of [r.category === "guardrail" ? "Guardrail" : "Wall", r.side,
        r.height_m == null ? "—" : r.height_m.toFixed(2)+" m", r.confidence.toFixed(2)]) {
        tr.insertCell().textContent = value || "—";
      }
      const evidence = tr.insertCell();
      if (r.start_m != null) evidence.append(link("Cross-section", "width.html?s=" + (r.start_m + r.end_m)/2));
      else evidence.textContent = r.source;
      const reason = r.conflicts?.join(", ") || r.status;
      const choices = [r.inferred ? "Inferred" : "In package"];
      if (r.offset_max_m > 0) choices.push("offset up to " + Math.round(r.offset_max_m*100) + " cm");
      if (r.omitted_m > 0) choices.push(r.omitted_m.toFixed(1) + " m omitted");
      tr.insertCell().textContent = placed ? choices.join(" · ") : reason.replaceAll("_", " ");
    }
    $("count").textContent = table.rows.length + " of " + rows.length + " observations";
  };
  $("kind").onchange = $("open").onchange = update;
  update();
}

function horizon({sightlines: s, horizon: h}) {
  $("extent").textContent = "The new terrain spans " + (h.span_m/1000).toFixed(1)
    + " km around the road. It continues from the LiDAR boundary into coarser regional elevations. Lake Ashi follows its mapped shoreline at a nominal " + h.level_m + " m.";
  const best = s.views.reduce((a,b) => b.targets.length > a.targets.length ? b : a);
  const time = v => Math.round(v.station_m - s.timing_start);
  const pass = s.views.filter(v => v.targets.length);
  if (pass.length) {
    const angles = best.targets.map(t => t.right_deg);
    $("window").textContent = "Check from " + time(pass[0]) + " to " + time(pass.at(-1)) +
      " m after the timing start. At " + time(best) + " m, look " + Math.round(Math.min(...angles)) +
      "–" + Math.round(Math.max(...angles)) + "° right. Only " + best.targets.length + " of " + s.target_count +
      " sampled points on the lake clear the terrain there.";
  } else $("window").textContent = "No water targets clear the sampled terrain.";
  for (const view of s.views) {
    const bar = document.createElement("i");
    if (!view.targets.length) bar.className = "blocked";
    bar.style.height = (100*view.targets.length / Math.max(1,best.targets.length)) + "%";
    bar.title = time(view) + " m relative to start · " + view.targets.length + " clear";
    $("chart").append(bar);
  }
  $("limits").textContent = pass.length + " of " + s.views.length +
    " viewpoints at 1.2 m above the road have potential views. Trees, walls, haze and game draw distance may hide the water. Check the terrain join as well.";
}

async function init() {
  const [build, refs, source] = await Promise.all([get("roadside-review.json"), get("references.json"), get("scenery.geojson")]);
  const data = await build.json();
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", await source.arrayBuffer()));
  if (Array.from(digest, b => b.toString(16).padStart(2,"0")).join("") !== data.summary.scenery_sha256)
    throw Error("Scenery has changed since the private build");
  const m = data.summary.metres;
  $("totals").textContent = Math.round(m.retaining_wall) + " m of walls · " + Math.round(m.guardrail)
    + " m of cable rails · " + data.summary.posts + " posts · " + (data.summary.statuses.review_only || 0) + " held for review";
  for (const type of ["wall", "rail"]) {
    const file = type + ".png";
    const r = data.rows.find(row => row.id === data.samples[file]);
    if (!r) { $(type).hidden = true; continue; }
    $(type).src = "generated/" + file;
    $(type + "Text").append(link(distance(r) + " m · " + r.side + " side" + (r.inferred ? " · Inferred" : ""), inspect(r)), " · 1 m reference grid");
  }
  for (const p of (await refs.json()).photos) {
    const figure = document.createElement("figure");
    const img = Object.assign(document.createElement("img"), {
      src: "generated/references/" + encodeURIComponent(p.file), alt: p.title, loading:"lazy"
    });
    const original = external("", img.src);
    original.append(img);
    const credit = document.createElement("figcaption");
    credit.append(external(p.title, p.source), " · " + p.creator + " · ", external(p.license, p.terms));
    figure.append(original, credit, el("p", p.note));
    $("gallery").append(figure);
  }
  if(!data.satellite) $("satellite").append(el("p", "No satellite source was used in this package."));
  if(data.satellite) {
    const s = data.satellite, q = s.quality;
    $("material").hidden = false;
    $("sceneDate").textContent = s.scenes[0].time.slice(0,10);
    if (s.scenes.length === 1) $("sceneSummary").textContent =
      "A single satellite tile supplies the mountain colours. The image fades into the local terrain along the LiDAR boundary.";
    const overlap = q.common_pixels ? q.common_pixels.toLocaleString() + " shared pixels were compared. The median channel difference fell from " + q.before + " to " + q.after + " levels out of 255. " : "";
    $("satStats").textContent = overlap + "The cloud and quality masks left " + q.filled_cells + " cells to fill out of " + q.mask_cells.toLocaleString() + " in the wider crop.";
    $("credit").textContent = s.credit.split(" · ")[0];
    $("tiles").append(...s.scenes.map(item => external(item.id, "https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/" + item.id)));
    $("terrainPreview").src = "generated/terrain-material.png";
  }
  if (data.coverage) {
    const c = data.coverage;
    $("timed").textContent = "Cables cover " + c.percent + "% of the timed right verge in the new package. The longest opening is " + c.longest.toFixed(1) + " m. Hatched sections in the drive comparison are inferred from sparse returns. Some rail positions were shifted outward for clearance.";
  }
  inventory(data.rows.sort((a,b) => a.start_m - b.start_m));
  horizon(data);
  $("message").hidden = true;
  document.querySelector("main").hidden = false;
  let map;
  function navigate() {
    const tab = [...document.querySelectorAll("section")].find(x => "#" + x.id === location.hash) || $("structures");
    for (const s of document.querySelectorAll("section")) s.hidden = s !== tab;
    for (const a of document.querySelectorAll("nav a")) {
      if (a.hash === "#" + tab.id) a.setAttribute("aria-current","page");
      else a.removeAttribute("aria-current");
    }
    if (tab.id === "horizon") map ??= drawHorizon($("map"), data.geo);
    window.scrollTo(0,0);
  }
  addEventListener("hashchange", navigate);
  navigate();
}
init().catch(error => {
  $("message").hidden = false;
  $("message").textContent = error.message + ". Refresh this page with integrations/local_demo.py after the private build.";
});
