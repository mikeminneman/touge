import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,basename} from "node:path";
import {stripeArea,inkMap} from "./sky-ink.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {groundFragment,control} from "./growth-shaders.mjs";

test("coverage is symmetric, monotone and conserves the width of a thin stripe",()=>{
  for(const [dx,dy] of [[.07,0],[0,.30],[.4,.4],[.03,-1.7],[-.51,.29]]){
    let sum=0,prior=1;
    for(let i=0;i<=2000;i++){
      const d=i/1000,area=stripeArea(d,.075,dx,dy);
      assert.ok(area>=-1e-12&&area<=prior+1e-12);
      assert.ok(Math.abs(area-stripeArea(-d,.075,-dy,dx))<1e-12);
      sum+=(i?2:1)*area;
      prior=area;
    }
    assert.ok(Math.abs(sum/1000-.15)<.000003);
  }
  assert.equal(stripeArea(0,.075,0,0),1);
  assert.equal(stripeArea(.11,.075,.01,.02),0);
  assert.ok(Math.abs(stripeArea(.075,.075,.06,.03)-.5)<1e-12);
});

test("oblique coverage agrees with an independent subpixel grid",()=>{
  for(const [d,dx,dy] of [[-.067,.12,.32],[.13,-.11,.14],[.23,.79,.063],[.007,.092,.092]]){
    let count=0;
    for(let i=0;i<512;i++)for(let j=0;j<512;j++)
      if(Math.abs(d+(i-255.5)*dx/512+(j-255.5)*dy/512)<.075)count++;
    assert.ok(Math.abs(stripeArea(d,.075,dx,dy)-count/512**2)<.001);
  }
});

test("preview controls round trip independently of geometry and never enrol V9",()=>{
  for(const active of [true,false]){
    const state=viewState("ink=1&sprays=1&branchcut=1",active,false);
    assert.equal(state.ink,active);
    assert.equal(state.branchcut,active);
    assert.equal(viewState(viewURL(state),active,false).ink,active);
  }
  assert.equal(viewState("branchcut=1",true,false).branchcut,false);
  assert.equal(viewState("",true,false).ink,false);
  assert.doesNotMatch(control.groundFragment,/inkStudy|inkSurface|inkAmount/);
  assert.match(groundFragment,/inkStudy&&\(slot==2\|\|slot==6\|\|slot==11\)/);
  assert.match(groundFragment,/return mix\(mix\(diffuse,film,reflection\),stripe,inkAmount\)/);
  assert.match(groundFragment,/range<=12\.\|\|range>=145\./);
});

test("local upload validates the exact field, shares pending work and restores a failed binding",
  {skip:!process.env.TOUGE_INK_REPLAY},async t=>{
    const folder=process.env.TOUGE_INK_REPLAY;
    const meta=JSON.parse(await readFile(join(folder,"lab-ink.json")));
    const old=globalThis.fetch;
    t.after(()=>{globalThis.fetch=old;});
    globalThis.fetch=async url=>new Response(await readFile(join(folder,basename(String(url)))));
    let bound=17,fault=1,deleted=0;
    const gl={NO_ERROR:0,getParameter:()=>bound,bindTexture:(_,tex)=>{bound=tex;},
      texParameteri(){},createTexture:()=>19,deleteTexture:()=>{deleted++;},getError:()=>fault,
      texImage2D(...args){assert.equal(args.at(-1).byteLength,meta.packet.size);}};
    await assert.rejects(inkMap(gl,{...meta,mesh:"other"}).load(),/Different paint/);
    const study=inkMap(gl,meta);
    await assert.rejects(study.load(),/upload failed/);
    assert.equal(deleted,1);assert.equal(bound,17);
    fault=0;
    assert.deepEqual(await Promise.all([study.load(),study.load()]),[meta.packet.bytes,0]);
    assert.equal(study.resident,meta.packet.size);assert.equal(bound,17);
    study.dispose();assert.equal(deleted,2);assert.equal(study.resident,0);
});
