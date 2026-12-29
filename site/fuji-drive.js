import {scene} from "./fuji-render.js";
import {direction,readPath} from "./fuji-model.mjs";
import {bearing,check,choose,eyes,label,partition,pathShape,projection,view} from "./fuji-drive-model.mjs";

const $=id=>document.getElementById(id);
const status=message=>{$("status").textContent=message;$("status").hidden=!message;};
const series="generated/fuji-drive/v2/", dir="generated/projects/skyline/history/b19/";
const read=async url=>{
  const response=await fetch(url);
  if(!response.ok)throw Error("The archived drive-by study is unavailable on this machine.");
  return response.arrayBuffer();
};
async function hash(data){
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),n=>n.toString(16).padStart(2,"0")).join("");
}
const json=data=>JSON.parse(new TextDecoder().decode(data));
const pick=(button,on)=>{button.classList.toggle("chosen",on);button.setAttribute("aria-pressed",String(on));};

async function start(){
  const [index,archive,road]=await Promise.all([series+"index.json",dir+"index.json",series+"path.bin"].map(read));
  const data=json(index), stage=check(data,json(archive),await hash(archive));
  if(await hash(road)!==stage.pathSha256)throw Error("Different survey path.");
  const paths=readPath(road,stage);
  const peak=data.peak.map((v,i)=>v-stage.origin[i]);
  const state=choose(data.clips,location.search);
  const clips=new Map(),buttons=[];
  const viewer=await scene($("scene"),dir,stage,status,{pathDir:series,partition});
  let frame=0,last=0,play=false;
  function save(){
    const p=new URLSearchParams({view:state.clip.id,t:state.offset.toFixed(2),eye:state.eye,
      air:state.air.toFixed(2),pin:+state.pin});
    history.replaceState(null,"","?"+p);
  }
  function draw(){
    const settings=view(state);
    settings.shadows=viewer.shadows;
    viewer.draw(settings);
    const {d,back}=settings;
    const pose=direction(paths,d,back,settings), loc=projection(pose,peak);
    const {readout,marker,story}=bearing(state);
    $("direction").textContent=back?"NORTHBOUND":"SOUTHBOUND";
    $("moved").textContent=d.toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:1})+" m";
    $("cursor").style.left=state.offset/2.4+"%";
    $("scrub").value=Math.round(state.offset);
    $("readout").textContent=readout;
    if($("story").textContent!==story)$("story").textContent=story;
    $("pinpoint").hidden=!loc||!state.pin;
    if(loc){
      $("pinpoint").style.left=loc.x*100+"%";$("pinpoint").style.top=loc.y*100+"%";
      $("pinpoint").classList.toggle("lost",marker!=="FUJI");
      $("pinpoint").textContent=marker;
    }
    $("stats").textContent=loc?"Peak "+loc.km.toFixed(1)+" km away":"Peak outside the frame";
    $("archive").href="pass.html?project=skyline&layer=reference&vs=19&map=0&clear=1&m="+d.toFixed(1)+"&yaw="+(back?180:0);
  }
  function sync(){
    for(const [clip,button] of clips)pick(button,state.clip===clip);
    buttons.forEach((button,i)=>pick(button,i===state.eye));
    $("scan").setAttribute("d",pathShape(state.clip.series[state.eye]));
    $("pin").checked=state.pin;$("air").value=state.air;$("airOut").value=state.air.toFixed(2);
    draw();save();
  }
  function stop(){
    cancelAnimationFrame(frame);play=false;$("play").textContent="▶ Ride";
    save();
  }
  function tick(now){
    state.offset=Math.min(240,state.offset+Math.max(0,now-last)*.020);
    last=now;draw();
    if(state.offset===240){stop();return;}
    frame=requestAnimationFrame(tick);
  }
  for(const dir of ["N","S"]){
    const h=document.createElement("h3");
    h.textContent=dir==="N"?"NORTHBOUND":"SOUTHBOUND";
    $("choices").append(h);
    for(const clip of data.clips.filter(c=>c.id.startsWith(dir))){
      const button=document.createElement("button");
      const place=document.createElement("span"),dist=document.createElement("small");
      place.textContent=label(clip.id)[0];dist.textContent=Number(clip.id.slice(1)).toLocaleString("en-US")+" m";
      button.append(place,dist);clips.set(clip,button);$("choices").append(button);
      button.onclick=()=>{stop();state.clip=clip;state.offset=120;sync();};
    }
  }
  eyes.forEach(([name],i)=>{
    const button=document.createElement("button");
    button.textContent=name;button.onclick=()=>{state.eye=i;sync();};
    buttons.push(button);$("eyes").append(button);
  });
  $("play").onclick=()=>{
    if(play){stop();return;}
    if(state.offset===120||state.offset===240)state.offset=0;
    play=true;$("play").textContent="Pause";
    last=performance.now();frame=requestAnimationFrame(tick);
  };
  $("scrub").oninput=e=>{if(play)stop();state.offset=Number(e.target.value);draw();};
  $("scrub").onchange=save;
  $("reset").onclick=()=>{stop();state.offset=120;sync();};
  $("air").oninput=e=>{state.air=Number(e.target.value);$("airOut").value=state.air.toFixed(2);draw();};
  $("air").onchange=save;
  $("pin").onchange=e=>{state.pin=e.target.checked;sync();};
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&play)stop();});
  $("scrub").disabled=$("play").disabled=false;
  sync();status("");
}
start().catch(e=>status(e.message));
