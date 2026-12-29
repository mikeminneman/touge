import {fromImage} from "./paint-check.mjs";
import {patches,readCapture} from "./ridge-check.mjs";
import {readTiming,timingFor} from "./gate-timing.mjs";
import {archived,forestViews,gameViews,historyInfo,logKey,restore,timingLabel} from "./drive-check.mjs";

export const points=[
 [250,"Nagao start","Watch the ridge on the right and the three painted lines. Look for flicker, popping trees or distracting repetition as you move.","&pitch=3&yaw=12"],
 [710,"Hakone toll","Stay in the through lane. Watch the shadow under the roof, the concrete on the left and any grass breaking through the exit.","&pitch=0"],
 [4915,"Kojiri fork","Stay on the main road between the two islands. Check the paint and the edge of the side road. Does the car stay settled across the join?","&pitch=-6"],
 [7900,"Middle join","Watch for a bump, grip change or steering kick. Farther on, look for daylight past the right shoulder near 9,948 m.","&pitch=-5"],
 [11447,"Minami descent","Check the broken centre stripe through the left bend and the red markings on the descent. Watch for a flat strip outside the left edge near 12,206 m.","&pitch=-7"],
 [12857,"Toll approach","Check the road lettering and tree line above the offices. Look for grass on the apron and a sudden horizon cut. Confirm the final timing at Hakone Pass.","&pitch=0"]
];

export function selectBuild(history) {
  const info=historyInfo(history);
  if (!info) throw Error("Run the local archive and installation check.");
  const row=history.builds.find(r=>r.number===(info.matched??info.latest));
  const frames=gameViews(history,"start");
  const frame=frames.find(f=>f.number===row.number)??null;
  const prior=frames.find(f=>f.number<row.number)??null;
  return {row,frame,prior,info};
}

export function comparisons(history) {
  const {row}=selectBuild(history);
  const captured=new Set(gameViews(history,"start").map(f=>f.number));
  const pairs=[];
  let current=row;
  for(const [check,label,flag] of [["ridge","Ridge","Grove colour trial"],["paint","Stripes","Muted white lines"]]){
    if (current.control?.check!==check)continue;
    const before=history.builds.find(r=>r.number===current.control.number);
    if (!before || before.number>=current.number || before.features.includes(flag) ||
      !current.features.includes(flag) || current.features.length!==before.features.length+1 ||
      !before.features.every(f=>current.features.includes(f)) ||
      ["collision","triangles","trees","plants"].some(k=>before[k]!==current[k]))break;
    const left=before.number, right=current.number;
    if (captured.has(left) && captured.has(right)) {
      // Leave the user's drive log on the selected build, even for an earlier pair.
      const url=new URLSearchParams({build:row.number,m:250,check,left,right});
      pairs.push({check,label,left,right,href:"drive-check.html?"+url});
    }
    current=before;
  }
  return pairs.reverse();
}

export function trace(ride) {
  const a=ride?.path;
  if (ride?.project!=="skyline" || ride.guide!=="skylines" || !Array.isArray(a) || a.length<2 ||
      a.some((r,i)=>!Number.isFinite(r?.[7])||!Number.isFinite(r[3])||(i>0&&r[7]<a[i-1][7])) ||
      a[0][7]!==0 || a.at(-1)[7]<points.at(-1)[0]) throw Error("Missing the Skyline elevation profile.");
  const lo=a.reduce((v,r)=>Math.min(v,r[3]),Infinity);
  const hi=a.reduce((v,r)=>Math.max(v,r[3]),-Infinity);
  const xy=r=>[1000*r[7]/a.at(-1)[7],68-54*(r[3]-lo)/Math.max(hi-lo,1)];
  const stride=Math.max(1,Math.floor(a.length/900));
  const path="M"+a.filter((r,i)=>i%stride===0||i===a.length-1).map(r=>xy(r).map(v=>v.toFixed(2)).join(",")).join("L");
  const marks=points.map(([m])=>{
    const i=a.findIndex(r=>r[7]>=m);
    const f=(m-a[i-1][7])/(a[i][7]-a[i-1][7]);
    return xy(a[i]).map((v,k)=>v*f+xy(a[i-1])[k]*(1-f));
  });
  return {path,marks};
}

