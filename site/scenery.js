import { localMap, bounds, projectFeature, scaleStep } from "./geography.js";

const $ = id => document.getElementById(id);
const canvas = document.querySelector("canvas");
const ctx = canvas.getContext("2d");
const routeColor = "#ff8665";
const colors = {
  guardrail: "#7bdaff", retaining_wall: "#ffd38b",
  tree: "#9ce0a5", forest_edge: "#59c7a7", vegetation_zone: "#68b2bb",
  woodland: "#77a977", building: "#ffd37f", parking: "#d4b2f9", waterway: "#79beff",
  road_marking: "#fff5b2", traffic_sign: "#ff9d97", toll_booth: "#fc9aa2",
};
const color = item => item.placement && item.placement !== "placed" ? "#ff9979" :
  colors[item.p.category] || "#ffafc7";
const treeState = item => item.placement === "placed" ? "placed" : item.placement ? "skipped" : "";
const display = name => name.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
const coordinates = ([lon, lat]) => `${lat.toFixed(6)}° N  ${lon.toFixed(6)}° E`;
const clamp = n => Math.min(20, Math.max(.024, n));
const view = { x: 0, y: 0, zoom: 1, w: 0, h: 0 };
let all, shown, pilot, selected, route, map, frame;
let drafts = new Map();
const storageKey = "touge:hakone:scenery-notes:v1";

function world(x, y) {
  return [(x - view.w/2) / view.zoom + view.x, (y - view.h/2) / view.zoom + view.y];
}

function fit(items) {
  if (!items.length) return;
  const [[left, top], [right, bottom]] = bounds(items.flatMap(i => i.box));
  view.x = (left + right) / 2;
  view.y = (top + bottom) / 2;
  view.zoom = clamp(Math.min((view.w - 80) / Math.max(24, right - left),
    (view.h - 128) / Math.max(24, bottom - top)));
  drawSoon();
}

function zoom(factor, x = view.w/2, y = view.h/2) {
  const [beforeX, beforeY] = world(x, y);
  view.zoom = clamp(view.zoom * factor);
  const [afterX, afterY] = world(x, y);
  view.x += beforeX - afterX;
  view.y += beforeY - afterY;
  drawSoon();
}

function prepare(f) {
  const item = projectFeature(f, map.toMap);
  function path(parts, close) {
    const result = new Path2D();
    for (const part of parts) {
      result.moveTo(...part[0]);
      for (let i = 1; i < part.length; i++) result.lineTo(...part[i]);
      if (close) result.closePath();
    }
    return result;
  }
  item.area = path(item.polygons.flat(), true);
  item.line = path(item.lines, false);
  return item;
}

function drawSoon() {
  if (!frame) frame = requestAnimationFrame(draw);
}

function grid() {
  const [x, y] = world(0, 0);
  const [right, bottom] = world(view.w, view.h);
  const step = scaleStep(105 / view.zoom);
  ctx.beginPath();
  for (let gx = Math.ceil(x/step)*step; gx < right; gx += step) {
    ctx.moveTo(gx, y); ctx.lineTo(gx, bottom);
  }
  for (let gy = Math.ceil(y/step)*step; gy < bottom; gy += step) {
    ctx.moveTo(x, gy); ctx.lineTo(right, gy);
  }
  ctx.lineWidth = 1 / view.zoom;
  ctx.strokeStyle = "#25363a";
  ctx.stroke();
  $("scale").style.width = `${step * view.zoom}px`;
  $("scale").textContent = step >= 1000 ? `${step / 1000} km` : `${step} m`;
}

function circle(point, radius, fill, stroke, width = 1) {
  ctx.beginPath();
  ctx.arc(...point, radius / view.zoom, 0, 2*Math.PI);
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width / view.zoom;
  ctx.stroke();
}

