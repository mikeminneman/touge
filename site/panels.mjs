// The approved dashboard survey is pinned independently of the active scenery.
// Generated records, photo samples and point coordinates stay in the local export.
const SOURCE="generated/projects/skyline/";
const FRAME="a4d5ebe7fbf8424ccc68";
const EVIDENCE="8e3c68c336a20250d353bcfbf013d415073a97ce15b53f950b9facb066b4b9ff";
const RUNS=[
  ["shakushi","5621c0e59c07872fefa1",9946,10010,22,129,.70,2.32,"08MF9150"],
  ["minami","211f490a6569c7f08419",11448,11574,40,247,.48,2.42,"08MF9173"],
];
const digest=s=>typeof s==="string" && /^[a-f0-9]{64}$/.test(s);
const numbers=(row,n)=>Array.isArray(row)&&row.length===n&&row.every(Number.isFinite);
const inRange=(x,a,b)=>Number.isFinite(x)&&x>=a&&x<=b;
const check=(ok,msg)=>{if(!ok)throw Error(msg);};

function checkContext(c){
  check(c && inRange(c.lp_base,1,65535) && inRange(c.red_base,-255,255) &&
    c.points?.length>0 && c.points.every(p=>numbers(p,4)&&p.every(Number.isInteger)&&
      Math.abs(p[0])<4100&&Math.abs(p[1])<4100&&inRange(p[2],0,65535)&&[0,1].includes(p[3]))&&
    c.points.some(p=>p[3])&&c.points.some(p=>!p[3]),"Incomplete panel returns.");
  check(Number.isInteger(c.peak)&&Array.isArray(c.photo)&&c.peak>=7&&c.peak<c.photo.length-7&&
    c.photo.every((p,i)=>Array.isArray(p)&&p.length===5&&numbers(p.slice(0,4),4)&&
      p[0]<0&&p[2]>0&&(!i || p[1]>c.photo[i-1][1]&&p[3]>c.photo[i-1][3])&&
      numbers(p[4],63)&&p[4].every(v=>Number.isInteger(v)&&Math.abs(v)<=510)),
    "Incomplete aerial measurements.");
}
function checkPanel(p,run,previous){
  const [a,b]=run.review_m;
  check(p.project===run.project&&inRange(p.guide_m,a,b)&&
    (previous===undefined||inRange(p.guide_m-previous,2.5,4))&&
    inRange(p.offset_m,-.46,.46)&&Math.abs(p.photo_m-p.guide_m-p.offset_m)<.000002&&
    inRange(p.slope,-.2,.2)&&inRange(p.apparent_lp_width_m,.50,.86)&&
    inRange(p.apparent_photo_width_m,.40,.80)&&inRange(p.p95_height_residual_m,0,.05)&&
    p.corners_en_m?.length===4&&p.corners_en_m.every(c=>numbers(c,2)),
  "Unexpected panel position, order or width.");
  for(const [name,min,side] of [["inner",5,6],["outer",5,6],["held",3,2],["opposite",12,12]]){
    const s=p.support?.[name];
    check(numbers(s?.points,3)&&s.points.every(Number.isInteger)&&s.points[0]>=min&&
      Math.min(s.points[1],s.points[2])>=side&&Number.isFinite(s.ratio)&&
      (name==="opposite" ? s.ratio<=1.28&&s.ratio>=0&&inRange(s.red_contrast,-510,3.5) :
        s.ratio>=1.5&&(name==="held"||inRange(s.red_contrast,3.5,510))),
    "Insufficient panel or background evidence.");
  }
  checkContext(p.context);
}
export function registration(doc){
  check(doc?.schema===1&&doc.project==="skyline"&&doc.frame===FRAME&&doc.evidence_sha256===EVIDENCE&&
    digest(doc.binary_sha256)&&digest(doc.route_flags_sha256)&&doc.samples===382&&
    doc.flagged_samples===376&&doc.credit?.includes("CC BY 4.0")&&doc.runs?.length===2,
  "Missing or stale Skyline panel evidence.");
  const entries=[];
  for(const [i,run] of doc.runs.entries()){
    const [name,frame,a,b,total,flagged,lo,hi,tile]=RUNS[i];
    check(run.project===name&&run.frame===frame&&numbers(run.lateral_m,2)&&
      run.lateral_m[0]===lo&&run.lateral_m[1]===hi&&numbers(run.review_m,2)&&
      run.review_m[0]===a&&run.review_m[1]===b&&run.ortho?.length===1&&run.ortho[0]===tile&&
      run.panels?.length===total&&run.flags?.length===(b-a)*2+1&&
      run.flags.every(r=>Array.isArray(r)&&r.every(f=>typeof f==="string"&&f.trim()))&&
      run.flags.filter(r=>r.length).length===flagged,
    "Wrong approach or missing road warnings.");
    for(const [j,row] of run.panels.entries()){
      const previous=run.panels[j-1]?.guide_m;
      checkPanel(row,run,previous);
      const red=Math.min(row.support.inner.red_contrast,row.support.outer.red_contrast);
      const ix=Math.round((row.guide_m-a)*2);
      entries.push({run,row,red,weak:red<7,apart:Math.abs(row.offset_m)>=.30,
        station:a+ix/2,flags:run.flags[ix],number:entries.length+1,within:j+1,
        spacing:previous===undefined?null:row.guide_m-previous});
    }
  }
  return entries;
}

