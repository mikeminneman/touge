import {matching} from "./art-stream.mjs";
import {clamp} from "./stage-model.mjs";
import {advance,budget,conversion,focusMode,link,restore,sectionIndex,validateIndex} from "./art-pass-model.mjs";
import {renderer} from "./art-pass-render.mjs";

const $=id=>document.getElementById(id);
const local="generated/projects/skyline/art-pass/";
const number=n=>n.toLocaleString("en-US");
const set=(id,value)=>{$(id).textContent=value;};
const status=(title,detail)=>{set("step",title);set("detail",detail);};
const error=e=>{console.error(e);$("wait").hidden=false;status("Route unavailable",e.message);};
const modeTitle=()=>$("mode").selectedOptions[0].text;
const fovValues=[81,48,32];
const axisEnd=d=>d.windows.at(-1).to;

function stripe(d){
  const canvas=$("strip"),ctx=canvas.getContext("2d");
  const x=v=>Math.round(v/axisEnd(d)*canvas.width);
  ctx.clearRect(0,0,canvas.width,canvas.height);
  for(const row of d.windows){
    for(const [i,side] of ["left","right"].entries()){
      const v=row[side],y=i*28;
      ctx.fillStyle="#e6e8db";
      ctx.fillRect(x(row.from),y,x(row.to)-x(row.from),24);
      ctx.fillStyle="rgba(20,99,72,"+(.08+.92*v.upper/v.samples)+")";
      ctx.fillRect(x(row.from),y,Math.max(1,x(row.to)-x(row.from)-1),24);
      if(v.corners){
        const h=Math.min(17,Math.ceil(v.corners/5));
        ctx.fillStyle="#b65932";
        ctx.fillRect(x(row.from),y+24-h,x(row.to)-x(row.from)-1,h);
      }
    }
  }
  for(const [a,b] of d.hold){
    ctx.fillStyle="#a5aaa3";
    for(const y of [0,28])ctx.fillRect(x(a),y,x(b)-x(a),24);
  }
}

function bindDrag(el,makeMove){
  el.addEventListener("pointerdown",e=>{
    if(e.button!==0)return;
    e.preventDefault();el.setPointerCapture(e.pointerId);
    const move=makeMove(e);
    move(e);
    const clear=()=>{
      el.removeEventListener("pointermove",move);
      el.removeEventListener("lostpointercapture",clear);
    };
    el.addEventListener("pointermove",move);
    el.addEventListener("lostpointercapture",clear);
  });
}

