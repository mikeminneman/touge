import test from "node:test";
import assert from "node:assert/strict";
import {inversionGLSL,mistFrame,mistSegment,bindMist} from "./sky-mist.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {veiledAirShader,veiledSkyWeather} from "./sky-veil.mjs";

const sun=[.6,0,.8],eye=[144,-2891.1,17];
const direction=(a,h)=>[Math.cos(a)*Math.cos(h),Math.sin(a)*Math.cos(h),Math.sin(h)];
test("private valley study can only persist during low cloud",()=>{
  for(const w of ["mist","damp","shower",""]){
    const q="weather="+w+"&valley=1",s=viewState(q,true);
    assert.equal(s.valley,w==="mist");
    assert.equal(viewState(viewURL(s),true).valley,w==="mist");
    assert.equal(viewState(q,false).valley,false);
  }
  assert.match(veiledAirShader,/weatherMode==2&&inversionEye.w>0./);
  assert.match(veiledSkyWeather,/cloudLayer\(ray,24000\./);
  assert.match(inversionGLSL,/if\(d<=64\.\)return ordinary;/);
  assert.doesNotMatch(inversionGLSL,/sampler|texture\(/);
});
test("extending a ray cannot remove optical depth, including each range transition",()=>{
  for(const z of [-56,3,26,44,111])for(const angle of [0,1,2,3,4,5])for(const elev of [-1.1,-.13,-.04,0,.07,.54,1.15]){
    const f=mistFrame([0,-4260,z],sun,13,.8),v=direction(angle,elev);
    let before=0;
    for(let d=0;d<=3700;d+=5){
      const {opacity}=mistSegment(f,v,d);
      assert.ok(opacity+1e-10>=before&&opacity<1);
      before=opacity;
    }
    for(const d of [3,64,200,480,1120,3600]){
      const gap=mistSegment(f,v,d+.001).opacity-mistSegment(f,v,d-.001).opacity;
      assert.ok(gap>=-1e-10&&gap<.00002);
    }
  }
});
test("static and moving clouds close at the loop and preserve a clearer high ridge",()=>{
  const sample=(z,w,t,d=1500)=>mistSegment(mistFrame([eye[0],eye[1],z],sun,t,w),[1,0,0],d);
  assert.ok(sample(-40,.6,5).opacity>sample(112,.6,5).opacity+.25);
  assert.deepEqual(sample(20,.5,-1),sample(20,.5,63));
  assert.deepEqual(sample(15,0,30),sample(15,0,19));
  assert.deepEqual(sample(15,1,30,64),sample(15,1,19,64));
  assert.notEqual(sample(15,1,30).opacity,sample(15,1,19).opacity);
  assert.throws(()=>mistFrame(eye,[0,1,0]));
  assert.throws(()=>mistSegment(mistFrame(eye,sun),[1,1,1],10));
});
test("switching to ordinary air clears the activation bit on each program",()=>{
  const calls=[],p={};
  const gl={getUniformLocation:(_,k)=>k,uniform4fv:(...a)=>calls.push(a),uniform1f:(...a)=>calls.push(a),uniform4f:(...a)=>calls.push(a)};
  bindMist(gl,p,mistFrame(eye,sun,0,.2));bindMist(gl,p,null);
  assert.deepEqual(calls[0],["inversionEye",[...eye,1]]);
  assert.deepEqual(calls.at(-1),["inversionEye",0,0,0,0]);
});
