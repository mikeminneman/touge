import {stageRenderer} from "./stage-render.js";
import {bindings, layers, selection, sequence, stops, summary, versions} from "./visual-model.mjs";

const $=id=>document.getElementById(id);
const canvas=document.querySelector("canvas");
const params=new URLSearchParams(location.search);
const edition=params.get("set") || "v1";
const dir="generated/visual/"+edition+"/";
const state=selection(params);
const camera={height:1.32, lateral:0, yaw:0, pitch:-3, fov:80, rail:true, trees:true, amber:false, grade:[1,1,1,0]};
const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
const mib=b=>(b/1048576).toFixed(2);
const say=msg=>{$("message").hidden=false; $("message").textContent=msg;};
const controls=()=>document.querySelectorAll("main button,nav button,select,input");
function lock(active) {
  for(const el of controls()) el.disabled=active||lost;
}
let cost, draw, riding, original=false, profiling=false, reviewed=false, lost=false;
function choose(version,layer) {
  return bindings(cost[version].overrides,layer);
}
function render() {
  if (!draw || profiling || lost) return;
  const {distance,cm,layer}=state;
  const version=original ? "source" : state.version;
  draw({...camera,distance,markerScale:original?1:cm/30,overrides:choose(version,layer)});
  $("location").value=distance.toFixed(1)+" m";
  $("metres").value=distance;
  const trial=original||cm===30 ? "" : " · "+cm+" cm trial";
  const subset=version==="source"||layer==="both" ? "" : " · "+(layer==="ridge"?"ridge only":"wall only");
  $("caption").textContent=versions[version]+subset+trial+" · WebGL";
  for(const el of document.querySelectorAll("[data-m]"))
    el.setAttribute("aria-pressed",Math.abs(+el.dataset.m-distance)<.5);
}
function update() {
  const {version,layer,cm}=state;
  for(const el of document.querySelectorAll("[data-version]"))
    el.setAttribute("aria-pressed",el.dataset.version===version);
  for(const row of $("rows").rows) row.classList.toggle("current",row.dataset.key===version);
  $("layer").value=layer;
  $("width").value=cm;
  const focus=layer==="ridge" ? "Compare the olive verge with the blue-grey summit. The wall is unchanged." :
    layer==="walls" ? "Look for distinct joints and drain holes at the grid. The ridge is unchanged." : "";
  $("verdict").textContent=(!reviewed ? versions[version]+" · Compare the same bend and wall at speed." :
    version!=="source" && focus ? focus : {
    source:"Pilot 04 · Look for the green twin summit, bright wall grain and broad white markers.",
    lean:"Lean · My pick for the next drive. The summit is cooler, the joints still read and the package saves 2.13 MiB.",
    balanced:"Balanced · Full-size maps sharpen the wall up close. I saw little gain on the move.",
  }[version]);
  $("note").textContent=(cm!==30?"Marker width is a browser trial only. ":"")+
    (layer!=="both"?"The table covers both materials together. ":"")+
    "WebGL approximates the light, trees, asphalt and grass. The ACR drive is pending.";
  render();
  link();
}
function link() {
  const p=new URLSearchParams({set:edition,v:state.version,m:state.distance.toFixed(1),layer:state.layer,cm:state.cm});
  $("share").href="?"+p;
}
function stop() {
  cancelAnimationFrame(riding);
  riding=null;
  $("play").textContent="▶ Ride";
  link();
}
function ride() {
  if(riding) return stop();
  if(state.distance>=620) state.distance=0;
  let previous=performance.now();
  function tick(now){
    state.distance=Math.min(620,state.distance+Math.max(0,Math.min(100,now-previous))*.014);
    previous=now;
    render();
    if(state.distance>=620) stop();
    else riding=requestAnimationFrame(tick);
  }
  $("play").textContent="Ⅱ Pause";
  riding=requestAnimationFrame(tick);
}