export function neighbourhood(entry){
  // Assign each warning row once to the nearest panel, breaking ties southward.
  const {run,row,within}=entry;
  const a=run.review_m[0],g=row.guide_m;
  const prev=within===1?-Infinity:(run.panels[within-2].guide_m+g)/2;
  const next=within===run.panels.length?Infinity:(run.panels[within].guide_m+g)/2;
  return run.flags.map((flags,i)=>({station:a+i/2,flags})).filter(r=>r.station>=prev&&r.station<next);
}
export function startingIndex(entries,params){
  const panel=Number(params.get("panel")),m=Number(params.get("m"));
  if(Number.isInteger(panel)&&inRange(panel,1,entries.length))return panel-1;
  if(!params.has("m")||!Number.isFinite(m))return 0;
  return entries.reduce((best,item,i)=>Math.abs(item.row.guide_m-m)<
    Math.abs(entries[best].row.guide_m-m)?i:best,0);
}
export function nextMatch(entries,index,key){
  for(let d=1;d<=entries.length;d++){
    const i=(index+d)%entries.length;
    if(entries[i][key])return i;
  }
  return index;
}
export function sceneStatus(doc,scene,build){
  if(scene?.project!==doc.project||scene.frame!==doc.frame||(scene.archive??null)!==build)
    return "unavailable";
  const v=scene.vermilion;
  if(!v)return "unpainted";
  return digest(v.sha256)&&v.sha256===scene.hashes?.["render/touge_vermilion.json"]&&
    v.binary_sha256===doc.binary_sha256&&scene.hashes["render/touge_vermilion.bin"]===doc.binary_sha256&&
    v.samples===doc.samples&&
    v.flagged_samples===doc.flagged_samples&&v.panels===62&&
    scene.meshes?.some(m=>m.name==="touge_vermilion") ? "matched" : "other";
}
function archive(build){
  check(build===null||Number.isInteger(build)&&build>=1&&build<=9999,"Invalid scenery archive.");
  return build===null?"stage/":"history/b"+build+"/";
}
export function links(guide,build=null){
  archive(build);
  check(inRange(guide,8,14006),"Invalid driver guide station.");
  const base="pass.html?project=skyline&map=0&layer="+(build===null?"stage":"reference&vs="+build);
  return {
    driver:base+"&view=lane&m="+(guide-8).toFixed(3),
    above:base+"&view=high&m="+guide.toFixed(3),
    map:"skylines.html?section=skyline&m="+guide.toFixed(3),
  };
}

