import {catalogue,profiles,shortlist,slice,validateIndex} from "./art-routes-model.mjs";

const root="generated/art-routes/", params=new URLSearchParams(location.search);
const $=id=>document.getElementById(id);
const text=(id,x)=>{$(id).textContent=x;};
const fmt=(n,d=0)=>n.toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const percent=v=>fmt(100*v)+"%";
const sign=z=>(z>0?"+":"")+fmt(z,1);

let sequence=0,routes,source,model,row=0,selected=3,prevURL;
function problem(e){
  $("page").hidden=true;$("alert").hidden=false;
  text("alert",e.message);
}
async function verified(url,sha){
  const r=await fetch(url);
  if(!r.ok)throw Error("Missing local profile. Rerun scripts.road_art for this project.");
  const buffer=await r.arrayBuffer();
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",buffer));
  const hex=Array.from(digest,b=>b.toString(16).padStart(2,"0")).join("");
  if(hex!==sha)throw Error("This route has changed. Regenerate the profile before comparing it.");
  return buffer;
}

function showOverview(){
  const c=$("profile"),w=c.width=2000,h=c.height=210;
  const ctx=c.getContext("2d");
  const sx=m=>(m-source.min)/(source.max-source.min)*w;
  const terrain=model.type==="terrain";
  const bottom=terrain?h:h-60;
  const sy=z=>bottom-8-(z-source.lo)/Math.max(1,source.hi-source.lo)*(bottom-18);
  ctx.clearRect(0,0,w,h);
  ctx.beginPath();ctx.moveTo(0,bottom);
  for(let i=0;i<source.rows;i++){
    const r=source.row(i);
    ctx.lineTo(sx(r[0]),sy(r[1]));
  }
  ctx.lineTo(w,bottom);ctx.fillStyle="#dfebdf";ctx.fill();
  ctx.lineWidth=3;ctx.strokeStyle="#205345";ctx.stroke();
  if(terrain)return;
  for(const section of model.windows){
    for(const [i,name] of ["left","right"].entries()){
      const t=section[name],x=sx(section.from),width=Math.max(1,sx(section.to)-x-1);
      ctx.fillStyle="#edf0e6";
      ctx.fillRect(x,h-51+27*i,width,24);
      ctx.fillStyle="rgba(25,93,64,"+(.04+.96*t.upper/t.samples)+")";
      ctx.fillRect(x,h-51+27*i,width,24);
      const f=24*t.unknown/t.samples;
      if(f>0){
        ctx.fillStyle="#ab7348";
        ctx.fillRect(x,h-27+27*i-Math.max(f,1),width,Math.max(f,1));
      }
    }
  }
}

