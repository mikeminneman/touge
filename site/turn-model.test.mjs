import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {views,project,verify,cell,totals,highlighted} from "./turn-model.mjs";

test("Facing the through road, lower left offsets appear higher in the display",()=>{
  const p=project(views.word,247,460);
  assert.ok(p.xy(.2,11.7)[1]<p.xy(.2,17)[1]);
  assert.ok(p.xy(.2,11.7)[0]<p.xy(-1,11.7)[0]);
  for(const [u,v] of [[-1,15],[-.3,18]]){
    const [a,b]=p.uv(...p.xy(u,v));
    assert.ok(Math.abs(u-a)<1e-9 && Math.abs(v-b)<1e-9);
  }
});

test("An unobserved survey cell cannot become a zero-colour hit",()=>{
  const args=[{origin:[-1,0],width:2,height:1,resolution:.04},new Uint8Array([0,0,100,3,0,110])];
  assert.equal(cell(...args,-1.01,0),null);
  assert.equal(cell(...args,-.98,.05),null);
  assert.equal(cell(...args,-.98,0).count,0);
  assert.deepEqual(cell(...args,-.94,0),{count:3,score:0,tone:110});
});

test("Slider includes the threshold, excludes unrelated shapes and keeps the survey check fixed",()=>{
  const a=Array(101).fill(0);
  a[62]=4;a[65]=2;a[67]=1;
  const m={kind:"stop",levels:a,mobile_cells:[7,4],lp_ground:2,lp_bright:1,flights_bright:[0,0,1]};
  const meta={marks:[m,m,{...m,kind:"arrow"}]};
  assert.equal(highlighted(meta,views.word,65),6);
  assert.equal(highlighted(meta,views.word,67),2);
  assert.equal(highlighted(meta,views.arrow,62),7);
  assert.equal(totals(meta,views.word).bright,8);
});

const base=new URL("./generated/projects/skyline/turn/",import.meta.url);
test("The local evidence retains worn characters and incomplete coverage",{skip:!existsSync(base)},()=>{
  const meta=JSON.parse(readFileSync(new URL("index.json",base),"utf8"));
  const data=readFileSync(new URL("fields.bin",base));
  verify(meta,data);
  assert.equal(createHash("sha256").update(data).digest("hex"),meta.digest);
  assert.equal(meta.hits.length,24983);
  assert.deepEqual(totals(meta,views.word),{bright:1864,total:1874,white:48,ground:79,flights:[17,12,19]});
  assert.deepEqual(meta.marks.at(-1).mobile_bins.slice(-2),[0,0]);
  assert.throws(()=>verify({...meta,station:4987},data));
  meta.marks[0].levels[0]++;
  assert.throws(()=>verify(meta,data));
  meta.marks[0].levels[0]--;
  meta.marks[1].outline_uv[0].pop();
  assert.throws(()=>verify(meta,data));
});
