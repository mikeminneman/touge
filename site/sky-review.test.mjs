import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import test from "node:test";
import {check,address,nextIssue,comparison,explore,metric,findChange,driveSettings,snapshots} from "./sky-review.mjs";
import {viewState} from "./growth-model.mjs";
import {initialView} from "./sky-scenes.mjs";

test("The live July link keeps all 544 gallery cameras and the daylight phase",()=>{
  for(let m=0;m<13600;m+=50)for(const side of ["L","R"]){
    const link=explore("july",m,side);
    const state=initialView(link.split("?")[1],true,false);
    assert.deepEqual([state.sun,state.mode,state.phase,state.m,state.yaw,state.pitch,state.height,state.lateral,state.fov],
      ["july","after",7,m,side==="R"?31:-31,-7,1.4,-1.45,94]);
  }
});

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

test("old links reopen their own matched camera and unavailable studies stay hidden",()=>{
  const doc=sample();
  for(const name of ["tour","storm","drive","test","toString",null]){
    assert.equal(comparison(check(doc),name),"trial");
  }
  const options={trial:"broad",drive:"aggregate",sectors:"sectors",horizon:"horizon",
    horizon2:"horizon2",horizon3:"horizon3"};
  for(const [mode,flag] of Object.entries(options)){
    for(const side of "LR"){
      const url=new URL(explore(mode,13550,side),"http://localhost/");
      assert.equal(url.pathname,"/growth.html");
      const q=url.searchParams;
      assert.deepEqual([...new Set(q.keys())],[...q.keys()]);
      assert.equal(q.get("mode"),"split");
      assert.equal(q.get("ref"),"v9");
      assert.equal(q.get(flag),"1");
      assert.equal(q.get("m"),"13550");
      assert.equal(q.get("yaw"),side==="L"?"-31":"31");
      assert.equal(q.get("side"),"-1.45");
    }
  }
  doc.rows[0].storm={images:doc.rows[0].images,changed:false,count:0,crests:0,extended:0};
  assert.throws(()=>check(doc),/Unregistered/);
});

test("the frame description separates reused distant trees from the two planting layers",()=>{
  const status={count:112,extended:75,crests:20,changed:true};
  assert.match(metric("tour",status),/Tour .*7 s.*17 along.*20 on.*75 distant/);
  assert.match(metric("storm",{...status,changed:false}),/Storm .*10 s.*identical/);
  assert.match(metric("drive",status),/112 extra plants/);
  assert.match(metric("horizon3",status),/112 extra terrain triangles/);
});

test("Tour and Storm keep exact camera and weather settings while switching sides",()=>{
  const pin={
    tour:"e50e7881cd191a3d609a0f75f9ee3724202f36abe9d4cc2dedc22323c958d293",
    storm:"fe7f2177f22580d14360ad62124e93c5e95df1c6043aaa98324246393b353fd7"
  };
  const doc=sample();
  doc.runs={tour:digest,storm:digest,drive:digest};
  for(const mode of Object.keys(doc.runs)){
    doc[mode+"Query"]=snapshots[mode];
    for(const r of doc.rows)r[mode]={images:[...r.images],count:0,changed:false,extended:0,crests:0};
  }
  const rows=check(doc);
  for(const mode of ["tour","storm"]){
    const phase=mode==="tour"?7:10,query=snapshots[mode];
    assert.equal(createHash("sha256").update(query).digest("hex"),pin[mode]);
    assert.equal(comparison(rows,mode),mode);
    assert.ok(query.endsWith("&width=982&phase="+phase));
    const initial=viewState(query,true,true);
    assert.equal(initial.phase,phase);
    assert.equal(initial.animate,false);
    assert.equal(initial.rain,mode==="storm");
    assert.equal(initial.returnTrees,true);
    assert.equal(initial.habitat,false);
    for(const k of ["shoulder2","second","sprays","atlasEdges"])assert.equal(initial[k],true,k);
    for(const k of ["wire","edge","ridgeHedge","broad"])assert.equal(initial[k],false,k);
    const row=rows[543];
    const q=new URL(explore(mode,row.m,row.side),"http://localhost/").searchParams;
    assert.deepEqual([...new Set(q.keys())],[...q.keys()]);
    const split=viewState(q,true,true);
    assert.deepEqual(split,{...initial,m:13550,yaw:31,height:1.4,lateral:-1.45,pitch:-7,fov:94,mode:"split"});
    for(const changed of [query+"&phase=7",query.replace("phase="+phase,"phase=0"),
      query.replace("width=982","width=1200"),query.replace("returnTrees=1","returnTrees=0"),snapshots.drive]){
      assert.throws(()=>check({...doc,[mode+"Query"]:changed}),/driver settings/);
    }
    row[mode]={...row[mode],extended:192,crests:54,count:246};
    for(const bad of [{count:245},{extended:193},{extended:-1},{extended:0.5},{crests:55},{crests:null}]){
      const before=row[mode];row[mode]={...before,...bad};
      assert.throws(()=>check(doc),/tree counts/);row[mode]=before;
    }
    const before=row[mode];delete row[mode];
    assert.throws(()=>check(doc),/follow-up/);
    row[mode]=before;
  }
});

