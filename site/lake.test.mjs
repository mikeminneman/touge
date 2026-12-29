import assert from "node:assert/strict";
import test from "node:test";
import {occluder,samples,scan} from "../scripts/lake_views.mjs";
import {matches,highlights,link} from "./lake.mjs";

function square(z=0){
  const points=[[0,0,z],[4,0,z],[4,4,z],[0,4,z]].flatMap(p=>[...p,0,0,1,0,0]);
  return {points,faces:[0,1,2,0,2,3]};
}
test("water samples respect shorelines, split edges and flatness",()=>{
  assert.equal(samples(square(),1).length,16);
  const mesh=square();
  mesh.faces.length=3;
  assert.equal(samples(mesh,1).length,10);
  mesh.points[2]=2;
  assert.throws(()=>samples(mesh,1),/flat/);
  assert.throws(()=>samples(square(),0),/spacing/);
});
test("a finite ray tests both sides, parallel slabs and the gap beyond the lake",()=>{
  const block=occluder(square());
  assert.equal(block([1,2,3],[0,0,-6]),true);
  assert.equal(block([1,2,-3],[0,0,6]),true);
  assert.equal(block([1,2,3],[0,0,-2]),false);
  assert.equal(block([1,2,3],[0,0,-3]),false);
  assert.equal(block([1,2,0],[0,0,3]),false);
  assert.equal(block([5,2,3],[0,0,-6]),false);
  assert.equal(block([-1,-1,1],[4,4,-2]),true);
  assert.equal(block([0,0,0],[3,4,0]),false);
});
test("spatial partition matches independent faces on oblique rays",()=>{
  const mesh={points:[],faces:[]},probes=[];
  for(let i=0;i<55;i++){
    const box=square(i%8-4);
    for(let j=0;j<box.points.length;j+=8)box.points[j]+=i*6;
    probes.push(occluder(box));
    mesh.points.push(...box.points);
    mesh.faces.push(...box.faces.map(n=>n+4*i));
  }
  const hit=occluder(mesh);
  for(let i=0;i<330;i++){
    const eye=[i,2,10],ray=[-17,.5,-15];
    assert.equal(hit(eye,ray),probes.some(fn=>fn(eye,ray)));
  }
  const box=square();
  box.faces=Array(50).fill(box.faces).flat();
  assert.equal(occluder(box)([2,2,1],[0,0,-2]),true);
});
test("unmatched traces, increasing visibility through obstacles and bad links are rejected",()=>{
  const index={project:"skyline",frame:"frame",archive:14,hashes:{report:"a".repeat(64)}};
  const rows=[{guide:22,distance:21,ground:8,built:8,visible:7,front:4,yaw:-30},
    {guide:822,distance:821,ground:10,built:10,visible:9,front:0,yaw:-90}];
  const data={...index,report:index.hashes.report,targets:10,rows};
  assert.equal(matches(data,index),true);
  assert.equal(matches({...data,report:"b".repeat(64)},index),false);
  assert.equal(matches({...data,archive:13},index),false);
  assert.equal(matches({...data,rows:rows.slice().reverse()},index),false);
  assert.deepEqual(highlights(rows).map(h=>[h.i,h.mode]),[[0,"front"],[1,"lake"]]);
  assert.match(link(rows[1],14,true),/vs=14&layer=reference&m=822.000.*yaw=-90/);
  rows[0].front=9;
  assert.equal(matches(data,index),false);
  assert.throws(()=>scan({},index,"missing"),/matching/);
});
