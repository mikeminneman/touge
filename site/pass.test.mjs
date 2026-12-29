import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import {atAnchor, buildRows, comparison, gutterAt, gutterEvidence, inspectionCameras, laneOffset, plot, reviewCamera, rightDropAt, routeFiles, sample, sameScene, stripeAt, traces} from "./pass.js";

test("the side-road inspection view stays at its registered guide point",()=>{
  const model={project:"skyline",guide:"skylines",frame:"a4d5ebe7fbf8424ccc68"};
  const {branch}=inspectionCameras(model,true);
  assert.ok(branch.lateral < -10);
  const path=[[12,0,0,0,0,0,0,branch.guide-5],[24,0,0,0,0,0,0,branch.guide+5]];
  assert.ok(atAnchor(branch,path,18.0001));
  assert.equal(atAnchor(branch,path,19),false);
  assert.equal(atAnchor(branch,path,17),false);
  assert.ok(atAnchor({lateral:0},path,24));
  assert.deepEqual(inspectionCameras(model,false),{});
  for (const changed of [{project:"hakone"},{guide:"other"},{frame:"unknown"}])
    assert.deepEqual(inspectionCameras({...model,...changed},true),{});
});

test("the local shoulder notice uses the surveyed route and guide, including both approaches", () => {
  const model = {project:"skyline",guide:"skylines",frame:"a4d5ebe7fbf8424ccc68"};
  for (const m of [9909,9929,9947.6,9954,9974]) assert.ok(rightDropAt(model,m));
  for (const m of [9908.99,9974.01,NaN,"9948"]) assert.equal(rightDropAt(model,m),false);
  for (const changed of [{frame:"changed"},{project:"koji"},{guide:"another"}])
    assert.equal(rightDropAt({...model,...changed},9947.6),false);
  const page = readFileSync(new URL("pass.html",import.meta.url),"utf8");
  assert.match(page,/id="right-drop" href="right-drop.html"[^>]*hidden/);
  const evidence = readFileSync(new URL("right-drop.html",import.meta.url),"utf8");
  assert.match(evidence,/m=9947\.6/);
  assert.match(evidence,/48\.6 cm/);
});

test("a camera can follow an archived playtest and only a local numbered folder",()=>{
  assert.equal(comparison(new URLSearchParams()).dir,"reference/");
  assert.deepEqual(comparison(new URLSearchParams("vs=8")),{dir:"history/b8/",label:"Build 8",number:8});
  for(const vs of ["0","08","-2","b9","3.0","../","10000"]) assert.throws(()=>comparison(new URLSearchParams({vs})));
});

test("shared review cameras restore angle, visibility and layer controls", () => {
  const opts=reviewCamera(new URLSearchParams("yaw=32.15&pitch=3&trees=0&clear=1"),{});
  assert.deepEqual(opts,{yaw:32.15,pitch:3,grade:[1,1,.38,0],trees:false,rail:true});
  const safe=reviewCamera(new URLSearchParams("yaw=NaN&pitch=999"),{yaw:180,pitch:-6});
  assert.deepEqual([safe.yaw,safe.pitch,safe.grade[2]],[180,70,1]);
});

test("merge counts and collision counts stay separate in build comparisons", () => {
  const rows=buildRows({triangles:6471765,physics:4737504},{triangles:2500000,visual_bytes:1572864});
  assert.deepEqual(rows[0],["Merged visual triangles","6,471,765","2,500,000"]);
  assert.deepEqual(rows[2],["Visual export","—","1.5 MiB"]);
  assert.deepEqual(rows[3],["Collision triangles","4,737,504","—"]);
});

test("prepared scenery must share the survey frame and local origin", () => {
  const ride={frame:"registered",origin:[43000,-82000,900]};
  const stage={...ride,trees:[],meshes:[{kind:"road"}]};
  assert.ok(sameScene(ride,stage));
  for (const changed of [undefined,{frame:"stale"},{origin:[43000,-82000,900.03]},{meshes:[]},{trees:null}]) {
    assert.equal(sameScene(ride,changed && {...stage,...changed}),false);
  }
});

const rows = [[0,0,0,0,7,1,2,2000], [10,0,-10,1,8,2,2,2009], [14,4,-10,1,8,3,2,2014]];

test("the ride uses stripe metres with distinct guide labels", () => {
  assert.deepEqual(sample(rows,-5),rows[0]);
  assert.deepEqual(sample(rows,21),rows.at(-1));
  assert.deepEqual(sample(rows,5),[5,0,-5,.5,7.5,1.5,2,2004.5]);
});

test("a guide jump finds the corresponding stripe station and clamps outside the ride", () => {
  assert.equal(stripeAt(rows,0),0);
  assert.equal(stripeAt(rows,2100),14);
  for (const [guide,stripe] of [[2000,0],[2004.5,5],[2009,10],[2011.5,12],[2014,14]]) {
    assert.equal(stripeAt(rows,guide),stripe);
    assert.equal(sample(rows,stripe)[7],guide);
  }
});

const singleLane = [[560,883],[4920,5070],[12848,13005]];
test("the camera centres at both toll gates and Kojiri, with 15 m transitions", () => {
  for (const [a,b] of singleLane) {
    for (const guide of [a,(a+b)/2,b]) assert.equal(Math.abs(laneOffset(singleLane,guide,7)),0);
    for (const guide of [a-7.5,b+7.5]) assert.equal(laneOffset(singleLane,guide,7),-.725);
    for (const guide of [a-15,b+15]) assert.equal(laneOffset(singleLane,guide,7),-1.45);
  }
  assert.equal(laneOffset([],0,7),-1.45);
  assert.ok(Math.abs(laneOffset(singleLane,20,3)+.4)<1e-9);
  assert.equal(Math.abs(laneOffset(singleLane,20,2)),0);
});

const ride = new URL(routeFiles("skyline").ride+"index.json",import.meta.url);
test("the continuous ride keeps review, roof and join warnings registered to guide jumps", {
  skip: !existsSync(ride)
}, () => {
  const model = JSON.parse(readFileSync(ride));
  assert.equal(model.project,"skyline");
  assert.deepEqual(model.single_lane,singleLane);
  const warnings = guide => {
    const s = stripeAt(model.path,guide);
    assert.ok(Math.abs(sample(model.path,s)[7]-guide)<1e-6);
    return model.warnings.filter(([a,b]) => a<=s && s<=b).map(row => row[2]);
  };
  for (const guide of [22,749,4973,12939,13995]) assert.ok(warnings(guide).includes("Reviewed lane path"));
  for (const guide of [749,12939]) assert.ok(warnings(guide).includes("Interpolated elevation"));
  for (const guide of [7900,10300]) assert.ok(warnings(guide).includes("Shared survey join"));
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
