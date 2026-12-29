import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync,existsSync} from "node:fs";
import {batches,choices,crowns,gpuBytes,groundMask,validate,mapFrames} from "./verge-model.mjs";
import {inflateSync} from "node:zlib";

const sites=[[0,0,1,.3,.4,0,213,0,0],[3,3,2,1,1.2,2,888,8,0]];
const trees=[[17,-53,4,8,3]];

test("comparisons keep one camera and independent valley controls",()=>{
  const parse=q=>choices(new URLSearchParams(q));
  assert.deepEqual(parse("v=bare&m=411&yaw=30&valley=soft&view=raw&wipe=.35"),
    {distance:411,yaw:30,planting:0,relief:true,study:1,split:.35});
  assert.deepEqual(parse("v=constructor&m=NaN&view=other&yaw=Infinity"),parse(""));
  assert.equal(parse("v=grass").planting,1);
  assert.equal(parse("m=710").distance,650);
  assert.equal(parse("yaw=-98").yaw,-35);
});

test("planting refuses stale builds, axes, geometry, roots and run references",()=>{
  const hashes={"mesh.npz":"m"};
  const base={frame:"test",axes:"ENU",length:50,hashes,meshes:[{sha256:"abc"}]};
  const cost={lean:{stage_ucas_sha256:"def"}};
  const good={frame:"test",stage:"def",indexHashes:hashes,length:50,meshes:["abc"],runs:[{}],sites};
  validate(base,cost,good);
  for(const bad of [{frame:"other"},{stage:"zzz"},{indexHashes:{}},{length:51},{meshes:["wrong"]},
    {sites:[]},{runs:[]},{sites:[[0,0,0,1,0,0,1,1,0]]},{sites:[[0,0,NaN,1,1,2,1,1,0]]}])
    assert.throws(()=>validate(base,cost,{...good,...bad}));
  assert.throws(()=>validate({...base,axes:"EUN"},cost,good));
});

test("mixed contact includes grass and cannot move with the camera",()=>{
  const a=groundMask(sites,64);
  assert.deepEqual(a,groundMask([...sites].reverse(),64));
  assert.ok(a.data.some((v,i)=>i%2===0&&v>0));
  assert.ok(a.data.some((v,i)=>i%2===1&&v>0&&a.data[i-1]===0));
  for(let i=0;i<a.data.length;i+=2) assert.ok(a.data[i+1]>=a.data[i]);
});

test("proxy clusters stay inside original tree bounds and draw costs reflect cards",()=>{
  const [cx,cy,cz,h,r]=trees[0];
  for(const [x,y,z,size,rise] of crowns(trees)) {
    assert.ok(Math.hypot(x-cx,y-cy)+size<=r+1e-6);
    assert.ok(z>=cz&&z+rise<=cz+h+1e-6);
  }
  const groups=batches(sites,trees);
  assert.deepEqual(groups,batches(sites,trees));
  assert.deepEqual(groups.map(g=>g.triangles),[6,0,14,230]);
  assert.equal(gpuBytes(200)-gpuBytes(100),3200);
  assert.ok(gpuBytes(15086)<8*1024**2);
});

test("map rectangles must fit the atlas and contain both complete states",()=>{
  const bytes=new Uint8Array(16);
  assert.equal(mapFrames([1023,1022,1,2],bytes)[1].byteOffset,8);
  for(const rect of [[1.1,0,2,1],[1023,0,2,1],[0,-1,1,2],[1,1,1,1],[3,4,0,2]])
    assert.throws(()=>mapFrames(rect,bytes));
});
const file=new URL("generated/verge/v2/sites.json",import.meta.url);
test("published pilot leaves the seven cable openings and the buried support clear",
    {skip:!existsSync(file)},()=>{
  const model=JSON.parse(readFileSync(file));
  const payload=readFileSync(new URL("relief.bin",file));
  assert.ok(payload.length+readFileSync(file).length<1024**2);
  const [a,b]=mapFrames(model.valley.rect,inflateSync(payload));
  assert.notDeepEqual(a,b);
  const source=key=>JSON.parse(readFileSync(new URL("generated/visual/v1/"+key+".json",import.meta.url)));
  const index=source("index");
  validate(index,source("comparison"),model);
  assert.equal(model.stats.gaps.length,7);
  assert.ok(model.stats.min_buried_m>5&&model.stats.min_cable_m>.08&&model.stats.min_road_m>.45);
  for(const [,,,r,,,,m,i] of model.sites) if(model.runs[i].side==="right")
    for(const [a,b] of model.stats.gaps)assert.ok(m+r<a-.8||m-r>b+.8);
  assert.deepEqual(batches(model.sites).slice(0,3).map(x=>x.count),model.stats.counts);
});
