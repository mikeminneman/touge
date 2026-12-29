import {clamp, closest, railAt, trackMatch} from "./stage-model.mjs";
import {stageRenderer} from "./stage-render.js";

const $ = id=>document.getElementById(id);
const all = q=>[...document.querySelectorAll(q)];
const params = new URLSearchParams(location.search);
const base = "generated/stage-preview/";
const number = i=>String(i+1).padStart(2,"0");
const pct = (a,b)=>100*a/b+"%";
const local = async path=>{
  const r=await fetch(path,{cache:"no-cache"});
  if (!r.ok) throw Error("Missing local review. See docs/STAGE_PREVIEW.md.");
  return r.json();
};
function imageURL(s) {
  if (!/^generated\/drive\d+\/\d+\.(png|jpg)$/i.test(s.src)) throw Error("Invalid capture");
  return s.src;
}

let drawn, model, current, old, coverage, mode, loading, updateFrame, riding, drag;
let shot=0;
const options={distance:153,height:1.32,lateral:0,yaw:0,pitch:-3,fov:80,rail:true,trees:true,slim:false,amber:false,grade:[1,1,1,0]};
const cameras = {
  driver:[1.32,0,0,-6,80],high:[16,0,0,-28,83],right:[1.65,1.3,31,-10,73],
};
const slider=$("distance"), canvas=$("canvas");
const warning=msg=>{$("message").textContent=msg;$("message").hidden=false;};
const press=(sel, value)=>all("[data-"+sel+"]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset[sel]===value)));
function render() {
  if (updateFrame || !drawn || $("model").hidden) return;
  updateFrame=requestAnimationFrame(()=>{updateFrame=null; drawn(options);});
}
async function loadStage(){
  if (loading || !model) return;
  loading=true;
  try {
    drawn=await stageRenderer(canvas,model,base,warning);
    $("message").hidden=true; $("play").disabled=false;
    render();
  } catch(e) {warning(e.message);}
}

function cameraPreset(name) {
  [options.height,options.lateral,options.yaw,options.pitch,options.fov]=cameras[name];
  press("camera",name); render();
}
function setGrade(preset) {
  const sliders=["light","colour","haze","violet"];
  const values={original:[100,100,100,0],cool:[82,55,125,0],
    slate:[88,15,110,0],violet:[88,15,110,48]}[preset];
  options.grade=sliders.map((name,i)=>{
    const s=$(name);
    if (values) s.value=values[i];
    s.nextElementSibling.value=s.value+"%";
    return Number(s.value)/100;
  });
  press("grade",preset);
  const labels={original:"Source texture",cool:"Muted hills",slate:"Slate · 15% colour",violet:"Violet · 15% colour"};
  $("renderLabel").textContent="3D preview · "+(labels[preset]||"Custom hills");
  render();
}
function pause(){
  if (riding) cancelAnimationFrame(riding);
  riding=null; $("play").textContent="▶ Ride";
}
function move(distance) {
  options.distance=clamp(distance,+slider.min,+slider.max);
  slider.value=options.distance;
  $("location").value=options.distance.toFixed(1)+" m";
  $("railstate").textContent=coverage?railAt(coverage,options.distance):"";
  all("[data-m]").forEach(b=>b.setAttribute("aria-pressed",String(Math.abs(options.distance-b.dataset.m)<.55)));
  render();
}
function jump(d) {
  pause(); cameraPreset(d===350?"right":"driver");
  if(d===411) options.yaw=30;
  if(d===350){options.yaw=18;options.pitch=-6;options.fov=55;press("camera","");}
  if(d===411) press("camera","");
  move(d);
}
function track(full=false) {
  const length=model?.length ?? current?.coverage.length;
  const low=full?model.path[0][0]:0, high=full?model.path.at(-1)[0]:length;
  slider.min=low.toFixed(1); slider.max=high.toFixed(1);
  $("begin").textContent=full?low.toFixed(1)+" m · Approach":"0 m";
  $("end").textContent=high.toFixed(1)+(full?" m · Runoff":" m");
  $("railbar").replaceChildren();
  if(full) {
    for(const [a,b] of [[low,0],[length,high]]){
      const strip=document.createElement("span");
      strip.className="outside";strip.style.left=pct(a-low,high-low);
      strip.style.width=pct(b-a,high-low);
      $("railbar").append(strip);
    }
  }
  $("key").hidden=!coverage;
  for(const s of coverage?.spans||[]) {
    const part=document.createElement("span");
    if(s.method==="raised_return_continuation") part.className="inferred";
    part.style.left=pct(s.from-low,high-low);part.style.width=pct(s.to-s.from,high-low);
    $("railbar").append(part);
  }
}
function captureLabel(title, idx, s) {
  return title+" · "+number(idx)+" · "+s.timer+(Number.isFinite(s.timed_m)?" · ~"+s.timed_m+" m":" · untimed");
}
function reference() {
  const s=current.shots[shot];
  const automatic=$("older").value==="auto";
  const idx=automatic ? closest(old.shots,s.timed_m) : +$("older").value;
  const other=old.shots[idx];
  $("prior").hidden=mode!=="drives"||!other;
  if(!other) {
    $("pair").textContent=Number.isFinite(s.timed_m)?"No prior capture within 20 m · select a frame manually":"Timer stopped · select a reference by landmarks";
    return;
  }
  $("before").src=imageURL(other); $("before").alt=other.note;
  $("oldlabel").textContent=captureLabel(old.title,idx,other);
  $("pair").textContent=[other,s].every(r=>Number.isFinite(r.timed_m))
    ? (automatic?"Nearest HUD position":"Manual pair")+" · ~"+Math.abs(s.timed_m-other.timed_m)+" m apart"
    : "Manual pair · unreliable position";
}
function select(i) {
  pause();
  shot=(i+current.shots.length)%current.shots.length;
  const s=current.shots[shot], valid=Number.isFinite(s.timed_m);
  $("after").src=imageURL(s); $("after").alt=s.note;
  $("newlabel").textContent=captureLabel(current.title,shot,s);
  $("note").textContent=s.note;
  $("number").textContent=number(shot)+" / "+current.shots.length;
  const buttons=all("#strip button");
  buttons.forEach((b,i)=>b.toggleAttribute("aria-current",i===shot));
  $("strip").scrollLeft=buttons[shot].offsetLeft-($("strip").clientWidth-buttons[shot].offsetWidth)/2;
  $("older").value="auto";
  if (mode==="drives") reference();
  if (mode==="match") {
    $("pair").textContent=valid?"Approximate HUD station · centreline camera":"No reliable position after the finish";
    $("model").hidden=!valid;
    $("panel").hidden=!valid;
    if (valid) {cameraPreset("driver");loadStage();}
  }
  $("travel").hidden=!valid;
  if(valid) move(s.timed_m);
}

function view(next) {
  pause();
  mode=next; document.body.dataset.view=mode; press("view",mode);
  const pair=mode==="drives", interactive=mode==="stage";
  $("current").hidden=$("gallery").hidden=interactive;
  $("prior").hidden=!pair;
  $("model").hidden=$("panel").hidden=pair;
  $("report").hidden=$("comparison").hidden=!pair;
  $("fullLabel").hidden=$("play").hidden=$("stops").hidden=!interactive;
  track(interactive && $("full").checked);
  slider.disabled=!interactive;
  $("travel").hidden=false;
  if (interactive) {
    loadStage();
    if(current && !Number.isFinite(current.shots[shot].timed_m)) move(model.length);
  }
  else select(shot);
  render();
}
function setupPhotos() {
  if (!current) return;
  current.shots.forEach((s,i)=>{
    const b=document.createElement("button"), img=new Image(), label=document.createElement("span");
    img.alt=""; img.src=imageURL(s);
    b.setAttribute("aria-label",captureLabel(current.title,i,s));
    label.textContent=number(i); b.append(img,label); b.onclick=()=>select(i);
    $("strip").append(b);
  });
  if (old) {
    $("older").add(new Option("Nearest position","auto"));
    old.shots.forEach((s,i)=>$("older").add(new Option(number(i)+" · "+s.timer,String(i))));
    $("comparisonStats").textContent="Right-side coverage between the timing gates rose from "+old.coverage.percent+"% to "+current.coverage.percent+"%. The longest opening shrank from "+old.coverage.longest+" m to "+current.coverage.longest+" m. These figures measure placement. Rails have no collision.";
  }
  $("older").onchange=reference;
  $("prev").onclick=()=>select(shot-1);
  $("next").onclick=()=>select(shot+1);
  $("sample").onclick=()=>{select(4);$("screen").scrollIntoView({block:"nearest"});};
}

function controls() {
  all("[data-view]").forEach(b=>b.onclick=()=>view(b.dataset.view));
  all("[data-m]").forEach(b=>b.onclick=()=>jump(+b.dataset.m));
  all("[data-camera]").forEach(b=>b.onclick=()=>cameraPreset(b.dataset.camera));
  all("[data-grade]").forEach(b=>b.onclick=()=>setGrade(b.dataset.grade));
  for (const name of ["light","colour","haze","violet"]) $(name).oninput=()=>setGrade("custom");
  for (const name of ["trees","rail","slim","amber"]) $(name).onchange=()=>{options[name]=$(name).checked;render();};
  $("full").onchange=()=>{pause();track($("full").checked);move(options.distance);};
  slider.oninput=()=>{pause();move(+slider.value);};
  $("play").disabled=true;
  $("play").onclick=()=>{
    if(riding) {pause();return;}
    if(options.distance>=+slider.max-.01) move(+slider.min);
    let last=performance.now();
    function run(now) {
      move(options.distance+Math.min(.15,(now-last)/1000)*14);
      last=now;
      if(options.distance>=+slider.max) pause();
      else riding=requestAnimationFrame(run);
    }
    $("play").textContent="Ⅱ Pause"; riding=requestAnimationFrame(run);
  };
  document.addEventListener("visibilitychange",()=>{if(document.hidden) pause();});
  document.addEventListener("keydown",e=>{
    if (e.altKey||e.metaKey||e.ctrlKey||e.target.matches("select,input")||!["ArrowRight","ArrowLeft"].includes(e.key))return;
    e.preventDefault();pause();
    const step=e.key==="ArrowRight"?1:-1;
    if (mode==="stage") move(options.distance+step*(e.shiftKey?10:1));
    else select(shot+step);
  });
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,options.yaw,options.pitch];};
  canvas.onpointermove=e=>{
    if(!drag)return;
    options.yaw=drag[2]-(e.clientX-drag[0])*options.fov/canvas.clientWidth;
    options.pitch=clamp(drag[3]+(e.clientY-drag[1])*options.fov/canvas.clientWidth,-80,65);
    press("camera","");render();
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.addEventListener("wheel",e=>{e.preventDefault();options.fov=clamp(options.fov+Math.sign(e.deltaY)*4,30,110);render();},{passive:false});
  canvas.ondblclick=()=>cameraPreset("driver");
  canvas.addEventListener("webglcontextlost",()=>{pause();warning("Graphics context lost. Reload the page to resume.");});
  $("save").onclick=async()=>{
    pause();
    const url=new URL(location.pathname,location.origin);
    url.searchParams.set("m",options.distance.toFixed(1));
    url.searchParams.set("grade","custom");
    if ($("full").checked) url.searchParams.set("full",1);
    for (const id of ["light","colour","haze","violet"]) url.searchParams.set(id,$(id).value);
    for (const id of ["slim","amber","trees","rail"]) url.searchParams.set(id,+options[id]);
    for (const key of ["height","yaw","pitch","lateral","fov"]) url.searchParams.set(key,options[key].toFixed(3));
    try {
      await navigator.clipboard.writeText(url.href);
      $("save").textContent="Copied ✓";
      setTimeout(()=>$("save").textContent="Copy preview link",1800);
    } catch { window.prompt("Copy this local preview link",url.href); }
  };
  $("expand").onclick=()=>document.fullscreenElement?document.exitFullscreen():$("screen").requestFullscreen();
  new ResizeObserver(render).observe(canvas);
}