const ns="http://www.w3.org/2000/svg";
function elem(parent,tag,attrs,content){
  const el=document.createElementNS(ns,tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  if(content!=null)el.textContent=content;
  parent.append(el);return el;
}
function label(parent,x,y,title,anchor="middle",ink="#546b61",size=13){
  return elem(parent,"text",{x,y,"text-anchor":anchor,fill:ink,"font-size":size},title);
}
function band(s){return !s.known?"#a3aca7":s.high?"#205345":s.mid?"#55885a":s.low?"#afae5b":"#bb967b";}
function classification(s){
  if(!s.known)return s.ambiguous?"Ambiguous station":"Unknown ground";
  const words=[];
  if(s.low)words.push("low");
  if(s.mid)words.push("middle");
  if(s.high)words.push("upper");
  return words.length?"Repeated "+words.join(" + ")+" returns":"Ground only in this sample";
}

function plot(r,sites){
  const svg=$("cross");
  svg.replaceChildren();
  // A one-to-one section with measured width, relative height, and gaps.
  const right=r[2],left=r[3],dzLeft=r[5]-r[1],dzRight=r[4]-r[1];
  const xs=Math.min(874/(32+left+right),178/Math.max(8,2*Math.max(Math.abs(dzRight),Math.abs(dzLeft),...sites.map(v=>Math.abs(v.z)))));
  const sx=x=>480+(x+(left-right)/2)*xs,sy=z=>163-z*xs;
  const l=sx(-left),h=sx(right);
  for(const elev of [-20,-10,-5,-2,0,2,5,10,20]){
    const y=sy(elev);
    if(y<23||y>263||xs<8&&Math.abs(elev)===2)continue;
    elem(svg,"line",{x1:44,x2:924,y1:y,y2:y,stroke:elev===0?"#bac8bd":"#e2e9df","stroke-dasharray":elev===0?"0":"3 5"});
    label(svg,39,y+4,(elev>0?"+":"")+elev+" m","end","#748a7e",11);
  }
  const road=[[-left,dzLeft],[0,0],[right,dzRight]];
  const pavement=road.map(([x,z])=>[sx(x),sy(z)]);
  elem(svg,"polygon",{points:[...pavement,[h,sy(dzRight)+8],[l,sy(dzLeft)+8]].map(a=>a.join(",")).join(" "),fill:"#4f595a"});
  elem(svg,"path",{d:"M"+sx(0)+" 44V252",stroke:"#91a29a","stroke-dasharray":"3 6"});
  label(svg,(l+h)/2,123,fmt(left+right,2)+" m","middle","#173b32",15);
  label(svg,72,15,"LEFT","middle","#375348",12);
  label(svg,880,15,"RIGHT","middle","#375348",12);
  label(svg,480,15,"Facing forward","middle","#375348",12);
  label(svg,480,306,"Setback from pavement in metres","middle","#546b61",12);
  if(!sites.length){
    for(const x of [200,760])label(svg,x,200,"Roadside survey unavailable");
    return;
  }
  for(const side of ["left","right"]){
    const items=sites.filter(s=>s.side===side).sort((a,b)=>a.distance-b.distance);
    const edge=side==="left"?{x:-left,z:dzLeft}:{x:right,z:dzRight};
    let last=edge;
    for(const s of items){
      if(s.known&&last){
        const x1=sx(last.x),x2=sx(s.x);
        elem(svg,"polygon",{points:[[x1,sy(last.z)],[x2,sy(s.z)],[x2,259],[x1,259]].map(a=>a.join(",")).join(" "),fill:"#e8ece0"});
        elem(svg,"line",{x1,x2,y1:sy(last.z),y2:sy(s.z),stroke:"#8c8466","stroke-width":1.7});
      }
      last=s.known?s:null;
    }
  }
  const chosen=s=>{
    selected=sites.indexOf(s);
    for(const [i,el] of svg.querySelectorAll("g[role=button]").entries())el.classList.toggle("active",i===selected);
    const where=(s.side==="left"?"Left":"Right")+" · "+s.distance+" m from edge";
    const obs=s.known?sign(s.z)+" m from centre · "+sign(s.slope)+"° outward · ":"";
    const trial=s.known?" · Understory "+percent(s.living)+" · Shade "+percent(s.shade):" · Held out";
    text("reading",where+" · "+obs+classification(s)+trial);
  };
  for(const [i,s] of sites.entries()){
    const x=sx(s.x),y=s.known?sy(s.z):163;
    const a=sites[i-1],b=sites[i+1];
    const x0=!a||a.side!==s.side?x-7:Math.max(x-22,(sx(a.x)+x)/2);
    const x1=!b||b.side!==s.side?x+7:Math.min(x+22,(sx(b.x)+x)/2);
    const group=elem(svg,"g",{role:"button",tabindex:0,"aria-label":s.side+" "+s.distance+" metres. "+classification(s)});
    elem(group,"rect",{class:"focus",x:x0,y:31,width:x1-x0,height:251,rx:2,fill:"transparent"});
    if(s.known)elem(group,"circle",{cx:x,cy:y,r:4.4,fill:band(s),stroke:"#fff","stroke-width":1});
    else label(group,x,y+5,"×","middle","#828f86",17);
    for(const [k,c] of [[s.high,"#205345"],[s.mid,"#55885a"],[s.low,"#afae5b"]].entries()){
      elem(group,"rect",{x:x-4.5,y:32+12*k,width:9,height:9,rx:2,fill:c[0]?c[1]:s.known?"#e6ebe4":"#c4cdca"});
    }
    if([1.5,4,9,16].includes(s.distance))label(group,x,278,String(s.distance));
    group.onclick=()=>chosen(s);
    group.onpointerenter=()=>chosen(s);
    group.onfocus=()=>chosen(s);
    group.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();chosen(s);}};
  }
  chosen(sites[selected]);
}

function redraw(i){
  row=Math.max(0,Math.min(source.rows-1,i));
  const r=source.row(row),sites=slice(r),m=r[0];
  $("marker").style.left=(100*(m-source.min)/(source.max-source.min))+"%";
  $("position").value=row;
  $("position").setAttribute("aria-valuetext",fmt(m,1)+" guide metres");
  $("metres").value=Number(m.toFixed(3));
  text("measure","Guide "+fmt(m,1)+" m · road centre "+fmt(r[1],2)+" m · 1:1 section");
  text("support",sites.length?sites.filter(s=>s.known).length+" of 16 supported":"Terrain only");
  const drive=model.project==="skyline"&&model.frame==="a4d5ebe7fbf8424ccc68"&&model.type==="linked";
  const strip=model.type==="section"&&model.probe?.state==="tested"&&model.probe?.display?.tile;
  $("open").hidden=!(drive||strip);
  if(strip)$("open").href="art-strip.html?project="+model.project+"&m="+m.toFixed(3);
  if(drive)$("open").href="art-pass.html?m="+m.toFixed(3)+"&yaw=0&pitch=-5&split=50";
  plot(r,sites);
  const query="?project="+encodeURIComponent(model.project)+"&m="+m.toFixed(3);
  if(query!==prevURL){
    prevURL=query;
    clearTimeout(redraw.timer);
    redraw.timer=setTimeout(()=>history.replaceState(null,"",query),160);
  }
}

