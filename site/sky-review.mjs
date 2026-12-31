import {prepare, bandRow} from "./growth-atlas.mjs";

const root="generated/projects/skyline/", path=root+"sky-review/";
const sectors=[0,2200,4500,6800,9050,11300,13600];
const kinds={growing:"Growing",thin:"Thin cover",bare:"Exposed ground",open:"Open area",uncertain:"Uncertain"};
const $=id=>document.getElementById(id);
const distance=m=>(m/1000).toFixed(3);
const letter=m=>"ABCDEF"[sectors.findIndex(x=>x>m)-1];
const end=(m)=>Math.min(13596.883,m+50);
// Match drive01 even if later daylight presets change.
export const driveSettings="mode=after&ref=v9&trees=1&woods=1&fields=1&paving=1&air=1&shade=1&radiance=1&clouds=1&water=1&distance=1&leaf=1&edge=1&bank=1&shelf=1&sectors=1&cutface=1&grain=1&small=1&foliage=1&tips=1&flank=1&round=1&hakone=1&verge=1&soil=1&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&feather=2&crest=1&asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1&wind=0.25&width=982&phase=7";
// These captured URLs must stay independent of the live scene presets.
const tourBase=
  "mode=after&ref=v9&trees=1&woods=1&fields=1&paving=1&air=1&shade=1&radiance=1&"+
  "clouds=1&water=1&distance=1&leaf=1&sprays=1&bank=1&shelf=1&sectors=1&"+
  "cutface=1&grain=1&small=1&foliage=1&tips=1&flank=1&round=1&hakone=1&verge=1&"+
  "soil=1&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&feather=2&crest=1&"+
  "asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1&cover=1&"+
  "cardEdges=1&cloudDome=1&cloudLight=1&horizonCache=1&reliefJoin=1&stand=1&"+
  "returnTrees=1&meadowSoft=1&meadow=1&mikuni=1&mikuniChip=1&trim=1&canopy=1&"+
  "canopyFine=1&second=1&shoulder2=1&atlasEdges=1";
