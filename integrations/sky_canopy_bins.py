"""Replay the mixed browser dispatch for the actual stage and sweep poses."""

import json

from integrations import sky_canopy as art
from integrations.growth_sites import require

PROBE = """
import {readFileSync} from "node:fs";
import {roots,stations,viewpoint,drive} from "./site/growth-model.mjs";
import {makeBins,selection} from "./site/growth-plants.mjs";
import {canopyIndex} from "./site/sky-canopy.mjs";
const raw=readFileSync(0);
let start=raw.indexOf(10)+1;
const {packets,ranges,bytes,rows}=JSON.parse(raw.subarray(0,start));
function read(n){const p=raw.byteOffset+start;start+=n;return raw.buffer.slice(p,p+n);}
const path=drive(read(bytes)),held=new Map(rows.map(([key,n,a])=>[key,new Set(a)]));
let count=0,observed=new Set(),trips=0,covered=0,near=0,switches=0,aux=0;
const tiles=packets.map(([layer,record])=>{
 const source=layer==="parent"?0:1;
 const offset=count;count+=record.n;
 const data=roots(read(record.size),record,source,false,source?ranges:[]);
 return {data,record,offset};
});
if(start!==raw.length)throw Error("packet read");
const control=makeBins(ranges),study=makeBins(ranges,null,false,canopyIndex);
const views=stations.map(([,m,yaw,pitch])=>({m,yaw,pitch,fov:81}));
for(let m=0;m<13600;m+=50)for(const yaw of [-31,31])views.push({m,yaw,pitch:-7,fov:94});
const main=[];
for(const [view,camera] of views.entries()){
 const c=viewpoint(path,{...camera,height:1.4,lateral:-1.45},1002/564);
 const cells=tiles.filter(t=>{
    const [x,y]=t.record.xy;
    // Entire LOD0 radius plus cell diagonal, irrespective of clip.
    return Math.abs((x+.5)*128-c.eye[0])<=137&&Math.abs((y+.5)*128-c.eye[1])<=137;
 });
 for(const [cast,natural] of [[false,true],[true,true],[false,false]]){
  const n=control.gather(c,cells,cast,natural);
  if(n!==study.gather(c,cells,cast,natural))throw Error("population drift");
  const indices=new Uint32Array(87);
  const base=new Uint32Array(87);
  let changed=0;
  function match(bins,id,k,r,i){
    const b=bins[id],j=k[id]++*16;
    for(let p=0;p<16;p++)if(b.data[j+p]!==r[i+p])throw Error("mixed row moved");
  }
  for(const {data,record,offset} of cells){
   for(let i=0;i<data.length;i+=16){
    const b=selection(c,data,i,cast,ranges,natural);
    if(b<0)continue;
    match(control.bins,b,base,data,i);
    const close=natural&&!cast&&b>=51&&b<=66&&b%3===0;
    const which=close&&!held.get(record.file).has(i/16)?81+b/3-17:b;
    match(study.bins,which,indices,data,i);
    if(close)near++;
    if(which!==b){changed++;observed.add(offset+i/16);}
   }
  }
  if(study.bins.some((bin,i)=>indices[i]!==bin.count))throw Error("stray model");
  if(cast||!natural){
   if(changed)throw Error("non-main substitutions");
   aux+=n;
  }else{
   if(view<18)main.push(changed);
   switches+=changed;covered+=n;
   trips+=study.bins.filter(b=>b.count).length-control.bins.filter(b=>b.count).length;
  }
 }
}
console.log(JSON.stringify({cameras:views.length,roots:count,near,switches,observed:observed.size,aux,covered,
additionalBins:trips,stationChanges:main}));
"""


def audit(fine_rows=None):
    data = art.registry()
    art.readback(data)
    doc, packets, rows = data
    route = art.guard.packet(doc["drive"])
    meta = {
        "packets": packets,
        "ranges": doc["proposal"]["ranges"],
        "bytes": len(route),
        "rows": json.loads(art.kit.checked(art.HOME / "rows.json", art.LEDGER)),
    }
    program = PROBE
    if fine_rows is not None:
        meta["rows"] = fine_rows
        program = program.replace(
            'import {canopyIndex} from "./site/sky-canopy.mjs";',
            'import {canopyFineIndex as canopyIndex} from "./site/sky-canopy-fine.mjs";',
        )
    report = json.loads(
        art.node(program, json.dumps(meta).encode() + b"\n" + route + rows.tobytes())
    )
    require(
        report["cameras"] == 562
        and report["roots"] == len(rows)
        and report["stationChanges"][6] > 0,
        "No matched dispatch",
    )
    (
        art.HOME / ("fine-bins.json" if fine_rows is not None else "bins.json")
    ).write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    print(audit())
