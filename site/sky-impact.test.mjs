import test from "node:test";
import assert from "node:assert/strict";
import {dropAt,rainFrame} from "./sky-rain.mjs";
import {impactShader,waveAt,ring} from "./sky-impact.mjs";
import {viewState,viewURL} from "./growth-model.mjs";

const ground=()=>({road:true,z:0,neighbour:.005});
test("impact follows the existing world drop and has no camera centre reset",()=>{
  for(const wind of [0,.65,1]){
    for(const cell of [[10,25],[-110,-2210],[2135,-5254]]){
      const a=rainFrame([0,0,4],0,wind),k=15;
      const drop=dropAt(a,...cell,k);
      const phase=drop.position[2]/-drop.velocity[2]+.105;
      const point=[drop.plane[0]+(drop.plane[0]/1.125-cell[0]<.5?.055:-.055),drop.plane[1],0];
      const sample=waveAt(rainFrame([0,0,0],phase,wind),point,ground);
      assert.ok(sample.hits>0&&Math.abs(sample.dx)>0);
      assert.deepEqual(waveAt(rainFrame([7,-13,4],phase,wind),point,ground),sample);
      const loop=waveAt(rainFrame([7,-13,4],phase+64,wind),point,ground);
      assert.ok(Math.abs(loop.dx-sample.dx)<1e-8);
      for(const s of [()=>null,()=>({road:false,z:0,neighbour:0}),()=>({road:true,z:0,neighbour:.056})])
        assert.equal(waveAt(rainFrame([7,-13,4],phase,wind),point,s).hits,0);
    }
  }
});
test("edge attenuation, finite lifetime and broad pixels suppress high-frequency rings",()=>{
  for(const t of [-1,0,.32,.42])assert.equal(ring(.06,t,.001),0);
  assert.equal(ring(.06,.1,.05),0);
  assert.ok(ring(.055,.1,.003)>0&&ring(.04,.1,.003)<0);
  for(let i=0;i<10;i++)assert.equal(waveAt(rainFrame([0,1,3],i,1),[0,0,0],ground).hits,0);
  assert.doesNotMatch(impactShader,/gl_FragDepth|discard|gl_FragColor/);
});
test("wave filtering keeps detail across the road and damps under-resolved crests",()=>{
  const r=.014+.32*.16;
  for(const width of [.004,.012,.019,.035]){
    const blur=.011+.38*width;
    assert.ok(Math.abs(ring(r,.16,width))<1e-10);
    const rise=ring(r+blur,.16,width)*(r+blur);
    const fall=ring(r-blur,.16,width)*(r-blur);
    assert.ok(rise>0&&Math.abs(rise+fall)<1e-10);
    assert.ok(rise>ring(r+blur,.16,width+.006)*(r+blur));
  }
  assert.match(impactShader,/abs\(dot\(radial,dx\)\),abs\(dot\(radial,dy\)\)/);
});
test("ripple switch stays inactive without falling rain or an active mirror",()=>{
  const q=new URLSearchParams("weather=shower&rain=1&mirror=1&impacts=1");
  assert.ok(viewState(viewURL(viewState(q,true)),true).impacts);
  for(const k of q.keys()){
    const off=new URLSearchParams(q);off.delete(k);
    assert.ok(!viewState(off,true).impacts);
  }
  assert.ok(!viewState(q,false).impacts);
});