// Tangent plane used by the detector. Positive left goes to screen left.
// The lane crop omits the opposite lane until the user asks to see both.
export function projection(width,height,both){
  const across=both?6.2:3.1,scale=Math.min(width/across,height/3.1);
  return {scale,xy:(x,u)=>[width/2+((both?0:1.55)-x)*scale,height/2-u*scale]};
}
export function outline(entry){
  const [a,b]=entry.run.lateral_m;
  return [[a,.25],[b,.25],[b,-.25],[a,-.25]].map(([x,u])=>[x,u+entry.row.slope*(x-1.4)]);
}
export function tracks(row){
  return [
    ["Aerial",row.apparent_photo_width_m,row.offset_m],
    ["LiDAR",row.apparent_lp_width_m,0],
    ["Display",.50,0],
  ].map(([name,width,offset])=>({name,width,left:50+(offset-width/2)*50,span:width*50}));
}


function path(ctx,corners,close=true){
  ctx.beginPath();
  corners.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
  if(close)ctx.closePath();
}
function line(ctx,vertices,colour,dashed=false,close=false){
  path(ctx,vertices,close);
  ctx.setLineDash(dashed?[5,4]:[]);
  ctx.lineWidth=3.2;ctx.strokeStyle="#081618b0";ctx.stroke();
  ctx.lineWidth=1.65;ctx.strokeStyle=colour;ctx.stroke();
  ctx.setLineDash([]);
}
function mix(a,b,t){
  return "rgb("+a.map((v,i)=>Math.round(v+(b[i]-v)*Math.min(1,Math.max(0,t)))).join(",")+")";
}
function drawPhoto(ctx,c,xy,overlay){
  // Project the actual detector rows. A row runs from right to left.
  // Neighbour midpoints delimit cells of the sampled red-excess field.
  const at=(row,f)=>xy((row[0]+(row[2]-row[0])*f)/1000,(row[1]+(row[3]-row[1])*f)/1000);
  const edge=(a,b)=>a.slice(0,4).map((v,i)=>(v+b[i])/2);
  ctx.lineWidth=.55;
  for(let i=1;i<c.photo.length-1;i++){
    const r=c.photo[i],lo=edge(r,c.photo[i-1]),hi=edge(r,c.photo[i+1]);
    r[4].forEach((excess,j)=>{
      const a=(j-.5)/62,b=(j+.5)/62;
      path(ctx,[at(lo,a),at(lo,b),at(hi,b),at(hi,a)]);
      const delta=excess/2-c.red_base;
      ctx.fillStyle=ctx.strokeStyle=delta<0?
        mix([61,75,80],[25,52,69],-delta/12):mix([61,75,80],[246,96,74],Math.sqrt(delta/40));
      ctx.fill();ctx.stroke();
    });
  }
  if(overlay)line(ctx,[at(c.photo[c.peak],.58),at(c.photo[c.peak],.89)],"#ffd097",true);
}
function drawLaser(ctx,c,{xy,scale},heldOnly){
  for(const [x,u,raw,held] of c.points){
    if(heldOnly&&!held)continue;
    const [px,py]=xy(x/1000,u/1000);
    const t=Math.min(1,Math.max(0,(raw/c.lp_base-.82)/1.65));
    const size=Math.max(1.2,scale*(.022+.021*t));
    ctx.beginPath();ctx.arc(px,py,size,0,2*Math.PI);
    ctx.fillStyle=mix([55,82,90],[255,232,176],t);
    ctx.fill();
    if(held){ctx.strokeStyle="#c0dbff";ctx.lineWidth=1;ctx.stroke();}
  }
}
function draw(canvas,entry,photo,options){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const dpr=Math.min(3,window.devicePixelRatio||1);
  canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  const ctx=canvas.getContext("2d");
  ctx.scale(dpr,dpr);
  const transform=projection(w,h,options.both),{xy,scale}=transform;
  ctx.fillStyle="#091518";ctx.fillRect(0,0,w,h);
  if(photo)drawPhoto(ctx,entry.row.context,xy,options.show);
  else drawLaser(ctx,entry.row.context,transform,options.held);
  if(options.both)line(ctx,[xy(0,-2),xy(0,2)],"#96adb2",true);
  if(options.show)line(ctx,outline(entry).map(p=>xy(...p)),"#89f6d5",false,true);
  const bar=.5*scale;
  ctx.fillStyle="#0a151adb";ctx.fillRect(6,h-24,bar+52,19);
  ctx.fillStyle="#f4f7f0";ctx.fillRect(11,h-15,bar,2);ctx.font="11px system-ui";
  ctx.fillText("50 cm",bar+16,h-10);
}