function draw() {
  frame = null;
  const { x, y, zoom, w, h } = view;
  const dpr = canvas.width / w;
  ctx.resetTransform();
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save();
  ctx.scale(dpr, dpr);
  ctx.translate(w / 2, h / 2);
  ctx.scale(zoom, zoom);
  ctx.translate(-x, -y);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  grid();
  const visible = shown.filter(({box: [[l,t],[r,b]]}) =>
    l < x + (w/2+15)/zoom && r > x - (w/2+15)/zoom &&
    t < y + (h/2+15)/zoom && b > y - (h/2+15)/zoom);
  for (const f of visible) {
    if (!f.polygons.length) continue;
    ctx.fillStyle = color(f) + (f === selected ? "55" : "24");
    ctx.fill(f.area, "evenodd");
    ctx.strokeStyle = color(f) + "88";
    ctx.lineWidth = 1 / zoom;
    ctx.stroke(f.area);
  }
  ctx.strokeStyle = "#071316";
  ctx.lineWidth = 5 / zoom;
  ctx.stroke(route.line);
  ctx.strokeStyle = routeColor;
  ctx.lineWidth = 2 / zoom;
  ctx.stroke(route.line);
  for (const f of visible) {
    if (!f.lines.length) continue;
    ctx.strokeStyle = color(f);
    ctx.lineWidth = (f.p.category === "road_marking" ? 2.5 : 1.5) / zoom;
    ctx.stroke(f.line);
  }
  for (const f of visible) {
    for (const point of f.points) {
      const crown = f.p.width_m * zoom / 2;
      if (f.p.category === "tree" && crown > 4) {
        circle(point, crown, color(f) + "33", color(f) + "88");
      }
      circle(point, f.p.category === "tree" ? 3.1 : 4.1, color(f), "#142529");
    }
  }
  if (selected) {
    ctx.strokeStyle = "white";
    ctx.lineWidth = 2.7 / zoom;
    ctx.stroke(selected.line);
    ctx.stroke(selected.area);
    circle(selected.anchor, 9, null, "#071316", 5);
    circle(selected.anchor, 9, null, "white", 2.5);
    circle(selected.anchor, 4, color(selected), "#071316");
  }
  ctx.restore();
  $("position").textContent = coordinates(map.toGeo([x,y]));
}

// The context is in identity coordinates between frames. Use projected metres
// for path tests and convert a small screen-space selection tolerance to metres.
function hit(x, y) {
  const [mx, my] = world(x, y);
  let nearest, best = 10 / view.zoom, line, area;
  ctx.lineWidth = 10 / view.zoom;
  for (const f of shown) {
    const distance = Math.hypot(f.anchor[0] - mx, f.anchor[1] - my);
    if (distance < best) { best = distance; nearest = f; }
    if (f.lines.length && ctx.isPointInStroke(f.line, mx, my)) line = f;
    if (f.polygons.length && ctx.isPointInPath(f.area, mx, my, "evenodd")) area = f;
  }
  return nearest || line || area;
}

function field(list, key, value, unit = "") {
  if (value == null || value === "") return;
  const name = document.createElement("dt");
  name.textContent = key;
  const content = document.createElement("dd");
  content.textContent = `${value}${unit}`;
  list.append(name, content);
}

function inspect(item, center = false) {
  selected = item;
  drawSoon();
  const panel = $("details");
  panel.replaceChildren();
  const index = shown.indexOf(item);
  $("jump").selectedIndex = index;
  $("order").textContent = `${index + 1} / ${shown.length}`;
  $("edit").hidden = !item;
  $("draft-status").textContent = "";
  if (!item) {
    panel.textContent = "No matching candidates. Try a different filter.";
    return;
  }
  const { p, anchor, id } = item;
  if (center) {
    view.x = anchor[0];
    view.y = anchor[1];
    view.zoom = Math.max(view.zoom, 1);
    document.querySelector("aside").scrollTop = 0;
  }
  const title = document.createElement("h2");
  const swatch = document.createElement("span");
  swatch.className = "swatch";
  swatch.style.background = color(item);
  title.append(swatch, display(p.category));
  const identity = document.createElement("p");
  identity.className = "id";
  identity.textContent = id;
  const list = document.createElement("dl");
  if (item.placement) {
    field(list, "Offline build", item.placement === "placed" ? "Placed · visual only" :
      "Excluded · " + display(item.placement).toLowerCase());
  }
  field(list, "Source", p.source);
  field(list, "Confidence", p.confidence);
  field(list, "Method", p.method && display(p.method));
  field(list, "Role", p.role && display(p.role));
  field(list, "WGS84", coordinates(map.toGeo(anchor)));
  field(list, "Asset", p.asset || "Unassigned");
  field(list, "Ground", p.ground_z_m, " m");
  field(list, "Height", p.height_m, " m");
  field(list, "Width", p.width_m, " m");
  field(list, "Depth", p.depth_m, " m");
  field(list, "Heading", p.heading_deg, "°");
  field(list, "Vegetation", p.vegetation);
  field(list, "Survey year", p.source_year || p.zone_year);
  field(list, "Mapping", p.clipped ? "Clipped to corridor" : "");
  field(list, "Override", p.override ? "Applied" : "");
  field(list, "Note", p.note);
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = "Evidence and attribution";
  details.append(summary, p.attribution || p.source);
  if (p.source_url?.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = p.source_url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Open source ↗";
    details.append(document.createElement("br"), link);
  }
  const extra = document.createElement("dl");
  for (const [key,value] of Object.entries(p)) {
    if (["id","category","width_m","depth_m","height_m","ground_z_m","heading_deg","vegetation",
      "source","attribution","source_url","method","confidence","footprint","asset","clipped",
      "note","override","stations_m","heights_m","echo_stations_m","outward","margin_m","source_year","zone_year","role"].includes(key)) continue;
    field(extra, display(key), typeof value === "object" ? JSON.stringify(value) : value);
  }
  if (extra.childElementCount) details.append(extra);
  panel.append(title, identity, list, details);
  loadDraft();
}

