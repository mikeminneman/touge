import {verify,views,project,cell,totals,highlighted} from "./turn-model.mjs";

const $=id=>document.getElementById(id);
const text=(id,value)=>{$(id).textContent=value};
const panels=["sky","road","model"].map($);
const folder="generated/projects/skyline/turn/";
const number=n=>n.toLocaleString("en-US");
let meta,bytes,view,draws=[],cross=null;

function canvasFor(element){
  const w=element.width,h=element.height;
  const canvas=document.createElement("canvas");
  canvas.width=w;canvas.height=h;
  const ctx=canvas.getContext("2d");
  return {canvas,ctx,w,h};
}
function drawBase(element){
  const ratio=Math.min(window.devicePixelRatio||1,2);
  element.width=Math.max(1,Math.round(element.clientWidth*ratio));
  element.height=Math.max(1,Math.round(element.clientHeight*ratio));
  const {canvas,ctx,w,h}=canvasFor(element);
  const {xy,scale,uv}=project(view,w,h);
  const id=element.id;
  const mobile=id==="road", laser=id==="sky"&&$("source").value==="laser";
  const limit=Number($("level").value);
  ctx.fillStyle=id==="model"?"#30343c":"#122127";ctx.fillRect(0,0,w,h);
  if(laser){
    for(const [u,v,intensity] of meta.hits){
      const [x,y]=xy(u/1000,v/1000);
      if(x<0||x>w||y<0||y>h)continue;
      const bright=intensity>1300;
      const radius=Math.min(4*ratio,Math.max(.8*ratio,scale*.045))*(bright?1.35:1);
      ctx.fillStyle=bright?"#ffb66b":"#61797c";
      ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fill();
    }
  }else if(mobile||id==="sky"){
    const raster=ctx.createImageData(w,h), p=raster.data;
    for(let y=0;y<h;y++){
      for(let x=0;x<w;x++){
        const [u,v]=uv(x+.5,y+.5),s=cell(meta,bytes,u,v);
        const i=4*(y*w+x);
        if(!s||(mobile&&s.count<2)){
          const off=(x+y)%(12*ratio)<ratio?12:0;
          p[i]=17+off;p[i+1]=34+off;p[i+2]=40+off;
        }else if(mobile && s.score>=limit){
          p[i]=85+s.score/2;p[i+1]=145+s.score;p[i+2]=129+s.score;
        }else{
          const l=mobile?18+s.score*1.4:s.tone;
          p[i]=l;p[i+1]=l+(mobile?5:0);p[i+2]=l+(mobile?12:0);
        }
        p[i+3]=255;
      }
    }
    ctx.putImageData(raster,0,0);
  }
  if(id==="model"||$("mask").checked){
    for(const m of meta.marks){
      for(const group of m.outline_uv){
        ctx.beginPath();
        for(const ring of group){
          ring.forEach(([u,v],i)=>{const p=xy(u,v);if(!i)ctx.moveTo(...p);else ctx.lineTo(...p)});
          ctx.closePath();
        }
        if(id==="model"){
          ctx.fillStyle=m.kind===view.kind?"#f6efdd":"#7a8185";
          ctx.fill("evenodd");
        }else{
          ctx.strokeStyle="#ff9863";ctx.lineWidth=1.6*ratio;ctx.stroke();
        }
      }
    }
  }
  if(id==="model"){
    const span=view.kind==="center"?5:1;
    ctx.lineWidth=2*ratio;ctx.strokeStyle="#8be2ce";ctx.fillStyle="#b0f0e0";
    ctx.beginPath();ctx.moveTo(12*ratio,h-11*ratio);ctx.lineTo(12*ratio+scale*span,h-11*ratio);ctx.stroke();
    ctx.font="600 "+(11*ratio)+"px system-ui";
    ctx.fillText(span+" m",12*ratio,h-17*ratio);
  }
  return point=>{
    const dest=element.getContext("2d");
    dest.drawImage(canvas,0,0);
    if(!point)return;
    const [x,y]=xy(...point);
    dest.strokeStyle="#ff906c";dest.lineWidth=ratio;
    dest.beginPath();dest.moveTo(x,0);dest.lineTo(x,h);dest.moveTo(0,y);dest.lineTo(w,y);dest.stroke();
  };
}

function paint(){
  const level=Number($("level").value);
  text("read",level+"%");text("pct",level+"%");
  text("inside",number(highlighted(meta,view,level))+" / "+number(totals(meta,view).total));
  draws=panels.map(drawBase);draws.forEach(f=>f(cross));
}
function select(key){
  view=views[key];cross=null;
  for(const b of document.querySelectorAll("[data-view]"))b.setAttribute("aria-pressed",String(key===b.dataset.view));
  const n=totals(meta,view);
  text("which",view.title);text("caption",view.caption);text("review",view.note);
  text("passes",n.flights.join(" / "));
  text("white",number(n.bright)+" / "+number(n.total));
  text("lp",n.white+" / "+n.ground);
  text("sample","Move over the panels to compare one point across all layers.");
  const url=new URL(location.href);url.searchParams.set("mark",key);history.replaceState(null,"",url);
  paint();
}
function pointAt(e){
  const r=e.currentTarget.getBoundingClientRect();
  cross=project(view,r.width,r.height).uv(e.clientX-r.left,e.clientY-r.top);
  const s=cell(meta,bytes,...cross);
  text("sample",cross[1].toFixed(2)+" m left of the guide · "+(s&&s.count>=2?"mobile response "+s.score+"%":"no mobile reading"));
  draws.forEach(draw=>draw(cross));
}
async function start(){
  const [info,fields]=await Promise.all(["index.json","fields.bin"].map(name=>fetch(folder+name,{cache:"no-store"})));
  if(!info.ok||!fields.ok)throw Error();
  meta=await info.json();bytes=new Uint8Array(await fields.arrayBuffer());
  verify(meta,bytes);
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
  if(digest!==meta.digest)throw Error();
  text("status","Approaching the junction from the side road · Virtual Shizuoka FY2019");
  $("viewer").hidden=false;
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>select(b.dataset.view);
  for(const c of panels)c.onpointermove=c.onpointerdown=pointAt;
  $("source").onchange=$("mask").onchange=paint;
  let frame=0;
  $("level").oninput=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(paint)};
  $("reset").onclick=()=>{$("level").value="65";$("source").value="ortho";$("mask").checked=false;select("word")};
  const key=new URL(location.href).searchParams.get("mark");
  select(Object.hasOwn(views,key)?key:"word");
  new ResizeObserver(paint).observe(panels[0].parentElement);
}
start().catch(()=>{
  $("viewer").hidden=true;
  text("status","Matching local survey fields are unavailable. Regenerate the registered Kojiri evidence.");
});