const el=id=>document.getElementById(id);
const label=run=>run.project==="minami"?"Minami":"Shakushi";
const metres=(n,places=2)=>n.toLocaleString("en-US",{minimumFractionDigits:places,maximumFractionDigits:places})+" m";
const count=i=>String(i).padStart(2,"0");
const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};

function plotBands(entries,runs,select){
  const buttons=[];
  for(const run of runs){
    const box=document.createElement("section"),head=document.createElement("div");
    const [a,b]=run.review_m;
    head.className="line";
    head.append(node("h2",label(run)+" · "+run.panels.length),
      node("small",metres(a,0)+" – "+metres(b,0)+" · "+run.flags.filter(r=>r.length).length+
        "/"+run.flags.length+" flagged"));
    const grid=document.createElement("div");
    grid.setAttribute("role","group");grid.setAttribute("aria-label",label(run)+" panels");
    grid.className="bands";grid.style.setProperty("--columns",run.panels.length/2);
    for(const e of entries.filter(e=>e.run===run)){
      const i=e.number-1;
      const button=node("button",count(e.number));
      button.type="button";
      button.title=label(run)+" · panel "+e.number+" · "+metres(e.row.guide_m)+
        (e.weak?" · faint red":"")+(e.apart?" · centres apart":"");
      button.setAttribute("aria-label",button.title);
      button.style.setProperty("--red",Math.min(100,Math.max(8,100*e.red/45))+"%");
      if(e.weak)button.classList.add("weak");
      if(e.apart)button.classList.add("apart");
      button.onclick=()=>select(i);
      button.onkeydown=event=>{
        const step={ArrowLeft:-1,ArrowRight:1}[event.key];
        if(!step||!buttons[i+step])return;
        event.preventDefault();select(i+step);buttons[i+step].focus();
      };
      buttons.push(button);grid.append(button);
    }
    box.append(head,grid);el("runs").append(box);
  }
  return buttons;
}
function measurements(e){
  const p=e.row;
  el("cue").textContent=e.apart?"Larger offset":e.weak?"Faint red":"";
  el("cue").className=e.apart?"apart":"";
  const diff=Math.abs(p.offset_m);
  el("offset").textContent="Aerial peak at "+metres(p.photo_m,1)+", "+
    (diff<.001?"within 1 mm of":(diff*100).toFixed(1)+" cm "+(p.offset_m<0?"before":"after"))+" the fitted centre.";
  el("tracks").replaceChildren();
  for(const t of tracks(p)){
    const band=document.createElement("div");
    band.style.setProperty("--left",t.left+"%");band.style.setProperty("--width",t.span+"%");
    band.append(node("span",t.name),document.createElement("i"),node("b",metres(t.width)));
    el("tracks").append(band);
  }
  el("scores").replaceChildren();
  for(const [key,name] of [["inner","Inner half"],["outer","Outer half"],["held","Held"],["opposite","Opposite"]]){
    const s=p.support[key],tr=document.createElement("tr"),th=node("th",name);
    th.scope="row";
    tr.append(th,node("td",s.red_contrast?.toFixed(2)??"—"),node("td",s.ratio.toFixed(2)+"×"),
      node("td",[s.points[1],s.points[0],s.points[2]].join(" / ")));
    el("scores").append(tr);
  }
  el("height").textContent="95% of panel returns lie within "+
    (p.p95_height_residual_m*100).toFixed(1)+" cm of the fitted road.";
  el("flags").textContent="Road review at "+metres(e.station,1)+" · "+
    (e.flags.length?e.flags.join(" · "):"No warning on this nearest survey row.");
  const nearby=neighbourhood(e);
  el("near-label").textContent="All "+nearby.length+" survey rows nearest this panel";
  el("near-rows").replaceChildren(...nearby.map(r=>node("li",
    metres(r.station,1)+" · "+(r.flags.join(" · ")||"No road warning"))));
}

