import test from "node:test";
import assert from "node:assert/strict";
import {available,settings,share,variant,motion,summary} from "./trackside-model.mjs";

const bank={total:13996.757};
test("a matched grove finish only exposes the registered forest views",()=>{
  const data={...bank,earlier:{},previous:true,groveFinish:{size:512}};
  const rows=available(data);
  assert.deepEqual(rows.map(t=>t[0]),["crest","climb","edge"]);
  assert.equal(settings(data,"?take=ash").key,"crest");
  assert.equal(settings(data,"?take=edge").back,true);
  for(const r of motion(data,"grove")){
    assert.deepEqual(r.views.map(p=>p.d),[245.93,324,404]);
    assert.ok(r.views.every(p=>p.compare==="grove"));
  }
});
const full={...bank,previous:true,coatings:{versions:{weathered:{},compact:{}}}};
test("paired banks retain the calibrated start, side, reverse and summit views",()=>{
  const paired={...bank,earlier:{swaps:110}};
  assert.equal(settings(paired,"").key,"start");
  assert.equal(settings(paired,"?take=screen").height,.965);
  assert.equal(settings(paired,"?take=return").back,true);
  assert.deepEqual(motion(paired,"cover")[0].views.map(s=>s.key),["start","screen","return","ash","fuji"]);
  for(const [k] of available(paired)){
    const p=settings(paired,"?take="+k+"&split=.778");
    assert.deepEqual(settings(paired,share(p)),p);
  }
});
test("timing rotates three identical passes with one changed layer",()=>{
  const sequence=motion(full,"finish");
  assert.deepEqual(sequence.map(r=>r.name),["before","weathered","compact","weathered","compact","before","compact","before","weathered"]);
  for(const run of sequence){
    assert.deepEqual(run.views.map(v=>v.d),[2825,6824,3275,7045]);
    assert.ok(run.views.every(v=>v.compare==="finish"&&v.trees&&v.shadows&&v.split===Number(run.name==="before")));
    if(run.name!=="before")assert.ok(run.views.every(v=>v.finish===run.name));
  }
  assert.deepEqual(motion(full,"cover")[0].views.map(v=>v.key),["start","ash","reverse","north","check"]);
  assert.equal(motion(full,"grove").length,6);
  assert.throws(()=>motion(bank,"grove"),/Missing comparison/);
});
test("time summaries retain hitches and use a nearest-rank p95",()=>{
  const rows=Array.from({length:20},(_,i)=>({ms:i===3?44:i+1,d:100+i,triangles:150-i,calls:i}));
  assert.deepEqual(summary(rows),{median:11,p95:20,hitches:1,worst:rows[3],tris:150,draws:19});
  assert.throws(()=>summary([{ms:0}]),/No valid/);
});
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