async function start() {
  [model,current,old,coverage]=await Promise.all([
    local(base+"index.json"),local("generated/drive04/review.json"),
    local("generated/drive-review.json"),local("generated/roadside-review.json")
  ].map(p=>p.catch(()=>null)));
  if (!model && !current) throw Error("No local stage or screenshots. See docs/STAGE_PREVIEW.md.");
  if(current && !trackMatch(current,old)) old=null;
  const aligned=current && model && trackMatch(current,model);
  if(model && coverage && (coverage.summary.scenery_sha256!==model.hashes["scenery.geojson"] ||
     !trackMatch(coverage,model))) coverage=null;
  coverage=coverage?.coverage ?? (aligned || !model ? current?.coverage : null);
  const available={stage:!!model,match:!!aligned,drives:!!old&&!!current};
  if(!Object.values(available).some(Boolean)) throw Error("Missing compatible review. See docs/STAGE_PREVIEW.md.");
  all("[data-view]").forEach(b=>b.disabled=!available[b.dataset.view]);
  setupPhotos(); controls();
  $("amber").disabled=!model?.centre_paint;
  if(params.get("trial")==="1"){
    $("amber").checked=options.amber=!!model?.centre_paint;
    $("slim").checked=options.slim=true;
  }
  if (current) shot=clamp((parseInt(params.get("shot"),10)||5)-1,0,current.shots.length-1);
  const desired=params.get("view");
  const grade=params.get("grade");
  setGrade(["cool","slate","violet"].includes(grade)?grade:"original");
  if (grade==="custom"){
    for (const id of ["light","colour","haze","violet"]) {
      if (params.has(id) && Number.isFinite(Number(params.get(id)))) $(id).value=params.get(id);
    }
    setGrade("custom");
  }
  for (const id of ["slim","amber","trees","rail"]) {
    if (params.has(id) && !$(id).disabled) $(id).checked=options[id]=params.get(id)==="1";
  }
  const m=Number(params.get("m")??153);
  $("full").checked=Boolean(model&&(m<0 || m>model.length+.1 || params.get("full")==="1"));
  track($("full").checked);
  jump(Number.isFinite(m)?m:153);
  view(Object.hasOwn(available,desired)&&available[desired]?desired:model?"stage":"drives");
  if(mode==="stage" && params.has("yaw")){
    for(const [key,min,max] of [["height",.4,100],["yaw",-3600,3600],["pitch",-80,65],["lateral",-10,10],["fov",30,110]]){
      const raw=Number(params.get(key));
      if(params.has(key) && Number.isFinite(raw)) options[key]=clamp(raw,min,max);
    }
    press("camera","");render();
  }
}
start().catch(e=>warning(e.message));
