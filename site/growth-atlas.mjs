// Display verified counts per road interval, never a raster estimate of vegetation area.
const pin={
  frame:"a4d5ebe7fbf8424ccc68",
  mesh:"6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2",
  ticket:"4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a",
  supplement:"ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a",
};
const copy=[
  "A gap means no low plant reaches the point, even at its widest. This includes simplified shapes for stock foliage.",
  "A vertical ray missed every custom grass blade, mat and hedge above the point. Stock foliage is excluded.",
  "No sampled driver view placed a custom blade in front of this point. This counts hidden ground separately from rooted plants."
];
const name=["Detailed 4.201","Main proposal","With optional thickets"];
const fields="timeBinIndex,side,bandIndex,samples,referenceSeen,baseNoReach,strictNoReach,optNoReach,baseNoMask,strictNoMask,optNoMask,baseNoBlade,strictNoBlade,optNoBlade,civilHold,heldSight,noSurvey,heldHollow,heldCut,signalLow,signalMid,signalHigh";
const $=id=>document.getElementById(id);
const bounded=(x,n)=>Math.max(0,Math.min(n-1,x));
const fmt=n=>n.toLocaleString("en-US");
const pct=(n,d)=>d?(100*n/d).toFixed(1)+"%":"—";
const metres=m=>(m/1000).toFixed(3);
const ratio=(r,k)=>r[4]?r[k]/r[4]:null;
const colours=[[22,103,89],[116,176,140],[234,223,165],[233,165,84],[172,52,33]];
export const bandRow=(side,band)=>side?5+band:4-band;

export function prepare(doc){
  if(doc.id!=="skyline-growth-atlas-v1"||doc.fields?.join()!==fields||!Object.entries(pin).every(([k,v])=>doc[k]===v)||doc.bin!==50||
    doc.length!==13596.883||doc.offsets?.join()!=="0,1,4,8,16,32")throw Error("Different scene");
  const n=Math.ceil(doc.length/doc.bin);
  const table=new Map();
  for(const r of doc.rows){
    const [i,s,b,count,supported]=r;
    if(r.length!==22||!r.every(x=>Number.isSafeInteger(x)&&x>=0)||i>=n||s>1||b>4||supported>count||
      r.slice(5,14).some(x=>x>supported)||r.slice(14).some(x=>x>count))throw Error("Bad coverage counts");
    const key=10*i+bandRow(s,b);
    if(table.has(key))throw Error("Repeated strip");
    table.set(key,r);
  }
  if(table.size!==10*n)throw Error("Missing stretch");
  return {table,n,length:doc.length,rows:doc.rows,offsets:doc.offsets};
}

export function best(rows,column,gain=false){
  // Rank by affected point count, so one empty point cannot outrank a long gap.
  let max=-Infinity,winner;
  for(const row of rows){
    if(!row[4])continue;
    const score=gain? row[column-(column-5)%3]-row[column] : row[column];
    if(score>max){max=score;winner=row}
  }
  return winner;
}
export function link(row,trial){
  const [i,side,b]=row;
  const yaw=[12,18,24,34,55][b]*(side?1:-1);
  return "growth.html?m="+(i*50+7)+"&yaw="+yaw+"&pitch="+(-10+b)+"&mode=split&woods=1&fields=1&paving=1"+
    (trial===2?"&habitat=thickets":"");
}
export function colour(value){
  const t=4*value,k=Math.min(3,Math.floor(t));
  return "rgb("+colours[k].map((v,j)=>Math.round(v+(t-k)*(colours[k+1][j]-v))).join(",")+")";
}

