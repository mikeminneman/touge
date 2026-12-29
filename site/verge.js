import {stageRenderer} from "./stage-render.js";
import {vegetation} from "./verge-render.js";
import {choices, validate, gpuBytes, presets, mapFrames} from "./verge-model.mjs";
import {summary} from "./visual-model.mjs";

const $=id=>document.getElementById(id);
const canvas=document.querySelector("canvas"),params=new URLSearchParams(location.search);
const edition=params.get("set")||"v2",folder="generated/verge/"+edition+"/";
const state=choices(params);
const pose={height:1.32,lateral:0,pitch:-3,fov:80,rail:true,trees:true,amber:false,grade:[1,1,1,0]};
const stops=[[0,"Grid"],[42,"Verge"],[118,"Bend"],[153,"Summit"],[311,"Wall"],[350,"Gap"],
  [391,"Cable"],[411,"Valley"],[500,"Finish bend"],[607,"Runoff"],[639,"Exit"]];
const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
const mb=n=>(n/1048576).toFixed(2)+" MiB";
const labels=["Before","Grass","Mixed","Mixed + lift"];
let model,plants,road,riding,lost=false,testing=false,before=false,loaded=false;
let alternate,maps,vistaFile,lifted=false;
async function sha256(bytes){
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
}
async function unpackValley(){
  const data=await get(folder+"relief.bin");
  if(await sha256(data)!==model.valley.sha256) throw Error("Valley data changed.");
  const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate"));
  maps=mapFrames(model.valley.rect,new Uint8Array(await new Response(stream).arrayBuffer()));
}
function valleyMap(){
  if(!model.valley) return Promise.resolve();
  return alternate??=model.valley.rect?unpackValley():road.preload(["relief.png"],folder);
}