test("direct daylight to storm wipe requires all matching control cameras and restores the right exposure",()=>{
  const {rows}=sample();
  assert.equal(comparison(rows,"weather"),"trial");
  for(const r of rows)for(const key of ["tour","storm"])
    r[key]={images:[...r.images],count:1,extended:0,crests:0};
  assert.equal(comparison(rows,"weather"),"weather");
  for(const patch of [{count:2},{crests:1},{extended:1},{images:["v9/"+"a".repeat(64)+".jpg",rows[0].images[1]]}]){
    const old=rows[542].storm;
    rows[542].storm={...old,...patch};
    assert.equal(comparison(rows,"weather"),"trial");
    rows[542].storm=old;
  }
  const q=new URL(explore("weather",4400,"R"),"http://localhost/").searchParams;
  assert.equal(q.get("mode"),"after");
  assert.equal(q.get("weather"),"shower");
  assert.equal(q.get("phase"),"10");
  assert.equal(q.get("yaw"),"31");
});

import {addPairs,photos,latestSettings,earlierPin} from "./sky-review.mjs";
import {sceneOptions} from "./sky-scenes.mjs";
import {sweepQuery} from "../scripts/sky_sweep.mjs";

function paired(){
  const doc=sample(),index={schema:1,control:doc.control,parent:earlierPin,runs:{ridge:digest,rainy:digest},
    ridgeQuery:latestSettings.ridge,rainyQuery:latestSettings.rainy,rows:[]};
  for(const r of doc.rows){
    const old={images:r.images,count:22,changed:false,extended:2,crests:1};
    r.tour=r.storm=old;
    const fresh=letter=>({...old,images:[r.images[0],"lab/"+letter.repeat(64)+".jpg"],changed:true});
    index.rows.push({m:r.m,side:r.side,ridge:fresh("a"),rainy:fresh("b")});
  }
  return [doc.rows,index];
}
test("The latest sweep retains every original camera and both archived weather comparisons",()=>{
  const [old,doc]=paired();
  const rows=addPairs(old,doc,earlierPin);
  for(const key of ["ridge","rainy"]){
    assert.equal(sweepQuery(key),latestSettings[key]);
    const dry=key==="ridge";
    assert.equal(latestSettings[key],sceneOptions(dry?"tour":"storm")+"&width=982&phase="+(dry?7:10));
    const view=viewState(new URL(explore(key,13550,"L"),"http://localhost/").searchParams,true,false);
    assert.ok(view.asphalt&&view.cast&&view.course&&view.ink&&!view.matGap);
    assert.equal(view.filmEdges,key==="rainy");
    assert.equal(view.mode,"split");
  }
  for(const mode of ["ridge","rainy","latest"]){
    assert.equal(comparison(rows,mode),mode);
    assert.equal(comparison(old,mode),"trial");
  }
  for(const [i,row] of rows.entries()){
    assert.equal(old[i].rainy,undefined);
    assert.deepEqual(photos(row,"latest"),[row.ridge.images[1],row.rainy.images[1]]);
    assert.deepEqual(photos(row,"weather"),[row.tour.images[1],row.storm.images[1]]);
  }
  const q=new URL(explore("latest",11450,"L"),"http://localhost/").searchParams;
  assert.equal(q.get("phase"),"10");assert.equal(q.get("mode"),"after");
  assert.equal(q.get("yaw"),"-31");assert.equal(q.get("filmEdges"),"1");
});

