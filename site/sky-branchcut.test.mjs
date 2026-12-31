import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {dirname,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {branchcutRows,branchcutMark,branchcutVertex} from "./sky-branchcut.mjs";
import {packet,roots,root} from "./growth-model.mjs";
import {hedgeOption} from "./sky-bamboo.mjs";
import {ridgeShapes} from "./sky-trials.mjs";
import {sprayShapes} from "./sky-sprays.mjs";

test("Marks survive Float32 upload, leave stratum unchanged and preserve the four far cards",()=>{
  const free=[2,4,6,8,9,11,12];
  const marks=new Set();
  for(const i of free)for(const j of free)for(const k of free){
    if(i>=j||j>=k)continue;
    const bits=(1<<i)|(1<<j)|(1<<k);
    for(const index of [75,76]){
      const value=branchcutMark(index,bits,24,1);
      assert.ok(value>1&&value<1.5);
      assert.equal(Math.fround(value),value);
      const code=(value-1)*65536;
      assert.equal(code>>1,bits);
      assert.equal(code&1,index-75);
      assert.equal((code>>1)&0b10101010,0);
      marks.add(value);
    }
  }
  assert.equal(marks.size,70);
  assert.match(branchcutVertex,/plant\.y!=24\./);
  assert.match(branchcutVertex,/vertex\/\(middle\?6:8\)/);
  assert.match(branchcutVertex,/\(code>>1\)&6996/);
  assert.doesNotMatch(branchcutVertex,/gl_Position/);
});

test("Far, held, alternate, pinned-class and malformed marks fail closed",()=>{
  for(const index of [36,37,38,77,78,99,100])assert.throws(()=>branchcutMark(index,592,24,1));
  for(const code of [-1,0,4,5,64.5,592+1,592+4,592+128,2**32+592,NaN])
    assert.throws(()=>branchcutMark(75,code,24,1));
  for(const pair of [[25,1],[24,1.01],[24,0],[24,2],[24,NaN],[8,1]])
    assert.throws(()=>branchcutMark(76,592,...pair));
});

const site=dirname(fileURLToPath(import.meta.url));
const local=resolve(site,root);
const ledger=process.env.TOUGE_BRANCHCUT_REPLAY==="1"?
  resolve(site,"../.work/skyline/lab/branchcut/lab-branchcut.json"):resolve(local,"lab-branchcut.json");
test("V9 marks only registered Sprays leftovers, without modifying the source rows",{
  skip:process.env.TOUGE_BRANCHCUT_REPLAY!=="1"&&!existsSync(ledger)
},async t=>{
  const fetch=globalThis.fetch;
  t.after(()=>{globalThis.fetch=fetch;});
  const bytes=readFileSync(ledger);
  globalThis.fetch=async name=>{
    assert.ok(name.startsWith(root)&&/^[a-z0-9-]+\.(bin|json)$/.test(name.slice(root.length)));
    return new Response(name===root+"lab-branchcut.json"?bytes:readFileSync(resolve(site,name)));
  };
  const meta=JSON.parse(readFileSync(resolve(local,"index.json")));
  const edge=await hedgeOption(meta,"edge",mesh=>mesh);
  const ridge=await ridgeShapes(meta,edge,mesh=>mesh);
  const sprays=await sprayShapes(meta,ridge);
  await assert.rejects(branchcutRows(meta,ridge),/Sprays/);
  await assert.rejects(branchcutRows({...meta,id:"changed"},sprays));
  const cuts=await branchcutRows(meta,sprays);
  assert.equal(cuts.bytes,779);
  assert.equal(cuts.size,1);
  const [[file,rows]]=cuts;
  assert.deepEqual([...rows],[[4427,2368],[4473,592],[13199,2308]]);
  const record=meta.proposal.cells.find(c=>c.file===file);
  const data=roots(await packet(record),record,1,true,meta.proposal.ranges,true);
  const snapshot=data.slice();
  const pairs=new Map(Array.from(branchcutVertex.matchAll(/case (\d+):id=(\d+);/g),m=>[+m[1],+m[2]]));
  assert.deepEqual([...pairs],[[14,9],[16,11],[17,4],[19,6],[21,8],[23,2]]);
  for(const [row,bits] of rows){
    for(const lod of [0,1]){
      const z=branchcutMark(75+lod,bits,data[16*row+13],data[16*row+14]);
      const code=(Math.fround(z)-1)*65536;
      const indices=sprays.shapes[lod].indices;
      const removed=vertex=>{
        const id=Math.floor(vertex/((code&1)?6:8));
        return !!((code>>1)&(1<<(pairs.get(id)??id)));
      };
      let dropped=0;
      for(let i=0;i<indices.length;i+=3){
        const gone=indices.slice(i,i+3).filter(removed).length;
        assert.ok(gone===0||gone===3);
        dropped+=gone/3;
      }
      assert.equal(dropped,lod===0?36:12);
    }
  }
  assert.deepEqual(data,snapshot);
  for(const map of [sprays.holds,sprays.ridgeRows]){
    const set=map.get(file);
    const first=set.values().next().value;
    set.delete(first);set.add(4473);
    await assert.rejects(branchcutRows(meta,sprays),/protected/);
    set.delete(4473);set.add(first);
  }
  bytes[0]^=1;
  await assert.rejects(branchcutRows(meta,sprays),/Changed/);
});
