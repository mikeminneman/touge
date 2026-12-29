import {readTiming,timingFor} from "./gate-timing.mjs";
import {forestPair} from "./grove-study.mjs";
import {ridgeCheck} from "./ridge-check.mjs";
import {paintCheck} from "./paint-check.mjs";

export const stops = [
  [250,"Nagao","Check the clock at launch. Look for a clean white centre stripe between warm bands. Check whether straw clumps still repeat on the left and whether the right crest looks bare."],
  [424,"Paint transition","Watch the two narrow bands as they end about 6 m ahead. Note shimmer, gaps in the white line or a conspicuously sharp cut. Their final 90 m are less certain."],
  [710,"Hakone toll","Stay on the through lane. Check the divider, roof clearance, lane markings and shadows under the canopy."],
  [1608,"Wall face","Look for cable rails doubled over a wall on the left. Check for visible gaps around the retaining face."],
  [3675,"Fuji view","In clear conditions look down the descent. Watch for a ridge popping into view, a colour seam or a bare slope."],
  [4055,"Wall joints","Check the base and cap of the left wall. This run retains its original panels. Note any daylight, exposed earth or flickering at a join."],
  [4915,"Kojiri fork","Stay on the main road between the two islands. Check for grass in the pavement or paint across the turn by the island, about 50 m ahead. Does the car stay settled across the join?"],
  [4954,"Side road","Stay on the main route. Look left across the junction for a detached wedge of asphalt, a bare slope or a floating kerb. Record which opening and how far from the island."],
  [5760,"Cable rails","Check the right shoulder and the short gap between two candidate runs. Their material and endpoints remain uncertain."],
  [6186,"Buried cable","Check the cable to the left as you head south. The model partly buries it in a steep bank. A drainage channel may be missing here. Its true depth is unresolved."],
  [7495,"Ashinoko overlap","Check the road between 7,491 and 7,499 m for a visible kink, bump or change in steering. The flight strips differ in height. The model joins the road continuously."],
  [7900,"Middle join","Check for a steering kick, bump or missing road surface at the join. About 330 m later, look for the start of the measured dashes. Note any late calls."],
  [9948,"Right shoulder","Watch the drop on the right from the through lane. Note daylight through the terrain or a sudden change of bank. Do not drive onto the verge to test it."],
  [10300,"South join","Check the road edge, camber and sense of speed. Note any sudden change in grip or frame rate."],
  [11447,"Minami descent","Check whether the road markings remain readable over the crest and through the left bend. Note a broken or flashing stripe."],
  [12206,"Left drainage","Watch the left edge of the road. Look for a missing shoulder, daylight or a flat strip crossing the grass. Stay in the lane."],
  [12495,"Minami grade","Check for a change in pitch or banking over the next four metres. Sparse ground coverage leaves eight interpolated stations. Watch for an uneven right edge from the through lane."],
  [12857,"Toll approach","Look at the bank above the offices on the left, then the transition under the toll roof. Check whether the lane stays legible."],
  [12890,"South toll","Look for grass slivers across the forecourt, signs floating over the bank or a roof clipping the car."],
  [13840,"Finish approach","Check the end call and timing as you cross the line ahead. Keep enough room to stop. Record any recovery or frame-time problems from the drive."],
];
const shots = {
  start: ["Stationary view up the climb at Nagao","The white lines and cable rail are visible. Look at the flat crest and yellow-green band on the right, and the open bank on the left."],
  intro: ["Stage introduction in Free Practice","The opening camera gives a second angle on the trees, guardrail spacing and road surface."],
  park: ["Car in the service park","The car is above ground. A large, artificial bank rises behind the service area where the game levels its pad."],
};
export function logKey(number){
  if(number===null)return "touge.drive.skyline.v1";
  if(!Number.isInteger(number)||number<1||number>9999)throw Error("Unknown drive log");
  return "touge.drive.skyline.v2.b"+number;
}
export function preferredLog(log,requested){
  const info=historyInfo(log);
  if(!info||requested==="unassigned")return null;
  return log.builds.some(row=>row.number===requested)?requested:info.matched;
}
// Bind instructions to the reviewed receipt rather than guessing from the build number.
export function forestViews(history,number){
  try { forestPair(history,number); } catch { return []; }
  // Keep both poses on the normal haze setting. Only the grove changes.
  const view=(m,yaw,mode)=>"pass.html?"+new URLSearchParams({
    project:"skyline",layer:"reference",vs:number,m,map:0,yaw,pitch:3,view:mode,study:"forest",forest:mode==="back"?8:65
  });
  return [
    ["Compare the forest in 3D",view(250,12,"lane")],
    ["Look back toward Fuji",view(620,180,"back")]
  ];
}

