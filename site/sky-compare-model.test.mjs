import test from "node:test";
import assert from "node:assert/strict";
import {query,poses,difference,timing,visibility,lanes,compareProbes,tallyProbes} from "./sky-compare-model.mjs";
import {stations,viewState} from "./growth-model.mjs";

test("V9 default settings apply on both sides and camera parameters stay locked",()=>{
  const a=viewState(query(),true,true),b=viewState(query("?air=0&habitat=thickets"),true,true);
  assert.deepEqual({...a,air:false,habitat:true},b);
  assert.ok(a.woods&&a.ridge&&a.paving&&a.fields&&a.trees&&a.shadows);
  for(const q of ["air=1&air=0","m=30","height=1","side=-2","width=1200","yaw=15","%70itch=10",
     "fov=110","decisions=all","mode=split","mode=before&habitat=thickets","shade=maybe","evil=../file","__proto__=yes"]){
    assert.throws(()=>query(q),q);
  }
});
test("registered stations and the six forward tests have separate stable identities",()=>{
  assert.deepEqual(poses("stations").map(({name,m,yaw,pitch})=>[name,m,yaw,pitch]),stations);
  assert.equal(poses("all").length,24);
  assert.deepEqual(poses("bends").map(x=>x.m),[7999.63,11742,11708,11310,11730.69,11250]);
  for(const p of ["","5,5","NaN","24","-1","02","0,"])assert.throws(()=>poses(p));
});
test("nearest-rank p95, true median and unavailable GPU",()=>{
  assert.deepEqual(timing([4,3,6,1]),{n:4,median:3.5,p95:6});
  assert.equal(timing(Array.from({length:20},(_,i)=>i+1)).p95,19);
  assert.equal(timing([]),null);
  assert.throws(()=>timing([1,NaN]));
});
test("RGB region mask uses image order, ignores alpha, reports low deltas and clips",()=>{
  const a=new Uint8Array(3*3*4).fill(100),b=a.slice();
  b[1]+=7;b[2*4]=108;b[6*4+1]=68;b[4*4+3]=0;
  const {metrics:m,mask}=difference(a,b,3,3);
  assert.equal(m.exact,3);assert.equal(m.changed,2);assert.equal(m.strong,1);
  assert.equal(m.tiles[2].changed,1);assert.equal(m.tiles[6].changed,1);
  assert.equal(m.stats[0].blank,true);assert.equal(m.stats[1].blank,false);
  assert.equal(mask[3],0);assert.equal(mask[2*4+3],226);assert.equal(mask[6*4],255);
  assert.equal(difference(a,a,3,3).metrics.exact,0);
  assert.throws(()=>difference(a,b,4,3));
});
test("occlusion loss excludes out-of-view probes and projection mismatch fails",()=>{
  assert.deepEqual(visibility([null,false,true,true],[null,true,true,false]),{eligible:3,lost:[13],gained:[11]});
  assert.deepEqual(visibility([],[]),{eligible:0,lost:[],gained:[]});
  assert.throws(()=>visibility([null],[true]));
  assert.throws(()=>visibility([true],[]));
});

test("wind captures are always fixed-phase and settings bounded",()=>{
  assert.equal(new URLSearchParams(query("wind=.5")).get("phase"),"0");
  assert.equal(new URLSearchParams(query("wind=1&phase=6.5")).get("phase"),"6.5");
  for(const q of ["wind=-1","wind=NaN","wind=1.1","phase=65","leaf=2","sun=wrong","edge=1&bamboo=1","broad=1&edge=1"])assert.throws(()=>query(q));
});
test("raised targets partition 40 and 41 m and never count offscreen points as blocked",()=>{
  const ref=Array(276).fill(true),cmp=ref.slice();
  ref[0]=cmp[0]=null;ref[1]=cmp[1]=false;
  cmp[30]=cmp[31]=false;ref[45]=false;
  cmp[46]=false;ref[275]=false;
  const {totals,each}=compareProbes(ref,cmp);
  assert.equal(lanes.length,6);
  assert.deepEqual(lanes[0],{lateral:-1.45,height:.4});
  assert.deepEqual(lanes[1],{lateral:-1.45,height:1.2});
  assert.deepEqual(lanes[5],{lateral:1.45,height:1.2});
  assert.deepEqual(each[0].ranges[0].lost,[40]);
  assert.deepEqual(each[0].ranges[1].lost,[41]);
  assert.deepEqual(each[5].ranges[1].gained,[55]);
  assert.deepEqual(totals,[{from:10,to:40,eligible:185,outside:1,refMisses:1,variantMisses:3,lost:2,gained:0,blocked:1},
    {from:41,to:55,eligible:90,outside:0,refMisses:2,variantMisses:1,lost:1,gained:2,blocked:0}]);
  assert.equal(tallyProbes([...each,...each])[0].eligible,370);
  assert.throws(()=>compareProbes(ref,cmp.slice(1)));
  cmp[0]=true;assert.throws(()=>compareProbes(ref,cmp));
  cmp[0]=null;ref[275]=undefined;assert.throws(()=>compareProbes(ref,cmp));
});
