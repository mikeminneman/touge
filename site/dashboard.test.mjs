// node --test site/dashboard.test.mjs (Node 22.12+)
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { milestones, tasks, statuses, effectiveStatus, taskSummary } from "./plan.js";
import { prepareRoute, cursorAt } from "./map.js";
import { bounds, localMap, projectFeature, scaleStep } from "./geography.js";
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
