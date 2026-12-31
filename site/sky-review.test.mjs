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
