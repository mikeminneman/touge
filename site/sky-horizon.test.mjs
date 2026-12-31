import test from "node:test";
import assert from "node:assert/strict";
import {registerHorizon,horizonSections,horizonSelection,registerHorizonV2,horizonDigest,
  registerHorizonV3,horizonV2Digest,horizonCertificate,horizonCells,maskedHorizon} from "./sky-horizon.mjs";

function sample(){
  const box=[0,0,0,5,5,5],source="a".repeat(64)+".bin";
  const parts=[1,3,14].map(slot=>[slot,3,3,...box]);
  const tile={id:"terrain",box,file:source,parts,size:288};
  const meta={id:"bceeb93f22d4a11d",frame:"test",drive:{file:"drive"},mesh:"mesh",
    terrain:[tile,{id:"sky",file:"sky"}]};
  const doc={id:meta.id,frame:meta.frame,drive:"drive",sky:"sky",mesh:"mesh",schema:1,near_end:1220,
    index:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    step:50,lookahead:5600,slots:[1,2,5,7,12,13,14],
    tiles:[{id:"terrain",source,box:box.slice(),size:192,parts:[[1,3,3],[14,3,3]]}],
    adjacent:Array.from({length:282},()=>[0])};
  return {meta,doc};
}

test("near geometry owns the boundary, preloaded geometry is borrowed exactly once",()=>{
  const {meta,doc}=sample(),reg=registerHorizon(meta,doc);
  const at=(d,borrow=true)=>horizonSelection(reg,[-d,0,0],14006.3,borrow);
  assert.deepEqual(at(1220),{draw:[],shared:[]});
  assert.deepEqual(at(1220.01),{draw:[],shared:["terrain"]});
  assert.deepEqual(at(1260),{draw:[],shared:["terrain"]});
  assert.deepEqual(at(1260.01),{draw:[0],shared:[]});
  assert.deepEqual(at(1230,false),{draw:[0],shared:[]});
  reg.adjacent[280]=[];
  assert.deepEqual(at(1300),{draw:[],shared:[]});
  assert.throws(()=>at(NaN));
});

test("wrong parent, slot, bounds, source, duplicate or incomplete visibility tables fail",()=>{
  for(const change of [
    m=>m.id="other",m=>m.mesh="stale",m=>m.terrain[0].file="changed",m=>m.terrain[0].box[0]++,
    m=>m.terrain[0].parts[0][0]=4,(_,d)=>d.adjacent.pop(),(_,d)=>d.adjacent[0]=[0,0],
    (_,d)=>d.adjacent[0]=[1],(_,d)=>d.adjacent.fill([]),(_,d)=>d.tiles[0].size++
  ]){
    const {meta,doc}=sample();change(meta,doc);
    assert.throws(()=>registerHorizon(meta,doc));
  }
});

test("selected sections preserve packed vertices and rebase local indices once",()=>{
  const {meta,doc}=sample(),row=registerHorizon(meta,doc).rows[0];
  const raw=new ArrayBuffer(288),v=new Uint8Array(raw);
  [1,3,14].forEach((slot,i)=>{
    v.fill(7+i,96*i,96*i+84);
    for(let k=0;k<3;k++)v[96*i+28*k+15]=slot;
    new Uint32Array(raw,i*96+84,3).set([2,0,1]);
  });
  const out=horizonSections(raw,row);
  assert.deepEqual([...out.indices],[2,0,1,5,3,4]);
  assert.deepEqual([...out.vertices],[...v.slice(0,84),...v.slice(192,276)]);
  assert.deepEqual(out.parts.map(p=>p.slot),[1,14]);
  assert.throws(()=>horizonSections(raw.slice(4),row));
  new Uint32Array(raw,276,3)[0]=3;
  assert.throws(()=>horizonSections(raw,row));
});

function depth(){
  const {meta,doc}=sample();
  meta.terrain[0].id=doc.tiles[0].id="2_-1";
  Object.assign(doc,{schema:2,predecessor:horizonDigest,cell:8,lookahead:10000,
    masks:[Array(16).fill(65535)],windows:Array.from({length:282},()=>[0])});
  return {meta,doc};
}

test("second study has a distinct registration and verifies every band mask",()=>{
  const {meta,doc}=depth(),q=registerHorizonV2(meta,doc);
  assert.equal(q.windows[50].get(0),doc.masks[0]);
  assert.throws(()=>registerHorizon(meta,doc));
  for(const mutate of [d=>d.windows[0].pop(),d=>d.windows[2][0]=1,d=>d.predecessor="old",
    d=>d.masks[0][0]=65536,d=>d.masks[0][4]=0.5,d=>d.masks[0].fill(0),d=>d.cell=4,
    d=>d.masks.push(Array(16).fill(1)),d=>d.lookahead=9000]){
    const v=depth();mutate(v.doc);
    assert.throws(()=>registerHorizonV2(v.meta,v.doc));
  }
});

test("third study is separate, pinned to both predecessors and the relief certificate",()=>{
  const {meta,doc}=depth();
  Object.assign(doc,{schema:3,original:horizonDigest,predecessor:horizonV2Digest,
    certificate:horizonCertificate,eye_bounds:[-4,4,.55,14]});
  assert.equal(registerHorizonV3(meta,doc).windows[50].get(0),doc.masks[0]);
  assert.throws(()=>registerHorizonV2(meta,doc));
  for(const change of [{schema:2},{original:"old"},{predecessor:horizonDigest},{certificate:"stale"},
    {eye_bounds:[-4,4,.55,15]},{cell:16},{lookahead:5000},{windows:[]},{masks:[[3]]}])
    assert.throws(()=>registerHorizonV3(meta,{...doc,...change}));
});

test("8 m centroid cells use signed coordinates and never split or renumber a face",()=>{
  const vertices=new Uint8Array(9*28),v=new Float32Array(vertices.buffer);
  const make=(i,x,y)=>{v[i*7]=x;v[i*7+1]=y;};
  make(0,254,-129);make(1,257,-128);make(2,257,-127);
  make(3,264,-119);make(4,263,-122);make(5,265,-119);
  make(6,380,-5);make(7,386,-1);make(8,390,0);
  const indices=Uint32Array.from([1,2,0,3,5,4,7,8,6]),prior=indices.slice();
  const parts=[{slot:1,first:0,count:6,box:[0,6,0,0,0,3,3,3]},
    {slot:12,first:6,count:3,box:[6,3,1,2,3,4,5,6]}];
  const labels=horizonCells({vertices,indices},"2_-1");
  assert.deepEqual([...labels],[0,17,255]);
  const mask=Array(16).fill(0);
  assert.throws(()=>maskedHorizon({indices,parts},labels,mask));
  mask[1]=2;mask[15]=32768;
  const batch=maskedHorizon({indices,parts},labels,mask);
  assert.deepEqual([...batch.indices],[3,5,4,7,8,6]);
  assert.deepEqual(batch.parts.map(p=>[p.slot,p.first,p.count]),[[1,0,3],[12,3,3]]);
  assert.deepEqual(batch.parts[1].box,[3,3,1,2,3,4,5,6]);
  assert.deepEqual(indices,prior);
  assert.deepEqual(maskedHorizon({indices,parts},labels,Array(16).fill(65535)).indices,prior);
});
