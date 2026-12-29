import {readTiming,timingFor} from "./gate-timing.mjs";

const base="generated/projects/skyline/";
const contexts={lane:"Road view",reverse:"Wrong way",off:"Off route",uncertain:"Viewpoint uncertain",finish:"Finish recorded",start:"Start line"};
const hash=value=>typeof value==="string" && /^[0-9a-f]{64}$/.test(value);
export function validRun(id) {
  return typeof id==="string" && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(id);
}

export function checkedBuild(id,run,history) {
  if(!validRun(id)||run?.id!==id||!Number.isInteger(run.build)||run.build<1||run.build>9999||
     !Array.isArray(history?.builds)||!run.frame||!Array.isArray(run.frames)||!run.frames.length)return null;
  const found=history.builds.filter(b=>b.number===run.build);
  if(found.length!==1||!["manifest","stage","collision"].every(k=>hash(run[k])&&run[k]===found[0][k]))return null;
  const seen=new Set();
  for(const [i,f] of run.frames.entries()){
    if(f?.file!==String(i+1).padStart(3,"0")+".jpg"||!hash(f.sha256)||seen.has(f.sha256)||
       !Object.hasOwn(contexts,f.context)||typeof f.tag!=="string"||!f.tag.trim()||typeof f.note!=="string"||
       !Number.isFinite(f.km)||f.km<0||!/^\d\d:[0-5]\d\.\d{3}$/.test(f.clock)||
       (i&&f.clock<=run.frames[i-1].clock)||
       !(f.penalty===null||Number.isInteger(f.penalty)&&f.penalty>=0))return null;
    seen.add(f.sha256);
  }
  return found[0];
}

// The timestamp determines order. The displayed kilometres may decrease.
// Off-route and reverse frames have no reliable forward camera pose.
export function vicinity(f,timing,build){
  if(!timing||!["lane","start","finish"].includes(f.context))return null;
  let km=f.km;
  if(f.context==="finish"){
    if(Math.abs(km-timing.finishKm)>.051)return null;
    km=timing.finishKm;
  } else if(f.context==="start"&&km!==0)return null;
  const m=timing.guideAtKm(km);
  if(!Number.isFinite(m))return null;
  return "pass.html?"+new URLSearchParams({
    project:"skyline",layer:"reference",vs:build,m:Math.round(m),map:0,tolls:0
  });
}

export function selectedFrames(frames,tag){
  return frames.map((f,i)=>({number:i+1,...f})).filter(f=>!tag||f.tag===tag);
}

// Curated comparison cameras for this drive only. A rounded HUD reading cannot
// recover a camera pose, especially when the car is looking into the bank.
const nagaoViews=["driver","meadow","bend","bank","bend","close",null,"toll","toll"];
const isNagao=run=>run.id==="nagao-grass"&&run.build===43&&run.frames.length===nagaoViews.length;
export function driveStudy(run,number){
  if(!isNagao(run))return null;
  const view=nagaoViews[number-1];
  if(!view)return null;
  if(view==="toll")return {label:"Toll study",href:"index.html#m/4/toll-approaches"};
  return {label:"Grass study",href:"grass.html?pilot=nagao#"+view};
}

