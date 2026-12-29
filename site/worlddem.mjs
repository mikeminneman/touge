const file="generated/projects/skyline/worlddem/index.json";
export const digest="c7e4dbf207c8e92a3348e5ce420bc2d296fd7167b233f1e0f19088fe498f21ff";
const $=id=>document.getElementById(id);
const set=(id,v)=>{$(id).textContent=v;};
const clamp=i=>Math.max(0, Math.min(i,1919));

export function azimuth(column,centre,fov=80,width=1920){
  const t=(2*(column+.5)/width-1)*Math.tan(fov*Math.PI/360);
  return (centre+Math.atan(t)*180/Math.PI+360)%360;
}

export function inspect(view,column){
  const i=clamp(Math.round(column));
  const move=view.glo30[i]-view.mapzen[i];
  const label=(move>0?"+":"")+move.toFixed(2)+" px";
  return {column:i,move,label,bearing:azimuth(i,view.bearing)};
}

function path(values,y,scale){
  return values.map((v,i)=>(i?"L":"M")+(i+.5)+" "+(y-v*scale).toFixed(3)).join("");
}

async function main(){
  const response=await fetch(file,{cache:"no-store"});
  if(!response.ok)throw Error("Build the local elevation comparison to see this page.");
  const bytes=await response.arrayBuffer();
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  if(hash!==digest)throw Error("This comparison differs from the reviewed terrain study.");
  const {views,credit,terms,stats}=JSON.parse(new TextDecoder().decode(bytes));
  const choice=$("view"),slider=$("column");
  for(const v of views)choice.add(new Option(v.label,v.key));
  set("notice",credit);
  $("terms").href=terms;
  set("geometry","Only "+stats.posts.toLocaleString("en-US")+" distant terrain vertices and their lower skirt copies change. The first kilometre from the road and 250 m around Lake Ashi stay fixed.");
  set("summit","Highest sampled Fuji vertex on this mesh · "+stats.peak_m.map(v=>v.toFixed(2)).join(" → ")+" m. At the exact Kengamine reference coordinates the two source rasters yield "+stats.summit_m.map(v=>v.toFixed(2)).join(" → ")+" m. The summit reference is 3,776 m.");
  let view,diff;
  function cursor(column){
    const v=inspect(view,column);
    slider.value=v.column;
    for(const line of document.querySelectorAll(".cross")){
      line.setAttribute("x1",v.column+.5);
      line.setAttribute("x2",v.column+.5);
    }
    const text="Column "+(v.column+1)+" · "+v.bearing.toFixed(2)+"° grid · "+v.label;
    set("cursor",text);
    slider.setAttribute("aria-valuetext",text);
  }
  function layers(){
    const a=$("mapzen").checked,b=$("glo30").checked;
    $("mapzen").disabled=!b;
    $("glo30").disabled=!a;
    $("control").style.display=a?"":"none";
    $("trial").style.display=b?"":"none";
    $("trial").style.strokeDasharray=a?"9 6":"none";
    $("land").setAttribute("d",$(a?"control":"trial").getAttribute("d")+" L1920 600H0Z");
  }
  function show(){
    view=views.find(v=>v.key===location.hash.slice(1))??views[0];
    choice.value=view.key;
    const {summary:s}=view;
    diff=view.glo30.map((v,i)=>v-view.mapzen[i]);
    set("status",view.key==="hakone"?"Across Lake Ashi, the changes are most visible along the outer slopes.":"The two ridgelines nearly overlap. Inspect the lower plot to find the differences.");
    set("lens",view.station.toLocaleString("en-US")+" m along road · "+view.bearing.toFixed(2)+"° grid · 80° lens");
    set("count",s.over_one+" / 1,920");
    set("p95",s.p95.toFixed(2)+" px");
    set("max",s.maximum.toFixed(2)+" px");
    $("control").setAttribute("d",path(view.mapzen,550,1));
    $("trial").setAttribute("d",path(view.glo30,550,1));
    $("change").setAttribute("d",path(diff,120,25));
    layers();
    cursor(959);
  }
  slider.oninput=()=>cursor(+slider.value);
  $("plots").onpointermove=e=>{
    const r=$("plots").getBoundingClientRect();
    cursor((e.clientX-r.left)*1920/r.width-.5);
  };
  $("worst").onclick=()=>cursor(diff.reduce((best,v,i)=>Math.abs(v)>Math.abs(diff[best])?i:best,0));
  choice.onchange=()=>{history.replaceState(null,"","#"+choice.value);show();};
  window.addEventListener("hashchange",show);
  $("mapzen").onchange=$("glo30").onchange=layers;
  choice.disabled=false;
  show();
  $("analysis").hidden=false;
}
if(typeof document!=="undefined")main().catch(error=>set("status",error.message));
