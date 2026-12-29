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
