import test from "node:test";
import assert from "node:assert/strict";
import {veilFrame,bindVeil,veiledAirShader,veiledSkyWeather} from "./sky-veil.mjs";
import {frontFrame} from "./sky-front.mjs";
import {cycleFrame} from "./sky-cycle.mjs";
import {suns} from "./sky-cloud-bake.mjs";
import {airShader,skyWeather} from "./sky-weather.mjs";
import {directional} from "./sky-shadow.mjs";
import {cloudy} from "./sky-atmosphere.mjs";
import {skyVertex,skyFragment} from "./art-pass-shaders.mjs";
import {plantFragment,plantVertex,groundFragment,groundVertex,control} from "./growth-shaders.mjs";

const clamp=(x,low=0,high=1)=>Math.max(low,Math.min(high,x));
const near=(a,b,e=1e-8)=>assert.ok(Math.abs(a-b)<=e,a+" vs "+b);
function smooth(a,b,x){
  const t=clamp((x-a)/(b-a));
  return t*t*(3-2*t);
}
const eye=[2570.2,-7553,-16.7];
const forward=[.8,.6,0],back=[-.8,-.6,0];

// Independent scalar reference. Sample the actual moving front at four
// ENU world points instead of projecting the shader's packed offsets.
function segment(eye,direction,metres,phase,sun=suns[0]){
  const f=frontFrame(phase,.25,eye),pass=veilFrame(f,eye,sun);
  const sky=metres===Infinity,d=sky?24000:metres,z=direction[2];
  const blend=sky?1-smooth(.08,.34,z):smooth(100,350,d);
  if(!pass||blend===0)return null;
  const reach=Math.min(4800,d);
  let water=0,deck=0;
  for(const frac of [.125,.375,.625,.875]){
    const point=eye.map((x,j)=>x+direction[j]*reach*frac);
    const sample=frontFrame(phase,.25,point);
    water+=sample.rain/4;
    deck+=sample.cloud/4;
  }
  const density=(.24*deck+.76*water)*f.cloud*1.08/(f.cloud+.08);
  const height=Math.exp(clamp(-z*reach*.00134,-.43,.33));
  const tau=density*((.00068*reach+.56*(1-Math.exp(-reach/440)))*height+.00055*(d-reach));
  const facing=direction.reduce((v,a,j)=>v+a*sun[j],0);
  const tint=-.074*water+.028*facing+.06*Math.max(0,facing)**4-.023*clamp(z*1.2,-.3,.6);
  const colour=[.634+1.17*tint,.682+tint,.724+.75*tint];
  return {transmission:Math.exp(-Math.min(12,tau)),colour,blend};
}

test("inactive frames, missing programs, resets and all three solar axes",()=>{
  for(const off of [null,cycleFrame(10,.25),frontFrame(0,0,eye),frontFrame(42,.25,eye)]){
    assert.equal(veilFrame(off,eye,suns[0]),null);
  }
  const calls=[],p={},q={},gl={
    getUniformLocation:(program,name)=>program===q?null:name,
    uniform4fv:(name,v)=>calls.push([name,...v]),
    uniform4f:(...v)=>calls.push(v)
  };
  const f=frontFrame(14,.25,eye);
  assert.throws(()=>veilFrame(f,eye,[0,0,0]));
  assert.throws(()=>veilFrame(f,[Infinity,0,0],suns[0]));
  for(const sun of suns){
    const packed=veilFrame(f,eye,sun);
    const [t,shift,x,y]=packed;
    assert.equal(t,14);
    near(shift,f.delay);
    near(Math.sqrt(1-x*x-y*y),sun[2]);
    bindVeil(gl,p,packed);
    bindVeil(gl,q,packed);
    assert.deepEqual(calls.at(-1),["showerView",...packed]);
  }
  bindVeil(gl,p,null);
  assert.equal(calls.length,4);
  assert.deepEqual(calls.at(-1),["showerView",0,0,0,0]);
});

