// Optional experiments with narrow physical and geographic boundaries.
import {root,check,packet,roots,rootBounds,packInfo,sideDistance} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";
import {authoringMesh} from "./growth-plants.mjs";
import {hedgeHolds} from "./sky-bamboo.mjs";
import {sectorDigest} from "./sky-sectors.mjs";

const sectorA="d0fe5d47b449035b7879bfb076cb20cceebb35b790d01265fe51892af8c9bf5c.bin";
const kit="a61268af4f9309cf339c324ea1a798b14b9d480aa9703081dc1faefb2d2ad73e";
const pins={
  "ridge-hedge":"7825a7c6c454e87aeeffa00e2088ba3fd4e79445f0949cea20635d30fca65b69",
  second:"9d9860ffdca6ee4ad0644f90407e579d623b04ba766c70d31dff8a1ff6642842",
  stand:"17b8ead8536cc698e6401f92b3cb1b90313256337f31efb329e58d5cac87eec0",
  terrace:"e3b0230969d3a7ede35487e00a0966efb78bf1f19b07eb8f71b890d2dd76f575",
  bench:"5dc888deb69b5030572867d02d7518709134ea8ca220641c62e6ca63ba94004a",
  "relief-edge":"f07e00ced94dd49b2b1e7c1e0fb35a84221e5754c7b44170297c64e47b8c659a",
  relief:"49b17a5f2b8dd6441432248c0dde3972b54d68be5d5825982c275651b0d7fc58",
  toe:"fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61",
  rubble:"7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e",
  stone:"f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5",
  hollow:"41ebc8f1753052a6607e173da379c63de670b0c37b05ad65cc63b4574aeb4de3",
  crest:"e1a26224bf3c82f473a84d3c8ba6a33ded3e72238579b477d85b44fc877c6dca",
  hakone:"4c435ae218b54d49d86f3d1a684feb3db13f8402f70ec2ff5cf3779e5754ecba",
  plinth:"1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e"
};
async function receipt(name){
  const reply=await fetch(root+"lab-"+name+".json",{cache:"no-store"});
  check(reply.ok,"Missing local "+name+" study");
  const bytes=await reply.arrayBuffer();
  await matching(bytes,pins[name],name);
  return JSON.parse(new TextDecoder().decode(bytes));
}

// Feed makeBins the same row-hold interface used for the original guard.
// All rows outside A keep their own models. Only 24/25 can change within A.
const allRows=Object.freeze({has:()=>true});
export const hakoneHolds=Object.freeze({get:file=>file===sectorA?null:allRows});
export async function ridgeShapes(meta,edge,upload){
  const doc=await receipt("ridge-hedge");
  check(meta.id==="bceeb93f22d4a11d"&&doc.kit==="7699d4e536645745f59616250fb779cc170afe01a42cfc8333f0f8091beedd68",
    "Unregistered ridge shrubs");
  const read=async rec=>JSON.parse(new TextDecoder().decode(await packet(rec)));
  const [meshes,include]=await Promise.all([read(doc.lod),read(doc.include)]);
  const ridgeRows=hedgeHolds(meta,include,6865);
  check(ridgeRows.size===42&&meshes.length===2&&meshes.every(lod=>lod.length===3),"Missing ridge detail");
  for(const [file,rows] of ridgeRows){
    const held=edge.holds.get(file);
    if(held)for(const row of rows)check(!held.has(row),"Protected shrub in the ridge layer");
  }
  return {...edge,ridgeRows,alternate:meshes.flat().map(mesh=>upload(authoringMesh(mesh))),
    bytes:doc.lod.bytes+doc.include.bytes};
}
export async function hakoneShapes(meta,upload){
  const doc=await receipt("hakone");
  check(meta.id==="bceeb93f22d4a11d"&&doc.packet===sectorA&&doc.kit===kit&&doc.sectors===sectorDigest,
    "Unregistered Hakone plants");
  const meshes=JSON.parse(new TextDecoder().decode(await packet(doc.lod)));
  check(meshes.length===2&&meshes.every(lod=>lod.length===3),"Missing Hakone detail");
  const shapes=meshes.flat().map(mesh=>upload(authoringMesh(mesh)));
  return {holds:hakoneHolds,shapes,bytes:doc.lod.bytes};
}

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export function checkWall(meta,doc,toe=false){
  const cells=new Map(meta.terrain.map(row=>[row.id,row]));
  check(doc.control===meta.id&&doc.control==="bceeb93f22d4a11d"&&doc.version===1&&doc.mesh===meta.mesh&&
    doc.frame===meta.frame&&same(meta.origin,doc.origin)&&doc.vertexStride===28&&doc.cell===128&&
    same(doc.cells.map(item=>item.key).sort(),["-1_-10","0_-10"]),"Unmatched wall cells");
  for(const {key,original,slots,cell,group} of doc.cells){
    const base=cells.get(key);
    const layers=toe?(key==="-1_-10"?[1,12,13]:[1,13]):[];
    check(group===(toe?"toe_hypothesis":"plinth_hypothesis")&&same(slots,[...layers,30,32,33])&&base?.file===original+".bin"&&
      cell.id===key&&cell.size===base.size&&same(base.box,cell.box)&&cell.parts.length===base.parts.length&&
      cell.parts.every((part,i)=>slots.includes(part[0])?same(part.slice(0,3),base.parts[i].slice(0,3)):
        same(part,base.parts[i])),"Unexpected wall geometry");
  }
}
const benchPacket="582a60b7598ae74d0ba1a9555d92cc998b871e282f39619c708b518650643cd5.bin";
const benchRows=[7290,7335,...Array.from({length:23},(_,i)=>9391+i),9473,9474,9475,9476,9477];

