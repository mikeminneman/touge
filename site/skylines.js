import {attribution, cursorAt, prepareRoute} from "./map.js";
import {clamp} from "./width-model.js";

const $ = id => document.getElementById(id);
const km = (m, digits = 2) => (m / 1000).toFixed(digits);
const midpoint = section => (section.start + section.end) / 2;
const contains = (section, m) => section.start <= m && m <= section.end;
const names = ["Nagao", "Kojiri", "Shakushi", "Hakone Pass"];

// Keep the guide, survey stripe and timed distances in their own frames.
// Overlapping exports count once in coverage but stay independently selectable.
export function coverage({guide_m: length, pilot, sections}) {
  const span = (a, b) => 0 <= a && a < b && b <= length && [a,b].every(Number.isFinite);
  if (!Number.isFinite(length) || !Array.isArray(pilot) || pilot.length !== 2 || !span(...pilot) ||
      !Array.isArray(sections)) throw Error("Invalid guide or pilot limits.");
  const gaps = [], ids = new Set();
  const ordered = [...sections].sort((a,b) => a.start - b.start);
  let end = 0;
  for (const item of ordered) {
    const {id, start, end: stop, samples} = item;
    if (!span(start, stop) || typeof id !== "string" || !/^[a-zA-Z0-9_-]+$/.test(id) || ids.has(id) ||
        ![item.timed_m, item.road_m, item.cracks].every(v => Number.isFinite(v) && v >= 0) ||
        !Array.isArray(samples) || samples.length < 2 ||
        samples.some((r,i) => !Array.isArray(r) || r.length !== 6 ||
          !r.slice(0,5).every(Number.isFinite) || ![0,1,false,true].includes(r[5]) ||
          (i && (r[0] <= samples[i-1][0] || r[1] <= samples[i-1][1]))) ||
        Math.abs(samples[0][0] - start) > 0.1 || Math.abs(samples.at(-1)[0] - stop) > 0.1) {
      throw Error("Check section bounds and ordered survey samples.");
    }
    ids.add(id);
    if (start > end) gaps.push({start:end, end:start});
    end = Math.max(end, stop);
  }
  if (end < length) gaps.push({start:end, end:length});
  const total = length - gaps.reduce((sum,g) => sum + g.end - g.start, 0);
  return {length, sections: ordered, gaps, total};
}

// Prefer the previous section in an overlap. Never borrow a point across a gap.
export function locate(data, m, preferred) {
  const section = preferred?.id && contains(preferred,m) ? preferred :
    data.sections.find(s => contains(s,m)) ?? data.gaps.find(g => contains(g,m));
  if (!section?.id) return {section};
  const rows = section.samples;
  let low = 0, high = rows.length - 1;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (rows[mid][0] < m) low = mid + 1;
    else high = mid;
  }
  const row = low && m - rows[low-1][0] <= rows[low][0] - m ? rows[low-1] : rows[low];
  return {section, row};
}

export function nearestFraction(route, x, y) {
  let best = Infinity, result = 0;
  for (let i = 1; i < route.points.length; i++) {
    const [a,b] = route.points[i-1], [c,d] = route.points[i];
    const u = c-a, v = d-b, square = u*u + v*v;
    if (!square) continue;
    const t = clamp(((x-a)*u + (y-b)*v)/square, 0, 1);
    const dist = (x-a-t*u)**2 + (y-b-t*v)**2;
    if (dist < best) {
      best = dist;
      result = route.lengths[i-1] + t * (route.lengths[i] - route.lengths[i-1]);
    }
  }
  return result / route.lengths.at(-1);
}

export function links(section, row, base) {
  const dir = section.id === "hakone" ? "" : "generated/projects/" + section.id + "/";
  const query = "?s=" + row[1];
  const result = {width: dir + "width.html" + query, notes: dir + "sections.html" + query};
  if (section.preview) {
    const url = new URL(section.preview, base);
    if (url.origin === new URL(base).origin) {
      url.searchParams.set("s", row[1]);
      result.ride = url.href;
    }
  }
  return result;
}

