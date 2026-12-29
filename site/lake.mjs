const metrics=["ground","built","visible","front"];
const $=id=>document.getElementById(id);
const metres=n=>Math.round(n).toLocaleString("en-US")+" m";
export function matches(data,index){
  return index?.project==="skyline"&&data?.project===index.project&&
    Number.isInteger(index.archive)&&index.archive>0&&index.archive<=9999&&
    data.archive===index.archive&&data.frame===index.frame&&
    /^[a-f0-9]{64}$/.test(data.report)&&data.report===index.hashes?.report&&
    Number.isInteger(data.targets)&&data.targets>0&&Array.isArray(data.rows)&&
    data.rows.length>1&&data.rows.every((r,i)=>
      r&&Number.isFinite(r.guide)&&r.guide>=0&&Number.isFinite(r.distance)&&
      (!i||r.guide>data.rows[i-1].guide)&&
      (!r.visible||(Number.isFinite(r.yaw)&&Math.abs(r.yaw)<=180))&&
      metrics.every((k,j)=>Number.isInteger(r[k])&&r[k]>=0&&
        r[k]<=(j?r[metrics[j-1]]:data.targets)));
}

// Choose distinct openings. Favour the forward lens first, then broad side views.
export function highlights(rows){
  const selected=[];
  for(const k of ["front","visible"]){
    const rank=rows.map((r,i)=>i).filter(i=>rows[i][k]>0)
      .sort((a,b)=>rows[b][k]-rows[a][k]);
    for(const i of rank){
      if(selected.length>=(k==="front"?3:6))break;
      if(selected.every(h=>Math.abs(rows[h.i].guide-rows[i].guide)>(k===h.metric?500:200)))
        selected.push({i,metric:k,mode:k==="front"?"front":"lake"});
    }
  }
  return selected.sort((a,b)=>a.i-b.i);
}

export function link(row,number,turn){
  const params=new URLSearchParams({project:"skyline",vs:number,layer:"reference",
    m:row.guide.toFixed(3),map:"0",clear:"1",yaw:turn?row.yaw:0,pitch:turn?0:-6});
  return "pass.html?"+params;
}

function draw(data){
  const {rows,targets,archive}=data;
  const x=i=>1400*rows[i].guide/rows.at(-1).guide;
  const height=250/Math.max(1,...rows.map(r=>r.ground));
  const best=highlights(rows);
  let index=best.find(h=>h.mode==="front"&&rows[h.i].front===Math.max(...rows.map(r=>r.front)))?.i??best[0]?.i??0;
  let turn=!rows[index].front;
  $("ticks").innerHTML=Array.from({length:13},(_,i)=>'<line x1="'+100*(i+1)+'" x2="'+100*(i+1)+'" y1="0" y2="250"/>').join("");
  metrics.forEach((k,j)=>{
    const path=rows.map((r,i)=>"L"+x(i).toFixed(2)+","+(250-height*r[k]).toFixed(2)).join("");
    $(["terrain","built","trees","ahead"][j]).setAttribute("d","M0,250"+path+"L1400,250Z");
  });
  $("archive").textContent="Build "+archive+" · local preview";
  $("summary").textContent=rows.filter(r=>r.front>0).length.toLocaleString("en-US")+" of "+
    rows.length.toLocaleString("en-US")+" camera positions see water ahead";
  $("method").textContent="We traced rays to "+targets+" points on a "+data.step+
    " m grid across the lake, about every 10 m along the road. The test camera sits 1.4 m high, 1.45 m left of the centre, with an 81° horizontal lens and a 16∶9 frame. Drag along the chart or use the arrow keys. Each peak joins adjacent samples.";
  $("credit").textContent=data.credits.join(" · ");
  const buttons=best.map(({i,mode})=>{
    const button=document.createElement("button"),detail=document.createElement("small");
    button.textContent=metres(rows[i].guide);
    detail.textContent=mode==="front"?"Ahead":"Side view";
    button.append(detail);
    button.onclick=()=>show(i,mode==="lake");
    $("jumps").append(button);
    return button;
  });
  function show(i,side){
    index=i;
    const row=rows[i];
    turn=side&&Boolean(row.visible);
    $("scrub").value=String(i);
    $("scrub").setAttribute("aria-valuetext",metres(row.guide));
    $("cursor").setAttribute("x1",x(i));
    $("cursor").setAttribute("x2",x(i));
    $("station").textContent=metres(row.guide)+" from Nagao";
    $("angle").textContent=row.visible ?
      "Centre of open rays · "+Math.abs(row.yaw)+"° "+(row.yaw<0?"left":"right")+
      " · "+(row.front?"Water ahead":"Outside forward view") :
      row.built?"Screened by vegetation":row.ground?"Screened by roadside objects":"Screened by the terrain";
    for(const k of metrics)$(k+"Count").textContent=row[k]+" / "+targets;
    $("front").setAttribute("aria-pressed",String(!turn));
    $("lake").setAttribute("aria-pressed",String(turn));
    $("lake").disabled=!row.visible;
    $("scene").href=link(row,archive,turn);
    buttons.forEach((b,n)=>b.setAttribute("aria-pressed",String(best[n].i===i)));
  }
  $("scrub").max=rows.length-1;
  $("scrub").oninput=()=>show(Number($("scrub").value),turn);
  $("front").onclick=()=>show(index,false);
  $("lake").onclick=()=>show(index,true);
  show(index,turn);
  $("loading").hidden=true;
  document.querySelector("main").hidden=false;
}

async function init(){
  const id=new URLSearchParams(location.search).get("b")??"14";
  if(!/^[1-9]\d{0,3}$/.test(id))throw Error("Invalid archive number");
  const load=async path=>{
    const r=await fetch("generated/projects/skyline/"+path,{cache:"no-store"});
    if(!r.ok)throw Error("Missing local lake review or archive for Build "+id);
    return r.json();
  };
  const [data,index]=await Promise.all([load("lake-b"+id+".json"),load("history/b"+id+"/index.json")]);
  if(index.archive!==Number(id)||!matches(data,index))throw Error("Sightlines belong to another archive.");
  draw(data);
}
if(typeof document!=="undefined")init().catch(e=>$("loading").textContent=e.message);