const extraRows=[9314,9315,9316,9317,9318,9319,9320,9322,9440];
const terraceRows=[...benchRows,...extraRows].sort((a,b)=>a-b);
const terraceParts={1:[13790,49335],12:[9950,28935],13:[1021,2346]};

// Each optional surface carries its own matched vegetation heights.
// The active V9 buffer and its wind, range and seed fields stay immutable.
export function setBenchHeight(data,rows,terrace=false){
  const allowed=terrace?terraceRows:benchRows;
  check(data.length===10505*16&&rows.length===allowed.length,"Wrong bench plant count");
  const copy=data.slice();
  for(const [j,r] of rows.entries()){
    const i=16*r.row;
    check(r.row===allowed[j]&&r.x===data[i]&&r.y===data[i+1]&&r.old===data[i+2]&&
      Math.fround(r.seed/4294967296)===data[i+3]&&[26,28].includes(r.model)&&r.model===data[i+13]&&
      Math.fround(r.z)===r.z&&r.old>r.z&&r.old-r.z<=(terrace&&extraRows.includes(r.row)?.7:.5),"Unexpected shelf anchor");
    copy[i+2]=r.z;
  }
  return copy;
}
function benchLayer(meta,doc,terrace){
  const m=doc.moves;
  check(m?.file===benchPacket&&m.stride===36&&m.count===10505&&same(m.cell,[25,-66])&&
    m.layer==="proposal"&&m.control===meta.id&&m.frame===meta.frame&&m.mesh===meta.mesh&&
    meta.proposal.cells.some(r=>r.file===benchPacket&&same(r.xy,m.cell)&&r.n===m.count),"Unexpected shelf layer");
  const cache=new WeakMap();
  return tiles=>tiles.map(tile=>{
    if(tile.record.file!==benchPacket)return tile;
    if(!cache.has(tile.data)){
      const data=setBenchHeight(tile.data,m.rows,terrace);
      cache.set(tile.data,{data,bounds:rootBounds(data)});
    }
    return {...tile,...cache.get(tile.data)};
  });
}
export function checkStone(meta,doc,split=false,bench=false,terrace=false){
  const base=meta.terrain.find(row=>row.id==="25_-66");
  const {key,cell,original,slots,group}=doc.cells[0];
  const parts=base?.parts.slice(0,-2).map(row=>{
    const [k,vertices,n,...bounds]=row;
    if(terrace&&terraceParts[k])return [k,...terraceParts[k],...bounds];
    if(!split||![1,12].includes(k))return row;
    if(bench)return [k,k===1?12468:7162,k===1?44478:19140,...bounds];
    return [k,vertices+(k===1?2655:965),n+(k===1?10239:3489),...bounds];
  });
  check(doc.cells.length===1&&doc.control===meta.id&&doc.control==="bceeb93f22d4a11d"&&
    doc.version===1&&doc.vertexStride===28&&doc.cell===128&&doc.frame===meta.frame&&
    doc.mesh===meta.mesh&&same(doc.origin,meta.origin)&&group===(terrace?"terrace_hypothesis":bench?"bench_hypothesis":split?"rubble_hypothesis":"stone_hypothesis")&&
    base?.file===original+".bin"&&base.id===key&&cell.id===key&&same(cell.box,base.box)&&
    same(slots,terrace?[1,12,13,30,31,34]:split?[1,12,30,31,34]:[30,31,34])&&same(parts,cell.parts.slice(0,-1))&&
    same(base.parts.slice(-2).map(p=>p.slice(0,3)),[[31,1568,2352],[34,768,1152]])&&
    same(cell.parts.at(-1).slice(0,3),[30,19866,19866]),"Unregistered southern stone trial");
}
export function wallStudy(meta,upload,name="plinth"){
  let valid,waiting,adjust;
  async function load(){
    if(valid)return 0;
    if(waiting){await waiting;return 0}
    waiting=prepare();
    try{return await waiting}finally{waiting=null}
  }
  async function prepare(){
    const doc=await receipt(name);
    if(name==="bench"||name==="terrace"){
      checkStone(meta,doc,true,true,name==="terrace");
      adjust=benchLayer(meta,doc,name==="terrace");
    }else if(name==="stone"||name==="rubble")checkStone(meta,doc,name==="rubble");
    else checkWall(meta,doc,name==="toe");
    const data=await Promise.all(doc.cells.map(({cell})=>packet(cell)));
    const ready=new Map();
    try{
      for(const [i,{cell}] of doc.cells.entries())ready.set(cell.id,upload(data[i],cell));
    }catch(error){
      for(const value of ready.values())value.dispose();
      throw error;
    }
    valid=ready;
    return doc.cells.reduce((sum,row)=>sum+row.cell.bytes,0);
  }
  function replace(tiles){
    check(valid,"Load both wall sections first");
    return tiles.map(tile=>{
      const geo=valid.get(tile.record.id);
      return geo?{...tile,geo}:tile;
    });
  }
  return {load,replace,plants:tiles=>adjust(tiles)};
}

