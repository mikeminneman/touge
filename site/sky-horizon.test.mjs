import test from "node:test";
import assert from "node:assert/strict";
import {registerHorizon,horizonSections,horizonSelection} from "./sky-horizon.mjs";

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
