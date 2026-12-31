import test from "node:test";
import assert from "node:assert/strict";
import {castFrame,bindCast,castOpacity,castFold,castShader} from "./sky-cast.mjs";
import {cloudBeam,cloudDomeFrame,cloudDomeRay,cloudLightFrame} from "./sky-cloudlight.mjs";
import {suns} from "./sky-cloud-bake.mjs";

const base={mode:"after",cast:true,distance:true,clouds:true,cloudDome:true,cloudLight:true,wind:.55,phase:17};
const origin=[734,-1100,4],far=[3040,-9022,95];
const field={sample:(x,y,z)=>.5+.23*x/Math.hypot(x,y,z)-.17*y/Math.hypot(x,y,z)};
function frame(at=origin,sun=suns[0],options={},sky=field,cycle=null){
  const state={...base,...options};
  return castFrame(sky,sun,state,cloudDomeFrame(sky,at,sun,state,cycle));
}
const close=(x,y,epsilon=1e-10)=>assert.ok(Math.abs(x-y)<epsilon,[x,y].join(" vs "));

test("A distant receiver is independent of the near patch, eye position and orientation",()=>{
  for(const sun of suns){
    const original=cloudDomeFrame(field,origin,sun,base);
    const snapshot=structuredClone(original);
    const out=castFrame(field,sun,base,original);
    assert.deepEqual(original,snapshot);
    assert.equal(out.grid,original.grid);
    assert.equal(out.sky,original.sky);
    assert.equal(out.distant.words.length,64);
    const moved=frame(far,sun);
    assert.equal(out.distant,moved.distant);
    for(const p of [origin,far,[754,-945,40],[812,2235,200],[-1e5,1e5,1000]]){
      const beamPoint=p.map((v,i)=>v+sun[i]*300);
      const f=frame(p,sun);
      const direct=field.sample(...cloudDomeRay(f,sun));
      close(castOpacity(out,p),direct,.007);
      close(castOpacity(out,p),castOpacity(out,beamPoint));
      close(castOpacity(out,p),castOpacity(moved,p));
      close(cloudBeam(original,1,p),cloudBeam(out,1,p));
    }
  }
});

test("Terrain and receiver fades are both required and do not introduce cell-edge jumps",()=>{
  const p=[1600,-155,0];
  for(const e of [-128,0,128]){
    const a=frame([e-1e-6,0,0]),b=frame([e+1e-6,0,0]);
    assert.notEqual(a.base[0],b.base[0]);
    close(castFold(a,p,1500,.11),castFold(b,p,1500,.11));
  }
  const f=frame([0,0,0],suns[0],{},{sample:()=>0});
  for(const d of [0,400,640,14500,38000])assert.equal(castFold(f,p,d,.1),0);
  for(const m of [0,180,640])assert.equal(castFold(f,[m,0,0],1450,.1),0);
  close(castFold(f,[640.001,0,0],1450,.1),0);
  assert.ok(castFold(f,p,1450,.1)>0);
  assert.deepEqual(frame(origin,suns[0],{phase:0}),frame(origin,suns[0],{phase:64}));
  assert.deepEqual(frame(origin,suns[0],{wind:0}),frame(origin,suns[0],{wind:0,phase:3}));
});

