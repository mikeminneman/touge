import { bounds, scaleStep } from "./geography.js";
import { clamp, position } from "./stage-model.mjs";

const $ = id => document.getElementById(id);
const gates = ["Start", "Split 1", "Split 2", "Finish"];
const metres = value => value.toFixed(1) + " m";
const nonblank = value => typeof value === "string" && value.trim().length > 0;
const positive = value => Number.isFinite(value) && value > 0;
const increasing = (value, i, values) => Number.isFinite(value) && (!i || value > values[i-1]);

export function previewPath(project) {
  if (!nonblank(project) || !/^[A-Za-z0-9_-]+$/.test(project))
    throw Error("Choose a project ID using letters, numbers, underscores or hyphens.");
  return `generated/projects/${project}/geotiff.json`;
}

export function validate(data, project) {
  if (data?.project !== project) throw Error("The preview belongs to another project.");
  const {samples, timing, credits, warnings, resolution_m} = data;
  if (![data.name, data.crs, data.vertical].every(nonblank) || !positive(data.width_m) ||
      !Array.isArray(resolution_m) || resolution_m.length !== 2 || !resolution_m.every(positive) ||
      !Array.isArray(credits) || credits.length !== 2 || !credits.every(nonblank) ||
      !Array.isArray(warnings) || !warnings.every(nonblank))
    throw Error("Missing preview metadata. Regenerate this project.");
  if (!Array.isArray(samples) || samples.length < 2 ||
      !samples.every(row => Array.isArray(row) && row.length === 4 && row.every(Number.isFinite)) ||
      samples[0][0] !== 0 || !samples.map(row => row[0]).every(increasing) ||
      !samples.some(([,e,n]) => e !== samples[0][1] || n !== samples[0][2]))
    throw Error("The road needs valid coordinates and increasing distances.");
  if (data.ground_z !== undefined && (!Array.isArray(data.ground_z) ||
      data.ground_z.length !== samples.length || !data.ground_z.every(Number.isFinite)))
    throw Error("The ground profile needs one height at each road station.");
  if (!Array.isArray(timing) || timing.length !== 4 || !timing.every(increasing) ||
      timing[0] < 0 || timing[3] > samples.at(-1)[0])
    throw Error("Check that all four timing gates lie on the route in order.");
  return data;
}

export function grade(samples, m) {
  const a = Math.max(0, m - 5), b = Math.min(samples.at(-1)[0], m + 5);
  return 100 * (position(samples, b)[2] - position(samples, a)[2]) / (b - a);
}

export function planScale(samples, width, height) {
  const [[x0, y0], [x1, y1]] = bounds(samples.map(([,e,n]) => [e,n]));
  const scale = Math.min((width - 54)/(x1 - x0), (height - 72)/(y1 - y0));
  const point = (e,n) => [width/2 + (e - (x0+x1)/2)*scale, height/2 - (n - (y0+y1)/2)*scale];
  return {point, scale};
}

// Project onto each segment so widely spaced samples and fractional gates stay usable.
export function nearestStation(samples, points, x, y) {
  let best = Infinity, distance = 0;
  for (let i=1; i<points.length; i++) {
    const [a,b] = points[i-1], dx = points[i][0]-a, dy = points[i][1]-b;
    const t = clamp(((x-a)*dx + (y-b)*dy) / (dx*dx + dy*dy || 1), 0, 1);
    const gap = (x-a-t*dx)**2 + (y-b-t*dy)**2;
    if (gap < best) {
      best = gap;
      distance = samples[i-1][0] + t*(samples[i][0]-samples[i-1][0]);
    }
  }
  return distance;
}

function add(svg, tag, attrs, text) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
  if (text !== undefined) el.textContent = text;
  svg.append(el);
  return el;
}

