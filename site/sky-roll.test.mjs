import test from "node:test";
import assert from "node:assert/strict";
import {bendSections,rollGLSL,rollMesh,rollSplit} from "./sky-roll.mjs";
import {control,plantVertex} from "./growth-shaders.mjs";

const bin=()=>({count:0,version:0,data:new Float32Array()});
const base=[[-.02,0,-.1],[.02,0,-.1]],elbow=[[-.01,0,.3],[.01,0,.3]];
const tip=[0,.4,.3];
const fan={
  vertices:[...base,...elbow,tip].flatMap(p=>[...p,.51,.2,.91]),
  indices:[0,1,2,1,3,2,2,3,4]
};

test("the rolled position enters the same deformation and bounds as Fine",()=>{
  assert.doesNotMatch(control.plantVertex,/rollOffset|rollPosition/);
  assert.match(plantVertex,/layout\(location=7\) in vec3 rollOffset;/);
  assert.ok(plantVertex.includes(rollGLSL));
  const order=["fineBlades&&tuftStudy?rollPosition(point,rollOffset,d):point;",
    "vec3 p=stem*sz.xyz;","vec3 still=xyz;","xyz=skyWind(xyz,root,stem,tile,sz,type);",
    "if(tuftStudy&&fineBlades)xyz=tuftLimit(still,xyz,sz);"];
  let at=-1;
  for(const entry of order){
    const index=plantVertex.indexOf(entry);
    assert.ok(index>at,entry);at=index;
  }
});

test("a right angle becomes three matched thirty degree turns",()=>{
  const parts=bendSections(base,elbow,tip);
  assert.equal(parts.length,3);
  const centres=parts.map(([a,b])=>a.map((v,i)=>(v+b[i])*.5+[0,0,.3][i]));
  const spine=[[0,0,-.1],...centres,tip];
  const angle=centres.map((q,i)=>{
    const u=q.map((v,j)=>v-spine[i][j]);
    const v=q.map((p,j)=>spine[i+2][j]-p);
    return Math.acos(u.reduce((s,x,j)=>s+x*v[j],0)/Math.hypot(...u)/Math.hypot(...v));
  });
  assert.ok(angle.every(a=>Math.abs(a-Math.PI/6)<1e-8));
  assert.throws(()=>bendSections(base,elbow,[0,0,.3]),/Collapsed/);
});

test("the handoff collapses exactly to fine positions and attributes",()=>{
  const prior=structuredClone(fan);
  const m=rollMesh(fan,2);
  assert.deepEqual(prior,fan);
  assert.equal(m.roll.length,m.vertices.length/2);
  assert.equal(m.indices.length,21);
  assert.ok(m.roll.slice(0,6).every(x=>x===0));
  assert.ok(m.roll.slice(-3).every(x=>x===0));
  const triangles=(s,i)=>s.indices.slice(i,i+3).map(k=>s.vertices.slice(k*6,k*6+6));
  for(const [a,b] of [[0,0],[3,3],[18,6]]){
    assert.deepEqual(triangles(m,a),triangles(fan,b));
  }
  for(let i=6;i<18;i+=3){
    assert.equal(new Set(triangles(m,i).map(q=>q.join())).size,2);
  }
  assert.match(rollGLSL,/point\+offset\*\(1\.-smoothstep\(6\.,10\.,d\)\)/);
  assert.throws(()=>rollMesh({...fan,indices:fan.indices.toReversed()},0),/winding/);
  assert.throws(()=>rollMesh(fan,27),/topology/);
});

test("holds are inherited as one partition without missing or duplicate instances",()=>{
  const source=bin(),near=bin(),far=bin();
  source.count=1300;
  source.data=new Float32Array(source.count*16);
  for(let i=0;i<source.count;i++)source.data.set([i/100,0,0,i],i*16);
  const saved=source.data.slice();
  rollSplit({eye:[0,0,0]},source,near,far);
  assert.equal(near.count+far.count,source.count);
  assert.ok(near.data[(near.count-1)*16]>=10);
  assert.ok(far.data[0]>=10.01);
  const all=[...near.data.slice(0,near.count*16),...far.data.slice(0,far.count*16)];
  assert.deepEqual(all,[...saved]);
  rollSplit({eye:[23,0,0]},source,near,far);
  assert.deepEqual(source.data,saved);
  assert.equal(near.count+far.count,source.count);
  assert.equal(far.version,2);assert.equal(near.version,2);
});
