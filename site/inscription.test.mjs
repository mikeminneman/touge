import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {check,projection,readings} from "./inscription.mjs";

test("southbound travel goes upwards and a left shift only moves the overlay",()=>{
  const base=projection([-2,2],310,422);
  assert.equal(base.scale,100);
  assert.deepEqual(base.xy(0,2.5),[155,211]);
  assert.deepEqual(base.xy(1,2.5),[155,111]);
  for (const cm of [-36,0,36]) {
    const {stroke,xy}=projection([-2,2],310,422,cm);
    assert.equal(xy(0,2.5)[0],155);
    assert.ok(Math.abs(stroke(0,2.5)[0]-(155-cm))<1e-6);
  }
});

test("the fit from each pass is evaluated on the opposite strip",()=>{
  const result=readings({passes:[45,47],evidence:{measurements:[{
    count:[89,118],fits:[[3.14,1.2],[3.24,1.174]],checks:[[.78,.21],[.75,.31]],tone_delta:63
  }]}},0);
  assert.deepEqual(result.scores[0],{train:45,test:47,fit:.78,offset:.21});
  assert.deepEqual(result.scores[1],{train:47,test:45,fit:.75,offset:.31});
  assert.equal(result.along,"10.0 cm");
  assert.equal(result.across,"2.6 cm");
});

const url=new URL("./generated/projects/skyline/inscription/index.json",import.meta.url);
test("all five hand-drawn characters keep their survey flags and flight identity",{skip:!existsSync(url)},()=>{
  const d=check(JSON.parse(readFileSync(url,"utf8")));
  assert.deepEqual([d.evidence.rows,d.evidence.flagged],[36,36]);
  assert.equal(d.evidence.measurements.reduce((n,r)=>n+r.count[0]+r.count[1],0),2084);
  assert.equal(d.hits.length,3799);
  assert.throws(()=>check({...d,passes:[92,91]}));
  d.evidence.measurements.reverse();
  assert.throws(()=>check(d));
});
