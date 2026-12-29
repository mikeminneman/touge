const spots = {
  before: ["Largest gap in B18", "The original surface cut across a steep bank. The refined surface follows the collision mesh much more closely at this position."],
  after: ["Largest gap in B19", "This gap at the outermost probe remains in both builds. It is the largest remaining difference on this fixed grid."],
  bank: ["Bank regression", "An early refinement raised the visible bank by over 20 cm above collision here. Build 19 reduces that error, but Build 18 was already close. The exact foot of the bank is uncertain."],
  "drop-a": ["Drop-off · first row", "An early version introduced a gap above 20 cm. Build 19 still differs more from collision than Build 18 at this point. Airborne returns suggest the physical drop may start farther from the road."],
  "drop-b": ["Drop-off · next row", "This check sits one grid row farther along the same drop. The large early error is gone, but the original surface matched collision more closely. The precise edge of the drop needs review."],
  north: ["Possible north ditch", "Agreement here can be misleading. Airborne measurements along this reach suggest a depression that both meshes bridge. The profile does not establish an open drain."],
  south: ["Possible south ditch", "Here the revised surface rises toward the collision mesh. Both may sit above a lower channel seen in the airborne survey. Its true shape and cover remain uncertain."],
};
const series = ["#f7f4de","#ffab82","#99e0cd"];
const format = n => n.toLocaleString("en-US");
const cm = n => (n > .005 ? "+" : "") + (Math.abs(n) < .005 ? 0 : n).toFixed(2) + " cm";
const $ = id => document.getElementById(id);

export function validate(data, archives) {
  const valid = data?.schema === "touge/shoulders/1" && data.builds?.join() === "18,19" &&
    data.offsetCm?.length === 25 && data.offsetCm.every((x,i) => x === 5+i*10) &&
    data.sections?.length === Object.keys(spots).length &&
    data.sections.every((s,i) => s.id === Object.keys(spots)[i] &&
      Number.isFinite(s.guide) && s.guide > 0 && ["left","right"].includes(s.side) &&
      Number.isInteger(s.probe) && s.probe >= 0 && s.probe < 25 &&
      typeof s.widthReview === "boolean" && s.heightCm.length === 3 &&
      s.heightCm.every(row => row.length === 25 && row.every(Number.isFinite))) &&
    archives.length === 2 && archives.every((entry,i) =>
      entry.project === "skyline" && entry.archive === data.builds[i] &&
      entry.frame === data.frame && entry.hashes.report === data.reports[i] &&
      entry.hashes["collision.glb"] === data.collision &&
      entry.hashes["render/touge_surface.glb"] === data.surfaces[i]);
  if (!valid) throw Error("The profile records do not match both archived builds.");
  return data;
}

export function rideLink(spot,build) {
  if (![18,19].includes(build)) throw Error("Unknown build");
  // The pass viewer uses guide metres. Move upstream to look at the chosen section.
  const left = spot.side === "left";
  const params = new URLSearchParams({
    project:"skyline",layer:"reference",vs:build,view:"lane",
    m:Math.max(0,spot.guide-4).toFixed(4),yaw:left?-35:51,pitch:left?-11:-18,
    trees:0,rails:0,map:0,
  });
  return "pass.html?" + params;
}

export function scale(spot, error, width, height) {
  const [collision] = spot.heightCm;
  const lines = error ? spot.heightCm.map(row=>row.map((n,i)=>n-collision[i])) : spot.heightCm;
  const values = lines.flat();
  const lo = Math.min(0,...values), hi = Math.max(0,...values);
  const span = Math.max(1,hi-lo);
  const step = [0.25,.5,1,2,5,10,20,25,50,100,200,500].find(n=>span/n<=5) ?? span/4;
  const bottom = Math.floor(lo/step)*step, top = Math.max(bottom+step, Math.ceil(hi/step)*step);
  const x = i => 47+(width-65)*i/24;
  const y = h => height-28-(height-44)*(h-bottom)/(top-bottom);
  const index = p => Math.max(0,Math.min(24,Math.round((p-47)*24/(width-65))));
  return {x,y,index,lines,bottom,top,step};
}