async function getJson(url){
  const response=await fetch(url,{cache:"no-store"});
  if(!response.ok)throw Error("Unavailable local archive");
  return response.json();
}
const $=id=>document.getElementById(id);
const put=(id,text)=>{$(id).textContent=text;};
async function boot(){
  const id=new URLSearchParams(location.search).get("run")??"morning43";
  if(!validRun(id))throw Error("Unknown drive");
  const root=base+"runs/"+id+"/";
  const [run,history,clock]=await Promise.all([getJson(root+"index.json"),getJson(base+"builds.json"),readTiming()]);
  const build=checkedBuild(id,run,history);
  if(!build)throw Error("Mismatched archive");
  const timing=timingFor(clock,build,run);
  const frames=run.frames;
  const nagao=isNagao(run);
  const title=nagao?"Nagao grass drive":"Build "+run.build;
  if(nagao){
    put("heading",title);
    put("scene","Build 43 road ↗");
    $("comparisons").hidden=false;
  }
  const topics=$("topic"),strip=$("strip");
  for(const t of new Set(frames.map(f=>f.tag)))topics.add(new Option(t,t));
  const thumbs=frames.map((f,i)=>{
    const button=document.createElement("button");
    const image=new Image();
    image.loading="lazy";
    image.alt="";
    image.src=root+f.file;
    const text=document.createElement("span");
    text.textContent="#"+(i+1)+" · "+f.km.toFixed(1)+" km";
    button.title=f.tag+" · "+f.clock;
    button.setAttribute("aria-label","Frame "+(i+1)+", "+button.title);
    button.append(image,text);
    button.onclick=()=>show(i+1);
    return button;
  });
  let selected,visible,revision=0,photo;
  // Do not carry an old image across a failed load or a fast change of selection.
  async function display(f){
    const key=++revision;
    $("shot").hidden=true;
    $("zoom").removeAttribute("href");
    $("error").hidden=true;
    if(photo)URL.revokeObjectURL(photo);
    try{
      const response=await fetch(root+f.file);
      if(!response.ok)throw Error();
      const bytes=await response.arrayBuffer();
      const digest=await crypto.subtle.digest("SHA-256",bytes);
      if([...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("")!==f.sha256)throw Error();
      if(key!==revision)return;
      photo=URL.createObjectURL(new Blob([bytes],{type:"image/jpeg"}));
      const img=$("shot");
      img.src=photo;
      img.alt=f.note;
      await img.decode();
      if(key!==revision)return;
      img.hidden=false;
      $("zoom").href=root+f.file;
    }catch{
      if(key!==revision)return;
      put("error","The original is missing or has changed. Check the private archive.");
      $("error").hidden=false;
    }
  }
  function filter(){
    visible=selectedFrames(frames,topics.value);
    strip.replaceChildren(...visible.map(f=>thumbs[f.number-1]));
    put("count",visible.length+" of "+frames.length+" frames");
  }
  function show(n){
    if(!Number.isInteger(n)||n<1||n>frames.length)n=1;
    if(topics.value&&frames[n-1].tag!==topics.value){topics.value="";filter();}
    selected=visible.findIndex(f=>f.number===n);
    const f=visible[selected];
    historyReplace(n);
    put("position","Frame "+n+" / "+frames.length);
    put("context",contexts[f.context].toUpperCase());
    put("topicLabel",f.tag);
    put("time",f.clock);
    put("penalty",f.penalty===null?"—":"+"+f.penalty.toFixed(3));
    put("distance",f.km.toFixed(1)+" km");
    put("observation",f.note);
    const url=vicinity(f,timing,run.build);
    $("scene").hidden=!url;
    if(url)$("scene").href=url;
    else $("scene").removeAttribute("href");
    const study=driveStudy(run,n);
    $("study").hidden=!study;
    if(study){
      $("study").href=study.href;
      put("study",study.label+" ↗");
    }else $("study").removeAttribute("href");
    const estimate=!timing?"No matching gate data.":!url?"No reliable forward position for this view.":f.context==="finish"?"Opens the timing gate. The car may have passed it.":"Approximate forward view from the rounded HUD distance.";
    put("estimate",estimate+(study?" The study uses a separate camera.":""));
    $("previous").disabled=selected===0;
    $("next").disabled=selected===visible.length-1;
    $("last").disabled=n===frames.length;
    strip.querySelector("[aria-current]")?.removeAttribute("aria-current");
    const active=thumbs[n-1];
    active.setAttribute("aria-current","true");
    strip.scrollLeft+=active.getBoundingClientRect().left-strip.getBoundingClientRect().left-(strip.clientWidth-active.offsetWidth)/2;
    display(f);
  }
  function historyReplace(n){
    window.history.replaceState(null,"","#"+n);
    document.title="Touge · "+title+" · Frame "+n;
  }
  function step(delta){
    const f=visible[selected+delta];
    if(f)show(f.number);
  }
  $("previous").onclick=()=>step(-1);
  $("next").onclick=()=>step(1);
  $("last").onclick=()=>show(frames.length);
  topics.onchange=()=>{filter();show(visible[0].number);};
  window.addEventListener("keydown",e=>{
    if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.target===topics)return;
    if(e.key==="ArrowLeft"||e.key==="ArrowRight"){
      e.preventDefault();step(e.key==="ArrowRight"?1:-1);
    }
  });
  window.addEventListener("hashchange",()=>show(Number(location.hash.slice(1))));
  put("status","Build "+run.build+(nagao?" base":"")+" · "+frames.length+" local screenshots");
  $("run").hidden=false;
  filter();
  show(Number(location.hash.slice(1)));
}

if(typeof document!=="undefined"){
  boot().catch(()=>put("status","No matching local drive. Check the selection and build archive."));
}
