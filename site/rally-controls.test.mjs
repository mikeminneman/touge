import {test} from "node:test";
import assert from "node:assert/strict";
import {label,layout,local,zone} from "./rally-controls.mjs";

test("rally controls accept only loopback hosts and registered stops",()=>{
  for(const host of ["localhost","127.0.0.1","[::1]"])assert.ok(local(host));
  for(const host of ["localhost.invalid","127.0.0.1.example","","::"])assert.equal(local(host),false);
  for(const key of ["start","finish","stop","layby"])assert.equal(zone("#"+key),key);
  for(const hash of ["","#toString","#constructor","#other","#../stop"])assert.equal(zone(hash),"start");
});

test("equipment, roles and poses are readable",()=>{
  assert.equal(label({key:"security_car",person:false}),"Security car");
  assert.equal(label({key:"rin_pockets",person:true}),"Rin · relaxed");
  assert.equal(label({key:"nathan_standing",person:true}),"Nathan · standing");
});

test("rotation preserves the bend, road width, footprint and driver left",()=>{
  const road=[[0,2,-4,0,-4,4,-4],[5,3,1,1,1,5,1],[10,2,6,0,6,4,6]];
  const outline=[[-1,0],[-1,2],[-.5,2],[-.5,0]];
  const {left,right,centre,scale,pins}=layout({road,items:[{point:[-.75,1],outline,side:"left"}]});
  assert.ok(centre[0][0]<centre[2][0]);
  const length=(pixels,metres)=>assert.ok(Math.abs(pixels/scale-metres)<1e-9);
  length(centre[2][0]-centre[0][0],10);
  length(centre[1][1]-centre[0][1],1);
  length(right[1][1]-left[1][1],4);
  length(pins[0].outline[1][0]-pins[0].outline[0][0],2);
  assert.ok(pins[0].label[1]<pins[0].point[1]&&pins[0].point[1]<left[1][1]);
  assert.throws(()=>layout({road:[road[0],road[0]],items:[]}),/direction/);
});

test("adjacent actors keep distinct marker labels without moving footprints",()=>{
  const road=[[0,0,0,0,3,0,-3],[30,30,0,30,3,30,-3]];
  const items=[14,14.4,14.8].map(x=>({point:[x,5],outline:[[x,4.8],[x,5.2]],side:"left"}));
  const {pins,scale}=layout({road,items});
  for(const a of pins)for(const b of pins)if(a!==b)assert.ok(Math.hypot(a.label[0]-b.label[0],a.label[1]-b.label[1])>=37);
  assert.ok(Math.abs((pins[1].point[0]-pins[0].point[0])/scale-.4)<1e-9);
});