export function tasks(raw,record,clock=null) {
  const {number:build,features}=record;
  const rows=restore(raw);
  return points.map(([m,name,text,camera])=>{
    const result=rows.find(r=>r.guide_m===m)?.result??"";
    const url=new URLSearchParams({project:"skyline",layer:"reference",vs:build,m,map:0});
    let prompt=text;
    for(const stop of [9948,12206]){
      const pos=stop.toLocaleString("en-US")+" m";
      if(prompt.includes(pos) && Number.isFinite(clock?.(stop))){
        prompt=prompt.replace(pos,timingLabel(stop,clock)+" (guide "+pos+")");
      }
    }
    if (m===11447 && !features.some(x=>/^\d+ red panels$/.test(x))) prompt="Watch the centre stripe through the crest and left bend. Record missing markings or a sudden change of material on the descent.";
    if (m===12857 && !features.includes("Toll warning")) prompt="Check the bank above the offices, the right skyline and the split under the roof. Confirm timing at the finish.";
    if (m===250 && !features.some(x=>x.startsWith("Warm bands"))) prompt="Watch the right skyline and centre line. Note any flicker, popping trees or obvious repetition as you move.";
    return {m,name,text:prompt,result,scene:"pass.html?"+url+camera,log:"drive-check.html?build="+build+"&m="+m};
  });
}

const $=id=>document.getElementById(id);
function make(tag,value,css=""){
  const node=document.createElement(tag);
  node.textContent=value;
  if (css)node.className=css;
  return node;
}
function remote(node,href){
  node.href=href; node.target="_blank"; node.rel="noopener"; return node;
}
export function readings(check,results) {
  const show=field=>results.map(field).map(v=>v.toFixed(1)).join(" → ");
  if (check==="paint"){
    const weak=results.some(r=>r.lines.some(line=>line.faint>0));
    return ["Centre white "+show(r=>r.lines[1].value),"Asphalt "+show(r=>r.lines[3].value),
      weak?"Low contrast detected. Inspect the samples before judging the paint.":""];
  }
  if (check!=="ridge")throw Error("Unknown comparison.");
  return ["Ridge brightness "+show(r=>r[0].brightness),"Excess green "+show(r=>r[0].green),
    "Road brightness "+show(r=>r[1].brightness)];
}

async function comparePair(history,{check,left,right,href}) {
  const frames=gameViews(history,"start");
  const images=await Promise.all([left,right].map(async n=>{
    const picture=new Image();
    picture.alt="Build "+n+" · "+(check==="paint"?"Nagao stripes":"Nagao ridge");
    picture.src=frames.find(f=>f.number===n).src;
    await picture.decode();
    if(picture.naturalWidth!==1920||picture.naturalHeight!==1080)throw Error("Incompatible framing.");
    return picture;
  }));
  const paint=check==="paint", title=paint?"White road paint":"Distant forest";
  const measures=images.map(image=>paint?fromImage(image):patches.map(p=>readCapture(image,p).stats));
  const row=make("div","","pair"), words=make("div","","pair-text");
  words.append(make("h3",title));
  for(const value of readings(check,measures)){
    if(value)words.append(make("p",value));
  }
  words.append(remote(make("a","Inspect the samples ↗"),href));
  if (!paint)for(const [label,view] of forestViews(history,right)){
    const p=make("p","");
    p.append(remote(make("a",label+" ↗"),view));
    words.append(p);
  }
  row.append(words);
  const [x,y,w,h]=paint?[720,450,522,174]:[1290,220,615,205];
  for (const [i,img] of images.entries()) {
    const photo=make("figure",""),crop=make("div","","crop");
    img.style.cssText="width:"+1920*100/w+"%;left:"+(-x*100/w)+"%;top:"+(-y*100/h)+"%";
    crop.append(img);
    photo.append(crop,make("figcaption","Build "+[left,right][i]));
    row.append(photo);
  }
  return row;
}

