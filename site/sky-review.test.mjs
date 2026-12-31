import assert from "node:assert/strict";
import test from "node:test";
import {check, address, nextIssue} from "./sky-review.mjs";

const digest="0".repeat(64);
function sample(){
  return {schema:1,control:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",sweep:digest,
    rows:Array.from({length:544},(_,i)=>{
      const m=50*Math.floor(i/2);
      return {m,side:"LR"[i%2],section:"ABCDEF"[[2200,4500,6800,9050,11300,13600].findIndex(x=>m<x)],
        images:["v9/"+digest+".jpg","lab/"+digest+".jpg"],review:null};
    })};
}
test("review addresses include the last short interval and each shoulder",()=>{
  check(sample()).forEach((r,i)=>assert.equal(address("#"+r.m+"-"+r.side),i));
  for(const bad of ["#13600-R","#123-L","#200-A","#NaN"])assert.equal(address(bad),185);
});
test("the next issue skips unreviewed rows and wraps once",()=>{
  const rows=check(sample());assert.equal(nextIssue(rows,543),null);
  rows[45].review={priority:3};
  assert.equal(nextIssue(rows,543),45);assert.equal(nextIssue(rows,45),null);
  rows[300].review={priority:2};assert.equal(nextIssue(rows,45),300);
});
test("reject swapped shoulders, mismatched packets and malformed status",()=>{
  for(const change of [{m:50},{side:"R"},{section:"F"},{images:["../outside","bad"]},{review:{priority:5}}]){
    const doc=sample();Object.assign(doc.rows[0],change);assert.throws(()=>check(doc));
  }
});

import {findChange} from "./sky-review.mjs";

test("a follow-up needs every pair and navigates only visually changed frames",()=>{
  const doc=sample();
  doc.runs={sectors:digest};
  for(const r of doc.rows)r.sectors={images:[...r.images],count:0,changed:false};
  const rows=check(doc);
  assert.equal(findChange(rows,0,"sectors"),null);
  rows[5].sectors.count=40;
  rows[6].sectors={count:12,changed:true,images:[rows[6].images[0],"lab/"+"1".repeat(64)+".jpg"]};
  assert.equal(findChange(check(doc),543,"sectors"),6);
  assert.equal(findChange(rows,6,"sectors"),null);
  rows[6].sectors.changed=false;
  assert.throws(()=>check(doc));
  delete rows[6].sectors;
  assert.throws(()=>check(doc));
});

import {driveSettings} from "./sky-review.mjs";

test("the driving survey keeps the original 544 daylight pairs and exact scene",()=>{
  const doc=sample();
  doc.runs={drive:digest};doc.driveQuery=driveSettings;
  for(const r of doc.rows)r.drive={images:[...r.images],count:54,changed:false};
  assert.equal(check(doc).length,544);
  for(const altered of [driveSettings+"&scene=mist",driveSettings+"&phase=7",
    driveSettings.replace("litterFine=1","litterFine=0"),driveSettings.replace("phase=7","phase=8")]){
    assert.throws(()=>check({...doc,driveQuery:altered}),/driver settings/);
  }
  doc.rows[507].drive.count=-1;assert.throws(()=>check(doc));
});