function loadDraft() {
  const patch = drafts.get(selected?.id) || {};
  $("note").value = patch.note || "";
  $("asset").value = patch.asset || "";
  $("skip").checked = !!patch.skip;
  $("clear").disabled = !drafts.has(selected?.id);
  $("draft-count").textContent = drafts.size;
  $("export").disabled = !drafts.size;
}

function writeDraft(patch) {
  if (!selected) return;
  if (Object.keys(patch).length) drafts.set(selected.id, patch);
  else drafts.delete(selected.id);
  loadDraft();
  try {
    localStorage.setItem(storageKey, JSON.stringify(Object.fromEntries(drafts)));
    $("draft-status").textContent = drafts.has(selected.id) ? "Saved locally." : "Draft removed.";
  } catch {
    $("draft-status").textContent = "Storage unavailable. Download the patch before leaving.";
  }
}

$("edit").onsubmit = event => {
  event.preventDefault();
  const patch = {};
  if ($("skip").checked) patch.skip = true;
  for (const key of ["note", "asset"]) {
    const value = $(key).value.trim();
    if (value) patch[key] = value;
  }
  writeDraft(patch);
};
$("clear").onclick = () => writeDraft({});
$("export").onclick = () => {
  const json = JSON.stringify(Object.fromEntries(drafts), null, 2);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([json + "\n"], { type: "application/json" }));
  link.download = "hakone-review-patch.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

function filter(initial = false) {
  const matches = (f, key) => !$(key).value || f.p[key] === $(key).value;
  shown = all.filter(f => matches(f, "source") && matches(f, "category") &&
    (!$("trees").value || treeState(f) === $("trees").value) &&
    Number(f.p.confidence) >= +$("threshold").value);
  for (const id of ["fit","prev","next","jump"]) $(id).disabled = !shown.length;
  $("count").textContent = `${shown.length} of ${all.length} candidates`;
  $("jump").replaceChildren(...shown.map(f => new Option(`${display(f.p.category)} · ${f.id}`, f.id)));
  const legend = $("legend");
  legend.replaceChildren();
  const line = document.createElement("span");
  line.append(document.createElement("i"), "OSM route");
  legend.append(line);
  const present = new Map(shown.map(f => [
    f.placement ? (treeState(f) === "placed" ? "placed_tree" : "excluded_tree") : f.p.category, color(f)
  ]));
  for (const [name, swatch] of present) {
    if (present.size > 5 && !["tree","placed_tree","excluded_tree","vegetation_zone","forest_edge","building","road_marking"].includes(name)) continue;
    const span = document.createElement("span");
    const dot = document.createElement("b");
    dot.style.background = swatch;
    span.append(dot, display(name));
    legend.append(span);
  }
  const extent = initial && pilot.length ? pilot : shown;
  fit(extent.length ? extent : [route]);
  inspect(extent.find(f => f.p.category === "tree") || extent[0]);
}