function wire() {
  for(const [m,name] of stops) {
    const el=document.createElement("button");
    el.dataset.m=m;
    el.textContent=m+" · "+name;
    el.onclick=()=>{stop();state.distance=m;update();};
    $("stops").append(el);
  }
  $("metres").oninput=e=>{stop();state.distance=+e.target.value;render();link();};
  $("play").onclick=ride;
  $("share").onclick=()=>{stop();};
  for(const el of document.querySelectorAll("[data-version]"))
    el.onclick=()=>{state.version=el.dataset.version;update();};
  $("layer").onchange=e=>{if(layers.includes(e.target.value)) state.layer=e.target.value;update();};
  $("width").onchange=e=>{state.cm=+e.target.value;update();};
  $("expand").onclick=()=>document.fullscreenElement ? document.exitFullscreen() : $("screen").requestFullscreen();
  const hold=$("hold");
  const release=()=>{if(original){original=false;render();}};
  hold.onpointerdown=e=>{hold.setPointerCapture(e.pointerId);original=true;render();};
  hold.onlostpointercapture=release;
  hold.onkeydown=e=>{if(e.key===" "||e.key==="Enter"){original=true;render();}};
  hold.onkeyup=hold.onblur=release;
  window.addEventListener("blur",release);
  new ResizeObserver(render).observe(canvas);
  $("benchmark").onclick=profile;
}
function table() {
  const measured={
    source:["a5f37f80214f890a","16.7 / 17.1 ms"],
    lean:["56faa46961ea437c","16.7 / 17.0 ms"],
    balanced:["474e6e5b32f8969b","16.7 / 17.0 ms"],
  };
  reviewed=Object.entries(measured).every(([k,[prefix]])=>cost[k].stage_ucas_sha256.startsWith(prefix));
  $("record").hidden=!reviewed;
  for(const [key,name] of Object.entries(versions)){
    const data=cost[key], maps=data.textures, row=$("rows").insertRow();
    row.dataset.key=key;
    const width=name=>maps["render/touge_"+name+".dds"].width;
    const delta=data.package_bytes-cost.source.package_bytes;
    const payload=Object.values(maps).reduce((n,t)=>n+t.payload_bytes,0);
    for(const label of [name,mib(data.package_bytes)+" MiB",key==="source"?"—":(delta>0?"+":"")+mib(delta),
      mib(data.prepared_bytes),mib(payload),mib(data.preview_bytes),width("vista")+" / "+width("side_blocks"),
      reviewed ? measured[key][1] : "Run profile"])
      row.insertCell().textContent=label;
  }
  const b=cost.source.builder;
  $("detail").textContent="MiB per build. All seven packed BC1 mip chains checked. "+b.merged_triangles.toLocaleString()+
    " merged triangles · "+b.material_slots+" material slots · "+b.reference_instances+" references to "+b.reference_meshes+
    " meshes. WebGL files include geometry and decoded PNGs. ACR frame time and memory are unknown.";
  $("data").href=dir+"comparison.json";
}

async function profile(){
  stop();
  profiling=true;
  $("screen").classList.add("profiling");
  $("record").hidden=true;
  for(const row of $("rows").rows) row.cells[7].textContent="Measuring…";
  lock(true);
  const log=$("log"), results={};
  log.textContent="Version    p50    p95   >50 ms   worst   location\n";
  $("runs").open=true;
  let invalid=document.hidden;
  const visibility=()=>{if(document.hidden)invalid=true;};
  document.addEventListener("visibilitychange",visibility);
  try {
    for(const [i,key] of sequence().entries()){
      const config={...camera,overrides:choose(key,"both"),outputSize:[1280,720]};
      $("status").textContent="Pass "+(i+1)+" of 9 · "+versions[key]+" · Keep this tab visible";
      $("caption").textContent=$("status").textContent;
      for(let f=0;f<30;f++){
        await frame();
        draw({...config,distance:2*f});
      }
      const times=[];
      let last=await frame();
      for(let distance=0;distance<=620;distance+=2){
        if(invalid || canvas.getContext("webgl2").isContextLost() || !canvas.clientWidth)
          throw Error("View interrupted. Rerun with the road visible.");
        draw({...config,distance});
        const now=await frame();
        times.push(now-last);
        last=now;
      }
      const s=summary(times);
      (results[key]??=[]).push(...times);
      log.textContent += key.padEnd(10)+[s.median,s.p95,s.hitches,s.worst,s.station]
        .map(x=>x.toFixed(1).padStart(7)).join(" ")+" m\n";
    }
    for(const row of $("rows").rows){
      const s=summary(results[row.dataset.key]);
      row.cells[7].textContent=s.median.toFixed(1)+" / "+s.p95.toFixed(1)+" ms";
    }
    $("status").textContent="Complete · 933 intervals per version. See individual passes below.";
  } catch(e) {
    $("status").textContent=e.message;
    for(const row of $("rows").rows) row.cells[7].textContent="Interrupted";
  } finally {
    document.removeEventListener("visibilitychange",visibility);
    profiling=false;
    $("screen").classList.remove("profiling");
    lock(false);
    update();
  }
}
async function local(name) {
  const response=await fetch(dir+name);
  if(!response.ok) throw Error("Missing local comparison. Build the review set using docs/VISUAL.md.");
  return response.json();
}
async function start(){
  lock(true);
  if(!/^v[1-9][0-9]*$/.test(edition)) throw Error("Invalid local review version");
  const [model,report]=await Promise.all([local("index.json"),local("comparison.json")]);
  cost=report;
  table();
  const first=choose(state.version,state.layer);
  const meshes=model.meshes.map(m=>first[m.name]?{...m,texture:first[m.name]}:m);
  draw=await stageRenderer(canvas,{...model,meshes},dir,say);
  canvas.addEventListener("webglcontextlost",()=>{
    lost=true;
    stop();
    say("Graphics context lost. Reload to restart the comparison.");
    lock(true);
  });
  wire();
  update();
  $("message").hidden=true;
  await frame();await frame();
  const load=performance.now();
  const files=Object.keys(versions).flatMap(k=>Object.values(choose(k,"both")));
  await draw.preload(files);
  const stats=draw.fullScene;
  $("hardware").textContent="WebGL 2 · "+stats.calls+" draws · "+stats.triangles.toLocaleString()+
    " submitted triangles · "+stats.anisotropy+"× filtering · AA "+(stats.antialias?"on":"off")+
    " · Initial "+versions[state.version]+" view "+Math.round(load)+" ms · All maps ready "+Math.round(performance.now())+" ms";
  lock(false);
}
start().catch(e=>{say(e.message);lock(true);});