async function start(){
  const read=async file=>{
    const r=await fetch("generated/projects/skyline/"+file+".json",{cache:"no-store"});
    if(!r.ok)throw Error("Missing local drive inputs. Refresh the ride and build history.");
    return r.json();
  };
  const [history,ride,timing]=await Promise.all([read("builds"),read("ride/index"),readTiming()]);
  const {row,frame,info}=selectBuild(history);
  const {path,marks}=trace(ride), number=row.number;
  const clock=timingFor(timing,row,ride);
  const when=new Date(history.checked).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
  $("status").textContent="Build "+number+(info.matched?" · Installed at check":" · Archive only");
  $("check").textContent=(info.matched?"All six files matched at the installation check on ":"Archive only. Installation was unverified at the check on ")+when+
    ". The latest archive is Build "+info.latest+". "+(info.same?"All recorded builds share the same collision mesh. ":"Collision varies across builds. ")+
    "A parked check cannot verify the route in motion or the frame rate.";
  $("credit").textContent=ride.credit;
  $("line").setAttribute("d",path);
  $("hill").setAttribute("d",path+"L1000,80 L0,80Z");
  const fmt=v=>v.toLocaleString("en-US");
  $("metrics").textContent=fmt(row.trees)+" trees · "+fmt(row.plants)+" low plants · "+fmt(row.triangles)+" merged triangles · "+(row.size/1048576).toFixed(1)+" MiB";
  remote($("log"),"drive-check.html?build="+number);
  remote($("scene"),archived(250,number));
  for (const a of document.querySelectorAll(".lab a,.meta a"))remote(a,a.href);
  const unavailable=()=>{
    $("frame").hidden=true;
    $("frame").onerror=null;
    $("frame").removeAttribute("src");
    $("source").textContent="No matching stationary start capture for this build.";
  };
  if (frame) {
    $("frame").onerror=unavailable;
    $("frame").alt="Free Practice at Nagao, Build "+number+" at rest";
    $("frame").src=frame.src;
    $("source").textContent="Game capture · Build "+number+" · Stationary";
  } else unavailable();
  const pairs=comparisons(history);
  if (pairs.length) {
    $("pairs").hidden=false;
    const link=make("a","See before and after ↓");
    link.href="#pairs";
    $("comparisons").append(link);
    for(const pair of pairs){
      const {label,left,right,href}=pair;
      $("comparisons").append(remote(make("a",label+" · "+left+" vs "+right+" ↗"),href));
      const holder=make("div","Loading "+label.toLowerCase()+"…");
      $("views").append(holder);
      comparePair(history,pair).then(row=>holder.replaceWith(row)).catch(()=>{
        holder.textContent="Could not read the matching "+label.toLowerCase()+" captures.";
      });
    }
  }
  for(const id of ["bench","shelf"]){
    const study=$(id);
    fetch(study.href,{method:"HEAD"}).then(r=>{
      if (r.ok) study.hidden=false;
    }).catch(()=>{});
  }

  function loadNotes(){
    let raw;
    try{raw=localStorage.getItem(logKey(number));}catch{raw=null;}
    const rows=tasks(raw,row,clock);
    $("progress").textContent=rows.filter(r=>r.result).length+" / 6 reviewed · "+rows.filter(r=>r.result==="flag").length+" flagged";
    $("watches").replaceChildren(); $("pins").replaceChildren();
    for (const [i,row] of rows.entries()) {
      const id="at-"+row.m, item=make("section","","watch");
      item.id=id;
      item.dataset.result=row.result;
      const pin=make("a",String(i+1),"pin");
      pin.href="#"+id;pin.setAttribute("aria-label",row.name);
      pin.style.left=marks[i][0]/10+"%";pin.style.top=marks[i][1]/.8+"%";
      $("pins").append(pin);
      const title=make("div","");
      title.append(make("h3",row.name));
      if(clock)title.append(make("small",timingLabel(row.m,clock),"timed"));
      title.append(make("small",fmt(row.m)+" m · "+({pass:"Passed",flag:"Flagged"}[row.result]??"Unreviewed")));
      const buttons=make("div","","links");
      buttons.append(remote(make("a","3D view ↗"),row.scene),remote(make("a","Log ↗"),row.log));
      item.append(make("span",String(i+1).padStart(2,"0"),"number"),title,make("p",row.text),buttons);
      $("watches").append(item);
    }
  }
  window.addEventListener("storage",e=>{if(e.key===null||e.key===logKey(number))loadNotes();});
  loadNotes();
  fetch("generated/projects/skyline/runs/morning43/index.json",{method:"HEAD"})
    .then(r=>{if(r.ok)$("runGallery").hidden=false;}).catch(()=>{});
  $("message").hidden=true;
  $("review").hidden=false;
  if(/^#(?:at-\d+|pairs)$/.test(location.hash))$(location.hash.slice(1))?.scrollIntoView();
}

if(typeof document!=="undefined")start().catch(error=>{
  $("status").textContent="No verified drive record";
  $("message").textContent=error.message;
});
