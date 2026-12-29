const heightsPath="generated/projects/skyline/brush/minami-height/";
const choice=new URLSearchParams(globalThis.location?.search).get("cover");
const site=choice==="nagao"?"Nagao":choice==="minami"?"Minami":"";
const folder="generated/projects/skyline/brush/"+(site?"groundcover/"+site+"/":"minami-height/");
const format=v=>v.toLocaleString("en-US");
const nagaoControl="2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7";
const coverViews={
  Nagao:["bend","hollow","shoulder","side","approach","bank","recovery","inside"],
  Minami:["bend","lane","approach","side","shelf","bank","recovery","inside"]
};
const control="50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354";
const $=id=>document.getElementById(id);
export const cameras={
  bend:["Left bend","Watch where the cut shoulder gives way to taller grass. The pale heads should rise clear of the green leaves."],
  forward:["Straight ahead","Follow the line of the road. The camera stays at seated eye height on the left side of the lane."],
  pass:["Past the verge","Look across the mown lip towards the taller bank. The original shoulder has miniature flower heads."],
  side:["Side window","Look almost straight across the verge. Compare the height and irregular spacing of the flower heads."],
  lane:["Right shoulder","Check the little tufts close to the lane. Empty ground and the positions of the existing plants are unchanged."],
  approach:["Approach to the bank","Look left towards the slope. Compare the profile of the new grass against the sky."],
  summit:["Upper slope","Look up the bank and follow the top edge of the grass from left to right."],
  bank:["Upper bank","Look back towards the road from the hillside. Compare the depth between the green leaf tips and the flowering stems."],
  shelf:["Meadow","The camera sits in the field looking along the road. Follow the gap between the foreground plumes and the distant verge."],
  recovery:["Seated in the grass","This is the upper bank from the same eye height as the driver. Look for the road between the taller stems."],
  inside:["Downhill side","From the opposite side of the road, look back up the slope at the individual leaf sprays."],
  lip:["Facing the road","Inspect the field edge from outside the lane, at the same eye height as the driver."],
};
const art={...cameras,
  hollow:["Starting hollow","The first 55 m remain on hold. The comparison shows where the field begins."],
  shoulder:["Left shoulder","Check the gap between the road and the uphill field."],
};
export function cases(report,offroad){
  return Object.keys(report.cameras).filter(k=>Boolean(report.cameras[k].offset_m)===offroad);
}
export function validate(report,profile=""){
  const expected=profile?coverViews[profile]:Object.keys(cameras);
  const original=profile==="Nagao"?5983:3905;
  const a=report.audit;
  if(!expected||report.control!==(profile==="Nagao"?nagaoControl:control)||report.engine!=="5.6.1"||
     Object.keys(report.cameras??{}).length!==expected.length||
     (profile?(report.profile!==profile||report.original_count!==original||report.count!==original+a?.additional||
         a.additional!==report.patches?.Cover||!Number.isInteger(a.samples)||a.samples<1||
         Object.values(a.counts).reduce((x,y)=>x+y,0)!==a.samples||
         !/^[a-f0-9]{64}$/.test(report.map_sha256)||report.verification?.path_samples!==69960||
         ["width","fuji","lake"].some(key=>report.verification.conflicts?.[key]!==0))
       :report.count!==original)||
     expected.some(k=>{
       const v=report.cameras?.[k];
       return !v||v.fov!==81||!Number.isFinite(v.height)||!Number.isFinite(v.offset_m)||
        (!v.offset_m&&v.height!==1.33)||![v.images?.before,v.images?.after].every(s=>/^[a-f0-9]{64}$/.test(s))||
        !Number.isFinite(v.diff?.bare_changed)||v.diff.bare_changed>207;
     }))throw Error("These renders do not match the camera and field register.");
}
async function loadBytes(path,hash,root=folder){
  const response=await fetch(root+path,{cache:"no-store"});
  if(!response.ok)throw Error("The local studio render is missing.");
  const bytes=await response.arrayBuffer();
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  if(Array.from(digest,n=>n.toString(16).padStart(2,"0")).join("")!==hash)
    throw Error("A frame has changed since the studio check.");
  return bytes;
}
async function download(path,hash,root=folder){
  const bytes=await loadBytes(path,hash,root);
  const src=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
  const image=new Image();image.src=src;
  await image.decode();
  if(image.naturalWidth!==1920||image.naturalHeight!==1080)throw Error("Expected a 1080p studio frame.");
  return src;
}
function press(key,active){$(key).setAttribute("aria-pressed",String(active));}
export function place(v){
  const location=v.offset_m?Math.abs(v.offset_m)+" m "+(v.offset_m<0?"left":"right"):"Driver’s seat";
  const turn=v.turn?Math.abs(v.turn)+"° "+(v.turn<0?"left":"right"):"forward";
  return (v.timed_m/1000).toFixed(3)+" km  /  "+location+"  /  "+v.height.toFixed(2)+" m eye  /  "+turn;
}
export function compatible(a,b){
  return a.control===b.control&&a.original_count===b.count&&
    Object.entries(a.cameras).every(([key,v])=>{
      const ref=b.cameras[key];
      return ref&&["timed_m","height","turn","offset_m","yaw","pitch","fov","position_cm"]
        .every(k=>JSON.stringify(v[k])===JSON.stringify(ref[k]))&&v.diff.before===ref.diff.before;
    });
}
async function run(){
  const response=await fetch(folder+"index.json",{cache:"no-store"});
  if(!response.ok)throw Error("Generate the local studio comparison first.");
  const report=await response.json();
  validate(report,site);
  $(site?choice:"height").setAttribute("aria-current","page");
  if(site)await coverage(report);
  let heights;
  if(site==="Minami"){
    heights=await (await fetch(heightsPath+"index.json",{cache:"no-store"})).json();
    validate(heights);
    if(!compatible(report,heights))throw Error("The height cameras and cover cameras disagree.");
    $("swap").hidden=false;
    $("only").checked=new URLSearchParams(location.search).get("isolate")==="1";
    $("only").onchange=()=>show(current);
  }
  let current,token=0,urls=[];
  const selected={driver:"bend",offroad:"bank"};
  for(const [key,label] of [["verge","Within 4 m"],["transition","4–6.8 m"],["field","Beyond 6.8 m"]]){
    const row=$("heights").insertRow(),data=report.stats[key];
    for(const str of [label,...[data.original,data.revised].map(s=>s[1].toFixed(2)+" m")])row.insertCell().textContent=str;
  }
  const f=report.stats.field;
  $("checks").textContent="The outer field has "+f.flowering.toLocaleString("en-US")+" flowering patches. Median leaf and plume heights there are "+f.leaf[1].toFixed(2)+" m and "+f.plume[1].toFixed(2)+" m. The two maps preserve the same camera poses and three mesh levels. The ground without grass was checked in both maps.";
  function wipe(active){
    $("pictures").classList.toggle("wipe",active);
    press("wipe",active);press("pair",!active);
  }
  async function show(key){
    const v=report.cameras[key],offroad=!!v.offset_m,request=++token;
    const mode=offroad?"offroad":"driver";
    current=key;selected[mode]=key;
    press("driver",!offroad);press("offroad",offroad);
    $("stop").replaceChildren(...cases(report,offroad).map(k=>new Option(art[k][0],k)));
    $("stop").value=key;
    $("loading").hidden=false;
    $("loading").textContent="Loading the matched camera…";
    const isolate=Boolean(heights&&$("only").checked);
    const url=new URL(location.href);
    if(isolate)url.searchParams.set("isolate","1");else url.searchParams.delete("isolate");
    url.hash=key;history.replaceState(null,"",url);
    if(site!=="Nagao"){
      $("height").href="susuki.html#"+key;
      $("minami").href="susuki.html?cover=minami#"+(coverViews.Minami.includes(key)?key:"bend");
    }
    try{
      const left=isolate?[key+"-after.png",heights.cameras[key].images.after,heightsPath]:[key+"-before.png",v.images.before,folder];
      const pair=await Promise.all([download(...left),download(key+"-after.png",v.images.after)]);
      if(request!==token){pair.forEach(s=>URL.revokeObjectURL(s));return;}
      const prev=urls;urls=pair;
      const baseline=isolate?"Revised height":"Original";
      $("baseline").textContent=baseline;
      $("first").textContent=baseline+" ↗";
      for(const [i,id] of ["before","after"].entries()){
        $(id).src=pair[i];$(id).alt=art[key][0]+" in Unreal, "+(i?"revised":baseline)+" silvergrass";
        $(i?"second":"first").href=i?folder+key+"-after.png":left[2]+left[0];
      }
      $("position").textContent=place(v);
      $("title").textContent=art[key][0];
      $("note").textContent=site&&key!=="hollow"
        ?"Check whether the low sprays connect the taller clumps. Look for exposed soil close to the road and repeated patterns further up the slope."
        :art[key][1];
      await Promise.all([$("before").decode(),$("after").decode()]);
      prev.forEach(s=>URL.revokeObjectURL(s));
      if(request===token)$("loading").hidden=true;
    }catch(e){if(request===token)$("loading").textContent=e.message;}
  }
  function advance(direction){
    const ids=cases(report,!!report.cameras[current].offset_m);
    show(ids[(ids.indexOf(current)+direction+ids.length)%ids.length]);
  }
  $("driver").onclick=()=>show(selected.driver);$("offroad").onclick=()=>show(selected.offroad);
  $("prev").onclick=()=>advance(-1);$("next").onclick=()=>advance(1);
  $("stop").onchange=()=>show($("stop").value);
  $("divider").oninput=()=>$("pictures").style.setProperty("--wipe",$("divider").value+"%");
  $("pair").onclick=()=>wipe(false);$("wipe").onclick=()=>wipe(true);
  $("controls").disabled=false;
  const key=location.hash.slice(1);
  await show(Object.hasOwn(report.cameras,key)?key:selected.driver);
}
if(typeof document!=="undefined")run().catch(e=>{$("loading").textContent=e.message;});

