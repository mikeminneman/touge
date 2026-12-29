export function registration(index,build){
  const doc=index?.center_dashes;
  if(!Number.isSafeInteger(build)||build<1||build>9999||
     index?.project!=="skyline"||index.archive!==build||
     !Array.isArray(doc?.windows)||doc.windows.length<3||
     !/^[a-f0-9]{64}$/.test(doc.sha256)||
     index.hashes?.["render/touge_center_dashes.json"]!==doc.sha256)
    throw Error("No matching centre-line review for this archive.");
  let used=0, overlap=0, end=0;
  const windows=doc.windows.map(w=>{
    const [a,b,x,y]=w.limits_m,[lo,hi]=w.caps_m;
    const start=Math.max(a,x),stop=Math.min(b,y);
    if(![a,b,x,y,lo,hi].every(Number.isFinite)||Math.min(a,x)<=end||
        start>lo||lo>=hi||hi>stop||Math.max(Math.abs(a-x),Math.abs(b-y))>.611||
        !Number.isInteger(w.flagged_samples)||w.flagged_samples<0)
      throw Error("One or more paint intervals do not match their survey.");
    for(const place of ["before","gap","after"]){
      const e=w.evidence?.[place];
      if(!e||![e.intensity,e.held,e.photo].every(Number.isFinite)||
         !Number.isInteger(e.held_points)||e.held_points<4)
        throw Error("Incomplete neighbouring paint evidence.");
    }
    used+=hi-lo;
    overlap+=stop-start;
    end=Math.max(b,y);
    return {...w,lo:Math.min(a,x)-1,hi:end+1,start,stop};
  });
  if(!Number.isFinite(doc.metres)||Math.abs(doc.metres-used)>0.001)
    throw Error("The paint length disagrees with its register.");
  return {windows,used,overlap};
}

export function views(m,build){
  const base="pass.html?project=skyline&map=0&layer=reference&pitch=-5&m="+Math.round(m-7);
  return {
    view:base+"&vs="+build,
    before:base+"&vs=16",
    photo:"skylines.html?section=skyline&m="+Math.round(m),
  };
}
const byId=id=>document.getElementById(id);
const metres=m=>m.toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:1})+" m";
function show(data,build,initial){
  const {windows,used,overlap}=data;
  const items=windows.map((w,i)=>{
    const [s,t]=w.caps_m;
    const b=document.createElement("button");
    b.textContent=String(i+1).padStart(2,"0");
    b.setAttribute("aria-label","Gap "+(i+1)+" at "+metres(s));
    b.style.setProperty("--a",(50-(t-s)*5)+"%");
    b.style.setProperty("--b",(50+(t-s)*5)+"%");
    b.onclick=()=>choose(i);
    byId("sequence").append(b);
    return b;
  });
  byId("version").textContent="Shakushi · Build "+build;
  byId("run").textContent=windows.length+" breaks in the white line";
  byId("lo").textContent=metres(windows[0].start);
  byId("hi").textContent=metres(windows.at(-1).stop);
  byId("totals").textContent=used.toFixed(2)+" m of asphalt from "+overlap.toFixed(2)+" m of shared evidence";
  let current;
  function choose(i){
    current=i;
    const w=windows[i],[a,b,x,y]=w.limits_m,[s,t]=w.caps_m;
    byId("prev").disabled=i===0;
    byId("next").disabled=i===windows.length-1;
    items.forEach((button,j)=>button.setAttribute("aria-pressed",String(i===j)));
    byId("location").textContent="Gap "+(i+1)+" · "+metres(s);
    byId("tracks").replaceChildren();
    for(const [name,left,right] of [["Aerial photo",a,b],["LiDAR intensity",x,y],["Visible asphalt",s,t]]){
      const row=document.createElement("div");
      row.innerHTML='<div class="line"><b></b><span></span></div><div class="track"><i></i></div>';
      row.querySelector("b").textContent=name;
      row.querySelector("span").textContent=left.toFixed(2)+" – "+right.toFixed(2)+" m";
      row.style.setProperty("--from",(left-w.lo)/(w.hi-w.lo)*100+"%");
      row.style.setProperty("--length",(right-left)/(w.hi-w.lo)*100+"%");
      byId("tracks").append(row);
    }
    byId("scores").replaceChildren();
    for(const [name,key] of [["Photo contrast","photo"],["Laser ratio","intensity"],["Held ratio","held"],["Held points","held_points"]]){
      const tr=document.createElement("tr");
      const th=document.createElement("th");
      th.textContent=name;
      th.scope="row";
      tr.append(th);
      for(const section of ["before","gap","after"]){
        const td=document.createElement("td");
        const v=w.evidence[section][key];
        td.textContent=key==="photo"?v.toFixed(1):key==="held_points"?String(v):v.toFixed(2)+"×";
        tr.append(td);
      }
      byId("scores").append(tr);
    }
    byId("explain").textContent="Both sources support "+(w.stop-w.start).toFixed(2)+" m. Keeping only complete mesh rows leaves "+(t-s).toFixed(2)+" m of visible asphalt.";
    byId("flags").textContent=w.flagged_samples+" road samples still flagged for review here.";
    for(const [id,url] of Object.entries(views(s,build)))byId(id).href=url;
    const location=new URL(window.location.href);
    location.searchParams.set("gap",i+1);
    history.replaceState(null,"",location);
  }
  byId("prev").onclick=()=>choose(Math.max(0,current-1));
  byId("next").onclick=()=>choose(Math.min(windows.length-1,current+1));
  choose(Number.isInteger(initial)&&initial>=1&&initial<=windows.length?initial-1:0);
  byId("notice").hidden=true;
  document.querySelector("main").hidden=false;
}

async function init(){
  const q=new URLSearchParams(location.search);
  const b=Number(q.get("b")??17);
  if(!Number.isInteger(b)||b<1||b>9999)throw Error("Invalid build number.");
  const res=await fetch("generated/projects/skyline/history/b"+b+"/index.json");
  if(!res.ok)throw Error("The local Build "+b+" archive is unavailable.");
  show(registration(await res.json(),b),b,Number(q.get("gap")));
}
if(typeof document!=="undefined")init().catch(err=>{byId("notice").textContent=err.message;});
