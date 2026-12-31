import test from "node:test";
import assert from "node:assert/strict";
import {checkLitter,combineLitter,litterBytes,litterShader,litterShaderFine} from "./sky-litter.mjs";

function fixture(){
  const meta={id:"bceeb93f22d4a11d",frame:"f",ticket:"a",mesh:"m"};
  const map={...meta,n:256,cell:128,cells:Array(191)};
  const verge="ef88612b2cea45b8ca950b1b851880969d5fb27e87e123d19e24e05543a3ba51";
  const base={survey:"c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7",
    mask:{file:verge+".bin",size:682560,bytes:79403,compressed:true}};
  const doc={...meta,verge,schema:1,layout:[2048,1264,256,191,14],eligible:2025898,
    surface:"816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87",
    screen:"85180e2c4fad90f34480ea1667a5921f44a42e1fdb74e0a1894b8d31f61c7018",
    mask:{file:"9c6cea71d8878131ec45b91a136fe5709e035245ea24d9d0a57b7a2607d32786.bin",
      size:4194304,bytes:857686,compressed:true}};
  return [meta,doc,base,map];
}

test("registered litter requires the matching field, verge, support and V9 route",()=>{
  checkLitter(...fixture());
  for(const mutate of [
    (m,d)=>d.id="bad",(m,d)=>d.layout[1]--,(m,d)=>d.mask.size--,(m,d)=>d.eligible--,
    (m,d)=>d.screen="old",(m,d)=>d.surface="wrong",(m,d,b)=>b.mask.bytes++,
    (m,d,b,s)=>s.ticket="different",(m,d,b,s)=>s.cells.pop(),(m,d)=>m.mesh="other"
  ]){
    const args=fixture();mutate(...args);
    assert.throws(()=>checkLitter(...args));
  }
});

test("original unfiltered verge addresses are byte exact, including all four corners",()=>{
  const src=new Uint8Array(540*1264);
  src[0]=2;src[539]=54;src[src.length-540]=129;src[src.length-1]=255;
  const raw=new Uint8Array(2048**2);
  raw[2048*1264]=33;raw[2048*64+832]=155;
  const out=combineLitter(raw.buffer,src.buffer);
  for(let i=0;i<1264;i++)assert.deepEqual(out.slice(2048*i,2048*i+540),src.slice(i*540,i*540+540));
  assert.equal(out[2048*1264],33);
  assert.equal(out[2048*64+832],155);
  assert.equal(litterBytes,5586944);
  assert.throws(()=>combineLitter(out.buffer,src.buffer));
  raw.fill(0);raw[raw.length-1]=14;
  assert.throws(()=>combineLitter(raw.buffer,src.buffer));
  assert.throws(()=>combineLitter(raw.buffer.slice(1),src.buffer));
  raw.fill(0);src[125]=128;
  assert.throws(()=>combineLitter(raw.buffer,src.buffer));
});

test("whole shader emits colour only with no additional sampler or displacement",()=>{
  for(const shader of [litterShader,litterShaderFine]){
    assert.doesNotMatch(shader,/uniform\s+.*sampler|gl_Position|gl_FragDepth|discard|dFdx|dFdy|\bpatch\b/);
    assert.match(shader,/float gate=bankClear\(pos.xy\)/);
    assert.match(shader,/float allowed=litterSupport\(pos.xy\)/);
  }
  assert.match(litterShaderFine,/vec3 skyLitterFine\(.*vec2 dz\)/);
  assert.match(litterShader,/texelFetch\(vergeMap,location,0\)/);
  assert.match(litterShader,/bankClear\(pos.xy\)/);
});
