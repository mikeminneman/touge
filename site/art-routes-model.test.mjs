import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {deflateSync} from "node:zlib";
import {catalogue,offsets,profiles,slice,validateIndex,shortlist} from "./art-routes-model.mjs";
import {parameters,camera,decodeStrip,stripRegister} from "./art-strip-model.mjs";
import {inflate,unroll} from "./art-stream.mjs";

const digest="a".repeat(64);
function fixture(type="section"){
  const side={samples:8,unknown:1,upper:4,steep:2};
  const entry={project:"other",type,name:"Demo",id:"a".repeat(16),sha256:digest,start:400,end:401,profiles:2};
  const data=type==="terrain"?null:side;
  const index={...entry,version:1,mesh:digest,audit:digest,profile_sha256:digest,
    columns:["guide_m","centre_z","right_width","left_width","right_z","left_z"],
    bands:["relative_z","outward_slope","flags","living","understory","valid_plane"],
    offsets,stride:data?102:6,windows:[{from:400,to:401,right:data,left:data}],
    probe:{state:"tested",rows:2,road_contact_change:0,display:{version:1,rows:2,width:2,cols:22,held:0,
      bytes:600,size:16*2*23,digest,unpacked:digest,tile:digest,deck_faces:2}}};
  const rows=new Float32Array(index.stride*2);
  for(let j=0;j<2;j++)rows.set([400+j,200,2,4,200.1,199.7],j*index.stride);
  return {index,entry,rows};
}

test("one route owns its profile, interval and supported direction",()=>{
  const {index,entry,rows}=fixture();
  assert.equal(catalogue({version:1,routes:[entry]}).length,1);
  assert.throws(()=>catalogue({version:1,routes:[entry,entry]}));
  assert.throws(()=>catalogue({version:1,routes:[{...entry,project:"../another"}]}));
  validateIndex(index,entry);
  assert.throws(()=>validateIndex(index,{...entry,project:"separate"}));
  assert.throws(()=>validateIndex({...index,windows:[{...index.windows[0],to:400.8}]},entry));
  rows.set([.3,-12,14,.4,.6,1],6);
  rows.set([0,0,16,0,0,0],54);
  const model=profiles(rows.buffer,index);
  assert.equal(model.station(400.63),1);
  const samples=slice(model.row(0));
  assert.equal(samples[8].side,"right");
  assert.equal(samples[8].x,2.75);
  assert(samples[8].mid&&samples[8].high&&samples[8].known&&!samples[8].low);
  assert.equal(samples[7].x,-4.75);
  assert(samples[7].ambiguous&&!samples[7].known);
  assert.equal(shortlist(index).length,3);
  rows[54+3]=.2;assert.throws(()=>profiles(rows.buffer,index),/evidence/);
  rows[54+3]=0;rows[102]=400;assert.throws(()=>profiles(rows.buffer,index),/origin/);
});

test("unclassified routes never gain survey layers from another guide",()=>{
  const {index,entry,rows}=fixture("terrain");
  validateIndex(index,entry);
  assert.equal(slice(profiles(rows.buffer,index).row(1)).length,0);
  assert.deepEqual(shortlist(index),[]);
  assert.throws(()=>stripRegister(index));
  index.windows[0].left={samples:8};assert.throws(()=>validateIndex(index,entry));
});

test("portable display reserves deck and skips only flagged bank cells",()=>{
  const {index}=fixture();
  const s=stripRegister(index);
  const buf=new ArrayBuffer(s.size);
  new Float32Array(buf,0,8).set([400,0,0,0,401,1,0,0]);
  const mesh=decodeStrip(buf,index);
  assert.equal(mesh.indices.length,126);
  assert.equal(mesh.extent(400).count,mesh.indices.length);
  assert.deepEqual(mesh.at(400.25),[.25,0,0]);
  assert.deepEqual([...mesh.indices.slice(60,66)],[10,32,33,10,33,11]);
  const state=parameters(new URLSearchParams("m=420&turn=0&tilt=84&split=110"),index);
  assert.equal(state.m,401);assert.equal(state.split,100);
  assert(camera(mesh,state).eye[2]>28);
  const points=new Uint8Array(buf,32);
  points[14]=1;
  assert.throws(()=>decodeStrip(buf,index));
  s.held=1;
  const held=decodeStrip(buf,index);
  assert.equal(held.indices.length,120);
  assert.equal(held.limit,9);
  assert.deepEqual(held.groups,[{m:400,end:400,side:"right",cells:1,limit:9}]);
  points[16*10+12]=1;
  assert.throws(()=>decodeStrip(buf,index),/contact/);
  points[16*10+12]=0;points[16*10+14]=1;
  assert.throws(()=>decodeStrip(buf,index),/contact/);
  index.probe.road_contact_change=1;
  assert.throws(()=>stripRegister(index));
});

test("delta decode restarts at each block and verifies the unaltered source",async()=>{
  const bytes=Uint8Array.of(254,12,0,34,20,40);
  const source=createHash("sha256").update(bytes).digest("hex");
  const diff=Uint8Array.of(254,2,12,22,20,20);
  const packet=deflateSync(diff);
  const meta={method:"delta",layout:[[2,2],[2,1]],bytes:packet.length,raw:6,source};
  const raw=await inflate(packet,meta,source,"test");
  assert.deepEqual(new Uint8Array(raw),bytes);
  assert.throws(()=>unroll(raw,{...meta,layout:[[2,2]]}),/Truncated/);
  assert.throws(()=>unroll(raw,{...meta,layout:[[2,512]]}));
  await assert.rejects(inflate(packet,meta,digest,"test"));
  await assert.rejects(inflate(packet,{...meta,method:"plain"},source,"test"));
});
