import {root,check,length,verify,stations,viewURL,snapshotURL,stationRow,showHabitat,viewpoint} from "./growth-model.mjs";
import {labControls} from "./sky-controls.mjs";
import {activeScene,initialView,recallView,scenes} from "./sky-scenes.mjs";
import {clamp} from "./stage-model.mjs";
import {engine} from "./growth-render.mjs";
import {ledger,decisions,categories} from "./growth-decisions.mjs";

const $=id=>document.getElementById(id);
const number=n=>n.toLocaleString("en-US");
const mib=n=>(n/1048576).toFixed(1)+" MiB";
const modeLabels={before:"4.201",bare:"Ground only",after:"Candidate",split:"4.201"};
const angle=n=>(n>0?"+":"")+Math.round(n)+"°";
const count=rows=>rows.reduce((n,x)=>n+x,0);
const quantile=(arr,q)=>arr.length?[...arr].sort((a,b)=>a-b)[Math.ceil(q*arr.length)-1]:null;
const args=new URLSearchParams(location.search);
let ended=false;
function fail(error){
  ended=true;
  $("wait").textContent=error.message||String(error);
  $("wait").hidden=false;
  $("run").disabled=true;
  console.error(error);
}
function graph(meta){
 const canvas=$("density"),w=canvas.width=272*6,h=canvas.height=78;
 const ctx=canvas.getContext("2d");
 const old=meta.parent.density,extra=meta.proposal?.density;
 const max=Math.log1p(Math.max(...old.flatMap((pair,i)=>pair.map((row,j)=>count(row)+count(extra?.[i][j]??[])))));
 const height=n=>Math.round(Math.log1p(n)/max*(h/2-1));
 old.forEach((pair,i)=>pair.forEach((row,j)=>{
   const a=height(count(row)),b=height(count(row)+count(extra?.[i][j]??[]));
   ctx.fillStyle="#dc6741";
   ctx.fillRect(i*6,h/2+(j?1:-1),5,b*(j?1:-1));
   ctx.fillStyle="#43816a";
   ctx.fillRect(i*6,h/2+(j?1:-1),5,a*(j?1:-1));
 }));
 ctx.fillStyle="#94a59c";ctx.fillRect(0,h/2-1,w,2);
}
function evidence(meta,report,state){
 const window=stationRow(meta,report.guide);
 const i=Math.min(271,Math.floor(state.m/50));
 const lo=i*50,hi=Math.min(length,lo+50);
 $("location").textContent=number(lo)+"–"+number(Math.round(hi))+" m";
 const lines=["Left","Right"].map((name,j)=>{
    const a=meta.parent.density[i][j],b=meta.proposal?.density[i][j]??[0,0,0];
    const samples=window[name.toLowerCase()];
    return name+" · "+number(count(a))+" roots"+(meta.proposal?" + "+number(count(b)):"")+
      "  ·  "+(100*samples.unknown/samples.samples).toFixed(1)+"% unknown";
 });
 $("evidence").textContent=lines.join("  /  ");
 $("why").textContent="Unknown reports the terrain survey at guide "+Math.round(window.from)+"–"+Math.round(window.to)+
   " m. "+window.flagged+" flagged road samples remain. This evidence is separate from the root count.";
}
import {weatherCode,weatherLabel} from "./sky-weather.mjs";
import {cycleFrame} from "./sky-cycle.mjs";
import {frontFrame} from "./sky-front.mjs";
async function start(){
 const response=await fetch(root+"index.json",{cache:"no-store"});
 check(response.ok,"Build the local vegetation comparison first.");
 const meta=verify(await response.json());
 const state=initialView(location.search,!!meta.proposal,!!meta.habitat);
 const canvas=$("view");
 let requested=0,app,playing=false,bench=null,last=0,report,update=0,info=-1,settled=false;
 let resolve;
 const stable=new Promise(ok=>{resolve=ok;});
 function invalidate(){if(!ended&&app&&!requested)requested=requestAnimationFrame(frame);}
 app=await engine(canvas,meta,invalidate,fail,t=>$("wait").textContent=t);
 const optionalLoads={};
 const dependencies={gain:"landmark",glass:"landmark",footing:"landmark",soilface:"fields",mikuniChip:"mikuni",cloudLight:"clouds",cloudDome:"clouds",cast:"clouds",litterFine:"litter",reliefFine:"relief",reliefJoin:"relief",bank:"fields",cutface:"fields",grain:"fields",small:"fields",shelf:"woods",flank:"woods",round:"woods"};
 if(state.aggregate)state.asphalt=true;
 if(state.round)state.flank=true;
 if(state.small)state.grain=true;
 if(state.tips)state.foliage=true;
 if(state.grain)state.cutface=true;
 if(!state.ridge)state.shelf=false;
 for(const [effect,source] of Object.entries(dependencies))if(state[effect])state[source]=true;
 for(const key of ["hollow","wire","shoulder","shoulder2","autumn","autumnZones","autumnVista","landmark","woods","fields","paving","threshold","mikuni","runoff","stand","second","botany","verge","clouds","horizon","horizon2","horizon3","horizon4","horizonCache","ink","course","rim","branchcut","sectors","hakone","plinth","toe","litter","relief","reliefEdge","stone","rubble","ledge","terrace","crest","returnTrees"]){
   const control=$(key),label=$(key+"-detail"),caption=label.textContent;
   const allowed=key==="woods"||(key==="botany"?!!meta.hedges:!!meta.ticket);
   async function toggle(enabled){
     control.disabled=true;
     try{
       if(key==="branchcut"&&enabled&&!state.sprays){
         await changeHedge("sprays");
         check(state.sprays,"Load the varied shrubs first.");
       }
       if(key==="threshold"&&enabled&&!state.paving){
         await optionalLoads.paving();
         check(state.paving,"Load the plaza paving first.");
       }
       if(key==="litter"&&enabled&&!state.fields){
         await optionalLoads.fields();
         check(state.fields,"Load the field surface first.");
       }
       if(key==="hakone"&&enabled&&!state.sectors){
         await optionalLoads.sectors();
         check(state.sectors,"Load the Section planting study first.");
       }
       if(key==="autumnVista"&&enabled&&!state.autumnZones){
         await optionalLoads.autumnZones();
         check(state.autumnZones,"Load autumn woodland first.");
         state.autumn=$("autumn").checked=false;
         $("autumn-detail").hidden=true;
       }
       if(key==="reliefEdge"&&enabled&&!state.relief){
         await optionalLoads.relief();
         check(state.relief,"Load the hill shading first.");
       }
       const ridge=enabled?await app.loadStudy(key,state):"off";
       state[key]=enabled;
       if(key==="course"&&enabled)state.asphalt=true;
       if(key==="reliefEdge"&&enabled)state.reliefJoin=state.reliefFine=true;
       label.textContent=caption;
       if(key==="woods"&&enabled&&ridge!=="off"){
         if(ridge==="on")label.textContent+=" On the candidate side, the nearer Minami ridge also uses mapped vegetation.";
         else label.textContent+=" The near ridge layer is "+(ridge==="invalid"?"invalid":"unavailable")+". Showing the original hillside.";
       }
       label.hidden=!enabled;
     }catch(err){
       state[key]=false;
       label.textContent=err.message;label.hidden=false;
     }finally{
       control.disabled=!allowed;
       control.checked=state[key];
     }
   }
   optionalLoads[key]=()=>allowed&&toggle(true);
   await toggle(state[key]&&allowed);
   control.onchange=async()=>{
     if(bench){control.checked=state[key];return;}
     await toggle(control.checked);
     if(key==="relief"&&!state.relief){
       state.reliefEdge=$("reliefEdge").checked=false;
       $("reliefEdge-detail").hidden=true;
     }
     if(key==="paving"&&!state.paving){
       state.threshold=$("threshold").checked=false;
       $("threshold-detail").hidden=true;
     }
     if(key==="fields"&&!state.fields){
       state.litterFine=state.litter=$("litter").checked=false;
       $("litter-detail").hidden=true;
     }
     const exclusive=[["shoulder","shoulder2"],["autumn","autumnZones"],["plinth","toe"],["stone","rubble","ledge","terrace"]].find(group=>group.includes(key));
     if(state[key]&&exclusive)for(const other of exclusive){
       if(other===key)continue;
       state[other]=$(other).checked=false;
       $(other+"-detail").hidden=true;
     }
     if(!state.autumnZones){
       state.autumnVista=$("autumnVista").checked=false;
       $("autumnVista-detail").hidden=true;
     }
     if(key==="sectors"&&!state.sectors){
       state.hakone=$("hakone").checked=false;
       $("hakone-detail").hidden=true;
     }
     if(state[key]&&key.startsWith("horizon"))for(const other of ["horizon","horizon2","horizon3","horizon4","horizonCache"]){
       if(other===key)continue;
       state[other]=$(other).checked=false;
       $(other+"-detail").hidden=true;
     }
     if(!state[key])for(const [effect,source] of Object.entries(dependencies))if(key===source)state[effect]=false;
     modeUI();invalidate();sync();
   };
 }
 for(const [effect,source] of Object.entries(dependencies))if(!state[source])state[effect]=false;
 const labChecks=["leaf","distance","water","blades","bank","shelf","mirror","rain","cutface","foliage","tips","grain","asphalt","flank","small","aggregate","tufts","fineTufts","round","cycle","understory","wetTips","canopy","canopyFine","reliefFine","reliefJoin","litterFine","taper","roll","trim","radiance","soil","cloudLight","cloudDome","mikuniChip","meadow","meadowSoft","wetAprons","atlasEdges","cardEdges","front","veil","valley","lake","wetGrain","impacts","glass","gain","soilface","brush","footing","cast","matGap","filmEdges"];
 const hedgeKeys=["bamboo","broad","edge","ridgeHedge","sprays"];
 async function changeHedge(key){
   const select=$("hedge"),caption=$("hedge-detail");
   select.disabled=true;
   try{
     if(key)await app.loadStudy(key,state);
     for(const name of hedgeKeys)state[name]=name===key;
     if(!state.sprays){
       state.branchcut=$("branchcut").checked=false;
       $("branchcut-detail").hidden=true;
     }
     caption.hidden=!key;
     caption.textContent=(key==="edge"||key==="ridgeHedge"||key==="sprays"?"829":"2,692")+" shrubs keep the original shape to protect road views. Counts include the optional thicket study.";
   }catch(e){
     caption.hidden=false;caption.textContent=e.message;
   }finally{
     select.value=hedgeKeys.find(k=>state[k])||"";
     select.disabled=false;
   }
 }
 const selected=hedgeKeys.find(k=>state[k]);
 for(const name of hedgeKeys)state[name]=false;
 await changeHedge(selected);
 if(!state.sprays&&state.branchcut){
   state.branchcut=$("branchcut").checked=false;
   $("branchcut-detail").hidden=true;
 }
 $("hedge").onchange=async e=>{
   if(bench){e.target.value=hedgeKeys.find(k=>state[k])||"";return;}
   await changeHedge(e.target.value);
   if(!["split","after"].includes(state.mode))state.mode="after";
   modeUI();sync();invalidate();
 };
 const gl=app.gl;
 let screening=null;
 function setDecision(name,index=0){
   const on=Boolean(name);
   if(on)check(name==="all"||decisions.some(([key])=>key===name),"Unknown decision");
   const limits=["hard","soft"].includes(name);
   const code=limits&&Number.isInteger(index)&&index>0&&index<screening.constraints.length?index:0;
   state.filter=name;state.constraint=code;info=-1;
   $("show").setAttribute("aria-pressed",on);
   $("decision-stamp").hidden=$("decisions").hidden=!on;
   $("constraint").hidden=!limits;$("constraint").value=code;
   if(on){
     $("filter").value=name;
     const row=decisions.find(([key])=>key===name);
     $("decision-stamp").textContent="First pass · "+(row?.[1]??"All decisions")+
       (code?" · "+screening.constraints[code].replaceAll("_"," "):"");
   }
   invalidate();
 }
 async function showEvidence(name,index){
   if(!name){setDecision("");sync();return;}
   $("show").disabled=true;
   try{
     if(!screening){
       screening=await ledger(meta);
       app.stream.attach(screening);
       for(const [key,caption] of decisions)$("filter").add(new Option(caption,key));
       for(const [i,key] of screening.constraints.entries())
         $("constraint").add(new Option(i?key.replaceAll("_"," "):"All clearances",i));
       for(const [caption,tone] of categories){
         const tag=document.createElement("span");
         tag.textContent=caption;tag.style.setProperty("--tone",tone);$("colours").append(tag);
       }
     }
     setDecision(name,index);sync();
   }catch(err){$("decisions").hidden=false;$("d-count").textContent=err.message;}
   finally{$("show").disabled=false;}
 }
 function describe(i){
   if(!screening||!state.filter)return;
   const key=decisions.findIndex(([name])=>name===state.filter);
   const values=screening.density[i].map(row=>key<0?count(row):row[key]);
   $("d-count").textContent=number(i*50)+"–"+number(Math.round(Math.min(length,i*50+50)))+
     " m · "+number(values[0])+" left, "+number(values[1])+" right"+(state.constraint?" across all clearances":"");
 }
 $("show").onclick=()=>{if(!bench)showEvidence(state.filter?"":"all");};
 $("filter").onchange=e=>{if(!bench)showEvidence(e.target.value);};
 $("constraint").onchange=e=>{if(!bench)showEvidence(state.filter,+e.target.value);};
 if(args.get("decisions"))await showEvidence(args.get("decisions"),+args.get("limit"));
 const timer=gl.getExtension("EXT_disjoint_timer_query_webgl2");
 canvas.addEventListener("webglcontextlost",()=>fail(Error("Graphics context lost. Reload to resume.")));
 function size(){
   const rect=canvas.getBoundingClientRect();
   const w=Math.round(Math.min(state.resolution,rect.width*Math.min(2,devicePixelRatio)));
   const h=Math.round(w*rect.height/rect.width);
   if(w>0&&h>0&&(canvas.width!==w||canvas.height!==h)){canvas.width=w;canvas.height=h;invalidate();}
 }
 new ResizeObserver(size).observe(canvas);size();
 const reduced=matchMedia("(prefers-reduced-motion: reduce)");
 if(reduced.matches)state.animate=false;
 let breezeTime=0;
 const comparing=()=>state.ref==="v9"&&state.mode==="split";
 const moving=()=>state.animate&&(state.wind>0||state.rain||state.cycle)&&["after","split"].includes(state.mode);
 function timeline(){
   $("timeline").hidden=!state.cycle;
   if(!state.cycle)return;
   const w=state.front?frontFrame(state.phase,state.wind,viewpoint(app.path,state,1).eye):cycleFrame(state.phase,state.wind);
   $("phase").value=state.phase;
   $("phaseOut").textContent=(state.front?"Local ":"")+w.minute.toFixed(1)+" min · Rain "+Math.round(w.rain*100)+"% · Film "+Math.round(w.film*100)+"%";
 }
 $("phase").oninput=()=>{
   if(bench){timeline();return;}
   state.animate=false;state.phase=+$("phase").value;
   breezeTime=0;modeUI();sync();invalidate();
 };
 const countOptions=labControls($("light-study"));
 function labUI(){
   const effects=[state.sun&& (state.sun==="july"?"July · 16:30 JST":state.sun==="low"?"Low east":"High sun"),state.clouds&&"Clouds",state.leaf&&"Leaf light",
     state.matGap&&"Three ground covers hidden",state.cast&&"Hill shadows",state.branchcut&&"Sparse bamboo",state.ink&&"Paint sampling",state.course&&"Road texture",state.rim&&"Hillside seams",state.horizon&&"Distant terrain",state.horizon2&&"Visible terrain",state.horizon3&&"Wider horizon",state.horizonCache&&"All directions",state.horizon4&&"Hills around the view",state.shelf&&"Lake slopes",state.bank&&"Bank soil",state.weather&&weatherLabel[weatherCode(state.weather)],
     state.sectors&&"Section planting",state.flank&&"Fuji slope",state.rain&&"Falling rain",
     state.hakone&&"Hakone",state.crest&&"Crest",state.ledge&&"Surveyed ledge",state.terrace&&"Both ledges",state.returnTrees&&"Far treeline",state.rubble&&"Reshaped bank",state.stone&&"Stone trial",state.relief&&"Distant fields",state.litter&&"Leaf litter",state.toe&&"Wall toe",state.plinth&&"Wall base",state.cycle&&"Weather cycle",state.tufts&&(state.fineTufts?"Swept blades":"Tufts"),state.understory&&"Leaf moisture",state.canopy&&"Branching",state.feather&&"Ground blend",
     state.filmEdges&&"Wet marking edges",state.mirror&&"Reflections",state.asphalt&&"Asphalt",state.cutface&&(state.grain?"Fine bank relief":"Bank relief"),state.foliage&&(state.tips?"Warm tips":"Crown light"),
     state.distance&&"Layered hills",state.water&&"Lake",state.verge&&"Verge",state.bamboo&&"Hedges",state.broad&&"Broad hedge",
     state.impacts&&"Rain ripples",state.lake&&"Lake horizon",state.wetGrain&&"Wet asphalt",state.threshold&&"Worn ground",state.landmark&&"Toll buildings",state.gain&&"Facade colour",state.glass&&"Windows",state.footing&&"Step shadows",state.soilface&&"Steep soil",state.brush&&"Shrub shading",state.autumnVista&&"Autumn hills",state.hollow&&"Nagao exception",state.shoulder2&&"Surveyed verge",state.shoulder&&"Verge blend",state.wire&&"Cable edges",state.sprays&&"Varied shrubs",state.ridgeHedge&&"Ridge shrubs",state.autumnZones&&"Autumn woodland",state.autumn&&"Autumn",state.atlasEdges&&"Grass tiles",state.cardEdges&&"Clean edges",state.cover&&"Grass bases",state.meadow&&"Meadows",state.stand&&"Wooded slopes",state.second&&"Middle hillside",state.runoff&&"Drainage",state.wetAprons&&"Wet parking",state.front&&"Moving rain",state.veil&&"Valley haze",state.valley&&"Valley mist",
     state.edge&&"Staggered hedge",state.blades&&"Fine grass",state.wind&&"Wind "+Math.round(100*state.wind)+"%"].filter(Boolean);
   $("light-study").hidden=!meta.proposal;
   $("lab-summary").textContent=effects.length>4?effects.slice(0,3).join(" · ")+" · +"+(effects.length-3)+" more":effects.join(" · ")||"Compare the same planting in different light";
   $("weather-detail").hidden=!state.weather;
   for(const k of ["sun","ref","wind","weather","feather","cover"])$(k).value=state[k];
   for(const k of labChecks)$(k).checked=state[k];
   $("shelf").disabled=!state.ridge;
   $("windOut").value=Math.round(state.wind*100)+"%";
   $("animate").disabled=!state.wind&&!state.rain&&!state.cycle;
   $("animate").textContent=(state.animate?"Pause ":"Play ")+(state.cycle?"cycle":state.rain?(state.wind?"motion":"rain"):"wind");
   countOptions();timeline();
   return effects.length>0;
 }
 if((labUI()||comparing())&&!activeScene(state))$("light-study").open=true;
 // Stage all remote packets before changing the visible scene. The current
 // drive, pose, split divider and evidence window remain where the driver put them.
 let selecting=false;
 async function choose(key){
   if(bench||selecting||$("sun").disabled||document.querySelector("#light-study input:disabled:checked:not(#shelf)"))return;
   const caption=$("scene-status");
   selecting=true;
   for(const button of $("looks").children)button.disabled=true;
   caption.hidden=false;caption.textContent="Preparing the scene…";
   $("light-study").inert=true;
   try{
     const next=recallView(key,state,reduced.matches);
     const packetKeys=Object.keys(optionalLoads).filter(k=>next[k]);
     for(const k of packetKeys)await app.loadStudy(k,next);
     const profile=hedgeKeys.find(k=>next[k]);
     if(profile)await app.loadStudy(profile,next);
     if(bench)throw Error("Wait for the measurement to finish.");
     // Keep changes to the camera made while preparing the optional layers.
     Object.assign(state,recallView(key,state,reduced.matches));
     for(const k of Object.keys(optionalLoads)){
       $(k).checked=state[k];
       $(k+"-detail").hidden=!state[k];
     }
     $("hedge").value=profile||"";
     $("hedge-detail").hidden=!profile;
     if(profile)$("hedge-detail").textContent=(state.edge||state.ridgeHedge||state.sprays?"829":"2,692")+" shrubs keep the original shape to protect road views, including the optional thickets.";
     caption.hidden=true;
     $("light-study").open=false;
     breezeTime=0;viewUI();invalidate();sync();
   }catch(e){caption.textContent="Scene unavailable. "+e.message;}
   finally{
     for(const button of $("looks").children)button.disabled=false;
     $("light-study").inert=false;
     selecting=false;
   }
 }
 if(meta.proposal&&meta.ticket){
   for(const {key,title} of scenes){
     const button=document.createElement("button");
     button.type="button";button.textContent=title;button.dataset.scene=key;
     button.onclick=()=>choose(key);$("looks").append(button);
   }
   $("scenes").hidden=false;
 }

 for(const k of ["ref","sun","wind","animate","weather","feather","cover",...labChecks]){
   const change=async()=>{
     if(bench){labUI();return;}
     // A pending cloud load belongs to its current sun. Keep that pair
     // together until both have been registered by the renderer.
     if(k==="sun"&&meta.ticket&&$("clouds").disabled){labUI();return;}
     const requestedSun=k==="sun"?$("sun").value:null;
     if(requestedSun==="july"&&state.clouds){
       $("sun").disabled=true;
       $("clouds").disabled=true;
       try{
         await app.loadStudy("clouds",{...state,sun:"july"});
         $("scene-status").hidden=true;
       }catch(error){
         $("scene-status").textContent=error.message;
         $("scene-status").hidden=false;
         labUI();return;
       }finally{
         $("sun").disabled=$("clouds").disabled=false;
       }
     }
     const source=dependencies[k];
     if(source&&$(k).checked&&!state[source]){
       if($(source).disabled){labUI();return;}
       $(k).disabled=true;
       await optionalLoads[source]();
       $(k).disabled=false;
       if(!state[source]){labUI();return;}
     }
     if(k==="animate")state.animate=!state.animate;
     else if(k==="wind"){
       const speed=Number($("wind").value);
       if(!speed&&!state.rain&&!state.cycle)state.animate=false;
       else if(!state.wind&&!reduced.matches)state.animate=true;
       state.wind=speed;
     }else if($(k).type==="checkbox")state[k]=$(k).checked;
     else state[k]=requestedSun??$(k).value;
     if(k==="lake"&&state.lake)state.water=true;
     if(!state.water)state.lake=false;
     if(k==="meadowSoft"&&state.meadowSoft)state.meadow=true;
     if(!state.meadow)state.meadowSoft=false;
     if(k==="feather"||k==="cover")state[k]=+state[k];
     if(k==="cast"&&state.cast)state.distance=state.cloudDome=state.cloudLight=true;
     if(k==="cloudDome"&&state.cloudDome)state.cloudLight=true;
     if(!state.cloudLight)state.cloudDome=false;
     if(!state.cloudDome||!state.distance)state.cast=false;
     if(k==="reliefJoin"&&state.reliefJoin)state.reliefFine=true;
     if(!state.reliefFine)state.reliefJoin=false;
     if(!state.reliefJoin&&state.reliefEdge){
       state.reliefEdge=$("reliefEdge").checked=false;
       $("reliefEdge-detail").hidden=true;
     }
     if(k==="taper"&&state.taper){state.canopyFine=true;state.trim=false;}
     if(k==="trim"&&state.trim){state.canopyFine=true;state.taper=false;}
     if((k==="canopyFine"||k==="taper"||k==="trim")&&state.canopyFine)state.canopy=true;
     if(k==="canopy"&&!state.canopy)state.canopyFine=false;
     if(!state.canopyFine)state.taper=state.trim=false;
     if((k==="canopy"||k==="canopyFine"||k==="taper"||k==="trim")&&state.canopy)state.trees=$("trees").checked=true;
     if(k==="ref")state.mode="split";
     if(!["split","after"].includes(state.mode))state.mode="after";
     if(k==="distance"&&state.distance)state.air=$("air").checked=true;
     if(k==="veil"&&state.veil)state.front=true;
     if((k==="front"||k==="veil")&&state.front)state.cycle=true;
     if((k==="rain"&&state.rain)||((k==="cycle"||k==="front"||k==="veil")&&state.cycle)){
       state.weather="shower";
       if(!reduced.matches)state.animate=true;
     }
     if(k==="impacts"&&state.impacts){
       state.weather="shower";
       state.rain=state.mirror=true;
       if(!reduced.matches)state.animate=true;
     }
     if(k==="valley"&&state.valley)state.weather="mist";
     if(state.weather!=="mist")state.valley=false;
     if((k==="weather"||k==="valley")&&state.weather!=="shower")state.cycle=state.rain=false;
     if(!state.cycle)state.front=false;
     if(k==="filmEdges"&&state.filmEdges)state.mirror=true;
     if(!state.mirror)state.filmEdges=false;
     if(!state.mirror||!state.rain)state.impacts=false;
     if(!state.front)state.veil=false;
     if(!state.rain&&!state.wind&&!state.cycle)state.animate=false;
     if(k==="wetTips"&&state.wetTips)state.understory=true;
     if(k==="understory"&&!state.understory)state.wetTips=false;
     if(k==="roll"&&state.roll)state.fineTufts=state.tufts=true;
     if(k==="fineTufts"&&state.fineTufts)state.tufts=true;
     if((k==="roll"||k==="tufts"||k==="fineTufts")&&state.tufts)state.blades=false;
     if(k==="blades"&&state.blades)state.tufts=false;
     if(!state.tufts)state.fineTufts=false;
     if(!state.fineTufts)state.roll=false;
     if(k==="round"&&state.round)state.flank=true;
     if(k==="flank"&&!state.flank)state.round=false;
     if(k==="aggregate"&&state.aggregate)state.asphalt=true;
     if(k==="asphalt"&&!state.asphalt){
       state.aggregate=state.course=$("course").checked=false;
       $("course-detail").hidden=true;
     }
     if(k==="small"&&state.small)state.grain=state.cutface=true;
     if(k==="grain"&&!state.grain)state.small=false;
     if(k==="tips"&&state.tips)state.foliage=true;
     if(k==="grain"&&state.grain)state.cutface=true;
     if(k==="cutface"&&!state.cutface)state.grain=state.small=false;
     if(k==="foliage"&&!state.foliage)state.tips=false;
     breezeTime=0;modeUI();invalidate();sync();
   };
   $(k)[k==="wind"?"oninput":k==="animate"?"onclick":"onchange"]=change;
 }
 function modeUI(){
   const selected=activeScene(state);
   for(const b of $("looks").children)b.setAttribute("aria-pressed",b.dataset.scene===selected);
   const lab=labUI()&&["after","split"].includes(state.mode);
   const active=[];
   if(state.woods)active.push("Woodland light");
   if(state.fields&&["split","after"].includes(state.mode))active.push("Candidate field");
   if(state.paving&&["split","after"].includes(state.mode))active.push("Plaza paving");
   if(state.botany&&state.mode!=="bare")active.push("Plant colour");
   $("woods-stamp").hidden=!active.length;
   $("woods-stamp").textContent=active.join(" + ")+" · Trial";
   if(!showHabitat(state))state.habitat=false;
   $("opt-in").hidden=!meta.habitat;
   $("habitat").disabled=!["after","split"].includes(state.mode);
   $("habitat").checked=state.habitat;
   $("habitat-stamp").hidden=$("study-note").hidden=!state.habitat;
   for(const b of $("modes").children){
     b.disabled=!meta.proposal&&["after","split"].includes(b.dataset.mode);
     b.setAttribute("aria-pressed",b.dataset.mode===state.mode);
   }
   $("first").textContent=comparing()?(state.sectors||state.crest?"V9 · original planting":"V9 · same roots"):lab&&state.mode==="after"?(scenes.find(s=>s.key===selected)?.title||"Scenery lab"):selected==="v9"?"V9":modeLabels[state.mode];
   $("candidate-stamp").textContent=lab?"Scenery lab":"Candidate";
   $("first").dataset.kind=state.mode;
   for(const id of ["candidate-stamp","divider","split-row"])$(id).hidden=state.mode!=="split";
   document.documentElement.style.setProperty("--split",state.split+"%");
   $("split").value=state.split;
 }
 function viewUI(){
   for(const k of ["height","lateral","fov"]){
     $(k).value=state[k];
     $(k+"Out").value=k==="fov"?Math.round(state[k])+"°":state[k].toFixed(2)+" m";
   }
   const quality=$("quality");
   if(!Array.from(quality.options).some(o=>+o.value===state.resolution))
     quality.add(new Option(state.resolution+" px",String(state.resolution)));
   quality.value=state.resolution;$("shade").checked=state.shadows;$("air").checked=state.air;
   $("trees").checked=state.trees;$("damped").checked=state.damped;
   $("speed").value=state.speed+" km/h";
   modeUI();
 }
 function updateInfo(){
   timeline();
   $("km").textContent=(state.m/1000).toFixed(3)+" km";
   $("bearing").textContent=angle(state.yaw)+" yaw  ·  "+angle(state.pitch)+" pitch";
   $("seek").value=state.m;
   if(document.activeElement!==$("m"))$("m").value=+state.m.toFixed(1);
   const row=stations.findIndex(r=>Math.abs(state.m-r[1])<.15);
   $("station").value=row<0?"":row;
   $("baseline").textContent=state.mode==="bare"?"All placed vegetation hidden":"4.201 · "+number(report.plants[0])+" submitted";
   $("extra").textContent=state.mode==="after"||state.mode==="split"?
      "+"+number(report.plants[1])+" proposals submitted"+(report.additions?" including "+number(report.additions)+" new":""):meta.proposal?"":"Candidate pending";
   $("study").textContent=showHabitat(state)?"+"+number(report.plants[2]||0)+" thickets under review":"";
   $("telemetry").textContent=number(report.triangles)+" triangles · "+number(report.calls)+" draws";
   $("mirror-detail").hidden=!state.mirror;
   $("rain-detail").hidden=!state.rain;
   $("rain-detail").textContent=report.rain?"Drops stop at roofs and exposed surfaces. Copy view saves this moment.":state.front?"Rain falls between local minutes 6 and 22. The slider shows the shared time.":state.cycle?"Rain falls between minutes 6 and 22. Check how long the surface stays dark after the shower.":"Falling rain requires the Rain cloud candidate and depth support.";
   $("mirror-detail").textContent=report.mirror==="traced"?"Wet asphalt reflects the visible scene using camera depth. Objects outside the frame are absent.":
     report.mirror==="projected"?"Using a projected scene reflection. Depth tracing is unavailable.":
     ["shower","damp"].includes(state.weather)?"No wet asphalt in the candidate view.":"Select Clearing rain or Rain cloud to see reflections.";
   $("pending").textContent=report.pending?"Streaming "+report.pending:"";
   $("tiles").hidden=!report.pending;$("tiles").textContent="Loading "+report.pending;
   $("cost").textContent=canvas.width+" × "+canvas.height+" · "+mib(report.resident)+" in current assets. "+
      "Submitted detail levels "+report.lods[0].map((n,i)=>number(n+report.lods[1][i]+(report.lods[2]?.[i]||0))).join(" / ")+
      ". "+mib(report.transferred)+" loaded since opening.";
   const bucket=Math.floor(state.m/50);
   if(info!==bucket){info=bucket;evidence(meta,report,state);describe(bucket);}
   $("test").disabled=!!bench||!!report.pending;
   $("run").disabled=!!bench;
 }
 function sync(){history.replaceState(null,"",viewURL(state));}
 function play(enabled){
   playing=enabled;last=0;
   $("run").textContent=playing?"Ⅱ Pause":"▶ Drive";
   if(!playing)sync();
   invalidate();
 }
 function travel(m){if(!bench){state.m=clamp(m,0,length);invalidate();}}
 function measure(){
   if(bench||report.pending||selecting)return;
   play(false);
   bench={frames:[],gpu:[],queries:[],step:0,last:null,bad:false,width:canvas.width,height:canvas.height};
   $("result").textContent="Warming up…";
   $("test").disabled=true;invalidate();
 }
 function readTimers(){
   const b=bench;
   if(!timer)return;
   if(gl.getParameter(timer.GPU_DISJOINT_EXT))b.bad=true;
   while(b.queries.length&&gl.getQueryParameter(b.queries[0],gl.QUERY_RESULT_AVAILABLE)){
     const query=b.queries.shift();
     b.gpu.push(gl.getQueryParameter(query,gl.QUERY_RESULT)/1e6);gl.deleteQuery(query);
   }
 }
 function record(now){
   const b=bench;
   readTimers();
   b.step++;
   if(b.step>=16&&b.step<=112){
     if(b.last!==null)b.frames.push(now-b.last);
     b.last=now;
   }
   $("count").textContent=b.frames.length+" / 96";
   if(b.step<112||(b.queries.length&&b.step<168))return;
   for(const q of b.queries)gl.deleteQuery(q);
   const stable=b.width===canvas.width&&b.height===canvas.height&&!report.pending;
   const show=a=>[.5,.95].map(q=>quantile(a,q).toFixed(2)).join(" / ")+" ms";
   const gpu=timer&&!b.bad&&b.gpu.length===96?"GPU "+show(b.gpu):"GPU timing unavailable";
   $("result").textContent=stable?"Median / 95th percentile · frame "+show(b.frames)+". "+gpu+".":"View changed. Run again.";
   bench=null;updateInfo();
 }
 function frame(now){
   requested=0;
   try{
     if(moving()&&!document.hidden){
        if(breezeTime&&!report?.blocked)state.phase=(state.phase+Math.min(.08,(now-breezeTime)*.001))%64;
        breezeTime=now;
     }else breezeTime=0;
     if(playing&&!document.hidden){
        if(last&&!report?.blocked)travel(state.m+Math.min(.08,(now-last)/1000)*state.speed/3.6);
        last=now;if(state.m>=length)play(false);
     }
     let query;
     if(bench&&timer&&bench.step>=15&&bench.step<111){
        query=gl.createQuery();gl.beginQuery(timer.TIME_ELAPSED_EXT,query);
     }
     report=app.draw({...state,driving:playing});
     if(query){gl.endQuery(timer.TIME_ELAPSED_EXT);bench.queries.push(query);}
     if(!report.pending&&!settled){
        check(gl.getError()===gl.NO_ERROR,"A display layer failed to render.");
        settled=true;$("wait").hidden=true;resolve();
     }else if(!settled)$("wait").textContent="Preparing the view · "+report.pending+" packets";
     if(now-update>120||(!playing&&!bench&&!moving())||!settled){updateInfo();update=now;}
     if(bench)record(now);
     if(playing||bench||moving()&&!document.hidden)invalidate();
   }catch(err){fail(err);}
 }
 window.addEventListener("pagehide",e=>{if(!e.persisted)app.dispose?.();});
 document.addEventListener("visibilitychange",()=>{breezeTime=0;if(!document.hidden&&moving())invalidate();});
 for(const [i,[name,m]] of stations.entries())$("station").add(new Option(name+" · "+number(Math.round(m))+" m",i));
 $("station").add(new Option("Jump to…",""),0);
 for(const b of $("modes").children)b.onclick=()=>{
   if(bench)return;
   state.mode=b.dataset.mode;modeUI();sync();invalidate();
 };
 $("station").onchange=e=>{
   if(e.target.value===""||bench)return;
   const [,m,yaw,pitch]=stations[+e.target.value];
   Object.assign(state,{m,yaw,pitch,height:1.4,lateral:-1.45});
   viewUI();play(false);
 };
 $("run").onclick=()=>{if(state.m>=length)state.m=0;play(!playing);};
 $("test").onclick=measure;
 $("back").onclick=()=>{travel(state.m-10);play(false);};
 $("ahead").onclick=()=>{travel(state.m+10);play(false);};
 $("reset").onclick=()=>{if(!bench){Object.assign(state,{yaw:0,pitch:-4,lateral:-1.45,height:1.4,fov:81});viewUI();invalidate();sync();}};
 $("m").onchange=e=>{travel(+e.target.value||0);e.target.blur();play(false);};
 $("seek").oninput=e=>{travel(+e.target.value);if(playing)play(false);};
 $("seek").onchange=sync;
 $("speed").onchange=e=>{state.speed=parseFloat(e.target.value);sync();};
 $("damped").onchange=e=>{if(!bench){state.damped=e.target.checked;invalidate();sync();}};
 $("shade").onchange=e=>{if(!bench){state.shadows=e.target.checked;invalidate();sync();}};
 $("air").onchange=e=>{if(!bench){state.air=e.target.checked;invalidate();sync();}};
 $("trees").onchange=e=>{if(!bench){state.trees=e.target.checked;if(!state.trees)state.trim=state.taper=state.canopyFine=state.canopy=false;modeUI();invalidate();sync();}};
 $("habitat").onchange=e=>{
   if(!bench&&meta.habitat){state.habitat=e.target.checked;modeUI();invalidate();sync();}
   else e.target.checked=state.habitat;
 };
 $("quality").onchange=e=>{if(!bench){state.resolution=+e.target.value;size();sync();}};
 for(const k of ["height","lateral","fov","split"]){
   $(k).oninput=e=>{if(!bench){state[k]=+e.target.value;viewUI();invalidate();}};
   $(k).onchange=sync;
 }
 $("link").onclick=async()=>{
   history.replaceState(null,"",snapshotURL(state));
   try{await navigator.clipboard.writeText(location.href);$("link").textContent="Copied";}
   catch{$("link").textContent="Use address bar";}
   setTimeout(()=>$("link").textContent="Copy view",1550);
 };
 $("wide").onclick=()=>{
   const expanded=document.body.classList.toggle("expanded");
   $("wide").textContent=expanded?"Restore":"Expand";size();window.scrollTo(0,0);
 };
 function drag(el){
   let held=null;
   el.onpointerdown=e=>{
      if(bench)return;
      el.setPointerCapture(e.pointerId);
      held={x:e.clientX,y:e.clientY,yaw:state.yaw,pitch:state.pitch};
   };
   el.onpointermove=e=>{
      if(!held||bench)return;
      const box=canvas.getBoundingClientRect();
      if(el===canvas){
         state.yaw=clamp(held.yaw-(e.clientX-held.x)*state.fov/box.width,-180,180);
         state.pitch=clamp(held.pitch+(e.clientY-held.y)*state.fov/box.width,-48,38);
      }else{state.split=clamp(100*(e.clientX-box.left)/box.width,0,100);modeUI();}
      invalidate();
   };
   el.onlostpointercapture=()=>{held=null;sync();};
 }
 drag(canvas);drag($("divider"));
 canvas.addEventListener("wheel",e=>{
   e.preventDefault();if(bench)return;
   state.fov=clamp(state.fov+Math.sign(e.deltaY)*3,42,108);viewUI();sync();invalidate();
 },{passive:false});
 window.addEventListener("keydown",e=>{
   if(e.target.matches("input,select,button")||e.metaKey||e.ctrlKey||e.altKey||bench)return;
   const d=e.shiftKey?25:5;
   switch(e.code){
     case "KeyW":case "ArrowUp":travel(state.m+d);break;
     case "KeyS":case "ArrowDown":travel(state.m-d);break;
     case "ArrowLeft":case "ArrowRight":state.yaw=clamp(state.yaw+(e.code==="ArrowLeft"?-5:5),-180,180);break;
     case "Space":$("run").click();break;
     case "Escape":if(document.body.classList.contains("expanded"))$("wide").click();break;
     default:return;
   }
   e.preventDefault();invalidate();sync();
 });
 document.addEventListener("visibilitychange",()=>{if(document.hidden&&playing)play(false);});
 $("release").textContent="Detailed 4.201 · "+number(meta.parent.total)+" baseline plants"+
    (meta.proposal?"  /  "+number(meta.proposal.total)+" proposals":"  /  Candidate placements pending")+
    (meta.habitat?"  /  "+number(meta.habitat.total)+" separate study plants":"")+
    "  /  "+meta.id;
 $("legend").textContent="Roots within 35 m of the route in 50 m intervals. Left above, right below, log scale. Green is 4.201. Orange is additional planting. A gap alone doesn’t establish bare ground.";
 if(meta.habitat)$("legend").textContent+=" The separate thicket study is excluded.";
 if(meta.ticket==="cb00bb6b2bd5e0e96e00c800b3037e1aa23fdd209b046769dd8cf438ed3c7b50"&&
   meta.habitat?.sources?.length===1&&meta.habitat.sources[0].sha256==="973f3809d0698a9006ac245be628ae293f81acb0a511fab2fee5d1898d257789"){
   $("study-note").querySelector("p").textContent="These shrubs and ground cover occupy surveyed habitat where a summit sightline was already blocked by terrain. The check uses the centre of each sightline. All 30,649 tested lake sightlines remain clear. The study is separate from the candidate. Selecting 4.201 or Ground only turns it off.";
 }
 graph(meta);viewUI();invalidate();
 await stable;
 return {app,meta,state,invalidate,get report(){return report;}};
}
export const ready=start().catch(fail);
