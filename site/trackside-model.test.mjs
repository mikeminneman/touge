import test from "node:test";
import assert from "node:assert/strict";
import {available,settings,share,variant} from "./trackside-model.mjs";

const bank={total:13996.757};
const full={...bank,previous:true,coatings:{versions:{weathered:{},compact:{}}}};
test("trackside shows only comparisons included in the selected snapshot",()=>{
  assert.deepEqual(available(bank).map(t=>t[0]),["ash","exit","reverse","start","fuji","north","check"]);
  assert.equal(settings(bank,"?take=crest").key,"ash");
  assert.equal(settings(bank,"?take=rail").key,"ash");
  assert.equal(settings(full,"?take=crest").compare,"grove");
  assert.equal(settings(full,"?take=crest").height,.965);
  assert.equal(settings(full,"?take=rail").finish,"weathered");
  assert.equal(settings(full,"?take=rail&finish=compact").finish,"compact");
});
test("trackside keeps versioned, shareable controls and bounds the route",()=>{
  for(const shot of available(full)){
    const pose=settings(full,"?take="+shot[0]+"&shade=0&split=.202&finish=compact&speed=23&trees=0");
    assert.deepEqual(settings(full,share(pose)),pose);
  }
  const pose=settings(full,"?m=15000&take=north&air=NaN&split=-4&yaw=180&finish=constructor");
  assert.equal(pose.d,bank.total);
  assert.equal(pose.air,.65);
  assert.equal(pose.yaw,130);
  assert.equal(pose.split,0);
  assert.equal(pose.back,true);
  assert.equal(pose.finish,"weathered");
  for(const invalid of ["..","v100","v0","v22/x","control12"])assert.equal(variant("?v="+invalid),"v1");
  for(const value of ["v1","v2","v99","control13"])assert.equal(variant("?v="+value),value);
});
