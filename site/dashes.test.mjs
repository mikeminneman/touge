import assert from "node:assert/strict";
import test from "node:test";
import {readFileSync,existsSync} from "node:fs";
import {registration,views,intervals,compatible} from "./dashes.mjs";

function data(){
  const sha256="a".repeat(64);
  const windows=[50,60,70].map(s=>{
    const mark={photo:41,intensity:1.72,held:1.63,held_points:44};
    const gap={photo:4,intensity:1.01,held:1,held_points:14};
    return {limits_m:[s,s+5,s+.2,s+5.2],caps_m:[s+.5,s+4.5],
      flagged_samples:2,evidence:{before:mark,gap,after:mark}};
  });
  return {project:"skyline",archive:17,hashes:{"render/touge_center_dashes.json":sha256},
    center_dashes:{sha256,metres:12,windows}};
}

test("overlap excludes unsupported ends and both links approach the same gap",()=>{
  const {used,overlap}=registration(data(),17);
  assert.equal(used,12);
  assert.ok(Math.abs(overlap-14.4)<1e-8);
  const result=views(8250,17);
  for(const [key,build] of [["view","17"],["before","16"]]){
    const params=new URL(result[key],"http://localhost").searchParams;
    assert.equal(params.get("m"),"8243");
    assert.equal(params.get("layer"),"reference");
    assert.equal(params.get("vs"),build);
  }
});
test("a stale or incomplete paint register cannot silently become a demo",()=>{
  for(const corrupt of [
    doc=>doc.archive=18,doc=>doc.center_dashes.sha256="b".repeat(64),
    doc=>doc.center_dashes.metres=12.8,
    doc=>doc.center_dashes.windows[1].caps_m[0]=59,
    doc=>doc.center_dashes.windows[2].evidence.after.held_points=3,
    doc=>doc.center_dashes.windows[0].flagged_samples=-1,
  ]){
    const doc=data();
    corrupt(doc);
    assert.throws(()=>registration(doc,17));
  }
});
const archive=new URL("./generated/projects/skyline/history/b17/index.json",import.meta.url);
test("local Shakushi register is bound to the reviewed build",{skip:!existsSync(archive)},()=>{
  const review=registration(JSON.parse(readFileSync(archive,"utf-8")),17);
  assert.equal(review.windows.length,22);
  assert.equal(review.used.toFixed(2),"81.12");
  assert.equal(review.overlap.toFixed(2),"99.60");
  assert.equal(review.windows.reduce((n,w)=>n+w.evidence.gap.held_points,0),279);
});

test("the selected run retains only complete rows and keeps the warnings",()=>{
  const doc=data();
  doc.frame="a4d5ebe7fbf8424ccc68";
  doc.south_dashes={...doc.center_dashes,groups:1,added_triangles:0};
  doc.hashes["render/touge_south_dashes.json"]=doc.south_dashes.sha256;
  doc.hashes["collision.glb"]="b".repeat(64);
  doc.hashes["render/touge_surface.glb"]="c".repeat(64);
  assert.deepEqual(registration(doc,17,true).groups,[{first:0,last:2}]);
  assert.equal(views(100,18,17).before.endsWith("vs=17"),true);
  const prior={...doc,archive:16,south_dashes:undefined};
  assert.ok(compatible(doc,prior,16));
  for(const mistake of [{frame:"other"},{archive:15},{hashes:{}},{south_dashes:doc.south_dashes}])
    assert.equal(compatible(doc,{...prior,...mistake},16),false);
  doc.south_dashes.groups=2;
  assert.throws(()=>registration(doc,17,true));
  doc.south_dashes.groups=1;
  doc.south_dashes.windows.pop();
  assert.throws(()=>registration(doc,17,true));
});

test("cadence cannot create a missing observation",()=>{
  const samples=[0,10,20,100,110,120].map(a=>({limits_m:[a,a+4.5],start:a,stop:a+4}));
  assert.deepEqual(intervals(samples),[{first:0,last:2},{first:3,last:5}]);
  assert.throws(()=>intervals(samples.slice(1)));
  assert.throws(()=>intervals([...samples,samples.at(-1)]));
});

const south=new URL("./generated/projects/skyline/history/b37/index.json",import.meta.url);
test("the archived southern transfer keeps every road flag",{skip:!existsSync(south)},()=>{
  const review=registration(JSON.parse(readFileSync(south,"utf8")),37,true);
  assert.equal(review.groups.length,27);
  assert.equal(review.windows.length,211);
  assert.equal(review.windows.reduce((n,w)=>n+w.flagged_samples,0),1983);
  assert.equal(review.used.toFixed(2),"711.00");
  assert.equal(review.overlap.toFixed(2),"916.00");
});
