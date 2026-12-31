import test from "node:test";
import assert from "node:assert/strict";
import {sunVector,skyTable,radiance} from "./sky-radiance.mjs";
import {solarFrame} from "./sky-shadow.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {skyFragment} from "./art-pass-shaders.mjs";
import {cloudy} from "./sky-atmosphere.mjs";
import {directional} from "./sky-shadow.mjs";

test("radiance uses the same incoming direction as the shadow pass",()=>{
  for(const mode of ["","overhead","low","july"]){
    const sun=sunVector(mode);
    assert.ok(Math.abs(Math.hypot(...sun)-1)<1e-12);
    if(mode)assert.deepEqual(sun,solarFrame([217,-8200,51],mode).basis.slice(6));
    assert.ok(sun[2]>.43);
  }
  assert.throws(()=>sunVector("noon"));
  assert.throws(()=>skyTable("",7));
});

test("direct sky integration converges with no orientation seam at zenith",()=>{
  for(const mode of ["","overhead","low","july"]){
    const {pixels,width,height}=skyTable(mode);
    assert.deepEqual([width,height,pixels.length],[128,160,81920]);
    const fine=skyTable(mode,108).pixels;
    let peak=0;
    for(let i=0;i<pixels.length;i++){
      assert.ok(Number.isFinite(pixels[i])&&pixels[i]>0);
      if(i%4===3)assert.equal(pixels[i],1);
      peak=Math.max(peak,Math.abs(pixels[i]/fine[i]-1));
    }
    assert.ok(peak<.012,"Largest relative error "+peak);
    for(const level of [0,80]){
      const sample=(x,y)=>pixels.slice(((y+level)*width+x)*4,((y+level)*width+x)*4+3);
      assert.deepEqual(sample(0,79),sample(127,79));
      const row=Math.round(Math.sqrt(sunVector(mode)[2])*79);
      assert.ok(sample(0,row)[1]>sample(127,row)[1]);
    }
    assert.ok(pixels[2]>0);
  }
});

test("sky texture is built lazily and reused until the sun changes",()=>{
  const calls=[];
  const gl=new Proxy({TEXTURE8:8},{get:(t,k)=>t[k]??((...args)=>{calls.push([k,...args]);return k;})});
  const sky=radiance(gl,"test");
  const uploads=()=>calls.filter(([name])=>name==="texImage2D");
  sky.apply({});
  assert.equal(sky.resident,0);
  assert.equal(uploads().length,0);
  const state={radiance:true};
  sky.apply(state);
  sky.apply({...state,weather:"mist"});
  assert.equal(uploads().length,1);
  sky.apply({...state,sun:"low"});
  sky.apply({});
  sky.apply(state);
  assert.equal(uploads().length,3);
  assert.equal(uploads()[0].at(-1),uploads()[2].at(-1));
  assert.equal(sky.resident,163840);
  assert.ok(calls.filter(([name])=>name==="activeTexture").every(([,id])=>id===8));
});

test("sky light precedes clouds, then weather. No correction on the reference",()=>{
  const [,shader]=directional("",cloudy(skyFragment),"sky");
  const start=shader.indexOf("if(atmosphereStudy&&gl_FragCoord.x>=divider)");
  assert.ok(start>0&&start<shader.indexOf("sky=skyCloud("));
  assert.ok(shader.indexOf("sky=skyCloud(")<shader.indexOf("sky=weatherSky("));
  assert.doesNotMatch(skyFragment,/radianceTable|cloudRay|atmosphereStudy/);
  assert.equal(viewState("?radiance=1",false).radiance,false);
  const a=viewState("?radiance=1&sun=overhead&cloudLight=1",true);
  assert.ok(a.radiance&&a.clouds&&a.cloudLight);
  assert.equal(viewState(viewURL(a),true).radiance,true);
});