function drawMap(route, data, pilot) {
  const {length} = data;
  function segment(a,b,style) {
    const from = cursorAt(route, a/length), to = cursorAt(route, b/length);
    const middle = route.points.filter((_,i) => {
      const m = length * route.lengths[i] / route.lengths.at(-1);
      return a < m && m < b;
    });
    const points = [[from.x,from.y], ...middle, [to.x,to.y]].join(" ");
    return '<polyline class="' + style + '" points="' + points + '"/>';
  }
  $("lines").innerHTML = segment(0,length,"outline-road") + segment(...pilot,"pilot") +
    segment(0,length,"guide") + data.sections.map(s => segment(s.start,s.end,"generated")).join("");
  if (data.linked) $("lines").insertAdjacentHTML("beforeend",
    data.gaps.map(g => segment(g.start,g.end,"linked")).join(""));
  const offsets = [[40,-10],[46,-59],[-53,1],[-22,-72]];
  $("places").innerHTML = route.marks.map(({x,y,km:k},i) => {
    const [dx,dy] = offsets[i];
    return '<g data-place="' + i + '" transform="translate(' + x + ' ' + y + ')">' +
      '<path stroke="white" d="M0 0L' + (dx - Math.sign(dx)*10) + ' ' + dy + '"/>' +
      '<circle r="8" stroke="white" stroke-width="3" fill="#152528"/>' +
      '<g class="pin-text" text-anchor="' + (dx<0 ? "end" : "start") +
      '" transform="translate(' + dx + ' ' + dy + ')">' +
      '<text y="3">' + names[i] + '</text><text class="pin-note" y="24">' + k.toFixed(2) + ' KM</text></g></g>';
  }).join("");
  $("credit").innerHTML = attribution;
}

function drawProfile({length, sections, gaps}) {
  const x = m => (m/length*1000).toFixed(3);
  $("curves").innerHTML = gaps.map(g => '<rect x="' + x(g.start) + '" width="' + x(g.end-g.start) +
    '" height="100" fill="url(#hatch)"/>').join("");
  let min = Infinity, max = -Infinity;
  const flags = new Set();
  for (const s of sections) for (const row of s.samples) {
    min = Math.min(min,row[2]);
    max = Math.max(max,row[2]);
    if (row[5]) flags.add(Math.round(row[0]/length*1000));
  }
  $("warnings").setAttribute("d", [...flags].map(tick => "M" + tick + " 0v7").join(""));
  $("flag-key").hidden = !flags.size;
  if (!sections.length) return;
  const y = z => (94 - 87*(z-min)/Math.max(1,max-min)).toFixed(2);
  $("range").textContent = Math.round(min) + "–" + Math.round(max) + " m";
  for (const s of sections) {
    const line = "M" + s.samples.map(r => x(r[0]) + " " + y(r[2])).join("L");
    $("curves").insertAdjacentHTML("beforeend",
      '<path fill="#a9d3c1" d="' + line + 'V100H' + x(s.start) + 'Z"/>' +
      '<path fill="none" stroke="#117154" stroke-width="2" d="' + line + '"/>');
  }
}

function element(tag, text) {
  const e = document.createElement(tag);
  e.textContent = text;
  return e;
}

// Stations refer to pixel edges. Clip at the ends without extrapolating
// beyond the first or last column or borrowing imagery across a tile gap.
export function photoWindow(meta, metres, zoom = false) {
  const {guide_m:length, width_px:width, height_px:height, tile_px:tile} = meta;
  const scale = width/length;
  const count = Math.min(width, Math.round((zoom ? 60 : 120)*scale));
  const rows = Math.round(height/(zoom ? 2 : 1));
  const offset = clamp(Math.round(metres*scale-count/2), 0, width-count);
  const tiles = [];
  for (let i = offset; i < offset+count;) {
    const pixels = Math.min(tile-i%tile, offset+count-i);
    tiles.push({id:Math.floor(i/tile), source:i%tile, dest:i-offset, pixels});
    i += pixels;
  }
  return {tiles, count, rows, y:(height-rows)/2, start:offset/scale, span:count/scale};
}

