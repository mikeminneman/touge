import {roles, unpack, coordinates, inside, shade} from "./access-model.mjs";

const $=id=>document.getElementById(id);
const map=$("map"), ctx=map.getContext("2d");
const detail={
  survey:"The airborne surface and aerial colour checks passed.",
  grade:"The steep surface triggered a warning. Vehicle measurements agree within 10 cm at all four probes.",
  raised:"Elevated airborne returns triggered a warning. The vehicle scan also shows low ground here.",
  amber:"The aerial colour test rejected a yellow patch on the road. Nearby airborne returns support pavement. The marking itself is unresolved.",
  disagree:"The largest height difference exceeds 10 cm. This triangle stays out of the new paving.",
  rim:"This triangle overlaps the full-resolution road edge and stays unaltered.",
  detached:"This patch has no shared edge with the accepted paving. It stays out.",
  hold:"The available evidence does not resolve the original warning. The previous surface remains."
};
const scene={mode:"paving",focus:false,index:0,selected:null};
let data,faces,conflicts,project,unproject;

function outline(polys,fill) {
  for(const rings of polys){
    ctx.beginPath();
    for(const ring of rings){
      ring.forEach(([u,v],i)=>{const [x,y]=project(u,v);if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y)});
      ctx.closePath();
    }
    ctx.fillStyle=fill;ctx.fill("evenodd");
  }
}
function triangle({xy:[a,b,c,d,e,f]},fill,stroke=false){
  ctx.beginPath();
  ctx.moveTo(...project(a,b));ctx.lineTo(...project(c,d));ctx.lineTo(...project(e,f));ctx.closePath();
  ctx.fillStyle=fill;ctx.fill();
  ctx.strokeStyle=stroke?"#fff5dd":fill;ctx.lineWidth=stroke?1.8:.85;ctx.stroke();
}
function draw(){
  const {clientWidth:w,clientHeight:h}=map, dpr=Math.min(devicePixelRatio||1,2);
  map.width=w*dpr;map.height=h*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle="#142629";ctx.fillRect(0,0,w,h);
  const {focus,mode,selected}=scene,scale=focus?Math.min(w/3.6,h/3.9):Math.min((w-30)/46,(h-34)/55);
  const cx=focus?-9.8:-5,cy=focus?2.3:19.5;
  project=(x,y)=>[w/2+(x-cx)*scale,h/2-(y-cy)*scale];
  unproject=(x,y)=>[cx+(x-w/2)/scale,cy-(y-h/2)/scale];
  const step=focus ? 0.5 : 5;
  ctx.strokeStyle="#21383c";ctx.lineWidth=1;
  ctx.beginPath();
  for(let i=-30;i<=50;i+=step){
    ctx.moveTo(...project(i,-10));ctx.lineTo(...project(i,50));
    ctx.moveTo(...project(-30,i));ctx.lineTo(...project(20,i));
  }
  ctx.stroke();
  outline(data.prior,"#636e70");outline(data.road,"#8c9699");outline(data.island,"#344e43");
  if(mode!=="before"){
    for(const f of faces){
      if(focus && (Math.abs(f.x-cx)>5||Math.abs(f.y-cy)>5))continue;
      triangle(f,shade(f,mode));
    }
    if(selected)triangle(selected,shade(selected,mode),true);
    if(!focus){
      const [x,y]=project(-9.8,2.35);
      ctx.strokeStyle="#ff8565";ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,8,0,2*Math.PI);ctx.stroke();
    }
  }
  ctx.font="600 12px system-ui";ctx.fillStyle="#f9efdb";ctx.textAlign="left";
  const span=focus ? 0.5 : 5;
  ctx.lineWidth=2;ctx.strokeStyle="#f9efdb";
  ctx.beginPath();ctx.moveTo(18,24);ctx.lineTo(18,29);ctx.lineTo(18+span*scale,29);ctx.lineTo(18+span*scale,24);ctx.stroke();
  ctx.fillText(span+" m",18,19);
  if(!focus){
    const tag=(u,v,text)=>{
      const [x,y]=project(u,v);
      ctx.fillStyle="#102023ee";ctx.fillRect(x-6,y-14,ctx.measureText(text).width+12,21);
      ctx.fillStyle="#efe7d5";ctx.fillText(text,x,y);
    };
    tag(-4.1,40,"44 m limit");tag(3.3,13,"Earlier apron");tag(-23,9,"Left turn");
    tag(-8.4,-5.35,"Timed road →");
  }else{
    ctx.textAlign="right";ctx.fillStyle="#f2e9d4";ctx.fillText("Inner verge · detail",w-15,22);
  }
}
function describe(f){
  scene.selected=f;
  const [e,n]=coordinates(data,f);
  $("name").textContent=roles[f.role][0];
  const id=conflicts.indexOf(f);
  $("note").textContent=(id<0?"":"Conflict "+(id+1)+" of "+conflicts.length+". ")+detail[f.role];
  $("error").textContent=f.error===null?"No coverage":(f.error/10).toFixed(1)+" cm";
  $("reach").textContent=f.reach>1000?(f.reach/1000).toFixed(2)+" m":(f.reach/10).toFixed(1)+" cm";
  $("east").textContent=e.toFixed(2)+" m";$("north").textContent=n.toFixed(2)+" m";
  draw();
}
function mode(key){
  scene.mode=key;
  for(const b of document.querySelectorAll("[data-mode]"))b.setAttribute("aria-pressed",String(key===b.dataset.mode));
  const entries=key==="mobile"?[["Agrees","#78ccef"],["No coverage","#404e55"],["Disagrees","#ff7057"]]:
    key==="before"?[["Timed road","#8c9699"],["Earlier apron","#636e70"]]:
    [["Supported","#55c5ae"],["Reviewed exception","#d2bf7e"],["Held","#ac799c"],["Disagrees","#ff7057"]];
  $("key").replaceChildren(...entries.map(([name,color])=>{
    const s=document.createElement("span");s.textContent=name;s.style.setProperty("--swatch",color);return s;
  }));
  if(key==="before"){
    scene.focus=false;
    scene.selected=null;
    $("name").textContent="Earlier apron";
    $("note").textContent="The original road and apron are shown in grey. Switch layers to inspect the new paving or step through the scan conflicts.";
    for(const id of ["error","reach","east","north"])$(id).textContent="—";
  }else if(!scene.selected && conflicts.length){
    describe(conflicts[0]);
    return;
  }
  draw();
}
function stepConflict(by){
  const i=conflicts.indexOf(scene.selected);
  scene.index=i<0?0:(i+by+conflicts.length)%conflicts.length;
  scene.focus=true;
  if(scene.mode==="before")mode("mobile");
  describe(conflicts[scene.index]);
}
async function start(){
  const response=await fetch("generated/projects/skyline/access.json",{cache:"no-store"});
  if(!response.ok)throw Error();
  data=await response.json();faces=unpack(data);conflicts=faces.filter(f=>f.code===2);
  $("area").textContent=data.sections.reduce((v,s)=>v+s.area,0).toFixed(1)+" m²";
  $("held").textContent=faces.filter(f=>!f.added).length;
  $("conflict").textContent=conflicts.length;
  $("status").textContent=faces.filter(f=>f.code!==0).length.toLocaleString("en-US")+" of "+faces.length.toLocaleString("en-US")+" triangles have mobile readings at every probe. The map shows display paving only.";
  for(const b of document.querySelectorAll("[data-mode]"))b.onclick=()=>mode(b.dataset.mode);
  $("previous").onclick=()=>stepConflict(-1);$("next").onclick=()=>stepConflict(1);
  $("overview").onclick=()=>{scene.focus=false;mode("paving")};
  map.onclick=e=>{
    if(scene.mode==="before")return;
    const xy=unproject(e.offsetX,e.offsetY);
    const found=faces.find(f=>inside(xy,f));
    if(found)describe(found);
    else if(Math.hypot(xy[0]+9.8,xy[1]-2.35)<1.2)stepConflict(0);
  };
  map.onkeydown=e=>{
    if(["ArrowLeft","ArrowRight","Escape"].includes(e.key)){
      e.preventDefault();
      if(e.key==="Escape")$("overview").click();else stepConflict(e.key==="ArrowLeft"?-1:1);
    }
  };
  if(!conflicts.length)throw Error("Missing conflicts");
  mode("paving");
  new ResizeObserver(draw).observe(map);
}
start().catch(()=>{
  $("status").textContent="Access survey unavailable or not registered. Rebuild the local evidence export.";
  for(const b of document.querySelectorAll("button"))b.disabled=true;
});
