import {test} from "node:test";
import assert from "node:assert/strict";
import {cost,graph,groupInputs,liveStatus} from "./recipe.mjs";

const collision="a".repeat(64);
const review=number=>({number,collision,triangles:100,trees:5,ground_cover:2,package_bytes:1024,sections:2});
function row(id,options={},links=[],number=null){
  return {id,options,parents:[...new Set(links.map(x=>x[1]))],inputs:links.map(([kind,from])=>({kind,from})),
    review:number===null?null:review(number)};
}
const make=(...steps)=>graph({schema:1,steps});

test("control and planting are separate inputs to one hillside build",()=>{
  const map=make(
    row("b34"),row("b35",{FlankReference:"control"},[["flank_reference","b34"]]),
    row("b38"),row("b39",{GutterExtension:"both"},[["gutter_extension","b34"]]),
    row("b40",{MinamiStand:"plan",GutterExtension:"both",PlantPlan:"base"},[
      ["coping_control","b34"],["flank_reference","b39"],["plant_from","b35"],["minami_stand","b35"]]));
  const r=map.get("b40");
  assert.deepEqual(r.family,new Set(["b40","b39","b35","b34"]));
  assert.deepEqual(r.direct,["b39","b35"]);
  assert.equal(r.pivot,"b39");
  assert.equal(r.title,"Plant the toll hillside");
  assert.equal(map.get("b39").title,"Extend the gutters");
  assert.equal(groupInputs(r).length,3);
  assert.deepEqual(groupInputs(r).at(-1).labels,["Ground used to place vegetation","Hillside planting"]);
});

test("a new pigment and forest pass keep their own comparison parents",()=>{
  const map=make(row("raw"),row("paint",{WhiteReference:"raw"},[["white_reference","raw"]]),
    row("muted",{WhiteReference:"raw",GroveFinishReference:"paint"},
      [["white_reference","raw"],["grove_finish_reference","paint"]]));
  assert.equal(map.get("paint").title,"White paint");
  assert.equal(map.get("muted").title,"Muted forest");
  assert.equal(map.get("muted").pivot,"paint");
  assert.equal(groupInputs(map.get("muted")).at(-1).labels[0],"Original forest colour");
});

test("missing, duplicate or future steps and unlabelled controls are rejected",()=>{
  const a=row("dry"),b=row("next",{},[["control","dry"]]);
  for(const doc of [{schema:1,steps:[]},{schema:2,steps:[a]},null])assert.throws(()=>graph(doc));
  for(const bad of [[a,a],[b,a],[a,{...b,parents:[]}],[a,{...b,inputs:[]}],[a,{...b,parents:["dry","dry"]}],
    [row("../../dry")],[row(undefined)],[row("dry",[])],[a,{...b,inputs:[null]}]])
    assert.throws(()=>make(...bad),/recipe link/);
});

test("only matched ancestors and distinct archive numbers can support a package",()=>{
  const a=row("dry",{},[],2),b=row("next",{},[["coping_control","dry"]],3);
  assert.equal(make(a,b).size,2);
  assert.throws(()=>make(row("dry"),b),/archive/);
  for(const bad of [{number:2},{number:0},{number:10000},{package_bytes:1.2},{trees:-1},{collision:"short"}])
    assert.throws(()=>make(a,{...b,review:{...b.review,...bad}}),/archive/);
});

test("a preview is neither a capture nor an install",()=>{
  const history={builds:[{number:3,trees:5,plants:2,triangles:100,size:1024,collision,installed:true,captures:{start:"image"}}]};
  const a=row("b3",{},[],3);
  assert.equal(liveStatus(row("b3"),history),"Planned");
  assert.equal(liveStatus(a,null),"Build 3 · Archived");
  assert.equal(liveStatus(a,history),"Build 3 · Installed at check · Start captured");
  for(const mismatch of [{number:4},{trees:4},{plants:0},{triangles:1},{size:7},{collision:"b".repeat(64)}])
    assert.equal(liveStatus(a,{builds:[{...history.builds[0],...mismatch}]}),"Build 3 · Archived");
  history.builds[0].installed=false;
  assert.equal(liveStatus(a,history),"Build 3 · Archived · Start captured");
});

test("measured cost and collision deltas require two archives",()=>{
  const a=row("dry",{},[],2),b=row("next",{},[],3);
  assert.equal(cost(row("planned"),a),"");
  assert.equal(cost(b),"");
  b.review.triangles+=1200;
  b.review.package_bytes-=10;
  assert.equal(cost(b,a),"Compared with dry · +1,200 triangles, −10 bytes. Collision unchanged.");
  b.review.collision="b".repeat(64);
  assert.match(cost(b,a),/Collision differs/);
});
