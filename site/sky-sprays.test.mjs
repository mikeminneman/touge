import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname,resolve} from "node:path";
import {appendSprays,sprayShapes,sprayPacket} from "./sky-sprays.mjs";
import {root} from "./growth-model.mjs";
import {hedgeOption} from "./sky-bamboo.mjs";
import {ridgeShapes} from "./sky-trials.mjs";
import {makeBins} from "./growth-plants.mjs";

const allowed=new Map([["main",28]]);
const original=new Map([["main",new Set([12,13,15])]]);
const held=new Map([["main",new Set([6])]]);
const pinned=new Map([["main",new Set([8])]]);
const apply=values=>appendSprays({main:values},allowed,original,held,pinned);

test("Sprays appends count ranges to a copy and retains first, last and unselected rows",()=>{
  const {ridgeRows,total,runs}=apply([0,2,4,1,26,2]);
  assert.equal(total,5);
  assert.equal(runs,3);
  assert.deepEqual(ridgeRows.get("main"),new Set([12,13,15,0,1,4,26,27]));
  ridgeRows.get("main").delete(12);
  assert.deepEqual(Array.from(original.get("main")),[12,13,15]);
});

test("Sprays cannot borrow habitat, a protected or frozen row, or an existing shape",()=>{
  for(const values of [[1,2,5,3],[0,1,8,1],[0,1,13,1],[12,1]])
    assert.throws(()=>apply(values),/protected/);
  for(const values of [[2,0],[0,-3],[2,.5],[0,1,1,2],[1,1,0,1],[27,2],[-1,3],[1,2,3],[],["1",1]])
    assert.throws(()=>apply(values));
  assert.throws(()=>appendSprays({habitat:[0,1]},allowed,original,held,pinned));
  assert.deepEqual(Array.from(original.get("main")),[12,13,15]);
});

test("The same source row goes to the same visible and shadow group after a tile subset",()=>{
  const {ridgeRows}=apply([1,2]);
  const bins=makeBins([],held,false,null,false,ridgeRows);
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,-1,0],up:[0,0,1],tx:1,ty:1,rx:1.414,ry:1.414};
  const data=new Float32Array(16*4);
  for(let i=0;i<4;i++)data.set([5,0,0,.5,0,0,0,1,1,1,1,1,2,i===2?25:24,1,-1],16*i);
  const tile={data,record:{file:"main"},sourceRows:Uint32Array.of(6,1,12,7)};
  for(const cast of [false,true]){
    assert.equal(bins.gather(view,[tile],cast),4);
    for(const ix of [36,75,99,102])assert.equal(bins.bins[ix].count,1);
  }
});

const site=dirname(fileURLToPath(import.meta.url));
const local=resolve(site,root);
test("The complete published selector pairs without uploading or changing any previous shape",{
  skip:!existsSync(resolve(local,sprayPacket.file))
},async t=>{
  const fetch=globalThis.fetch;
  t.after(()=>{globalThis.fetch=fetch;});
  globalThis.fetch=async name=>{
    assert.ok(name.startsWith(root)&&/^[a-z0-9-]+\.(bin|json)$/.test(name.slice(root.length)));
    return new Response(readFileSync(resolve(site,name)));
  };
  const meta=JSON.parse(readFileSync(resolve(local,"index.json")));
  let uploads=0;
  const upload=()=>++uploads;
  const edge=await hedgeOption(meta,"edge",upload);
  const ridge=await ridgeShapes(meta,edge,upload);
  const result=await sprayShapes(meta,ridge);
  const count=rows=>Array.from(rows.values()).reduce((s,v)=>s+v.size,0);
  assert.equal(uploads,12);
  assert.equal(result.shapes,ridge.shapes);
  assert.equal(result.alternate,ridge.alternate);
  assert.equal(result.bytes,16626);
  assert.equal(count(result.holds),829);
  assert.equal(count(ridge.ridgeRows),6865);
  assert.equal(count(result.ridgeRows),14692);
  const falsified=structuredClone(ridge);
  falsified.ridgeRows.values().next().value.add(1e8);
  await assert.rejects(sprayShapes(meta,falsified),/Changed/);
  const modified=structuredClone(ridge);
  modified.holds.values().next().value.add(1e8);
  await assert.rejects(sprayShapes(meta,modified),/Changed/);
  await assert.rejects(sprayShapes({...meta,id:"unknown"},ridge));
});
