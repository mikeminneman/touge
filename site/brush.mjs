import {stageRenderer} from "./stage-render.js";
import {camera,clamp} from "./stage-model.mjs";
import {brushArt} from "./brush-art.mjs";
import {bamboo} from "./brush-model.mjs";
import {groveRenderer,gpuTimer} from "./bamboo-grove.mjs";

export const stops=[
  ["nagao","Nagao",122,1,"Mixed verge pockets beyond the start hollow. The first 55 timed metres stay clear of additions."],
  ["koji","Kojiri approach",4240,24,"Low, broken growth on the banks before the junction. The branch, apron and lake opening remain protected."],
  ["ashinoko","Ashinoko climb",5096,30,"On the exposed climb, follow the uneven shrub line below the trees. Look across the bank from outside the lane."],
  ["shakushi","Shakushi",9050,48,"Silvergrass and lower sprays meet the more exposed slopes. Look back across the bend to check the skyline."],
  ["minami","Minami",11800,62,"Dark bamboo patches give way to open shelves. Look out across the downhill side to check the horizon."],
  ["hakonepass","Hakone Pass",13290,68,"Low sprays between trunks, with deliberate breaks along the approach to the finish."],
];

export function validate(model,scene,views,brush,rideHash,indexHash) {
  if(scene.archive!==43||brush.archive!==43||scene.project!=="skyline"||
    scene.axes!=="ENU"||!scene.frame||[model,brush,views].some(v=>v.frame!==scene.frame)||
    !scene.origin.every((x,i)=>x===model.origin[i])||rideHash!==views.ride||
    views.preview!==indexHash||brush.preview!==indexHash||
    !brush.rows.length||brush.rows.length!==brush.checks.added||
    !views.timed.length||views.height.length!==views.offsets.length||
    views.height.some(row=>row.length!==views.timed.length)||
    views.timed.some((v,i,a)=>!Number.isFinite(v)||(i&&a[i-1]>=v)))
    throw Error("This study requires the matching Build 43 survey, camera paths and brush plan.");
}

export function offsetCamera(views,distance,offset,yaw) {
  if(!offset)return {height:1.33,lateral:-1.45,yaw,pitch:-5};
  const layer=views.height[views.offsets.indexOf(offset)];
  const i=Math.floor(distance),f=distance-i;
  if(!layer||!Number.isFinite(layer[i])||!Number.isFinite(layer[i+1]))return null;
  const ground=layer[i]*(1-f)+layer[i+1]*f;
  const ahead=layer[i+7];
  const tilt=Number.isFinite(ahead)?Math.atan2(ahead-ground,7)*180/Math.PI:0;
  return {height:1.6+ground,lateral:offset,yaw,pitch:clamp(tilt,-16,28)-6};
}

export function station(times,timed) {
  let lo=0,hi=times.length-1;
  while(hi-lo>1) {
    const mid=(lo+hi)>>1;
    if(times[mid]<timed)lo=mid;else hi=mid;
  }
  return lo+clamp((timed-times[lo])/(times[hi]-times[lo]),0,1);
}

