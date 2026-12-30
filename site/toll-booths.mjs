import {clamp} from "./stage-model.mjs";
import {digest} from "./divider-model.mjs";
import {gates,rideLink,preset,presets,localMesh,checkFrame} from "./toll-booths-model.mjs";
import {studio} from "./toll-booths-render.mjs";
import {loadInscription} from "./toll-neighbours.mjs";

const byId=id=>document.getElementById(id);
const canvas=byId("canvas"), roof=byId("roof"), message=byId("message");
const folder=new URL("generated/projects/skyline/toll-models/",location.href);
const params=new URLSearchParams(location.search);
const initialView=Object.hasOwn(presets,params.get("view")) ? params.get("view") : "whole";
const stations=new Map(), textures=new Map();
let engine,index,selected,model,view,camera,custom=false,frame=0;
const metres=v=>v.toFixed(2)+" m";

async function localFile(file,hash){
  const url=new URL(file,folder);
  if(!url.href.startsWith(folder.href)) throw Error("Invalid model path.");
  const response=await fetch(url,{cache:"no-cache"});
  if(!response.ok) throw Error("The local toll study is missing "+file+".");
  const bytes=await response.arrayBuffer();
  if(await digest(bytes)!==hash) throw Error("The local model changed. Reload after generation.");
  return bytes;
}

async function atlas(spec){
  const bytes=await localFile(spec.texture,spec.texture_sha256);
  const bitmap=await createImageBitmap(new Blob([bytes]));
  try{return engine.texture(bitmap);}finally{bitmap.close();}
}

async function load(station){
  checkFrame(station);
  const meshes=await Promise.all(station.meshes.map(async spec=>{
    const id=spec.texture_sha256;
    if(!textures.has(id))textures.set(id,atlas(spec));
    const [texture,bytes]=await Promise.all([textures.get(id),spec.bytes??localFile(spec.file,spec.sha256)]);
    return {texture,group:spec.group,...localMesh(bytes,spec,station)};
  }));
  return engine.build(station,meshes);
}

function report(error){
  message.textContent=error.message;
  message.hidden=false;
}

function draw(){
  frame=0;
  if(!model||!camera||canvas.clientWidth===0||canvas.clientHeight===0)return;
  const ratio=Math.min(devicePixelRatio,2,2560/canvas.clientWidth,2048/canvas.clientHeight);
  const w=Math.round(canvas.clientWidth*ratio), h=Math.round(canvas.clientHeight*ratio);
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const {pixelsPerMetre}=engine.render(model,camera,roof.checked,roof.checked||view!=="cabin");
  byId("view-label").textContent=custom ? "Orbit" :
    (view==="plan"&&!roof.checked ? "Floor plan" : presets[view].label);
  const {forward,left}=model.station;
  const north=Math.atan2(left[1],forward[1])*180/Math.PI;
  byId("compass").querySelector("g").setAttribute("transform","rotate("+(180+camera.yaw-north)+")");
  byId("compass").removeAttribute("hidden");
  const scale=byId("scale");
  scale.hidden=!(camera.ortho&&camera.tilt===90);
  if(!scale.hidden){
    const size=[.1,.2,.5,1,2,5,10,20,50].find(n=>n*pixelsPerMetre>44)??50;
    scale.textContent=size+" m";
    scale.style.width=size*pixelsPerMetre+"px";
  }
  message.hidden=true;
}
function redraw(){
  if(!frame)frame=requestAnimationFrame(()=>{try{draw();}catch(error){report(error);}});
}
function pressed(attribute,value){
  for(const button of document.querySelectorAll("[data-"+attribute+"]"))
    button.setAttribute("aria-pressed",String(button.dataset[attribute]===value));
}
function remember(){
  const url=new URL(location.href);
  url.searchParams.set("gate",selected);
  url.searchParams.set("view",view);
  url.searchParams.set("roof",roof.checked?"1":"0");
  history.replaceState(null,"",url);
}
function fit(){
  if(model&&!custom&&canvas.clientWidth&&canvas.clientHeight)
    camera=preset(view,model.station,canvas.clientWidth/canvas.clientHeight,model.rows);
  redraw();
}
function chooseView(key,covered=key!=="cabin"){
  if(!model)return;
  view=key;custom=false;
  roof.checked=covered;
  byId("roof-label").textContent=key==="cabin" ? "Show roof and frame" : "Show roof";
  pressed("view",key);
  remember();
  fit();
}
async function chooseGate(key,next=view??initialView,covered=roof.checked){
  selected=key;
  model=null;
  message.hidden=false;
  message.textContent="Loading "+gates[key].label+"…";
  pressed("station",key);
  const {label,location,detail}=gates[key];
  byId("location-tag").textContent=location;
  byId("name").textContent=label;
  byId("character").textContent=detail;
  byId("cabin-label").textContent=key==="minami" ? "Main cabin" : "Cabin footprint";
  byId("ride").href=rideLink(key);
  canvas.setAttribute("aria-label",label+" toll station in 3D");
  for(const field of document.querySelectorAll("dd"))field.textContent="—";
  try{
    if(!stations.has(key))stations.set(key,load(index.stations[key]));
    const result=await stations.get(key);
    if(selected!==key)return;
    model=result;
    const {station}=model;
    for(const k of ["length","width","rise"]) byId(k).textContent=station[k].toFixed(1)+" m";
    for(const k of ["clearance","setback"]) byId(k).textContent=metres(station[k]);
    const [a,b,h]=station.cabinSize;
    byId("footprint").textContent=a.toFixed(2)+" × "+metres(b);
    byId("height").textContent=metres(h);
    chooseView(next,covered);
  }catch(error){if(selected===key)report(error);}
}

