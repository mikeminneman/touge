import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync,existsSync} from "node:fs";
import {createHash} from "node:crypto";
import {bins,poseFromRow,assemble,gpuTimer} from "./bamboo-grove.mjs";

const pose={eye:[0,0,.85],forward:[0,1,0],right:[1,0,0],up:[0,0,1]};
test("distance follows an off-road eye through the same stand",()=>{
  const roots=[3,12,24,60,150,-2].map(y=>[0,y,0,0,1,0,0]);
  const mix=bins(roots,pose,80,16/9,"hybrid");
  assert.deepEqual(mix.near.map(r=>r[1]),[3]);
  assert.deepEqual(mix.mid.map(r=>r[1]),[12]);
  assert.deepEqual(mix.far.map(r=>r[1]),[24,60]);
  assert.deepEqual(mix.shadows.map(r=>r[1]),[3,12,24]);
  const mesh=bins(roots,pose,80,16/9,"mesh");
  assert.equal(mesh.far.length,0);
  assert.equal(mesh.near.length+mesh.mid.length,4);
  assert.equal(bins(roots,{...pose,eye:[0,21,.85]},80,16/9,"hybrid").near[0][1],24);
});

test("no opaque or cutout root exceeds its screened allowance",()=>{
  const root=[1,2,3,1.44,1.72,2,1024,"bamboo",.3,.4];
  const p=poseFromRow(root);
  assert.equal(p[4],1);assert.equal(p[2],3-.31*.5);
  for(const [i,v] of [[3,-1],[4,0],[5,0],[6,1.5],[7,"grass"],[8,2],[9,NaN]]){
    const wrong=root.slice();wrong[i]=v;
    assert.throws(()=>poseFromRow(wrong));
  }
});

test("unavailable and disjoint GPU timers do not fabricate readings",async()=>{
  const missing=gpuTimer({getExtension:()=>null});
  assert.equal(missing.draw(0,()=>17),17);
  assert.deepEqual(await missing.finish(),[[],[]]);
  let lost=false,deleted=0;
  const mock=gpuTimer({getExtension:()=>({TIME_ELAPSED_EXT:1,GPU_DISJOINT_EXT:2}),
    getParameter:()=>lost,createQuery:()=>({}),beginQuery(){},endQuery(){},
    QUERY_RESULT_AVAILABLE:3,getQueryParameter:(_,k)=>k===3?true:123000,deleteQuery(){deleted++;}});
  mock.draw(0,()=>{});lost=true;
  mock.draw(1,()=>{});lost=false;
  mock.draw(0,()=>{});lost=true;
  mock.draw(1,()=>{});lost=false;
  const prior=globalThis.requestAnimationFrame;
  globalThis.requestAnimationFrame=fn=>fn();
  try{
    assert.deepEqual(await mock.finish(),[[],[.123,.123]]);assert.equal(deleted,4);
  }finally{if(prior)globalThis.requestAnimationFrame=prior;else delete globalThis.requestAnimationFrame;}
});

const base=new URL("./generated/projects/skyline/brush/",import.meta.url);
test("the two renderers compare a shared, registered grove",{skip:!existsSync(new URL("grove/grove.json",base))},()=>{
  const read=p=>readFileSync(new URL(p,base)), load=p=>JSON.parse(read(p));
  const brush=load("brush.json"),pilot=load("plants/thicket.json"),grove=load("grove/grove.json");
  assert.equal(createHash("sha256").update(read("plants/thicket.json")).digest("hex"),grove.thicket_sha256);
  assert.equal(createHash("sha256").update(read("grove/cards.png")).digest("hex"),"ba2dc933365515a2d4f21830486aa92daa17d752050fe9056bb145c54010e8f7");
  const {plants,shadowRoots,rows}=assemble(brush,pilot,grove);
  assert.equal(plants.length,264);assert.equal(shadowRoots.length,64);
  assert.equal(rows.length,brush.rows.length-64);
  for(const patch of [{frame:"changed"},{stage_plan:"other"},{rows:[]},{rows:[...grove.rows,grove.rows[0]]}])
    assert.throws(()=>assemble(brush,pilot,{...grove,...patch}));
});
