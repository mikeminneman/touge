import {checkSites, matchSite, cm, link} from "./edge-model.mjs";

const $=id=>document.getElementById(id);
const text=(id,val)=>{$(id).textContent=val};
const num=n=>n.toLocaleString("en-US",{maximumFractionDigits:1});
const range=s=>num(s.start_m)+"–"+num(s.end_m)+" m";

async function read(name){
  const r=await fetch("generated/projects/skyline/"+name+".json",{cache:"no-store"});
  if(!r.ok)throw Error("Missing survey");
  return r.json();
}

function chart(path,sites,select){
  const map=$("map"), ns="http://www.w3.org/2000/svg";
  function add(tag,attrs,label=""){
    const node=document.createElementNS(ns,tag);
    for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
    node.textContent=label;
    map.append(node);
    return node;
  }
  // Scale both axes uniformly. The route is drawn in the local ENU frame.
  const x=path.map(p=>p[1]),y=path.map(p=>p[2]);
  const lo=Math.min(...x),hi=Math.max(...x),south=Math.min(...y),north=Math.max(...y);
  const scale=Math.min(235/(hi-lo),480/(north-south));
  const project=([u,v])=>[150+(u-(hi+lo)/2)*scale,266-(v-(north+south)/2)*scale];
  const trace=path.filter((p,k)=>k%8===0||k===path.length-1)
    .map(p=>project([p[1],p[2]]).map(n=>n.toFixed(2)).join(",")).join(" ");
  for(let i=0;i<300;i+=scale*1000)
    add("path",{d:"M"+i+" 0v560",stroke:"#1a343a"});
  for(let j=0;j<560;j+=scale*1000)
    add("path",{d:"M0 "+j+"h300",stroke:"#1a343a"});
  add("polyline",{points:trace,fill:"none",stroke:"#659994","stroke-width":2.4,"stroke-linejoin":"round"});
  add("text",{x:28,y:20,fill:"#cbdfdf","font-size":13},"Nagao");
  add("text",{x:285,y:534,"text-anchor":"end",fill:"#cbdfdf","font-size":13},"Hakone Pass");
  const points=sites.map(s=>{
    const [cx,cy]=project(s.xy);
    const node=add("circle",{cx,cy,r:5,fill:s.severity==="high"?"#ff976e":"#ccdde0",stroke:"#10282e"});
    return {s,cx,cy,node};
  });
  const ring=add("circle",{r:11,fill:"none",stroke:"#7ffde8","stroke-width":2.5});
  let enabled=points;
  map.onclick=e=>{
    const transform=map.getScreenCTM();
    if(!transform)return;
    const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform(transform.inverse());
    const dist=p=>Math.hypot(p.cx-x,p.cy-y);
    const pick=enabled.reduce((a,b)=>dist(a)<dist(b)?a:b);
    if(dist(pick)<24)select(pick.s);
  };
  return (s,high)=>{
    enabled=points.filter(p=>!high||p.s.severity==="high");
    for(const p of points)p.node.setAttribute("opacity",enabled.includes(p)?"1":".2");
    const {cx,cy}=points[s.id];
    ring.setAttribute("cx",cx);ring.setAttribute("cy",cy);
  };
}

async function start(){
  const [data,road,archive]=await Promise.all([read("edge"),read("ride/index"),read("history/b27/index")]);
  const all=checkSites(data,road,archive),priority=all.filter(s=>s.severity==="high");
  const url=new URL(location.href);
  const requested=Number(url.searchParams.get("m")??9947.6);
  let filtered=false,active=null,list=all;
  const highlight=chart(road.path,all,select);
  text("status",all.length+" sections · "+num(all.reduce((n,s)=>n+s.observations,0))+" ground readings · "+num(data.total_rows)+" road rows screened");
  text("wheelSpec","Each return is compared at its measured position with the ground mesh and a rigid tyre, "+Math.round(data.wheel.width_m*1000)+" mm wide with a "+Math.round(data.wheel.radius_m*1000)+" mm radius, aligned with the road.");
  for(const rule of data.limits){
    const li=document.createElement("li");li.textContent=rule;$("limits").append(li);
  }
  text("all","All "+all.length);
  text("high","Priority "+priority.length);
  $("high").disabled=!priority.length;
  const buttons=all.map(s=>{
    const b=document.createElement("button");b.dataset.severity=s.severity;
    const station=document.createElement("span"),side=document.createElement("small"),count=document.createElement("span");
    station.textContent=range(s);side.textContent=s.side;count.textContent=s.observations+" pts";
    b.append(station,side,count);
    b.onclick=()=>select(s);
    return b;
  });
  function select(s){
    active=s;
    highlight(s,filtered);
    for(const [i,b] of buttons.entries())b.setAttribute("aria-current",String(i===s.id));
    const b=buttons[s.id],box=$("runs");
    const dy=b.getBoundingClientRect().top-box.getBoundingClientRect().top;
    if(dy<0||dy+b.offsetHeight>box.clientHeight)box.scrollTop+=dy-box.clientHeight/2+b.offsetHeight/2;
    const high=s.severity==="high";
    text("priority",(high?"Priority":"Review")+" · "+s.side+" side · "+(list.indexOf(s)+1)+" of "+list.length);
    $("priority").style.color=high?"var(--high)":"var(--soft)";
    text("station",range(s));
    text("count",num(s.observations)+" ground readings cover "+s.covered_rows+" of "+s.rows+" flagged rows.");
    text("median",cm(s.surface_median_m));text("upper",cm(s.surface_p90_m));
    text("wheel",cm(s.median_m));text("wheelUpper",cm(s.p90_m));
    text("basis",s.missing_sheets.length?"Some survey tiles are missing.":high?
      "At least 20 readings and a median ground difference of 15 cm or more put this section first for inspection.":
      !s.observations?"There are no paired readings for this section.":
      s.observations<20?"Fewer than 20 measurements. Keep this section open for review.":"The median ground difference is below 15 cm. Local outliers can still matter.");
    $("drive").href=link(s);
    url.searchParams.set("m",s.m.toFixed(2));history.replaceState(null,"",url);
    text("share","Copy link");
  }
  function filter(high,choice){
    filtered=high;
    list=high?priority:all;
    $("runs").replaceChildren(...list.map(s=>buttons[s.id]));
    $("all").setAttribute("aria-pressed",String(!high));
    $("high").setAttribute("aria-pressed",String(high));
    select(list.includes(choice)?choice:matchSite(list,choice.m));
  }
  $("body").hidden=false;
  $("all").onclick=()=>filter(false,active);
  $("high").onclick=()=>filter(true,active);
  for(const [id,delta] of [["next",1],["prev",-1]]){
    $(id).onclick=()=>select(list[(list.indexOf(active)+delta+list.length)%list.length]);
  }
  $("share").onclick=async()=>{
    try{await navigator.clipboard.writeText(url.href);text("share","Copied")}
    catch{window.prompt("Copy the link",url.href)}
  };
  filter(false,matchSite(all,Number.isFinite(requested)?requested:9947.6));
}
start().catch(()=>{
  $("body").hidden=true;
  text("status","Survey unavailable or mismatched. Regenerate the shoulder review with the registered Build 27 road.");
});