test("Missing photos, changed controls, planting or weather phases leave the earlier gallery alone",()=>{
  for(const breakIt of [
    d=>d.rows.pop(),d=>d.rows[543].side="L",d=>d.rainyQuery+="&phase=6",
    d=>d.rows[20].ridge.count++,d=>d.rows[7].rainy.extended++,
    d=>d.rows[51].rainy.images[0]="v9/"+"5".repeat(64)+".jpg",
    d=>d.rows[45].ridge.images[1]="../outside",d=>delete d.runs.ridge,d=>d.control=digest
  ]){
    const [rows,doc]=paired();breakIt(doc);
    assert.throws(()=>addPairs(rows,doc,earlierPin));
    assert.equal(comparison(rows,"weather"),"weather");
    assert.equal(comparison(rows,"latest"),"trial");
  }
});

function repeated(i){
  const [rows,doc]=paired(),row=doc.rows[i];
  const control="1".repeat(64),candidate="2".repeat(64);
  rows[i].storm.images[0]="v9/"+control+".jpg";
  row.ridge.images[0]=row.rainy.images[0]=rows[i].storm.images[0];
  row.rainy.images[1]="lab/"+candidate+".jpg";
  doc.runs.ridge="3".repeat(64);
  doc.rerun={file:row.m+"-"+row.side+".jpg",primary:doc.runs.rainy,fallback:"4".repeat(64),
    primaryControl:"5".repeat(64),fallbackControl:control,
    primaryCandidate:"6".repeat(64),fallbackCandidate:candidate};
  return [rows,doc];
}

test("A repeat identifies one whole storm pair by camera, even when candidate bytes agree",()=>{
  for(const i of [0,53,543]){
    const [rows,doc]=repeated(i);
    if(i===53)doc.rerun.primaryCandidate=doc.rerun.fallbackCandidate;
    const result=addPairs(rows,doc,earlierPin);
    assert.deepEqual(photos(result[i],"rainy"),[rows[i].storm.images[0],"lab/"+doc.rerun.fallbackCandidate+".jpg"]);
    assert.equal(comparison(result,"latest"),"latest");
    assert.equal(comparison(rows,"latest"),"trial");
  }
});

test("Reject a malformed receipt or mismatched repeat without changing the earlier gallery",()=>{
  const [rows,valid]=repeated(53);
  const reject=rerun=>{
    assert.throws(()=>addPairs(rows,{...valid,rerun},earlierPin),/rerun/);
    assert.equal(comparison(rows,"weather"),"weather");
    assert.equal(comparison(rows,"latest"),"trial");
    assert.equal(rows[53].rainy,undefined);
  };
  const r=valid.rerun;
  for(const value of [undefined,null,[],{},true,"", {...r,side:"R"}])reject(value);
  for(const key of Object.keys(r)){
    const partial={...r};delete partial[key];reject(partial);
    for(const bad of [[r[key]],"x".repeat(64),"a".repeat(63)])reject({...r,[key]:bad});
  }
  for(const patch of [
    {primary:valid.runs.ridge},{fallback:r.primary},{fallback:valid.runs.ridge},
    {file:"../"+r.file},{file:"0"+r.file},{file:"1300-L.jpg"},{file:"13600-R.jpg"},
    {primaryControl:r.fallbackControl},{fallbackControl:"7".repeat(64)},
    {fallbackCandidate:r.primaryCandidate},{fallbackCandidate:"a".repeat(64)}
  ])reject({...r,...patch});
});
