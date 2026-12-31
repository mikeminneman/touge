import assert from "node:assert/strict";
import test from "node:test";
import {cloudField,cloudLightFrame,cloudBeam,cloudRay,bindCloudLight,cloudSkyGLSL,cloudLightGLSL} from "./sky-cloudlight.mjs";
import {cloudDomeRay,cloudDomeFrame,cloudDomeGLSL} from "./sky-cloudlight.mjs";
import {suns} from "./sky-cloud-bake.mjs";
import {cycleFrame} from "./sky-cycle.mjs";

const close=(a,b,eps=1e-10)=>assert.ok(Math.abs(a-b)<=eps,a+" vs "+b);
const enabled={cloudLight:true,clouds:true,mode:"after",wind:.55,phase:11};
const eye=[1230,-3101,85];
const solid={sample:()=>1};
const patterned={sample:(x,y)=>.5+.25*Math.sin(x/452)+.2*Math.cos(y/321)};
const make=(options={},field=patterned,at=eye,axis=suns[0])=>cloudLightFrame(field,at,axis,{...enabled,...options});

test("cloud admission takes the existing alpha plane only and matches bearing, repeat and zenith clamp",()=>{
  const w=2048,h=512,map=new Uint8Array(w*h*4);
  assert.throws(()=>cloudField(new Uint8Array(h*w)));
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
    const p=4*(j*w+i);
    map[p]=124;map[p+1]=243;
    if(i===0||i===w-1||i===512||i===511||j===511)map[p+3]=255;
  }
  const f=cloudField(map);
  assert.equal(f.bytes,1048576);map.fill(0);
  close(f.sample(0,1,1),1);
  close(f.sample(-1e-9,1,1),f.sample(1e-9,1,1));
  close(f.sample(1,0,1),1);close(f.sample(-1,0,1),0);
  close(f.sample(0,0,1),1);close(f.sample(0,0,-1),0);
  close(f.sample(0,1,.08),0);
});
test("opt-in, explicit identity and empty or opaque weather leave direct light alone",()=>{
  for(const state of [{mode:"before"},{mode:"bare"},{clouds:false},{cloudLight:false}]){
    assert.equal(make(state),null);
  }
  const ray=[.8,.6,0];
  assert.equal(cloudRay(null,ray),ray);
  assert.equal(cloudBeam(null,.7,eye),.7);
  assert.equal(cloudRay(make(),ray),ray);
  assert.equal(cloudBeam(make({},solid),0,eye),0);
  close(cloudBeam(make({},{sample:()=>0}),1,eye),1);
  for(const weather of ["shower","mist"]){
    const f=make({weather});assert.equal(f.grid,null);
    close(cloudBeam(f,.9,eye),.9);
  }
  assert.throws(()=>make({},solid,eye,[0,0,0]));
  assert.throws(()=>make({},null));
});
test("a moving eye and all three solar presets intersect one ENU sky plane",()=>{
  for(const sun of suns)for(const at of [eye,[0,0,0],[-183,-759,104],[3502,-8442,-47]]){
    const frame=make({wind:0},patterned,at,sun);
    const ray=cloudRay(frame,sun);
    for(let j=0;j<2;j++){
      const hit=at[j]+(4096-at[2])*sun[j]/sun[2];
      close(ray[j]/ray[2],(hit-[-768,-9472][j])/4096);
    }
    const point=at.map((v,i)=>v+40*sun[i]);
    const view=make({wind:0},patterned,point,sun);
    const sameRay=cloudRay(view,sun);
    ray.forEach((v,j)=>close(v,sameRay[j]));
    close(cloudBeam(frame,1,at),cloudBeam(frame,1,point));
    close(cloudBeam(frame,1,at),cloudBeam(view,1,at));
  }
});
test("world sampling survives snapped cell transitions on both sides of zero, and fades at range",()=>{
  const same=[35,-39,18];
  for(const x of [-128,0,128]){
    const first=make({},patterned,[x-.01,-.01,0]),second=make({},patterned,[x+.01,.01,0]);
    assert.notEqual(first.base[0],second.base[0]);
    close(cloudBeam(first,.85,same),cloudBeam(second,.85,same));
  }
  const f=make({},solid);
  close(cloudBeam(f,1,eye),.56);
  assert.ok(cloudBeam(f,1,[eye[0]+520,eye[1],eye[2]])>.56);
  close(cloudBeam(f,1,[eye[0]+640,eye[1],eye[2]]),1);
  close(cloudBeam(f,1,[eye[0]+640.1,eye[1],eye[2]]),1);
});
test("stationary, phase wrap, wind drift and the shower cycle control both the dome and beam",()=>{
  const start=make({phase:0}),end=make({phase:64});
  assert.deepEqual(start,end);
  assert.deepEqual(make(),make());
  assert.deepEqual(make({phase:0,wind:0}),make({phase:32,wind:0}));
  assert.notDeepEqual(make({phase:0}),make({phase:14}));
  const h=.0001,p=make({phase:64-h}),n=make({phase:h});
  for(let j=0;j<2;j++)close((n.sky[j]-start.sky[j])/h,(end.sky[j]-p.sky[j])/h,1e-8);
  close(cloudBeam(p,1,eye),cloudBeam(n,1,eye),1e-5);
  for(const phase of [0,5,11,16,25,32,57,64]){
    const state={...enabled,weather:"shower",wind:0,cycle:true,phase};
    const cycle=cycleFrame(phase,0),f=make(state,solid);
    assert.deepEqual(f,cloudLightFrame(solid,eye,suns[0],state,cycle));
    close(cloudBeam(f,.75,eye),.75*(1-.44*(1-cycle.cloud)));
  }
});
test("no extra sampler, protected program reset, one grid upload per distinct world region",()=>{
  assert.doesNotMatch(cloudSkyGLSL+cloudLightGLSL,/sampler|texture\s*\(|discard|gl_FragDepth/);
  assert.match(cloudLightGLSL,/cloudGrid\[36\]/);
  const calls=[],gl={getUniformLocation:(p,k)=>p.sky===(k==="cloudShift")?k:null,
    uniform4fv:(k,v)=>calls.push([k,v]),uniform4f:(k,...v)=>calls.push([k,v])};
  const sky={sky:true},plant={sky:false},control={};
  const f=make();
  bindCloudLight(gl,control,null);
  assert.equal(calls.length,0);
  bindCloudLight(gl,plant,f);bindCloudLight(gl,plant,f);
  assert.equal(calls.filter(c=>c[0]==="cloudGrid[0]").length,1);
  assert.equal(calls.at(2)[1].length,144);
  bindCloudLight(gl,plant,null);
  assert.deepEqual(calls.at(-1),["cloudCast",[0,0,0,0]]);
  bindCloudLight(gl,sky,f);
  assert.deepEqual(calls.at(-1),["cloudShift",f.sky]);
  bindCloudLight(gl,sky,null);
  assert.deepEqual(calls.at(-1),["cloudShift",[0,0,0,0]]);
});

const dome=(at=eye,axis=suns[0],options={})=>cloudDomeFrame(patterned,at,axis,{...enabled,cloudDome:true,...options});
const unit=v=>v.map(x=>x/Math.hypot(...v));
function stretch(frame,d){
  const h=unit([d[1],-d[0],0]),v=[-d[2]*h[1],d[2]*h[0],d[0]*h[1]-d[1]*h[0]];
  function derivative(t){
    const plus=cloudDomeRay(frame,unit(d.map((x,i)=>x+t[i]*1e-6)));
    const minus=cloudDomeRay(frame,unit(d.map((x,i)=>x-t[i]*1e-6)));
    return plus.map((x,i)=>(x-minus[i])/2e-6);
  }
  const a=derivative(h),b=derivative(v);
  const g=a.reduce((n,x)=>n+x*x,0),j=b.reduce((n,x)=>n+x*x,0),k=a.reduce((n,x,i)=>n+x*b[i],0);
  const gap=Math.hypot(g-j,2*k);
  return Math.sqrt((g+j+gap)/(g+j-gap));
}
test("dome option dispatch preserves disabled and previous plane paths",()=>{
  assert.equal(dome(eye,suns[0],{cloudDome:false}),null);
  assert.equal(dome(eye,suns[0],{mode:"before"}),null);
  assert.equal(dome(eye,suns[0],{clouds:false}),null);
  const first=make(),d=suns[0];
  assert.equal(cloudDomeRay(null,d),d);
  assert.deepEqual(cloudDomeRay(first,d),cloudRay(first,d));
  assert.doesNotMatch(cloudDomeGLSL,/uniform|texture|sampler|discard/);
  assert.match(cloudDomeGLSL,/return cloudRay\(d\)/);
  assert.throws(()=>dome(eye,[1,1,1]));
});
test("the dome keeps angular shape, including at the stretched low-elevation band",()=>{
  const poses=[[-184,-244,28],eye,[3500,-8030,-12]];
  let observed=false;
  for(const at of poses){
    const frame=dome(at),plane=make({},patterned,at);
    for(let i=0;i<36;i++)for(const z of [0,.06,.12,.18,.22,.37,.68,.96]){
      const a=i*Math.PI/18,r=Math.sqrt(1-z*z),ray=[r*Math.cos(a),r*Math.sin(a),z];
      const mapped=cloudDomeRay(frame,ray);
      close(Math.hypot(...mapped),1);
      assert.equal(Math.sign(mapped[2]),Math.sign(z));
      close(stretch(frame,ray),1,1e-7);
      if(stretch(plane,ray)>8)observed=true;
    }
  }
  assert.ok(observed);
});
test("dome uses a shared beam coordinate across all solar axes, tiling, time wrap and weather",()=>{
  for(const axis of suns){
    const start=dome(eye,axis,{phase:0}),stop=dome(eye,axis,{phase:64});
    assert.deepEqual(start,stop);
    const other=eye.map((v,i)=>v+axis[i]*140);
    const joined=dome(other,axis,{phase:0});
    cloudDomeRay(start,axis).forEach((v,i)=>close(v,cloudDomeRay(joined,axis)[i]));
    close(cloudBeam(start,.73,eye),cloudBeam(joined,.73,other));
    const f=dome([-.01,-.01,0],axis),g=dome([.01,.01,0],axis);
    close(cloudBeam(f,1,[5,9,12]),cloudBeam(g,1,[5,9,12]));
    close(cloudBeam(dome(eye,axis,{weather:"shower",cycle:true,phase:14}),1,eye),1);
  }
});

if(process.env.TOUGE_CLOUD_REPLAY)test("registered motion clip eyes agree with the directional sky and preserve fixed receivers",async t=>{
  const name=process.env.TOUGE_CLOUD_REPLAY;
  assert.match(name,/^[a-z][a-z0-9-]{0,31}$/);
  const {readFileSync}=await import("node:fs"),{inflateSync}=await import("node:zlib");
  const {createHash}=await import("node:crypto");
  const run=JSON.parse(readFileSync(new URL("../.work/skyline/lab/motion/"+name+"/report.json",import.meta.url)));
  assert.equal(run.registration.id,"bceeb93f22d4a11d");
  const hash="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09";
  const packet=readFileSync(new URL("./generated/projects/skyline/growth/"+hash+".bin",import.meta.url));
  assert.equal(createHash("sha256").update(packet).digest("hex"),hash);
  const field=cloudField(inflateSync(packet));
  assert.ok(run.captures.length>0);
  for(const variant of ["plane","dome"])for(const [i,axis] of suns.entries()){
    const forEye=(position,settings)=>variant==="plane"?make(settings,field,position,axis):
      cloudDomeFrame(field,position,axis,{...enabled,cloudDome:true,...settings});
    const errors=[],steps=[],beams=[];
    for(const clip of run.captures){
      let previous;
      for(const row of clip.trial.results){
        const at=row.projection.slice(0,3),state={wind:run.trial.state.wind,phase:row.phase};
        const f=forEye(at,state),ray=cloudDomeRay(f,axis),beam=cloudBeam(f,1,at);
        beams.push(beam);
        errors.push(Math.abs(field.sample(...ray)-(1-beam)/.44));
        if(previous!==undefined)steps.push(Math.abs(beam-previous));
        previous=beam;
        const shifted=forEye([at[0]+150,at[1]-168,at[2]],state);
        close(beam,cloudBeam(shifted,1,at));
      }
    }
    const mean=arr=>arr.reduce((n,x)=>n+x,0)/arr.length;
    t.diagnostic(JSON.stringify({variant,axis:i,n:beams.length,mean:mean(beams),meanError:mean(errors),
      peakError:Math.max(...errors),peakStep:Math.max(...steps)}));
    assert.ok(beams.every(x=>x>=.56&&x<=1));
    if(name==="route01"){
      assert.equal(beams.length,504);
      assert.ok(mean(errors)<.03&&Math.max(...steps)<.005);
    }
  }
});
