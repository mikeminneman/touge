export function intervals(windows){
  const groups=[];
  let previous;
  for(const [i,w] of windows.entries()){
    const a=w.limits_m[0];
    const pitch=a-previous;
    if(pitch<8.75 || w.stop-w.start<4-1e-6 || w.limits_m[1]-a>5.5)
      throw Error("Unexpected southern interval or pitch.");
    if(!groups.length || pitch>11.25) groups.push({first:i,last:i});
    else groups.at(-1).last=i;
    previous=a;
  }
  if(groups.some(g=>g.last-g.first<2))throw Error("Incomplete southern sequence.");
  return groups;
}

export function registration(index,build,southern=false){
  const key=southern?"south_dashes":"center_dashes";
  const doc=index?.[key];
  if(!Number.isSafeInteger(build)||build<1||build>9999||
     index?.project!=="skyline"||index.archive!==build||
     !Array.isArray(doc?.windows)||doc.windows.length<3||
     !/^[a-f0-9]{64}$/.test(doc.sha256)||
     index.hashes?.["render/touge_"+key+".json"]!==doc.sha256)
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
  if(southern){
    const groups=intervals(windows);
    if(doc.groups!==groups.length || doc.added_triangles!==0 || index.frame!=="a4d5ebe7fbf8424ccc68" ||
       index.hashes["collision.glb"]===undefined)throw Error("Incomplete southern registration.");
    return {windows,used,overlap,groups};
  }
  return {windows,used,overlap};
}

export function views(m,build,control=16){
  const base="pass.html?project=skyline&map=0&layer=reference&pitch=-5&m="+Math.round(m-7);
  return {
    view:base+"&vs="+build,
    before:base+"&vs="+control,
    photo:"skylines.html?section=skyline&m="+Math.round(m),
  };
}
const byId=id=>document.getElementById(id);
const metres=m=>m.toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:1})+" m";
function show(data,build,initial,control){
  const {windows,used,overlap,groups}=data;
  if(groups){
    byId("group-nav").hidden=false;
    document.title="Touge · Southern road markings";
    groups.forEach(({first,last},i)=>{
      const m=windows[first].start;
      const name=m<10000?"Shakushi":m<13000?"Minami":"Hakone Pass";
      const caption=(i+1)+" · "+name+" · "+metres(m)+" · "+(last-first+1)+" gaps";
      byId("run-choice").add(new Option(caption,first));
    });
    byId("run-choice").onchange=e=>choose(Number(e.target.value));
    byId("before").hidden=!control;
  }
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
  byId("version").textContent=(groups?"Southbound":"Shakushi")+" · Build "+build;
  byId("run").textContent=windows.length+" breaks in the white line";
  byId("lo").textContent=metres(windows[0].start);
  byId("hi").textContent=metres(windows.at(-1).stop);
  byId("totals").textContent=used.toFixed(2)+" m of asphalt from "+overlap.toFixed(2)+" m of shared evidence";
  let current;
  function choose(i){
    current=i;
    const w=windows[i],[a,b,x,y]=w.limits_m,[s,t]=w.caps_m;
    if(groups){
      const {first,last}=groups.find(g=>i>=g.first && i<=g.last);
      byId("run-choice").value=String(first);
      byId("lo").textContent=metres(windows[first].start);
      byId("hi").textContent=metres(windows[last].stop);
      items.forEach((b,j)=>{b.hidden=j<first||j>last;});
      byId("group-note").textContent=s>=11447 && s<=11575 ?
        "Red panel run · the gap ends are less certain." :
        "Only complete rows within both observations are shown.";
    }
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
    for(const [id,url] of Object.entries(views(s,build,control)))byId(id).href=url;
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

export function compatible(after,before,control){
  return before.archive===control && before.project===after.project && before.frame===after.frame &&
    !!before.center_dashes && !before.south_dashes &&
    ["collision.glb","render/touge_surface.glb","render/touge_center_dashes.json"].every(k=>
      typeof after.hashes?.[k]==="string" && before.hashes?.[k]===after.hashes[k]);
}

async function init(){
  const q=new URLSearchParams(location.search);
  const b=Number(q.get("b")??17);
  if(!Number.isInteger(b)||b<1||b>9999)throw Error("Invalid build number.");
  const res=await fetch("generated/projects/skyline/history/b"+b+"/index.json");
  if(!res.ok)throw Error("The local Build "+b+" archive is unavailable.");
  const data=await res.json();
  const south=q.get("set")==="south";
  const selected=registration(data,b,south);
  let control;
  if(south && q.has("control")){
    control=Number(q.get("control"));
    if(!Number.isSafeInteger(control) || control<1 || control>=b)throw Error("Invalid earlier build.");
    const reply=await fetch("generated/projects/skyline/history/b"+control+"/index.json");
    if(!reply.ok || !compatible(data,await reply.json(),control))throw Error("The earlier view belongs to a different survey or also has the gaps.");
  }
  show(selected,b,Number(q.get("gap")),control);
}
if(typeof document!=="undefined")init().catch(err=>{byId("notice").textContent=err.message;});