function events() {
  $("pilot").disabled = !pilot.length;
  $("pilot").onclick = () => fit(pilot);
  $("route").onclick = () => fit([route]);
  $("fit").onclick = () => fit(shown);
  $("in").onclick = () => zoom(1.7);
  $("out").onclick = () => zoom(1/1.7);
  $("jump").onchange = () => inspect(shown[$("jump").selectedIndex], true);
  const step = d => inspect(shown[(shown.indexOf(selected) + d + shown.length) % shown.length], true);
  $("next").onclick = () => step(1);
  $("prev").onclick = () => step(-1);
  for (const key of ["category","source","threshold","trees"]) $(key).onchange = () => filter();
  canvas.onkeydown = event => {
    const amount = 65 / view.zoom;
    switch (event.key) {
      case "+": case "=": zoom(1.7); break;
      case "-": zoom(1/1.7); break;
      case "ArrowLeft": view.x -= amount; break;
      case "ArrowRight": view.x += amount; break;
      case "ArrowUp": view.y -= amount; break;
      case "ArrowDown": view.y += amount; break;
      default: return;
    }
    event.preventDefault();
    drawSoon();
  };
  canvas.addEventListener("wheel", event => {
    event.preventDefault();
    zoom(Math.exp(Math.sign(-event.deltaY) * .21), event.offsetX, event.offsetY);
  }, { passive: false });
  let pan;
  canvas.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    canvas.setPointerCapture(e.pointerId);
    pan = { x: e.offsetX, y: e.offsetY, cx: view.x, cy: view.y };
  };
  canvas.onpointermove = e => {
    if (!e.isPrimary) return;
    if (pan) {
      view.x = pan.cx - (e.offsetX - pan.x) / view.zoom;
      view.y = pan.cy - (e.offsetY - pan.y) / view.zoom;
      drawSoon();
    } else {
      $("position").textContent = coordinates(map.toGeo(world(e.offsetX, e.offsetY)));
      canvas.style.cursor = hit(e.offsetX,e.offsetY) ? "pointer" : "grab";
    }
  };
  canvas.onpointerup = e => {
    if (!pan || !e.isPrimary) return;
    if (Math.hypot(pan.x - e.offsetX, pan.y - e.offsetY) < 4) {
      const candidate = hit(e.offsetX, e.offsetY);
      if (candidate) inspect(candidate);
    }
    pan = null;
  };
  canvas.onlostpointercapture = () => { pan = null; };
}

function resize() {
  const dpr = Math.min(window.devicePixelRatio || 1, 3);
  view.w = canvas.clientWidth;
  view.h = canvas.clientHeight;
  canvas.width = Math.round(view.w * dpr);
  canvas.height = Math.round(view.h * dpr);
  drawSoon();
}

async function read(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw Error(`Missing ${path} (${response.status})`);
  return response.json();
}

async function init() {
  const [line, response, review] = await Promise.all([
    read("route.geojson"), fetch("generated/scenery.geojson", { cache:"no-store" }),
    read("generated/tree-review.json").catch(() => null),
  ]);
  if (!response.ok) throw Error("Missing generated scenery");
  const bytes = await response.arrayBuffer();
  const data = JSON.parse(new TextDecoder().decode(bytes));
  const c = line.geometry.coordinates;
  map = localMap(c[Math.floor(c.length / 2)]);
  route = prepare(line);
  all = data.features.map(prepare);
  if (review && crypto.subtle) {
    const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
      b => b.toString(16).padStart(2, "0")).join("");
    if (review.scenery_sha256 === digest) {
      for (const item of all) {
        if (item.p.category === "tree") item.placement = review.states[item.id];
      }
      $("trees").hidden = false;
      for (const choice of ["placed", "skipped"]) {
        const opt = $("trees").querySelector('[value="' + choice + '"]');
        opt.textContent += " (" + all.filter(item => treeState(item) === choice).length + ")";
      }
    }
  }
  pilot = all.filter(f => f.p.source.startsWith("Virtual Shizuoka"));
  try {
    drafts = new Map(Object.entries(JSON.parse(localStorage.getItem(storageKey)) || {}));
  } catch { /* In-memory draft export still works. */ }
  loadDraft();
  for (const key of ["category", "source"]) {
    const names = new Set(all.map(f => f.p[key]));
    for (const name of [...names].sort()) {
      const count = all.filter(f => f.p[key] === name).length;
      $(key).add(new Option(`${display(name)} (${count})`, name));
    }
  }
  const query = new URLSearchParams(location.search);
  if (all.some(f => f.p.category === query.get("category"))) $("category").value = query.get("category");
  events();
  resize();
  filter(!$("category").value);
  const focus = shown.find(f => f.id === query.get("id"));
  if (focus) { fit([focus]); inspect(focus, true); }
  new ResizeObserver(resize).observe(canvas);
}

init().catch(error => {
  $("error").hidden = false;
  $("error").textContent = `${error.message}. Regenerate this project's scenery data, then reload the page.`;
  $("count").textContent = "Review unavailable";
  document.querySelector("main").hidden = true;
  document.querySelector(".filters").hidden = true;
});