function plot(svg, {samples, timing, ground_z}, show, select) {
  const {width:w, height:h} = svg.getBoundingClientRect();
  if (w < 100 || h < 90) return () => {};
  svg.replaceChildren();
  const plan = svg.id === "plan", total = samples.at(-1)[0];
  const line = (x1,y1,x2,y2,stroke="var(--line)",dash="") =>
    add(svg,"line",{x1,y1,x2,y2,stroke,"stroke-dasharray":dash});
  const text = (x,y,value,anchor="middle",cls="") =>
    add(svg,"text",{x,y,"text-anchor":anchor,class:cls},value);
  let project, pick, cursorLine;
  if (plan) {
    const {point,scale} = planScale(samples,w,h);
    project = ([,e,n]) => point(e,n);
    const step = scaleStep(Math.min(90,w/3)/scale), size = step*scale;
    for (let x=w/2%size; x<w; x+=size) line(x,0,x,h,"#16292e");
    for (let y=h/2%size; y<h; y+=size) line(0,y,w,y,"#16292e");
    text(w-12,21,"N ↑","end");
    add(svg,"path",{d:`M8 ${h-18}v5h${size}v-5`,stroke:"var(--paper)"});
    text(15+size,h-10,step+" m","start");
  } else {
    const elevations = samples.map(([m,,,z]) => [m,z]);
    if (ground_z) ground_z.forEach((z,i) => elevations.push([samples[i][0],z]));
    const [[,lo],[,hi]] = bounds(elevations);
    const span = Math.max(1, hi-lo), bottom=(lo+hi-span)/2;
    const x = m => 50 + m/total*(w-75);
    const y = z => h-30 - (z-bottom)/span*(h-63);
    project = ([m,,,z]) => [x(m),y(z)];
    pick = px => (px-50)/(w-75)*total;
    for (let i=0; i<=4; i++) {
      const z = bottom + i*span/4;
      line(x(0),y(z),x(total),y(z));
      text(44,y(z)+4,z.toFixed(span < 4 ? 2 : 1),"end");
    }
    const count = w < 420 ? 2 : 4;
    for (let i=0; i<=count; i++) {
      const m = i*total/count;
      text(x(m),h-6,Math.round(m)+" m", i === count ? "end" : "middle");
    }
    const area = samples.map(([m,,,z]) => [x(m),y(z)]).join(" ");
    add(svg,"polygon",{points:`${x(0)},${h-30} ${area} ${x(total)},${h-30}`,fill:"#70d6b423"});
    timing.forEach((m,i) => {
      text(x(m),17,["S","1","2","F"][i],"middle","gate");
      line(x(m),23,x(m),h-30,"#758886","3 4");
    });
    cursorLine = line(0,23,0,h-30,"var(--ember)");
  }
  const points = samples.map(project);
  const at = m => project([m,...position(samples,m)]);
  const timed = [at(timing[0]), ...points.filter((_,i) =>
    samples[i][0] > timing[0] && samples[i][0] < timing[3]), at(timing[3])];
  add(svg,"path",{d:"M"+points.join(" "),stroke:"var(--muted)","stroke-width":2,"stroke-dasharray":"5 6"});
  add(svg,"path",{d:"M"+timed.join(" "),stroke:"var(--mint)","stroke-width":plan?4:2.5});
  if (!plan && ground_z) {
    const ground = ground_z.map((z,i) => project([samples[i][0],0,0,z]));
    add(svg,"path",{d:"M"+ground.join(" "),stroke:"var(--ember)","stroke-width":1,"stroke-dasharray":"3 3"});
  }
  timing.forEach((m,i) => {
    const [cx,cy] = at(m);
    add(svg,"circle",{cx,cy,r:plan?10:4,fill:plan?"#173437":"var(--mint)",stroke:"var(--mint)"});
    if (plan) text(cx,cy+4,["S","1","2","F"][i],"middle","gate");
  });
  const pin = add(svg,"circle",{r:plan?14:6,class:"pin"});
  if (plan) pin.style.fill = "none";
  function pickStation(event) {
    const rect = svg.getBoundingClientRect();
    const x = event.clientX - rect.left, y = event.clientY - rect.top;
    return clamp(plan ? nearestStation(samples, points, x, y) : pick(x),0,total);
  }
  svg.onpointermove = event => show(pickStation(event));
  svg.onclick = event => select(pickStation(event));
  return m => {
    const [x,y] = at(m);
    pin.setAttribute("cx",x);
    pin.setAttribute("cy",y);
    if (cursorLine) cursorLine.setAttribute("transform",`translate(${x} 0)`);
  };
}