function show(doc,entries,params,build,status){
  el("notice").hidden=true;
  document.querySelector("main").hidden=false;
  el("summary").textContent=entries.length+" panels · FY2019";
  el("review").textContent=doc.flagged_samples+" of "+doc.samples+" road rows retain warnings";
  let current;
  const drawPair=()=>{
    const options={show:el("outline").checked,both:el("both").checked,held:el("held").checked};
    document.querySelector(".plots").classList.toggle("wide",options.both);
    el("sample-name").textContent=options.held?"Held sample":"Ground returns";
    draw(el("aerial"),entries[current],true,options);
    draw(el("laser"),entries[current],false,options);
  };
  const buttons=plotBands(entries,doc.runs,select);
  function select(i){
    current=i;
    const e=entries[i],{run,row}=e;
    buttons.forEach((b,j)=>{
      b.setAttribute("aria-pressed",String(i===j));b.tabIndex=i===j?0:-1;
    });
    el("counter").textContent=count(i+1)+" / "+entries.length;
    el("prev").disabled=i===0;el("next").disabled=i===entries.length-1;
    el("place").textContent=label(run)+" · Guide "+metres(row.guide_m);
    el("spacing").textContent="Panel "+e.within+" of "+run.panels.length+" on this bend"+
      (e.spacing?" · "+metres(e.spacing)+" from previous centre":" · first fitted centre")+
      " · "+run.ortho[0];
    const [lo,hi]=run.lateral_m;
    el("lateral").textContent="Estimated crop from "+metres(lo)+" to "+metres(hi)+
      " left of the fitted axis · "+metres(hi-lo)+" across.";
    measurements(e);
    const hrefs=links(row.guide_m,build);
    for(const [key,value] of Object.entries(hrefs)){
      if(key==="map"||status!=="unavailable")el(key).href=value;
    }
    const url=new URL(location.href);
    url.searchParams.delete("m");url.searchParams.set("panel",e.number);
    history.replaceState(null,"",url);
    drawPair();
  }
  const sceneName=build===null?"Current preview":"Build "+build;
  el("preview").textContent=({
    matched:sceneName+" has the registered bands. Driver view starts 8 m before the panel.",
    unpainted:sceneName+" shows the route without this paint pass.",
    other:sceneName+" uses a different paint record. Compare the approach only.",
    unavailable:"No scenery preview with this survey frame is available.",
  })[status];
  for(const [key,title] of [["weak","● Faint red"],["apart","◆ Offset ≥30 cm"]]){
    const hits=entries.filter(e=>e[key]).length;
    const btn=el(key);
    btn.textContent=title+" · "+hits+" →";btn.disabled=!hits;
    btn.onclick=()=>select(nextMatch(entries,current,key));
  }
  el("prev").onclick=()=>select(Math.max(0,current-1));
  el("next").onclick=()=>select(Math.min(current+1,entries.length-1));
  for(const key of ["outline","both","held"])el(key).onchange=drawPair;
  select(startingIndex(entries,params));
  new ResizeObserver(drawPair).observe(el("aerial"));
}
async function main(){
  const params=new URLSearchParams(location.search);
  const build=params.has("build")?Number(params.get("build")):null;
  const dir=archive(build);
  const [raw,scene]=await Promise.all([
    fetch(SOURCE+"panels/index.json",{cache:"no-store"}),
    fetch(SOURCE+dir+"index.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null)
  ]);
  if(!raw.ok)throw Error("Run the local panel evidence export first.");
  const doc=await raw.json(),entries=registration(doc);
  show(doc,entries,params,build,sceneStatus(doc,scene,build));
}
if(typeof document!=="undefined")main().catch(error=>{
  document.querySelector("main").hidden=true;
  el("notice").hidden=false;
  el("notice").textContent="Panel review unavailable. "+error.message;
});