// The surveyed ridge is about 750 m from the opening. Give its trees a
// separate far fade, leaving the existing crown distances untouched.
export function checkCrest(meta,doc,offset){
  check(meta.id==="bceeb93f22d4a11d"&&doc.frame===meta.frame&&
    doc.parent==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    Number.isInteger(offset)&&offset>=0&&offset<64&&same(doc.fade,[880,1020])&&
    doc.cells.every(r=>r.n>0&&r.size===36*r.n&&r.trees&&r.reach===1020&&r.xy.length===2&&r.xy.every(Number.isInteger))&&
    doc.cells.reduce((n,r)=>n+r.n,0)===54&&new Set(doc.cells.map(r=>r.xy.join(","))).size===doc.cells.length,
    "Unregistered Fuji ridge");
}
export function crestStudy(meta,offset){
  const fade=[880,1020];
  let tiles,resident=0;
  async function load(){
    if(tiles)return 0;
    const doc=await receipt("crest");
    checkCrest(meta,doc,offset);
    const ready=await Promise.all(doc.cells.map(async record=>{
      const data=roots(await packet(record),record,1,false,[fade],false,offset);
      return {record,data,bounds:rootBounds(data),box:packInfo(record)};
    }));
    tiles=ready;
    resident=tiles.reduce((n,t)=>n+t.data.byteLength+t.bounds.radii.byteLength,0);
    return tiles.reduce((n,t)=>n+t.record.bytes,0);
  }
  function at(eye){
    check(tiles,"Load the ridge trees first");
    return tiles.filter(t=>{
      t.dist=sideDistance(eye[0],eye[1],t.box);
      return t.dist<=fade[1];
    });
  }
  return {fade,load,at,get resident(){return resident}};
}