function display(data){
  const {table,n,rows,offsets}=data;
  const canvas=$("map");
  let selection=table.get(10*166+2),x0,dx,plots,line;
  const fromHash=location.hash.slice(1).split("-").map(Number);
  if(fromHash.length===5&&fromHash.every(Number.isSafeInteger)){
    const [i,s,b,m,q]=fromHash;
    if(i>=0&&i<n&&s>=0&&s<=1&&b>=0&&b<=4&&m>=0&&m<=2&&[1,2].includes(q)){
      selection=table.get(10*i+bandRow(s,b));$("measure").value=m;$("revision").value=q;
    }
  }
  for(let i=0;i<5;i++)$("band").add(new Option(offsets[i]+"–"+offsets[i+1]+" m out",i));
  const total=rows.reduce((a,r)=>a.map((v,i)=>v+r[i]),Array(22).fill(0));
  const column=()=>5+3*Number($("measure").value);
  const proposal=()=>Number($("revision").value);
  const compare=()=>column()+proposal();
  const chart=()=>{
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    const dpi=Math.min(3,window.devicePixelRatio||1);
    canvas.width=Math.round(w*dpi);canvas.height=Math.round(h*dpi);
    const c=canvas.getContext("2d");
    c.scale(dpi,dpi);
    x0=w<570?37:56;
    dx=(w-x0-3)/n;
    line=(h-98)/20;
    plots=[19,h/2+15];
    c.font="600 11px Segoe UI, sans-serif";
    c.textBaseline="middle";
    // Each side uses the same five distance bands. There is no smoothing between bins.
    const rowY=(y,j)=>y+j*line+(j>=5?6:0);
    for(const [p,y] of plots.entries()){
      c.fillStyle="#183c32";c.textAlign="left";
      c.fillText(p?name[proposal()]:name[0],x0,y-11);
      c.fillStyle="#697d73";c.textAlign="right";
      c.fillText("LEFT",x0-6,y+line*2.5);
      c.fillText("RIGHT",x0-6,y+line*7.5+6);
      c.fillStyle="#dce1db";c.fillRect(x0,y,dx*n,10*line+6);
      for(let x=x0+1;x<x0+dx*n;x+=5){
        c.fillStyle="#c5d0c8";c.fillRect(x,y,1,10*line+6);
      }
      c.fillStyle="#053e32";c.fillRect(x0,y+line*5+1,dx*n,4);
      for(const r of rows){
        const val=ratio(r,p?compare():column());
        if(val===null)continue;
        const x=x0+r[0]*dx;
        c.fillStyle=colour(val);
        c.fillRect(x,rowY(y,bandRow(r[1],r[2])),dx+.25,line+.3);
      }
      c.textAlign="center";
      for(let m=0;m<=13000;m+=w<650?4000:2000){
        const x=x0+dx*m/50;
        c.fillStyle="#fefcf799";c.fillRect(x,y,.8,10*line+6);
        c.fillStyle="#4b645b";c.fillText(m?m/1000+" km":"0",x,y+line*10+18);
      }
      const [i,s,b]=selection,xx=x0+dx*i,yy=rowY(y,bandRow(s,b));
      c.strokeStyle="#132e24";c.lineWidth=1.7;c.strokeRect(xx,y-1,Math.max(1,dx),line*10+8);
      c.fillStyle="white";c.strokeStyle="#152e29";c.lineWidth=2;
      c.beginPath();c.arc(xx+dx/2,yy+line/2,5,0,2*Math.PI);c.fill();c.stroke();
    }
  };
  function render(next=selection){
    selection=next;
    const [i,s,b,all,count]=selection, k=column(), q=proposal(), l=k+q;
    $("side").value=s;$("band").value=b;
    $("old").textContent=pct(total[k],total[4]);
    $("now").textContent=pct(total[l],total[4]);
    $("tag").textContent=name[q];
    $("scope").textContent=fmt(total[4])+" matched points · Both sides";
    $("intro").textContent=copy[(k-5)/3];
    $("at").textContent=metres(i*50)+"–"+metres(Math.min(data.length,i*50+50))+" km";
    $("open").href=link(next,q);
    $("prev").disabled=i===0;$("next").disabled=i===n-1;
    $("meter").innerHTML=count?[0,q].map(j=>'<div class="label"><span>'+name[j]+'</span><b>'+next[k+j]+' / '+count+'</b></div><div class="track"><span style="width:'+pct(next[k+j],count)+'"></span></div>').join(""):"<p>No visible reference points in this strip. Compare the neighbouring bands.</p>";
    const delta=next[k]-next[l];
    $("difference").textContent=!count?"":!delta?"Unchanged on this measure.":Math.abs(delta)+(delta>0?" fewer":" more")+" gap sample"+(Math.abs(delta)===1?"":"s")+" than Detailed.";
    const holds=["civil reserve","protected view","survey unknown","start hollow","cut hold"];
    const ranked=holds.map((label,index)=>[label,next[index+14]]).filter(([,v])=>v).sort((a,b)=>b[1]-a[1]);
    $("detail").innerHTML='<p>Out of <b>'+all+'</b> sample points, '+count+' are in the visible reference.</p><p>'+
      (ranked.length?ranked.map(([t,v])=>'<b>'+v+'</b> '+t).join(" · "):"No recorded holds in these five categories.")+
      '</p><p>Laser returns · '+next[19]+' low · '+next[20]+' middle · '+next[21]+' high. Counts can overlap.</p>';
    const hash=[i,s,b,(k-5)/3,q].join("-");
    if(location.hash!=="#"+hash)history.replaceState(null,"","#"+hash);
    chart();
  }
  const move=(d,r=0)=>render(table.get(bounded(selection[0]+d,n)*10+bounded(bandRow(selection[1],selection[2])+r,10)));
  const pick=e=>{
    const box=canvas.getBoundingClientRect();
    const col=bounded(Math.floor((e.clientX-box.left-x0)/dx),n);
    const t=e.clientY-box.top;
    const offset=t-plots[t>=box.height*.5?1:0];
    const row=bounded(Math.floor((offset-(offset>line*5+3?6:0))/line),10);
    render(table.get(10*col+row));
  };
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pick(e)};
  let pending;
  canvas.onpointermove=e=>{
    if(!canvas.hasPointerCapture(e.pointerId))return;
    cancelAnimationFrame(pending);
    pending=requestAnimationFrame(()=>pick(e));
  };
  canvas.onkeydown=e=>{
    const command={ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]}[e.key];
    if(command){e.preventDefault();move(...command)}
  };
  $("prev").onclick=()=>move(-1);$("next").onclick=()=>move(1);
  $("side").onchange=$("band").onchange=()=>render(table.get(selection[0]*10+bandRow(+$("side").value,+$("band").value)));
  $("measure").onchange=$("revision").onchange=()=>render();
  $("worst").onclick=()=>render(best(rows,compare()));
  $("gain").onclick=()=>render(best(rows,compare(),true));
  $("study").hidden=false;
  render();
  new ResizeObserver(chart).observe(canvas);
}

if(typeof document!=="undefined" && $("study")){
  fetch("generated/projects/skyline/growth/atlas.json",{cache:"no-store"}).then(res=>res.json()).then(prepare).then(display).catch(error=>{
    $("intro").textContent="This private survey comparison needs matching Skyline preview data. Rebuild with python -m scripts.growth_preview --build.";
    console.error(error);
  });
}
