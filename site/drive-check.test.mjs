import assert from "node:assert/strict";
import test from "node:test";
import {archived,gameViews,historyInfo,links,restore,stops,summary} from "./drive-check.mjs";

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
