import test from "node:test";
import assert from "node:assert/strict";
import {envelopes,screen} from "../scripts/brush_lake.mjs";

const preview="33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58";
const row=(x,y,z=0)=>[x,y,z,.5,1,1,42,"wood"];
const proposal=(...rows)=>({frame:"local",preview,archive:43,rows});
const prepare=(...rows)=>screen(envelopes(proposal(...rows),"local"));

test("lake guard rejects a changed registration or malformed proposal",()=>{
  const doc=proposal(row(3,0));
  for(const override of [{archive:42},{frame:"other"},{preview:"0".repeat(64)},{rows:[]}]){
    assert.throws(()=>envelopes({...doc,...override},"local"),/Build 43/);
  }
  for(const [i,v] of [[0,NaN],[2,Infinity],[3,-1],[4,0],[5,4],[6,.5],[7,"road"]]){
    const r=row(3,0);
    r[i]=v;
    assert.throws(()=>prepare(r),/Invalid brush/);
  }
  assert.throws(()=>prepare(row(3,0),row(3,0,1)),/Duplicate/);
});

test("one water ray holds all overlapping roots in input order, once per root",()=>{
  const guard=prepare(row(64,0),row(-32,.75),row(17,-.4),row(20,.751),row(100,0));
  for(let i=0;i<2;i++)assert.equal(guard.trace([-40,0,.5],[120,0,0]),true);
  assert.deepEqual(guard.coordinates(),[[64,0],[-32,.75],[17,-.4]]);
  assert.equal(guard.trace([80,0,.5],[10,0,0]),false);
});

test("vertical padding is finite and falling rays must cross the same plan footprint",()=>{
  const guard=prepare(row(2,0),row(8,0),row(12,0),row(-2,0));
  assert.equal(guard.trace([0,0,4],[10,0,-4]),true);
  assert.deepEqual(guard.coordinates(),[[8,0]]);
  for(const z of [-.25,1.25])assert.equal(guard.trace([0,0,z],[10,0,0]),true);
  for(const z of [-.251,1.251])assert.equal(guard.trace([0,0,z],[10,0,0]),false);
  assert.deepEqual(guard.coordinates(),[[2,0],[8,0]]);
});
