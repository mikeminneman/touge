// node --test site/dashboard.test.mjs (Node 22.12+)
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { milestones, tasks, statuses, effectiveStatus, taskSummary } from "./plan.js";
import { prepareRoute, cursorAt } from "./map.js";
import { bounds, localMap, projectFeature, scaleStep } from "./geography.js";
import {camera, closest, position, railAt, trackMatch, unpack} from "./stage-model.mjs";
import { measurements } from "./measurements.js";

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const data = read("progress.json");
const route = read(data.route);
const ids = new Set(tasks.map(t => t.id));

test("all status references resolve to one task under a milestone, epic and story", () => {
  assert.equal(ids.size, tasks.length);
  for (const t of tasks) {
    assert.ok(t.id.startsWith(`${t.milestone}.`));
    assert.ok(t.epic && t.story && t.title);
  }
  for (const [id, status] of Object.entries(data.status)) {
    assert.ok(ids.has(id), id);
    assert.ok(Object.hasOwn(statuses, status), status);
  }
  for (const m of milestones) assert.ok(tasks.some(t => t.milestone === m.id));
  for (const d of [...data.demos, ...data.updates]) {
    assert.ok(milestones.some(m => m.id === d.milestone));
  }
});

test("browser edits supersede their original value only", () => {
  const edit = { "1.2": { base: "active", status: "done" } };
  assert.equal(effectiveStatus({ "1.2": "active" }, edit)["1.2"], "done");
  assert.equal(effectiveStatus({ "1.2": "blocked" }, edit)["1.2"], "blocked");
  assert.equal(effectiveStatus({}, edit)["1.2"], "todo");
  const sample = [{id: "1.1"}, {id: "1.2"}];
  const result = taskSummary(sample, { "1.1": "done", "1.2": "blocked" });
  assert.deepEqual(result, { done: 1, total: 2, state: "blocked", percent: 50 });
  assert.equal(taskSummary(sample, { "1.1": "done", "1.2": "done" }).state, "done");
});

test("overview cursor follows the checked-in route through all three landmarks", () => {
  assert.deepEqual(route, read("../routes/hakone.geojson"));
  const track = prepareRoute(route, data.pilot);
  assert.ok(track.points.every(([x,y]) => x > 0 && x < 800 && y > 0 && y < 480));
  if (data.pilot) {
    assert.ok(track.pilot.points.split(" ").length > 2);
    assert.ok(track.pilot.middle > 0 && track.pilot.middle < 1);
  }
  for (const mark of track.marks) {
    const cursor = cursorAt(track, mark.km / track.km);
    assert.ok(Math.hypot(mark.x - cursor.x, mark.y - cursor.y) < .3);
  }
});

test("scenery coordinates round-trip with north up, preserving multipart areas and holes", () => {
  const map = localMap([138.98, 35.23]);
  for (const original of route.geometry.coordinates) {
    const roundTrip = map.toGeo(map.toMap(original));
    assert.ok(Math.abs(original[0] - roundTrip[0]) < 1e-10);
    assert.ok(Math.abs(original[1] - roundTrip[1]) < 1e-10);
  }
  assert.ok(map.toMap([138.98,35.24])[1] < 0);
  const polygon = [[0,0],[0,8],[8,8],[8,0],[0,0]];
  const hole = [[1,1],[4,1],[4,4],[1,4],[1,1]];
  const part = polygon.map(([x,y]) => [x+10,y]);
  const fixture = {
    geometry: { type: "Point", coordinates: [6,6] },
    properties: { footprint: { type: "MultiPolygon", coordinates: [[polygon,hole],[part]] } },
  };
  const result = projectFeature(fixture, point => point);
  assert.deepEqual(result.anchor, [6,6]);
  assert.deepEqual(result.polygons[0][1], hole);
  assert.deepEqual(result.box, [[0,0],[18,8]]);
  assert.equal(scaleStep(370), 200);
});

const local = "generated/scenery.geojson";
test("every generated candidate has a selectable location, source and score", {
  skip: !existsSync(new URL(local, import.meta.url)),
}, () => {
  const map = localMap([138.98,35.23]);
  const detections = read(local).features.map(f => projectFeature(f, map.toMap));
  assert.ok(detections.length);
  assert.equal(new Set(detections.map(f => f.id)).size, detections.length);
  for (const { anchor, box, p } of detections) {
    assert.ok(p.source && p.attribution && p.category);
    assert.ok(Number.isFinite(p.confidence) && p.confidence >= 0 && p.confidence <= 1);
    assert.deepEqual(bounds([...box, anchor]), box);
  }
});