test("Controls, other projections, missing registration and the weather ceiling stay isolated",()=>{
  const sun=suns[0],original=cloudDomeFrame(field,origin,sun,base);
  for(const state of [{cast:false},{distance:false},{clouds:false},{cloudDome:false},{cloudLight:false},
    {mode:"bare"},{mode:"before"}])assert.equal(castFrame(field,sun,{...base,...state},original),original);
  const plane=cloudLightFrame(field,origin,sun,base);
  assert.equal(castFrame(field,sun,base,plane),plane);
  assert.equal(castFrame(field,sun,base,null),null);
  assert.throws(()=>castFrame(field,suns[2],base,original));
  assert.throws(()=>castFrame(field,sun,{...base,phase:2},original),/positions/);
  const stale=castFrame(field,sun,base,original);
  assert.equal(castFold(castFrame(field,sun,{...base,cast:false},stale),far,3000,.2),0);
  assert.throws(()=>castFrame(field,sun,base,{...original,cast:[0,0,0,1]}));
  const over={sample:()=>1},lit={sample:()=>0};
  const low=frame(origin,sun,{},over),high=frame(origin,sun,{},lit);
  close(castOpacity(low,far),1);
  close(castOpacity(high,far),0);
  close(castFold(high,far,2500,.34),.056);
  close(castFold(low,far,2500,.34),-.02375);
  close(castFold(high,far,2500,-.47),-.0415);
  assert.equal(castFold(frame(origin,sun,{weather:"mist"}),far,2500,.34),0);
  assert.equal(castFold(frame(origin,sun,{weather:"shower"}),far,2500,.34),0);
  const half=frame(origin,sun,{weather:"shower",cycle:true},lit,{cloud:.5});
  close(castFold(half,far,2500,.34),.028);
});

test("The far field adds 16 packed rows and one origin only, and clears on repeated splits",()=>{
  const active={},other={},uploads=[],calls=[];
  const gl={
    getUniformLocation:(p,k)=>p===active?k:null,
    uniform3f:(...a)=>calls.push(a),
    uniform4uiv:(...a)=>uploads.push(a)
  };
  const first=frame(),next=frame(far);
  bindCast(gl,active,first);
  bindCast(gl,active,null);
  bindCast(gl,other,first);
  bindCast(gl,active,next);
  assert.deepEqual(uploads,[["castGrid[0]",first.distant.words]]);
  assert.equal(calls.length,3);
  assert.deepEqual(calls[1],["castOrigin",0,0,0]);
  assert.deepEqual(calls[0],calls[2]);
  bindCast(gl,active,frame(origin,suns[1]));
  assert.equal(uploads.length,2);
  assert.match(castShader,/uvec4 castGrid\[16\]/);
  assert.equal(castShader.match(/uniform /g).length,2);
  assert.doesNotMatch(castShader,/sampler|texture|discard|gl_Frag/);
});

test("Optional measured CPU rebuild, camera reuse and 64 s loop",{
  skip:process.env.TOUGE_CAST_REPLAY!=="1"
},async t=>{
  const {readFileSync}=await import("node:fs");
  const {createHash}=await import("node:crypto");
  const {inflateSync}=await import("node:zlib");
  const {cloudField}=await import("./sky-cloudlight.mjs");
  const hash="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09";
  const bytes=readFileSync(new URL("./generated/projects/skyline/growth/"+hash+".bin",import.meta.url));
  assert.equal(createHash("sha256").update(bytes).digest("hex"),hash);
  const map=cloudField(inflateSync(bytes)),build=[],reuse=[];
  let largest=0;
  for(const axis of suns){
    let prev;
    for(let i=-75;i<300;i++){
      const options={...base,wind:.25,phase:63+i*.05};
      const f=cloudDomeFrame(map,origin,axis,options);
      const t0=performance.now();
      const current=castFrame(map,axis,options,f);
      const t1=performance.now();
      const cached=castFrame(map,axis,options,f);
      const t2=performance.now();
      assert.equal(current.distant,cached.distant);
      const words=current.distant.words;
      if(i>=0){
        build.push(t1-t0);reuse.push(t2-t1);
        for(let j=0;j<64;j++)for(let k=0;k<32;k+=8)
          largest=Math.max(largest,Math.abs((words[j]>>>k&255)-(prev[j]>>>k&255)));
      }
      prev=words;
    }
  }
  function stats(values){
    values.sort((a,b)=>a-b);
    return [.5,.95,1].map(f=>+values[Math.round(f*(values.length-1))].toFixed(4));
  }
  t.diagnostic(JSON.stringify({frames:build.length,cpuMs:stats(build),cachedMs:stats(reuse),largest}));
  assert.ok(largest<=1);
});
