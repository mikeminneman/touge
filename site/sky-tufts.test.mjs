import test from "node:test";
import assert from "node:assert/strict";
import {tuftGather,tuftGLSL,tuftHolds,tuftMesh,tuftPlanes,tuftProfiles,tuftRange} from "./sky-tufts.mjs";
import {plantVertex,control} from "./growth-shaders.mjs";

const blank=()=>({count:0,data:new Float32Array(),version:0});
function batch(...rows){
  const data=new Float32Array(rows.length*16);
  rows.forEach(([distance,model=26,sign=1,seed=.5],i)=>{
    data.set([distance,0,0,seed,0,0,0,1,1,.9,.5,sign,.4,model,0,-1],16*i);
  });
  return {data,count:rows.length};
}

test("tuft support includes the underside and both sides of the splayed fan",()=>{
  const p=[[-.05,-.05,0],[.05,-.05,0],[.05,.05,0],[-.05,.05,0],
    [-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1],[0,0,.4]];
  const faces=tuftPlanes(p);
  const inside=q=>faces.every(f=>f.normal.reduce((n,x,i)=>n+x*q[i],0)<=f.h+1e-8);
  assert.ok(p.every(inside));
  assert.ok(inside([.5,0,.6]));
  assert.ok(!inside([.95,0,.1]));
  assert.ok(!inside([0,0,-.1]));
  assert.throws(()=>tuftPlanes(p.slice(0,4)),/Flat/);
});

test("no silent best fit for a different volume or an unregistered model",()=>{
  assert.throws(()=>tuftMesh({pos:[[1,2,3]]},26),/grounding/);
  assert.throws(()=>tuftMesh({pos:[[1,2,3]]},24),/grounding/);
});

test("fixed roots across all three LODs and foreign bindings never enter the candidate",()=>{
  const bins=Array.from({length:75},blank);
  bins[42]=batch([4],[5,26,-1],[10,27],[16.5],[20]);
  bins[43]=batch([7],[6,26,-1]);
  bins[44]=batch([9],[8,26,-1]);
  bins[45]=batch([6,27]);
  const before=bins.map(b=>b.data.slice());
  const dest=blank();
  tuftGather({eye:[0,0,0]},bins,dest,tuftProfiles[0]);
  assert.equal(dest.count,3);
  assert.deepEqual([dest.data[0],dest.data[16],dest.data[32]],[4,7,9]);
  tuftGather({eye:[40,0,0]},bins,dest,tuftProfiles[0]);
  assert.equal(dest.count,0);assert.equal(dest.version,2);
  assert.deepEqual(bins.map(b=>b.data),before);
});

test("rapidly growing foreground bins keep instance order and exact root transforms",()=>{
  const bins=Array.from({length:75},blank),dest=blank();
  bins[6]=batch(...Array.from({length:300},(_,i)=>[i/18,2,1,i/300]));
  tuftGather({eye:[0,0,0]},bins,dest,tuftProfiles.at(-1));
  assert.equal(dest.count,300);
  assert.deepEqual(dest.data.subarray(0,dest.count*16),bins[6].data);
});

test("the overlay holds survive float32 seed packing without suppressing another model",()=>{
  const bins=Array.from({length:75},blank),dest=blank();
  assert.equal(tuftHolds.get(0).size,9);
  assert.equal(tuftHolds.get(27).size,2);
  for(const [model,ids] of tuftHolds){
    const profile=tuftProfiles.find(p=>p[0]===model);
    const other=[...tuftHolds.get(model?0:27)][0]/4294967296;
    bins[profile[1]]=batch(...[...ids].map(s=>[5,model,1,s/4294967296]),[5,model,1,other]);
    tuftGather({eye:[0,0,0]},bins,dest,profile);
    assert.equal(dest.count,1);
    assert.equal(dest.data[3],other);
  }
});

test("the geometric fade is stable across LOD and the wind limiter is scale conservative",()=>{
  const code=tuftGLSL.replace(/\s/g,"");
  assert.ok(code.includes("floatend=(model<8.||model==27.?22.:18.)-3.*seed;"));
  assert.ok(code.includes("1.-smoothstep(end-6.,end,d)"));
  assert.ok(code.includes("floatslack=.014*min(min(size.x,size.y),size.z);"));
  assert.ok(code.includes("returnorigin+shift*min(1.,slack/max(1e-7,length(shift)))"));
  const shader=plantVertex.replace(/\s/g,"");
  assert.ok(shader.includes(code));
  assert.ok(shader.includes("vec3stem=fineBlades&&tuftStudy?rollPosition(point,rollOffset,d):point;"));
  const meadow="if(meadowSoft)meadowRootSoft(root,stem,sz,type,sward);elsemeadowRoot(root,stem,sz,type,sward);";
  assert.ok(shader.includes("vec3still=xyz;"+meadow+"if(sz.w>0.)xyz=skyWind(xyz,root,stem,tile,sz,type);if(tuftStudy&&fineBlades)xyz=tuftLimit(still,xyz,sz);"));
  assert.ok(shader.includes("if(fineBlades)alpha*=tuftStudy?tuftFade(root.w,type.y,d):1.-smoothstep(6.,12.,d);"));
  assert.doesNotMatch(control.plantVertex,/tuftStudy|tuftLimit|tuftFade/);
  for(const [id] of tuftProfiles){
    assert.equal(tuftRange(0,id),[26,28].includes(id)?18:22);
    assert.equal(tuftRange(0,id)-tuftRange(1,id),3);
  }
});
