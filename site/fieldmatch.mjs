const $ = id => document.getElementById(id);
const root = "generated/projects/skyline/brush/fieldmatch/";
const count = n => n.toLocaleString("en-US");
const percent = n => n == null ? "—" : (100 * n).toFixed(1) + "%";
const names = {agreement:"Both models",studio:"Unreal comparison",height:"Mature grass only", candidate:"Fitted low cover", cover:"Full low cover", original:"Original plants", b0:"SegFormer B0", b1:"SegFormer B1"};
const errors = s => s.onlyFirst + s.onlySecond;
const palette = ["#162e2a","#a9d9a1","#ff634c","#45b9ff","#717585"];
const overlayLabels = ["Neither","Both","Missing","Extra","Excluded"];

export function category(a,b,valid=true) {
  if (!valid) return 4;
  return a ? (b ? 1 : 2) : (b ? 3 : 0);
}
export function compare(first,second,valid) {
  if (first.length!==second.length || valid && valid.length!==first.length) throw Error("Mask sizes differ");
  const values = new Uint8Array(first.length), counts = [0,0,0,0,0];
  for (let i=0;i<first.length;i++) {
    values[i]=category(first[i],second[i],valid ? valid[i] : true);
    counts[values[i]]++;
  }
  return {values,counts};
}
export function checkTotals(counts,s) {
  if (counts[1]!==s.both || counts[2]!==s.onlyFirst || counts[3]!==s.onlySecond ||
      counts.slice(0,4).reduce((a,b)=>a+b,0)!==s.valid) throw Error("Masks disagree with the recorded counts");
}
// 5th to 95th percentile rows for each mask. Red and blue are disjoint pixels.
export function envelope(map,w,h,bins=32,minimum=100) {
  if (w*h!==map.length||w%bins) throw Error("Bad profile size");
  const rows=Array.from({length:bins},()=>[new Uint32Array(h),new Uint32Array(h)]);
  for (let i=0;i<map.length;i++) {
    const v=map[i];
    if (v===0||v===4) continue;
    const col=rows[Math.floor((i%w)/(w/bins))], y=Math.floor(i/w);
    if (v===1||v===2) col[0][y]++;
    if (v===1||v===3) col[1][y]++;
  }
  return rows.map(pair=>pair.map(hist=>{
    const n=hist.reduce((a,b)=>a+b,0);
    if (n<minimum) return null;
    return [.05,.95].map(p=>{
      let sum=0;
      return hist.findIndex(k=>(sum+=k)>p*n);
    });
  }));
}
function drawProfile(map,w,h,first,second) {
  const canvas=$("profile"), ctx=canvas.getContext("2d");
  const cols=envelope(map,w,h), step=canvas.width/cols.length;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const offsets=[];
  for (const [i,col] of cols.entries()) {
    for (const [side,range] of col.entries()) {
      if (!range) continue;
      ctx.fillStyle=side?"#c4632a":"#236853";
      ctx.fillRect(i*step+3+side*.42*step,canvas.height*range[0]/h,.37*step,Math.max(1,(range[1]-range[0])*canvas.height/h));
    }
    if (col[0]&&col[1]) offsets.push(Math.abs(col[0][0]-col[1][0]));
  }
  $("refKey").textContent=first; $("ueKey").textContent=second;
  $("extent").textContent="Each pair spans the middle 90% of visible plant pixels in a 60 px strip. Fewer than 100 pixels leave a blank. "+
    (offsets.length?"Mean upper edge difference "+(offsets.reduce((s,y)=>s+y,0)/offsets.length).toFixed(1)+" px across "+offsets.length+" paired strips.":"No paired strips.");
}
export function localEstimate(cases) {
  const rows=["bend","side","approach"].map(key=>cases.find(c=>c.camera===key)?.checks.low);
  if (rows.some(r=>!r || r.usable<128 || r.usable<.25*r.changed)) return null;
  return rows.reduce((sum,r)=>sum+r.usable*r.full_votes,0) / rows.reduce((sum,r)=>sum+r.usable**2,0);
}
export function studyDir(mode,run) {
  if (!["drive","video","models","photos","result","stills"].includes(mode)) throw Error("Unknown study");
  const name=run ?? (mode==="stills"?"minami-stills":mode==="video"||mode==="result" ? mode : "pilot");
  if (!/^[a-z][a-z0-9-]{0,36}$/.test(name)) throw Error("Invalid study name");
  return root + name + "/";
}

