import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import test from "node:test";
import {
  book, findNote, interval, persist, reviewPrompt, storageKey, survey, validate,
} from "./sections.js";

const rows = [0, 1, 1.8, 5].map((s,i) => ({
  s, edge: [3, 4 + i], line: [3, 3], flags: [[], ["weak", "shift"], ["weak"], []][i],
}));
const data = {version:1, project:"ridge", frame:"first-frame", rows};
const item = {
  id:"bend-1", label:"First bend", step:"Survey", source:"Roadside visit",
  start:1, end:1.8, note:"Recheck this shoulder.", state:"open",
};
const initial = book(data, [item]);

test("notes validate against the ordered survey and preserve overlapping observations", () => {
  assert.equal(survey(data), data);
  assert.throws(() => survey({...data, rows:[rows[1], rows[0]]}));
  assert.throws(() => survey({...data, rows:[{...rows[0], line:[null, 2]}]}));
  const point = {...item, id:"point", start:1.8, label:"道".repeat(99) + "🚧"};
  const file = book(data, [item, point]);
  assert.deepEqual(validate(data, JSON.parse(JSON.stringify(file))), file);
  assert.equal(findNote(file.sections, 1.8), point);
  assert.equal(findNote(file.sections, 4), undefined);
  assert.deepEqual(validate(data, book(data)).sections, []);
});

test("reject unrelated, lossy, or otherwise invalid imports before touching saved notes", () => {
  for (const bad of [
    null, {}, {version:1, project:data.project, frame:data.frame, anchors:[]},
    {...initial, frame:"earlier-frame"}, {...initial, project:"another"},
    {...initial, version:2}, {...initial, other:1}, book(data, [item, item]),
    ...[
      {start:-1}, {end:6}, {end:0}, {start:"1"}, {start:null}, {end:Infinity},
      {start:NaN}, {id:""}, {id:"a/b"}, {id:"z".repeat(65)}, {id:"a\n"},
      {label:"  "}, {step:"x".repeat(61)}, {note:"🚧".repeat(4001)}, {source:null},
      {state:"done"}, {state:"constructor"}, {state:["open"]}, {extra:"would be lost"},
    ].map(change => book(data, [{...item, ...change}])),
  ]) assert.throws(() => validate(data, bad));
});

test("count distinct flagged stations and show actual min, median, max and first flagged locations", () => {
  const info = interval(rows, 1, 1.8);
  assert.equal(info.count, 2);
  assert.equal(info.flagged, 2);
  assert.deepEqual(info.flags, [
    {name:"weak", count:2, first:1}, {name:"shift", count:1, first:1},
  ]);
  assert.deepEqual(info.mesh, {min:{s:1,value:8}, median:8.5, max:{s:1.8,value:9}});
  assert.equal(info.paint.median, 6);
  assert.equal(interval(rows, 1, 5).mesh.median, 9);
  assert.equal(interval(rows, 1.8, 1.8).nearestOnly, false);
  const between = interval(rows, 2.2, 2.3);
  assert.equal(between.nearestOnly, true);
  assert.equal(between.station, 1.8);
  assert.throws(() => interval(rows, 3, 1));
});

test("storage is isolated from other roads, frames and corrections, with stale tab protection", () => {
  const key = storageKey(data);
  assert.notEqual(key, storageKey({...data, project:"hill"}));
  assert.notEqual(key, storageKey({...data, frame:"second-frame"}));
  assert.match(key, /^touge\.sections\.v1\./);
  const map = new Map();
  const store = {getItem:k => map.get(k) ?? null, setItem:(k,v) => map.set(k,v)};
  const old = persist(store, key, null, initial);
  assert.deepEqual(JSON.parse(store.getItem(key)), initial);
  const newer = persist(store, key, old, book(data));
  assert.throws(() => persist(store, key, old, initial), /Another tab/);
  assert.equal(store.getItem(key), newer);
});

test("portable review request carries scope, evidence, uncertainty and the validation command", () => {
  const prompt = reviewPrompt(data, item);
  for (const token of ["$touge-road-review", "ridge", "first-frame", "bend-1", "1–1.8 m", "Survey",
    "Roadside visit", "uncertainties", "uv run touge notes --project ridge --check"]) {
    assert.ok(prompt.includes(token));
  }
});

const load = path => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const local = new URL("./generated/width.json", import.meta.url);
test("the initial Hakone review intervals match the survey audit",
  {skip:!existsSync(local)}, t => {
    const notes = load("../routes/hakone.sections.json");
    const pilot = survey(load("./generated/width.json"));
    if (pilot.frame !== "503acefc314e32cd25f1" || pilot.project !== "hakone") {
      return t.skip("A different survey is loaded locally.");
    }
    validate(pilot, notes);
    // Keep audit locations independent of the user's editable notebook.
    const at = (start,end) => interval(pilot.rows, start, end);
    assert.equal(at(252.434, 258.4244).count, 13);
    assert.equal(at(279.7728, 308.3074).count, 58);
    assert.equal(at(537.2484, 610.4235).count, 147);
    assert.equal(at(757.9318, 789.1546).count, 63);
  });
