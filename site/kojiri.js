import {stageRenderer} from "./stage-render.js";
import {register,settings,trialCamera,recommended} from "./kojiri-model.mjs";

const $=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString("en-US");
const mark=(el,on)=>{
  el.classList.toggle("chosen",on);
  el.setAttribute("aria-pressed",String(on));
};
const status=s=>{$("status").hidden=!s;$("status").textContent=s;};
const read=async path=>{
  const response=await fetch(path);
  if(!response.ok)throw Error("The local Kojiri study is not available on this machine.");
  return response.arrayBuffer();
};
const json=raw=>JSON.parse(new TextDecoder().decode(raw));
const hash=async raw=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",raw)),v=>v.toString(16).padStart(2,"0")).join("");

function chart(samples,edge){
  const ns="http://www.w3.org/2000/svg", svg=$("meter");
  const make=(name,attrs)=>{
    const el=document.createElementNS(ns,name);
    for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
    svg.append(el);
    return el;
  };
  const dx=236/samples.length, max=Math.max(...samples.map(v=>v.pixels));
  const y=n=>56-49*n/max;
  samples.forEach((v,i)=>{
    const a=v.pixels-v.losses[0],x=5+dx*i;
    make("rect",{x,y:y(v.pixels),width:dx-.7,height:56-y(v.pixels),fill:"#e8ab73"});
    make("rect",{x,y:y(a),width:dx-.7,height:56-y(a),fill:v.guide<=edge?"#a3d4c7":"#5e9388"});
  });
  const tracker=make("line",{x1:0,x2:0,y1:3,y2:58,stroke:"#fff","stroke-width":1.2});
  return m=>{
    tracker.setAttribute("transform","translate("+(5+(m-samples[0].guide+.5)*dx)+")");
    const v=samples[Math.round(m-samples[0].guide)];
    $("lake").textContent=!v.pixels?"No water":v.losses[0]===0?"100%":(100*(1-v.losses[0]/v.pixels)).toFixed(2)+"%";
    $("current").textContent=fmt(v.guide)+" m  ·  "+fmt(v.pixels-v.losses[0])+" / "+fmt(v.pixels)+" px";
  };
}

