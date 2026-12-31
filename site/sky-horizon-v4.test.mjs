import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {planes} from "./art-pass-model.mjs";
import {createHorizon,horizonCertificate,horizonDigest,horizonV2Digest,horizonV3Digest,
  registerHorizonV3} from "./sky-horizon.mjs";
import {horizonPrewarm,registerHorizonV4} from "./sky-horizon-v4.mjs";

const digest=data=>createHash("sha256").update(data).digest("hex");
function fixture(){
  const box=[-4,2200,0,4,2210,2],id="0_17",file="a".repeat(64)+".bin";
  const tile={id,box,file,parts:[[1,3,3,...box]],size:96};
  const meta={id:"bceeb93f22d4a11d",frame:"test",drive:{file:"drive"},mesh:"mesh",
    terrain:[tile,{id:"sky",file:"sky"}]};
  const doc={id:meta.id,frame:"test",drive:"drive",sky:"sky",mesh:"mesh",schema:4,near_end:1220,
    index:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    step:50,lookahead:10000,cell:8,slots:[1,2,5,7,12,13,14],original:horizonDigest,
    predecessor:horizonV3Digest,depth:horizonV2Digest,curtains:2993,rays:71,
    certificate:horizonCertificate,eye_bounds:[-4,4,.55,14],
    tiles:[{id,source:file,box:box.slice(),size:96,parts:[[1,3,3]]}],
    adjacent:Array.from({length:282},()=>[0]),masks:[Array(16).fill(65535)],
    windows:Array.from({length:282},()=>[0])};
  return {meta,doc};
}

function view(angle){
  const a=angle*Math.PI/180;
  const p={eye:[0,0,1],forward:[Math.sin(a),Math.cos(a),0],
    right:[Math.cos(a),-Math.sin(a),0],up:[0,0,1],tx:1,ty:9/16};
  return {...p,clip:planes(p,p.tx,p.ty)};
}

test("V4 authenticates the V3 chain, original geometry, surrounding boxes and sample counts",()=>{
  const {meta,doc}=fixture();
  assert.throws(()=>registerHorizonV3(meta,doc));
  assert.deepEqual(registerHorizonV4(meta,doc).rows[0].extent,[0,0,...meta.terrain[0].box]);
  for(const change of [{schema:3},{original:"other"},{depth:"stale"},{predecessor:"stale"},
    {certificate:"stale"},{curtains:2992},{rays:0},{windows:[]},{masks:[[1]]}])
    assert.throws(()=>registerHorizonV4(meta,{...doc,...change}));
  meta.terrain[0].parts[0][3]--;
  assert.throws(()=>registerHorizonV4(meta,doc),/enclose/);
});

test("wide cone gates cold packets only and preserves draw order, clipping and live fetches",()=>{
  const {meta,doc}=fixture(),reg=registerHorizonV4(meta,doc);
  const test=(angle,owned=[],running=[],enabled=true)=>
    horizonPrewarm(reg,[0],view(angle),new Set(owned),new Set(running),enabled);
  assert.deepEqual(test(0),{draw:[0],urgent:new Set([0])});
  assert.deepEqual(test(55),{draw:[0],urgent:new Set()});
  assert.deepEqual(test(180).draw,[]);
  assert.deepEqual(test(180,[0]).draw,[0]);
  assert.deepEqual(test(180,[],[0]).draw,[0]);
  assert.deepEqual(test(180,[],[],false).draw,[0]);
  const more={rows:[reg.rows[0],{extent:[0,0,-2,-2000,0,2,-1990,2]},reg.rows[0]]};
  assert.deepEqual(horizonPrewarm(more,[0,1,2],view(180),new Map([[0,{}]]),new Set()),
    {draw:[0,1],urgent:new Set([1])});
  assert.deepEqual(horizonPrewarm(more,[0,1,2],null,new Set(),new Set()).draw,[0,1,2]);
});

test("turn toward a deferred packet reports pending until that object actually arrives",async t=>{
  const {meta,doc}=fixture(),raw=new Uint8Array(96);
  for(let i=0;i<3;i++)raw[i*28+15]=1;
  new Uint32Array(raw.buffer,84).set([0,1,2]);
  const record=meta.terrain[0];
  record.file=doc.tiles[0].source=digest(raw)+".bin";
  record.bytes=raw.byteLength;
  const ticket=JSON.stringify(doc);
  let deliver,notify,fail;
  const delivery=new Promise(resolve=>{deliver=resolve;});
  const ready=new Promise((resolve,reject)=>{notify=resolve;fail=reject;});
  t.mock.method(globalThis,"fetch",url=>url.endsWith("trial.json")
    ?Promise.resolve(new Response(ticket)):delivery);
  const gl={createVertexArray:()=>({}),createBuffer:()=>({}),bindVertexArray(){},bindBuffer(){},
    bufferData(){},enableVertexAttribArray(){},vertexAttribPointer(){},isContextLost:()=>false,
    NO_ERROR:0,getError:()=>0,deleteVertexArray(){},deleteBuffer(){},drawElements(){}};
  const loader=createHorizon(gl,notify,fail,meta,"trial.json",digest(ticket),
    registerHorizonV4,horizonPrewarm);
  t.after(()=>loader.dispose());
  await loader.load();
  function draw(angle){
    const camera=view(angle),report={calls:0,triangles:0};
    loader.update(camera.eye,0,[],camera);
    loader.draw(camera,report,()=>{});
    return report;
  }
  assert.equal(draw(180).horizonDeferred,1);
  assert.equal(loader.blocked,false);
  assert.equal(draw(0).horizonVisiblePending,1);
  assert.equal(loader.pending,1);
  deliver(new Response(raw));
  await ready;
  const report=draw(0);
  assert.equal(report.horizonVisiblePending,0);
  assert.equal(report.triangles,1);
  assert.equal(draw(180).horizonDeferred,0);
  assert.equal(draw(0).triangles,1);
  loader.update(null);
  assert.equal(loader.pending,0);
  assert.equal(loader.resident,Buffer.byteLength(ticket));
});