async function timings(model,app){
  const r=await fetch("generated/projects/skyline/art-cost/index.json",{cache:"no-store"});
  if(!r.ok)throw Error("No timing record for this local view.");
  const t=await r.json();
  if(t.version!==1||t.id!==model.id||t.chart!==app.chart.id||t.bank!==app.bank.id)
    throw Error("The timing record uses different art. Open the standard balanced layout for the measurements.");
  const host=t.browser.gpu.match(/NVIDIA (GeForce [^(]+)/)?.[1]||t.browser.gpu;
  const mib=bytes=>(bytes/1048576).toFixed(2)+" MiB";
  const ms=n=>n.toFixed(2)+" ms";
  set("benchmark",host.trim()+" · Chrome WebGL 2 · 1280 × 720 · 4× MSAA. Three warmed drives, ten short sequences, 960 frames per finish. The p95 column shows the time within which 95% of GPU samples finished.");
  const rows=[];
  for(const key of ["before","roadside","route","lean","balanced","detail"]){
    const m=t.timings[key];
    if(m?.frames!==960||!Number.isFinite(t.payload[key]))throw Error("Incomplete comparison.");
    const tr=document.createElement("tr");
    const title=key==="before"?"Base":document.querySelector('#mode option[value="'+key+'"]').text;
    for(const x of [title,ms(m.gpu.median),ms(m.gpu.p95),ms(m.gpu.max),mib(t.payload[key])]){
      const td=document.createElement("td");td.textContent=x;tr.append(td);
    }
    rows.push(tr);
  }
  $("results").replaceChildren(...rows);
  $("numbers").hidden=false;
  const show=key=>mib(t.loads[key].bytes)+" in "+(t.loads[key].navigation_ms.median/1000).toFixed(2)+" s";
  set("delivery","Median local load across three fresh browser contexts. Raw "+show("raw")+". Compressed "+show("deflate")+". The viewer keeps both sides in memory.");
  set("caveat","Material totals count the masks and BC1 files before game packaging. The atlas comparisons also load a "+mib(app.chart.partition_bytes)+" face and UV table and use an extra draw. Timing includes identical tree and shadow draws in both panes. The dashboard always loads the same camera and artwork. ACR costs require a separate drive.");
}

async function start(){
  const r=await fetch(local+"index.json",{cache:"no-store"});
  if(!r.ok)throw Error("The local review has not been generated.");
  const manifest=await matching(await r.arrayBuffer(),"73eaa5f72107af37b117eaa989319637ce53e2bc5e4587eebd45debd16406c6d","art-pass/index.json");
  const model=validateIndex(JSON.parse(new TextDecoder().decode(manifest))), canvas=$("scene");
  // The signed inputs remain untouched. These are display bookmarks only.
  model.views=model.views.map((v,i)=>i===0?{...v,guide:11510,yaw:-39,pitch:-10}:
    i===6?{...v,note:"Look across the near lip at the slope beside the lake. The canopy detail follows surveyed cover. The straight foreground lip remains."}:v);
  model.views.push(
    {label:"Bamboo bank",guide:11975,yaw:27,pitch:-6,note:"The low finish suggests overlapping leaves. The airborne survey also supports taller cover here, which this treatment cannot supply."},
    {label:"Facing the slope",guide:11975,yaw:68,pitch:-12,note:"Look between the grass and the upper slope. A small area of leaf texture sits below the hill atlas."},
    {label:"Reverse ridge",guide:9473,yaw:178,pitch:0,note:"Check where shaded roadside ground meets the distant hills. The distance blend can hide a break in colour."},
    {label:"Shakushi reverse",guide:8570,yaw:150,pitch:-6,note:"A gap in mid-height shrubs remains under review. The two views keep the same canopy."},
    {label:"Right bank",guide:4475,yaw:27,pitch:-6,note:"Compare the edge of the rock with the soil under the trees."},
    {label:"Bank foot",guide:5948,yaw:-16,pitch:-6,note:"Choose Bank foot to compare the grass strip. Only the preview lighting and colour change. The original steep triangles and their silhouette remain."},
    {label:"Beyond the finish",guide:14000,yaw:0,pitch:-6,note:"Sparse survey support near the end. The proposed hill patch here was dropped."});
  const state=restore(location.search,model);
  const last=axisEnd(model);
  const choices=$("view");
  for(const [i,v] of model.views.entries())choices.add(new Option(v.label,String(i)));
  choices.add(new Option("Free camera","free",false,false));choices.lastChild.disabled=true;
  $("mode").value=state.mode;
  $("distance").max=$("jump").max=last;
  $("plants").checked=state.plants;
  $("pace").value=state.pace;
  stripe(model);
  const begin=performance.now();
  const app=await renderer(canvas,model,status);
  const {path,gl}=app;
  $("timing").ontoggle=()=>{if($("timing").open)timings(model,app).catch(e=>set("benchmark",e.message));};
  let driving=false,frame=0,t0=0,readout,lastRow=-1,lastView=-2;
  let timer;
  const sync=()=>{
    clearTimeout(timer);
    if(driving)return;
    timer=setTimeout(()=>history.replaceState(null,"",link(state)),180);
  };
  $("data").ontoggle=()=>{if($("data").open)request();};
  function info(){
    const i=sectionIndex(model.windows,state.guide),row=model.windows[i];
    const timed=conversion(path,state.guide);
    $("distance").value=state.guide;
    if(document.activeElement!==$("jump"))$("jump").value=state.guide.toFixed(1);
    set("timed",timed<0?"Run-in":timed>model.summary.timed_m?"Run-out":"Timed "+(timed/1000).toFixed(3)+" km");
    $("profiles").href="art-routes.html?project=skyline&m="+state.guide.toFixed(3);
    set("metres",number(Math.round(state.guide))+" m");
    set("angles",Math.round(state.yaw)+"° yaw · "+Math.round(state.pitch)+"° pitch");
    if(lastRow!==i){
      lastRow=i;
      set("interval",number(Math.round(row.from))+"–"+number(Math.round(row.to))+" m");
      $("census").replaceChildren();
      for(const key of ["left","right"]){
        const t=row[key],tr=document.createElement("tr");
        for(const x of [key==="left"?"Left":"Right",t.samples,t.unknown,t.upper,t.steep,t.corners,t.blended]){
          const td=document.createElement("td");td.textContent=x;tr.append(td);
        }
        $("census").append(tr);
      }
      set("warnings",row.flagged+" of "+row.fitted+" fitted rows retain review flags. "+row.interpolated+" have interpolated height. Neither count measures plant density.");
    }
    const selected=model.views.findIndex(v=>Math.abs(v.guide-state.guide)<.25&&Math.abs(v.yaw-state.yaw)<.5&&Math.abs(v.pitch-state.pitch)<.5);
    if(selected!==lastView){
      lastView=selected;
      choices.value=selected<0?"free":String(selected);
    }
    const aim=focusMode(state.mode);
    $("suggest").hidden=driving||selected===aim;
    if(!$("suggest").hidden){
      const label="Show "+model.views[aim].label.toLowerCase()+" ↗";
      if($("suggest").textContent!==label)set("suggest",label);
    }
    const nearest=model.views[selected]??model.views.find(v=>Math.abs(state.guide-v.guide)<23);
    const held=model.hold.some(([a,b])=>state.guide>=a&&state.guide<=b);
    const outside=(state.mode.startsWith("toe")&&![[5935,5985],[1187,1259],[6640,6693]].some(([a,b])=>state.guide>=a-25&&state.guide<=b+25))||
       (state.mode==="bamboo"&&(state.guide<11900||state.guide>12048))||
       (state.mode==="mat"&&(state.guide<11428||state.guide>11602));
    const note=outside?"This finish is local. Jump to the study area to see it up close.":nearest?.note??(held?"Inside a protected area. Check that the approach and its pavement stay readable.":"Drag the scene to look around. Move the white handle to compare the same ground in both finishes.");
    if($("note").textContent!==note)set("note",note);
    if($("data").open||!$("cost").textContent){
      const {tiles,near,crowns,extra,leaves,total,materials}=budget(state,model,app.chart,app.bank);
      set("cost",number(readout.triangles)+" submitted triangles · "+readout.calls+" WebGL calls · "+number(readout.ranges)+" draw ranges · "+number(readout.brush)+" visible brush proxies. "+
        "Material files add "+(total/1048576).toFixed(2)+" MiB · "+number(tiles+leaves)+" ground BC1 bytes, "+number(near+extra)+" mask and tag bytes, "+number(crowns)+" hill BC1 bytes.  "+(materials?"One extra atlas draw, "+number(app.chart.partition_bytes)+" extra face and UV bytes, no new triangles. ":"")+(app.cost.bc1?"The landscape uses the BC1 mip chains.":"The landscape uses PNG previews with browser mipmaps.")+" The browser shares all buffers between views. The distance blend reuses the existing hill map. No game frame time is implied.");
    }
  }
  function labels(){
    const value=state.split;
    $("frame").style.setProperty("--split",value+"%");
    $("handle").setAttribute("aria-valuenow",value);
    $("divider").hidden=value===100||value===0;
    $("before").hidden=value<16;
    $("after").hidden=value>83;
    set("after",modeTitle());
    $("mapkey").hidden=state.mode!=="weights"||value===100;
    for(const b of document.querySelectorAll("[data-split]")){
      const k=Number(b.dataset.split);
      b.setAttribute("aria-pressed",k===50?value!==0&&value!==100:k===value);
    }
    set("lens",state.fov+"°");
    set("play",driving?"Ⅱ Pause":"▶ Drive");
    $("play").setAttribute("aria-pressed",driving);
  }
  function render(now){
    frame=0;
    if(driving){
      const t=t0?(now-t0)/1000:0;
      state.guide=advance(path,state,Math.min(t,.125));
      t0=now;
      if(state.guide>=path.at(-1)[0]-.001)stop();
    }
    readout=app.draw(state);
    info();
    if(driving)request();
  }
  function request(){if(!frame)frame=requestAnimationFrame(render);}
  function update(){labels();request();sync();}
  function stop(){driving=false;t0=0;labels();sync();}
  function drive(){
    if(driving)return stop();
    if(state.guide>=last-.02)state.guide=0;
    driving=true;update();
  }
  function preset(id){
    stop();
    const {guide,yaw,pitch}=model.views[id];
    Object.assign(state,{guide,yaw,pitch,fov:81});update();
  }
  function seek(s){stop();state.guide=clamp(s,0,last);update();}
  function step(dir){
    const i=sectionIndex(model.windows,state.guide);
    seek(model.windows[clamp(i+dir,0,model.windows.length-1)].from);
  }
  function split(value){state.split=clamp(Math.round(value),0,100);update();}
  function resize(){
    const r=canvas.getBoundingClientRect();
    const scale=Math.min(devicePixelRatio||1,1920/r.width,1080/r.height);
    canvas.width=Math.max(2,Math.round(r.width*scale));
    canvas.height=Math.max(2,Math.round(r.height*scale));
    request();
  }
  $("play").onclick=drive;
  $("back").onclick=()=>step(-1);
  $("next").onclick=()=>step(1);
  $("lens").onclick=()=>{state.fov=fovValues[(fovValues.indexOf(state.fov)+1)%fovValues.length];update();};
  $("lens").title="Cycle 81°, 48° and 32° lenses";
  $("suggest").onclick=()=>{
    if(state.split===100)state.split=50;
    preset(focusMode(state.mode));
  };
  $("view").onchange=()=>preset(Number(choices.value));
  $("reset").onclick=()=>{
    stop();const v=model.views.find(v=>Math.abs(state.guide-v.guide)<1);
    Object.assign(state,{pitch:v?.pitch??-5,yaw:v?.yaw??0,fov:81,split:50});update();
  };
  $("plants").onchange=e=>{state.plants=e.target.checked;update();};
  $("pace").onchange=e=>{state.pace=Number(e.target.value);update();};
  $("mode").onchange=e=>{state.mode=e.target.value;if(state.split===100)state.split=0;update();};
  $("distance").oninput=e=>seek(Number(e.target.value));
  $("jump").onkeydown=e=>{if(e.key==="Enter")$("jump").blur();};
  $("jump").onchange=e=>seek(Number(e.target.value)||0);
  $("data").ontoggle=()=>request();
  $("copy").onclick=async()=>{
    stop();
    try{await navigator.clipboard.writeText(location.origin+location.pathname+link(state));set("copy","Copied");}
    catch{set("copy","See address bar");}
    setTimeout(()=>set("copy","Copy view"),2000);
  };
  $("full").onclick=async()=>{
    if(document.fullscreenElement)await document.exitFullscreen();
    else if($("frame").requestFullscreen)await $("frame").requestFullscreen().catch(()=>window.open(link(state),"_blank"));
    else window.open(link(state),"_blank");
  };
  for(const b of document.querySelectorAll("[data-split]"))b.onclick=()=>split(Number(b.dataset.split));
  bindDrag($("divider"),()=>{
    const r=canvas.getBoundingClientRect();
    return e=>split(100*(e.clientX-r.left)/r.width);
  });
  $("handle").onkeydown=e=>{
    if(["ArrowLeft","ArrowRight"].includes(e.key)){
      split(state.split+(e.key==="ArrowLeft"?-2:2));
      e.preventDefault();
    }
  };
  bindDrag(canvas,e=>{
    canvas.focus({preventScroll:true});
    const {clientX:x,clientY:y}=e,{yaw,pitch}=state;
    const k=state.fov/canvas.clientWidth;
    return f=>{
      state.yaw=clamp(yaw+(x-f.clientX)*k,-180,180);
      state.pitch=clamp(pitch+(f.clientY-y)*k,-48,38);
      update();
    };
  });
  addEventListener("keydown",e=>{
    if(/INPUT|SELECT|BUTTON|SUMMARY/.test(e.target.tagName)||e.defaultPrevented||e.metaKey||e.altKey||e.ctrlKey)return;
    if(e.key===" ")drive();
    else if(e.key==="ArrowRight")seek(state.guide+(e.shiftKey?20:2));
    else if(e.key==="ArrowLeft")seek(state.guide-(e.shiftKey?20:2));
    else if(["1","2","3"].includes(e.key))split([100,50,0][Number(e.key)-1]);
    else return;
    e.preventDefault();
  });
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
  canvas.addEventListener("webglcontextlost",()=>{stop();error(Error("Graphics context lost. Reload to retry."));});
  new ResizeObserver(resize).observe(canvas);
  set("credit",model.credit+" "+app.bank.credit+" · "+app.bank.legend+" ("+app.bank.source_year+"). Contains modified Copernicus Sentinel data 2023. Terrain via Mapzen. Seasonal reference from "+model.mowing[0].reference.split(" · https:")[0]+". Location approximate.");
  labels();resize();render(performance.now());
  if(gl.getError()!==gl.NO_ERROR)throw Error("Canvas draw failed");
  $("wait").hidden=true;$("overlay").hidden=false;
  set("build","Review "+model.id+" · Forward guide "+axisEnd(model).toFixed(1)+" m · timed "+model.summary.timed_m.toFixed(1)+" m · WebGL resources fetched "+(app.cost.loaded/1048576).toFixed(1)+" MiB · load "+((performance.now()-begin)/1000).toFixed(1)+" s in this browser.");
  return {app,index:model,state,loaded:performance.now()-begin};
}
export const ready=typeof document!=="undefined"?start().catch(error):null;
