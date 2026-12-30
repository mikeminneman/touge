import assert from "node:assert/strict";
import test from "node:test";
import { grade, nearestStation, planScale, previewPath, validate } from "./geotiff.mjs";

const data = {
  project:"route-3", name:"Sample", crs:"EPSG:27700", vertical:"Synthetic metres",
  credits:["Own track", "Generated heights"], width_m:5, resolution_m:[1,1],
  samples:[[0,220000,480000,10], [10,220010,480000,11], [30,220010,480020,10]],
  timing:[4.1,10,20,27], warnings:["Check width"],
};

test("project selection stays inside the generated project directory", () => {
  assert.equal(previewPath("route-3"), "generated/projects/route-3/geotiff.json");
  for (const id of [null, "", "../pass", "foo/bar", "a\\b", "a%2fb", "x?y", "x#y"])
    assert.throws(() => previewPath(id), /project ID/);
});

test("refuse foreign projects, incomplete provenance and unphysical units", () => {
  assert.equal(validate(data,"route-3"), data);
  assert.throws(() => validate(data,"other"), /another project/);
  for (const change of [{credits:["x"]}, {vertical:" "}, {resolution_m:[0,1]}, {width_m:-2}])
    assert.throws(() => validate({...data,...change},data.project), /metadata/);
});

test("comparison heights must match the number of stations", () => {
  const paired = {...data,ground_z:[10,12,10]};
  assert.equal(validate(paired,data.project),paired);
  for (const ground_z of [null,[10,11],[10,NaN,10],["10",11,10]])
    assert.throws(() => validate({...data,ground_z},data.project), /ground profile/);
});

test("the four timing gates must increase within the preview stations", () => {
  for (const timing of [[0,30], [0,10,10,30], [-1,10,20,27], [4,10,20,31], [0,5,NaN,10]])
    assert.throws(() => validate({...data,timing},data.project), /timing gates/);
  for (const samples of [[], [[0,0,0,0],[0,1,1,1]], [[0,0,0,0],[30,1,1,null]],
      [[0,0,0,0],[30,0,0,1]], [[10,0,0,0],[30,1,1,2]]])
    assert.throws(() => validate({...data,samples},data.project), /coordinates/);
});

test("grade uses five metres each side with shorter windows at both ends", () => {
  assert.equal(grade(data.samples,0),10);
  assert.equal(grade(data.samples,10),2.5);
  assert.equal(grade(data.samples,30),-5);
});

test("the route plan keeps grid north up and the same scale on each axis", () => {
  const {point,scale} = planScale(data.samples,480,340);
  const [x,y] = point(220000,480000);
  assert.deepEqual(point(220010,480020), [x+10*scale,y-20*scale]);
  for (const point2 of [[0,20], [20,0]]) {
    const straight = planScale([[0,0,0,0],[20,...point2,0]],320,260);
    assert.ok(Number.isFinite(straight.scale));
  }
});

test("plan cursor finds the nearest point between samples and stops at endpoints", () => {
  const points = [[10,40],[20,40],[20,20]];
  const pick = (x,y) => nearestStation(data.samples,points,x,y);
  assert.equal(pick(5,45),0);
  assert.equal(pick(12.5,39),2.5);
  assert.equal(pick(23,34),16);
  assert.equal(pick(25,15),30);
});