export const snapshots=Object.freeze({
  drive:driveSettings,
  tour:tourBase+"&wind=0.25&width=982&phase=7",
  storm:tourBase+"&weather=shower&front=1&veil=1&cycle=1&rain=1&mirror=1&runoff=1&wetAprons=1&wind=0.65&width=982&phase=10"
});
// Frozen alongside the earlier captures. A later change to a live preset
// must never relabel an archived image or change its linked camera.
const addedPath=root+"sky-pair/";
const currentBase=tourBase+"&landmark=1&gain=1&glass=1&lake=1&soilface=1&rim=1&brush=1&threshold=1&footing=1&ink=1&cast=1&course=1";
export const latestSettings=Object.freeze({
  ridge:currentBase+"&wind=0.25&width=982&phase=7",
  rainy:currentBase+"&weather=shower&front=1&veil=1&cycle=1&rain=1&mirror=1&runoff=1&wetAprons=1&wetGrain=1&impacts=1&filmEdges=1&wind=0.65&width=982&phase=10"
});
export const earlierPin="9b061f426e0ecbdfaf3021e65abc88f183a1f3715f4ea7fa27c8350176db73f6";
const combined=["latest","ridge","rainy"];
const pairNames={ridge:"tour",rainy:"storm"};
const isWeather=mode=>mode==="latest"||mode==="weather";
const receiptHashes=["primary","fallback","primaryControl","fallbackControl","primaryCandidate","fallbackCandidate"];
const isDigest=value=>typeof value==="string"&&/^[a-f0-9]{64}$/.test(value);
function checkRerun(index,rows){
  if(!Object.hasOwn(index,"rerun"))return;
  const r=index.rerun;
  if(!r||typeof r!=="object"||Array.isArray(r)||Object.keys(r).length!==receiptHashes.length+1||
     !Object.hasOwn(r,"file")||!receiptHashes.every(k=>Object.hasOwn(r,k)&&isDigest(r[k]))||
     r.primary!==index.runs.rainy||Object.values(index.runs).includes(r.fallback)||
     r.primaryControl===r.fallbackControl)throw Error("Invalid rerun receipt");
  // The primary candidate is recorded for audit. Only the repeated pair
  // is selected for this camera, so check both of its image digests.
  const matches=rows.filter(row=>r.file===row.m+"-"+row.side+".jpg");
  if(matches.length!==1||matches[0].storm.images[0]!=="v9/"+r.fallbackControl+".jpg"||
     matches[0].rainy.images[0]!==matches[0].storm.images[0]||
     matches[0].rainy.images[1]!=="lab/"+r.fallbackCandidate+".jpg")
    throw Error("Unmatched rerun camera or images");
}
export function addPairs(rows,index,hash){
  if(hash!==earlierPin||index.parent!==hash||index.schema!==1||
     index.control!=="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"||
     !matchedWeather(rows)||index.rows?.length!==544||
     Object.keys(index.runs||{}).sort().join()!=="rainy,ridge")
    throw Error("Unmatched gallery");
  for(const [key,query] of Object.entries(latestSettings)){
    if(index[key+"Query"]!==query||!isDigest(index.runs[key]))
      throw Error("Unexpected gallery settings");
  }
  const joined=rows.map((row,i)=>{
    const next=index.rows[i];
    if(row.side!==next.side||row.m!==next.m)throw Error("Changed camera");
    for(const [key,ref] of Object.entries(pairNames)){
      const a=next[key],b=row[ref];
      if(!validPair(a?.images)||a.images[0]!==b.images[0]||
         a.changed!==(a.images[0].slice(3)!==a.images[1].slice(4))||
         !["count","crests","extended"].every(k=>a[k]===b[k]))
        throw Error("Changed planting or unmatched control");
    }
    return {...row,ridge:next.ridge,rainy:next.rainy};
  });
  checkRerun(index,joined);
  return joined;
}
export function photos(row,mode){
  if(mode==="latest")return [row.ridge.images[1],row.rainy.images[1]];
  if(mode==="weather")return [row.tour.images[1],row.storm.images[1]];
  return (row[mode]||row).images;
}
const modern=["tour","storm"];
const options={
  drive:["Daylight"],
  tour:["Tour"],
  storm:["Storm"],
  trial:["Trial","broad=1&leaf=1&sun=overhead&water=1&distance=1"],
  sectors:["Planting","sectors=1"],
  horizon:["Distant terrain","horizon=1"],
  horizon2:["Visible terrain","horizon2=1"],
  horizon3:["Wider horizon","horizon3=1"]
};
const followups=Object.keys(options).filter(k=>k!=="trial");
const validPair=images=>Array.isArray(images)&&images.length===2&&
  /^v9\/[a-f0-9]{64}\.jpg$/.test(images[0])&&/^lab\/[a-f0-9]{64}\.jpg$/.test(images[1]);

