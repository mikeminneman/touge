// Run with node --test site/width.test.mjs. The final test also checks a local build.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import {
  anchorsFrom, elevation, filterRuns, findAnchor, nearest, nextReview, patch, previewEdges,
  reviewAt, shoulder,
} from "./width-model.js";

const data = {
  version: 1, project: "hakone", frame: "fixture",
  rows: Array.from({length: 11}, (_, s) => ({
    s, auto: [3, 3.1], edge: [3, 3.1], line: [2.8, 2.9], bank: .05, crown: -.01,
  })),
};
const anchor = { s: 2, side: "left", distance: 3.7, radius: 2, note: "Drain lip" };

test("stationing handles nonuniform spacing, midpoint ties and endpoints", () => {
  const rows = [{s:0},{s:1.5},{s:2}];
  assert.equal(nearest(rows, -50), 0);
  assert.equal(nearest(rows, 1.75), 1);
  assert.equal(nearest(rows, 1.76), 2);
  assert.equal(nearest(rows, 930), 2);
});

test("a correction affects its own edge with a cosine taper and is never applied twice", () => {
  const rows = structuredClone(data.rows);
  const left = previewEdges(rows, [anchor]);
  assert.deepEqual(left[0], [3,3.1]);
  assert.ok(Math.abs(left[1][1] - 3.4) < 1e-9);
  assert.deepEqual(left[2], [3,3.7]);
  assert.deepEqual(left[4], [3,3.1]);
  rows.forEach((row, i) => row.edge = left[i]);
  assert.deepEqual(previewEdges(rows, [anchor]), left);
  assert.deepEqual(previewEdges(rows, [])[2], [3,3.1]);
  assert.equal(findAnchor(rows,[anchor],2,"left"), anchor);
  assert.equal(findAnchor(rows,[anchor],2,"right"), undefined);
});

test("corrections round-trip and preserve sides, anchor spacing and survey identity", () => {
  const other = {...anchor, side:"right", distance:2.9};
  const adjacent = {...anchor, s:5, radius:3, distance:3.5};
  const file = patch(data, [other, anchor, adjacent]);
  assert.deepEqual(anchorsFrom(data, JSON.parse(JSON.stringify(file))), file.anchors);
  assert.deepEqual(previewEdges(data.rows, file.anchors)[2], [2.9,3.7]);
  for (const change of [{version:2},{frame:"new"},{project:"elsewhere"},{anchors:null}]) {
    assert.throws(() => anchorsFrom(data, {...file, ...change}), /survey frame/);
  }
  for (const change of [
    {s:-1}, {s:11}, {side:"centre"}, {radius:51}, {radius:1}, {distance:"3"},
    {distance:0}, {distance:5.9}, {distance:Infinity}, {note:{}},
  ]) assert.throws(() => anchorsFrom(data, patch(data,[{...anchor,...change}])));
  assert.throws(() => anchorsFrom(data,patch(data,[anchor,{...adjacent,s:4}])), /radius/);
  assert.throws(() => anchorsFrom(data,patch(data,[anchor,anchor])), /radius/);
  const changed = structuredClone(data);
  changed.rows[1].auto[1] = 5.7;
  assert.throws(() => anchorsFrom(changed, file), /corridor/);
});

test("a shoulder needs credible limits on the same side, independent of the built width", () => {
  const row = {...data.rows[0], pavement:[3.3,null]};
  assert.equal(shoulder(row,0), .5);
  assert.equal(shoulder(row,1), null);
  assert.equal(shoulder({...row, pavement:[2.6,3.5]},0), null);
  assert.ok(elevation(row, 2) > 0 && elevation(row, -2) < 0);
});

test("review navigation includes single stations, overlapping issues and wraparound", () => {
  const runs = [{start:1,end:2},{start:2,end:2},{start:5,end:7}];
  assert.equal(reviewAt(runs, 2), 0);
  assert.equal(reviewAt(runs, 2, 1), 1);
  assert.equal(nextReview(runs, 3, 1, -1), 2);
  assert.equal(nextReview(runs, 3, -1, -1), 1);
  assert.equal(nextReview(runs, 1, -1, 0), 2);
  assert.equal(nextReview(runs, 5, 1, 2), 0);
  assert.equal(nextReview([], 0, 1, -1), -1);
  const file = {runs:[{start:1, reason:"a"},{start:3, reason:"b"},{start:0, reason:"a"}]};
  assert.deepEqual(filterRuns(file, "a").map(r => r.start), [0,1]);
  assert.deepEqual(filterRuns(file).map(r => r.start), [0,1,3]);
});

const generated = new URL("generated/width.json", import.meta.url);
test("every local section is inspectable and the preview matches applied anchors", {
  skip: !existsSync(generated),
}, () => {
  const file = JSON.parse(readFileSync(generated));
  const { rows, offsets, runs } = file;
  assert.equal(file.version, 1);
  assert.equal(file.project, "hakone");
  assert.ok(file.frame && rows.length > 1);
  assert.deepEqual(offsets, Array.from({length:121}, (_, i) => (i-60)/10));
  const anchors = anchorsFrom(file, file.overrides);
  const applied = previewEdges(rows, anchors);
  rows.forEach((row, i) => {
    assert.ok(i === 0 || row.s > rows[i-1].s);
    assert.equal(row.rgb.length, offsets.length * 6);
    for (const field of ["residual","intensity"]) assert.equal(row[field].length, offsets.length);
    for (const field of ["line","raw","edge","drain","barrier","strength","support","pavement"]) {
      assert.equal(row[field].length, 2);
    }
    assert.ok(row.flags.every(flag => typeof flag === "string"));
    assert.ok(row.edge.every((distance, side) => Math.abs(distance-applied[i][side]) <= .002));
  });
  for (const [i, run] of runs.entries()) {
    const index = nearest(rows, (run.start + run.end)/2);
    assert.equal(reviewAt(runs, rows[index].s, i), i);
    assert.ok(run.reason && run.note);
  }
});
