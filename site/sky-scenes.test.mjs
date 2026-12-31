import test from "node:test";
import assert from "node:assert/strict";
import {initialView,recallView,activeScene,scenes,sceneOptions} from "./sky-scenes.mjs";
import {viewState,viewURL} from "./growth-model.mjs";

test("every driver preset has an explicit ordinary URL, and no extra clearance trial",()=>{
  for(const {key} of scenes){
    const scene=initialView("scene="+key,true,true);
    assert.equal(activeScene(scene),key);
    assert.equal(activeScene(viewState(viewURL(scene),true,true)),key);
    for(const name of ["habitat","horizon","horizon2","horizon3","stone","plinth","blades"])
      assert.equal(scene[name],false,name);
    assert.ok(!scene.fineTufts||scene.tufts);
    assert.ok(!scene.wetTips||scene.understory);
  }
  assert.throws(()=>sceneOptions("constructor"));
});
test("driver can hold an angle, scrub the storm and switch back to V9",()=>{
  const before=initialView("m=3498&yaw=24&side=2.75&mode=split&width=1280&split=73&fov=89&stone=1",true);
  const next=recallView("shower",before,true);
  for(const key of ["m","yaw","lateral","resolution","split","fov","mode"])assert.equal(next[key],before[key]);
  assert.ok(!next.animate&&next.cycle&&next.rain&&next.mirror&&next.phase===14&&!next.stone);
  assert.ok(recallView("shower",before).animate);
  const dry=recallView("v9",next);
  assert.equal(dry.mode,"after");
  assert.ok(!dry.rain&&!dry.foliage&&!dry.crest&&!dry.fineTufts);
  const hand=initialView("scene=shower&phase=23&height=3",true);
  assert.equal(hand.phase,23);assert.equal(hand.animate,false);assert.equal(hand.height,3);
  hand.cycle=false;assert.equal(activeScene(hand),"");
});
test("a missing registration and legacy links bypass the scene shortcuts",()=>{
  for(const q of ["m=1&wind=.4","scene=constructor","scene=unknown","mode=bare&tufts=1"]){
    assert.deepEqual(initialView(q,true,false),viewState(q,true,false));
  }
  assert.deepEqual(initialView("scene=mist",false,false),viewState("",false,false));
});

import {matchSetting} from "./sky-controls.mjs";
test("the extended drives agree on coverage, while the storm alone wets the road",()=>{
  const camera=initialView("scene=daylight&m=8968&yaw=32&pitch=-8",true);
  for(const key of ["tour","storm","sunset","july","autumn","inversion"]){
    const scene=recallView(key,camera,true);
    assert.equal(activeScene(scene),key);
    for(const name of ["returnTrees","horizonCache","reliefJoin","trim","meadowSoft","cardEdges","stand","cloudDome","second","shoulder2","sprays","atlasEdges","lake","landmark","gain","glass","soilface","rim","brush","threshold","footing","ink","cast","course"])
      assert.ok(scene[name],name);
    assert.equal(scene.cover,1);
    assert.equal(scene.autumnZones,key==="autumn");
    assert.equal(scene.autumnVista,key==="autumn");
    assert.equal(scene.valley,key==="inversion");
    assert.equal(scene.wetGrain,key==="storm");
    assert.equal(scene.impacts,key==="storm");
    assert.ok(!scene.wire&&!scene.hollow&&!scene.edge&&!scene.ridgeHedge);
    for(const name of ["front","veil","cycle","mirror","wetAprons","runoff","rain","filmEdges"])assert.equal(scene[name],key==="storm");
    assert.equal(scene.yaw,32);
    assert.ok(!scene.animate&&!scene.terrace&&!scene.ledge&&!scene.rubble&&!scene.toe);
  }
  for(const key of ["front","veil","cycle","returnTrees","horizonCache","trim","cardEdges"])assert.ok(!camera[key]);
});
test("the lab search matches words in any order without interpreting a regular expression",()=>{
  assert.ok(matchSetting("   Rain   MOVING ","Moving weather and rain"));
  assert.ok(matchSetting("","Anything"));
  assert.ok(!matchSetting("[","Anything"));
  assert.ok(!matchSetting("rain sunshine","Moving weather and rain"));
});
