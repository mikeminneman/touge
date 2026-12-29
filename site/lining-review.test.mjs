import test from "node:test";
import assert from "node:assert/strict";
import {liningLayer} from "./stage-render.js";

const base={
  lining_review:{schema:1,layers:["paint","touge_approach_paint"],planes:[[0,-.5],[-.5,0],[.75,.03]],
    texture:"touge_white.png",source_sha256:"tile"},
  white_finish:{texture_sha256:"tile"}
};

test("project only the two white batches at native scale, with shared phase",()=>{
  for (const name of ["paint","touge_approach_paint"]) {
    const spec={name,kind:"paint"};
    const points=new Float32Array([1,3,6,0,0,1,0,0, 3,5,7,0,0,1,0,0]);
    const result=liningLayer(base,spec,points);
    assert.equal(result.texture,"touge_white.png");
    assert.ok(result.pigment && !spec.pigment);
    assert.equal(points[6],-.75);
    assert.equal(points[7],Math.fround(-.47));
    assert.equal(points[14],-1.75);
    assert.equal(points[15],Math.fround(-1.47));
    assert.deepEqual([...points.slice(8,14)],[3,5,7,0,0,1]);
  }
});

test("earlier and coloured layers keep their own material",()=>{
  for (const name of ["touge_flank","touge_vermilion","road"]) {
    const spec={name,kind:"paint"};
    assert.equal(liningLayer(base,spec,null),spec);
  }
  const spec={name:"paint",kind:"paint"};
  assert.equal(liningLayer({},spec,null),spec);
  for(const change of [{source_sha256:"other"},{planes:[[0,1]]},{texture:"other.png"}])
    assert.throws(()=>liningLayer({...base,lining_review:{...base.lining_review,...change}},spec,[]));
});
