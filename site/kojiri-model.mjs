import {camera, clamp} from "./stage-model.mjs";

export function station(path,guide) {
  let i=1;
  while(i<path.length-1 && path[i][7]<guide) i++;
  const a=path[i-1], b=path[i];
  if(!Number.isFinite(guide)||guide<a[7]||guide>b[7]) throw Error("Camera outside reviewed guide");
  return a[0]+(b[0]-a[0])*(guide-a[7])/(b[7]-a[7]);
}

export function register(data,stage,sha) {
  const {gate,path,rows,reference,protect:[lo,edge]}=data;
  if(gate.type!=="touge/lake-opening/1" || gate.index!==sha ||
      gate.archive!=="b"+stage.archive || gate.frame!==stage.frame || stage.axes!=="ENU" ||
      stage.project!=="skyline" || stage.cover.length || gate.origin.some((x,i)=>x!==stage.origin[i]) ||
      gate.views.length<4 || !gate.pass || gate.review || gate.blocked || rows.length!==1)
    throw Error("Use the matching dry Skyline archive and checked planting proposal.");
  if(!path.every((r,i)=>r.length>=8 && r.every(Number.isFinite) &&
     (!i || r[0]>path[i-1][0] && r[7]>path[i-1][7])) || path[0][7]>lo-8)
    throw Error("Disconnected road guide");
  const lens=gate.lens;
  if(lens.fov!==81||lens.yaw!==-70||lens.pitch!==-12||lens.width!==1920||lens.height!==1080)
    throw Error("Different driver view");
  for(const [role,height,lateral] of [["right",1.32,.45],["high",1.5,0]]){
    if(!gate.views.some(v=>v.role===role && v.height===height && v.lateral===lateral &&
      v.guide===edge && v.pixels>0 && v.padded===0 && v.losses.every(k=>k===0)))
      throw Error("Missing edge sightline");
  }
  const samples=gate.views.filter(v=>["motion","reference","band"].includes(v.role)).sort((a,b)=>a.guide-b.guide);
  if(!samples.every((v,i)=>v.guide===lo+i && v.lateral===0 && v.height===1.4 &&
     v.losses.length===4 && v.losses.every(k=>Number.isInteger(k)&&k>=0&&k<=v.pixels*.05) &&
     (v.guide>edge || !v.padded && v.losses.every(k=>!k))) ||
     !samples.some(v=>v.guide===reference && v.role==="reference" && v.pixels>0) ||
     samples.at(-1).guide<=edge || path.at(-1)[7]<samples.at(-1).guide+8)
    throw Error("Incomplete water visibility trace");
  for(const v of gate.views) {
    const pos=station(path,v.guide);
    const eye=camera(path,pos,{...lens,height:v.height,lateral:v.lateral});
    if(Math.abs(pos-v.stripe)>.00001 ||
       ["eye","forward","up","right"].some(k=>eye[k].some((x,i)=>Math.abs(x-v[k][i])>.00001)))
      throw Error("The reported eye differs from the driving camera.");
  }
  const {en,seat,top,radius,proxy}=rows[0], h=top-seat;
  if(![...en,seat,top,proxy,radius].every(Number.isFinite)||en.length!==2 || h<5.6 || h>13.261 ||
      Math.abs(radius-(Math.hypot(2.71,2.31)*h/10.2+.02))>1e-6 ||
      Math.abs(proxy-Math.min(2.75,.3*h))>1e-6)
    throw Error("Invalid proposed crown dimensions");
  const tree=[...en,seat].map((v,i)=>v-stage.origin[i]);
  tree.push(h,proxy);
  return {samples,lo,hi:samples.at(-1).guide,edge,lens,tree,reference};
}

export function settings({lo,hi,reference},query){
  const q=new URLSearchParams(query);
  const number=(k,x,min,max)=>q.has(k)&&q.get(k).trim()&&Number.isFinite(+q.get(k))
    ?clamp(+q.get(k),min,max):x;
  const forward=q.get("view")==="road",m=number("m",reference,lo,hi);
  return {m,split:number("split",recommended(m,forward),0,1),
    follow:!q.has("split")&&!forward,forward,speed:number("speed",3,1,14)};
}

// Keep the left edge of the comparison ahead of the passing crown.
// An explicit drag or a saved split takes precedence.
export function recommended(m,forward) {
  return forward?0:clamp(.70-.022*(m-4974),.09,.74);
}

export function trialCamera(data,state) {
  const {lens}=data.gate;
  return {distance:station(data.path,state.m),height:1.4,lateral:0,fov:lens.fov,
    pitch:state.forward?-6:lens.pitch,yaw:state.forward?0:lens.yaw,trees:true,rail:true,
    grade:[1,1,1,0],amber:false,split:state.split,trial:0};
}
