import assert from "node:assert/strict";
import test from "node:test";
import {groundCover} from "./cover-proxy.mjs";

test("Compact leaf fans fit each registered envelope and share the tree switch",()=>{
  const rows=[[1,0,3,.3,.24,0,0],[-2,4,6,.6,.45,1,27],[8,2,1,1.2,1.35,2,16777215]];
  const groups=groundCover(rows);
  assert.deepEqual(groups,groundCover(rows));
  assert.deepEqual(groundCover([]),[]);
  assert.equal(groups.length,3);
  for(const [i,{spec,points,faces}] of groups.entries()){
    const [x,y,z,r,h]=rows[i];
    assert.equal(spec.kind,"tree");
    assert.ok(points instanceof Float32Array && faces instanceof Uint32Array);
    assert.equal(Math.max(...faces)+1,points.length/8);
    assert.ok(faces.length/3<=36);
    let peak=-Infinity;
    for(let j=0;j<points.length;j+=8){
      const [e,n,u,a,b,c]=points.slice(j,j+6);
      assert.ok(Math.hypot(e-x,n-y)<=r+1e-6);
      assert.ok(u>=z-1e-6 && u<=z+h+1e-6);
      assert.ok(Math.abs(Math.hypot(a,b,c)-1)<1e-5);
      peak=Math.max(peak,u);
    }
    assert.ok(Math.abs(peak-z-h)<1e-5);
  }
});

test("Unknown shapes and non-finite roots are rejected",()=>{
  for(const bad of [[NaN,2,3,1,1,0,1],[0,1,2,.3,.4,3,0],[0,1,2,.3,.4,1,-1],[0,1,2,0,.4,1,1]]){
    assert.throws(()=>groundCover([bad]),/Invalid/);
  }
});
