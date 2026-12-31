// Optional long fade on 192 existing Skyline proposal trees.
// Only the proposed colour pass is decorated. Keep contacts, shadows, the
// stream, other layers and original source buffers untouched.
import {matching} from "./art-stream.mjs";
import {check,root,packet,roots,rootBounds,packInfo,sideDistance} from "./growth-model.mjs";

export const returnDigest="250b6170733c494e8aa1d6d7eaf6ee0c1daef4c38b8d98f1b617c5baaff60cbf";
const original=13, fade=Object.freeze([1700,2140]);
const same=(a,b)=>Array.isArray(a)&&a.length===2&&a[0]===b[0]&&a[1]===b[1];

export function checkReturn(meta,doc){
  check(doc?.version===1&&meta.id==="bceeb93f22d4a11d"&&doc.control===meta.id&&
    meta.frame===doc.frame&&doc.mesh===meta.mesh&&doc.count===192&&
    same(doc.fade,fade)&&same(doc.prior,[800,1100])&&
    same(meta.proposal?.ranges?.[original],doc.prior)&&
    doc.guards?.eyes===69960&&doc.guards.water===30649&&doc.guards.replay===93&&doc.guards.clearance===.28&&
    doc.packet?.size===192*36&&doc.packet.compressed===true&&doc.packet.bytes===5026&&
    doc.packet.file==="50454b75522c0e330c0c7185e22c3daa68ec63bc7a9a5b59b4d4d0dd974f49b6.bin"&&
    doc.cells?.length===13,"Invalid return study");
  const cells=new Map(meta.proposal.cells.filter(c=>c.trees).map(c=>[c.file,c]));
  let count=0;
  for(const {file,xy,n,rows} of doc.cells){
    const record=cells.get(file);
    check(record?.n===n&&n>0&&record.size===36*n&&record.reach>=doc.prior[1]&&same(xy,record.xy)&&
      Array.isArray(rows)&&rows.length>0&&rows.every((x,i)=>Number.isInteger(x)&&x>=0&&x<n&&(!i||x>rows[i-1])),
      "Changed or duplicate return tree");
    count+=rows.length;
    cells.delete(file);
  }
  check(count===doc.count,"Incomplete return trial");
}

// The fallback is decoded with the original row fields first. Both paths
// retain the old identifiers for canopy eligibility and wind holds.
function prepare(meta,doc,raw,offset){
  check(raw.byteLength===doc.count*36,"Wrong return stride");
  const templates=new Map();
  let start=0,bytes=0;
  for(const cell of doc.cells){
    const record=meta.proposal.cells.find(r=>r.trees&&r.file===cell.file);
    const sourceRows=Uint32Array.from(cell.rows),n=sourceRows.length,end=start+n*36;
    const data=roots(raw.slice(start,end),{...record,n},1,!!meta.hedges,meta.proposal.ranges,!!meta.mats);
    for(let j=15;j<data.length;j+=16){
      check(data[j]===original,"Changed return fade");
      data[j]=offset;
    }
    const box=packInfo(record),bounds=rootBounds(data);
    templates.set(cell.file,{data,sourceRows,record,box,bounds,layer:2,dist:Infinity});
    bytes+=data.byteLength+bounds.radii.byteLength+sourceRows.byteLength;
    start=end;
  }
  return {templates,bytes};
}

function copyActive(tile,small){
  check(tile.record.n===small.record.n&&tile.data.length===tile.record.n*16&&!tile.sourceRows,
    "Changed return source length");
  const clone=tile.data.slice();
  for(const [row,index] of small.sourceRows.entries()){
    const dst=index*16,src=row*16;
    for(let i=0;i<15;i++)
      check(clone[dst+i]===small.data[src+i],"Changed return transform");
    check(clone[dst+15]===original,"Changed active return tier");
    clone[dst+15]=small.data[src+15];
  }
  return clone;
}

export function returnStudy(meta,offset){
  check(Number.isInteger(offset)&&offset>=(meta.proposal?.ranges?.length||0)+(meta.habitat?.ranges?.length||0)
    &&offset<64,"Return fade needs an unused range");
  let ready,pending,clones=new Map(),bytes=0;
  async function init(){
    const response=await fetch(root+"lab-return.json",{cache:"no-store"});
    check(response.ok,"Missing return study");
    const bytes=await response.arrayBuffer();
    await matching(bytes,returnDigest,"return");
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    checkReturn(meta,doc);
    ready=prepare(meta,doc,await packet(doc.packet),offset);
    return doc.packet.bytes;
  }
  async function load(){
    if(ready)return 0;
    if(pending){await pending;return 0}
    pending=init();
    try{return await pending}finally{pending=null}
  }
  function tiles(eye,active){
    check(ready&&Number.isFinite(eye[0]+eye[1]),"Return not ready");
    const next=new Map(),result=[];
    let used=0;
    for(const tile of active){
      const file=tile.record.file,small=ready.templates.get(file);
      if(!small){result.push(tile);continue}
      check(!next.has(file),"Duplicate active return packet");
      const cached=clones.get(file);
      const data=cached?.source===tile.data?cached.copy:copyActive(tile,small);
      next.set(file,{source:tile.data,copy:data});
      used+=data.byteLength;
      result.push({...tile,data});
    }
    // Ownership depends only on presence in this draw. A camera moving
    // across the stream radius never draws two owners or crosses alpha zero.
    for(const [file,tile] of ready.templates){
      if(next.has(file))continue;
      const dist=sideDistance(eye[0],eye[1],tile.box);
      if(dist<=fade[1])result.push({...tile,dist});
    }
    clones=next;
    bytes=used;
    return result;
  }
  return {fade,load,tiles,get resident(){return bytes+(ready?.bytes||0)}};
}
