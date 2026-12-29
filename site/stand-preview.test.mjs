import assert from "node:assert/strict";
import test from "node:test";
import {minamiCount, beforeStand, trees} from "./stage-render.js";
import {buildRows} from "./pass.js";

const fixture={
  minami:{count:16},
  build:{trees:19,minami_trees:16},
  trees:Array.from({length:19},(_,i)=>[10*i,5,1,8+i,4])
};

test("a stand is present only with matching preview totals",()=>{
  assert.equal(minamiCount({}),0);
  assert.equal(minamiCount({build:{trees:12}}),0);
  assert.equal(minamiCount(fixture),16);
  for (const delta of [{minami:undefined},{build:{}},{trees:[]},{minami:{count:15}},
                       {build:{trees:18,minami_trees:16}},{trees:undefined}])
    assert.throws(()=>minamiCount({...fixture,...delta}),/hillside/);
  const prior={trees:3};
  for (const pair of [[prior,fixture.build],[fixture.build,prior]]) {
    const row=buildRows(...pair).find(([label])=>label.startsWith("Minami"));
    assert.ok(row.includes("16") && row.includes("—"));
  }
});

test("removing the trailing crowns leaves identical vertex and triangle prefixes",()=>{
  const whole=trees(fixture.trees), control=trees(fixture.trees.slice(0,-16));
  for (const [i,group] of whole.entries()) {
    const first=control[i];
    const keep=beforeStand(group.faces.length,fixture.trees.length,minamiCount(fixture));
    assert.equal(keep,first.faces.length);
    assert.deepEqual(group.faces.subarray(0,keep),first.faces);
    assert.deepEqual(group.points.subarray(0,first.points.length),first.points);
    assert.ok(group.faces.subarray(keep).every(n=>n>=first.points.length/8));
  }
  for (const invalid of [[5,3,2],[9,0,0],[9,3,4],[9,3,-1],[9,3,1.5],[9,3,3]])
    assert.throws(()=>beforeStand(...invalid),/fixed triangle/);
});
