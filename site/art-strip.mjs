import {catalogue,validateIndex} from "./art-routes-model.mjs";
import {stripRegister,decodeStrip,parameters} from "./art-strip-model.mjs";
import {display} from "./art-strip-render.mjs";

const root="generated/art-routes/";
const $=id=>document.getElementById(id);
const set=(id,value)=>$(id).textContent=value;
const fmt=(v,p=0)=>v.toLocaleString("en-US",{minimumFractionDigits:p,maximumFractionDigits:p});
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const canvas=$("canvas");
let state,model,data,draw,frame=0,t0=0,drive=false,timer,sequence=0,entries;
const poses={forward:[18,32,29,0],left:[-56,28,11,-6],right:[56,28,11,6],plan:[0,85,40,0]};

async function check(bytes,hash){
  const stamp=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  if(Array.from(stamp,k=>k.toString(16).padStart(2,"0")).join("")!==hash)
    throw Error("This file belongs to another review. Regenerate the strip.");
  return bytes;
}
async function read(url,hash){
  const r=await fetch(url);
  if(!r.ok)throw Error("Missing surface. Regenerate the project with scripts.road_art.");
  return check(await r.arrayBuffer(),hash);
}
function link(){
  const p=new URLSearchParams({project:model.project});
  for(const [k,v] of Object.entries(state))p.set(k,k==="mask"?String(+v):String(+v.toFixed(3)));
  return "?"+p;
}
function schedule(){
  if(data&&!frame)frame=requestAnimationFrame(paint);
}
function stop(){
  drive=false;t0=0;set("play","▶ Follow");schedule();
}
function seek(m){
  if(!data||!Number.isFinite(m))return;
  state.m=clamp(m,model.start,model.end);schedule();
}
function compare(value){
  if(!state)return;
  state.split=clamp(value,0,100);schedule();
}
function paint(now){
  frame=0;
  if(!data)return;
  if(drive){
    if(t0)state.m=Math.min(model.end,state.m+Math.min(100,now-t0)*.012);
    t0=now;
    if(state.m>=model.end)stop();
  }
  const {m,split,mask,range}=state;
  const n=draw.render(data,state);
  $("viewer").style.setProperty("--split",split+"%");
  $("divider").hidden=split<=0||split>=100;
  $("handle").setAttribute("aria-valuenow",Math.round(split));
  for(const b of document.querySelectorAll("[data-compare]")){
    const v=Number(b.dataset.compare);
    b.setAttribute("aria-pressed",v===50?split>0&&split<100:split===v);
  }
  set("after",mask?"Weights":"Survey blend");
  $("before").hidden=split<18;$("after").hidden=split>71;
  $("key").hidden=!mask||split===100;
  set("location",fmt(m,1)+" m · "+fmt(range,1)+" m camera distance");
  set("scale",fmt(n)+" visible-range triangles");
  if(document.activeElement!==$("metres"))$("metres").value=Number(m.toFixed(2));
  $("scrub").value=m;
  $("profile").href="art-routes.html?project="+model.project+"&m="+m.toFixed(2);
  clearTimeout(timer);
  if(drive)schedule();
  else timer=setTimeout(()=>history.replaceState(null,"",link()),120);
}
function resize(){
  if(!data)return;
  const rect=canvas.getBoundingClientRect();
  const scale=Math.min(2,devicePixelRatio,1920/Math.max(1,rect.width));
  canvas.width=Math.max(1,Math.round(rect.width*scale));
  canvas.height=Math.max(1,Math.round(rect.height*scale));schedule();
}
async function show(entry,params){
  const serial=++sequence;
  stop();data=null;clearTimeout(timer);
  $("strip").hidden=true;$("status").hidden=false;
  if(!entry)throw Error("This route has no independent section preview. Use Road profile.");
  $("route").value=entry.project;
  const prefix=root+entry.project+"/"+entry.id+"/";
  set("status","Checking "+entry.name+"…");
  const index=validateIndex(JSON.parse(new TextDecoder().decode(await read(prefix+"index.json",entry.sha256))),entry);
  const reg=stripRegister(index);
  if(serial!==sequence)return;
  set("status","Reading "+fmt(reg.rows)+" survey rows…");
  const [zip,tile]=await Promise.all([read(prefix+"section.bin",reg.digest),read(root+reg.tile+".png",reg.tile)]);
  if(zip.byteLength!==reg.bytes)throw Error("Different compressed geometry");
  const dec=new Blob([zip]).stream().pipeThrough(new DecompressionStream("deflate"));
  const raw=await check(await new Response(dec).arrayBuffer(),reg.unpacked);
  if(serial!==sequence)return;
  const decoded=decodeStrip(raw,index);
  const image=await createImageBitmap(new Blob([tile],{type:"image/png"}));
  try{
    if(serial!==sequence)return;
    draw.upload(decoded,image);
  }finally{image.close();}
  model=index;data=decoded;state=parameters(params,index);
  $("mask").checked=state.mask;
  $("folds").hidden=!data.groups.length;
  $("hold").replaceChildren(new Option("Choose a location…",""));
  for(const [i,q] of data.groups.entries()){
    const title=(q.side==="left"?"Left":"Right")+" · "+fmt(q.m,1)+" m · "+q.cells+" held beyond "+q.limit+" m";
    $("hold").add(new Option(title,String(i)));
  }
  $("angle").value=Object.keys(poses).find(k=>poses[k].every((v,j)=>v===[state.turn,state.tilt,state.range,state.side][j]))||"free";
  for(const id of ["scrub","metres"]){$(id).min=model.start;$(id).max=model.end;}
  set("first",fmt(index.start,1)+" m");set("last",fmt(index.end,1)+" m");
  set("evidence","Compare the plain bank with the measured ground blend. Drag the divider or choose a bank for a closer look. The deck is neutral in both views. Trees, roadside structures, mowing and stone treatments are omitted.");
  set("facts",fmt(index.probe.nonzero)+" of "+fmt(index.probe.vertices)+" bank vertices received a weight. All "+fmt(2*reg.rows)+" shared contacts stayed at zero. "+fmt(reg.held)+" folded cells are omitted. These temporary strips only test materials.");
  set("limit","Both sides have consistent triangle orientation through "+fmt(data.limit,2)+" m. This is a section-wide diagnostic. Keep any narrower treatment local.");
  set("source",index.credit+" "+index.reference);
  set("stamp","Review "+index.id+" · "+fmt(reg.deck_faces)+" original road faces · "+fmt(reg.bytes/1048576,2)+" MiB compressed geometry");
  $("strip").hidden=false;$("status").hidden=true;resize();
}
function fail(e){
  stop();data=null;
  $("status").hidden=false;$("strip").hidden=true;set("status",e.message);
}
function drag(node,fn){
  node.addEventListener("pointerdown",e=>{
    if(e.button!==0||!data)return;
    e.preventDefault();node.setPointerCapture(e.pointerId);
    const move=fn(e);
    move(e);
    node.addEventListener("pointermove",move);
    node.addEventListener("lostpointercapture",()=>node.removeEventListener("pointermove",move),{once:true});
  });
}
function orbit(turn,tilt,range,side){
  Object.assign(state,{turn:clamp(turn,-180,180),tilt:clamp(tilt,9,87),range:clamp(range,6,75),side});schedule();
}
async function start(){
  const res=await fetch(root+"index.json",{cache:"no-store"});
  if(!res.ok)throw Error("No local register. Run scripts.road_art first.");
  entries=catalogue(await res.json()).filter(e=>e.type==="section"&&e.strip===true);
  for(const e of entries)$("route").add(new Option(e.name,e.project));
  draw=display(canvas);
  $("route").onchange=e=>show(entries.find(v=>v.project===e.target.value),new URLSearchParams()).catch(fail);
  $("hold").onchange=e=>{
    if(!e.target.value)return;
    const q=data.groups[Number(e.target.value)];
    stop();seek((q.m+q.end)/2);compare(0);$("angle").value="free";
    orbit(0,82,14,(q.side==="left"?-1:1)*(q.limit+4));
    const at=q.m===q.end?fmt(q.m,1):fmt(q.m,1)+"–"+fmt(q.end,1);
    set("limit","The first folded cell is "+fmt(q.limit,2)+" m beyond the "+q.side+" edge at guide "+at+" m. Keep this area under review.");
    $("hold").selectedIndex=0;
  };
  $("angle").onchange=e=>orbit(...poses[e.target.value]);
  $("mask").onchange=e=>{state.mask=e.target.checked;schedule();};
  $("next").onclick=()=>seek(state.m+25);
  $("previous").onclick=()=>seek(state.m-25);
  $("play").onclick=()=>{
    if(drive)return stop();
    if(state.m>=model.end)seek(model.start);
    drive=true;set("play","Ⅱ Pause");schedule();
  };
  $("scrub").oninput=e=>{stop();seek(+e.target.value);};
  $("metres").onchange=e=>{stop();seek(+e.target.value);e.target.value=state.m;};
  $("metres").onkeydown=e=>{if(e.key==="Enter")e.target.blur();};
  for(const b of document.querySelectorAll("[data-compare]"))b.onclick=()=>compare(+b.dataset.compare);
  $("copy").onclick=async()=>{
    try{await navigator.clipboard.writeText(location.origin+location.pathname+link());set("copy","Copied");}
    catch{set("copy","See address bar");}
    setTimeout(()=>set("copy","Copy view"),1400);
  };
  drag($("handle"),()=>e=>{
    const b=canvas.getBoundingClientRect();compare(100*(e.clientX-b.left)/b.width);
  });
  drag(canvas,e=>{
    const {turn,tilt,range,side}=state;
    $("angle").value="free";
    return a=>orbit(turn-(a.clientX-e.clientX)*.3,tilt+(a.clientY-e.clientY)*.2,range,side);
  });
  canvas.addEventListener("wheel",e=>{
    e.preventDefault();$("angle").value="free";
    orbit(state.turn,state.tilt,state.range*Math.exp(e.deltaY*.0014),state.side);
  },{passive:false});
  canvas.onkeydown=e=>{
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
      e.preventDefault();seek(state.m+(e.key==="ArrowRight"?2:-2));
    }
  };
  $("handle").onkeydown=e=>{
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
      e.preventDefault();compare(state.split+(e.key==="ArrowRight"?5:-5));
    }
  };
  new ResizeObserver(resize).observe(canvas);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
  const params=new URLSearchParams(location.search);
  const entry=params.get("project")?entries.find(a=>a.project===params.get("project")):entries[0];
  await show(entry,params);
}
start().catch(fail);