const summary = "generated/summary.json";
test("local report cards render four measurements for milestones 1–4", {
  skip: !existsSync(new URL(summary, import.meta.url)),
}, () => {
  for (const id of [1, 2, 3, 4]) {
    const result = measurements(id, read(summary));
    assert.equal(result.rows.length, 4);
    assert.ok(result.rows.every(([label, value]) => label && value && !value.includes("NaN")));
  }
});

test("the last tree review maps exactly to this scenery and never overstated the placed count", {
  skip: !existsSync(new URL("generated/tree-review.json", import.meta.url)),
}, async () => {
  const {createHash} = await import("node:crypto");
  const raw = readFileSync(new URL(local,import.meta.url));
  const {scenery_sha256, states, by_reference, copied_bytes} = read("generated/tree-review.json");
  assert.equal(createHash("sha256").update(raw).digest("hex"),scenery_sha256);
  const trees = JSON.parse(raw).features.filter(f => f.properties.category === "tree");
  assert.ok(trees.every(f => Object.hasOwn(states, f.id)));
  assert.equal(trees.filter(f => states[f.id] === "placed").length,by_reference);
  assert.equal(copied_bytes,0);
});

test("linear survey objects retain their geographic trace and a selectable anchor", () => {
  const map = localMap([138.98,35.23]);
  const coordinates = [[138.98,35.23,870],[138.981,35.23,869],[138.982,35.23,868]];
  const item = projectFeature({id:"line",properties:{category:"guardrail"},
    geometry:{type:"LineString", coordinates}}, map.toMap);
  assert.equal(item.lines.length,1);
  assert.equal(item.lines[0].length,3);
  assert.deepEqual(item.anchor, map.toMap(coordinates[1]));
  assert.ok(item.lines[0].every(p => p.length === 2 && p.every(Number.isFinite)));
});

const roadside = "generated/roadside-review.json";
test("private samples and build decisions match the survey and the checked photo manifest", {
  skip: !existsSync(new URL(roadside, import.meta.url)),
}, async () => {
  const {createHash} = await import("node:crypto");
  const sha = path => createHash("sha256").update(readFileSync(new URL(path, import.meta.url))).digest("hex");
  const {rows, samples, summary, sightlines} = read(roadside);
  assert.equal(summary.scenery_sha256,sha(local));
  const lines = new Map(read(local).features.filter(f =>
    ["guardrail", "retaining_wall"].includes(f.properties.category)).map(f => [f.id, f]));
  assert.deepEqual(new Set(rows.map(r => r.id)),new Set(lines.keys()));
  for (const r of rows) {
    const f = lines.get(r.id);
    assert.equal(f.properties.category, r.category);
    if (r.status === "placed") {
      assert.equal(f.geometry.type,"LineString");
      assert.ok(f.properties.preview || f.properties.partial_preview);
      if (f.properties.partial_preview) assert.ok(r.clearance_m >= .25);
      if (r.offset_max_m) assert.ok(!f.properties.override && r.offset_max_m <= .70);
    }
  }
  for (const [name, id] of Object.entries(samples)) {
    assert.equal(rows.find(r => r.id === id).status,"placed");
    assert.ok(existsSync(new URL("generated/" + name, import.meta.url)));
  }
  assert.ok(sightlines.views.every(v => v.targets.length <= sightlines.target_count));
  const manifest = read("../routes/hakone.references.json");
  assert.deepEqual(manifest,read("generated/references.json"));
  for (const p of manifest.photos) assert.equal(sha("generated/references/" + p.file), p.sha256);
});


const driveReview = "generated/drive-review.json";
test("private drive frames and terrain belong to the prepared pilot", {
  skip: !existsSync(new URL(driveReview, import.meta.url)) || !existsSync(new URL(roadside, import.meta.url)),
}, () => {
  const drive = read(driveReview), build = read(roadside);
  assert.equal(drive.frame, build.frame);
  assert.equal(drive.coverage.side, build.coverage.side);
  assert.ok(Math.abs(drive.coverage.length - build.coverage.length) < 0.01);
  assert.ok(drive.shots.length > 0);
  for (const shot of drive.shots) {
    assert.match(shot.src, /^generated\/drive[0-9]+\/[0-9]+\.(jpg|png)$/);
    assert.ok(existsSync(new URL(shot.src, import.meta.url)));
    if (shot.timed_m != null) {
      assert.ok(shot.timed_m >= 0 && shot.timed_m <= drive.coverage.length);
      assert.ok(Number.isFinite(shot.station_m));
    }
  }
  if (build.satellite) {
    assert.deepEqual(build.satellite.scenes, read("../routes/hakone.satellite.json").scenes);
    assert.ok(existsSync(new URL("generated/terrain-material.png", import.meta.url)));
  }
});

