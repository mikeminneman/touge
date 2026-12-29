import assert from "node:assert/strict";
import test from "node:test";
import {timingFor} from "./gate-timing.mjs";
import {timingLabel} from "./drive-check.mjs";

const build={collision:"a".repeat(64),stage:"b".repeat(64)};
const source={
  schema:"touge.skyline-timing.v1",project:"skyline",guide:"skylines",frame:"local",
  stage_sha256:build.stage,collision_sha256:build.collision,
  length_m:13597,total_distance_m:13997,guide_length_m:14006,max_error_m:.009,
  samples:[[0,-250],[250,0],[11000,10745],[12000,11739],[13856,13597],[14006,13747]],
  clocks:[{type:"start",gate_m:250,guide_m:250,timed_m:0},
          {type:"finish",gate_m:13847,guide_m:13856,timed_m:13597}]
};

test("use exported distance, preserving guide stations before, during and after timing",()=>{
  const clock=timingFor(source,build,{frame:"local"});
  assert.equal(clock(0),-250);
  assert.equal(clock(250),0);
  assert.equal(clock(11500),11242);
  assert.equal(clock(13856),13597);
  assert.equal(clock(14006),13747);
  for(const m of [-1,NaN,"200",14007])assert.equal(clock(m),null);
  assert.equal(timingLabel(13840,clock),"13.581 km timed");
  assert.equal(timingLabel(13840),"≈ 13.59 km timed");
});

test("a missing or incompatible archive keeps estimates separate from the gate data",()=>{
  assert.equal(timingFor(source,build,{frame:"other"}),null);
  assert.equal(timingFor(source,null),null);
  assert.equal(timingFor(null,build),null);
  for(const diff of [{stage_sha256:"c".repeat(64)},{collision_sha256:"c".repeat(64)},
    {schema:"unknown"},{guide:"other"},{project:"other"},{max_error_m:.02},{frame:null},
    {length_m:13600},{guide_length_m:13997},{total_distance_m:13996},
    {clocks:[]},{clocks:[source.clocks[0],{...source.clocks[1],gate_m:13997}]},
    {samples:[[0,-250],[250,0],[250,50],[14006,13747]]},
    {samples:[[0,-250],[250,0],[251,-1],[14006,13747]]}]){
    assert.equal(timingFor({...source,...diff},build),null);
  }
});

test("timed jumps undo the exported curve, including an exactly rounded finish",()=>{
  const clock=timingFor(source,build);
  assert.equal(clock.label(35),"215 m to start");
  assert.equal(clock.label(250),"Timing line");
  assert.equal(clock.label(11500),"11.242 km timed");
  assert.equal(clock.label(13856),"Finish");
  assert.equal(clock.label(14006),"150 m past finish");
  assert.equal(clock.label(-1),"");
  assert.equal(clock.guideAtKm(0),250);
  assert.equal(clock.guideAtKm(11.242),11500);
  assert.equal(clock.guideAtKm(13.597),13856);
  for(const km of [NaN,-.001,13.598,Infinity,null,"0"])assert.equal(clock.guideAtKm(km),null);
  for(let m=0;m<13597;m+=7){
    assert.ok(Math.abs(clock(clock.guideAtKm(m/1000))-m)<1e-8);
  }
  const adjusted=structuredClone(source);
  adjusted.length_m=13596.883;
  adjusted.samples[3][1]=11738.883;
  adjusted.samples[4][1]=13596.883;
  adjusted.clocks[1].gate_m=13846.883;
  adjusted.clocks[1].timed_m=13596.883;
  const real=timingFor(adjusted,build);
  assert.equal(real.finishKm,13.597);
  assert.equal(real.guideAtKm(real.finishKm),13856);
  assert.equal(real.label(real.guideAtKm(real.finishKm)),"Finish");
});
