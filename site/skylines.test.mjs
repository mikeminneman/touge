import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import test from "node:test";
import {cursorAt, prepareRoute} from "./map.js";
import {coverage, gapProbe, locate, links, nearestFraction, photoGuide, photoWindow} from "./skylines.js";

const read = name => JSON.parse(readFileSync(new URL(name, import.meta.url)));
const route = read("../routes/skylines.geojson");
const section = (id, start, end) => ({
  id, name:id, start, end, timed_m: 500, road_m:end-start+4, cracks:0,
  preview:"pass.html?project=" + id,
  samples:[[start,0,901,7,5,0],[end,end-start-3,890,6.7,-4,1]]
});
const north = section("north", 100, 1000);
const central = section("central", 900, 1900);
const south = section("south", 2000, 3000);
const project = {guide_m:3000, pilot:[150,850], sections:[central,south,north]};

test("the longer guide fits the eastward relief extension and keeps the original pilot alignment", () => {
  const full = prepareRoute(route, null, 4);
  const original = prepareRoute(read("route.geojson"));
  assert.deepEqual(full.points.slice(0,original.points.length), original.points);
  assert.ok(full.points.every(([x,y]) => x>=80 && x<=1040 && y>=0 && y<=480));
  for (const {x,y,km} of full.marks) {
    const point = cursorAt(full, km/full.km);
    assert.ok(Math.hypot(x-point.x,y-point.y) < 0.35);
    const fraction = nearestFraction(full,x,y);
    assert.ok(Math.abs(fraction*full.km-km) < 0.004);
  }
});

test("coverage counts overlaps once and never interpolates through unbuilt gaps", () => {
  const data = coverage(project);
  assert.equal(data.total, 2800);
  assert.deepEqual(data.gaps, [{start:0,end:100},{start:1900,end:2000}]);
  assert.equal(locate(data,1950,north).row, undefined);
  assert.equal(locate(data,950).section.id, "north");
  assert.equal(locate(data,950,central).section.id, "central");
  assert.equal(locate(data,2000).section.id, "south");
  assert.equal(locate(data,3000).row[5], 1);
  assert.equal(coverage({...project,sections:[]}).total,0);
});

test("all links use the chosen sample's local stripe distance and preserve project selection", () => {
  const base = "http://127.0.0.1:8711/skylines.html";
  const {row} = locate(coverage(project), 2999);
  const result = links(south,row,base);
  assert.equal(result.width,"generated/projects/south/width.html?s=997");
  assert.equal(result.notes,"generated/projects/south/sections.html?s=997");
  assert.equal(result.ride,"http://127.0.0.1:8711/pass.html?project=south&s=997");
  assert.equal(links({...south,preview:"https://example.org"},row,base).ride,undefined);
  assert.equal(links({...south,preview:null},row,base).ride,undefined);
});

test("reject stale stations, unrelated bounds, unsafe IDs and unknown elevation", () => {
  for (const invalid of [
    {...south, id:"../elsewhere"}, {...south, end:3100}, {...south,start:1999},
    {...south,samples:south.samples.toReversed()},
    {...south,samples:[[2000,0,null,7,0,0],south.samples[1]]}
  ]) assert.throws(() => coverage({...project,sections:[invalid]}));
  assert.throws(() => coverage({...project,sections:[north,north]}));
});

const report = "generated/skylines.json";
test("a gap in road exports can have complete, partial or absent ground coverage", () => {
  const run = {start:10,end:13,counts:[[2,7,19],[0,0,0],[5,6,0]]};
  assert.deepEqual(gapProbe([run],10.4,20),{run,counts:[2,7,19],empty:11.5});
  assert.deepEqual(gapProbe([run],13,20).counts,[5,6,0]);
  assert.equal(gapProbe([run],14,20).run,undefined);
  assert.equal(gapProbe([{start:14}],15,20).counts,undefined);
});
test("local coverage uses the extended guide and links to each exported project", {
  skip: !existsSync(new URL(report, import.meta.url))
}, () => {
  const data = read(report);
  assert.deepEqual(data.route.geometry, route.geometry);
  const result = coverage(data);
  assert.ok(result.length >= result.total && result.total >= 0);
  for (const s of result.sections) {
    const urls = links(s, s.samples.at(-1), "http://127.0.0.1:8711/skylines.html");
    for (const path of [urls.width, urls.notes]) {
      assert.ok(existsSync(new URL(path.split("?")[0], import.meta.url)), path);
    }
    if (s.preview) {
      assert.ok(urls.ride);
      const base = "generated/projects/"+s.id+"/";
      const model = read(base+"ride/index.json");
      assert.equal(model.frame,read(base+"generated/sections.json").frame);
      assert.equal(model.project,s.id);
      for (const mesh of model.meshes) assert.ok(existsSync(new URL(base+"ride/"+mesh.file,import.meta.url)));
      for (const trace of model.gutters) {
        assert.ok(trace.holdout_dips <= trace.holdout_windows);
        assert.ok(trace.holdout_windows <= trace.samples.length);
      }
    }
  }
  for (const pair of data.boundaries) {
    const before = result.sections.find(s => s.id === pair.from);
    const after = result.sections.find(s => s.id === pair.to);
    assert.equal(before.end,pair.station_m);
    assert.equal(after.start,pair.station_m);
    assert.equal(locate(result,pair.station_m,before).section,before);
    assert.equal(locate(result,pair.station_m,after).section,after);
    assert.equal(pair.xy_distance_m.length,3);
    assert.equal(pair.delta_z_m.length,3);
  }
});

test("straightened photo windows retain both ends and cross tile boundaries without pixel gaps", () => {
  const meta = {guide_m:14006.40,width_px:70032,height_px:180,tile_px:1024};
  assert.equal(photoWindow(meta,0).start,0);
  const end = photoWindow(meta,meta.guide_m);
  assert.equal(end.start+end.span,meta.guide_m);
  const junction = photoWindow(meta,4973);
  assert.deepEqual(junction.tiles, [
    {id:23,source:1013,dest:0,pixels:11},
    {id:24,source:0,dest:11,pixels:589}
  ]);
  assert.equal(junction.count,600);
  assert.equal(junction.rows,180);
  const zoom = photoWindow(meta,4973,true);
  assert.equal(zoom.rows,90);
  assert.equal(zoom.y,45);
  assert.equal(zoom.count,300);
  assert.ok(Math.abs(zoom.start+zoom.span/2-4973)<0.1);
});

test("an equally long but displaced route cannot reuse stale photos", () => {
  const doc = {route,guide_m:14006.4};
  const meta = {
    version:1,guide_m:doc.guide_m,width_px:70032,height_px:180,tile_px:1024,
    coordinates:route.geometry.coordinates
  };
  assert.equal(photoGuide(meta,doc),meta);
  assert.throws(() => photoGuide({...meta,coordinates:meta.coordinates.toReversed()},doc));
  assert.throws(() => photoGuide({...meta,tile_px:0},doc));
  assert.throws(() => photoGuide({...meta,guide_m:14001},doc));
});

const ortho = "generated/skyline-photos/";
test("the local ortho strip covers the entire projected guide, including mesh gaps", {
  skip: ![report,ortho+"index.json"].every(path => existsSync(new URL(path, import.meta.url)))
}, () => {
  const meta = photoGuide(read(ortho+"index.json"), read(report));
  assert.equal(meta.sources.reduce((n,s) => n+s.pixels,0),meta.width_px*meta.height_px);
  for (let i=0; i<meta.width_px/meta.tile_px; i++) {
    assert.ok(existsSync(new URL(ortho+i+".webp",import.meta.url)));
  }
});
