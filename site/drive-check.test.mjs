import assert from "node:assert/strict";
import test from "node:test";
import {archived,comparison,gameViews,historyInfo,links,restore,stops,summary,timingLabel} from "./drive-check.mjs";

test("pair defaults to the closest older capture and never compares a build with itself",()=>{
  const photos=[19,15,8].map(number=>({number}));
  for(const [right,left,r,l] of [[undefined,undefined,19,15],[19,8,19,8],[15,15,15,8],[8,8,8,19],[99,8,19,8]]){
    const {chosen,earlier,others}=comparison(photos,right,left);
    assert.equal(chosen.number,r);
    assert.equal(earlier.number,l);
    assert.equal(others.length,2);
    assert.ok(!others.includes(chosen));
  }
  assert.equal(comparison(photos.slice(1,2)).earlier,undefined);
  assert.equal(comparison([]).chosen,undefined);
});

test("approximate race distances exclude the lead-in and retain the guide for navigation",()=>{
  assert.equal(timingLabel(250),"Timing line");
  assert.equal(timingLabel(710),"≈ 0.46 km timed");
  assert.equal(timingLabel(13840),"≈ 13.59 km timed");
  assert.throws(()=>timingLabel(NaN));
});

test("a private build without a matching capture is never offered as a game view",()=>{
  const row={features:[],size:100,triangles:50,trees:1,plants:2,collision:"b".repeat(64),installed:false};
  const log={checked:"2026-12-28T23:00-05:00",builds:[
    {...row,number:8,captures:{start:"First",park:"Service"}},
    {...row,number:9,captures:{start:"Second"}},
    {...row,number:10}
  ]};
  assert.deepEqual(gameViews(log,"start").map(r=>r.number),[9,8]);
  assert.equal(gameViews(log,"park")[0].src,"generated/projects/skyline/drive/b8/park.jpg");
  assert.deepEqual(gameViews(log,"../park"),[]);
  assert.deepEqual(gameViews(log,"intro"),[]);
  log.builds[2].number="../10";
  assert.deepEqual(gameViews(log,"start"),[]);
});

test("the archive distinguishes installed content from the newest scene",()=>{
  const row={features:[],size:100,triangles:50,trees:1,plants:2,collision:"b".repeat(64)};
  const log={checked:"2026-12-28T22:00-05:00",builds:[{...row,number:8,installed:true},{...row,number:13,installed:false}]};
  assert.deepEqual(historyInfo(log),{matched:8,latest:13,same:true});
  const link=new URL(archived(250,13),"http://localhost/");
  for (const [name,v] of Object.entries({vs:"13",layer:"reference",yaw:"15",pitch:"4",m:"250"}))
    assert.equal(link.searchParams.get(name),v);
  assert.throws(()=>archived(710,"12&vs=1"));
  log.builds[1].collision="0".repeat(64);
  assert.equal(historyInfo(log).same,false);
  log.builds[1].installed=true;
  assert.equal(historyInfo(log),null);
  for(const bad of [null,{builds:[]},{...log,builds:[{...row,number:-1}]}]) assert.equal(historyInfo(bad),null);
});

test("checkpoints use increasing guide stations and preserve station in each view",()=>{
  let last=0;
  for(const [m] of stops){
    assert.ok(last<m && m<14007);
    for(const url of Object.values(links(m))){
      const u=new URL(url,"http://localhost/");
      assert.equal(u.searchParams.get("m"),String(m));
      assert.equal(u.searchParams.get("project")??u.searchParams.get("section"),"skyline");
    }
    last=m;
  }
});
test("drive notes follow stations and no static screenshot counts as a drive",()=>{
  for(const raw of [null,"bad","{}","false"])assert.match(summary(restore(raw)),/^0 \/ 10 reviewed/);
  const copy=restore(JSON.stringify([
    {guide_m:710,notes:"test",result:"flag"},{guide_m:250,result:"pass"},
    {guide_m:4915,notes:"a".repeat(3010),result:"maybe"}
  ]));
  assert.equal(copy[1].notes,"test");
  assert.equal(copy[4].notes.length,3000);
  assert.equal(summary(copy),"2 / 10 reviewed · 1 flagged");
  assert.deepEqual(restore(JSON.stringify(copy)),copy);
});