export function check(doc){
  if(doc.schema!==1||doc.rows?.length!==544||doc.control!=="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"||
      !/^[0-9a-f]{64}$/.test(doc.sweep)) throw Error("Unexpected scene");
  const names=Object.keys(doc.runs||{});
  for(const name of names){
    if(!followups.includes(name)||!/^[a-f0-9]{64}$/.test(doc.runs[name]))throw Error("Invalid follow-up");
    if((modern.includes(name)||name==="drive")&&(!snapshots[name]||doc[name+"Query"]!==snapshots[name]))
      throw Error("Invalid driver settings");
  }
  doc.rows.forEach(({side,m,section,images,review:r},i)=>{
    if(side!=="LR"[i%2]||m!==50*Math.floor(i/2)||section!==letter(m)||!validPair(images))
      throw Error("Unexpected pair");
    for(const name of followups){
      const alt=doc.rows[i][name];
      if(!names.includes(name)){
        if(alt!==undefined)throw Error("Unregistered follow-up");
        continue;
      }
      if(!validPair(alt?.images)||!Number.isSafeInteger(alt.count)||alt.count<0||
        alt.changed!==(alt.images[0].slice(3)!==alt.images[1].slice(4)))throw Error("Invalid follow-up");
      if(modern.includes(name)&&(!Number.isSafeInteger(alt.extended)||alt.extended<0||alt.extended>192||
        !Number.isSafeInteger(alt.crests)||alt.crests<0||alt.crests>54||alt.extended+alt.crests>alt.count))
        throw Error("Invalid tree counts");
    }
    if(r!==null&&(!Object.hasOwn(kinds,r.kind)||![0,1,2,3].includes(r.priority)||
       ![r.action,r.note].every(x=>typeof x==="string"&&x.trim().length)))throw Error("Invalid observation");
  });
  return doc.rows;
}
// Pair the two actual candidate exposures. The standard before/after
// galleries remain usable if either run or its matching parent is absent.
export function matchedWeather(rows){
  return rows.length===544&&rows.every(({tour:a,storm:b})=>a&&b&&
    validPair(a.images)&&validPair(b.images)&&a.images[0]===b.images[0]&&
    ["count","crests","extended"].every(k=>a[k]===b[k]));
}
export function comparison(rows,requested){
  if(combined.includes(requested)&&rows[0]?.ridge&&rows[0]?.rainy)return requested;
  if(requested==="weather"&&matchedWeather(rows))return "weather";
  return followups.includes(requested)&&rows[0]?.[requested]?requested:"trial";
}
export function explore(mode,m,side){
  const weather=isWeather(mode);
  if(weather)mode=mode==="latest"?"rainy":"storm";
  const afternoon=mode==="july";
  const query=new URLSearchParams(afternoon?"scene=july&phase=7":latestSettings[mode]||snapshots[mode]||
    "ref=v9&woods=1&fields=1&paving=1&"+options[mode][1]);
  query.set("mode",weather||afternoon?"after":"split");
  query.set("m",m);
  query.set("yaw",side==="R"?31:-31);
  query.set("pitch",-7);
  query.set("fov",94);
  query.set("height",1.4);
  query.set("side",-1.45);
  return "growth.html?"+query;
}
export function metric(mode,alt){
  if(mode==="latest")return "Ridge drive at 7 s and Moving storm at 10 s. Drag to see the changing light, rain and road reflections at this position.";
  if(mode==="ridge"||mode==="rainy")return (mode==="ridge"?"Ridge drive at 7 s":"Moving storm at 10 s")+" with "+alt.count.toLocaleString("en-US")+" extra plants submitted for drawing.";
  if(mode==="weather")return "Daylight at 7 s and a passing storm at 10 s. The rain reaches different sections at different times. Both views use the same camera and planting.";
  if(!alt)return "High sun, broader hedges, light through leaves and revised water and hills.";
  const equal=alt.changed?"":" The two images are identical.";
  if(modern.includes(mode)){
    const label=mode==="tour"?"Tour · daylight at 7 s":"Storm · rain at 10 s";
    const nearby=alt.count-alt.extended-alt.crests;
    return label+" · Extra plants in this frame · "+nearby.toLocaleString("en-US")+
      " along the route, "+alt.crests+" on the crest, "+alt.extended+" distant trees."+equal;
  }
  return alt.count.toLocaleString("en-US")+(mode==="drive"?" extra plants with the combined lighting and surface detail":
    mode==="sectors"?" extra plants":" extra terrain triangles")+" submitted."+equal;
}
export function address(hash){
  const match=/^#(\d{1,5})-([LR])$/.exec(hash);
  return match&&Number(match[1])<=13550&&Number(match[1])%50===0?
    Number(match[1])/25+Number(match[2]==="R"):185;
}
export function nextIssue(rows,cursor){
  for(let n=1;n<rows.length;n++){
    const i=(cursor+n)%rows.length;
    if(rows[i].review?.priority>=2)return i;
  }
  return null;
}
export function findChange(rows,index,mode){
  for(let n=1;n<rows.length;n++){
    const i=(index+n)%rows.length;
    if(rows[i][mode]?.changed)return i;
  }
  return null;
}
function strip(rows,current){
  const c=$("strip"),ctx=c.getContext("2d");
  ctx.clearRect(0,0,c.width,c.height);
  rows.forEach(({review:r},i)=>{
    const x=Math.floor(i/2)*6,y=i%2*35;
    ctx.fillStyle=r?["#488569","#488569","#e2a84b","#cb512c"][r.priority]:"#d2d9d2";
    ctx.fillRect(x,y,6,33);
  });
  for(const x of sectors.slice(1,-1)){ctx.fillStyle="#fffefa";ctx.fillRect(x/50*6-1,0,2,68)}
  const x=Math.floor(current/2)*6+3,y=current%2*35;
  ctx.fillStyle="#0c211b";ctx.fillRect(x-6,y,12,33);
  ctx.fillStyle="#fffefa";ctx.fillRect(x-2,y+4,4,25);
}
function bars(atlas,index){
  const container=$("bands");container.replaceChildren();
  for(let b=0;b<5;b++){
    const r=atlas.table.get(Math.floor(index/2)*10+bandRow(index%2,b));
    const fraction=r[4]?100*r[6]/r[4]:null;
    const box=document.createElement("div");box.className="band";
    box.append(atlas.offsets[b]+"–"+atlas.offsets[b+1]+" m");
    const track=document.createElement("span"),fill=document.createElement("i"),value=document.createElement("b");
    fill.style.width=(fraction??0)+"%";track.append(fill);
    value.textContent=fraction===null?"—":+fraction.toFixed(1)+"%";
    box.title=r[6]+" of "+r[4]+" visible points";
    box.append(track,value);container.append(box);
  }
}
function reveal(cut){
  $("split").value=cut;
  $("pair").style.setProperty("--cut",cut+"%");
  $("wipe").hidden=cut===0||cut===100;
  $("stamp-left").style.visibility=cut<12?"hidden":"visible";
  $("stamp-right").style.visibility=cut>85?"hidden":"visible";
  $("flip").textContent=cut===0?"Show "+$("stamp-left").textContent:cut===100?"Split view":$("stamp-right").textContent==="Storm"?"Show storm":"Show trial";
}
function render(rows,atlas){
  let current=-1,token=0;
  const requested=new URLSearchParams(location.search).get("pass");
  let mode=comparison(rows,requested);
  const controls=[...document.querySelectorAll("[data-mode]")];
  for(const b of controls){
    const name=b.dataset.mode;
    b.hidden=combined.includes(name)?!rows[0].ridge:name==="weather"?!matchedWeather(rows):name!=="trial"&&!rows[0][name];
    b.onclick=()=>{mode=name;go(current,true)};
  }
  const checked=rows.filter(r=>r.review).length;
  $("counts").textContent="First sweep · "+checked+" of 544 reviewed · "+rows.filter(r=>r.review?.priority>=2).length+" flagged";
  $("complete").value=checked;
  $("content").hidden=false;
  for(const [i,start] of sectors.slice(0,-1).entries()){
    const button=document.createElement("button"),text=document.createElement("span");
    button.textContent="ABCDEF"[i];
    text.textContent=" · "+start/1000+" km";button.append(text);
    button.style.width=(sectors[i+1]-start)/136+"%";
    button.onclick=()=>go(start/25+current%2);
    $("sectors").append(button);
  }
  async function go(index,refresh=false){
    if(index<0||index>=rows.length||(!refresh&&index===current))return;
    current=index;
    const ticket=++token;
    const {m,side,section,review:r}=rows[index];
    const weather=isWeather(mode),latest=combined.includes(mode);
    const alt=rows[index][weather?(latest?"rainy":"storm"):mode];
    const folder=latest?addedPath:path;
    const images=photos(rows[index],mode);
    for(const b of controls)b.setAttribute("aria-pressed",b.dataset.mode===mode);
    const change=findChange(rows,index,mode);
    $("changed").hidden=change===null;$("changed").onclick=()=>go(change);
    $("stamp-left").textContent=weather?"Dry":"V9";
    $("stamp-right").textContent=weather?"Storm":mode==="ridge"?"Ridge drive":mode==="rainy"?"Moving storm":options[mode][0];
    $("split").setAttribute("aria-label",weather?"Reveal more daylight":"Reveal more of the original scene");
    reveal(+$("split").value);
    $("metric").textContent=metric(mode,alt);
    const right=side==="R";
    history.replaceState(null,"",location.pathname+(mode==="trial"?"":"?pass="+mode)+"#"+m+"-"+side);
    $("km").textContent=distance(m)+" km";
    $("left").setAttribute("aria-pressed",!right);$("right").setAttribute("aria-pressed",right);
    for(const [i,b] of [...$("sectors").children].entries())b.setAttribute("aria-pressed",section==="ABCDEF"[i]);
    $("back").disabled=index<2;$("next").disabled=index>=542;
    $("sector").textContent="Section "+section+" · "+(right?"Right":"Left")+" shoulder";
    $("section").textContent=distance(m)+"–"+distance(end(m))+" km";
    $("kind").textContent=r?(alt?"First review · ":"")+kinds[r.kind]+[""," · Reviewed"," · Check"," · Priority"][r.priority]:"Awaiting review";
    $("note").textContent=r?.note||"Both frames are ready. The section review is still in progress.";
    $("action").textContent=r?.action||"";
    $("dry").hidden=!weather;
    if(weather)$("dry").href=explore(latest?"ridge":"tour",m,side).replace("mode=split","mode=after");
    $("drive").textContent=weather?"Explore the storm in 3D ↗":"Explore this view in 3D ↗";
    $("drive").href=explore(mode,m,side);
    $("afternoon").hidden=!latest;
    if(latest)$("afternoon").href=explore("july",m,side);
    $("audit").href="growth-atlas.html#"+m/50+"-"+index%2+"-0-0-1";
    const issue=nextIssue(rows,index);
    $("flag").hidden=issue===null;$("flag").onclick=()=>go(issue);
    strip(rows,index);bars(atlas,index);
    $("busy").hidden=false;$("busy").textContent="Loading the matching pair…";
    try{
      const pair=await Promise.all(images.map(async name=>{
        const img=new Image();img.src=folder+name;await img.decode();
        if(img.naturalWidth!==982||img.naturalHeight!==552)throw Error("Unmatched size");
        return img;
      }));
      if(ticket!==token)return;
      pair.forEach((img,i)=>{const old=$(i?"trial":"base");img.id=old.id;img.alt=$(i?"stamp-right":"stamp-left").textContent+" at "+m+" metres, "+side;img.draggable=false;old.replaceWith(img)});
      $("busy").hidden=true;
      if(rows[index+2])for(const name of photos(rows[index+2],mode))new Image().src=folder+name;
    }catch{if(ticket===token)$("busy").textContent="Pair unavailable. Rebuild the local sweep."}
  }
  $("split").oninput=()=>reveal(+$("split").value);
  $("flip").onclick=()=>reveal(({0:100,100:50})[$("split").value]??0);
  $("back").onclick=()=>go(current-2);$("next").onclick=()=>go(current+2);
  $("left").onclick=()=>go(current&~1);$("right").onclick=()=>go(current|1);
  function pick(e){
    const {left,top,width,height}=$("strip").getBoundingClientRect();
    const station=Math.min(271,Math.max(0,Math.floor(272*(e.clientX-left)/width)));
    go(station*2+Number(e.clientY-top>height/2));
  }
  $("strip").onpointerdown=e=>{$("strip").setPointerCapture(e.pointerId);pick(e)};
  $("strip").onpointermove=e=>{if($("strip").hasPointerCapture(e.pointerId))pick(e)};
  window.addEventListener("keydown",e=>{
    if(e.altKey||e.metaKey||e.ctrlKey||e.target===$("split"))return;
    const button=({ArrowLeft:"back",ArrowRight:"next",ArrowUp:"left",ArrowDown:"right"})[e.key];
    if(button){e.preventDefault();$(button).click()}
  });
  window.addEventListener("hashchange",()=>go(address(location.hash)));
  go(address(location.hash));
}
async function get(url){
  const res=await fetch(url,{cache:"no-store"});if(!res.ok)throw Error("Missing private review");return res.json();
}
async function gallery(){
  const res=await fetch(path+"index.json",{cache:"no-store"});
  if(!res.ok)throw Error("Missing private review");
  const raw=await res.arrayBuffer(),rows=check(JSON.parse(new TextDecoder().decode(raw)));
  if(!matchedWeather(rows))return rows;
  try{
    const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",raw));
    const hash=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
    if(hash===earlierPin)return addPairs(rows,await get(addedPath+"index.json"),hash);
  }catch(error){
    console.warn("Showing the earlier captures only.",error.message);
  }
  return rows;
}
if(typeof document!=="undefined")Promise.all([gallery(),get(root+"growth/atlas.json").then(prepare)])
  .then(([rows,atlas])=>render(rows,atlas)).catch(error=>{
    $("counts").textContent="Matching local data is required. Run python -m scripts.sky_review.";
    console.error(error);
  });
