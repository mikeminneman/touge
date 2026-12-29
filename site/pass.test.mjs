import test from "node:test";
import assert from "node:assert/strict";
import {gutterAt, gutterEvidence, plot, routeFiles, sample, traces} from "./pass.js";

const rows = [[0,0,0,0,7,1,2,2000], [10,0,-10,1,8,2,2,2009], [14,4,-10,1,8,3,2,2014]];

test("the ride uses stripe metres with distinct guide labels", () => {
  assert.deepEqual(sample(rows,-5),rows[0]);
  assert.deepEqual(sample(rows,21),rows.at(-1));
  assert.deepEqual(sample(rows,5),[5,0,-5,.5,7.5,1.5,2,2004.5]);
});

test("the map is north up and the profile spans the final station", () => {
  const {plan,profile,span} = plot(rows);
  assert.equal(span,14);
  assert.ok(plan(rows[0])[1] < plan(rows[1])[1]);
  assert.ok(plan(rows[1])[0] < plan(rows[2])[0]);
  assert.equal(profile(rows[2])[0],1000);
});

test("route assets stay under their own local project", () => {
  for (const id of [null, "", "../skyline", "road?a", "a/b"]) assert.throws(() => routeFiles(id));
  assert.deepEqual(routeFiles("north_1"), {ride:"generated/projects/north_1/ride/",reviews:"generated/projects/north_1/"});
  assert.equal(routeFiles("hakone").reviews,"");
});

const runs = [
  {side:"left",samples:[[10,10,2,0],[15,15,2,0]]},
  {side:"right",samples:[[13,13,-2,0],[18,18,-2,0]]},
];
test("gutter jumps wrap and opposite traces can overlap", () => {
  assert.deepEqual(gutterAt([],3),{sides:[],next:undefined});
  assert.deepEqual(gutterAt(runs,10),{sides:["left"],next:runs[1]});
  assert.deepEqual(gutterAt(runs,14),{sides:["left","right"],next:runs[0]});
  assert.deepEqual(gutterAt(runs,19),{sides:[],next:runs[0]});
});
test("separate overlap support from missing check data", () => {
  const data = [{...runs[0], median_dip_m:.0776, holdout_windows:11, holdout_dips:7},runs[1]];
  assert.equal(gutterEvidence(data,14),"left · 7.8 cm dip · 7/11 checks / right · insufficient returns to check");
  assert.equal(gutterEvidence(data,20),"No trace here");
});
test("project survey centres in the road camera and hide runs behind the eye", () => {
  const opts = {height:1,lateral:0,yaw:0,pitch:0,distance:0,fov:90};
  const path = [[0,0,0,0],[25,25,0,0]];
  assert.equal(traces(runs.slice(0,1),path,opts,800,400),"M320.0,240.0L346.7,226.7");
  assert.equal(traces(runs,path,{...opts,distance:20},800,400),"");
  assert.match(traces(runs,path,{...opts,distance:20,yaw:180},800,400),/^M480.0,240.0/);
});