function lock(busy) {
  for(const el of document.querySelectorAll("button,input,select"))
    el.disabled=busy||lost||el.id==="valley"&&!model?.valley;
}
function error(message) {
  $("message").hidden=false;
  $("message").textContent=message;
  lock(true);
}
function render(settings){
  if(maps && lifted!==settings.relief){
    road.replaceRegion(vistaFile,model.valley.rect,maps[+settings.relief]);
    lifted=settings.relief;
  }
  const args={...pose,...settings,overrides:settings.relief&&!maps?{touge_vista:"relief.png"}:null};
  road(args);
  plants.draw(args);
}
function show(){
  if(!loaded||testing||lost) return;
  const {distance,yaw,planting,relief,study,split}=state;
  const actual=before?0:planting, boundary=actual?split:0;
  render({...state,planting:actual,split:boundary});
  $("location").value=distance.toFixed(1)+" m";
  $("metres").value=distance;
  $("angle").value=(yaw>0?"+":"")+yaw+"°";
  $("yaw").value=yaw;
  $("seam").hidden=$("wipe").hidden=!boundary;
  $("wipe").value=boundary*1000;
  $("seam").style.left=boundary*100+"%";
  $("after").textContent=presets[actual];
  $("compare").setAttribute("aria-pressed",!!boundary);
  $("caption").textContent=(boundary?"Planting split":labels[actual])+" · "+
    (study===2?"Light only":(relief?"Lifted valley":"Lean")+(study===1?" · Texture only":""))+" · WebGL";
  for(const el of $("stops").children) el.setAttribute("aria-pressed",Math.abs(+el.dataset.m-distance)<.5);
  const gap=model.stats.gaps.find(([a,b])=>distance>=a&&distance<=b);
  $("note").textContent=(gap?"Right opening "+gap.map(x=>x.toFixed(1)).join("–")+" m. ":
    distance>model.length?"Untimed runoff. ":"")+
    (boundary?"Drag across the image. ":"")+"Before restores the bare verge and original tree shapes. Both sides share the valley, camera and light.";
}
function link(){
  const {distance,yaw,planting,split,study,relief}=state;
  const q=new URLSearchParams({set:edition,v:["bare","grass","mixed"][planting],m:distance.toFixed(1),yaw,
    valley:relief?"soft":"lean",view:["lit","raw","light"][study],wipe:split});
  $("share").href="?"+q;
}
function update(){
  const {planting,relief,study}=state;
  for(const b of document.querySelectorAll("[data-v]")) b.setAttribute("aria-pressed",+b.dataset.v===planting);
  $("view").selectedIndex=study;
  $("valley").selectedIndex=+relief;
  $("verdict").textContent=study===2?"The grey relief isolates sunlight on the regional mesh. Look for changes along the dark shoulder.":
    study===1?"Only the hills lose their lighting and haze. Compare the same shadow with each valley map.":
    ["Lean without planting. Look through the outside cable and along the foot of the uphill bank.",
     "Grass breaks up the ground line. The taller, darker patches from the real drives are missing.",
     "My pick is grass + scrub. The darker clumps break up the bank and the cables stay readable. Plant locations are procedural."][planting];
  [...$("rows").rows].forEach((r,i)=>r.classList.toggle("current",i===(planting===2&&relief?3:planting)));
  show(); link();
}
function stop(){
  cancelAnimationFrame(riding);riding=null;
  $("play").textContent="▶ Ride";
  link();
}
function ride(){
  if(riding) return stop();
  if(state.distance>=650)state.distance=0;
  let then=performance.now();
  function tick(now){
    state.distance=Math.min(650,state.distance+.014*Math.max(0,Math.min(100,now-then)));
    then=now;show();
    if(state.distance>=650||lost)stop();
    else riding=requestAnimationFrame(tick);
  }
  $("play").textContent="Ⅱ Pause";
  riding=requestAnimationFrame(tick);
}
function wire(){
  for(const [m,name] of stops){
    const b=document.createElement("button");
    b.dataset.m=m;b.textContent=m+" · "+name;
    b.onclick=()=>{stop();state.distance=m;update();};
    $("stops").append(b);
  }
  $("metres").oninput=e=>{stop();state.distance=+e.target.value;update();};
  for(const el of document.querySelectorAll("[data-v]"))
    el.onclick=()=>{state.planting=+el.dataset.v;update();};
  $("play").onclick=ride;
  $("compare").onclick=()=>{
    if(!state.planting){state.planting=2;state.split=.5;}
    else state.split=state.split?0:.5;
    update();
  };
  $("wipe").oninput=e=>{state.split=Math.max(.01,Math.min(.99,+e.target.value/1000));show();link();};
  $("straight").onclick=()=>{state.yaw=0;update();};
  $("yaw").oninput=e=>{state.yaw=+e.target.value;update();};
  $("hollow").onclick=()=>{stop();state.distance=411;state.yaw=30;update();};
  $("valley").onchange=async e=>{
    const lift=e.target.selectedIndex===1;
    lock(true);
    try{
      if(lift) await valleyMap();
      state.relief=lift; update();lock(false);
    }catch{stop();error("Missing local valley texture. Check the review set and reload.");}
  };
  $("view").onchange=e=>{state.study=e.target.selectedIndex;update();};
  $("expand").onclick=()=>document.fullscreenElement?document.exitFullscreen():$("screen").requestFullscreen();
  $("share").onclick=stop;
  const hold=$("hold");
  const release=()=>{if(before){before=false;show();}};
  hold.onpointerdown=e=>{hold.setPointerCapture(e.pointerId);before=true;show();};
  hold.onlostpointercapture=release;
  hold.onkeydown=e=>{if([" ","Enter"].includes(e.key)){before=true;show();}};
  hold.onkeyup=hold.onblur=release;
  window.addEventListener("blur",release);
  new ResizeObserver(show).observe(canvas);
  $("benchmark").onclick=profile;
}
function table(bytes,reviewed){
  const s=road.fullScene;
  $("measured").hidden=!reviewed;
  for(const [i,label] of labels.entries()){
    if(i===3&&!model.valley) continue;
    const groups=plants.groups.slice(0,i===0?0:i===1?1:4);
    const count=groups.reduce((n,g)=>n+g.count,0);
    const tris=s.triangles+groups.reduce((n,g)=>n+g.triangles,0)-(i>1?s.canopyTriangles:0);
    const row=$("rows").insertRow();
    for(const item of [label,count.toLocaleString(),s.calls+groups.length-(i>1?1:0),tris.toLocaleString(),
      count?mb(gpuBytes(count)):"—",reviewed?"16.7 / "+["16.9","16.8","17.0","17.0"][i]+" ms":"Run profile"])
      row.insertCell().textContent=item;
  }
  $("sizes").textContent="¹ Estimated per variant, including a shared 1024 × 512 leaf atlas and 1024² contact map with mips. "+
    "The viewer keeps all plant buffers resident. "+mb(bytes)+" for the site list"+
    (model.valley?", "+mb(model.valley.bytes)+" for the alternate map":"")+
    ". Lean remains 427.80 MiB. No planted ACR package or in-game timings.";
}
async function profile(){
  stop();testing=true;lock(true);
  $("screen").classList.add("profiling");
  const rows=[...$("rows").rows], samples=rows.map(()=>[]);
  for(const row of rows)row.cells[5].textContent="Measuring…";
  $("runs").open=true;
  const log=$("log");
  log.textContent="Trial            p50     p95   >50ms   worst    where\n";
  let invalid=document.hidden;
  const watch=()=>{if(document.hidden) invalid=true;};
  document.addEventListener("visibilitychange",watch);
  try{
    await valleyMap();
    for(let pass=0;pass<rows.length*3;pass++){
      const i=(pass+Math.floor(pass/rows.length))%rows.length;
      $("status").textContent="Pass "+(pass+1)+" of "+rows.length*3+" · "+labels[i]+" · Keep this tab visible";
      $("caption").textContent=$("status").textContent;
      const args={yaw:0,planting:Math.min(2,i),relief:i===3,split:0,study:0,outputSize:[1280,720]};
      for(let f=0;f<30;f++){await frame();render({...args,distance:2*f});}
      const times=[];let last=await frame();
      for(let distance=0;distance<=650;distance+=2){
        if(invalid||lost||!canvas.clientWidth) throw Error("View interrupted. Rerun in a visible tab.");
        render({...args,distance});
        const now=await frame();times.push(now-last);last=now;
      }
      const s=summary(times);
      samples[i].push(...times);
      log.textContent+=labels[i].padEnd(14)+[s.median,s.p95,s.hitches,s.worst,s.station]
        .map(n=>n.toFixed(1).padStart(7)).join(" ")+" m\n";
    }
    rows.forEach((row,i)=>{
      const s=summary(samples[i]);
      row.cells[5].textContent=s.median.toFixed(1)+" / "+s.p95.toFixed(1)+" ms";
    });
    $("status").textContent="Complete · 978 intervals per version. Individual passes below.";
  }catch(e){
    $("status").textContent=e.message;
    for(const row of rows)row.cells[5].textContent="Interrupted";
  }finally{
    document.removeEventListener("visibilitychange",watch);
    testing=false;lock(false);$("screen").classList.remove("profiling");update();
  }
}
async function get(file){
  const res=await fetch(file);
  if(!res.ok)throw Error("Missing local verge data. Build the comparison using docs/VERGE.md.");
  return res.arrayBuffer();
}
async function start(){
  lock(true);
  const version=/^v[1-9][0-9]*$/;
  if(!version.test(edition))throw Error("Invalid comparison version");
  const json=b=>JSON.parse(new TextDecoder().decode(b));
  const data=await get(folder+"sites.json");
  model=json(data);
  if(!version.test(model.base))throw Error("Invalid material version");
  const dir="generated/visual/"+model.base+"/";
  const [raw,report]=await Promise.all(["index","comparison"].map(k=>get(dir+k+".json")));
  if(await sha256(raw)!==model.preview_sha256)throw Error("The source geometry or path changed. Rebuild the comparison.");
  const index=json(raw),cost=json(report);
  validate(index,cost,model);
  $("data").href=folder+"sites.json";
  if(!model.valley)state.relief=false;
  const overrides=cost.lean.overrides;
  vistaFile=overrides.touge_vista;
  const meshes=index.meshes.map(m=>overrides[m.name]?{...m,texture:overrides[m.name]}:m);
  const t=performance.now();
  plants=vegetation(canvas,index,model.sites);
  const built=performance.now()-t;
  road=await stageRenderer(canvas,{...index,meshes,verge:plants},dir,msg=>$("message").textContent=msg);
  if(state.relief)await valleyMap();
  canvas.addEventListener("webglcontextlost",()=>{
    lost=true;stop();error("Graphics context lost. Reload to restart.");
  });
  const reviewed=await sha256(data)==="bdbcb2618bffa1c16bd38cb807108d16ea0fb33ab637a86246485fde1a3311ae";
  table(data.byteLength,reviewed);wire();loaded=true;update();
  $("message").hidden=true;
  await frame();await frame();
  $("hardware").textContent="WebGL 2 · "+(plants.aa?"Multisample foliage":"Cutout foliage")+
    " · "+road.fullScene.anisotropy+"× ground filtering · First view "+Math.round(performance.now())+
    " ms · Plant setup "+Math.round(built)+" ms · "+model.stats.gaps.length+" right openings protected";
  lock(false);
}
start().catch(e=>error(e.message));
