// Independent additions. The original plants stay in their existing arrays.
// A sector has one packet subdivided into V9 cells for draw-time culling.
import {root,packet,roots,rootBounds,check,sideDistance,packInfo} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";

export const sectorDigest="98689e44913e6617623582d92eb5ec237f0dd14020e844a06d8317b8a1911080";
export function checkSectors(doc,meta){
  check(doc.version===1&&doc.parent==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    meta.id==="bceeb93f22d4a11d"&&doc.frame===meta.frame&&doc.sections.length>0&&
    doc.clearance?.to_existing>=.14&&doc.clearance.among_proposals>=.14,"Unregistered roadside sections");
  const names=new Set();
  let n=0;
  for(const row of doc.sections){
    check(/^[a-f]$/.test(row.name)&&!names.has(row.name)&&row.total>0&&row.total*36===row.data.size&&
      row.cells.every(p=>p.length===3&&p.every(Number.isInteger)&&p[2]>0)&&
      row.cells.reduce((t,p)=>t+p[2],0)===row.total,"Invalid sector layout");
    n+=row.total;names.add(row.name);
  }
  check(n===doc.total,"Missing sector rows");
}
export function sectors(meta){
  let index=null,resident=0;
  async function load(){
    if(index)return 0;
    const reply=await fetch(root+"lab-sectors.json",{cache:"no-store"});
    check(reply.ok,"Missing local section study.");
    const bytes=await reply.arrayBuffer();
    await matching(bytes,sectorDigest,"Roadside sections");
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    checkSectors(doc,meta);
    const temp=[];
    let cost=bytes.byteLength,memory=0;
    for(const row of doc.sections){
      const raw=await packet(row.data);
      let start=0;
      for(const [x,y,n] of row.cells){
        const record={xy:[x,y],n,file:row.data.file,trees:false};
        const data=roots(raw.slice(start,start+n*36),record,1,true,[],true);
        const bounds=rootBounds(data);
        for(let i=0;i<data.length;i+=16){
          const model=data[i+13];
          const permitted=(model>=24&&model<=28)||(row.name==="c"&&(model===0||model===2));
          check(Math.floor(data[i]/128)===x&&Math.floor(data[i+1]/128)===y&&permitted,"Mismatched sector cell");
        }
        memory+=data.byteLength+bounds.radii.byteLength;
        temp.push({record,data,bounds,box:packInfo(record)});
        start+=n*36;
      }
      cost+=row.data.bytes;
    }
    index=temp;resident=memory;
    return cost;
  }
  function at(eye){
    check(index,"Missing section packet");
    const rows=[];
    for(const tile of index){
      tile.dist=sideDistance(eye[0],eye[1],tile.box);
      if(tile.dist<=285)rows.push(tile);
    }
    return rows;
  }
  return {load,at,get resident(){return resident}};
}
