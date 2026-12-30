import {stageRenderer} from "./stage-render.js";

const root="generated/projects/skyline/";
const sceneDir=root+"history/b43/", folder=root+"lake-finish/";
const tiles={
  original:["touge_lake.png","d701cd6052462d75652d1caa471018a52c9ccf89d401a6f776706813b38a57dd"],
  slate:["slate.png","9ab9fa3ae59a06c49b722363d30e41420493947e6d7de7d874d0d544a538b101"],
  deep:["deep.png","a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42"]
};
const poses={lane:[11679.12169,11690.55308,0],bank:[11679.12169,11690.55308,-39],south:[13779.90761,13792.56736,-101]};
const names={original:"Build 43",slate:"Slate",deep:"Deep Blue"};
function expect(ok){
  if(!ok)throw Error("Lake study needs the matching Build 43 surface, geometry and water tiles.");
}
async function checked(url,sha){
  const reply=await fetch(url);
  expect(reply.ok);
  const digest=await crypto.subtle.digest("SHA-256",await reply.arrayBuffer());
  expect(Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,"0")).join("")===sha);
}
export async function register(scene,ride){
  const lake=scene.meshes.filter(t=>t.name==="touge_lake");
  expect(scene.archive===43 && scene.project==="skyline" && scene.frame===ride.frame &&
    scene.frame==="a4d5ebe7fbf8424ccc68" && scene.surface==="visual" &&
    scene.hashes?.["collision.glb"]==="eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56" &&
    lake.length===1 && lake[0].indices===3672 && lake[0].file==="touge_lake.bin" &&
    lake[0].sha256==="9bc6feafd86dd0715b1a6ebb47c882a5b42878ea03c9f875aa0886b1447a1c97" &&
    lake[0].texture===tiles.original[0] && lake[0].texture_sha256===tiles.original[1]);
  for(const [distance,guide] of Object.values(poses)){
    expect(ride.path.some(p=>Math.abs(p[0]-distance)<.001 && Math.abs(p[7]-guide)<.001));
  }
  await Promise.all([checked(sceneDir+lake[0].file,lake[0].sha256),...Object.entries(tiles).map(
    ([key,[file,sha]])=>checked((key==="original"?sceneDir:folder)+file,sha))]);
}
export function settings(view,tone,offset=0){
  expect(Object.hasOwn(poses,view)&&Object.hasOwn(tiles,tone)&&Number.isFinite(offset)&&Math.abs(offset)<=40);
  const [d,,yaw]=poses[view];
  return {trees:true,rail:true,height:1.4,lateral:-1.45,grade:[1,1,1,0],pitch:-6,yaw,fov:81,distance:d+offset,
    overrides:tone==="original"?{}:{touge_lake:tiles[tone][0]}};
}
const el=id=>document.getElementById(id);
async function main(){
  const json=file=>fetch(file).then(r=>{expect(r.ok);return r.json()});
  const [scene,ride]=await Promise.all([json(sceneDir+"index.json"),json(root+"ride/index.json")]);
  await register(scene,ride);
  const canvas=el("water"),message=el("message");
  const draw=await stageRenderer(canvas,{...scene,path:ride.path},sceneDir,t=>message.textContent=t);
  await draw.preload([tiles.slate[0],tiles.deep[0]],folder);
  const params=new URLSearchParams(location.search);
  let view=params.get("view")||"lane",tone=params.get("tone")||"deep",hold=false;
  let playing=false, before=0, frame, travel=0;
  const range=el("travel");
  function show(){
    const selected=hold?"original":tone;
    const d=Number(range.value);
    const current=settings(view,selected,d);
    draw(current);
    const i=ride.path.findIndex(p=>p[0]>=current.distance),a=ride.path[i-1],b=ride.path[i];
    const guide=a[7]+(current.distance-a[0])*(b[7]-a[7])/(b[0]-a[0]);
    el("readout").textContent=names[selected]+" · "+Math.round(guide).toLocaleString("en-US")+" m";
    for(const b of document.querySelectorAll("[data-view]"))b.setAttribute("aria-pressed",String(b.dataset.view===view));
    for(const b of document.querySelectorAll("[data-tone]"))b.setAttribute("aria-pressed",String(b.dataset.tone===selected));
  }
  function stop(){cancelAnimationFrame(frame);playing=false;el("ride").textContent="Ride"}
  function animate(time){
    if(!playing)return;
    const dt=Math.max(0,Math.min(.1,(time-before)/1000));
    before=time;
    // Keep sub-step motion between frames on high-refresh displays.
    travel=Math.min(40,travel+dt*12);
    range.value=travel;
    show();
    if(travel>=40)stop();
    else frame=requestAnimationFrame(animate);
  }
  el("ride").onclick=()=>{
    if(playing)return stop();
    if(Number(range.value)>=40)range.value=-40;
    travel=Number(range.value);
    playing=true;before=performance.now();el("ride").textContent="Pause";
    frame=requestAnimationFrame(animate);
  };
  range.oninput=()=>{stop();show()};
  el("reset").onclick=()=>{stop();range.value=0;show()};
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>{view=b.dataset.view;el("reset").click()};
  for(const b of document.querySelectorAll("[data-tone]"))b.onclick=()=>{tone=b.dataset.tone;show()};
  const compare=value=>{if(value!==hold){hold=value;show()}};
  for(const target of [canvas,el("hold")]){
    target.onpointerdown=e=>{target.setPointerCapture(e.pointerId);compare(true)};
    target.onlostpointercapture=()=>compare(false);
  }
  window.addEventListener("keydown",e=>{if(e.code==="KeyO"&&!e.ctrlKey&&!e.metaKey)compare(true)});
  window.addEventListener("keyup",e=>{if(e.code==="KeyO")compare(false)});
  window.addEventListener("blur",()=>{stop();compare(false)});
  new ResizeObserver(show).observe(canvas);
  show();message.hidden=true;el("readout").hidden=false;el("ride").disabled=false;
}
if(typeof document!=="undefined")main().catch(e=>el("message").textContent=e.message);
