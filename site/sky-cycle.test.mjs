import {test} from "node:test";
import assert from "node:assert/strict";
import {cycleFrame,bindCycle,cycleGLSL} from "./sky-cycle.mjs";
import {airShader,pavementWeather,skyWeather,weatherModes} from "./sky-weather.mjs";

test("Cloud leads the shower and runoff ends before asphalt dries",()=>{
  assert.deepEqual(cycleFrame().values,[0,0,0,0]);
  const before=cycleFrame(5),first=cycleFrame(7);
  assert.ok(before.cloud>0&&before.rain===0&&before.damp===0);
  assert.ok(first.rain>0&&first.damp>0&&first.film===0&&first.mirror===0);
  for(const minute of [14,15,16]){
    const peak=cycleFrame(minute);
    assert.deepEqual(peak.values,[1,1,1,1]);
    assert.equal(peak.mirror,.82);
  }
  const wet=cycleFrame(22),runoff=cycleFrame(27),clear=cycleFrame(42);
  assert.equal(wet.rain,0);
  assert.equal(wet.film,1);
  assert.ok(runoff.film<.3&&runoff.damp>.8);
  assert.ok(clear.cloud===0&&clear.rain===0&&clear.mirror===0&&clear.damp>.25);
  assert.ok(cycleFrame(45,0).damp>cycleFrame(45,.7).damp);
});

test("The weather clock is continuous at the seam and every phase is seekable",()=>{
  for(const wind of [0,.25,.7,1]){
    for(let i=0;i<=1024;i++){
      const t=i/16;
      const f=cycleFrame(t,wind);
      assert.deepEqual(f,cycleFrame(t+64,wind));
      assert.deepEqual(f,cycleFrame(t-64,wind));
      assert.ok(f.film<=f.damp);
      assert.ok(f.values.every(x=>Number.isFinite(x)&&x>=0&&x<=1));
      assert.ok(f.mirror>=0&&f.mirror<=.82);
      const next=cycleFrame(t+.001,wind);
      for(let j=0;j<4;j++)assert.ok(Math.abs(next.values[j]-f.values[j])<.0004);
    }
  }
  assert.throws(()=>cycleFrame(Infinity));
  assert.throws(()=>cycleFrame(3,NaN));
});

test("Inactive, dry and full shower states have distinct stable uniforms",()=>{
  const p={},q={},sent=[];
  let calls=0;
  const gl={
    getUniformLocation(program,name){
      calls++;
      assert.equal(name,"cycleWeather");
      return program===p?3:null;
    },
    uniform4f(...args){sent.push(args);}
  };
  bindCycle(gl,p,null);
  bindCycle(gl,p,cycleFrame(0));
  bindCycle(gl,p,cycleFrame(15));
  bindCycle(gl,p,cycleFrame(64));
  bindCycle(gl,p,null);
  bindCycle(gl,q,cycleFrame(10));
  assert.deepEqual(sent,[[3,-1,0,0,0],[3,1,0,0,0],[3,2,1,1,1],[3,1,0,0,0],[3,-1,0,0,0]]);
  assert.equal(calls,2);
  assert.match(cycleGLSL,/weatherMode==3&&cycleWeather.x>0/);
});

test("The single cycle uniform gates the existing shower and adds no sampler",()=>{
  assert.deepEqual(weatherModes,["","damp","mist","shower"]);
  assert.equal(airShader.split(cycleGLSL).length,2);
  assert.equal((airShader.match(/uniform vec4 cycleWeather/g)??[]).length,1);
  assert.doesNotMatch(cycleGLSL,/sampler|gl_FragCoord|texture\(/);
  assert.match(pavementWeather,/cycling\(\)&&cycleWeather\.z<1\./);
  assert.match(pavementWeather,/cycling\(\)&&cycleWeather\.w<1\./);
  assert.match(skyWeather,/cycling\(\)&&cloudCover\(\)<1\./);
});
