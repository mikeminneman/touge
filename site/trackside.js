import {scene} from "./fuji-render.js";
import {clamp} from "./stage-model.mjs";
import {settings,available,share,variant} from "./trackside-model.mjs";

const $=id=>document.getElementById(id),canvas=$("scene");
const status=text=>{$("status").textContent=text;$("status").hidden=!text;};
const fmt=n=>n.toLocaleString("en-US");
const sliders=[["yaw","Pan",-130,130,.5,"°"],["pitch","Tilt",-18,15,.1,"°"],
  ["fov","Lens",40,100,1,"°"],["air","Haze",.2,1.8,.05,"×"],["speed","Speed",5,35,1,"m/s"]];

async function openStudy(){
  const version=variant(location.search),dir="generated/trackside/"+version+"/";
  const req=await fetch(dir+"index.json",{cache:"no-store"});
  if(!req.ok)throw Error("This private comparison is unavailable. Export the matched stage and planting study first.");
  const index=await req.json();
  if(index.type!=="trackside"||index.axes!=="ENU"||!index.native)throw Error("Expected a checked trackside scene.");
  const shots=available(index);
  let state=settings(index,location.search),playing=false,startTime=0,frame;
  const viewer=await scene(canvas,dir,index,status);
  const total=index.total, native=index.native;
  $("length").textContent=(total/1000).toFixed(3)+" km   ·   SKYLINE";
  $("station").max=$("m").max=total;
  $("shade").disabled=!viewer.shadows;
  const save=()=>history.replaceState(null,"","?v="+version+"&"+share(state));
  const select=(el,value)=>{el.classList.toggle("chosen",value);el.setAttribute("aria-pressed",String(value));};

  function draw(){
    if(!canvas.width)return;
    const {triangles,calls}=viewer.draw(state);
    $("stats").textContent=canvas.width+" × "+canvas.height+"   ·   "+fmt(triangles)+" tris   ·   "+fmt(calls)+" calls";
    $("station").value=state.d;$("m").value=state.d.toFixed(1);
    $("bearing").textContent=(state.back?"Reverse":"Southbound")+"   "+state.fov+"°";
  }
  function facts(rows){
    $("facts").replaceChildren();
    for(const [n,label] of rows){
      const el=document.createElement("span"),value=document.createElement("strong");
      value.textContent=n;el.append(value,label);$("facts").append(el);
    }
  }
  function sync(){
    const shot=shots.find(t=>t[0]===state.key);
    $("name").textContent=shot[1];$("brief").textContent=shot[6];
    for(const [id,,,,,unit] of sliders){
      $(id).value=state[id];$(id+"Out").textContent=state[id]+unit;
    }
    for(const button of $("scenes").children)select(button,button.dataset.key===state.key);
    if(!viewer.shadows)state.shadows=false;
    $("shade").checked=state.shadows;$("trees").checked=state.trees;
    select($("forward"),!state.back);select($("reverse"),state.back);
    const coating=state.compare==="finish";
    $("material").hidden=!coating;
    if(coating){
      const versions=index.coatings,choice=versions.versions[state.finish];
      $("finish").value=state.finish;
      $("before").textContent="Lean";$("after").textContent=choice.label;
      $("heading").textContent="Only the finish changes";
      $("method").textContent="These are decoded BC1 textures on the original strips. Compare the joints, cable colour and pale posts. The wire gauge, pattern scale and positions are unchanged. The treatment remains a material trial.";
      facts([[(versions.before/1024).toFixed(1)+" KiB","Existing DDS"],[(choice.bytes/1024).toFixed(1)+" KiB","Trial DDS"],["0","Extra faces"],["0","Extra slots"]]);
    }else if(state.compare==="grove"){
      $("before").textContent="Steep edge";$("after").textContent="Tapered crowns";
      const count=name=>index.meshes.find(m=>m.name===name).indices/3;
      const old=count("previous_grove"),next=count("touge_grove");
      $("heading").textContent="Forest above the start";
      $("method").textContent="Only the distant forest changes. The early version stretched its top-down texture across a steep edge. The revised shape follows the measured canopy more gradually. The same satellite image supplies the muted foliage and the distant ridges.";
      facts([[fmt(old),"Original triangles"],[fmt(next),"Revised triangles"],["512²","BC1 on both"],["0","Extra materials"]]);
    }else{
      $("before").textContent="Existing trees";$("after").textContent="Bank planting";
      $("heading").textContent="Under the crowns";
      $("method").textContent="The left side keeps the surveyed tree placements. The right adds proposed cover across both roads and nine inferred trees near the start. A grid of terrain samples checks roots, and protected sightlines keep the summit clear. Verify placement again in a drive.";
      facts([[fmt(native.mixed),"Low plants"],[String(native.trees.length),"Extra trees"],[fmt(native.lod0),"Nominal LOD0 tris"],["0","New plant maps"]]);
    }
    divide();
  }
  function divide(){
    const s=state.split;
    $("split").value=Math.round(s*1000);
    $("divider").style.left=(100*s)+"%";
    $("divider").hidden=s===0||s===1;
    $("before").hidden=s<.23;$("after").hidden=s>.74;
    select($("old"),s===1);select($("both"),s>0&&s<1);select($("new"),s===0);
    draw();
  }
  function resize(){
    const width=Math.min(1920,Math.round(canvas.clientWidth*devicePixelRatio));
    if(!width||width===canvas.width)return;
    canvas.width=width;canvas.height=Math.round(width*9/16);draw();
  }
  function stop(){
    cancelAnimationFrame(frame);playing=false;$("play").textContent="▶ Ride";save();
  }
  function ride(now){
    if(!playing)return;
    const d=state.d+(state.back?-1:1)*state.speed*clamp((now-startTime)/1000,0,.15);
    state.d=clamp(d,0,total);startTime=now;draw();
    if(d<=0||d>=total)stop();else frame=requestAnimationFrame(ride);
  }
  function choose(key){
    stop();
    const {trees,shadows,air,speed,finish}=state;
    state={...settings(index,"?take="+key),trees,shadows,air,speed,finish};
    sync();save();
  }
  for(const [key,name] of shots){
    const button=document.createElement("button");button.dataset.key=key;button.textContent=name;
    button.onclick=()=>choose(key);$("scenes").append(button);
  }
  for(const [id,title,min,max,step,unit] of sliders){
    const el=document.createElement("label"),control=document.createElement("input"),value=document.createElement("output");
    Object.assign(control,{type:"range",id,min,max,step});value.id=id+"Out";
    control.oninput=()=>{state[id]=Number(control.value);value.textContent=state[id]+unit;draw();};
    control.onchange=save;el.append(title,control,value);$("sliders").append(el);
  }
  for(const [key,value] of Object.entries(index.coatings?.versions??{}))$("finish").add(new Option(value.label,key));
  $("finish").onchange=e=>{state.finish=e.target.value;sync();save();};
  $("play").onclick=()=>{
    if(playing)return stop();
    playing=true;startTime=performance.now();$("play").textContent="Ⅱ Pause";frame=requestAnimationFrame(ride);
  };
  document.addEventListener("visibilitychange",()=>{if(playing&&document.hidden)stop();});
  $("split").oninput=e=>{state.split=Number(e.target.value)/1000;divide();};
  $("split").onchange=save;
  for(const [name,x] of [["old",1],["both",.5],["new",0]])$(name).onclick=()=>{state.split=x;divide();save();};
  $("reset").onclick=()=>choose(state.key);
  $("forward").onclick=$("reverse").onclick=e=>{state.back=e.currentTarget.id==="reverse";state.yaw=0;sync();save();};
  $("station").oninput=$("m").onchange=e=>{stop();state.d=clamp(Number(e.target.value),0,total);draw();save();};
  $("trees").onchange=$("shade").onchange=()=>{state.trees=$("trees").checked;state.shadows=$("shade").checked;draw();save();};
  for(const entry of ["Stage "+index.hashes["stage.json"],"Plant plan "+native.digest,...new Set([...index.sources,...native.credit])]){
    const p=document.createElement("p");p.textContent=entry;$("credits").append(p);
  }
  resize();sync();save();new ResizeObserver(resize).observe(canvas);status("");
}
openStudy().catch(error=>status(error.message));
