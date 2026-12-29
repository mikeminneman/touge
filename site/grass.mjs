import {camera,clamp} from "./stage-model.mjs";
import {stageRenderer} from "./stage-render.js";
import {gpuTimer} from "./bamboo-grove.mjs";
import {grassRenderer} from "./grass-render.mjs";

const pins={
  "ride/index.json":"2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
  "history/b43/index.json":"33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
  "brush/views.json":"e20b9f90db243ad64dbc4bd8b840f664b9055a7e890b7e8b1bbbff4cce12452a"
};
const root="generated/projects/skyline/";
const $=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString("en-US");
const tick=()=>new Promise(requestAnimationFrame);

export const stops={
  driver:[11340,0,21],bend:[11212,0,-35],meadow:[11210,-12,12],
  bank:[11369,-21,138],close:[11246,12,-150]
};
export const passes=[
  [11267,0,0],[11234,12,-150],[11357,-21,150]
];

const minami={
  name:"Minami",folder:"brush/grass/",field:"0dbb5c48bde6552ddecb86063203350d78e2e23db1e4daa30d9e3cc85003d6aa",
  range:[11200,11400],initial:"bank",stops,passes
};
const nagao={
  name:"Nagao",folder:"brush/nagao/",field:"731b6946135e747d058a1645983b2b3fe458c46200083fef6dffb37eef96a400",
  range:[0,200],initial:"driver",
  stops:{
    driver:[0,0,0],bend:[98,0,-20],meadow:[68,0,-32],
    bank:[120,12,-135],close:[162,-12,120]
  },
  // The saved control looks over the rail. The live shortcut turns uphill at the same station.
  studioOverrides:{meadow:[68,0,30]},
  labels:{driver:"Start",bend:"First bend",meadow:"Verge",bank:"Bank",close:"Close up"},
  passes:[[4,0,0],[90,0,-20],[106,12,-135]]
};

