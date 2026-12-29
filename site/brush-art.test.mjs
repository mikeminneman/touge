import test from "node:test";
import assert from "node:assert/strict";
import {brushArt,brushGrid} from "./brush-art.mjs";

const pose={eye:[0,0,1],forward:[1,0,0],right:[0,-1,0],up:[0,0,1]};
const root=(x,y)=>[x,y,0,.5,1,2,42];

test("art variants keep the registered ENU dimensions, including on a reverse view",()=>{
  const rows=[[...root(20,1),"grass"],[...root(25,1),"bamboo"],[...root(30,1),"wood"]];
  const collect=brushGrid(rows);
  const a=collect(pose,1,.5).points.slice();
  assert.equal(a.length,30);
  for(let i=0;i<3;i++) assert.deepEqual(Array.from(a.slice(i*10,i*10+5)),rows[i].slice(0,5));
  assert.deepEqual([a[5],a[15],a[25]],[3,2,2]);
  assert.ok(a[7]>a[17] && a[17]>a[27]);
  const reverse={...pose,eye:[40,0,1],forward:[-1,0,0],right:[0,1,0]};
  assert.deepEqual(collect(reverse,1,.5).points,a);
  assert.deepEqual(brushGrid(rows)(pose,1,.5).points,a);
});

test("contact patches use the supplied east and north gradients and stop before 65 m",()=>{
  const collect=brushGrid([root(65,0),[...root(64,0),"scrub",.5,-.25],root(15,0)]);
  const {points,near}=collect(pose,1,.5);
  assert.equal(near,2);
  assert.deepEqual([points[0],points[10],points[20]],[15,64,65]);
  assert.deepEqual([points[15],points[18],points[19]],[4,.5,-.25]);
  assert.deepEqual([points[8],points[9]],[0,0]);
  for(const slopes of [[.25],[0,NaN],[1,Infinity]]) {
    assert.throws(()=>brushGrid([[...root(4,0),"scrub",...slopes]]),/Invalid brush/);
  }
});

test("view culling includes the whole crown and follows an off-road camera across grid cells",()=>{
  const collect=brushGrid([
    root(10,10.3),root(10,12),root(-12,0),root(149,0),root(150,0),root(3,-340),
    [9,0,6,.5,1,2,123],
  ]);
  assert.deepEqual(Array.from(collect(pose,1,.5).points.filter((_,i)=>i%10===0)),[10,149]);
  assert.deepEqual(Array.from(collect({...pose,eye:[-32,-340,1]},1,.5).points.slice(0,5)),[3,-340,0,.5,1]);
  assert.equal(collect({...pose,eye:[-32,-1600,1]},1,.5).points.length,0);
});

test("invalid proxy dimensions, unknown habitats and non-finite positions fail before upload",()=>{
  for(const [index,value] of [[0,NaN],[2,Infinity],[3,0],[4,-1],[5,3],[6,-1],[6,.3],[7,"water"]]) {
    const row=root(10,-1);
    row[index]=value;
    assert.throws(()=>brushGrid([row]),/Invalid brush/);
  }
  assert.throws(()=>brushGrid([[1,2,3]]),/Invalid brush/);
});

test("shade and leaf draws restore the shared stage bindings and leave the control side untouched",t=>{
  // A state recorder, not a shader compiler. Inspect the silhouettes on the local stage.
  const ctx=new Proxy({getImageData:()=>({data:new Uint8ClampedArray(256*256*4*8)})},
    {get:(o,k)=>o[k]??(()=>{})});
  const before=globalThis.document;
  globalThis.document={createElement:()=>({getContext:()=>ctx})};
  t.after(()=>{if(before) globalThis.document=before; else delete globalThis.document;});
  const state={CURRENT_PROGRAM:"stage",VERTEX_ARRAY_BINDING:"mesh",ARRAY_BUFFER_BINDING:"data",
    TEXTURE_BINDING_2D_ARRAY:"texture",SAMPLES:4,ACTIVE_TEXTURE:0,DEPTH_WRITEMASK:true,
    BLEND_SRC_RGB:1,BLEND_DST_RGB:0,BLEND_SRC_ALPHA:1,BLEND_DST_ALPHA:0};
  const baseline={...state}, enabled=new Set(), calls=[];
  let split;
  const gl=new Proxy({
    TEXTURE0:0,drawingBufferWidth:1280,drawingBufferHeight:720,
    getContextAttributes:()=>({antialias:true}),getParameter:k=>state[k],
    getShaderParameter:()=>true,getProgramParameter:()=>true,getUniformLocation:(_,k)=>k,
    useProgram:v=>state.CURRENT_PROGRAM=v,bindVertexArray:v=>state.VERTEX_ARRAY_BINDING=v,
    bindBuffer:(_,v)=>state.ARRAY_BUFFER_BINDING=v,bindTexture:(_,v)=>state.TEXTURE_BINDING_2D_ARRAY=v,
    isEnabled:k=>enabled.has(k),enable:k=>enabled.add(k),disable:k=>enabled.delete(k),
    blendFuncSeparate:(...v)=>[state.BLEND_SRC_RGB,state.BLEND_DST_RGB,state.BLEND_SRC_ALPHA,state.BLEND_DST_ALPHA]=v,
    depthMask:v=>state.DEPTH_WRITEMASK=v,uniform1f:(k,v)=>{if(k==="wipe") split=v;},
    drawArraysInstanced:(...args)=>calls.push([...args,state.DEPTH_WRITEMASK]),
  },{get:(o,k)=>o[k]??(/^[A-Z0-9_]+$/.test(k)?k:()=>({}))});
  const draw=brushArt(gl,[root(10,0),root(80,0),root(800,0)]);
  assert.deepEqual(state,baseline);
  assert.equal(draw.bytes,2796192+3*40);
  assert.deepEqual(draw(pose,80,1),{calls:0,count:0,triangles:0});
  assert.deepEqual(draw(pose,80,.25),{calls:2,count:2,triangles:26});
  assert.deepEqual(calls,[["TRIANGLES",0,6,1,false],["TRIANGLES",0,36,2,true]]);
  assert.equal(split,320);
  assert.deepEqual(state,baseline);
  assert.equal(enabled.size,0);
  calls.length=0;
  const contact=brushArt(gl,[root(80,0)],[root(8,1)]);
  assert.deepEqual(contact(pose,80,0),{calls:2,count:1,triangles:14});
  assert.deepEqual(calls,[["TRIANGLES",0,6,1,false],["TRIANGLES",0,36,1,true]]);
  assert.deepEqual(state,baseline);
});
