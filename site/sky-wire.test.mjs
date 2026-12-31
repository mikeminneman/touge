import test from "node:test";
import assert from "node:assert/strict";
import {wireIndex,wireRanges,wireRecords,wireSources,wireStudy} from "./sky-wire.mjs";
import {groundVertex,groundFragment} from "./growth-shaders.mjs";
import {directional} from "./sky-shadow.mjs";

const view={eye:[0,0,1],forward:[0,1,0],right:[1,0,0],up:[0,0,1],tx:.9,ty:.5};
function strip(z,x=0){
  const values=new Float32Array(11);
  values.set([x,z,2,1.974,x+1,z,2,1.974,3,4]);
  new Uint8Array(values.buffer).set([0,127,0,31],40);
  return values;
}

function sample(){
  const id="bceeb93f22d4a11d",frame="frame",mesh="mesh";
  const cells=Array.from({length:59},(_,i)=>{
    const n=i===0?23976-58:1;
    return {id:i+"_0",file:"packet"+i,count:12*n+12,ranges:[[6,n]]};
  });
  const terrain=cells.map(({id,file,count})=>({id,file,parts:[[31,10,count]]}));
  const meta={id,frame,mesh,terrain};
  const doc={version:1,id,frame,mesh,
    control:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    survey:"e022ca152484fe63768ab063d4accba04219719e5c31cdbe2d3ce202cf740ed0",
    slot:31,stride:44,runs:232,excluded:914,split:28,count:23976,cells,
    packet:{compressed:true,bytes:390976,size:23976*44,
      file:"7ec1a70fd2a318d0e09548bf37e55699bbbe1e0a6656834fd67a87bdf0c66834.bin"}};
  return {meta,doc};
}

test("wrong registration, ambiguous packets, partial faces and stale counts fail",()=>{
  const {meta,doc}=sample();
  assert.equal(wireIndex(meta,doc).get("58_0").sub[0].offset,23975);
  for(const corrupt of [
    (m,d)=>d.mesh="unknown",(m,d)=>d.control="wrong",(m,d)=>d.packet.file="other",
    (m,d)=>d.split=0,(m,d)=>d.excluded=0,(m,d)=>d.cells[0].ranges=[[1,1]],
    (m,d)=>d.cells[1].ranges=[[0,1],[0,1]],(m,d)=>d.cells[1].ranges=[[6,2]],
    (m,d)=>d.cells[1]=d.cells[0],m=>m.terrain[0].file="trial",
    m=>m.terrain[1].parts.push([31,10,12]),m=>m.terrain[2].parts[0][2]++
  ]){
    const {meta:m,doc:d}=sample();
    corrupt(m,d);assert.throws(()=>wireIndex(m,d));
  }
});

test("a compact cable row keeps its width, slot and finite coordinates",()=>{
  const value=strip(12);
  assert.deepEqual(wireRecords(value.buffer,1),value);
  assert.throws(()=>wireRecords(value.buffer,2));
  for(const change of [q=>q[6]=NaN,q=>q[7]=1.92,q=>q[10]=0]){
    const other=value.slice();change(other);
    assert.throws(()=>wireRecords(other.buffer,1));
  }
});

test("exact depth partition retains split fragments, near strips and unregistered gaps",()=>{
  const row={count:72,sub:[{first:6,n:3,offset:0},{first:54,n:1,offset:3}]};
  const part={slot:31,first:111,count:72};
  const data=new Float32Array(44);
  for(const [i,z] of [20,21,2,30].entries())data.set(strip(z),11*i);
  const original=data.slice();
  const choice=wireRanges(row,part,view,data);
  assert.deepEqual(choice.taken,[[117,24],[165,12]]);
  assert.deepEqual(choice.regular,[[111,6],[141,24],[177,6]]);
  assert.deepEqual(choice.selected.map(x=>x.index),[0,1,3]);
  assert.deepEqual(data,original);
  assert.throws(()=>wireRanges(row,{...part,slot:34},view,data));
  assert.throws(()=>wireRanges(row,{...part,count:73},view,data));
});

test("ordinary geometry stays active beyond test distance, offscreen, near plane and edge on",()=>{
  const row={count:12,sub:[{first:0,n:1,offset:0}]};
  const part={first:0,count:12,slot:31};
  const aligned=strip(20);
  aligned[4]=0;aligned[5]=21;
  for(const data of [strip(2),strip(72),strip(20,60),aligned]){
    assert.deepEqual(wireRanges(row,part,view,data),{selected:[],taken:[],regular:[[0,12]]});
  }
});

test("trial uses the ordinary solar and weather fragment with fractional coverage",()=>{
  const pair=directional(groundVertex,groundFragment,"ground");
  const [v,f]=wireSources(...pair);
  assert.equal((v.match(/void main\(\)/g)||[]).length,1);
  assert.match(v,/out vec2 runoffSignal/);
  assert.match(v,/project\(p\)/);
  assert.match(f,/solarTrial\(\)/);
  assert.match(f,/weatherPath\(/);
  assert.match(f,/pixel\.a=cableArea\(\);/);
  assert.doesNotMatch(f,/gl_FragDepth/);
  assert.throws(()=>wireSources("unregistered",f));
  assert.throws(()=>wireSources(v,"invalid"));
});

test("off performs no drawing, bad manifest fails before shader or data allocation",async t=>{
  let calls=0;
  const study=wireStudy(null,{},()=>assert.fail("unexpected shader"));
  t.mock.method(globalThis,"fetch",async url=>{
    calls++;assert.equal(url,"generated/projects/skyline/growth/lab-wire.json");
    return new Response("{}");
  });
  study.draw({},()=>assert.fail("unexpected draw"));
  assert.equal(calls,0);
  await assert.rejects(study.load(),/Changed local data/);
  assert.equal(calls,1);
  study.dispose();
  assert.equal(study.resident,0);assert.equal(study.transferred,0);
  await assert.rejects(study.load(),/disposed/);
});
