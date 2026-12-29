import assert from "node:assert/strict";
import test from "node:test";
import {windowAt,readLines,bottom} from "./paint-check.mjs";

test("constant bands and dimmed white use identical pixels without clipping",()=>{
  function sample(white,fail=false){
    return readLines(1920,1080,(x,y)=>{
      const {centres:[l,c,r]}=windowAt(y);
      const inLine=[l,c,r].some(n=>Math.abs(x-n)<=5);
      return inLine && !(fail && Math.abs(x-c)<6 && y>540) ? [white,white,white] : [60,60,60];
    });
  }
  assert.equal(bottom,625);
  assert.equal(sample(232).count,169);
  assert.deepEqual(sample(232).lines.map(v=>v.value),[232,232,232,60]);
  assert.deepEqual(sample(190).lines.map(v=>v.gap),[130,130,130,0]);
  assert.deepEqual(sample(190,true).lines.map(v=>v.faint),[0,85,0,0]);
  assert.equal(sample(10).lines[2].gap,-50);
  assert.equal(sample(10).lines[2].faint,169);
});

test("geometry is fixed and unrelated frames cannot silently rescale",()=>{
  assert.deepEqual(windowAt(457).centres,[816,993,1138,905,1066]);
  assert.deepEqual(windowAt(625).centres,[322,982,1575,652,1279]);
  assert.throws(()=>readLines(1280,720,()=>{}),/1920/);
  assert.throws(()=>readLines(1920,1080,()=>[0,0,NaN]),/Invalid/);
  assert.throws(()=>windowAt(456),/Outside/);
  const channels=readLines(1920,1080,()=>[255,0,0]);
  assert.equal(channels.lines[0].value,54.2);
});
