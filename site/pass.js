import {readTiming,timingFor} from "./gate-timing.mjs";
import {camera, clamp} from "./stage-model.mjs";
import {minamiCount, stageRenderer} from "./stage-render.js";

export function routeFiles(project) {
  if (!/^[a-zA-Z0-9_-]+$/.test(project || "")) throw Error("Choose a valid survey project.");
  const folder = "generated/projects/" + project + "/";
  return {ride: folder + "ride/", reviews: project === "hakone" ? "" : folder};
}

export function sameScene(ride, stage) {
  return Boolean(ride.frame && stage?.frame===ride.frame && stage.origin?.length===3 &&
    stage.origin.every((v,i) => Math.abs(v-ride.origin[i])<.0001) &&
    stage.meshes?.length && Array.isArray(stage.trees));
}

// Fixed inspection views use the same guide frame as the registered features.
// The map and profile always report the through route at the anchor.
export function inspectionCameras(model, prepared) {
  if (!prepared || model.project!=="skyline" || model.guide!=="skylines" ||
      model.frame!=="a4d5ebe7fbf8424ccc68") return {};
  return {
    branch: {name:"Kojiri side road",guide:4968,height:6.5,lateral:-29,yaw:72,pitch:-24.5,fov:80}
  };
}

export function atAnchor(camera,path,distance) {
  return camera.guide===undefined || Math.abs(distance-stripeAt(path,camera.guide))<.005;
}

export function reviewCamera(params, base) {
  const angle=(key,fallback,low,high)=>{
    const n=Number(params.get(key));
    return params.get(key) && Number.isFinite(n) ? clamp(n,low,high) : fallback;
  };
  return {
    yaw:angle("yaw",base.yaw,-360,360), pitch:angle("pitch",base.pitch,-85,70),
    trees:params.get("trees")!=="0", rail:params.get("rails")!=="0",
    grade:[1,1,params.get("clear")==="1" ? .38 : 1,0]
  };
}

export function buildRows(first,current) {
  const labels={
    triangles:"Merged visual triangles", sections:"Render sections",
    visual_bytes:"Visual export", physics:"Collision triangles",trees:"Trees", posts:"Edge markers",
    package_bytes:"Six local package files",decor_triangles:"Instanced decorations at full detail",
    ...(first?.minami_trees || current.minami_trees ? {minami_trees:"Minami hillside trees included above"} : {}),
    ...(current.ground_cover ? {ground_cover:"Low plants in game",infill:"Estimated trees included above"} : {})
  };
  const number=new Intl.NumberFormat("en-US");
  return Object.entries(labels).map(([key,label]) => [label,...[first,current].map(m=>{
    if (!Number.isFinite(m?.[key])) return "—";
    return key.endsWith("_bytes") ? (m[key]/1048576).toFixed(1)+" MiB" : number.format(m[key]);
  })]);
}

export function comparison(params) {
  const id = params.get("vs");
  if (!id) return {dir:"reference/",label:"First build",number:null};
  if (!/^[1-9][0-9]{0,3}$/.test(id)) throw Error("Invalid archive number.");
  return {dir:"history/b"+id+"/",label:"Build "+id,number:Number(id)};
}