export function photoGuide(meta, doc) {
  if (meta.version !== 1 || !Number.isFinite(meta.guide_m) ||
      Math.abs(meta.guide_m-doc.guide_m) > 0.01 ||
      ![meta.tile_px, meta.width_px, meta.height_px].every(n => Number.isInteger(n) && n>0) ||
      JSON.stringify(meta.coordinates) !== JSON.stringify(doc.route.geometry.coordinates))
    throw Error("The aerial strip belongs to a different guide.");
  return meta;
}

export function gapProbe(reviews, m, length) {
  const run = reviews?.find(r => m >= r.start && m <= (r.end ?? length));
  if (!run?.counts) return {run};
  const counts = run.counts[Math.min(Math.floor(m-run.start),run.counts.length-1)];
  const first = run.counts.findIndex(row => row.every(n => n === 0));
  return {run,counts,empty:first < 0 ? null : run.start+first+.5};
}

function probeChart(doc,m,start,span) {
  const {run,counts} = gapProbe(doc.review,m,doc.guide_m);
  $("probe-review").hidden = !counts;
  if (!counts) return;
  const paths = ["","",""];
  run.counts.forEach((row,i) => {
    const x = run.start+i-start;
    if (x+1 < 0 || x > span) return;
    const w = Math.min(1,run.end-run.start-i);
    row.forEach((n,j) => {
      paths[n === 0 ? 0 : n < 5 ? 1 : 2] += "M"+x+" "+(j*10)+"h"+w+"v9h-"+w+"Z";
    });
  });
  const chart = $("probe-chart");
  chart.setAttribute("viewBox","0 0 "+span+" 30");
  chart.innerHTML = ["#c4422f","#efa822","#117154"].map((color,i) =>
    '<path fill="'+color+'" d="'+paths[i]+'"/>').join("") +
    '<path stroke="white" stroke-width=".32" d="M'+(m-start)+' 0v30"/>';
}

export function alignedEdges(rows,area,spanMetres) {
  const {start,span,count,y,rows:height} = area;
  const visible = rows.filter(r => r[0]>=start-20 && r[0]<=start+span+20);
  const rowScale = (height+2*y)/spanMetres;
  return [2,4].map(k => visible.map(r => [
    (r[k]-start)*count/span, height/2-r[k+1]*rowScale
  ]));
}

function drawLane(ctx,model,area,height) {
  const [right,left] = alignedEdges(model.rows,area,height);
  ctx.save();
  ctx.beginPath();
  for (const [x,y] of [...right,...left.toReversed()]) ctx.lineTo(x,y);
  ctx.closePath();
  ctx.fillStyle="rgba(28, 226, 180, .13)";
  ctx.fill();
  ctx.strokeStyle="#73ffda";
  ctx.lineWidth=1.25;
  ctx.stroke();
  for (const [a,b] of model.roofs) {
    ctx.fillStyle="rgba(254,147,41,.32)";
    ctx.fillRect((a-area.start)*area.count/area.span,0,(b-a)*area.count/area.span,area.rows);
  }
  ctx.restore();
}