export function promptAt(m,build,history){
  const base=stops.find(row=>row[0]===m);
  if(!base)throw Error("Unknown checkpoint");
  const checks=[base[2]], references=[];
  if(!build)return {checks,references};
  if(m===7495)references.push(
    ["Compare the two flight strips","generated/projects/skyline/road-gap/ashinoko.png"],
    ["Read the Ashinoko note","generated/projects/ashinoko/sections.html?id=climb-border"]
  );
  if(m===12495)references.push(
    ["Inspect the excluded returns","generated/projects/skyline/road-gap/minami.png"],
    ["Read the Minami note","generated/projects/minami/sections.html?id=southern-gap"]
  );
  const {features,number}=build;
  const has=s=>features.includes(s);
  const red=features.some(label=>/^\d+ red panels$/.test(label));
  if(m===250 && has("Muted white lines")){
    checks.push("Check the muted white line in sunshine and in shadow. Look for a repeating pattern near the bonnet.");
    references.push(["Compare the two white finishes",archived(m,number)+"&prior=50"]);
  }
  if(m===250 && has("Grove colour trial")){
    checks.push("Follow the lower edge of the distant forest on the right. Note a hard edge, a stretched patch or shimmering leaves.");
    references.push(...forestViews(history,number));
  }
  if(m===710 && has("Surveyed slopes")){
    checks.push("Look for grass breaking through the left concrete island as you leave the roof.");
    references.push(["Inspect the exit slab",archived(754,number)+"&pitch=-5"]);
  }
  if(m===12206 && (has("Extended gutters (both)") || has("Extended gutters (section)"))){
    checks.push("Look for a short grey strip at the edge. The extra lining does not change wheel contact.");
    references.push(["Check the measured profiles","generated/projects/skyline/road-gap/drains-34.png"]);
    if(has("Extended gutters (both)")){
      references.push(["Second strip near the toll",archived(12820,number)+"&pitch=-10&yaw=-12"]);
    }
  }
  if(m===12857 && has("Minami canopy")){
    checks.push("Check for new trees appearing suddenly behind the offices or covering the roof.");
    references.push(["Check the hillside trees",archived(12835,number)+"&pitch=-2"]);
  }
  if(m===12890 && has("Paving edges")){
    references.push(["Inspect the toll passage",archived(12910,number)+"&pitch=3"]);
  }
  if(m===4055){
    checks.push("Look high on the left from 4,044 m. The narrow recess is near 4,053 m. The drive log keeps its original stop.");
    references.push(["Approach the wall",archived(4043.75,number)+"&view=lane&pitch=-6"],
      ["Check the Build 37 recess","generated/projects/skyline/road-gap/wall-37.png"]);
  }
  if(m===4954 && has("Kojiri turn markings")){
    checks.push("The stop marking faces side traffic. Check that it stays off the main road.");
    references.push(["Read the mobile scan","turn.html"],["Look from the side road",archived(4968,number)+"&view=branch"]);
  }
  if(m===4954 && has("Kojiri tapered median")){
    checks.push("Check both edges of the taper on the right. Watch the rough grass edge near its narrow end.");
    references.push(["Median from above",archived(4958,number)+"&view=high&yaw=90&pitch=-76"]);
  }
  if(m===6186)references.push(
    ["Reverse view of the cable",archived(6194,number)+"&view=back&yaw=199&pitch=-3"],
    ["Build 31 bank cross-sections","generated/projects/skyline/cable-depth/index.html"]
  );
  if(m===9948){
    references.push(["Check the shoulder survey","right-drop.html"]);
    if(red)checks.push("Use the red bands to locate the bend. The centre stripe should stay continuous here.");
  }
  if(m===11447 && red)checks.push("The red bands should sit inside the left lane. Report any shimmer or paint covering the white lines.");
  if(red && (m===9948 || m===11447)){
    references.push(["Check the red bands","panels.html?m="+m+"&build="+number]);
  }
  if((m===7900 || m===11447) && has("Southern dashes")){
    if(m===7900)checks[0]="Check for a bump at the join and the first breaks in the white stripe just after it. Note any late calls.";
    else checks.push("The centre line breaks between some of the red bands. Some white strokes may still look too long.");
    references.push(["Compare stripe measurements","dashes.html?set=south&b="+number+"&gap="+(m===7900?1:105)]);
  }
  if(m===12857 && has("Toll warning")){
    checks.push("Look for five white characters on the asphalt. Record where the warning becomes readable and whether any stroke disappears.");
    references.push(["Compare the five characters","inscription.html"]);
  }
  return {checks,references};
}