test("stage camera follows the graded midpoint in ENU with positive yaw to the right", () => {
  const p=[[-4, 0,-4,-1], [0,0,0,0], [8,0,8,2]];
  assert.deepEqual(position(p,2),[0,2,.5]);
  assert.deepEqual(position(p,-10),[0,-4,-1]);
  const c=camera(p,2,{height:1.5,yaw:0,pitch:0,lateral:1});
  assert.ok(Math.abs(c.eye[0]-1)<1e-9 && c.eye[2]===2);
  assert.ok(Math.abs(c.forward[2]/c.forward[1]-.25)<1e-9);
  const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
  assert.ok(Math.abs(dot(c.forward,c.up))<1e-9 && Math.abs(dot(c.forward,c.right))<1e-9);
  assert.ok(camera(p,0,{height:2,yaw:90,pitch:0,lateral:0}).forward[0]>.95);
});

test("frame pairing respects the HUD stop, tolerance, route identity and placement gaps", () => {
  const shots=[{timed_m:38},{timed_m:155},{timed_m:null}];
  assert.equal(closest(shots,153),1);
  assert.equal(closest(shots,null),-1);
  assert.equal(closest(shots,300),-1);
  const coverage={length:300,spans:[{from:10,to:23,method:"raised_return_continuation",offset:.1}],gaps:[[0,10],[23,300]]};
  assert.match(railAt(coverage,15),/Inferred rail · shifted/);
  assert.match(railAt(coverage,38),/Opening/);
  const d={frame:"surveyA",coverage};
  assert.equal(trackMatch(d,{frame:"surveyB",length:300}),false);
  assert.equal(trackMatch(d,{frame:d.frame,length:301}),false);
  assert.equal(trackMatch(d,{frame:d.frame,length:300.001}),true);
});

test("viewer rejects incomplete stage buffers and unknown vertex indices", () => {
  const data=new ArrayBuffer(3*32+12), spec={vertices:3,indices:3};
  new Uint32Array(data,96).set([0,1,2]);
  assert.equal(unpack(data,spec).points.length,24);
  assert.throws(()=>unpack(data.slice(0,-1),spec),/size/);
  new Uint32Array(data,96)[2]=3;
  assert.throws(()=>unpack(data,spec),/index/);
});

const previewDir = "generated/stage-preview/";
const currentDrive = "generated/drive04/review.json";
test("local 3D layers and both capture sets match the prepared survey", {
  skip: ![previewDir+"index.json",currentDrive,driveReview].every(p=>existsSync(new URL(p,import.meta.url))),
}, async () => {
  const {createHash}=await import("node:crypto");
  const idx=read(previewDir+"index.json"), drive=read(currentDrive);
  assert.ok(trackMatch(drive,idx) && trackMatch(drive,read(driveReview)));
  assert.ok(idx.path[0][0]<0 && idx.path.at(-1)[0]>idx.length);
  assert.equal(idx.axes,"ENU");
  assert.equal(idx.hashes["scenery.geojson"],read(roadside).summary.scenery_sha256);
  assert.ok(idx.path.every((v,i)=>v.length===4 && v.every(Number.isFinite) && (!i || v[0]>idx.path[i-1][0])));
  const kinds = new Set(idx.meshes.map(m=>m.kind));
  for(const kind of ["ground","road","paint","wall","rail","vista","water"]) assert.ok(kinds.has(kind));
  for(const m of idx.meshes) {
    for(const [name,hash] of [[m.file,m.sha256],[m.texture,m.texture_sha256]]) {
      if(!name) continue;
      assert.match(name,/^[a-z0-9_-]+\.(bin|png)$/i);
      const buf=readFileSync(new URL(previewDir+name,import.meta.url));
      assert.equal(createHash("sha256").update(buf).digest("hex"),hash);
      if(name===m.file) assert.equal(buf.length,m.vertices*32 + m.indices*4);
    }
  }
  for(const shot of drive.shots) {
    assert.match(shot.src,/^generated\/drive04\/[0-9]+\.(jpg|png)$/);
    assert.ok(existsSync(new URL(shot.src,import.meta.url)));
  }
});
