import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import {unpack, coordinates, inside, shade} from "./access-model.mjs";

const sample = (role, code, reach, error) => ({
  frame: "a4d5ebe7fbf8424ccc68", station: 4973, digest: "a".repeat(64),
  sections: [
    {name:"spur", faces:[[role, code, reach, error, 0,0,3,0,0,3]]},
    {name:"continuation", faces:[]}
  ]
});

test("Airborne support doesn't imply mobile coverage", () => {
  const [f] = unpack(sample("survey",0,120,null));
  assert.ok(f.added);
  assert.equal(f.error, null);
  assert.notEqual(shade(f,"mobile"), shade(f,"paving"));
  assert.equal(shade(f,"before"), null);
  assert.deepEqual(coordinates({origin:[10,20],axes:[[0,-1],[1,0]]}, f), [11,19]);
});

test("Clicks on edges work in either winding and reject collapsed faces", () => {
  const [f] = unpack(sample("disagree",2,30,113));
  assert.equal(f.added, false);
  for(const xy of [f.xy,[0,0,0,3,3,0]]){
    assert.ok(inside([1,1], {xy}));
    assert.ok(inside([1,2], {xy}));
    assert.ok(!inside([2,2], {xy}));
  }
  assert.ok(!inside([1,0], {xy:[0,0,1,0,2,0]}));
});

test("Reject inconsistent coverage, unsupported exceptions and stale frames", () => {
  for(const values of [
    ["disagree",1,30,80],["grade",0,73,null],["raised",1,71,13],
    ["survey",0,68,null],["survey",2,40,123],["survey",1,53,105],
    ["disagree",2,57,98],["survey",0,72,17],["unknown",0,76,null]
  ]) assert.throws(()=>unpack(sample(...values)));
  const data = sample("grade",1,70,100);
  assert.ok(unpack(data)[0].added);
  assert.throws(()=>unpack({...data,station:4974}));
  assert.throws(()=>unpack({...data,sections:data.sections.reverse()}));
});

const source = new URL("./generated/projects/skyline/access.json",import.meta.url);
test("Local export preserves reviewed exceptions and every scan conflict", {skip:!existsSync(source)}, () => {
  const faces = unpack(JSON.parse(readFileSync(source, "utf8")));
  assert.equal(faces.length, 2653);
  assert.equal(faces.filter(f=>f.added).length, 2610);
  assert.equal(faces.filter(f=>f.code!==0).length, 1384);
  const conflicts = faces.filter(f=>f.code===2);
  assert.deepEqual(conflicts.map(f=>f.id), [720,758,759,795,796]);
  for(const f of conflicts){
    assert.ok(!f.added && f.error>100 && f.reach<=70);
    assert.ok(Math.abs(f.x+9.8)<1 && Math.abs(f.y-2.3)<1);
    assert.ok(inside([f.x,f.y], f));
  }
});