// A historic start exclusion remains active. These 33 low mats are a
// read-only visibility experiment and must never enter the ordinary plan.
export function checkHollow(meta,doc){
  const record=doc.cells?.[0];
  check(meta.id==="bceeb93f22d4a11d"&&doc.frame===meta.frame&&
    doc.parent==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    doc.audit==="32e9edcbf172890a34954d8d1ad71dc364e8a78b2cec695e186ecba06b245cbc"&&
    doc.ledger==="b1fbc3f1c77e7dfe51cf84b52688ae000e33a6d08ce0dbec5992478b93ec733b"&&
    doc.preview_only===true&&doc.default===false&&doc.warning?.includes("unresolved")&&
    meta.models[26]==="touge_mat_skirt"&&doc.cells?.length===1&&record?.n===33&&
    record.file==="70aef395054fe6d2ed49dab846f34e23892d26d1fc84fe61320f0c4722af2d8e.bin"&&
    record.trees===false&&record.size===1188&&same(record.xy,[-2,-2])&&record.reach===105,
    "Unregistered Nagao exception");
  return record;
}
export function hollowStudy(meta){
  let tile;
  async function load(){
    if(tile)return 0;
    const record=checkHollow(meta,await receipt("hollow"));
    const data=roots(await packet(record),record,1,false,[],true);
    for(let i=0;i<data.length;i+=16){
      check(data[i+13]===26&&data[i+14]===0&&data[i+12]<=.14,
        "Invalid start grass profile");
    }
    tile={record,data,bounds:rootBounds(data),box:packInfo(record)};
    return record.bytes;
  }
  function at(eye){
    check(tile,"Load the Nagao study first");
    tile.dist=sideDistance(eye[0],eye[1],tile.box);
    return tile.dist<=105?[tile]:[];
  }
  return {load,at,get resident(){return tile?tile.data.byteLength+tile.bounds.radii.byteLength:0;}};
}

export function reliefMap(gl,meta,name="relief"){
  const other=name==="second",local=other||name==="stand",w=other?288:local?320:768,h=other?384:local?448:768;
  check(local||name==="relief"||name==="relief-edge","Unknown relief source");
  let texture,inFlight;
  async function prepare(){
    const doc=await receipt(name);
    check(meta.id==="bceeb93f22d4a11d"&&doc.mesh===meta.mesh&&doc.frame===meta.frame&&
      same(doc.origin,other?[832,-6704]:local?[-64,-4832]:[-5760,-11920])&&same(doc.size,[w,h])&&doc.cell===(local?4:20)&&
      doc.packet.size===w*h*2,"Unregistered distant hill mask");
    const data=await packet(doc.packet),t=gl.TEXTURE_2D;
    const previous=gl.getParameter(gl.TEXTURE_BINDING_2D),tex=gl.createTexture();
    try{
      check(tex,"Relief texture unavailable");
      gl.bindTexture(t,tex);
      gl.texStorage2D(t,1,gl.RG8,w,h);
      gl.texSubImage2D(t,0,0,0,w,h,gl.RG,gl.UNSIGNED_BYTE,new Uint8Array(data));
      for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(t,k,gl.CLAMP_TO_EDGE);
      for(const k of [gl.TEXTURE_MAG_FILTER,gl.TEXTURE_MIN_FILTER])gl.texParameteri(t,k,gl.LINEAR);
      check(gl.getError()===gl.NO_ERROR,"Relief texture transfer failed");
    }catch(e){gl.deleteTexture(tex);throw e;}
    finally{gl.bindTexture(t,previous);}
    texture=tex;
    return doc.packet.bytes;
  }
  return {
    get texture(){return texture},
    get resident(){return texture?w*h*2:0},
    load(){
      if(texture)return Promise.resolve(0);
      inFlight??=prepare().catch(e=>{inFlight=null;throw e;});
      return inFlight;
    }
  };
}