async function start(){
  const data=json(await read("generated/kojiri/v1/index.json"));
  if(!/^b[1-9]\d*$/.test(data.gate.archive))throw Error("Unknown archive");
  const dir="generated/projects/skyline/history/"+data.gate.archive+"/";
  const raw=await read(dir+"index.json"), stage=json(raw);
  const info=register(data,stage,await hash(raw));
  const {samples,tree,lo,hi,edge}=info;
  const state=settings(info,location.search);
  const stageDraw=await stageRenderer($("scene"),{...stage,path:data.path},dir,status,{treeTrials:[[tree]]});
  const track=chart(samples,edge), stops=[...document.querySelectorAll("#stops button")];
  const {observed,contact}=data.evidence;
  $("observed").textContent="Three flights put the crown "+Math.min(...observed.flight_p95_m).toFixed(2)+"–"+
    Math.max(...observed.flight_p95_m).toFixed(2)+" m above the displayed ground. The "+tree[3].toFixed(2)+
    " m tree sits below the open verge. Its centre and species are inferred.";
  $("protected").textContent="All "+fmt(data.gate.protectedPixels)+" tested water pixels through "+fmt(edge)+
    " m clear the padded tree envelope. Beyond it, the four proxy shapes retain at least "+
    (100*Math.min(...data.gate.retained)).toFixed(2)+"% of visible water through "+fmt(hi)+" m.";
  for(const credit of [...new Set([...data.gate.credits,...data.evidence.sources]),
      "Proposed root at 18 cm radius, minimum burial "+Math.round(1000*contact.buried_m)+" mm.",
      "Stage "+data.gate.index, "Proposal "+data.digest]){
    const li=document.createElement("li");li.textContent=credit;$("credits").append(li);
  }
  for(const name of ["station","m"]){$(name).min=lo;$(name).max=hi;}
  $("speed").value=String(state.speed);
  if(!$("speed").value){state.speed=3;$("speed").value="3";}
  let playing=false,last=0,request;
  function save(){
    const q=new URLSearchParams({m:state.m.toFixed(2),split:state.split.toFixed(3),
      view:state.forward?"road":"lake",speed:state.speed});
    if(state.follow)q.delete("split");
    history.replaceState(null,"","?"+q);
  }
  function update(){
    if(state.follow)state.split=recommended(state.m,state.forward);
    const {m,split,forward}=state;
    $("station").value=m;
    $("m").value=m.toFixed(1);
    $("divider").style.left=split*100+"%";
    $("divider").hidden=split===0||split===1;
    $("left").hidden=split<.23;
    $("right").hidden=split>.79;
    $("split").value=split*1000;
    mark($("old"),split===1);mark($("new"),split===0);mark($("both"),split>0&&split<1);
    mark($("drive"),forward);mark($("glance"),!forward);
    for(const b of stops)mark(b,Math.abs(m-Number(b.dataset.m))<.05);
    $("note").textContent=m<4971?"The crown rises behind the verge. The middle of the junction stays open.":
      m<4973.5?"Watch the indigo sign. It passes in front of the crown and briefly hides most of the tree.":
      m<4978?"Drag the divider across the tree at the right edge. The footpath and bare crest stay clear.":
      m<=4982?"Look between the hills. The tree stays clear of the measured opening on this part of the approach.":
      "Farther along, some projected leaves cross the water. The graph measures the left glance at whole metres.";
    if(forward&&m>=4973.5)$("note").textContent="Follow the left edge as the tree leaves the frame. Look left to check the water.";
    track(m);
    stageDraw(trialCamera(data,state));
  }
  function stop(){
    playing=false;cancelAnimationFrame(request);$("play").textContent="Play";
  }
  function step(t){
    const dt=Math.min(.16,(t-last)/1000);last=t;
    state.m=Math.min(hi,state.m+dt*state.speed);
    update();
    if(state.m>=hi){stop();save();}else request=requestAnimationFrame(step);
  }
  $("play").onclick=()=>{
    if(playing){stop();save();return;}
    if(state.m>=hi-.01)state.m=lo;
    last=performance.now();playing=true;$("play").textContent="Pause";
    request=requestAnimationFrame(step);
  };
  for(const b of stops)b.onclick=()=>{
    stop();state.m=+b.dataset.m;
    if(state.forward){state.forward=false;state.follow=true;}
    update();save();
  };
  for(const [id,pos] of [["old",1],["both",.7],["new",0]])$(id).onclick=()=>{
    state.follow=id==="both"&&!state.forward;
    state.split=id==="both"&&state.forward?.5:pos;update();save();
  };
  for(const id of ["glance","drive"])$(id).onclick=()=>{
    state.forward=id==="drive";state.follow=!state.forward;
    if(state.forward)state.split=0;
    update();save();
  };
  $("station").oninput=$("m").onchange=e=>{
    stop();state.m=Math.max(lo,Math.min(hi,+e.target.value));update();save();
  };
  $("speed").onchange=e=>{state.speed=+e.target.value;save();};
  $("split").oninput=e=>{state.follow=false;state.split=e.target.value/1000;update();};
  $("split").onchange=save;
  $("sample").onclick=async()=>{
    stop();
    const inputs=[...document.querySelectorAll("button,input,select")];
    inputs.forEach(e=>e.disabled=true);
    const tick=()=>new Promise(done=>requestAnimationFrame(done));
    const lines=[];
    try{
      for(const split of [1,0]){
        const times=[];
        $("timing").textContent=(split?"Before":"After")+" · 3 passes in progress";
        for(let k=0;k<3;k++){
          let previous=await tick();
          for(let i=-4;i<=68;i++){
            if(document.hidden)throw Error("Interrupted. Keep the tab visible for the full comparison.");
            const m=lo+(hi-lo)*Math.max(0,i)/68;
            stageDraw(trialCamera(data,{m,split,forward:false}));
            const t=await tick();
            if(i>=0)times.push(t-previous);
            previous=t;
          }
        }
        times.sort((a,b)=>a-b);
        const quant=p=>times[Math.floor(p*(times.length-1))].toFixed(1);
        lines.push((split?"Before":"After")+" · median "+quant(.5)+" ms · p95 "+quant(.95)+" ms · "+
          times.filter(t=>t>33.4).length+" / "+times.length+" above 33.4 ms");
      }
      $("timing").textContent=lines.join("\n")+"\nBrowser frame intervals at "+$("scene").width+" × "+$("scene").height+
        ". No game frame rate inferred.";
    }catch(e){$("timing").textContent=e.message;}
    finally{inputs.forEach(e=>e.disabled=false);update();}
  };
  status("");$("play").disabled=false;new ResizeObserver(update).observe($("viewer"));update();
}
start().catch(e=>status(e.message));