async function load(dir,entry,mask=false) {
  if (!/^[a-z0-9-]+\.(png|jpg)$/.test(entry.file)) throw Error("Unregistered file");
  const response=await fetch(dir+entry.file);
  if (!response.ok) throw Error("Missing " + entry.file);
  const bytes=await response.arrayBuffer();
  const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  if (Array.from(hash,x=>x.toString(16).padStart(2,"0")).join("")!==entry.sha) throw Error("File changed " + entry.file);
  const bitmap=await createImageBitmap(new Blob([bytes]), {colorSpaceConversion:"none"});
  const c=document.createElement("canvas");
  c.width=bitmap.width; c.height=bitmap.height;
  const ctx=c.getContext("2d");
  ctx.drawImage(bitmap,0,0);
  bitmap.close();
  if (!mask) return c;
  const pixels=ctx.getImageData(0,0,c.width,c.height).data;
  const values=new Uint8Array(c.width*c.height);
  for (let i=0;i<values.length;i++) values[i]=pixels[4*i];
  return {width:c.width,height:c.height,values};
}
function paint(base,values,colors,semantic=false) {
  const rgb=colors.map(hex=>hex.slice(1).match(/../g).map(n=>parseInt(n,16)));
  const c=document.createElement("canvas");
  c.width=base.width; c.height=base.height;
  const ctx=c.getContext("2d");
  ctx.drawImage(base,0,0);
  const image=ctx.getImageData(0,0,c.width,c.height), d=image.data;
  for (let i=0;i<values.length;i++) {
    const v=values[i], alpha=semantic ? .78 : [0.62,0.51,1,1,.76][v];
    for (let k=0;k<3;k++) d[i*4+k]=rgb[v][k]*alpha+d[i*4+k]*(1-alpha);
  }
  ctx.putImageData(image,0,0);
  return c;
}
function link(title,url,parent=$("links")) {
  const a=document.createElement("a");
  a.textContent=title; a.href=url; a.target="_blank"; a.rel="noopener";
  if (new URL(a.href).protocol==="https:" || a.origin===location.origin) parent.append(a);
}
function describe(eyebrow,headline,explain,figures,score,caveat) {
  for (const [id,text] of Object.entries({eyebrow,headline,explain,score,caveat})) $(id).textContent=text;
  $("numbers").replaceChildren(...figures.map(([n,label])=>{
    const el=document.createElement("span"), value=document.createElement("strong");
    value.textContent=n; el.append(value,label); return el;
  }));
  $("links").replaceChildren();
}
function player() {
  const box=$("player");
  const button=document.createElement("button");
  button.textContent="▶  Load road video at 36:40";
  const url="https://www.youtube.com/watch?v=CvvTgq8tEio&t=";
  button.onclick=()=>{
    const video=document.createElement("iframe");
    video.title="Hakone - Ashinoko Skyline Ride";
    video.src="https://www.youtube-nocookie.com/embed/CvvTgq8tEio?start=2200&mute=1&autoplay=1";
    video.allow="autoplay; fullscreen";
    box.replaceChildren(video);
  };
  box.replaceChildren(button); link("Watch directly on YouTube ↗",url+"2200s", box);
}
function legend(names,colors) {
  $("legend").replaceChildren(...names.map((name,i)=>{
    const s=document.createElement("span");
    s.textContent=name; s.style.setProperty("--swatch",colors[i]); return s;
  }));
}
function fail(error) {
  $("error").hidden=false;
  $("error").textContent=error.message;
  $("pair").hidden=true;
  document.querySelector(".analysis").hidden=true;
}

