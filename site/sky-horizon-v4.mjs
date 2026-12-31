// Optional V4. Keep all prior selected triangles and look ahead on new requests.
// The current view is exact. The cached near origin controls only the hand-off.
import {planes,visible} from "./art-pass-model.mjs";
import {check} from "./growth-model.mjs";
import {createHorizon,horizonV2Digest,horizonV3Digest,registerHorizonV3} from "./sky-horizon.mjs";

export const horizonV4Digest="bcf67fdd911e9f8d2c732afd420759ffa43fc0d7a5abc4199853b44817f089ba";

export function registerHorizonV4(meta,doc){
  check(doc.schema===4&&doc.predecessor===horizonV3Digest&&doc.depth===horizonV2Digest&&
    doc.curtains===2993&&doc.rays===71,"Unregistered horizon coverage study");
  const reg=registerHorizonV3(meta,{...doc,schema:3,predecessor:doc.depth});
  for(const row of reg.rows){
    const b=row.source.box;
    check(b.length===6&&b.every(Number.isFinite)&&row.parts.every(p=>
      p.length===9&&[0,1,2].every(i=>b[i]<=p[i+3]&&p[i+3]<=p[i+6]&&p[i+6]<=b[i+3])),
      "Horizon source does not enclose its sections");
    row.extent=[0,0,...b];
  }
  return reg;
}

// Inflate each half angle by 24 degrees. Each unnormalised plane has a further
// 16 metre margin. Test the unexpanded clip explicitly too, even at high FOV.
function padded(view){
  const widen=t=>Math.tan(Math.min(89*Math.PI/180,Math.atan(t)+24*Math.PI/180));
  const q=planes(view,widen(view.tx),widen(view.ty));
  for(const p of q)p[3]+=16*Math.hypot(p[0],p[1],p[2]);
  return q;
}

export function horizonPrewarm(reg,ids,view,owned,running,enabled=true){
  if(!view)return {draw:ids,urgent:new Set(ids)};
  const wide=enabled?padded(view):null;
  const draw=[],urgent=new Set();
  for(const id of ids){
    const box=reg.rows[id].extent;
    const now=visible(box,view.clip);
    if(now)urgent.add(id);
    if(now||!wide||owned.has(id)||running.has(id)||visible(box,wide))draw.push(id);
  }
  return {draw,urgent};
}

export function horizonV4(gl,meta,notify,fail,{prewarm=true}={}){
  const select=(reg,ids,view,owned,running)=>horizonPrewarm(reg,ids,view,owned,running,prewarm);
  return createHorizon(gl,notify,fail,meta,"lab-horizon-v4.json",horizonV4Digest,registerHorizonV4,select);
}
