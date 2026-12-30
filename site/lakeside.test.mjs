import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync,existsSync} from "node:fs";
import {partition,pose,register} from "./lakeside.mjs";
import {camera,unpack} from "./stage-model.mjs";

const generated=new URL("generated/projects/skyline/",import.meta.url);
const data=file=>readFileSync(new URL(file,generated));
const local=existsSync(new URL("lakeside/index.json",generated))&&existsSync(new URL("lakeside/crest.bin",generated));

test("face partition keeps order and rejects repeats, missing IDs and UV mismatches",()=>{
  const points=new Float32Array(24);
  for(let i=0;i<3;i++)points.set([i,0,0,0,0,1,(1645+i)/2048,1793/2048],i*8);
  const mesh={points,faces:new Uint32Array([0,2,1,2,1,0,0,1,2])};
  const {keep,added}=partition(mesh,[1]);
  assert.deepEqual([...keep],[0,2,1,0,1,2]);
  assert.equal(added.spec.kind,"vista");
  assert.equal(added.spec.texture,"touge_vista.png");
  assert.equal(added.points[0],2);
  for(const keys of [[],[1,1],[1,0],[3]])assert.throws(()=>partition(mesh,keys));
  points[6]=0;
  assert.throws(()=>partition(mesh,[1]));
});

test("the archived surface retains its exact positions, normals, winding and driver pose",{skip:!local},async t=>{
  t.mock.method(globalThis,"fetch",async url=>new Response(readFileSync(new URL(url,import.meta.url))));
  const {scene,study,meta,shade}=await register();
  assert.equal(shade.byteLength,65536);
  const spec=scene.meshes.find(s=>s.name==="touge_vista");
  const bytes=Uint8Array.from(data("history/b43/"+spec.file)).buffer;
  const {points,faces}=unpack(bytes,spec);
  assert.equal(await study.substitute({name:"ground"}),null);
  const keep=await study.substitute(spec,bytes);
  const {added}=study;
  const indices=new Uint32Array(Uint8Array.from(data("lakeside/faces.bin")).buffer);
  assert.equal(keep.length+added.faces.length,faces.length);
  assert.equal(added.faces.length,1135*3);
  assert.equal(added.points.length,636*8);
  for(const [i,face] of indices.entries()){
    for(let k=0;k<3;k++){
      const a=points.subarray(faces[face*3+k]*8,faces[face*3+k]*8+8);
      const j=added.faces[3*i+k]*8;
      assert.deepEqual(added.points.subarray(j,j+6),a.subarray(0,6));
      assert.equal(added.points[j+6],Math.fround((a[6]*2048-1642)/32));
      assert.equal(added.points[j+7],Math.fround((a[7]*2048-1787)/24));
    }
  }
  assert.deepEqual(Object.values(meta.tiles).map(t=>t.bytes),[43832,174904,699192]);
  const wide=pose(scene,"wide");
  assert.equal(wide.fov,81);
  assert.equal(wide.yaw,-66);
  assert.equal(wide.pitch,0);
  assert.ok(Math.abs(wide.distance-12188.13006822)<1e-6);
  assert.equal(pose(scene,"shore").yaw,-101);
  const driver=camera(scene.path,wide.distance,wide);
  for(const size of [256,512,1024]){
    const detail=pose(scene,"detail",0,size);
    assert.deepEqual(camera(scene.path,detail.distance,detail).eye,driver.eye);
    assert.equal(detail.overrides.touge_lake,"deep.png");
    assert.equal(detail.overrides.ashi_hill,"ashi-"+size+".png");
  }
  assert.throws(()=>pose(scene,"__proto__"));
  assert.throws(()=>pose(scene,"wide",41));
  assert.throws(()=>pose(scene,"wide",0,4096));
  await assert.rejects(study.substitute(spec,bytes));
});

test("the comparison refuses stale and unavailable assets",{skip:!local},async t=>{
  let fail="faces.bin";
  t.mock.method(globalThis,"fetch",async url=>url.endsWith(fail)?new Response("stale"):
    new Response(readFileSync(new URL(url,import.meta.url))));
  await assert.rejects(register(),/Build 43/);
  fail="deep.png";
  await assert.rejects(register(),/Build 43/);
  fail="ashi-512.png";
  await assert.rejects(register(),/Build 43/);
  fail="crest.bin";
  await assert.rejects(register(),/Build 43/);
});
