import assert from "node:assert/strict";
import test from "node:test";
import {promptAt,logKey,preferredLog,archived,comparison,gameViews,historyInfo,links,restore,stops,summary,timingLabel} from "./drive-check.mjs";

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
  for(const raw of [null,"bad","{}","false"])assert.match(summary(restore(raw)),/^0 \/ 20 reviewed/);
  const copy=restore(JSON.stringify([
    {guide_m:710,notes:"test",result:"flag"},{guide_m:250,result:"pass"},
    {guide_m:4915,notes:"a".repeat(3010),result:"maybe"}
  ]));
  assert.equal(copy.find(row=>row.guide_m===710).notes,"test");
  assert.equal(copy.find(row=>row.guide_m===4915).notes.length,3000);
  assert.equal(summary(copy),"2 / 20 reviewed · 1 flagged");
  assert.deepEqual(restore(JSON.stringify(copy)),copy);
});


test("new drive logs retain older notes without assigning them to a build",()=>{
  const row={features:[],size:1,triangles:10,trees:2,plants:1,collision:"b".repeat(64)};
  const log={checked:"2026-12-29T00:50-05:00",builds:[{...row,number:15,installed:true},{...row,number:24,installed:false}]};
  assert.equal(preferredLog(log,24),24);
  assert.equal(preferredLog(log,25),15);
  assert.equal(preferredLog(log,null),15);
  assert.equal(preferredLog(log,"unassigned"),null);
  log.builds[0].installed=false;
  assert.equal(preferredLog(log,null),null);
  assert.equal(logKey(null),"touge.drive.skyline.v1");
  assert.notEqual(logKey(15),logKey(24));
  for(const key of ["24",0,-1,10000,NaN])assert.throws(()=>logKey(key));
  assert.ok(archived(4055,24).includes("yaw=-42"));
  assert.ok(archived(4954,24).includes("vs=24"));
  const prior=restore(JSON.stringify([{guide_m:710,notes:"An old drive"},{guide_m:4915,result:"flag"}]));
  assert.equal(prior.find(r=>r.guide_m===710).notes,"An old drive");
  assert.equal(prior.find(r=>r.guide_m===4915).result,"flag");
  assert.equal(prior.find(r=>r.guide_m===4954).result,"");
});

test("drive instructions use actual feature receipts and preserve the selected archive",()=>{
  const early={number:837,features:[]};
  const late={number:12,features:["Kojiri turn markings","Kojiri tapered median","Muted white lines","Toll warning","Southern dashes","62 red panels"]};
  assert.equal(promptAt(11447,early).references.length,0);
  assert.equal(promptAt(4954).references.length,0);
  assert.equal(promptAt(4954,late).references.length,3);
  assert.match(promptAt(6186,late).references[1][0],/Build 31/);
  assert.match(promptAt(11447,late).checks.join(" "),/red bands/);
  assert.match(promptAt(12857,late).checks.join(" "),/five white/);
  assert.match(promptAt(7900,late).checks[0],/first breaks/);
  assert.match(promptAt(250,late).references[0][1],/prior=50/);
  for(const [m] of stops){
    for(const [,url] of promptAt(m,late).references) {
      const q=new URL(url,"http://localhost/").searchParams;
      if(url.startsWith("pass"))assert.equal(q.get("vs"),"12");
      if(url.startsWith("dashes"))assert.equal(q.get("b"),"12");
    }
  }
  assert.throws(()=>promptAt(5,late));
});

test("extra stops never move previous notes",()=>{
  const old=stops.filter(([m])=>![6186,7495,11447,12206,12495,12857].includes(m));
  assert.equal(old.length,14);
  const saved=old.map(([guide_m])=>({guide_m,notes:"at "+guide_m,result:"pass"}));
  const current=restore(JSON.stringify(saved));
  assert.equal(summary(current),"14 / 20 reviewed · 0 flagged");
  for(const row of current)assert.equal(row.notes,row.result?"at "+row.guide_m:"");
});

test("survey stops open the individual notebooks and unpainted drives lack panel links",()=>{
  const dry={number:55,features:[]}, ready={number:59,features:["62 red panels"]};
  for(const [m,project,id] of [[7495,"ashinoko","climb-border"],[12495,"minami","southern-gap"]]){
    const [[,chart],[,notebook]]=promptAt(m,dry).references;
    assert.equal(chart,"generated/projects/skyline/road-gap/"+project+".png");
    assert.equal(notebook,"generated/projects/"+project+"/sections.html?id="+id);
  }
  for(const m of [9948,11447]){
    assert.ok(promptAt(m,dry).references.every(([,href])=>!href.startsWith("panels")));
    assert.ok(promptAt(m,ready).references.some(([,href])=>href==="panels.html?m="+m+"&build=59"));
  }
  const old=stops.filter(([m])=>![7495,12495].includes(m));
  const saved=old.map(([guide_m])=>({guide_m,notes:String(guide_m),result:"flag"}));
  assert.equal(old.length,18);
  for(const item of restore(JSON.stringify(saved))){
    const added=[7495,12495].includes(item.guide_m);
    assert.equal(item.notes,added?"":String(item.guide_m));
    assert.equal(item.result,added?"":"flag");
  }
});

test("later hillside and drainage comparisons only appear with matching receipts",()=>{
  const all={number:88,features:["Minami canopy","Extended gutters (both)","Surveyed slopes","Paving edges"]};
  const one={number:99,features:["Extended gutters (section)"]};
  const plain={number:111,features:["Gutters"]};
  const refs=(m,build)=>promptAt(m,build).references.map(([,href])=>href);
  assert.deepEqual(refs(12206,plain),[]);
  assert.deepEqual(refs(12206,one),["generated/projects/skyline/road-gap/drains-34.png"]);
  assert.equal(refs(12206,all).length,2);
  assert.deepEqual(refs(12857,one),[]);
  for(const [m,station] of [[4055,4043.75],[710,754],[12206,12820],[12857,12835],[12890,12910]]){
    const href=refs(m,all).find(s=>s.startsWith("pass.html"));
    const q=new URL(href,"http://localhost/").searchParams;
    assert.equal(q.get("m"),String(station));
    assert.equal(q.get("vs"),"88");
    assert.equal(q.get("layer"),"reference");
  }
});
