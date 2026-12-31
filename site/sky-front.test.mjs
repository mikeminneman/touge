import test from "node:test";
import assert from "node:assert/strict";
import {frontFrame} from "./sky-front.mjs";
import {cycleFrame} from "./sky-cycle.mjs";

const centre=[-1975,0,0];
const at=along=>[centre[0]+.8*along,.6*along,17];
const close=(a,b,tol=1e-10)=>assert.ok(Math.abs(a-b)<tol,a+" vs "+b);

test("the moving shower uses local east and north, independently of the camera height",()=>{
  for(const eye of [null,[],[0,1],[1,2,3,4],[1,2,NaN],[0,"1",0]]){
    assert.throws(()=>frontFrame(10,.25,eye),TypeError);
  }
  assert.throws(()=>frontFrame(Infinity,.25,centre),RangeError);
  assert.throws(()=>frontFrame(10,NaN,centre),RangeError);
  for(const t of [0,1,6,9.5,12,19,22,34,56,63.5,64]){
    const {phase,delay,...f}=frontFrame(t,.25,centre);
    assert.equal(phase,t%64);
    assert.equal(delay,0);
    assert.deepEqual(f,cycleFrame(t,.25));
    assert.deepEqual(frontFrame(t,.25,new Float64Array([-2035,80,-26])),frontFrame(t,.25,centre));
  }
  close(frontFrame(10,.25,at(390)).minute,9);
  close(frontFrame(10,.25,at(-390)).minute,11);
  assert.equal(frontFrame(10,.25,at(8000)).delay,4);
  assert.equal(frontFrame(10,.25,at(-8000)).delay,-4);
});

test("the complete weather envelope arrives, wets, drains and clears in that order",()=>{
  const late=at(1365),early=at(-1365);
  const observe=(t,eye)=>frontFrame(t,.25,eye);
  assert.ok(observe(10,late).rain<.02&&observe(10,late).film===0);
  assert.ok(observe(10,early).rain===1&&observe(10,early).film>.98);
  assert.ok(observe(21,late).rain>.8&&observe(21,early).rain===0);
  assert.ok(observe(28,late).film>.6&&observe(28,early).film<.25);
  for(const eye of [early,late]){
    const dry=observe(48,eye);
    assert.equal(dry.rain+dry.film+dry.cloud+dry.mirror,0);
    assert.ok(dry.damp>0);
    assert.ok(frontFrame(48,0,eye).damp>frontFrame(48,.8,eye).damp);
  }
});

test("pause, backward seek and exact 64-second repetition retain every control",()=>{
  for(const eye of [at(-3200),at(-900),centre,at(1100),at(3200)]){
    for(const wind of [0,.25,.8])for(const t of [0,1,3.125,7,8,16,19.5,29,42,45,59,63.75,64]){
      const u=frontFrame(t,wind,eye);
      for(const v of [t+64,t-64,t])assert.deepEqual(frontFrame(v,wind,eye),u);
      assert.deepEqual(u.values,[u.cloud,u.rain,u.film,u.damp]);
      close(u.mirror,.82*u.film);
    }
    const d=1e-5;
    for(const t of [0,8,42,64]){
      const a=frontFrame(t-d,0,eye),b=frontFrame(t,0,eye),c=frontFrame(t+d,0,eye);
      for(const k of ["delay","cloud","rain","damp","film","mirror"]){
        close((b[k]-a[k])/d,(c[k]-b[k])/d,4e-6);
      }
    }
  }
});

test("moving either way at the maximum preview speed keeps the local clock advancing",()=>{
  for(const sign of [-1,1])for(const offset of [-2080,-1560,0,1560,2080]){
    let previous;
    for(let i=0;i<=64*60;i++){
      const t=i/60,eye=at(offset+sign*t*150/3.6),c=frontFrame(t,.25,eye);
      const minute=t-c.delay;
      if(previous){
        const speed=(minute-previous.minute)*60;
        assert.ok(speed>.14&&speed<1.86);
        for(const [k,v] of c.values.entries())assert.ok(Math.abs(v-previous.values[k])<.012);
      }
      previous={minute,values:c.values};
    }
  }
});

