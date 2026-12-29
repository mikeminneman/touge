import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import test from "node:test";
import {cursorAt, prepareRoute} from "./map.js";
import {acceptsLink, alignedEdges, coverage, gapProbe, locate, links, nearestFraction, photoGuide, photoWindow} from "./skylines.js";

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

test("only an intact linked stage matching all six survey frames and the route replaces gaps", () => {
  const sections = Array.from({length:6}, (_,i) => ({id:"road"+i,frame:"frame"+i}));
  const doc = {route,sections};
  const frames = Object.fromEntries(sections.map(s => [s.id,s.frame]));
  const link = {project:"skyline",ir:{open_interior_edges:0,max_shared_gap_m:0},
    coordinates:route.geometry.coordinates,frames};
  assert.equal(acceptsLink(doc,link),true);
  assert.equal(acceptsLink({...doc,sections:sections.toReversed()},link),true);
  for (const stale of [
    null, {...link,project:"hakone"}, {...link,ir:null},
    {...link,ir:{...link.ir,open_interior_edges:1}},
    {...link,coordinates:link.coordinates.toReversed()}, {...link,frames:undefined},
    {...link,frames:{...frames,road5:frames.road0}}
  ]) assert.equal(acceptsLink(doc,stale),false);
  assert.equal(acceptsLink({...doc,sections:sections.slice(1)},link),false);
  const partial = [...sections.slice(0,5),{id:"road5"}];
  assert.equal(acceptsLink({...doc,sections:partial},{...link,frames:{...frames,road5:undefined}}),false);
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

test("edge overlays use each edge's own guide projection and preserve the photo crop at zoom", () => {
  const meta = {guide_m:3000,width_px:15000,height_px:180,tile_px:1024};
  const rows = [[1300,1200,1300,-3,1300,4],[1500,1300,1499,-3,1501,4],[1700,1500,1700,-3,1700,4]];
  assert.deepEqual(alignedEdges(rows,photoWindow(meta,1500),36),[[[295,105]],[[305,70]]]);
  assert.deepEqual(alignedEdges(rows,photoWindow(meta,1500,true),36),[[[145,60]],[[155,25]]]);
  assert.deepEqual(alignedEdges(rows,photoWindow(meta,0),36),[[],[]]);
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
const linkedRide = "generated/projects/skyline/ride/";
test("local linked geometry fills gaps while preserving the original survey coverage", {
  skip: ![report,linkedRide+"linked.json",linkedRide+"index.json"].every(path => existsSync(new URL(path,import.meta.url)))
}, () => {
  const doc = read(report), link = read(linkedRide+"linked.json"), ride = read(linkedRide+"index.json");
  assert.equal(acceptsLink(doc,link),true);
  assert.equal(link.frame,ride.frame);
  assert.equal(link.ir.max_shared_gap_m,0);
  assert.ok(link.rows.every((r,i,rows) => r.length===6 && r.every(Number.isFinite) &&
    (!i || (r[0]>rows[i-1][0] && r[1]>rows[i-1][1]))));
  assert.ok(Math.abs(link.rows.at(-1)[0]-doc.guide_m)<.01);
  assert.ok(Math.abs(link.rows.at(-1)[1]-ride.path.at(-1)[0])<.01);
  const original = coverage(doc);
  for (const guide of [749,4973,12939]) {
    assert.equal(locate(original,guide).row,undefined);
    const [,,rightGuide,right,leftGuide,left] = link.rows.find(r => r[0]>=guide);
    assert.ok(Math.abs(guide-rightGuide)<1 && Math.abs(guide-leftGuide)<1);
    assert.ok(left-right>2.5 && left-right<4.5);
  }
});

test("the local ortho strip covers the entire projected guide, including mesh gaps", {
  skip: ![report,ortho+"index.json"].every(path => existsSync(new URL(path, import.meta.url)))
}, () => {
  const meta = photoGuide(read(ortho+"index.json"), read(report));
  assert.equal(meta.sources.reduce((n,s) => n+s.pixels,0),meta.width_px*meta.height_px);
  for (let i=0; i<meta.width_px/meta.tile_px; i++) {
    assert.ok(existsSync(new URL(ortho+i+".webp",import.meta.url)));
  }
});