async function main() {
  const params = new URLSearchParams(location.search), project = params.get("project");
  if (project === null) {
    $("messageText").hidden = true;
    $("missing").hidden = false;
    return;
  }
  const path = previewPath(project);
  $("project").value = project;
  $("command").textContent = `uv run --frozen touge generate --project ${project} --site`;
  const response = await fetch(path,{cache:"no-store"});
  if (!response.ok) throw Error(`No local preview found for ${project}.`);
  const data = validate(await response.json(), project);
  const {samples,timing} = data, total = samples.at(-1)[0];
  const ground = data.ground_z?.map((z,i) => [samples[i][0],0,0,z]);
  if (ground) {
    $("comparison").hidden = false;
    $("fit").textContent = "smooths the sampled ground profile (orange dashes)";
  }
  if (project === "blackboards") {
    fetch("generated/projects/blackboards/ride/index.json",{cache:"no-store"})
      .then(response => response.ok ? response.json() : null)
      .then(ride => {
        if (ride?.frame && ride.frame === data.export_sha256?.["stage.json"]?.slice(0,20))
          $("ride").hidden = false;
      }).catch(() => {});
  }
  document.title = "Touge · " + data.name;
  $("name").textContent = data.name;
  $("timed").textContent = metres(timing[3]-timing[0]);
  $("total").textContent = metres(total);
  $("crs").textContent = data.crs;
  $("width").textContent = data.width_m + " m";
  $("guide").textContent = data.credits[0];
  $("terrain").textContent = data.credits[1];
  $("resolution").textContent = data.resolution_m.join(" × ") + " m";
  $("vertical").textContent = data.vertical;
  for (const warning of data.warnings) {
    const li = document.createElement("li");
    li.textContent = warning;
    $("warnings").append(li);
  }
  const slider = $("station-slider");
  slider.max = total;
  const buttons = timing.map((m,i) => {
    const button = document.createElement("button");
    const label = document.createElement("span");
    label.textContent = metres(m);
    button.append(gates[i],label);
    button.onclick = () => select(m);
    $("gates").append(button);
    return button;
  });
  let selected = params.has("m") && Number.isFinite(+params.get("m")) ? +params.get("m") : timing[0];
  let cursors = [];
  function select(m) {
    selected = clamp(m,0,total);
    show(selected);
  }
  function show(current) {
    slider.value = current;
    const [e,n,z] = position(samples,current);
    const height = metres(z);
    $("coordinates").textContent = "E " + metres(e) + " · N " + metres(n);
    const slope = grade(samples,current).toFixed(1) + "%";
    $("metres").textContent = metres(current);
    $("elevation").textContent = height;
    $("ride").href = `pass.html?project=${project}&s=${current.toFixed(3)}`;
    if (ground) {
      const base = position(ground,current)[2], dz = z-base;
      $("ground").textContent = base.toFixed(2)+" m";
      $("delta").textContent = (dz > 0 ? "+" : "")+dz.toFixed(2)+" m";
    }
    $("grade").textContent = slope;
    slider.setAttribute("aria-valuetext",`${metres(current)}, elevation ${height}, grade ${slope}`);
    $("permalink").href = `?project=${project}&m=${current.toFixed(3)}`;
    buttons.forEach((button,i) => {
      if (Math.abs(timing[i]-current) < .05) button.setAttribute("aria-current","location");
      else button.removeAttribute("aria-current");
    });
    cursors.forEach(move => move(current));
  }
  slider.oninput = () => select(+slider.value);
  slider.onkeydown = event => {
    const delta = {ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1}[event.key];
    if (!delta) return;
    event.preventDefault();
    select(selected + delta * (event.shiftKey ? 10 : 1));
  };
  $("messageText").hidden = true;
  document.querySelector("article").hidden = false;
  const charts = [$("plan"),$("profile")];
  charts.forEach(chart => { chart.onpointerleave = () => show(selected); });
  function render() {
    cursors = charts.map(svg => plot(svg,data,show,select));
    select(selected);
  }
  render();
  const observer = new ResizeObserver(render);
  charts.forEach(chart => observer.observe(chart));
}

if (typeof document !== "undefined") main().catch(error => {
  document.querySelector("article").hidden = true;
  $("messageText").hidden = false;
  $("messageText").textContent = error.message;
  $("missing").hidden = false;
});