function photos(doc, show) {
  const root = "generated/skyline-photos/";
  const canvas = $("photo"), ctx = canvas.getContext("2d"), cache = new Map();
  let meta, m, frame, pending;
  function tile(id) {
    if (!cache.has(id)) {
      const image = new Image();
      image.src = root + id + ".webp";
      cache.set(id, image.decode().then(() => image));
      if (cache.size > 5) cache.delete(cache.keys().next().value);
    }
    return cache.get(id);
  }
  async function draw() {
    const area = frame = photoWindow(meta,m,$("closer").checked);
    const {tiles, start, span, count, rows, y} = area;
    probeChart(doc,m,start,span);
    $("photo-size").textContent = Math.round(span) + " × " + rows*meta.span_m/meta.height_px + " m";
    $("pointer").style.left = 100*clamp((m-start)/span,0,1) + "%";
    $("ruler").replaceChildren(...[0,1,2,3,4].map(i => element("span",Math.round(start+span*i/4) + " m")));
    ctx.clearRect(0,0,canvas.width,canvas.height);
    try {
      const images = await Promise.all(tiles.map(t => tile(t.id)));
      if (frame !== area) return;
      if (canvas.width !== count || canvas.height !== rows) {
        canvas.width = count;
        canvas.height = rows;
      }
      for (const [i,t] of tiles.entries()) {
        ctx.drawImage(images[i], t.source,y,t.pixels,rows,t.dest,0,t.pixels,rows);
      }
      if (doc.linked && $("lane-edges").checked) drawLane(ctx,doc.linked,area,meta.span_m);
      $("photo-state").textContent = "";
    } catch {
      if (frame === area) $("photo-state").textContent = "A photo tile is missing. Rebuild the aerial strip.";
    }
  }
  const stops = $("landmarks").querySelectorAll("button");
  function update(station) {
    m = station;
    for (const b of stops) {
      if (Math.abs(+b.dataset.m-m) < 0.5) b.setAttribute("aria-current","location");
      else b.removeAttribute("aria-current");
    }
    if (!meta) return;
    $("photo-position").value = m.toFixed(1) + " m";
    $("earlier").disabled = m <= 0;
    $("later").disabled = m >= meta.guide_m;
    canvas.setAttribute("aria-valuenow",m.toFixed(1));
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(draw);
  }
  for (const b of stops) b.onclick = () => show(+b.dataset.m);
  $("earlier").onclick = () => show(m-50);
  $("later").onclick = () => show(m+50);
  $("guide-line").onchange = e => { $("axis").hidden = !e.target.checked; };
  $("closer").onchange = () => update(m);
  $("lane-edges").onchange = () => update(m);
  canvas.onclick = e => {
    if (!frame) return;
    const {x,width} = canvas.getBoundingClientRect();
    show(frame.start + frame.span*(e.clientX-x)/width);
  };
  canvas.onkeydown = e => {
    const step = e.shiftKey ? 10 : 1;
    const actions = {
      ArrowLeft:m-step, ArrowDown:m-step, ArrowRight:m+step, ArrowUp:m+step,
      PageUp:m+50, PageDown:m-50, Home:0, End:doc.guide_m,
    };
    if (Object.hasOwn(actions,e.key)) {
      e.preventDefault();
      show(actions[e.key]);
    }
  };
  fetch(root + "index.json", {cache:"no-store"}).then(response => {
    if (!response.ok) throw Error("The local aerial strip is missing.");
    return response.json();
  }).then(data => {
    meta = photoGuide(data, doc);
    canvas.setAttribute("aria-valuemax",doc.guide_m);
    $("photo-controls").hidden = false;
    update(m);
  }).catch(error => {
    $("photo-state").textContent = error.message + " Run uv run --frozen python scripts/skyline_photos.py and refresh.";
  });
  return update;
}