const root="generated/projects/skyline/";
const $=id=>document.getElementById(id);
const fmt=v=>v.toLocaleString("en-US");
const tick=()=>new Promise(requestAnimationFrame);
async function read(url) {
  const res=await fetch(root+url,{cache:"no-store"});
  if(!res.ok)throw Error("Missing local file · "+url);
  const buf=await res.arrayBuffer();
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",buf)),v=>v.toString(16).padStart(2,"0")).join("");
  return [JSON.parse(new TextDecoder().decode(buf)),hash];
}
export function summary(samples) {
  const sorted=samples.slice().sort((a,b)=>a-b);
  return [.5,.95,1].map(p=>sorted[Math.ceil(p*sorted.length)-1].toFixed(1));
}
async function run() {
  const params=new URLSearchParams(location.search);
  const light=params.get("budget")==="light";
  const [[model,rideHash],[scene,indexHash],[views,viewHash],[brush,brushHash]]=await Promise.all(
    ["ride/index.json","history/b43/index.json","brush/views.json",light?"brush/light.json":"brush/brush.json"].map(read));
  const pin=light?"48241ebbcabc04bb923f4e79e1a4da03586f301c0b705b3ae4a8124eb9e0f697":"8e7d1c81de99703b02b578d63cc2c82ac7cf3ce6feeaee47e64b490aebe42af3";
  if(brushHash!==pin||viewHash!=="e20b9f90db243ad64dbc4bd8b840f664b9055a7e890b7e8b1bbbff4cce12452a")
    throw Error("The local vegetation trial or its camera paths have changed.");
  validate(model,scene,views,brush,rideHash,indexHash);
  const canvas=$("scene"), path=model.path;
  const render=await stageRenderer(canvas,{...scene,path},root+"history/b43/",m=>$("loading").textContent=m);
  const gl=canvas.getContext("webgl2");
  const grove=!light&&params.get("bamboo")==="grove";
  const compare=grove||(!light&&params.get("bamboo")==="thick");
  const pilot=grove?await groveRenderer(gl,brush):!light&&params.has("bamboo")?await bamboo(gl,brush,compare):null;
  const overlay=brushArt(gl,pilot?.rows??brush.rows,pilot?.shadowRoots);
  let distance=0,riding=false,testing=false,current=-1;
  $("budget").value=brush.checks.budget;
  $("budget").onchange=()=>{
    const url=new URL(location.href);
    url.searchParams.set("budget",$("budget").value);
    for(const id of ["station","eye","look","wipe"])url.searchParams.set(id,$(id).value);
    location.href=url;
  };
  $("after").textContent=compare?"Thicket · 36 canes":pilot?"Full + bamboo trial":light?"Light cover":"Full cover";
  if(compare){
    $("before").textContent="First pass · 14 canes";
    $("baseline").textContent="14 canes";
    $("proposal").textContent="36 canes";
    $("budget").hidden=true;
    $("timer").textContent="Time bamboo";
    $("scene").setAttribute("aria-label","Original canes left, denser bamboo right. Same Minami roots and surroundings.");
    $("collection").href="plants.html?form=thick#bamboo";
    $("bambooLink").href="brush.html?bamboo=1#minami";
    $("bambooLink").textContent="Build 43 comparison ↗";
  }
  if(grove){
    $("reference").hidden=false;
    $("after").textContent="Grove · cutouts";
    $("proposal").textContent="Cutouts";
    $("timer").textContent="Time grove";
    $("scene").setAttribute("aria-label","Minami bamboo comparison with distance-based cutouts to the right");
    $("groveLink").href="brush.html?bamboo=thick#minami";
    $("groveLink").textContent="Bamboo density ↗";
    $("reference").onchange=()=>{
      $("before").textContent=$("reference").value==="mesh"?"Grove · 3D":"Original spacing";
      $("baseline").textContent=$("reference").value==="mesh"?"3D":"Original";
      $("result").textContent="";
      delete $("result").dataset.timings;
      current=-1;show();
    };
  }
  $("station").max=views.timed.length-2;
  function frame(at,offset,look,split,timing=false,timer=null) {
    const pose=offsetCamera(views,at,offset,look);
    if(!pose)throw Error("Outside the displayed ground. Select the driver camera.");
    const settings={...pose,distance:at,fov:81,grade:[1,1,1,0],trees:true,rail:true,amber:true};
    if(timing)settings.outputSize=[1280,720];
    render(settings);
    const view=camera(path,at,settings);
    const cost=overlay(view,settings.fov,compare?0:split);
    if(pilot){
      const draw=()=>pilot.draw(view,settings.fov,split,$("reference").value);
      const plants=timer?timer.draw(1-split,draw):draw();
      cost.bamboo=plants.count;cost.triangles+=plants.triangles;
      cost.layer=plants;
    }
    return cost;
  }
  function show() {
    if(testing)return;
    const split=Number($("wipe").value)/100;
    const offset=Number($("eye").value);
    if(!offsetCamera(views,distance,offset,0))$("eye").value=0;
    const cost=frame(distance,+$("eye").value,+$("look").value,split);
    $("station").value=Math.round(distance);
    const i=Math.round(distance),km=views.timed[i]/1000;
    $("km").textContent=km.toFixed(3)+" km";
    $("line").style.left=(split*100)+"%";
    $("before").hidden=split<.08;$("after").hidden=split>.87;
    $("count").textContent=cost.count+" sprays"+(pilot?" + "+cost.bamboo+" bamboo":"")+" in view  ·  +"+fmt(cost.triangles)+" tris";
    if(grove)$("count").textContent=cost.bamboo+" bamboo · "+cost.layer.cutouts+" cutouts · "+fmt(cost.layer.triangles)+" tris";
    const part=[290,4650,7650,10050,12550].filter(t=>t<=views.timed[i]).length;
    const shot=[[5100,30],[11300,58],[11800,62],[13300,68]].find(([at])=>Math.abs(views.timed[i]-at)<50);
    const number=shot?.[1]??(Math.abs(views.timed[i]-11300)<=100?58:stops[part][3]);
    $("source").href="drive-frames.html?run=morning43#"+number;
    $("source").textContent="Morning frame "+number+" ↗";
    if(part!==current) {
      current=part;
      const [code,title,,,caption]=stops[part],d=brush.sections[code];
      $("name").textContent=title;
      $("caption").textContent=compare?(part===4?"Slide between 14 and 36 canes per clump. The 64 Minami locations, camera and surrounding vegetation stay fixed.":"The two views match outside the Minami trial. Choose Minami to compare bamboo density."):pilot&&part===4?"64 original bamboo clumps replace tall grass around 11.3 km. Check the spacing from both sides of the road.":caption;
      $("numbers").textContent=fmt(d.added)+" additions  ·  "+fmt(d.outer)+" beyond 10 m  ·  "+fmt(d.deep)+" beyond 20 m  ·  "+fmt(d.lod0)+" native triangles at full detail";
      if(grove){
        $("caption").textContent=part!==4?"The grove comparison is at Minami.":$("reference").value==="mesh"?
          "Same roots on both sides. Slide between solid geometry and the distance-based cutouts, then time both passes.":
          "Slide from 64 isolated clumps to "+pilot.total+" groups of bamboo. Choose Same grove in 3D to isolate the cost of changing the renderer.";
        $("numbers").textContent="3D leaves near the camera · 8 triangles per distant clump · experimental browser view";
      }
      [...$("stops").children].forEach((b,n)=>b.setAttribute("aria-pressed",n===part));
    }
  }
  function pause(){riding=false;$("ride").textContent="Ride";}
  function jump(n) {
    if(testing)return;
    const nearBamboo=pilot&&n===4;
    pause();distance=station(views.timed,nearBamboo?11205:stops[n][2]);
    $("eye").value=nearBamboo?-12:0;$("look").value=0;show();
    history.replaceState(null,"",location.pathname+(light?"?budget=light":grove?"?bamboo=grove":compare?"?bamboo=thick":pilot?"?bamboo=1":"")+"#"+stops[n][0]);
  }
  stops.forEach(([,name],i)=>{
    const b=document.createElement("button");
    b.textContent=name;b.onclick=()=>jump(i);
    $("stops").append(b);
  });
  $("station").oninput=()=>{pause();distance=+$("station").value;show();};
  $("recover").onchange=()=>{
    const at=+$("recover").value;
    if(!at)return;
    pause();distance=station(views.timed,at);
    $("eye").value=at===5100||at===11300?12:-12;
    $("look").value=at===5100?-12:14;
    $("recover").value="";show();
  };
  for(const name of ["look","wipe","eye"])$(name).oninput=show;
  $("baseline").onclick=()=>{$("wipe").value=100;show();};
  $("proposal").onclick=()=>{$("wipe").value=0;show();};
  $("ride").onclick=()=>{
    if(riding){pause();return;}
    riding=true;$("ride").textContent="Pause";
    let last=performance.now();
    function step(now) {
      if(!riding)return;
      distance=Math.min(+$("station").max,distance+Math.max(0,Math.min(.1,(now-last)/1000))*14);
      last=now;show();
      if(distance>=+$("station").max)pause();else requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  };
  $("timer").onclick=async()=>{
    pause();testing=true;$("controls").disabled=true;
    const results=[[],[]];
    const labels=grove?[$("before").textContent,"Cutouts"]:compare?["14 canes","36 canes"]:["Build 43","Brush"];
    const timer=grove?gpuTimer(gl):null;
    const counts=[[],[]];
    try {
      for(let pass=0;pass<3;pass++)for(const version of (pass%2?[1,0]:[0,1])) {
        const samples=[];
        $("result").textContent="Pass "+(pass+1)+" / 3 · "+labels[version];
        const distances=compare?[11202,11232,11262,11292,11322,11352]:stops.map(s=>s[2]);
        for(const at of distances) {
          const offset=pass===0?0:pass===1?-12:21;
          const start=station(views.timed,pilot&&at===11800?11300:at);
          let previous=await tick();
          for(let i=-8;i<32;i++){
            const cost=frame(start+i,offset,offset?-Math.sign(offset)*18:0,1-version,true,i>=0?timer:null);
            const now=await tick();
            if(i>=0)samples.push(now-previous);
            if(i>=0&&grove)counts[version].push(cost.layer);
            previous=now;
          }
        }
        results[version].push(samples);
      }
      $("result").textContent=results.map((runs,v)=>labels[v]+" · "+summary(runs.flat()).join(" / ")+" ms").join("   |   ")+"   ·   median / p95 / worst, 576 frames each";
      if(timer){
        const gpu=await timer.finish();
        const median=values=>values.slice().sort((a,b)=>a-b)[Math.ceil(values.length/2)-1];
        $("result").dataset.grove=JSON.stringify({labels,gpu,counts});
        $("result").textContent+=" · Bamboo pass medians · "+counts.map((costs,k)=>labels[k]+" "+
          fmt(median(costs.map(c=>c.triangles)))+" triangles"+
          (gpu[k].length>=500?" / "+median(gpu[k]).toFixed(3)+" ms GPU":" / GPU timer unavailable")).join("  |  ");
      }
      $("result").dataset.timings=JSON.stringify(results);
    }finally{testing=false;$("controls").disabled=false;show();}
  };
  const n=stops.findIndex(([id])=>id===location.hash.slice(1));
  jump(n<0?2:n);
  if(grove)$("reference").onchange();
  if(params.has("station")){
    for(const id of ["eye","look","wipe","station"])if(params.has(id))$(id).value=params.get(id);
    distance=+$("station").value;show();
  }
  if(gl.getError()!==gl.NO_ERROR)throw Error("Graphics setup failed.");
  $("loading").hidden=true;$("controls").disabled=false;
  new ResizeObserver(show).observe(canvas);
}
if(typeof document!=="undefined")run().catch(error=>{$("loading").textContent=error.message;console.error(error);});