async function compareCost(model,scene,base,reference,against) {
  try {
    const other=await fetch(base+(reference?"stage/":against.dir)+"index.json",{cache:"no-store"});
    if (!other.ok) return;
    const previous=await other.json();
    if (!sameScene(model,previous) || !scene.build || !previous.build) return;
    const earlier=reference?scene:previous;
    if ((earlier.archive??null)!==against.number) return;
    $("earlier").textContent=against.label;
    $("reference-view").textContent=(reference?"Current build":against.label)+" →";
    $("reference-view").hidden=false;
    const [a,b]=reference?[scene.build,previous.build]:[previous.build,scene.build];
    const trend=(b.triangles/a.triangles-1)*100;
    $("cost-summary").textContent="Compare builds · "+(trend>0?"+":"")+trend.toFixed(1)+"% merged triangles";
    for (const values of buildRows(a,b)) {
      const tr=document.createElement("tr");
      values.forEach((v,i)=>{
        const cell=document.createElement(i?"td":"th");
        cell.textContent=v;
        tr.append(cell);
      });
      $("costs").append(tr);
    }
    $("cost").hidden=false;
  } catch { /* A missing comparison must not block the ride. */ }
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

// Guide metres. Leave 20 m either side for approach and reverse review.
export function rightDropAt(model, guide) {
  return model.project === "skyline" && model.guide === "skylines" &&
    model.frame === "a4d5ebe7fbf8424ccc68" && Number.isFinite(guide) &&
    guide >= 9909 && guide <= 9974;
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
  const model = await reply.json(), {path, warnings} = model;
  const raster = model.provider === "geotiff";
  const gutters = model.gutters ?? [];
  const linked = project === "skyline";
  const reference=params.get("layer")==="reference";
  const against=comparison(params);
  const stageDir = reviews+(reference ? against.dir : "stage/");
  const trial=params.get("study")==="divider";
  const booths=params.get("study")==="booths";
  const gate=booths ? params.get("gate")??"both" : null;
  const signs=booths || params.get("study")==="signs";
  const engineering=signs || params.get("study")==="civil";
  let scene,rawIndex,surfaceStudy,forest,civil,gateSelection;
  if (linked) {
    try {
      const candidate = await fetch(stageDir+"index.json",{cache:"no-store"});
      if (candidate.ok) {
        if (trial || params.get("study")==="forest" || engineering) {
          rawIndex=await candidate.arrayBuffer();
          scene=JSON.parse(new TextDecoder().decode(rawIndex));
        } else scene=await candidate.json();
      }
    } catch { /* Keep the measured ride available during a scenery export. */ }
  }
  const available=sameScene(model,scene) && (scene.archive??null)===(reference?against.number:null);
  if (reference && !available) throw Error("The selected comparison is missing or belongs to a different survey.");
  const prepared=available && (reference || params.get("layer")==="stage");
  if (engineering) {
    if (!prepared || !reference || against.number!==43) throw Error("Choose Skyline Build 43 for the road study.");
    const study=await import("./civil-study.mjs");
    gateSelection=study.gateSelection;
    civil=await study.loadCivil(reviews,scene,rawIndex,signs,gate,params.get("buildings")!=="0");
  }
  if (trial) {
    if (!prepared || !reference || !against.number) throw Error("Choose an archived Skyline build for this study.");
    const {digest,loadDivider}=await import("./divider-model.mjs");
    surfaceStudy=await loadDivider(reviews,scene,await digest(rawIndex));
  }
  if (params.get("study")==="forest") {
    if (!prepared || !reference || !against.number) throw Error("Choose an archived forest trial.");
    const {loadForest}=await import("./grove-study.mjs");
    forest=await loadForest(reviews,scene,rawIndex);
  }
  let tolls=null;
  if (prepared && linked && !surfaceStudy && !forest) {
    const {tollPaving}=await import("./toll-paving.mjs");
    tolls=await tollPaving(reviews,scene,params.get("tolls")==="1");
  }
  const clock=prepared && linked ? timingFor(await readTiming(),{
    stage:scene.hashes?.["stage.json"],collision:scene.hashes?.["collision.glb"]
  },model) : null;
  const {trees}=prepared ? scene : model;
  const switcher=$("switch-view");
  switcher.hidden=!available;
  switcher.textContent=prepared ? "Check survey →" : "View scenery →";
  $("rail-control").hidden=!prepared;
  $("haze-control").hidden=!prepared;
  if (prepared) {
    $("mode").textContent=booths ? "Build 43 · Toll booths" : signs ? "Build 43 · Route signs" : civil ? "Build 43 · Road study" : reference ? against.label : "Scenery preview";
    if (!civil) compareCost(model,scene,reviews,reference,against);
  }
  $("widthLink").hidden = linked;
  $("notes").hidden = linked || raster;
  $("through").hidden = !linked && !raster;
  if (raster) {
    $("mode").textContent = "Terrain prototype";
    $("back").href = "index.html#m/5";
    $("back").textContent = "峠   TOUGE   /   ROUTE GENERATOR ↗";
    $("survey-credit").hidden = true;
    $("widthLink").textContent = "Ground and timing ↗";
    $("through").querySelector("strong").textContent = "Proposed timing";
    $("flag-key").textContent = "Orange marks mapped bridges";
    $("width").previousElementSibling.textContent = "Proposed width";
    $("guide").previousElementSibling.textContent = "OSM guide distance";
    $("bank").previousElementSibling.textContent = "Assumed bank";
    $("distance").setAttribute("aria-label","Metres along the proposed road");
    $("profile").querySelector("svg").setAttribute("aria-label","Proposed road elevation");
    document.querySelector('[data-preset="lane"]').textContent = "Road view";
    document.querySelector('[data-preset="hills"]').hidden = false;
    $("warnings").classList.add("terrain");
  }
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
  document.title = model.name+" · "+$("mode").textContent;
  $("credit").textContent = prepared ? scene.sources.join(" · ") : model.credit;
  $("overview").hidden = model.guide !== "skylines";
  if (project==="skyline") {
    const url=reviews+"drainage/index.html";
    fetch(url,{method:"HEAD"}).then(response=>{
      if (response.ok) {
        $("drainage-review").href=url;
        $("drainage-review").hidden=false;
      }
    }).catch(()=>{});
  }
  $("canopy").hidden = !trees.length;
  const stand=prepared ? minamiCount(scene) : 0;
  $("stand-switch").hidden=!stand;
  $("inset").checked=params.get("map")!=="0";
  $("mapBox").hidden = !$("inset").checked;
  $("drains").hidden = $("traceNote").hidden = !gutters.length;
  $("gutters").checked = params.has("gutters") ? params.get("gutters") !== "0" : !prepared;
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
  if (raster) $("limits").textContent = model.limits;
  if (prepared) $("limits").textContent="Prepared scenery in WebGL. The road, plaza models, retaining walls and regional relief follow the private build. Lighting, vegetation and surface materials are approximations. In-game performance and collision need a drive.";
  if (civil) $("limits").textContent="Left shows the Build 43 preview. Right shows revised wall caps, linework, asphalt, signs and road numerals. These are visual estimates. The driving surface, timing and installed build are unchanged.";
  if (booths) $("limits").textContent+=" The selected gates also show revised roofs and estimated cabins. "+
    (civil.wing ? "The revised Hakone exit cap follows the measured rise. The island noses and collision stay unchanged." :
      "Both views retain the original kerbs and island noses.");
  if (prepared && scene.cover?.length) $("limits").textContent+=" The canopy toggle includes "+fmt(scene.cover.length)+" low plant stand-ins.";
  if (stand) $("limits").textContent+=" Minami hillside hides or shows "+stand+" estimated trees and their local preview shadows. Costs always describe the complete package.";
  if (!available && params.get("layer")==="stage") $("limits").textContent="No matching scenery export yet. "+$("limits").textContent;
  slider.max = span;
  let preset = "lane", drawing, animation, lastTime, drag;
  const fixed=inspectionCameras(model,prepared);
  if (civil && !booths) fixed.stop={name:"Stop sign",guide:4972,height:1.65,lateral:-12,yaw:47.9,pitch:8,fov:32};
  if (signs) Object.assign(fixed,civil.signs);
  const cameras = {
    lane: {height:1.4,lateral:-1.45,yaw:0,pitch:-6,fov:81},
    high: {height:17,lateral:0,yaw:0,pitch:-82,fov:86},
    back: {height:1.5,lateral:-1.45,yaw:180,pitch:-6,fov:82},
    ...fixed
  };
  if (raster) {
    cameras.lane.lateral = cameras.back.lateral = 0;
    cameras.hills = {height:55,lateral:0,yaw:0,pitch:-32,fov:78};
  }
  const options = {...cameras.lane, grade:[1,1,1,0], trees:!!trees.length, rail:true, distance:0};
  if (surfaceStudy) {
    const {measures:m,flagged}=surfaceStudy.report;
    $("divider-study").hidden=false;
    const note=m.displayed_m2.toFixed(2)+" m² follow the existing ground. "+
      m.apron_preserved_m2.toFixed(2)+" m² of paving stay intact. The trial leaves 788–791 m open. "+
      "The 52 cm strip and marker removal are proposals. The original package stays unchanged." +
      (flagged.length?" Check the edge estimates at "+flagged.join(" and ")+" m.":"");
    $("paving-mode").hidden=!surfaceStudy.paving;
    const mode=params.get("paving");
    $("paving").value=surfaceStudy.paving && ["material","strict","clip"].includes(mode)?mode:"hold";
    $("divider").checked=params.get("proposal")!=="0";
    const show=()=>{
      options.proposal=$("divider").checked;
      $("paving").disabled=!options.proposal;
      options.paving=options.proposal?$("paving").value:"hold";
      const extras={
        hold:"",
        clip:"21.81 m² reuse the apron material. After trimming the 13 faces, the new patch overlaps neither road edge.",
        strict:"16.47 m² reuse the apron material where both road edges are clear. The excluded triangles leave gaps.",
        material:"21.83 m² reuse the apron material. Thirteen faces overlap the collision edge by 0.0078 m² in plan."
      };
      $("divider-note").textContent=options.proposal?extras[options.paving]+" "+note:
        "Original placement. The generic kerb and its post follow the right road edge. Check the box to try the surveyed crest.";
      $("mode").textContent=options.proposal?"Divider study · "+against.label:against.label+" · Original";
    };
    $("paving").onchange=$("divider").onchange=()=>{show();refresh();};
    show();
  }
  function currentQuery() {
    const q=new URLSearchParams({project,s:options.distance.toFixed(4),view:preset});
    if (against.number) q.set("vs",against.number);
    if (stand && options.hideMinami) q.set("stand",0);
    if (options.paintSplit) q.set("prior",Math.round(100*options.paintSplit));
    if (options.yaw!==cameras[preset].yaw) q.set("yaw",options.yaw.toFixed(2));
    if (options.pitch!==cameras[preset].pitch) q.set("pitch",options.pitch.toFixed(2));
    for (const id of ["trees","rails","inset"]) if (!$(id).checked) q.set(id==="inset"?"map":id,0);
    if ($("clear").checked) q.set("clear",1);
    if (gutters.length) q.set("gutters",+$("gutters").checked);
    return q;
  }
  function studyURL(selected=gate) {
    const url=new URL(location.href);
    url.search=currentQuery().toString();
    if (prepared) url.searchParams.set("layer",reference?"reference":"stage");
    if (tolls) url.searchParams.set("tolls",+options.pavedTolls);
    if (civil) {
      url.searchParams.set("study",booths?"booths":signs?"signs":"civil");
      if (booths) {
        url.searchParams.set("gate",selected);
        if (params.get("buildings")==="0") url.searchParams.set("buildings","0");
      }
      url.searchParams.set("split",Math.round(100*options.civilSplit));
    }
    return url;
  }
  function updateViews() {
    if (!available) return;
    const here="?"+currentQuery();
    switcher.href=here+(prepared ? "" : "&layer=stage");
    $("reference-view").href=here+"&layer="+(reference ? "stage" : "reference");
  }
  function setPreset(name) {
    preset = name;
    const {height,lateral,yaw,pitch,fov}=cameras[name];
    Object.assign(options,{height,lateral,yaw,pitch,fov});
    for (const b of document.querySelectorAll("[data-preset]")) b.setAttribute("aria-pressed",String(name === b.dataset.preset));
  }
  function look(name) {
    setPreset(name);
    seek(fixed[name] ? stripeAt(path,fixed[name].guide) : options.distance);
  }
  function seek(value) {
    const s = clamp(value,0,span);
    if (!atAnchor(cameras[preset],path,s)) setPreset("lane");
    const row = sample(path,s);
    const [,,,z,width,grade,bank,guide] = row;
    options.distance = s;
    if (linked && (preset==="lane" || preset==="back")) options.lateral=laneOffset(model.single_lane,guide,width);
    slider.value = s;
    $("location").textContent = linked ? "Guide "+fmt(guide)+" m" : fmt(s)+" / "+fmt(span)+" m";
    $("live").textContent = (clock?.label(guide) || fmt(s)+" m")+" · "+percent(grade);
    $("guide").textContent = fmt(guide)+" m";
    if (civil) {
      if (signs) {
        const inactive=booths && !civil.wing && (preset==="hakoneWing" || preset==="exitKerb");
        const note=inactive ? (gate==="none" || gate==="minami" ?
          "Select the revised Hakone gate to compare the wing and exit kerb." :
          "This local preview has the earlier Hakone floor and kerb.") : civil.signs[preset]?.note || (booths ?
          "Select an approach or cabin to inspect the gates. Switch the two models independently." :
          "Choose a sign to inspect its approach. These positions are visual estimates.");
        if ($("sign-note").textContent!==note) $("sign-note").textContent=note;
      }
      const frame=civil.nearbyFrame(guide);
      const photo=$("civil-photo");
      if (photo.dataset.frame!==String(frame)) {
        photo.dataset.frame=frame;
        photo.textContent=frame ? "Nearby photo "+frame+" ↗" : "Morning drive ↗";
        photo.href="drive-frames.html?run=morning43"+(frame?"#"+frame:"");
      }
    }
    $("height").textContent = (z+model.origin[2]).toFixed(1)+" m";
    $("width").textContent = width.toFixed(2)+" m";
    $("grade").textContent = percent(grade);
    $("bank").textContent = percent(bank);
    $("overview").href = "skylines.html?section="+project+"&m="+guide.toFixed(2);
    updateViews();
    $("widthLink").href = raster ? "geotiff.html?project="+project+"&m="+s.toFixed(2) : reviews+"width.html?s="+s.toFixed(2);
    $("notes").href = reviews+"sections.html?s="+s.toFixed(2);
    $("spot").setAttribute("cx", plan(row)[0]);
    $("spot").setAttribute("cy", plan(row)[1]);
    const marks = warnings.filter(([a,b]) => s>=a-.25 && s<=b+.25).map(w=>w[2]);
    if (fixed[preset]) marks.unshift(fixed[preset].name+" · Measurements refer to the through road");
    const drop = rightDropAt(model, guide);
    $("right-drop").hidden = !drop;
    if (drop) marks.push("Check the right shoulder at guide 9,929–9,954 m");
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
  $("right-drop").onclick = pause;
  $("play").onclick = () => {
    if (animation) return pause();
    if (options.distance >= span) seek(0);
    lastTime = performance.now();
    $("play").textContent = "Ⅱ Pause";
    animation = requestAnimationFrame(tick);
  };
  const jump = s => { pause(); seek(s); };
  if (raster) {
    model.timing.forEach((s,i) => {
      const button = document.createElement("button");
      button.textContent = ["Start", "Split 1", "Split 2", "Finish"][i]+" · "+fmt(s)+" m";
      button.onclick = () => jump(s);
      $("landings").append(button);
    });
    if (warnings.length) {
      const next = document.createElement("button");
      next.textContent = "Next bridge →";
      next.onclick = () => {
        const [a,b] = warnings.find(([a]) => a > options.distance) ?? warnings[0];
        jump((a+b)/2);
      };
      $("landings").nextElementSibling.append(next);
    }
  }
  if (clock) {
    const input=$("km"), form=$("timed-jump");
    input.max=clock.finishKm.toFixed(3);
    input.placeholder="0–"+input.max;
    const go=km=>{
      const guide=clock.guideAtKm(km);
      if(guide===null)return;
      jump(stripeAt(path,guide));
      input.value=km.toFixed(3);
    };
    form.onsubmit=e=>{ e.preventDefault(); go(input.valueAsNumber); };
    $("timed-start").onclick=()=>go(0);
    $("timed-end").onclick=()=>go(clock.finishKm);
    form.hidden=false;
  }
  function inspect(run) {
    $("gutters").checked = true;
    look("high");
    jump(run.samples[0][0]);
  }
  const refresh=()=>{ updateViews(); drawing?.(options); };
  if (tolls) {
    $("toll-study").hidden=false;
    const toggle=$("paved-tolls");
    toggle.checked=params.has("tolls") ? params.get("tolls")==="1" : !reference;
    const show=()=>{
      options.pavedTolls=toggle.checked;
      $("toll-note").textContent=toggle.checked ?
        (civil?.wing ? "Both views pave the islands. The revised view also paves the Hakone wing." :
          "Preview only · Pavement around both booths. Original lane and kerbs.") :
        (civil?.wing ? "Grass under the right wing. The revised exit kerb stays in place." :
          "Original surface · Grass shows between the kerbs and pavement.");
    };
    toggle.onchange=()=>{show();refresh();};
    show();
    for (const [id,m] of [["hakone-toll",730],["minami-toll",12920]]) {
      $(id).onclick=()=>{setPreset("lane");jump(stripeAt(path,m));};
    }
  }
  function showCanopy(){
    $("stand").disabled=!options.trees;
    if(forest){
      $("paint-study").hidden=!options.trees;
      $("pigment-line").hidden=!options.trees || options.forestSplit===0 || options.forestSplit===1;
    }
  }
  if (civil || forest || (prepared && scene.lining_review)) {
    const control=$("paint-split");
    if (civil) {
      $("civil-study").hidden=false;
      $("civil-controls").append($("paint-study"));
      $("pigment-name").textContent="Compare";
      control.setAttribute("aria-label","Build 43 on the left, road study on the right");
      $("paint-prior").textContent="Build 43";
      $("paint-new").textContent="Road study";
      if (signs) {
        $("civil-title").textContent=booths ? "Toll booths" : "Route signs";
        $("sign-note").hidden=false;
        $("paint-new").textContent=booths && gate!=="none" ? "Road + booths" : "Road + signs";
        control.setAttribute("aria-label",booths ? "Build 43 on the left, selected toll models on the right" :
          "Build 43 on the left, road and signs on the right");
      }
      if (booths) {
        const row=document.createElement("div"), title=document.createElement("strong");
        row.className="line";
        title.textContent="Revised gates";
        const switches=document.createElement("div");
        switches.className="buttons";
        switches.append(title);
        for (const [key,name] of [["hakone","Hakone"],["minami","Minami"]]) {
          const label=document.createElement("label"), box=document.createElement("input");
          box.type="checkbox";
          box.id="gate-"+key;
          box.checked=gate==="both" || gate===key;
          box.onchange=()=>{
            pause();
            const selected=gateSelection($("gate-hakone").checked,$("gate-minami").checked);
            location.assign(studyURL(selected));
          };
          label.append(box,name);
          switches.append(label);
        }
        if (gate!=="none" && (civil.neighbours || params.get("buildings")==="0")) {
          const label=document.createElement("label"), box=document.createElement("input");
          box.type="checkbox";
          box.id="gate-buildings";
          box.checked=civil.neighbours;
          box.onchange=()=>{
            pause();
            const url=studyURL();
            url.searchParams.set("buildings",box.checked?"1":"0");
            location.assign(url);
          };
          label.append(box,"Buildings and lettering");
          switches.append(label);
        }
        const hint=document.createElement("small");
        hint.textContent="Each switch reloads this view. Clear both gates to keep just the road and sign changes.";
        row.append(switches,hint);
        $("civil-controls").prepend(row);
      }
      for (const [label,m,yaw,pitch] of signs ? [] : civil.study.views) {
        const button=document.createElement("button");
        button.textContent=label;
        button.title="Guide "+m+" m";
        button.onclick=()=>{
          setPreset("lane");
          Object.assign(options,{yaw,pitch});
          jump(stripeAt(path,m));
        };
        $("civil-views").append(button);
      }
    }
    if(forest){
      $("pigment-name").textContent="Distant forest";
      control.setAttribute("aria-label","Earlier forest on the left");
      $("paint-prior").textContent="Build "+forest.numbers[0];
      $("paint-new").textContent="Build "+forest.numbers[1];
    }
    const show=()=>{
      const pct=control.valueAsNumber;
      if (civil) options.civilSplit=pct/100;
      else if (forest) options.forestSplit=pct/100;
      else options.paintSplit=pct/100;
      $("pigment-line").hidden=pct===0 || pct===100;
      $("pigment-line").style.left=pct+"%";
      $("paint-result").textContent=civil ?
        (pct===100?"Original":pct===0?"Revised":"Original "+pct+"% · Revised "+(100-pct)+"%") : forest ?
        (pct===100?"Original forest":pct===0?"Muted forest":"Original "+pct+"% · Muted "+(100-pct)+"%") :
        pct===100 ? "Earlier flat colour" : pct===0 ?
        "Textured · 2 m repeat" : "Earlier "+pct+"% · New "+(100-pct)+"%";
    };
    $("paint-study").hidden=false;
    const split=civil ? params.get("split")??0 : forest ? params.get("forest")??65 : params.get("prior");
    control.value=String(clamp(Number(split)||0,0,100));
    control.oninput=()=>{show();refresh();};
    $("paint-prior").onclick=()=>{control.value=100;control.oninput();};
    $("paint-new").onclick=()=>{control.value=0;control.oninput();};
    show();
  }
  $("gutters").onchange = refresh;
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
  options.hideMinami=!!stand && params.get("stand")==="0";
  $("stand").checked=!options.hideMinami;
  $("stand").onchange=e=>{options.hideMinami=!e.target.checked; refresh();};
  $("trees").onchange = e => {
    options.trees=e.target.checked;
    showCanopy();
    refresh();
  };
  $("rails").onchange = e => {options.rail=e.target.checked; refresh();};
  $("clear").onchange = e => {options.grade[2]=e.target.checked ? .38 : 1; refresh();};
  $("inset").onchange = e => {$("mapBox").hidden=!e.target.checked; refresh();};
  $("copy").onclick = async () => {
    const url=studyURL();
    if (forest) {
      url.searchParams.set("study","forest");
      url.searchParams.set("forest",Math.round(100*options.forestSplit));
    }
    if (surfaceStudy) {
      url.searchParams.set("study","divider");
      url.searchParams.set("proposal",+options.proposal);
      if (surfaceStudy.paving) url.searchParams.set("paving",$("paving").value);
    }
    try {
      await navigator.clipboard.writeText(url.href);
      $("copy").textContent="Copied";
      setTimeout(()=>{$("copy").textContent="Copy link";},1500);
    } catch { window.prompt("Copy this survey link",url.href); }
  };
  $("expand").onclick = () => document.fullscreenElement ? document.exitFullscreen() : $("screen").requestFullscreen();
  document.onkeydown = e => {
    if (e.target.closest("select,button,a,input[type=number],input[type=checkbox]") || e.altKey || e.ctrlKey || e.metaKey) return;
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
    refresh();
  };
  canvas.ondblclick = () => look(preset);
  if (Object.hasOwn(cameras, params.get("view"))) setPreset(params.get("view"));
  else if (booths && !params.has("m") && !params.has("s")) setPreset(gate==="minami"?"southForward":"hakoneSign");
  Object.assign(options,reviewCamera(params,cameras[preset]));
  $("trees").checked=options.trees;
  showCanopy();
  $("rails").checked=options.rail;
  $("clear").checked=options.grade[2]<1;
  if (linked) {
    for (const [name,m] of [["Nagao",0],["Hakone toll",700],["Kojiri",4915],["Shakushi",9980],["South toll",12890],["Exit",13950]]) {
      const button=document.createElement("button");
      button.textContent=name;
      button.onclick=()=>jump(stripeAt(path,m));
      $("landings").append(button);
    }
    for (const [id,view] of Object.entries(fixed)) {
      const button=document.createElement("button");
      button.textContent=view.name;
      if (booths && civil.signs[id]) {
        button.dataset.preset=id;
        button.setAttribute("aria-pressed",String(preset===id));
      }
      button.onclick=()=>{ pause(); look(id); };
      $(id==="stop" || civil?.signs?.[id] ? "civil-views" : "landings").append(button);
    }
    $("limits").textContent += " The continuous road follows one proposed southbound channel. Covered toll lanes use interpolated heights.";
  }
  const start=linked && params.has("m") ? stripeAt(path,Number(params.get("m"))||0) : Number(params.get("s")) || 0;
  seek(fixed[preset] ? stripeAt(path,fixed[preset].guide) : start);
  const render = await stageRenderer(canvas,prepared ? {...scene,path} : model,prepared ? stageDir : ride,message,{surfaceStudy,forest,tolls,civil});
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