async function coverage(report){
  const a=report.audit;
  const bytes=await loadBytes("gaps.json",report.map_sha256);
  const {points,labels,keys,unknown}=JSON.parse(new TextDecoder().decode(bytes));
  const [start,finish]=a.timestamp_range;
  if(points.length!==a.samples||points.some(([t,d,i])=>t<start||t>finish||Math.abs(d)>32||!keys[i]))
    throw Error("The coverage samples are outside this field.");
  document.title=site+" ground cover · Touge";
  document.querySelector(".kicker").textContent="峠  TOUGE  /  ASHINOKO SKYLINE  /  "+site.toUpperCase();
  document.querySelector("h1").textContent=site+" · Silvergrass and low cover";
  $("population").textContent=format(report.original_count)+" original roots + "+format(a.additional)+" low patches";
  document.querySelector("#right figcaption").textContent="Revised + low cover";
  document.querySelector("caption").textContent="Median height at the original roots";
  $("direction").textContent="The shoulder is trimmed. The outer field carries a mix of leafy and flowering forms. Of the extra "+format(a.additional)+" low patches, "+format(a.with_raised_returns)+" have distributed raised returns. The others are inferred from terrain and habitat.";
  $("summary").textContent="Original footprints reach "+format(a.counts.field)+" of "+format(a.samples)+" samples. Low cover extends that to "+format(a.covered)+". Another "+format(a.samples-a.covered-a.unresolved)+" have a reason to stay clear. "+format(a.unresolved)+" remain unresolved.";
  $("start").textContent=format(start)+" m";
  $("finish").textContent=format(finish)+" m";
  const palette={field:["#175346","Original field"],returns:["#81af68","Survey support"],inferred:["#c9da81","Inferred"],hold:["#c4beb2","Kept clear"],open:["#c54c30","Unresolved"]};
  const group=k=>unknown.includes(k)?"open":Object.hasOwn(palette,k)?k:"hold";
  for(const [color,title] of Object.values(palette)){
    const span=document.createElement("span");
    span.textContent=title;span.style.setProperty("--swatch",color);$("key").append(span);
  }
  for(const k of keys){
    if(!a.counts[k])continue;
    const row=$("reasons").insertRow();
    row.insertCell().textContent=labels[k];row.insertCell().textContent=format(a.counts[k]);
  }
  const strip=$("strip"),ctx=strip.getContext("2d"),{width:w,height:h}=strip;
  const xy=([t,d])=>[(t-start)*w/(finish-start),h/2+d*8+(d<0?-16:16)];
  ctx.fillStyle="#e4e4db";ctx.fillRect(0,0,w,h);
  for(const code of ["hold","field","returns","inferred","open"]){
    const size=code==="open"?8:6;
    ctx.fillStyle=palette[code][0];
    for(const p of points)if(group(keys[p[2]])===code){
      const [x,y]=xy(p);ctx.fillRect(x-size/2,y-size/2,size,size);
    }
  }
  ctx.fillStyle="#38403f";ctx.fillRect(0,h/2-16,w,32);
  ctx.strokeStyle="#e4e4db";ctx.setLineDash([18,16]);
  ctx.beginPath();ctx.moveTo(0,h/2);ctx.lineTo(w,h/2);ctx.stroke();
  function inspect(e){
    const r=strip.getBoundingClientRect();
    const x=w*(e.clientX-r.left)/r.width,y=h*(e.clientY-r.top)/r.height;
    let best=Infinity,chosen;
    for(const p of points){
      const [u,v]=xy(p),dist=(u-x)**2+(v-y)**2;
      if(dist<best){best=dist;chosen=p;}
    }
    const [t,d,i]=chosen;
    $("sample").textContent=Math.abs(y-h/2)<16?"Road · outside the planting strip":
      best>81?"No nearby sample in this projection":
      t.toFixed(1)+" m timed  /  "+Math.abs(d).toFixed(1)+" m "+(d<0?"left":"right")+"  /  "+labels[keys[i]];
  }
  strip.onpointermove=inspect;strip.onpointerdown=inspect;
  $("survey").hidden=false;
}