function draw(spot,error,index) {
  const svg = $("chart"), {width,height} = svg.getBoundingClientRect();
  if (width<100 || height<80) return;
  const {x,y,lines,step,bottom,top} = scale(spot,error,width,height);
  svg.replaceChildren();
  function add(tag,attrs,text) {
    const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
    if (text !== undefined) el.textContent=text;
    svg.append(el);
  }
  for (let h=bottom;h<=top+1e-7;h+=step) {
    add("line",{x1:x(0),x2:x(24),y1:y(h),y2:y(h),stroke:h===0?"#80979a":"#314548"});
    add("text",{x:x(0)-8,y:y(h)+4,"text-anchor":"end"},Number(h.toFixed(2)));
  }
  for(let i=0;i<=24;i+=width<500?6:4) {
    add("text",{x:x(i),y:height-6,"text-anchor":"middle"},i*10+5);
  }
  // Draw the dashed collision baseline on top so a close match stays visible.
  for (const k of [2,1,0]) {
    const points=lines[k].map((v,i)=>x(i)+","+y(v)).join(" ");
    add("polyline",{points,stroke:series[k],fill:"none","stroke-width":[2.3,3,3.8][k],
      "stroke-dasharray":["8 5","2 5","none"][k],"stroke-linejoin":"round","stroke-linecap":"round"});
  }
  add("line",{x1:x(index),x2:x(index),y1:5,y2:height-22,stroke:"#e2eae9","stroke-dasharray":"3 3"});
  lines.forEach((row,k)=>add("circle",{cx:x(index),cy:y(row[index]),r:[7,5,3][k],fill:series[k],stroke:"#102023"}));
}

async function main() {
  const load = async name => {
    const response = await fetch("generated/projects/skyline/"+name+".json",{cache:"no-store"});
    if (!response.ok) throw Error("Missing local check");
    return response.json();
  };
  const [raw,...archives]=await Promise.all(["shoulders/b19","history/b18/index","history/b19/index"].map(load));
  const data=validate(raw,archives);
  const params=new URLSearchParams(location.search);
  let spot = data.sections.find(s=>s.id===params.get("site")) || data.sections[0];
  let error=params.get("scale")==="gap";
  let index=spot.probe;
  $("count").textContent=format(data.probes);
  for (const key of ["over20","p99","worst"]) {
    const show = v => key==="over20" ? format(v) : v.toFixed(2)+" cm";
    const end=document.createElement("span");
    end.textContent=show(data.after[key]);
    $(key).append(show(data.before[key])+" → ",end);
  }
  const buttons=data.sections.map(s=>{
    const button=document.createElement("button");
    const position=document.createElement("span");
    position.textContent=s.guide.toFixed(2)+" m · "+s.side;
    button.append(spots[s.id][0],position);
    button.onclick=()=>{spot=s;index=s.probe;update();};
    $("sites").append(button);
    return button;
  });
  function update() {
    const [title,note]=spots[spot.id];
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",data.sections[i]===spot));
    $("station").textContent="Guide "+spot.guide.toFixed(2)+" m · "+spot.side+" shoulder";
    $("location").textContent=title;
    $("note").textContent=note;
    $("flag").hidden=!spot.widthReview;
    $("height").setAttribute("aria-pressed",!error);
    $("error").setAttribute("aria-pressed",error);
    $("axis").textContent=error?"Visible minus collision height (cm)":"Height above or below pavement edge (cm)";
    $("offset").value=index;
    $("position").textContent=data.offsetCm[index]+" cm";
    $("offset").setAttribute("aria-valuetext",$("position").textContent);
    spot.heightCm.forEach((row,k)=>{
      $("z"+k).textContent=cm(row[index]);
      if(k) $("e"+k).textContent=cm(row[index]-spot.heightCm[0][index]);
    });
    for(const build of [18,19]) $("open"+build).href=rideLink(spot,build);
    $("permalink").href="?site="+spot.id+"&scale="+(error?"gap":"height")+"&probe="+index;
    draw(spot,error,index);
  }
  $("height").onclick=()=>{error=false;update();};
  $("error").onclick=()=>{error=true;update();};
  $("offset").oninput=()=>{index=Number($("offset").value);update();};
  $("chart").onclick=e=>{
    const r=$("chart").getBoundingClientRect();
    index=scale(spot,error,r.width,r.height).index(e.clientX-r.left);
    update();
  };
  const selected=Number(params.get("probe"));
  if(params.has("probe") && Number.isInteger(selected) && selected>=0 && selected<25) index=selected;
  document.querySelector("main").hidden=false;
  $("status").hidden=true;
  update();
  new ResizeObserver(()=>draw(spot,error,index)).observe($("chart"));
}

if(typeof document!=="undefined") main().catch(()=>{
  document.querySelector("main").hidden=true;
  $("status").hidden=false;
  $("status").textContent="Missing or mismatched B18 and B19 profiles. Rebuild the local shoulder comparison.";
});
