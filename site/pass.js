import {camera, clamp} from "./stage-model.mjs";
import {stageRenderer} from "./stage-render.js";

export function routeFiles(project) {
  if (!/^[a-zA-Z0-9_-]+$/.test(project || "")) throw Error("Choose a valid survey project.");
  const folder = "generated/projects/" + project + "/";
  return {ride: folder + "ride/", reviews: project === "hakone" ? "" : folder};
}

// The first value is distance along the fitted stripe. The last is guide station.
export function sample(rows, s) {
  let lo = 0, hi = rows.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (rows[mid][0] <= s) lo = mid;
    else hi = mid;
  }
  const a = rows[lo], b = rows[hi];
  const f = clamp((s - a[0]) / (b[0] - a[0]), 0, 1);
  return a.map((v,i) => v + f * (b[i] - v));
}

export function plot(path) {
  const bounds = [1,2,3].map(k => {
    const values = path.map(p => p[k]);
    return [Math.min(...values), Math.max(...values)];
  });
  const [[west,east],[south,north],[low,high]] = bounds;
  const m = Math.min(134/(east-west), 156/(north-south));
  const span = path.at(-1)[0];
  const plan = ([,x,y]) => [80+(x-(east+west)/2)*m, 91-(y-(north+south)/2)*m];
  const profile = ([s,,,z]) => [s*1000/span, 52-49*(z-low)/Math.max(1, high-low)];
  return {plan, profile, span};
}

export function gutterAt(runs, s) {
  const here = runs.filter(r => r.samples[0][0] <= s && r.samples.at(-1)[0] >= s);
  const next = runs.find(r => r.samples[0][0] > s + .001) ?? runs[0];
  return {sides:[...new Set(here.map(r => r.side))], next};
}

export function gutterEvidence(runs, s) {
  return runs.filter(r => r.samples[0][0] <= s && r.samples.at(-1)[0] >= s)
    .map(r => {
      const dip = Number.isFinite(r.median_dip_m) ? " · " + (100*r.median_dip_m).toFixed(1) + " cm dip" : "";
      const score = r.holdout_windows > 0 ? r.holdout_dips+"/"+r.holdout_windows+" checks" : "insufficient returns to check";
      return r.side + dip + " · " + score;
    }).join(" / ") || "No trace here";
}

export function laneOffset(ranges, guide, width) {
  const distance = ranges.reduce((d,[a,b]) => Math.min(d,Math.max(0,a-guide,guide-b)),Infinity);
  const f = clamp(distance/15,0,1);
  return -Math.min(1.45,Math.max(0,width/2-1.1))*f*f*(3-2*f);
}

export function stripeAt(path, guide) {
  return sample(path.map(row => [row[7],row[0]]),guide)[1];
}

// Project the survey centres with stage-render.js's horizontal field of view.
// This evidence overlay is independent of the decimated ground triangles.
export function traces(runs, path, options, width, height) {
  const {eye,forward,right,up} = camera(path,options.distance,options);
  const focal = width / (2 * Math.tan(options.fov * Math.PI / 360));
  let d = "";
  for (const {samples} of runs) {
    if (samples.at(-1)[0] < options.distance-65 || samples[0][0] > options.distance+65) continue;
    let command = "M";
    for (const [s,x,y,z] of samples) {
      const dot = v => (x-eye[0])*v[0]+(y-eye[1])*v[1]+(z-eye[2])*v[2];
      const depth = dot(forward);
      if (depth < .12 || Math.abs(s-options.distance) > 65) {command="M"; continue;}
      const u = width/2 + focal * dot(right)/depth;
      const v = height/2 - focal * dot(up)/depth;
      d += command+u.toFixed(1)+","+v.toFixed(1);
      command = "L";
    }
  }
  return d;
}

const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString("en-US", {maximumFractionDigits:0});
const percent = n => (n > 0 ? "+" : "") + n.toFixed(1) + "%";
const polyline = points => "M" + points.map(p => p.map(v => v.toFixed(2)).join(",")).join("L");
const message = text => { $("message").hidden=false; $("message").textContent=text; };