function move(x,y,zoom=1){
  if(!model||!camera)return;
  custom=true;pressed("view",null);
  camera.yaw=(camera.yaw-x+360)%360;
  // Keep the orbit above the fitted apron. Allow an uphill approach to
  // retain its below-centre sightline during zoom.
  const {ground}=model.station;
  const yaw=camera.yaw*Math.PI/180;
  const grade=ground[0]*Math.cos(yaw)+ground[1]*Math.sin(yaw);
  camera.distance=clamp(camera.distance*zoom,1.9,155);
  const [tx,ty,tz]=camera.target;
  const base=tz-ground[0]*tx-ground[1]*ty;
  const low=(Math.atan(grade)+Math.asin(clamp((.24-base)/camera.distance/Math.hypot(1,grade),-.99,.99)))*180/Math.PI;
  camera.tilt=clamp(camera.tilt+y,Math.max(-25,low),90);
  redraw();
}
function controls(){
  for(const button of document.querySelectorAll("[data-station]"))button.onclick=()=>chooseGate(button.dataset.station);
  for(const button of document.querySelectorAll("[data-view]"))button.onclick=()=>chooseView(button.dataset.view);
  roof.onchange=()=>{if(model){remember();redraw();}};
  byId("in").onclick=()=>move(0,0,.8);
  byId("out").onclick=()=>move(0,0,1.25);
  byId("expand").hidden=!document.fullscreenEnabled;
  byId("expand").onclick=()=>document.fullscreenElement ? document.exitFullscreen() : byId("studio").requestFullscreen();
  canvas.onwheel=event=>{
    event.preventDefault();
    move(0,0,Math.exp(clamp(event.deltaY*(event.deltaMode ? .035 : .0012),-.32,.32)));
  };
  const pointers=new Map();
  function spacing(){
    const [a,b]=pointers.values();
    return Math.max(Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY),1);
  }
  canvas.onpointerdown=event=>{
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId,event);
  };
  canvas.onpointermove=event=>{
    const prior=pointers.get(event.pointerId);
    if(!prior)return;
    const span=pointers.size===2 ? spacing() : 0;
    pointers.set(event.pointerId,event);
    if(span)move(0,0,span/spacing());
    else move((event.clientX-prior.clientX)*.32,(event.clientY-prior.clientY)*.28);
  };
  canvas.onlostpointercapture=event=>pointers.delete(event.pointerId);
  canvas.onkeydown=event=>{
    const keys={ArrowUp:[0,6],ArrowDown:[0,-6],ArrowLeft:[-8,0],ArrowRight:[8,0],
      "+":[0,0,.8],"=":[0,0,.8],"-":[0,0,1.25]};
    if(event.key==="Home")chooseView("whole");
    else if(Object.hasOwn(keys,event.key))move(...keys[event.key]);
    else return;
    event.preventDefault();
  };
  canvas.addEventListener("webglcontextlost",event=>{
    event.preventDefault();model=null;report(Error("The graphics context was interrupted."));
  });
  canvas.addEventListener("webglcontextrestored",()=>location.reload());
  new ResizeObserver(fit).observe(canvas);
}

async function start(){
  engine=studio(canvas);
  const response=await fetch(new URL("index.json",folder),{cache:"no-store"});
  if(!response.ok) throw Error("Generate the local Skyline toll models before opening this review.");
  const raw=await response.arrayBuffer();
  index=JSON.parse(new TextDecoder().decode(raw));
  if (params.get("buildings")!=="0")
    index.stations.hakone=await loadInscription(new URL("../",folder),await digest(raw),index.stations.hakone);
  controls();
  const key=params.get("gate")==="minami" ? "minami" : "hakone";
  await chooseGate(key,initialView,params.has("roof") ? params.get("roof")!=="0" : initialView!=="cabin");
}
start().catch(report);