export function restore(raw) {
  let saved;
  try { saved = JSON.parse(raw); } catch { saved = {}; }
  return stops.map(([m,name]) => {
    const row = Array.isArray(saved) && saved.find(r=>r?.guide_m===m);
    const notes = typeof row?.notes==="string" ? row.notes.slice(0,3000) : "";
    const result = ["pass","flag"].includes(row?.result) ? row.result : "";
    return {guide_m:m,name,notes,result};
  });
}
export function summary(rows) {
  const count = value => rows.filter(row=>row.result===value).length;
  return (count("pass")+count("flag"))+" / "+rows.length+" reviewed · "+count("flag")+" flagged";
}
export function links(m) {
  const path = "pass.html?project=skyline&m="+m;
  const view=path+"&vs=8&map=0"+({250:"&clear=1&yaw=15&pitch=4",424:"&pitch=-6",710:"&yaw=-12&pitch=3",3675:"&clear=1&pitch=3&yaw=30",4055:"&yaw=-42&pitch=-3",4954:"&yaw=-16&pitch=-6",5760:"&yaw=16",9948:"&yaw=20&pitch=-6"}[m]??"");
  return {
    scene:view+"&layer=stage",
    baseline:view+"&layer=reference",
    survey:path,
    aerial:"skylines.html?section=skyline&m="+m
  };
}
export function historyInfo(log){
  const rows=log?.builds;
  if(!Array.isArray(rows) || !rows.length || rows.some((row,i)=>
    !Number.isInteger(row?.number) || row.number<1 || row.number>9999 ||
    (i && row.number<=rows[i-1].number) || typeof row.installed!=="boolean" ||
    ![row.size,row.triangles,row.trees,row.plants].every(n=>Number.isSafeInteger(n) && n>=0) ||
    !Array.isArray(row.features) || !/^[a-f0-9]{64}$/.test(row.collision))) return null;
  const match=rows.filter(r=>r.installed);
  if(match.length>1 || !Number.isFinite(Date.parse(log.checked))) return null;
  return {matched:match[0]?.number??null,latest:rows.at(-1).number,
    same:rows.every(row=>row.collision===rows[0].collision)};
}
export function archived(m,number){
  if(!Number.isInteger(number)||number<1||number>9999)throw Error("Unknown archive");
  return links(m).baseline.replace("&vs=8&","&vs="+number+"&");
}
export function gameViews(log,id){
  if(!Object.hasOwn(shots,id)||!historyInfo(log))return [];
  return log.builds.filter(r=>typeof r.captures?.[id]==="string"&&r.captures[id].trim()).map(r=>({
    number:r.number, caption:r.captures[id],
    src:"generated/projects/skyline/drive/b"+r.number+"/"+id+".jpg"
  })).reverse();
}
export function comparison(views,right,left){
  const chosen=views.find(v=>v.number===right)??views[0];
  const others=views.filter(v=>v!==chosen);
  const earlier=others.find(v=>v.number===left)??others.find(v=>v.number<chosen.number)??others[0];
  return {chosen,earlier,others};
}
export function timingLabel(m,clock=null){
  if(!stops.some(stop=>stop[0]===m))throw Error("Unknown checkpoint");
  const t=clock?.(m);
  if (Number.isFinite(t))return Math.abs(t)<0.5?"Timing line":(t/1000).toFixed(3)+" km timed";
  return m===250?"Timing line":"≈ "+((m-250)/1000).toFixed(2)+" km timed";
}
const evidence={
  250:["forest/crest.png","How close is the distant tree line?"],
  3675:["lake-b14.json","Where can you see Lake Ashi?"],
  4915:["drive/kojiri-inlet.png","See both openings in the mobile survey"],
  5760:["rails/index.html","Review the cable survey profiles"]
};
function init(){
  const $ = id=>document.getElementById(id);
  let current = 0, matched = null, notebook=null, edited=false, timing=null;
  const updateClock=()=>{
    const clock=timingFor(timing,library?.builds.find(r=>r.number===notebook));
    $("timed").textContent=timingLabel(rows[current].guide_m,clock);
    $("timed").title=clock?"Distance along the exported centreline from the timing gate":"Approximation from the guide, less 250 m";
  };
  const logs=new Map();
  function read(number){
    const key=logKey(number);
    if(!logs.has(key)){
      let raw=null;
      try { raw=localStorage.getItem(key); }
      catch { $("save").textContent = "Browser storage unavailable. Use Save log."; }
      logs.set(key,restore(raw));
    }
    return logs.get(key);
  }
  $("save").textContent = "Saved in this browser. Save log exports a JSON copy.";
  let rows = read(null);
  const archives=[];
  const controls = rows.map(({guide_m:m,name},i)=>{
    const button=document.createElement("button");
    for(const [tag,value] of [["span",m.toLocaleString("en-US")+" m"],["b",name],["i",""]]){
      const child=document.createElement(tag);
      child.textContent=value;
      button.append(child);
    }
    button.onclick=()=>{choose(i);pinSelection();};
    $("stops").append(button);
    return button;
  });
  function progress(){
    controls.forEach((button,i)=>{
      button.setAttribute("aria-pressed",String(i===current));
      const row=rows[i];
      button.dataset.result=row.result;
      const label=row.result==="pass"?"Looks right":row.result==="flag"?"Needs work":"Unreviewed";
      button.setAttribute("aria-label",row.name+", "+row.guide_m+" metres, "+label);
      button.lastElementChild.textContent=row.result==="pass"?"✓":row.result==="flag"?"!":"";
    });
    $("count").textContent=summary(rows);
  }
  function choose(i){
    current=i;
    const {guide_m:m,name,notes,result}=rows[i];
    $("where").textContent=name+" · "+m.toLocaleString("en-US")+" m";
    updateClock();
    if(matched)$("installed").href=archived(m,matched);
    $("selected-build").hidden=!notebook;
    if(notebook){
      $("selected-build").textContent="View Build "+notebook+" ↗";
      $("selected-build").href=archived(m,notebook);
    }
    const cue=promptAt(m,library?.builds.find(b=>b.number===notebook),library);
    $("look").textContent=cue.checks.join(" ");
    const more=$("detail-links");
    more.replaceChildren();
    more.hidden=!cue.references.length;
    for(const [text,href] of cue.references){
      const link=document.createElement("a");
      link.href=href;
      link.target="_blank";
      link.rel="noopener";
      link.textContent=text+" ↗";
      more.append(link);
    }
    for(const [id,url] of Object.entries(links(m))) $(id).href=url;
    for(const {a,number} of archives) a.href=archived(m,number);
    const proof=$("evidence");
    proof.hidden=true;
    if(evidence[m]){
      const [path,title]=evidence[m];
      const url="generated/projects/skyline/"+path;
      proof.textContent=title+" ↗";
      proof.href=path.startsWith("lake-")?"lake.html?b=14":url;
      fetch(url,{method:"HEAD"}).then(r=>{
        if(r.ok&&rows[current].guide_m===m)proof.hidden=false;
      }).catch(()=>{});
    }
    $("notes").value=notes;
    $("result").value=result;
    progress();
  }
  function save(){
    edited=true;
    rows[current].notes=$("notes").value;
    rows[current].result=$("result").value;
    progress();
    try {localStorage.setItem(logKey(notebook),JSON.stringify(rows)); $("save").textContent="Saved in this browser. Save log exports a JSON copy.";}
    catch { $("save").textContent="Changes are in memory only. Use Save log before leaving."; }
  }
  $("notes").oninput=save;
  $("result").onchange=save;
  function openLog(number){
    notebook=number;
    rows=read(number);
    $("log-build").value=number===null?"":String(number);
    choose(current);
  }
  function pinSelection(){
    const url=new URL(location.href);
    url.searchParams.set("m",String(rows[current].guide_m));
    if(library)url.searchParams.set("build",String(notebook??"unassigned"));
    history.replaceState(null,"",url);
  }
  $("log-build").onchange=()=>{
    openLog(Number($("log-build").value)||null);
    pinSelection();
  };
  $("export").onclick=()=>{
    const data={project:"skyline",build:notebook,station:"guide metres from Nagao",at:new Date().toISOString(),checkpoints:rows};
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    a.download="skyline-drive-"+(notebook?"b"+notebook:"unassigned")+"-"+data.at.slice(0,10)+".json";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  };
  const query=new URLSearchParams(location.search);
  const colour=ridgeCheck($), lines=paintCheck($);
  const panel={ridge:"ridge-check",paint:"line-check"}[query.get("check")];
  let reveal=typeof panel==="string";
  function measure(left,right){
    lines(left,right);
    colour(left,right);
    if(left && right && reveal){
      reveal=false;
      // Wait for the expanded table and matched crops to set their height.
      const detail=$(panel);
      detail.addEventListener("toggle",()=>{
        if(detail.open && !detail.hidden)detail.scrollIntoView({block:"start"});
      },{once:true});
      detail.open=true;
    }
  }
  let captureLoad=0;
  const tabs=document.querySelectorAll("[data-shot]");
  let library=null, selected="start";
  let requested=Number(query.get("right")), reference=Number(query.get("left"));
  $("divide").oninput=()=>$("full").style.setProperty("--split",$("divide").value+"%");
  $("capture").onchange=()=>{
    const right=Number($("capture").value);
    if(right===Number($("earlier").value))reference=Number($("build").dataset.number);
    requested=right;
    shot(selected);
  };
  $("earlier").onchange=()=>{reference=Number($("earlier").value);shot(selected);};
  function shot(id){
    const job=++captureLoad;
    measure();
    selected=id;
    const [alt,caption]=shots[id];
    const views=gameViews(library,id);
    const {chosen,earlier,others}=comparison(views,requested,reference);
    const n=chosen?.number??8;
    $("capture").replaceChildren(...views.map(row=>new Option("Build "+row.number,String(row.number))));
    $("capture").value=String(n);
    $("earlier").replaceChildren(...others.map(row=>new Option("Build "+row.number,String(row.number))));
    $("comparison").hidden=views.length<2;
    $("prior").hidden=$("wipe").hidden=true;
    $("build").dataset.number=String(n);
    $("build").textContent=earlier?"Builds "+earlier.number+" / "+n:"Build "+n;
    $("enlarge").textContent="Build "+n+" ↗";
    $("shot").alt=alt+", Build "+n;
    $("caption").textContent=chosen?.caption??caption;
    if(earlier){
      $("earlier").value=String(earlier.number);
      $("left-label").textContent="Build "+earlier.number;
      $("control").alt=alt+", Build "+earlier.number;
      $("control").onload=()=>{$("prior").hidden=$("wipe").hidden=false;};
      $("control").onerror=()=>{$("prior").hidden=$("wipe").hidden=true;};
      $("control").src=earlier.src;
    }else $("control").onload=null;
    $("shot").onload=()=>{$("full").hidden=false;$("absent").hidden=true;};
    $("shot").onerror=()=>{$("full").hidden=true;$("absent").hidden=false;$("wipe").hidden=true;};
    $("shot").src=$("full").href=chosen?.src??"generated/projects/skyline/drive/b8/"+id+".jpg";
    if(id==="start" && earlier && chosen){
      Promise.all([$("shot").decode(),$("control").decode()]).then(()=>{
        if(job===captureLoad)measure(earlier.number,chosen.number);
      }).catch(()=>{if(job===captureLoad)measure();});
    }
    tabs.forEach(tab=>tab.setAttribute("aria-pressed",String(tab.dataset.shot===id)));
  }
  tabs.forEach(tab=>tab.onclick=()=>shot(tab.dataset.shot));
  shot("start");
  readTiming().then(value=>{timing=value;updateClock();});
  const initial=Number(new URLSearchParams(location.search).get("m"));
  choose(Math.max(0,rows.findIndex(row=>row.guide_m===initial)));
  fetch("generated/projects/skyline/builds.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(log=>{
    const info=historyInfo(log);
    if(!info)return;
    library=log;
    matched=info.matched;
    for(const {number} of log.builds.slice().reverse()){
      const label="Build "+number+(number===matched?" · installed at check":"");
      $("log-build").append(new Option(label,String(number)));
    }
    const desired=new URLSearchParams(location.search).get("build");
    if(!edited)openLog(preferredLog(log,desired==="unassigned"?desired:Number(desired)));
    if(matched){
      $("installed").textContent="Installed at check · "+matched+" ↗";
      $("installed").href=archived(rows[current].guide_m,matched);
      $("installed").hidden=false;
    }
    shot(selected);
    $("matched").textContent=info.matched?"Installed at last check · Build "+info.matched:"Private builds";
    $("reviewed").textContent="Latest archive · "+info.latest;
    const when=new Date(log.checked).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
    $("verified").textContent=when+(info.matched?" · All six files matched.":".")+(info.same?" All builds share the same collision mesh.":" Collision changed between builds.");
    for(const row of log.builds.slice().reverse()){
      const tr=document.createElement("tr"), cell=document.createElement("td"), a=document.createElement("a");
      a.href=archived(rows[current].guide_m,row.number);
      a.textContent="Build "+row.number+" ↗";
      a.target="_blank";
      a.rel="noopener";
      a.title=row.features.join(" · ")||"First connected package";
      archives.push({a,number:row.number});
      cell.append(a);
      tr.append(cell);
      for(const v of [(row.size/1048576).toFixed(1),(row.triangles/1e6).toFixed(3)+"M",row.trees.toLocaleString(),row.plants.toLocaleString()]){
        const td=document.createElement("td");
        td.textContent=v;
        tr.append(td);
      }
      if(row.installed)tr.className="matched";
      $("builds").append(tr);
    }
    $("history").hidden=false;
  }).catch(()=>{ /* Notes and captures also work without a local archive. */ });
}
if(typeof document!=="undefined" && document.getElementById("log-build"))init();
