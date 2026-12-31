import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import {matching} from "./art-stream.mjs";
import {viewState,viewURL,snapshotURL} from "./growth-model.mjs";
import {initialView,activeScene} from "./sky-scenes.mjs";
import {solarFrame,directional} from "./sky-shadow.mjs";
import {groundVertex,groundFragment} from "./growth-shaders.mjs";

test("Wet paint reuses the selected sun's gain on both ends of the coverage mix",()=>{
  const [,source]=directional(groundVertex,groundFragment,"ground");
  const at=source.indexOf("surfaceGain=gain;");
  const relight=source.indexOf("if(solarTrial())illumination=surfaceGain;");
  assert.ok(at>0&&relight>at);
  for(const end of ["inkGrey","inkWhite"])
    assert.ok(source.indexOf(end+"=weatherLight(atmosphere("+end+"*illumination")>relight);
  assert.ok(!groundFragment.includes("surfaceGain"));
});

test("Copying running rain or wind freezes only the shared camera, even at phase zero",()=>{
  for(const key of ["july","storm","tour","inversion"])for(const phase of [0,14,17.234,63.75]){
    const scene=initialView("scene="+key+"&width=982&m=4400&yaw=31",true,false);
    scene.phase=phase;
    const snapshot=initialView(snapshotURL(scene),true,false);
    assert.ok(scene.animate&&!snapshot.animate);
    for(const k of ["phase","weather","cycle","wind","sun","m","yaw","resolution","mirror","filmEdges"])
      assert.equal(snapshot[k],scene[k],key+" "+k);
  }
});
import {atmosphere} from "./sky-atmosphere.mjs";
import {checkJuly,julyPin,julyPixels} from "./sky-july.mjs";

const base="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09.bin";
const axis=[-.8748725619475716,.11061277711292504,.4715536171960288];
test("Afternoon faces west-northwest while older east-lit links keep their orientation",()=>{
  const scene=initialView("scene=july&phase=7",true,false);
  const state=viewState(viewURL(scene),true,false);
  assert.equal(activeScene(scene),"july");
  assert.equal(state.sun,"july");
  assert.ok(state.clouds&&state.cast&&state.cloudDome&&state.cloudLight);
  assert.ok(!state.terrace&&!state.matGap&&!state.hollow);
  assert.equal(viewState(viewURL(scene),false,false).sun,"");
  for(const eye of [[0,0,0],[1830,-4368,39],[3566,-8398,6]]){
    const frame=solarFrame(eye,state.sun);
    assert.ok(frame.basis.slice(6).every((v,i)=>Math.abs(v-axis[i])<1e-10));
    assert.equal(solarFrame(eye,"low").azimuth,110);
  }
  assert.equal(initialView("scene=sunset",true,false).sun,"low");
});

test("Refuse a changed sun, swapped sky or incomplete cloud page",()=>{
  const doc={version:1,base:base.slice(0,-4),axis,packet:{
    file:"bdf66052606b3e825be7ed547aa4afdfd13d19f91902ec22629113494500359b.bin",
    size:1048576,bytes:202455,compressed:true}};
  checkJuly(doc,base);
  for(const bad of [{version:2},{axis:axis.slice(0,2)},{axis:[0,1,0]},{axis:[null,0,0]},
    {base:"wrong"},{packet:{...doc.packet,bytes:123}}])assert.throws(()=>checkJuly({...doc,...bad},base));
  const a=new Uint8Array(1048576),b=a.slice();
  a[43]=66;b[43]=67;
  assert.throws(()=>julyPixels(b,a));assert.throws(()=>julyPixels(a,b.slice(4)));
  const rgba=julyPixels(a,b);assert.equal(rgba[86],66);assert.equal(rgba[87],67);
  assert.deepEqual([a[43],b[43]],[66,67]);
});

test("Private July page shares its original coverage and is lazy, reusable and reversible",{
  skip:process.env.TOUGE_JULY_REPLAY!=="1"
},async t=>{
  const home="site/generated/projects/skyline/growth/";
  const read=file=>new Uint8Array(readFileSync(home+file));
  const rec=read("lab-july-cloud.json");
  await matching(rec,julyPin,"Illumination");
  const doc=JSON.parse(new TextDecoder().decode(rec));
  const summer=inflateSync(read(base));
  const calls=[],textures=new Map(),dropped=[];
  let current;
  const gl={TEXTURE_2D:1,TEXTURE0:100,RG8:41,RGBA8:42,
    getUniformLocation:(_,k)=>k,uniform1i(k,v){if(k==="skyMode")calls.push(v);},
    createTexture:()=>({}),activeTexture:u=>assert.equal(u,100),bindTexture:(_,t)=>{current=t;},
    texParameteri(){},texImage2D(t,l,f,w,h,b,a,type,pixels){textures.set(current,[f,w,h,pixels]);},
    deleteTexture:t=>dropped.push(t)};
  const instance=atmosphere(gl,{id:"bceeb93f22d4a11d"},{});
  const hits=[];
  t.mock.method(globalThis,"fetch",async url=>{
    const name=url.split("/").at(-1);
    hits.push(name);
    return new Response(read(name));
  });
  await instance.load("low");
  assert.equal(hits.length,2);
  assert.equal(textures.size,1);
  instance.apply({clouds:true,sun:"low"});
  const old=current;
  assert.throws(()=>instance.apply({clouds:true,sun:"july"}));
  const loaded=await Promise.all([instance.load("july"),instance.load("july")]);
  assert.equal(loaded.reduce((a,b)=>a+b),202455+rec.length);
  assert.equal(instance.resident,7340032);
  instance.apply({clouds:true,sun:"july"});
  const [format,w,h,pixels]=textures.get(current);
  assert.deepEqual([format,w,h],[gl.RG8,2048,512]);
  const merged=new Uint8Array(summer);
  for(let i=0;i<1048576;i++){
    if(pixels[2*i+1]!==summer[4*i+3])assert.fail("Different cloud coverage");
    merged[i*4+2]=pixels[2*i];
  }
  await matching(merged,doc.mergedSha256,"Reassembled sky");
  instance.apply({clouds:true,sun:"low"});
  assert.equal(current,old);assert.deepEqual(calls,[2,3,2]);
  assert.equal(await instance.load("july"),0);
  assert.equal(hits.length,4);
  instance.dispose();assert.equal(dropped.length,2);assert.equal(instance.resident,0);
});
