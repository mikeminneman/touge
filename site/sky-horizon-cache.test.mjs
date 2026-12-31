import test from "node:test";
import assert from "node:assert/strict";
import {cachePlan,cacheWindow,foldHorizon,foldWindow,horizonCache} from "./sky-horizon-cache.mjs";
import {horizonSelection,horizonSections,horizonCells,maskedHorizon} from "./sky-horizon.mjs";

const mask=bits=>[bits,...Array(15).fill(0)];
function registry(){
  const adjacent=Array.from({length:40},()=>[]);
  adjacent[0]=[0,1];adjacent[1]=[1,2];adjacent[21]=[0];adjacent[22]=[0,2];
  adjacent[23]=[1,2];
  const rows=[0,1,2].map(i=>({source:{id:i+"_0",box:[128*i,0,0,128*i+10,10,10]}}));
  const windows=adjacent.map((ids,k)=>new Map(ids.map(id=>[id,mask(k===21?8:1)])));
  return {adjacent,windows,rows,step:50};
}

test("warm spans bridge at most twenty empty bands without filling a visibility gap",()=>{
  const reg=registry(),before=structuredClone(reg),bands=cachePlan(reg);
  const first=bands[0].get(0);
  assert.equal(first,bands[21].get(0));
  assert.equal(first,bands[22].get(0));
  assert.equal(first.first,0);assert.equal(first.last,22);
  assert.deepEqual([...first.bits],mask(9));
  assert.notEqual(bands[1].get(1),bands[23].get(1));
  assert.deepEqual(cacheWindow(reg,bands,[-1400,0,0],500,true).draw,[]);
  assert.deepEqual(reg,before);
  for(const b of [1,2.5,NaN,-1,100])assert.throws(()=>cachePlan(reg,b));
});

test("prefetch never changes exact V4 near ownership, masks, clamping or order",()=>{
  const reg=registry(),bands=cachePlan(reg);
  for(const guide of [-2,0,24.99,25,100,1049,1050,1099,2000]){
    for(const borrow of [true,false])for(const d of [1200,1201,1220,1220.01,1260,1260.01,1600]){
      const eye=[-d,0,0],test=cacheWindow(reg,bands,eye,guide,borrow);
      const expected=horizonSelection(reg,eye,guide,borrow);
      assert.deepEqual(test.draw,expected.draw);
      assert.deepEqual(test.shared,expected.shared);
      assert.deepEqual([...test.masks.keys()],expected.draw);
      for(const id of expected.draw){
        assert.equal(test.masks.get(id),reg.windows[test.key].get(id));
        assert.equal(test.need.get(id),bands[test.key].get(id));
      }
    }
  }
  const here=cacheWindow(reg,bands,[-1230,0,0],0,true);
  assert.deepEqual(here.shared,["0_0"]);assert.deepEqual(here.draw,[1]);
  assert.deepEqual([...here.need.keys()],[1,0,2]);
  assert.deepEqual([...cacheWindow(reg,bands,[-2000,0,0],1000,true).need.keys()],[0]);
  assert.throws(()=>cacheWindow(reg,bands,[NaN,0,0],0,true));
});

function fixture(){
  const raw=new ArrayBuffer(4*96),parts=[];
  [1,5,12,14].forEach((slot,k)=>{
    const pos=k*96,x=-127+8*[0,1,3,0][k];
    const words=new Float32Array(raw,pos,21);
    const bytes=new Uint8Array(raw,pos,84);
    for(let j=0;j<3;j++){
      bytes.fill(245+j*2+k,j*28,j*28+28);
      bytes[j*28+15]=slot;
      words[j*7]=x+(j===0?1:0);words[j*7+1]=j===1?2:1;
    }
    new Uint32Array(raw,pos+84,3).set([2,0,1]);
    parts.push([slot,3,3,x,1,-5,x+1,2,5]);
  });
  return {raw,row:{source:{size:raw.byteLength,id:"-1_0"},size:raw.byteLength,parts},
    span:{id:0,bits:mask(3)}};
}

test("folded indices preserve whole ordered faces, overlapping materials and packed 28-byte records",()=>{
  const {raw,row,span}=fixture(),copy=raw.slice(0);
  const original=horizonSections(raw,row),cells=horizonCells(original,row.source.id);
  const fold=foldHorizon(raw,row,span);
  assert.equal(fold.vertices.byteLength,9*28);
  assert.deepEqual([...fold.labels],[0,1,0]);
  for(const bits of [1,2,3]){
    const exact=maskedHorizon(original,cells,mask(bits)),q=foldWindow(fold,span,mask(bits));
    assert.ok(q.indices instanceof Uint16Array);
    assert.deepEqual(q.parts,exact.parts);
    for(const [i,id] of exact.indices.entries()){
      const j=q.indices[i];
      assert.deepEqual(fold.vertices.slice(28*j,28*j+28),original.vertices.slice(28*id,28*id+28));
    }
  }
  assert.deepEqual(raw,copy);
});

test("invalid or out-of-span masks, damaged material and bad corners fail closed",()=>{
  const {raw,row,span}=fixture(),fold=foldHorizon(raw,row,span);
  for(const m of [null,[],mask(0),mask(8),mask(9),[...mask(1),1]])
    assert.throws(()=>foldWindow(fold,span,m));
  const wrong=raw.slice(0);new Uint8Array(wrong)[15]=12;
  assert.throws(()=>foldHorizon(wrong,row,span),/material/);
  assert.throws(()=>foldHorizon(raw.slice(4),row,span),/Truncated/);
  new Uint32Array(raw,84,1)[0]=3;
  assert.throws(()=>foldHorizon(raw,row,span),/corner/);
});

test("16-bit primitive restart is never used as a vertex",()=>{
  const n=65538,raw=new ArrayBuffer(32*n);
  const bytes=new Uint8Array(raw),indices=new Uint32Array(raw,n*28,n);
  for(let i=0;i<n;i++){bytes[28*i+15]=1;indices[i]=i;}
  const row={size:raw.byteLength,source:{size:raw.byteLength,id:"0_0"},parts:[[1,n,n,0,0,0,0,0,0]]};
  assert.throws(()=>foldHorizon(raw,row,{bits:mask(1)}),/16-bit/);
});

test("loading only accepts the original signed V4 manifest and dispose releases pending state",async t=>{
  let calls=0;
  t.mock.method(globalThis,"fetch",async url=>{
    calls++;
    assert.equal(url,"generated/projects/skyline/growth/lab-horizon-v4.json");
    return new Response("{}");
  });
  const c=horizonCache(null,{},()=>assert.fail("unexpected notify"),()=>assert.fail("unexpected packet"));
  await assert.rejects(c.load(),/Changed local data/);
  assert.equal(calls,1);
  c.dispose();
  assert.equal(c.pending,0);assert.equal(c.blocked,false);
  assert.equal(c.resident,0);assert.equal(c.transferred,0);assert.equal(c.requests,0);
});