const slopes={
  name:"Nagao",folder:"brush/slopes/",field:"dbcba6024aaeba2dbb259caa270a80c75bb094e657d00b85df49911224a9a8ff",
  range:[0,650],initial:"meadow",
  stops:{driver:[0,0,0],bend:[180,0,-35],meadow:[230,0,0],bank:[333,0,25],close:[440,0,8]},
  labels:{driver:"Start",bend:"Field edge",meadow:"Open rise",bank:"Hillside",close:"Toll"},
  passes:[[175,0,-35],[230,0,0],[330,0,25]]
};
export function pilotFor(search){
  const id=new URLSearchParams(search).get("pilot");
  return id==="slopes"?slopes:id==="nagao"?nagao:minami;
}
export function shadeValues(shade,bytes){
  const size=shade.extent[2];
  if(shade.extent.length!==3||size!==768||bytes.length!==size*size||!shade.extent.every(Number.isFinite))
    throw Error("Unregistered shade bounds.");
  // Use 60% of the contact shader range. Fade toward the sample boundary,
  // leave uncovered pixels and all source evidence untouched.
  return bytes.map((v,i)=>{
    const x=i%size,y=Math.floor(i/size);
    return Math.round(.6*v*Math.min(1,x/12,y/12,(size-x-1)/12,(size-y-1)/12));
  });
}
function terrainShade(gl,shade,bytes){
  const size=shade.extent[2];
  const contact=gl.createTexture(),t=gl.TEXTURE_2D;
  gl.bindTexture(t,contact);
  gl.texImage2D(t,0,gl.R8,size,size,0,gl.RED,gl.UNSIGNED_BYTE,shadeValues(shade,bytes));
  gl.generateMipmap(t);
  gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
  for(const mode of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(t,mode,gl.CLAMP_TO_EDGE);
  gl.bindTexture(t,null);
  return {contact,extent:shade.extent};
}

const km=m=>(m/1000).toFixed(3)+" km";

function configure(pilot){
  if(pilot===slopes){
    document.title="Nagao · Toll approach cover";
    $("pilotName").textContent="Approach";
    $("slopes").setAttribute("aria-current","page");
    $("minami").removeAttribute("aria-current");
    $("vegetation").href="brush.html#nagao";
    $("morning").href="drive-frames.html?run=nagao-grass#7";
    $("morning").textContent="Driven approach ↗";
    $("slopeOptions").hidden=$("startNote").hidden=false;
    $("startNote").textContent="Compare the driven planting with an extension to 650 m and shade from laser returns. Both views use the original Build 43 booths. Browser study only. The booth area and access paths remain clear.";
    $("reference").options[0].text="Driven planting";
    $("after").textContent="Slope study";
    $("studio").hidden=true;
    for(const [id,label] of Object.entries(pilot.labels))$(id).textContent=label;
  }
  if(pilot===nagao){
    document.title="Nagao · Silvergrass at the start";
    $("pilotName").textContent=pilot.name;
    $("minami").removeAttribute("aria-current");
    $("nagao").setAttribute("aria-current","page");
    $("vegetation").href="brush.html#nagao";
    $("morning").href="drive-frames.html?run=morning43#1";
    $("morning").textContent="Morning frame 1 ↗";
    $("startNote").hidden=false;
    $("startNote").textContent="Grass begins 55 m beyond the start gate, past the open hollow. Choose Verge to look uphill or Ride to follow the road.";
    for(const [id,label] of Object.entries(pilot.labels))$(id).textContent=label;
    $("wipe").value=0;
    $("divider").hidden=true;
    $("studio").hidden=true;
    $("still").replaceChildren(...[
      ["driver","Start"],["startControl","Start · bare"],["bend","First bend"],["meadow","Verge · across rail"],
      ["bank","Bank"],["control","Bank · bare"],["lod0","Bank · 120 triangles"],
      ["lod1","Bank · 56 triangles"],["lod2","Bank · 24 triangles"],["close","Close up"]
    ].map(([name,label])=>new Option(label,name)));
  }
  const [start,end]=pilot.range;
  $("station").min=start;$("station").max=end;
  $("station").value=pilot.stops[pilot.initial][0];
  $("finish").textContent=km(end);
}

async function read(file,pin){
  const response=await fetch(root+file,{cache:"no-store"});
  if(!response.ok)throw Error("Missing local study file · "+file);
  const bytes=new Uint8Array(await response.arrayBuffer());
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  const hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
  if(pin!==hash)throw Error("This grass study needs the registered file · "+file);
  return bytes;
}

export function validate(model,scene,views,field,pilot){
  if(scene.archive!==43||field.archive!==43||scene.axes!=="ENU"||!scene.frame||
    ![model,views,field].every(v=>v.frame===scene.frame)||
    ![model,field].every(v=>v.origin.every((x,i)=>x===scene.origin[i]))||
    views.preview!==field.preview||field.preview!==pins["history/b43/index.json"]||
    views.ride!==pins["ride/index.json"]||field.patches.length!==field.count||!field.count||
    (pilot&&!pilot.range.every((v,i)=>field.timed_m?.[i]===v))||
    field.patches.some(p=>p.length!==10||!p.every(Number.isFinite)||
      Math.abs(Math.hypot(...p.slice(3,7))-1)>1e-5||Math.min(...p.slice(7))<=0))
    throw Error("Mismatched Build 43 camera path, ground or grass transforms.");
}

export function pose(views,timed,offset,yaw){
  let i=0,j=views.timed.length-1;
  while(j-i>1){
    const k=(i+j)>>1;
    if(views.timed[k]<=timed)i=k;else j=k;
  }
  const t=clamp((timed-views.timed[i])/(views.timed[j]-views.timed[i]),0,1);
  const distance=i+t;
  if(!offset)return {height:1.33,pitch:-5,lateral:-1.45,distance,yaw};
  const ground=views.height[views.offsets.indexOf(offset)];
  if(!ground||![ground[i],ground[j]].every(Number.isFinite))
    throw Error("No surveyed camera height at this lateral offset.");
  return {height:1.50+ground[i]*(1-t)+ground[j]*t,pitch:-11,lateral:offset,distance,yaw};
}

export function summary(values){
  const ordered=values.slice().sort((a,b)=>a-b);
  return [.5,.95].map(q=>ordered[Math.ceil(q*ordered.length)-1]);
}

async function run(pilot){
  const {folder,stops,passes,range:[startMetres,endMetres]}=pilot;
  const files={...pins,[folder+"field.json"]:pilot.field};
  const [model,scene,views,field]=await Promise.all(Object.entries(files).map(async ([file,pin])=>
    JSON.parse(new TextDecoder().decode(await read(file,pin)))));
  validate(model,scene,views,field,pilot);
  const canvas=$("scene");
  if(pilot===slopes){
    const ctx=canvas.getContext("webgl2",{alpha:true,antialias:true,premultipliedAlpha:true});
    if(!ctx)throw Error("The slope study needs WebGL 2.");
    scene.verge=terrainShade(ctx,field.shade,await read(folder+"shade.bin",field.shade.hash));
  }
  const render=await stageRenderer(canvas,{...scene,path:model.path},root+"history/b43/",v=>$("loading").textContent=v);
  const gl=canvas.getContext("webgl2"),ext=gl.getExtension("WEBGL_compressed_texture_s3tc");
  const file=ext?"bc.bin":"rgba.bin";
  const assets=pilot===slopes?nagao.folder:folder;
  const draw=grassRenderer(gl,field,await read(assets+file,field.maps[file]),ext);
  const full=field.patches;
  const original=pilot===slopes?full.slice(0,field.parentCount):null;
  $("total").textContent=fmt(field.count)+" grass patches · "+fmt(endMetres-startMetres)+" m";
  $("reach").textContent=fmt(field.stats.beyond_20_m)+" more than 20 m beyond the road edge";
  let riding=0,testing=false;
  function frame(timed,offset,yaw,split,fixed,timing=false,timer=null){
    const settings={...pose(views,timed,offset,yaw),fov:81,grade:[1,1,1,0],rail:true,amber:true,trees:true};
    if(pilot===slopes){
      settings.planting=$("shade").checked?1:0;
      settings.split=fixed?0:split;
    }
    if(timing)settings.outputSize=[1280,720];
    render(settings);
    const view=camera(model.path,settings.distance,settings);
    const layer=(version,lo,hi)=>{
      const show=()=>draw(view,81,version===0,lo,hi);
      return timer?timer.draw(version,show):show();
    };
    let info;
    if(pilot===slopes){
      field.patches=$("extend").checked?full:original;
      if(!fixed&&split>0){
        const active=field.patches;
        field.patches=original;
        info=layer(1,0,split);
        field.patches=active;
      }
    }
    if(fixed&&split>0)info=layer(0,0,split);
    if(split<1)info=layer(1,split,1);
    return info;
  }
  function update(){
    if(testing)return;
    const split=+$("wipe").value/100,offset=+$("eye").value,yaw=+$("look").value,at=+$("station").value;
    const fixed=$("reference").value==="fixed";
    const info=frame(at,offset,yaw,split,fixed);
    $("before").textContent=fixed?"Fixed LOD 0":pilot===slopes?"Driven planting":"Build 43";
    if(pilot===slopes){
      $("after").textContent=fixed?"Three LODs":$("shade").checked?($("extend").checked?"Grass + shade":"Shade only"):($("extend").checked?"Grass only":"Driven planting");
      $("total").textContent=fmt(field.parentCount)+" driven · "+fmt(full.length-field.parentCount)+" proposed";
      $("reach").textContent=fmt(field.shade.cells)+" m² with a shade estimate · 1 m grid";
    }
    $("baseline").textContent=fixed?"Fixed":"Before";
    $("proposal").textContent=fixed?"LODs":"After";
    canvas.setAttribute("aria-label",split===0?"Silvergrass":split===1?$("before").textContent:
      $("before").textContent+" at left, three grass detail levels at right");
    $("before").hidden=split<.19;$("after").hidden=split>.81;
    $("divider").hidden=split===0||split===1;
    $("divider").style.left=100*split+"%";
    $("position").textContent=(offset?Math.abs(offset)+" m "+(offset<0?"left":"right"):"Driver")+"  /  "+yaw+"°";
    $("degrees").textContent=yaw+"°";
    $("km").textContent=km(at);
    $("count").textContent=info?fmt(info.patches)+" patches · "+fmt(info.triangles)+" triangles":"Build 43 · no additions";
    if(info?.patches){
      const savings=100*(1-info.triangles/(info.patches*120||1));
      $("cost").textContent=(split===1?"Fixed LOD 0":savings.toFixed(0)+"% fewer triangles than fixed LOD 0");
      $("mix").textContent=info.counts.map((n,i)=>fmt(n)+" "+["near","mid","far"][i]).join("  ·  ");
    }else{
      $("cost").textContent=info?"Outside the field":"Original hillside";
      $("mix").textContent=info?"Turn the camera to see the new grass.":"Drag the divider left to add the field.";
    }
    for(const [id,value] of Object.entries(stops))
      $(id).setAttribute("aria-pressed",[at,offset,yaw].every((v,i)=>value[i]===v));
    for(const [i,id] of ["proposal","split","baseline"].entries())
      $(id).setAttribute("aria-pressed",split===i/2);
  }
  function pause(){
    cancelAnimationFrame(riding);riding=0;$("ride").textContent="▶  Ride";
  }
  function jump(stop){
    if(testing)return;
    pause();
    const [at,offset,yaw]=stops[stop];
    $("station").value=at;$("eye").value=offset;$("look").value=yaw;
    update();
  }
  for(const id of Object.keys(stops))$(id).onclick=()=>jump(id);
  for(const [i,id] of ["proposal","split","baseline"].entries())$(id).onclick=()=>{
    $("wipe").value=i*50;update();
  };
  $("station").oninput=()=>{pause();update();};
  for(const key of ["look","eye","reference","wipe","extend","shade"])$(key).oninput=update;
  $("ride").onclick=()=>{
    if(riding){pause();return;}
    if(+$("station").value>=endMetres)$("station").value=startMetres;
    $("ride").textContent="Ⅱ  Pause";
    const start=performance.now(),initial=+$("station").value;
    function ride(now){
      const at=initial+(now-start)*.012;
      $("station").value=Math.min(endMetres,at);
      update();
      if(at>=endMetres)pause();else riding=requestAnimationFrame(ride);
    }
    riding=requestAnimationFrame(ride);
  };
  $("timer").onclick=async()=>{
    pause();testing=true;
    const controls=[$("controls"),$("wipe"),$("shade"),$("extend"),...document.querySelectorAll("nav button")];
    controls.forEach(c=>c.disabled=true);
    $("before").hidden=$("after").hidden=$("divider").hidden=true;
    const frames=[[],[]],costs=[[],[]],timer=gpuTimer(gl),result=$("result");
    delete result.dataset.timings;
    try {
      for(const [i,[at,offset,yaw]] of passes.entries()){
        for(const v of (i%2?[1,0]:[0,1])){
          $("position").textContent="Path "+(i+1)+" / 3";
          $("count").textContent=v?"Three LODs":"Fixed LOD 0";
          result.textContent="Measuring matched passes at 1280 × 720…";
          let previous=await tick();
          for(let j=-8;j<40;j++){
            const cost=frame(at+j*.5,offset,yaw,1-v,!v,true,j<0?null:timer);
            const now=await tick();
            if(j>=0){frames[v].push(now-previous);costs[v].push(cost);}
            previous=now;
          }
        }
      }
      const gpu=await timer.finish();
      const labels=["Fixed LOD 0","Three LODs"];
      const text=labels.map((label,i)=>{
        const triangles=summary(costs[i].map(c=>c.triangles))[0];
        return label+" · "+fmt(triangles)+" triangles · "+
          summary(frames[i]).map(v=>v.toFixed(1)).join(" / ")+" ms"+
          (gpu[i].length>=108?" · grass GPU "+summary(gpu[i])[0].toFixed(3)+" ms":" · GPU time unavailable");
      });
      result.textContent=text.join("     |     ")+"   ·   Median / p95 frame intervals, 120 frames each.";
      result.dataset.timings=JSON.stringify({labels,frames,gpu,costs,maps:file,passes});
    }catch(e){result.textContent=e.message;console.error(e);}
    finally{testing=false;controls.forEach(c=>c.disabled=false);update();}
  };
  const key=location.hash.slice(1);
  jump(Object.hasOwn(stops,key)?key:pilot.initial);
  if(gl.getError()!==gl.NO_ERROR)throw Error("Grass graphics setup failed.");
  $("loading").hidden=true;$("controls").disabled=false;
  new ResizeObserver(update).observe(canvas);
}
export function registeredStudio(index,pilot=minami){
  const cameras={...pilot.stops,...pilot.studioOverrides};
  const frames=[...Object.keys(cameras),"control","lod0","lod1","lod2"];
  if(pilot===nagao)frames.push("startControl");
  return index?.field===pilot.field && index.engine?.startsWith("5.6.1-") &&
    Object.entries(cameras).every(([name,values])=>values.every((v,i)=>index.stops?.[name]?.[i]===v)) &&
    frames.every(name=>/^[a-f0-9]{64}$/.test(index.frames?.[name]));
}

export function matchingStill(pilot,name){
  if(name==="bank")return "control";
  if(name==="control")return "bank";
  if(pilot===nagao&&name==="driver")return "startControl";
  if(pilot===nagao&&name==="startControl")return "driver";
  return null;
}

async function studio(pilot){
  const folder=pilot.folder+"studio/",select=$("still"),pic=$("stillFrame"),msg=$("loadStill");
  let index,request=0,url;
  async function load(){
    const response=await fetch(root+folder+"index.json",{cache:"no-store"});
    if(!response.ok)throw Error("Studio renders have not been generated on this machine.");
    const data=await response.json();
    if(!registeredStudio(data,pilot))throw Error("The saved cameras or field differ from the live preview.");
    index=data;
  }
  if(pilot===nagao){
    try{await load();}
    catch(e){
      if(location.hash==="#studio"){
        $("studio").hidden=false;$("studio").open=true;
        select.disabled=true;msg.textContent=e.message;
      }
      return;
    }
    $("studio").hidden=false;
  }
  async function show(){
    const active=++request,name=select.value;
    const pair=matchingStill(pilot,name);
    $("toggleStill").hidden=true;
    msg.textContent="Loading the local render…";
    try{
      if(!index)await load();
      const bytes=await read(folder+name+".png",index.frames[name]);
      if(request!==active)return;
      if(url)URL.revokeObjectURL(url);
      url=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
      pic.alt="Unreal Engine · "+select.selectedOptions[0].textContent;
      pic.src=url;pic.hidden=false;msg.textContent="";
      if(pair){
        $("toggleStill").textContent=pair==="control"||pair==="startControl"?"Hide grass":"Show grass";
        $("toggleStill").onclick=()=>{select.value=pair;show();};
        $("toggleStill").hidden=false;
      }
    }catch(e){if(active===request){pic.hidden=true;msg.textContent=e.message;}}
  }
  select.onchange=show;
  $("studio").ontoggle=()=>{if($("studio").open&&!url)show();};
  if(location.hash==="#studio"){
    $("studio").open=true;
    $("studio").scrollIntoView({block:"start"});
  }
}
if(typeof document!=="undefined"){
  const pilot=pilotFor(location.search);
  configure(pilot);
  if(pilot!==slopes)studio(pilot);
  run(pilot).catch(e=>{$("loading").textContent=e.message;console.error(e);});
}
