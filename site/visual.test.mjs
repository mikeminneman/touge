import test from "node:test";
import assert from "node:assert/strict";
import {bindings, selection, sequence, summary} from "./visual-model.mjs";

test("review links bound the path, preset and marker controls",()=>{
  const parse=q=>selection(new URLSearchParams(q));
  assert.deepEqual(parse("v=source&layer=walls&cm=15&m=607"),{
    version:"source", layer:"walls", cm:15, distance:607,
  });
  assert.deepEqual(parse("v=constructor&m=NaN&cm=0&layer=x"),parse(""));
  assert.equal(parse("m=2048").distance,620);
  assert.equal(parse("m=-5").distance,0);
});

test("switching a layer restores all other original bindings",()=>{
  const variants={touge_vista:"hill.png",touge_side_cap:"trim.png",touge_side_blocks:"face.png"};
  const base=bindings({},"both");
  assert.equal(bindings(variants,"walls").touge_vista,base.touge_vista);
  assert.deepEqual(bindings(variants,"ridge"),{...base,touge_vista:"hill.png"});
  assert.deepEqual(bindings(variants,"both"),variants);
  assert.deepEqual(bindings({},"walls"),base);
});

test("rotating passes and measured intervals keep hitches out of the median",()=>{
  const keys=["source","lean","balanced"];
  for(let i=0;i<3;i++){
    assert.deepEqual(sequence().filter((_,j)=>j%3===i).sort(),[...keys].sort());
    assert.deepEqual(sequence().slice(i*3,i*3+3).sort(),[...keys].sort());
  }
  const samples=Array(20).fill(17);
  samples[6]=93;
  assert.deepEqual(summary(samples),{median:17,p95:17,hitches:1,worst:93,station:12});
  assert.equal(summary([7,12]).median,9.5);
  for(const invalid of [[],[0],[1,NaN]]) assert.throws(()=>summary(invalid));
});