function explore(doc) {
  const data = coverage(doc);
  data.linked = doc.linked;
  const {length, sections, gaps} = data;
  const route = prepareRoute(doc.route, null, 4);
  if (Math.abs(route.km * 1000 - length) > 5) throw Error("Regenerate against the same guide.");
  const fromNagao = mark => length * mark.km / route.km;
  drawMap(route, data, doc.pilot);
  drawProfile(data);
  if (data.linked) {
    const {ir}=data.linked;
    document.body.classList.add("linked");
    $("coverage").append(element("strong",km(ir.total_distance_m,3)+" km continuous")," · "+km(ir.length_m,3)+" km timed");
    $("through").hidden=$("edge-switch").hidden=false;
    $("section-title").textContent="Six source roads and five connectors";
    $("join-title").textContent="Before the shared grid · original survey differences";
    $("gap-label").textContent="Linked lanes";
    $("photo-help").prepend("Green edges trace the continuous road. Orange marks estimated heights under the toll roofs. ");
    $("flag-key").parentElement.append(" Hatched areas show connectors between the original surveys.");
  } else {
    $("coverage").append(element("strong", km(data.total) + " km"), " generated over a " + km(length) + " km guide");
  }
  const slider = $("distance"), buttons = new Map();
  slider.max = length;
  let station, current;
  const updatePhotos = photos(doc, show);
  function show(value, preferred = current) {
    station = clamp(value, 0, length);
    updatePhotos(station);
    const {section,row} = locate(data, station, preferred);
    current = section;
    slider.value = station;
    slider.setAttribute("aria-valuetext", station.toFixed(1) + " metres from Nagao");
    const position = cursorAt(route, station/length);
    $("here").setAttribute("transform", "translate(" + position.x + " " + position.y + ")");
    $("needle").setAttribute("transform", "translate(" + 1000 * station/length + " 0)");
    $("station").value = km(station,3) + " km";
    $("road").textContent = (station < fromNagao(route.marks[1]) ? "Hakone" : "Ashinoko") +
      " Skyline" + (contains({start:doc.pilot[0],end:doc.pilot[1]}, station) ? " · Original pilot" : "");
    $("prev").disabled = station <= 0;
    $("next").disabled = station >= length;
    for (const [item,button] of buttons) {
      if (item === section) button.setAttribute("aria-current", "location");
      else button.removeAttribute("aria-current");
    }
    $("values").hidden = $("links").hidden = !row;
    $("jump").hidden = !!row || !sections.length;
    if (data.linked) {
      $("through").href="pass.html?project=skyline&m="+station.toFixed(3);
      $("ride").textContent="Source section ↗";
    }
    $("support").hidden = true;
    $("quality").classList.toggle("warn", !!row?.[5]);
    if (row) {
      const [,arc,z,width,grade,flagged] = row;
      $("name").textContent = section.name;
      $("height").textContent = z.toFixed(1) + " m";
      $("width").textContent = width.toFixed(2) + " m";
      $("grade").textContent = (grade>0 ? "+" : "") + grade.toFixed(1) + "%";
      $("quality").textContent = "Survey " + arc.toFixed(1) + " m · " +
        (flagged ? "Flagged for review" : "No flag at this sample");
      const urls = links(section,row,location.href);
      $("review").href = urls.width;
      $("notes").href = urls.notes;
      $("ride").hidden = !urls.ride;
      if (urls.ride) $("ride").href = urls.ride;
    } else {
      const {run,counts,empty} = gapProbe(doc.review,station,length);
      $("name").textContent = run?.name ?? "Guide only";
      $("quality").textContent = run ? (data.linked ? "Connected · " : "No road mesh yet. ")+run.reason :
        "No generated road here. The dashed line follows the map. Width, grade and elevation remain unconfirmed.";
      if (counts) {
        $("support").hidden = false;
        $("probe-counts").textContent = "Ground returns · left / guide / right · "+counts.join(" / ");
        $("no-ground").hidden = empty === null;
        $("no-ground").textContent = "Inspect the gap in laser returns →";
        $("no-ground").onclick = () => {
          show(empty);
          $("photos").scrollIntoView({block:"nearest"});
        };
      }
      const next = sections.find(s => s.start > station);
      $("jump").textContent = next ? "Next generated section →" : "← Last generated section";
      $("jump").onclick = () => show(midpoint(next ?? sections.at(-1)));
    }
  }

  for (const [i,mark] of route.marks.entries()) {
    const b = element("button", names[i]);
    b.append(element("span", " · " + mark.km.toFixed(2)));
    if (i < route.marks.length-1) b.style.left = 100 * mark.km / route.km + "%";
    b.onclick = () => show(fromNagao(mark));
    $("ticks").append(b);
  }
  for (const s of [...sections,...gaps].sort((a,b) => a.start-b.start)) {
    const button = element("button","");
    button.className = s.id ? "mesh" : data.linked ? "connector" : "gap";
    const review = doc.review?.find(r => r.start === s.start && (r.end ?? length) === s.end);
    button.append(element("span",km(s.start,3) + "–" + km(s.end,3) + " km"),
      element("strong",s.id ? s.name : review?.name ?? "Guide only"));
    if (s.id) button.append(element("small",km(s.timed_m,3) + " km timed"),
      element("small",s.cracks + " interior crack" + (s.cracks === 1 ? "" : "s")));
    else button.append(element("small",Math.round(s.end - s.start) + (data.linked ? " m linked · review" : " m without an export")));
    button.onclick = () => {
      show(midpoint(s),s);
      $("explorer").scrollIntoView({block:"nearest"});
    };
    buttons.set(s,button);
    $("sections").append(button);
  }
  for (const pair of doc.boundaries ?? []) {
    $("joins").hidden = false;
    const row = element("div","");
    const summary = data.linked ? "Refitted · shared grid" : pair.same_row ? "Matching vertices · separate exports" : "Unjoined";
    row.append(element("strong",km(pair.station_m,3)+" km · "+summary));
    const horizontal = pair.xy_distance_m.map(x => x.toFixed(2)).join(" / ");
    const vertical = pair.delta_z_m.map(x => (Math.round(1000*x)/10).toFixed(1)).join(" / ");
    row.append(element("span","Horizontal separation · "+horizontal+" m"),
      element("span","Change in height · "+vertical+" cm"));
    for (const id of [pair.from,pair.to]) {
      const item = sections.find(s => s.id === id);
      const button = element("button", id === pair.from ? "Inspect end" : "Inspect start");
      button.onclick = () => {
        show(pair.station_m,item);
        $("explorer").scrollIntoView({block:"nearest"});
      };
      row.append(button);
    }
    $("boundaries").append(row);
  }
  $("prev").onclick = () => show(station-10);
  $("next").onclick = () => show(station+10);
  $("pilot").onclick = () => show((doc.pilot[0] + doc.pilot[1])/2);
  slider.oninput = () => show(slider.valueAsNumber);
  $("map").onclick = event => {
    const place = event.target.closest("[data-place]");
    if (place) return show(fromNagao(route.marks[place.dataset.place]));
    const pt = new DOMPoint(event.clientX,event.clientY).matrixTransform($("map").getScreenCTM().inverse());
    show(length * nearestFraction(route,pt.x,pt.y));
  };
  const chart = $("profile");
  function scrub(e) {
    const {x,width} = chart.getBoundingClientRect();
    show(length * (e.clientX - x)/width);
  }
  chart.onpointerdown = e => { chart.setPointerCapture(e.pointerId); scrub(e); };
  chart.onpointermove = e => { if (chart.hasPointerCapture(e.pointerId)) scrub(e); };
  const query = new URLSearchParams(location.search);
  const first = sections.find(s => s.id === query.get("section")) ?? sections[0];
  const m = parseFloat(query.get("m"));
  show(Number.isFinite(m) ? m : first ? midpoint(first) : 0, first);
  $("loading").hidden = true;
  document.querySelector("main").hidden = false;
}

export function acceptsLink(doc,linked) {
  return linked?.project === "skyline" && linked.ir?.open_interior_edges === 0 &&
    JSON.stringify(linked.coordinates) === JSON.stringify(doc.route.geometry.coordinates) &&
    doc.sections.length === 6 && doc.sections.every(s => s.frame && s.frame === linked.frames?.[s.id]);
}

if (typeof document !== "undefined") {
  fetch("generated/skylines.json", {cache:"no-store"}).then(response => {
    if (!response.ok) throw Error("No local section report found.");
    return response.json();
  }).then(async doc => {
    try {
      const file=await fetch("generated/projects/skyline/ride/linked.json",{cache:"no-store"});
      if (file.ok) {
        const linked=await file.json();
        if (acceptsLink(doc,linked)) doc.linked=linked;
      }
    } catch {
      // Source surveys remain reviewable during a rebuild.
    }
    explore(doc);
  }).catch(error => {
    $("loading").textContent = error.message + " Generate the Skyline sections and refresh this page.";
  });
}