async function main() {
  const params = new URLSearchParams(location.search);
  const project = params.get("project"), {ride,reviews} = routeFiles(project);
  const reply = await fetch(ride + "index.json", {cache:"no-cache"});
  if (!reply.ok) throw Error("Missing survey ride for " + project + ". Generate the local project preview first.");
  const model = await reply.json(), {path, warnings, trees} = model;
  const gutters = model.gutters ?? [];
  const linked = project === "skyline";
  $("widthLink").hidden = $("notes").hidden = linked;
  $("through").hidden = !linked;
  if (model.project !== project || path.length < 2) throw Error("Unexpected survey project or path.");
  const {plan,profile,span} = plot(path);
  const map = path.map(plan);
  const line = polyline(path.map(profile));
  const canvas = $("canvas"), slider = $("distance");
  $("route").setAttribute("d", polyline(map));
  $("elevation").setAttribute("d", line);
  $("fill").setAttribute("d", line + "L1000,56 L0,56Z");
  $("flags").setAttribute("d", warnings.map(([a,b]) => "M"+(a*1000/span)+",61h"+Math.max(1,(b-a)*1000/span)).join(""));
  $("first").textContent = "Start · "+fmt(model.origin[2]+path[0][3])+" m";
  $("last").textContent = "End · "+fmt(model.origin[2]+path.at(-1)[3])+" m";
  $("title").textContent = model.name;
  document.title = model.name+" · Survey ride";
  $("credit").textContent = model.credit;
  $("overview").hidden = model.guide !== "skylines";
  $("canopy").hidden = !trees.length;
  $("mapBox").hidden = false;
  $("drains").hidden = $("traceNote").hidden = !gutters.length;
  $("gutters").checked = params.get("gutters") !== "0";
  $("runs").add(new Option(gutters.length+" gutter candidates…",""));
  gutters.forEach(({side, samples, confidence, median_dip_m:dip},i) => {
    const score = Number.isFinite(confidence) ? " · score "+confidence.toFixed(2) : "";
    const drop = Number.isFinite(dip) ? " · "+(dip*100).toFixed(1)+" cm dip" : "";
    const range = samples[0][0].toFixed(1)+"–"+samples.at(-1)[0].toFixed(1);
    $("runs").add(new Option(range+" m · "+side+drop+score,i));
  });
  const ground = model.meshes.some(m => m.kind === "ground");
  $("limits").textContent = "Simplified survey mesh. White stripes show inferred line positions. " +
    (ground ? "Ground follows nearby laser returns out to about 28 m from the pavement. " : "No roadside ground available. ") +
    (trees.length ? fmt(trees.length)+" estimated canopy peaks shown as stand-ins. " : "") +
    "The survey stops at the visible edges. Game lighting, barriers and distant scenery are omitted.";
  slider.max = span;
  let preset = "lane", drawing, animation, lastTime, drag;
  const cameras = {
    lane: {height:1.4,lateral:-1.45,yaw:0,pitch:-6,fov:81},
    high: {height:17,lateral:0,yaw:0,pitch:-82,fov:86},
    back: {height:1.5,lateral:-1.45,yaw:180,pitch:-6,fov:82}
  };
  const options = {...cameras.lane, grade:[1,1,1,0], trees:!!trees.length, distance:0};
  function look(name) {
    preset = name;
    Object.assign(options,cameras[name]);
    for (const b of document.querySelectorAll("[data-preset]")) b.setAttribute("aria-pressed",String(name === b.dataset.preset));
    seek(options.distance);
  }
  function seek(value) {
    const s = clamp(value,0,span);
    const row = sample(path,s);
    const [,,,z,width,grade,bank,guide] = row;
    options.distance = s;
    if (linked && preset!=="high") options.lateral=laneOffset(model.single_lane,guide,width);
    slider.value = s;
    $("location").textContent = fmt(s)+" / "+fmt(span)+" m";
    $("live").textContent = fmt(s)+" m · "+percent(grade);
    $("guide").textContent = fmt(guide)+" m";
    $("height").textContent = (z+model.origin[2]).toFixed(1)+" m";
    $("width").textContent = width.toFixed(2)+" m";
    $("grade").textContent = percent(grade);
    $("bank").textContent = percent(bank);
    $("overview").href = "skylines.html?section="+project+"&m="+guide.toFixed(2);
    $("widthLink").href = reviews+"width.html?s="+s.toFixed(2);
    $("notes").href = reviews+"sections.html?s="+s.toFixed(2);
    $("spot").setAttribute("cx", plan(row)[0]);
    $("spot").setAttribute("cy", plan(row)[1]);
    const marks = warnings.filter(([a,b]) => s>=a-.25 && s<=b+.25).map(w=>w[2]);
    if (gutters.length) {
      $("sides").textContent = gutterEvidence(gutters,s);
    }
    $("warnings").textContent = [...new Set(marks)].join(" · ");
    $("travelled").setAttribute("stroke-dasharray", s+" "+(span+1));
    drawing?.(options);
  }
  $("travelled").setAttribute("d",polyline(map));
  $("travelled").setAttribute("pathLength",span);
  function pause() {
    cancelAnimationFrame(animation);
    animation = null;
    $("play").textContent = "▶ Ride";
  }
  function tick(time) {
    const dt = clamp((time-lastTime)/1000,0,.25);
    lastTime = time;
    seek(options.distance + dt * Number($("speed").value));
    if (options.distance >= span) pause();
    else animation = requestAnimationFrame(tick);
  }
  $("play").onclick = () => {
    if (animation) return pause();
    if (options.distance >= span) seek(0);
    lastTime = performance.now();
    $("play").textContent = "Ⅱ Pause";
    animation = requestAnimationFrame(tick);
  };
  const jump = s => { pause(); seek(s); };
  function inspect(run) {
    $("gutters").checked = true;
    look("high");
    jump(run.samples[0][0]);
  }
  $("gutters").onchange = () => drawing?.(options);
  $("runs").onchange = e => {
    if (e.target.value !== "") inspect(gutters[Number(e.target.value)]);
    e.target.value = "";
  };
  $("nextRun").onclick = () => inspect(gutterAt(gutters,options.distance).next);
  $("next").onclick = () => jump(options.distance+50);
  $("previous").onclick = () => jump(options.distance-50);
  slider.oninput = () => jump(slider.valueAsNumber);
  $("map").onclick = event => {
    const p = new DOMPoint(event.clientX,event.clientY).matrixTransform($("map").getScreenCTM().inverse());
    let best = Infinity, index = 0;
    map.forEach(([x,y],i) => {
      const r = (x-p.x)**2 + (y-p.y)**2;
      if (r < best) {index=i;best=r;}
    });
    jump(path[index][0]);
  };
  for (const b of document.querySelectorAll("[data-preset]")) b.onclick = () => look(b.dataset.preset);
  $("trees").onchange = e => {options.trees=e.target.checked; drawing?.(options);};
  $("copy").onclick = async () => {
    const url = new URL(location.href);
    url.searchParams.delete("m");
    url.searchParams.set("s",options.distance.toFixed(4));
    url.searchParams.set("view",preset);
    if (gutters.length) url.searchParams.set("gutters",+($("gutters").checked));
    try {
      await navigator.clipboard.writeText(url.href);
      $("copy").textContent="Copied";
      setTimeout(()=>{$("copy").textContent="Copy link";},1500);
    } catch { window.prompt("Copy this survey link",url.href); }
  };
  $("expand").onclick = () => document.fullscreenElement ? document.exitFullscreen() : $("screen").requestFullscreen();
  document.onkeydown = e => {
    if (e.target.closest("select,button,a") || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.code === "Space") $("play").click();
    else if (["ArrowLeft","ArrowRight"].includes(e.key)) jump(options.distance+(e.key==="ArrowRight"?1:-1)*(e.shiftKey?10:1));
    else return;
    e.preventDefault();
  };
  canvas.onpointerdown = e => {
    drag = [e.clientX,e.clientY,options.yaw,options.pitch];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onlostpointercapture = () => {drag=null;};
  canvas.onpointermove = e => {
    if (!drag) return;
    options.yaw = drag[2]+(drag[0]-e.clientX)*.22;
    options.pitch = clamp(drag[3]+(e.clientY-drag[1])*.2,-85,70);
    drawing?.(options);
  };
  canvas.ondblclick = () => look(preset);
  if (Object.hasOwn(cameras, params.get("view"))) look(params.get("view"));
  if (linked) {
    for (const [name,m] of [["Nagao",0],["Hakone toll",700],["Kojiri",4915],["Shakushi",9980],["South toll",12890],["Exit",13950]]) {
      const button=document.createElement("button");
      button.textContent=name;
      button.onclick=()=>jump(stripeAt(path,m));
      $("landings").append(button);
    }
    $("limits").textContent += " The continuous road follows one proposed southbound channel. Covered toll lanes use interpolated heights.";
  }
  seek(linked && params.has("m") ? stripeAt(path,Number(params.get("m"))||0) : Number(params.get("s")) || 0);
  const render = await stageRenderer(canvas,model,ride,message);
  drawing = settings => {
    render(settings);
    if (!gutters.length) return;
    $("trough").setAttribute("d",$("gutters").checked ?
      traces(gutters,path,settings,canvas.clientWidth,canvas.clientHeight) : "");
  };
  $("message").hidden = true;
  $("play").disabled = false;
  new ResizeObserver(() => drawing(options)).observe(canvas);
  drawing(options);
}

if (typeof document !== "undefined") main().catch(e=>message(e.message));