test("registered programs keep the legacy response and use a common atmospheric path",()=>{
  assert.ok(veiledAirShader.startsWith(airShader.replace("vec3 weatherPath(","vec3 regularPath(")));
  assert.ok(veiledSkyWeather.startsWith(skyWeather.replace("vec3 weatherSky(","vec3 regularSky(")));
  assert.doesNotMatch(veiledAirShader+veiledSkyWeather,/sampler|discard|gl_FragDepth|texture\(/);
  assert.doesNotMatch(control.plantFragment+control.groundFragment+skyFragment,/showerView|veilSegment/);
  for(const [v,f,kind] of [[skyVertex,cloudy(skyFragment),"sky"],[groundVertex,groundFragment,"ground"],
    [plantVertex,plantFragment,"plant"]]){
    const [,shader]=directional(v,f,kind);
    assert.ok(shader.includes(veiledAirShader));
    assert.equal(shader.split("uniform highp vec4 showerView;").length,2);
    assert.equal(shader.split("vec3 regularPath(").length,2);
    assert.equal(shader.split("vec3 weatherPath(").length,2);
    assert.match(shader,/dot\(delta,delta\)<=10000\.\)return regularPath/);
    assert.ok(shader.indexOf("vec4 veilSegment(")<shader.indexOf("void main(){"));
    assert.ok(shader.includes("gl_FragCoord.x>=divider"));
    if(kind==="sky"){
      assert.ok(shader.includes(veiledSkyWeather));
      assert.equal(shader.split("vec3 weatherSky(").length,2);
      assert.ok(shader.indexOf("sky=skyCloud(")<shader.indexOf("sky=weatherSky("));
      assert.match(shader,/ray\.z>=\.34\)return original/);
    }
  }
});

test("first 100 m, loop boundaries and the entire solar disk retain the old atmosphere",()=>{
  for(const axis of suns){
    for(const t of [0,1,4,6,8,12,14,21,28,42,63,64]){
      for(const d of [0,35,99.999,100])assert.equal(segment(eye,forward,d,t,axis),null);
      assert.equal(segment(eye,axis,Infinity,t,axis),null);
      for(const d of [101,175,350,2800,20000,Infinity]){
        const f=segment(eye,forward,d,t,axis);
        assert.deepEqual(segment(eye,forward,d,t+64,axis),f);
        if(t>=42||t===0)assert.equal(f,null);
      }
    }
  }
  near(segment(eye,forward,100.0001,14).blend,0);
  near(segment(eye,forward,349.9999,14).blend,1);
});

test("airlight and transmission join at the horizon while the moving shower crosses the lake",()=>{
  for(const sun of suns)for(const d of [forward,back]){
    for(const phase of [6,10,14,21,28]){
      const sky=segment(eye,d,Infinity,phase,sun);
      assert.deepEqual(sky,segment(eye,d,24000,phase,sun));
      assert.ok(sky.colour.every(v=>v>.47&&v<.85));
    }
    assert.ok(segment(eye,d,24000,14,sun).transmission<.001);
    const lake=segment(eye,d,3000,14,sun);
    assert.ok(lake.transmission>.04&&lake.transmission<.2);
  }
  assert.ok(segment(eye,back,3000,10).transmission<segment(eye,forward,3000,10).transmission);
  assert.ok(segment(eye,back,3000,21).transmission>segment(eye,forward,3000,21).transmission);
  const clear=segment(eye,forward,3000,8,suns[2]),away=segment(eye,back,3000,8,suns[2]);
  assert.ok(clear.colour[0]>away.colour[0]);
});

if(process.env.TOUGE_VEIL_REPLAY==="1")test("world rays through both directions of the full V9 trace",async t=>{
  const {drive,viewpoint,length}=await import("./growth-model.mjs");
  const {readFileSync}=await import("node:fs");
  const {inflateSync}=await import("node:zlib");
  const {createHash}=await import("node:crypto");
  const hash="57579fde7dd335e6532889e8980fb97499d246608603b3ce4f9d2cca64d09dc4";
  const file=readFileSync(new URL("./generated/projects/skyline/growth/"+hash+".bin",import.meta.url));
  assert.equal(createHash("sha256").update(file).digest("hex"),hash);
  const bytes=inflateSync(file);
  const path=drive(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
  for(const reverse of [false,true]){
    const previous=[];
    let steps=0,peak=0;
    for(let j=0;j<=Math.ceil(length);j++){
      const m=clamp(reverse?length-j:j,0,length);
      const at=viewpoint(path,{m,yaw:0,pitch:-4,lateral:-1.45,height:1.4,fov:81},982/552).eye;
      const t=63.7+j/20;
      const rays=[forward,back,[0,1,0],[0,-1,0]];
      let index=0;
      for(const direction of rays)for(const d of [750,3000,24000,Infinity]){
        const v=segment(at,direction,d,t);
        const T=v?.transmission??1;
        const signal=.25*T+(v?.colour[1]??0)*(1-T);
        if(j)peak=Math.max(peak,Math.abs(signal-previous[index]));
        previous[index++]=signal;
        steps++;
      }
    }
    t.diagnostic(JSON.stringify({reverse,steps,peak}));
    assert.ok(peak<.025);
  }
});
