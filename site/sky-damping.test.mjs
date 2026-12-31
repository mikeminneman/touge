import test from "node:test";
import assert from "node:assert/strict";
import {dampHeading,headingCorrection} from "./sky-damping.mjs";
import {camera} from "./stage-model.mjs";
import {conversion} from "./art-pass-model.mjs";

const length=120;
const path=(xy,scale=1)=>Array.from({length:601},(_,i)=>{
  const m=(i-60)/4,guide=scale*m+20;
  return [guide,...xy(m),1.2+.01*m*m,m,m*2+1];
});
const rippled=path(m=>[m,.32*Math.sin(2*Math.PI*m/12)],1.14);
const options={yaw:-26,pitch:3,lateral:-1.45,height:1.4};
const actual=(road,m,extra={})=>camera(road,conversion(road,m,4,0),{...options,...extra});
const dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0);
const close=(a,b,tolerance=1e-11)=>assert.ok(Math.abs(a-b)<=tolerance,a+" vs "+b);
const yaw=pose=>Math.atan2(pose.forward[1],pose.forward[0]);

test("straight and constant-rate turns retain the exact basis, even across ±π",()=>{
  const straight=path(m=>[7*m+1,2*m+3],1.25);
  const arc=path(m=>[25*Math.sin(m/25),-25*Math.cos(m/25)]);
  for(const [road,m] of [[straight,14],[straight,79],[arc,77],[arc,77.25],[arc,80]]){
    const pose=actual(road,m);
    assert.equal(headingCorrection(road,m,length),0);
    assert.equal(dampHeading(road,m,pose,length),pose);
  }
});
test("camera damping preserves eye, handedness, pitch, look offset and all original positions",()=>{
  const m=59,pose=actual(rippled,m),saved=structuredClone(pose),savedPath=structuredClone(rippled);
  const next=dampHeading(rippled,m,pose,length);
  assert.notEqual(next,pose);
  assert.equal(next.eye,pose.eye);
  const axes=["forward","right","up"];
  for(const axis of axes){
    assert.equal(next[axis][2],pose[axis][2]);
    for(const other of axes)close(dot(next[axis],next[other]),axis===other?1:0);
  }
  close(yaw(next)-yaw(pose),headingCorrection(rippled,m,length));
  const side=actual(rippled,m,{yaw:-74,pitch:28,height:9,lateral:2.1});
  close(yaw(dampHeading(rippled,m,side,length))-yaw(side),yaw(next)-yaw(pose));
  assert.deepEqual(pose,saved);
  assert.deepEqual(rippled,savedPath);
});
test("timed metres and the signed camera chord give the same weighted turn as raw camera samples",()=>{
  for(const m of [7.4,25,68.1,112.3]){
    const centre=yaw(actual(rippled,m));
    let sum=0,w=0;
    for(let i=-9;i<=9;i++){
      const t=.5+.5*Math.cos(Math.PI*i/9);
      w+=t;sum+=t*(yaw(actual(rippled,m+i/3))-centre);
    }
    close(headingCorrection(rippled,m,length),Math.max(-Math.PI/180,Math.min(Math.PI/180,sum/w)));
  }
});
test("damping is bounded and wraps around a west-facing tangent",()=>{
  const road=path(m=>[-m,.32*Math.sin(2*Math.PI*m/12)],1.14);
  const jump=path(m=>[m,m>70?10:0]);
  let greatest=0;
  for(let i=0;i<=240;i++){
    const m=i/2;
    close(headingCorrection(road,m,length),-headingCorrection(rippled,m,length));
    greatest=Math.max(greatest,Math.abs(headingCorrection(jump,m,length)));
  }
  close(greatest,Math.PI/180);
});
test("seek order does not affect smoothing and the timed endpoints remain exact",()=>{
  const stations=[0,.001,.99,2,5.999,6,74,113,114,114.01,119.99,length];
  const go=m=>dampHeading(rippled,m,actual(rippled,m),length);
  assert.deepEqual(stations.map(go),stations.toReversed().map(go).reverse());
  for(const m of [0,length])assert.equal(headingCorrection(rippled,m,length),0);
  for(const m of [-1,length+1,Infinity,NaN])assert.throws(()=>headingCorrection(rippled,m,length));
  assert.throws(()=>headingCorrection(rippled,0,0));
});
test("the damped camera attenuates alternating yaw without changing the route",()=>{
  const centres=Array.from({length:270},(_,i)=>10+i/3);
  const poses=centres.map(m=>actual(rippled,m));
  const score=a=>a.slice(2).reduce((sum,v,i)=>sum+Math.abs(v-2*a[i+1]+a[i]),0);
  const damped=poses.map((p,i)=>yaw(dampHeading(rippled,centres[i],p,length)));
  assert.ok(score(damped)<.95*score(poses.map(yaw)));
});

// Local only. In PowerShell set $env:TOUGE_DAMPING_REPLAY="1" before running this test.
if(process.env.TOUGE_DAMPING_REPLAY==="1")test("registered V9 driver replay at 72 km/h",async t=>{
  const {readFileSync}=await import("node:fs"),{inflateSync}=await import("node:zlib");
  const {createHash}=await import("node:crypto");
  const {drive,length:end}=await import("./growth-model.mjs");
  const hash="57579fde7dd335e6532889e8980fb97499d246608603b3ce4f9d2cca64d09dc4";
  const packet=readFileSync(new URL("./generated/projects/skyline/growth/"+hash+".bin",import.meta.url));
  assert.equal(createHash("sha256").update(packet).digest("hex"),hash);
  const data=inflateSync(packet),road=drive(data.buffer.slice(data.byteOffset,data.byteOffset+data.length));
  const wrap=radians=>Math.atan2(Math.sin(radians),Math.cos(radians))*180/Math.PI;
  const before=[],after=[],change=[];
  for(let i=0;i<=Math.floor(end*3);i++){
    const m=i/3,pose=actual(road,m,{yaw:0,pitch:-4}),next=dampHeading(road,m,pose,end);
    assert.equal(next.eye,pose.eye);
    assert.equal(next.forward[2],pose.forward[2]);
    before.push(yaw(pose));after.push(yaw(next));change.push(Math.abs(wrap(yaw(next)-yaw(pose))));
  }
  assert.ok(Math.max(...change)<1);
  for(const stride of [1,2,6]){
    const stats=a=>{
      const d=a.slice(2*stride).map((v,i)=>Math.abs(wrap(v-2*a[i+stride]+a[i]))).sort((x,y)=>x-y);
      return {p95:d[Math.floor((d.length-1)*.95)],peak:d.at(-1)};
    };
    const raw=stats(before),damped=stats(after);
    t.diagnostic(JSON.stringify({samples:before.length,hz:60/stride,raw,damped}));
    assert.ok(damped.p95<raw.p95&&damped.peak<raw.peak);
  }
});
