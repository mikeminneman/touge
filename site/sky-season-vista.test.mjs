import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {autumnVistaMap,autumnVistaShader,checkAutumnVista} from "./sky-season-vista.mjs";
import {groundFragment,control} from "./growth-shaders.mjs";
import {root} from "./growth-model.mjs";

test("the forest treatment reuses one texture on slot 38 and leaves shadows and geometry intact",()=>{
  assert.doesNotMatch(autumnVistaShader,/uniform sampler|gl_Position|discard|gl_FragDepth/);
  assert.doesNotMatch(Object.values(control).join(""),/skyAutumnVista|autumnVistaStudy/);
  assert.match(autumnVistaShader,/surface!=38\|\|d<=255\.\|\|d>=2600\./);
  assert.match(autumnVistaShader,/textureLod\(soil,tc,0\.\)\.r/);
  assert.match(autumnVistaShader,/y\/dot\(pigment,level\)/);
  const main=groundFragment.slice(groundFragment.lastIndexOf("void main(){"));
  const ordinary=main.slice(main.indexOf("if(slot==1||slot==5||slot==12||slot==13||slot==14)"),main.indexOf("if(slot==38||slot==15)"));
  assert.equal((ordinary.match(/texture\(soil,/g)||[]).length,1);
  assert.equal((main.match(/texture\(soil,/g)||[]).length,1);
});

test("an unregistered or absent autumn mask leaves textures alone",async()=>{
  assert.throws(()=>checkAutumnVista({id:"other"},{}),/Unregistered/);
  const map=autumnVistaMap({},{}),saved=globalThis.fetch;
  try{
    globalThis.fetch=async()=>new Response("",{status:404});
    await assert.rejects(map.load(),/Missing/);
    globalThis.fetch=async()=>new Response("{}");
    await assert.rejects(map.load(),/Changed local/);
    assert.equal(map.resident,0);
    assert.equal(map.texture,null);
  }finally{globalThis.fetch=saved}
});

function mock(){
  const prior={},handle={},gl={
    prior,handle,current:prior,alignment:8,deleted:0,fail:false,storage:[],tex:[],
    TEXTURE_BINDING_2D:1,UNPACK_ALIGNMENT:2,TEXTURE_2D:3,R8:4,RED:5,UNSIGNED_BYTE:6,NO_ERROR:0,
    getParameter(key){return key===1?this.current:this.alignment},
    createTexture(){return handle},
    texStorage2D(...params){this.storage=params},
    texSubImage2D(...params){this.tex=params},
    texParameteri(){},
    pixelStorei(key,value){assert.equal(key,2);this.alignment=value},
    bindTexture(t,tex){assert.equal(t,3);this.current=tex},
    getError(){return this.fail?1:0},
    deleteTexture(tex){assert.equal(tex,handle);this.deleted++}
  };
  return gl;
}

if(process.env.TOUGE_SEASON_REPLAY==="1")test("a private R8 upload shares requests, restores all bindings, and can retry",async()=>{
  const local=new URL("../.work/skyline/lab/season/",import.meta.url);
  const meta=JSON.parse(readFileSync(new URL(root+"index.json",import.meta.url)));
  const doc=JSON.parse(readFileSync(new URL("lab-autumn-vista.json",local)));
  for(const corrupt of [
    {mesh:"other"},{frame:"other"},{origin:[-316,-6720]},{cell:8},{size:[1800,620]},
    {raw:"bad"},{nonzero:1},{packet:{...doc.packet,size:1115999}}
  ])assert.throws(()=>checkAutumnVista(meta,{...doc,...corrupt}),/Unregistered/);
  const gl=mock(),map=autumnVistaMap(meta,gl),fetched=[];
  const saved=globalThis.fetch;
  try{
    globalThis.fetch=async path=>{
      fetched.push(path);
      return new Response(readFileSync(new URL(path.slice(root.length),local)));
    };
    gl.fail=true;
    await assert.rejects(map.load(),/transfer/);
    assert.equal(gl.deleted,1);
    assert.equal(map.resident,0);
    assert.equal(gl.current,gl.prior);
    assert.equal(gl.alignment,8);
    gl.fail=false;fetched.length=0;
    assert.deepEqual(await Promise.all([map.load(),map.load()]),[16402,0]);
    assert.equal(await map.load(),0);
    assert.equal(map.resident,1116000);
    assert.deepEqual(fetched,[root+"lab-autumn-vista.json",root+doc.packet.file]);
    assert.deepEqual(gl.storage,[3,1,4,620,1800]);
    assert.deepEqual(gl.tex.slice(0,-1),[3,0,0,0,620,1800,5,6]);
    assert.equal(gl.tex.at(-1).reduce((a,n)=>a+Number(n>0),0),30578);
    assert.equal(map.texture,gl.handle);
    assert.equal(gl.current,gl.prior);
    assert.equal(gl.alignment,8);
  }finally{globalThis.fetch=saved}
});