const rideViews={
  "36:40":["forward","Left leafy bank","The warning sign and painted 40 sit between continuous green banks. A narrow strip follows the dark drainage channel. The camera is upstream of the pilot."],
  "36:44":["forward","Straw mat","A sharply cut face gives way to a straw-colored mat beside the channel. The dense upper bank and the lower layer have very different textures."],
  "36:45":["forward","Straw mat","The inside of the bend opens onto flattened, uneven straw with a narrow green edge. The tall face remains visible at the far left."],
  "36:49":["side","Strip below rail","The camera turns toward the outside rail and distant fields. The studio looks the other way into the grass. Use this frame for reference only."],
  "36:54":["lane","Right shrubs","Both banks close in again at the reversal. The right side has a low continuous leafy edge. The left bank rises above a shorter strip."]
};
export function verifyVotes(c,values) {
  const nums=[0,0,0];
  for (const v of values) {
    if (v>2) throw Error("Wrong agreement map");
    nums[v]++;
  }
  const s=c.summary;
  if (nums[1]!==s.plants||nums[2]!==s.other||nums[0]!==s.uncertain+values.length-s.n||
      c.areas.some(r=>r.n!==r.plants+r.other+r.uncertain)) throw Error("Still counts changed");
}
async function main() {
  const params=new URLSearchParams(location.search), mode=params.get("study")||"result";
  const dir=studyDir(mode,params.get("run")??(mode==="video"?"audit":null));
  const study=await (await fetch(dir+"index.json",{cache:"no-store"})).json();
  const stills=mode==="stills";
  const drive=mode==="drive", video=mode==="video", trial=mode==="result", photos=mode==="photos", model=mode==="models";
  if (study.schema!==1 || study.frame!=="a4d5ebe7fbf8424ccc68" ||
      study.kind!==(stills?"stills":trial?"trial":video?"clip":undefined)) throw Error("Study or route mismatch");
  $(mode).setAttribute("aria-current","page");
  const cases=photos?study.photos:drive?study.cases.filter(c=>c.site==="Minami"&&!c.pose.offset_m):study.cases;
  const view=$("view"),variant=$("variant");
  const pilot=stills?await (await fetch(root+"pilot/index.json")).json():null;
  if (stills && (pilot.frame!==study.frame || study.cases.some(c=>c.registered!==false))) throw Error("Expected a separate road study");
  for (const c of cases) view.add(new Option(stills?c.time+" · "+c.title:photos?c.credit.title:c.site+" · "+c.camera+(trial?(c.held?" / check":" / fit"):""),c.id));
  const chosen=cases.find(c=>[c.id,c.camera].includes(location.hash.slice(1)))??
    (stills?cases.find(c=>c.time==="36:44"):null)??cases.find(c=>c.camera===(video?"side":"bend"))??cases[0];
  view.value=chosen.id;
  $("a").hidden=drive;
  $("player").hidden=!drive;
  if (drive) player();
  let ticket=0, images, values, labels, scale=1, x=.5, y=.5;
  function draw() {
    if (!images) return;
    for (const [id,img] of Object.entries(images)) {
      const canvas=$(id),w=img.width,h=img.height,dx=w/scale,dy=h/scale;
      if (canvas.width!==w||canvas.height!==h) {canvas.width=w;canvas.height=h;}
      const ctx=canvas.getContext("2d");
      ctx.imageSmoothingEnabled=false;
      ctx.drawImage(img,Math.max(0,Math.min(w-dx,x*w-dx/2)),Math.max(0,Math.min(h-dy,y*h-dy/2)),dx,dy,0,0,w,h);
    }
  }
  $("zoom").onclick=()=>{
    scale=scale===1?2:1;
    $("zoom").textContent=scale===1?"Inspect at 2×":"Show full frame";draw();
  };
  for (const id of ["a","b","heat"]) $(id).onpointermove=e=>{
    if (!images) return;
    const rect=e.target.getBoundingClientRect();
    x=Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width));
    y=Math.max(0,Math.min(1,(e.clientY-rect.top)/rect.height));
    if (scale>1) draw();
    if (stills && (id==="b"&&variant.value==="studio" || id==="heat"&&variant.value!=="studio")) { $("sample").textContent="Unreal reference · camera alignment unconfirmed";return; }
    const at=(p,n)=>Math.min(n-1,Math.floor(n*(Math.max(0,Math.min(1-1/scale,p-.5/scale))+p/scale)));
    const u=at(x,images.heat.width),v=at(y,images.heat.height);
    $("sample").textContent=[u,v].join(", ")+" px  ·  "+labels[values[v*images.heat.width+u]];
  };
  function choose() {
    const c=cases[view.selectedIndex], old=variant.value;
    const opts=stills?["studio","agreement","b0","b1"]:model||photos?["b0","b1"]:Object.keys(c.variants);
    variant.replaceChildren(...opts.map(k=>new Option(names[k],k)));
    variant.value=opts.find(k=>k===old)??opts.find(k=>k===(trial?"height":study.fit?"candidate":"cover"))??opts[0];
    history.replaceState(null,"","#"+c.id);
    refresh();
  }
  function refresh() {
    const idx=++ticket;
    $("pair").style.opacity=".45";
    images=null;
    render(cases[view.selectedIndex],variant.value,idx).catch(err=>{if (ticket===idx) fail(err);});
  }
  async function renderRide(c,key,idx) {
    const info=rideViews[c.time], camera=pilot.cases.find(v=>v.id==="minami-"+(c.panels?.nearest??info[0]));
    const treatment=camera.variants.cover??camera.variants.height;
    const isClass=key==="b0"||key==="b1", studio=key==="studio";
    const [base,ue,pred]=await Promise.all([load(dir,c.image),load(root+"pilot/",treatment.image),
      load(dir,isClass?c.models[key]:c.agreement,true)]);
    if (idx!==ticket) return;
    if (pred.width!==base.width||pred.height!==base.height) throw Error("Still size changed");
    values=pred.values;
    labels=isClass?study.labels:["Uncertain or excluded","Vegetation","Other surface"];
    const colors=isClass?study.colors:["#88848a","#93db66","#486384"];
    if (!isClass) verifyVotes(c,values);
    const layers=paint(base,values,colors,true);
    const displayStudio="UE · "+count(camera.pose.timed_m)+" m · "+camera.camera;
    const cameraNote=c.panels?"The closest of seven unwarped driver views misses the four visible red bands by "+c.panels.rms_px+" px RMS. ":"Unmatched cameras. ";
    $("station").textContent="MINAMI   /   UNMATCHED CAMERAS";
    $("first").textContent="Road · "+c.time;
    $("second").textContent=studio?displayStudio:names[key];
    $("mapTitle").textContent=studio?"Where the models agree":displayStudio;
    $("structure").hidden=true;
    $("pair").style.opacity="1";
    legend(labels,colors);
    $("sample").textContent="Select a sample to locate it on the road and mask.";
    const patches=$("patches");
    patches.hidden=false;
    const credit=study.credit;
    const select=region=>{
      const s=region??c.summary;
      const marked=copy=>{
        if (!region) return copy;
        const dest=document.createElement("canvas");
        dest.width=base.width;dest.height=base.height;
        const ctx=dest.getContext("2d"); ctx.drawImage(copy,0,0);
        ctx.beginPath();
        region.points.forEach(([u,v],i)=>i?ctx.lineTo(u*3,v*3):ctx.moveTo(u*3,v*3));
        ctx.closePath();ctx.lineJoin="round";ctx.lineWidth=10;ctx.strokeStyle="#0f221ec9";ctx.stroke();
        ctx.lineWidth=5;ctx.strokeStyle="#ffe088";ctx.stroke();
        return dest;
      };
      images={a:marked(base),b:studio?ue:marked(layers),heat:studio?marked(layers):ue};
      draw();
      describe("Field notes   /   "+c.time,region?.label??c.title,info[2],
        [[percent(s.plants/s.n),"both see plants"],[percent(s.other/s.n),"both see other surfaces"],[percent(s.uncertain/s.n),"uncertain"]],
        "Most frequent label in this "+(region?"sample":"frame")+" · "+s.classes.map((hist,i)=>"B"+i+"   "+study.labels[hist.indexOf(Math.max(...hist))]).join("   /   "),
        "Counts use only the road still. "+cameraNote+"The grass studio shows "+(camera.variants.cover?"full low cover. ":"mature grass only. ")+credit.title+" · "+credit.creator+" · "+credit.license+". Outlines and model overlays by Touge.");
      patches.replaceChildren(...[null,...c.areas].map(r=>{
        const button=document.createElement("button");
        button.textContent=r?.label??"Whole frame";button.setAttribute("aria-pressed",String(region===r));
        button.onclick=()=>select(r);return button;
      }));
      link("Watch at "+c.time,credit.source+"&t="+c.seconds+"s");
      link(credit.license,credit.terms);
      link("Inspect studio","susuki.html"+(camera.variants.cover?"?cover=minami":"")+"#"+camera.camera);
    };
    select(c.areas.find(a=>a.label===info[1])??null);
  }
  async function render(c,key,idx) {
    if (stills) return renderRide(c,key,idx);
    const a=c.image??c.variants.original.image, v=c.variants?.[key];
    const left=drive?c.variants.original.mask:photos?c.models[key==="b0"?"b1":"b0"]:model?c.variants.original.mask:c.mask;
    const [base,right,m1,m2,valid]=await Promise.all([
      load(dir,a),v&&load(dir,v.image),load(dir,left,true),load(dir,v?v.mask:c.models[key],true),
      c.valid&&load(dir,c.valid,true)
    ]);
    if (ticket!==idx) return;
    for (const src of [right,m1,m2,valid]) if (src&&(src.width!==base.width||src.height!==base.height)) throw Error("Wrong dimensions");
    const plants=v=>Number(v>0&&v<4);
    const diff=compare(photos?m1.values.map(plants):m1.values,model||photos?m2.values.map(plants):m2.values,valid?.values);
    if (!photos) checkTotals(diff.counts,v?v.score:c.models[key].score);
    const overlay=right??paint(base,m2.values,study.colors,true);
    labels=photos?study.labels:drive?["Neither","Retained","Removed","Added","Excluded"]:overlayLabels;
    values=photos?m1.values:diff.values;
    images={a:base,b:overlay,heat:paint(base,values,photos?study.colors:palette,photos)};
    legend(labels,photos?study.colors:palette);
    $("structure").hidden=photos;
    if (!photos) drawProfile(values,base.width,base.height,drive?"Original":model?"Unreal":video?"Agreed pixels":"Target",names[key]);
    draw();
    $("first").textContent=trial?"Known Unreal target":drive?"Road film · manual review":video?(study.fixture?"Synthetic clip · aligned":"Reference · aligned"):photos?"Licensed photograph":"Unreal · original";
    $("second").textContent=(v?"UE · ":"")+names[key];
    $("station").textContent=photos?"RESIZED PHOTO · MODEL STUDY":count(c.pose.timed_m)+" m timed  ·  "+(c.pose.offset_m?"Off road":"Driver")+"  ·  "+c.pose.height.toFixed(2)+" m eye";
    $("mapTitle").textContent=drive?"Change from original grass":photos?names[key==="b0"?"b1":"b0"]:"Coverage differences";
    $("sample").textContent="Move over any image to inspect the same pixel.";
    $("pair").style.opacity="1";
    if (trial) {
      const {height,candidate,cover}=study.errors;
      describe("Synthetic target   /   3 fitting views + 5 checks","Can we recover a known density?",
        "We varied only the low cover under mature grass. The fit selected "+count(study.candidate)+" of "+count(study.total)+" approved patches. Unreal drew the result again. The target used "+count(study.target)+".",
        [[count(height),"errors · no low cover"],[count(candidate),"errors · fitted"],[count(cover),"errors · full"]],
        "This "+(c.held?"check":"fit")+" view has "+count(diff.counts[2])+" missing and "+count(diff.counts[3])+" extra pixels.",
        "Totals count differing pixels across the five unseen views. This checks the feedback loop against a known render. It cannot establish the right roadside density.");
      link("Check the video estimate","?study=video");link("Review grass heights","susuki.html#"+c.camera);
    } else if (drive) {
      describe("Manual reference   /   CC BY","Look at the cut line",
        "Follow the yellow 40 and red strips. Look for the short green lip below a squared bank at 36:43, then the wider straw mat at 36:46. The selected camera is in the same reach. Its precise position has yet to be matched.",
        [[count(diff.counts[1]),"retained"],[count(diff.counts[2]),"removed"],[count(diff.counts[3]),"added"]],
        "Only the two Unreal passes contribute to these counts.",
        "Hakone - Ashinoko Skyline Ride · Japan Riding, Food and Sightseeing. The external player loads on request. No clip pixels are analyzed here.");
      for (const [sec,title] of [[2200,"36:40 · paint"],[2203,"36:43 · bank"],[2206,"36:46 · bend"],[2214,"36:54 · reversal"]]) link(title,"https://www.youtube.com/watch?v=CvvTgq8tEio&t="+sec+"s");
    } else if (video) {
      const q=c.checks;
      describe((study.fixture?"Synthetic clip":"Local reference")+"   /   "+c.seconds.toFixed(3)+" s",
        "Which pixels can we compare?",
        "The two models must agree on vegetation presence. Grey excludes disagreement, uncertain predictions and areas outside the comparison. Red and blue show where the selected Unreal grass differs from the agreed pixels.",
        [[q.fit+" + "+q.held,"fit + check points"],[q.warp_px+" px","worst check after warp"],[count(v.score.valid),"compared pixels"]],
        count(diff.counts[2])+" missing · "+count(diff.counts[3])+" extra · "+percent(v.score.iou)+" overlap on scored pixels.",
        study.fixture?"The test uses projected landmarks. "+percent(q.overlap_share)+" of the region qualified. Against the known target, vegetation overlap on those pixels was "+percent(q.agreement_truth.iou)+". The density trial used the clean masks.":study.credit.title+" · "+study.credit.creator+" · "+study.credit.license+". Review trees and occlusions manually before use.");
      if (q.low) {
        const m=q.low,fit=localEstimate(cases);
        const note=document.createElement("p");
        note.className="review";
        const title=document.createElement("b");
        title.textContent=(m.flags.length?"Hold · "+m.flags.join(" · "):"Check the low layer")+" ";
        note.append(title,count(m.usable)+" of "+count(m.changed)+" pixels affected by density could be scored. ");
        if (m.errors!=null) note.append(count(m.errors)+" of those disagree with the known target ("+percent(m.errors/m.usable)+"). ");
        if (fit!=null) note.append("The three fitting views suggest "+percent(fit)+" density. "+(study.fixture?"The synthetic field used 61%. ":"")+"Review only.");
        $("links").append(note);
      }
      if (study.fixture) {
        link("Clean mask trial","?study=result");
        if (cases.length>1) link("Single-frame video test","?study=video&run=video");
        else link("Four-view check","?study=video");
      } else link("Source",study.credit.source);
    } else {
      const m=c.models[key], n=m.pixels.reduce((a,b)=>a+b,0);
      describe(photos?"Photograph   /   broad labels":"Unreal control   /   broad labels",photos?c.credit.title:"Where the model gets it wrong",
        photos?"Compare the two model predictions on the same resized road photograph. These are unverified labels.":"The upper mask groups predictions by class. Below, the map compares all predicted plants with pixels that changed when grass was hidden. A tree label can still count as a vegetation match.",
        [[percent(m.pixels[1]/n),"grass"],[percent((m.pixels[2]+m.pixels[3])/n),"other plants + trees"],[percent(m.pixels[0]/n),"unknown"]],
        photos?"Photograph by "+c.credit.creator+" · "+c.credit.license:percent(m.score.iou)+" vegetation overlap · "+count(errors(m.score))+" differing pixels.",
        photos?"Two similar models can agree and still be wrong. These photographs have no registered Unreal camera.":"Unknown pixels count as no detected plants in this test. The hidden pass is a proxy for visible grass, with no species information.");
      if (photos) {link("Original",c.credit.source);link(c.credit.license,c.credit.terms);}
      else {
        const row=document.createElement("div"); row.id="classKey"; $("links").append(row);
        for (const [i,label] of study.labels.entries()) {
          const el=document.createElement("span");el.textContent=label;el.style.setProperty("--swatch",study.colors[i]);row.append(el);
        }
      }
    }
  }
  $("back").onclick=()=>{view.selectedIndex=(view.selectedIndex+cases.length-1)%cases.length;choose();};
  $("next").onclick=()=>{view.selectedIndex=(view.selectedIndex+1)%cases.length;choose();};
  for (const id of ["back","next","view"]) $(id).disabled=cases.length===1;
  view.onchange=choose; variant.onchange=refresh; choose();
}
if (typeof document!=="undefined") main().catch(fail);