if(process.env.TOUGE_FRONT_REPLAY==="1")test("registered stationary sweep and both directions over the full driver trace",async t=>{
  const {readFileSync}=await import("node:fs");
  const {createHash}=await import("node:crypto");
  const {inflateSync}=await import("node:zlib");
  const {drive,length,viewpoint}=await import("./growth-model.mjs");
  const {cloudDomeFrame,cloudField,cloudBeam}=await import("./sky-cloudlight.mjs");
  const {suns}=await import("./sky-cloud-bake.mjs");
  function packet(hash){
    const data=readFileSync(new URL("./generated/projects/skyline/growth/"+hash+".bin",import.meta.url));
    assert.equal(createHash("sha256").update(data).digest("hex"),hash);
    return inflateSync(data);
  }
  const road=packet("57579fde7dd335e6532889e8980fb97499d246608603b3ce4f9d2cca64d09dc4");
  const path=drive(road.buffer.slice(road.byteOffset,road.byteOffset+road.byteLength));
  const sky=cloudField(packet("6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09"));
  const state={mode:"after",weather:"shower",cycle:true,wind:.25,clouds:true,cloudLight:true,cloudDome:true};
  const eye=m=>viewpoint(path,{m,yaw:0,pitch:-4,lateral:-1.45,height:1.4,fov:81},982/552).eye;
  function frame(point,phase){
    const f=frontFrame(phase,state.wind,point);
    const light=cloudDomeFrame(sky,point,suns[0],{...state,phase},f);
    const beam=cloudBeam(light,1,point);
    // Same full-sun response as coveredSun in sky-weather.mjs.
    const filtered=beam+f.cloud*(.74-beam)*.78;
    return {...f,beam,filtered,clock:phase-f.delay};
  }
  let east=0,west=0;
  for(const m of [489,6880,9537,12684]){
    const point=eye(m);
    for(const phase of [0,10,21,28,42,63.5]){
      const {clock,...first}=frame(point,phase);
      const replay=frame(point,phase+64);
      close(replay.clock-clock,64);
      delete replay.clock;
      assert.deepEqual(replay,first);
    }
  }
  const count=Math.ceil(length);
  for(const [label,steps,position] of [
    ["stationary",1280,()=>9537],
    ["out",count,i=>Math.min(length,i)],
    ["return",count,i=>Math.max(0,length-i)]
  ]){
    let previous,wraps=0;
    const peak={cloud:0,rain:0,damp:0,film:0,mirror:0,beam:0,filtered:0};
    for(let i=0;i<=steps;i++){
      const p=eye(position(i)),phase=(label==="stationary"?0:63.7)+i/20;
      const f=frame(p,phase);
      const lag=frontFrame(10,state.wind,p).delay;
      east=Math.max(east,lag);west=Math.min(west,lag);
      if(previous){
        if(f.phase<previous.phase)wraps++;
        assert.ok(f.clock-previous.clock>.007&&f.clock-previous.clock<.093);
        for(const k in peak)peak[k]=Math.max(peak[k],Math.abs(f[k]-previous[k]));
      }
      previous=f;
    }
    t.diagnostic(JSON.stringify({label,frames:steps+1,wraps,peak}));
    assert.equal(wraps,label==="stationary"?1:11);
    assert.ok(peak.cloud<.016&&peak.rain<.024&&peak.damp<.035&&peak.film<.021);
    assert.ok(peak.mirror<.018&&peak.beam<.012&&peak.filtered<.012);
  }
  t.diagnostic(JSON.stringify({minimumDelay:west,maximumDelay:east}));
  assert.ok(west< -3.5&&east>3.5&&east-west<7.2);
});
