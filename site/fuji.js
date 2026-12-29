import {shots,start,sightline} from "./fuji-model.mjs";
import {scene} from "./fuji-render.js";
import {clamp} from "./stage-model.mjs";

const $=id=>document.getElementById(id), canvas=$("scene"),dir="generated/skyline-art/v6/";
const status=t=>{$("status").textContent=t;$("status").hidden=!t};
const fmt=n=>n.toLocaleString("en-US");
const wait=()=>new Promise(resolve=>requestAnimationFrame(resolve));
const sliders=[["yaw","Pan",-170,170,.1,"°"],["pitch","Tilt",-18,18,.1,"°"],["fov","Lens",35,100,1,"°"],["air","Haze",.15,1.9,.05,"×"],["speed","Speed",5,35,1,"m/s"]];

async function main(){
  const opened=performance.now();
  const resp=await fetch(dir+"index.json",{cache:"no-store"});
  if(!resp.ok)throw Error("Local Skyline review missing. Export the visual comparison to this dashboard first.");
  const index=await resp.json();
  if(index.axes!=="ENU"||!index.costs.lean||!index.costs.balanced)throw Error("Different Skyline export");
  if(index.costs.refined)$("profile").add(new Option("Refined","refined"));
  const state=start(location.search,index.total);
  if(index.native)$("plants").add(new Option("Build 10 sites","3"));
  else if(state.plants===3)state.plants=1;
  if(!index.costs[state.profile])state.profile="lean";
  if(!index.plants){state.plants=0;$("plants").disabled=true;}
  const target=[20674.427934839438,-70886.67185253251,3776].map((n,i)=>n-index.origin[i]);
  const viewer=await scene(canvas,dir,index,status);
  if(!viewer.shadows){state.shadows=false;$("shade").disabled=true;}
  let playing=false, testing=false, cancel=false, then=0, last=0, tick, frame;
  const load=Math.round(performance.now()-opened);
  function resize(){
    if(testing)return;
    const width=Math.min(1920,Math.round(canvas.clientWidth*devicePixelRatio));
    if(!width)return;
    canvas.width=width;canvas.height=Math.round(width*9/16);
    render();
  }
  function render(){
    const {pose,triangles,calls}=viewer.draw(state);
    const sight=sightline(pose,target,state.fov);
    $("stats").textContent=canvas.width+" × "+canvas.height+"  ·  "+fmt(triangles)+" tris  ·  "+calls+" calls";
    $("bearing").textContent="Fuji  "+sight.km.toFixed(1)+" km    "+(Math.abs(sight.yaw)<.1?"ahead":Math.abs(sight.yaw).toFixed(1)+"° "+(sight.yaw<0?"left":"right"));
    $("angle").textContent=(state.back?"Looking back":"Southbound")+"   "+state.fov+"°";
    $("m").value=state.d.toFixed(1);$("station").value=state.d;
    return sight;
  }
  function save(){
    const query=new URLSearchParams({view:state.shot,m:state.d.toFixed(1),back:Number(state.back),yaw:state.yaw.toFixed(1),fov:state.fov,air:state.air,speed:state.speed,split:state.split.toFixed(3),profile:state.profile,compare:state.compare,plants:state.plants,trees:Number(state.trees)});
    query.set("pitch",state.pitch.toFixed(1));
    query.set("shade",Number(state.shadows));
    history.replaceState(null,"","?"+query);
  }
  function select(id,on){$(id).classList.toggle("chosen",on);$(id).setAttribute("aria-pressed",String(on));}
  function sync(){
    for(const [id,,,,,unit] of sliders){
      $(id).value=state[id]; $(id+"Out").textContent=(id==="yaw"?state[id].toFixed(1):state[id])+unit;
    }
    if(state.compare==="snow")state.profile="refined";
    $("compare").value=state.compare;
    $("before").textContent=({snow:"Original snow",lean:"Lean relief",cover:"Existing trees",control:"Original extent"})[state.compare];
    $("profile").value=state.profile;$("plants").value=state.plants;$("trees").checked=state.trees;
    $("shade").checked=state.shadows;
    $("split").value=state.split*1000;
    $("divider").style.left=100*state.split+"%";
    $("divider").hidden=state.split===0||state.split===1;
    $("before").hidden=state.split<.21;$("after").hidden=state.split>.71;
    $("after").textContent=state.compare==="snow"?"Recovered snow":state.compare==="cover"?$("plants").selectedOptions[0].text:$("profile").selectedOptions[0].text+" relief"+(state.plants?" + verge":"");
    select("old",state.split===1);select("both",state.split>0&&state.split<1);select("new",state.split===0);
    select("back",state.back);select("forward",!state.back);
    shots.forEach((row,i)=>select("shot"+i,Math.abs(state.d-row[1])<.15&&state.back===row[2]));
    const trial=index.costs[state.profile], control=index.costs[state.compare]??trial;
    const terrain="+"+fmt(trial.triangles-control.triangles)+" terrain triangles · +"+((trial.delta_visual_bytes_estimate-control.delta_visual_bytes_estimate)/1048576).toFixed(2)+" MiB estimated mesh · same "+trial.resolution+"² BC1. ";
    $("cost").textContent=(state.compare==="cover"?"Same terrain on both sides. ":terrain)+(state.plants===3
      ?fmt(index.native.lean)+" low plants and "+index.native.trees.length+" extra trees use existing references. "+fmt(index.native.lod0)+" triangles at full detail across the stage."
      :fmt(!state.plants?0:state.plants===1?index.plants.lean:index.plants.mixed)+" proposed clumps.");
    $("note").textContent=Math.abs(state.d-shots[state.shot][1])<.2&&state.back===shots[state.shot][2]?shots[state.shot][4]:"Timed southbound distance "+(state.d-index.clockStart).toFixed(1)+" m · Drag the divider to compare at this camera.";
    render();save();
  }
  function reset(i){
    const {d,back,yaw,pitch,height,lateral,fov}=start("?view="+i,index.total);
    if(i>=12&&index.native)Object.assign(state,{compare:"cover",plants:3});
    else if(state.shot>=12&&state.compare==="cover")state.compare="control";
    Object.assign(state,{d,back,yaw,shot:i,pitch,fov,height,lateral,air:.65});sync();
  }
  function stop(){
    playing=false;cancelAnimationFrame(frame);$("play").textContent="▶ Ride";then=0;
  }
  function ride(now){
    if(!playing)return;
    const dt=then?Math.min((now-then)/1000,.12):0;then=now;
    state.d=clamp(state.d+dt*state.speed*(state.back?-1:1),0,index.total);
    if(now-last>800){last=now;sync()}else render();
    if(state.d<=0||state.d>=index.total){stop();sync();return;}
    frame=requestAnimationFrame(ride);
  }
  function play(){
    if(testing)return;
    if(playing){stop();sync();return;}
    if(state.back&&state.d<.01)state.d=index.total;
    if(!state.back&&state.d>=index.total-.01)state.d=0;
    playing=true;$("play").textContent="Ⅱ Pause";then=performance.now();
    frame=requestAnimationFrame(ride);
  }
  for(const [i,[label]] of shots.entries()){
    const b=document.createElement("button");b.type="button";b.id="shot"+i;b.textContent=label;
    b.onclick=()=>{stop();reset(i)};$("scenes").append(b);
  }
  for(const [id,title,min,max,step] of sliders){
    const label=document.createElement("label"),input=document.createElement("input"),output=document.createElement("output");
    Object.assign(input,{type:"range",min,max,step,id});output.id=id+"Out";
    label.append(title,input,output);$("sliders").append(label);
    input.oninput=()=>{state[id]=+input.value;sync()};
  }
  $("station").max=$("m").max=index.total;
  $("station").oninput=()=>{state.d=+$("station").value;sync()};
  $("m").onchange=()=>{state.d=clamp(+$("m").value,0,index.total);sync()};
  $("split").oninput=()=>{state.split=+$("split").value/1000;sync()};
  $("play").onclick=play;
  $("reset").onclick=()=>{stop();reset(state.shot)};
  $("compare").onchange=()=>{state.compare=$("compare").value;sync()};
  $("profile").onchange=()=>{state.profile=$("profile").value;if(state.compare==="snow")state.compare="control";sync()};
  $("plants").onchange=()=>{state.plants=+$("plants").value;sync()};
  $("trees").onchange=()=>{state.trees=$("trees").checked;sync()};
  $("shade").onchange=()=>{state.shadows=$("shade").checked;sync()};
  for(const [id,split] of [["old",1],["both",.45],["new",0]])$(id).onclick=()=>{state.split=split;sync()};
  for(const [id,back] of [["back",true],["forward",false]])$(id).onclick=()=>{Object.assign(state,{back,yaw:0});sync()};
  $("aim").onclick=()=>{
    stop();
    state.yaw=0;
    let a=render().yaw;
    if(Math.abs(a)>170){state.back=!state.back;a=render().yaw;}
    state.yaw=Math.round(a*10)/10;
    const seen=render();
    state.pitch=clamp(Math.round(10*(state.pitch+seen.elevation-seen.pitch-3))/10,-18,18);
    state.yaw=clamp(Math.round(10*(state.yaw+render().yaw))/10,-170,170);sync();
  };
  window.addEventListener("keydown",e=>{
    if(testing||e.ctrlKey||e.altKey||e.metaKey||["INPUT","BUTTON","SELECT","SUMMARY"].includes(e.target.tagName))return;
    if(e.key===" "){e.preventDefault();play();}
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){state.d=clamp(state.d+(e.key==="ArrowRight"?5:-5),0,index.total);sync();}
  });
  const credits=[index.frame+" · prepared ground "+index.hashes["render/touge_surface.glb"]?.slice(0,12)+" · "+viewer.renderer,
    "Loaded in "+load+" ms · "+(viewer.bytes/1048576).toFixed(1)+" MiB approximate browser buffers and RGBA textures for all comparisons · "+(viewer.aa?"multisampling":"alpha test")+".",
    "Both sides use Build 9 ground and side paving. Lean matches the prepared terrain. Refined adds hillside samples and shades snow from the same Sentinel-2 red band. The start view approximates the bonnet camera with a 75° horizontal lens. Build 10 sites use planned positions and nominal sizes. Foliage, lighting and haze are browser approximations.",
    ...new Set([...index.credit,...index.sources,...(index.native?.credit??[])])];
  for(const c of credits){const p=document.createElement("p");p.textContent=c;$("credits").append(p);}
  async function timing(){
    if(testing){cancel=true;return;}
    stop(); testing=true;cancel=false;
    const previous={...state},log=$("timing");
    log.hidden=false;
    $("perf").textContent="Stop timing";
    const controls=[...document.querySelectorAll("button,input,select")].filter(el=>el.id!=="perf"&&!el.disabled);
    controls.forEach(el=>el.disabled=true);
    const lines=[viewer.renderer+" · 1280 × 720 · 80° · shadows "+(state.shadows?"on":"off")+" · warm WebGL frame intervals (ms)"];
    try{
      canvas.width=1280;canvas.height=720;
      const cases=[["Before",1,0,"lean"],["Lean",0,1,"lean"],["Dense",0,2,"balanced"]];
      if(index.native)cases.push(["Build 10 sites",0,3,"refined"]);
      $("before").hidden=$("after").hidden=$("divider").hidden=true;
      for(let round=0;round<3;round++)
        for(let j=0;j<cases.length;j++){
          const [label,split,plants,profile]=cases[(j+round)%cases.length];
          Object.assign(state,{plants,profile,compare:"lean",split,trees:true,fov:80,yaw:0,pitch:-3,air:.65,height:1.32,lateral:0});
          const values=[];
          log.textContent=lines.join("\n")+"\nRunning pass "+(round+1)+" · "+label;
          for(const [d,reverse] of [[246,false],[5985,true],[3650,false],[12635,true]]){
            state.back=reverse;
            let t=0;
            for(let i=-14;i<=70;i++){
              if(cancel||document.hidden)throw Error("Timing interrupted");
              state.d=d+(reverse?-1:1)*i;
              viewer.draw(state);
              const now=await wait();
              if(i>0)values.push([now-t,state.d]);
              t=now;
            }
          }
          values.sort((a,b)=>a[0]-b[0]);
          const pct=p=>values[Math.ceil(p*values.length)-1][0].toFixed(1);
          lines.push((round+1)+" · "+label+"   median "+pct(.5)+"   p95 "+pct(.95)+"   >50 ms "+values.filter(x=>x[0]>50).length+"   max "+pct(1)+" near "+values.at(-1)[1]+" m");
        }
    }catch(e){lines.push(e.message);}
    finally{
      testing=false;Object.assign(state,previous);
      controls.forEach(el=>el.disabled=false);
      $("perf").textContent="Run timing";log.textContent=lines.join("\n");resize();sync();
    }
  }
  $("perf").onclick=timing;
  window.addEventListener("resize",()=>{clearTimeout(tick);tick=setTimeout(resize,120)});
  status("");resize();sync();
}
canvas.addEventListener("webglcontextlost",()=>status("The graphics context was lost. Reload to start again."));
main().catch(e=>status(e.message));
