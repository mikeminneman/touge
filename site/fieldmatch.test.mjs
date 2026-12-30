import {test} from "node:test";
import assert from "node:assert/strict";
import {category,compare,checkTotals,studyDir,localEstimate,envelope,verifyVotes} from "./fieldmatch.mjs";

test("Difference map keeps missing and added separate, with exclusions taking priority",()=>{
  const d=compare([1,1,0,0,1],[1,0,1,0,0],[1,1,1,1,0]);
  assert.deepEqual([...d.values],[1,2,3,0,4]);
  assert.equal(category(0,1,false),4);
  const report={both:1,onlyFirst:1,onlySecond:1,valid:4};
  checkTotals(d.counts,report);
  for(const key of Object.keys(report)) assert.throws(()=>checkTotals(d.counts,{...report,[key]:8}));
  assert.throws(()=>compare([1],[1,1]));
  assert.throws(()=>compare([1],[0],[]));
});

test("Profile respects exclusions, empty strips and the sign of each residual",()=>{
 const map=[2,3,0,4,1,0,0,4,2,1,0,4,0,1,0,4];
 assert.deepEqual(envelope(map,4,4,2,1),[[[0,3],[0,3]],[null,null]]);
 assert.deepEqual(envelope([2,0,1,0,3,0],2,3,1,1),[[[0,1],[1,2]]]);
 assert.throws(()=>envelope(map,4,3,2));
});

test("Density display ignores the held view and refuses weak evidence",()=>{
 const rows=["bend","lane","side","approach"].map(camera=>({camera,checks:{low:{changed:500,usable:250,full_votes:125}}}));
 rows[1].checks.low.full_votes=0;
 assert.equal(localEstimate(rows),.5);
 rows[2].checks.low.usable=5;
 assert.equal(localEstimate(rows),null);
 assert.equal(localEstimate([]),null);
});

test("Road, clip, density and photographic studies stay separate",()=>{
  assert.ok(studyDir("result").endsWith("/result/"));
  assert.ok(studyDir("drive").endsWith("/pilot/"));
  assert.ok(studyDir("photos").endsWith("/pilot/"));
  assert.ok(studyDir("video","my-clip").endsWith("/my-clip/"));
  for(const name of ["","../pilot","C:/other","/root","x#test","https://example.com"]) assert.throws(()=>studyDir("video",name));
  assert.throws(()=>studyDir("invalid"));
});

test("Real stills require independent masks and exclude the camera credit",()=>{
  const summary={n:4,plants:1,other:2,uncertain:1};
  const c={summary,areas:[{...summary}]};
  verifyVotes(c,[0,1,2,2,0]);
  assert.throws(()=>verifyVotes(c,[0,2,2,2,0]));
  assert.throws(()=>verifyVotes(c,[0,1,2,2,3]));
  c.areas[0].uncertain++;
  assert.throws(()=>verifyVotes(c,[0,1,2,2,0]));
  assert.ok(studyDir("stills").endsWith("/minami-stills/"));
});