function summarize(){
  const geo=model.type==="terrain",measure=model.probe;
  text("extent",routes.length+" local routes · "+fmt(model.windows.length)+" intervals on this guide · "+fmt(source.rows)+" profiles");
  text("range","Centre elevation "+fmt(source.lo,1)+"–"+fmt(source.hi,1)+" m");
  const ends=$("ends").children;
  ends[0].textContent=fmt(model.start,1)+" m";
  ends[1].textContent=geo?"Route elevation":"Upper returns · left above right · amber marks gaps";
  ends[2].textContent=fmt(model.end,1)+" m";
  $("position").max=source.rows-1;
  $("metres").min=source.min;
  $("metres").max=source.max;
  $("find").replaceChildren();
  for(const option of shortlist(model)){
    const b=document.createElement("button");
    b.type="button";
    b.textContent=option.name+" · "+fmt(option.from);
    b.title=option.side+" bank · "+fmt(option.count)+" of "+fmt(option.total)+" addresses";
    b.onclick=()=>{
      let hit=source.station((option.from+option.to)/2),score=0;
      for(let j=source.station(option.from);j<=source.station(option.to);j++){
        const list=slice(source.row(j));
        const v=list.filter(s=>s.side===option.side&&(
          option.metric==="unknown"?!s.known:option.metric==="steep"?s.slope>=40:s.high));
        if(v.length>score){score=v.length;hit=j;selected=list.indexOf(v[Math.floor(v.length/2)]);}
      }
      redraw(hit);
    };
    $("find").append(b);
  }
  $("key").hidden=$("reading").hidden=geo;
  text("caption",geo?"This input has an elevation model and no classified returns. The bank profile stays empty.":
    "Select a sample to inspect it. The three rows show repeated returns above the soil. Gaps stay open. These bands cannot identify plant species.");
  if(measure.state==="tested"){
    text("verdict","Transfer test · "+fmt(measure.vertices)+" ground vertices");
    text("why","The common rule assigned a material weight to "+fmt(measure.nonzero)+" vertices on two temporary 12 m strips. All "+fmt(measure.rows*2)+" road contacts stayed clear. Only the living ground and shade channels were enabled. The probe has no seasonal data, cut material or placement permission.");
  }else if(measure.state==="separate"){
    text("verdict","Linked route · registered surface required");
    text("why","This chart tests the common rule directly at the estimated soil. The 3D comparison rechecks heights on the final surface and applies independent road, event and paving exclusions.");
  }else{
    text("verdict",geo?"Coverage unavailable":"Strip held for review");text("why",measure.reason);
  }
  text("where",model.reference);
  text("method",geo?"Only the fitted cross section is available. No LiDAR or planting claim.":
    "Each metre along the forward guide samples eight setbacks per bank. A filled square requires at least three returns in that height band and a supported plane. A structure can return points too. The percentages describe possible material weights at the estimated soil, before local exclusions. They do not establish canopy density or clearance. Road shape joins the two edges and the fitted centre for display.");
  text("credits",model.credit);
  text("stamp","Review "+model.id+" · "+(geo?"Mesh":"Frame")+" "+model.frame);
}

async function choose(name,m){
  const n=++sequence;
  const entry=routes.find(a=>a.project===name);
  if(!entry)throw Error("The selected route has no local profile.");
  $("route").value=entry.project;
  $("alert").hidden=true;
  $("page").hidden=true;
  text("extent","Checking "+entry.name+"…");
  const path=root+entry.project+"/"+entry.id+"/";
  const idx=validateIndex(JSON.parse(new TextDecoder().decode(await verified(path+"index.json",entry.sha256))),entry);
  const data=profiles(await verified(path+"stations.bin",idx.profile_sha256),idx);
  if(n!==sequence)return;
  model=idx;source=data;
  $("page").hidden=false;
  summarize();showOverview();
  redraw(data.station(Number.isFinite(m)?m:(data.min+data.max)/2));
  const drawing=$("cross").parentNode;
  drawing.scrollLeft=Math.max(0,(drawing.scrollWidth-drawing.clientWidth)/2);
}

async function start(){
  const r=await fetch(root+"index.json",{cache:"no-store"});
  if(!r.ok)throw Error("No local profiles. Run the offline art review to populate this list.");
  routes=catalogue(await r.json());
  for(const t of ["linked","section","terrain"]){
    const g=document.createElement("optgroup");
    g.label={linked:"Connected stage",section:"Surveyed sections",terrain:"Elevation only"}[t];
    for(const a of routes.filter(v=>v.type===t))g.append(new Option(a.name,a.project));
    if(g.childElementCount)$("route").append(g);
  }
  $("route").onchange=e=>choose(e.target.value).catch(problem);
  $("position").oninput=e=>redraw(+e.target.value);
  $("metres").onchange=e=>redraw(source.station(+e.target.value));
  $("prev").onclick=()=>redraw(source.station(source.row(row)[0]-25));
  $("next").onclick=()=>redraw(source.station(source.row(row)[0]+25));
  $("copy").onclick=async()=>{
    try{await navigator.clipboard.writeText(location.origin+location.pathname+prevURL);text("copy","Copied");}
    catch{text("copy","See address bar");}
    setTimeout(()=>text("copy","Copy station"),1800);
  };
  await choose(params.get("project")||$("route").value,params.has("m")?Number(params.get("m")):undefined);
}
start().catch(problem);
