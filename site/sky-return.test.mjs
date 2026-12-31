import {test} from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import {checkReturn,returnStudy} from "./sky-return.mjs";
import {root,roots,rootBounds,drive,viewpoint} from "./growth-model.mjs";
import {makeBins} from "./growth-plants.mjs";
import {canopyTrimIndex} from "./sky-canopy-trim.mjs";

const folder=new URL(root,import.meta.url);
const read=file=>readFileSync(new URL(file,folder));
const unpack=rec=>{
 const b=read(rec.file),u=rec.compressed?inflateSync(b):b;
 return u.buffer.slice(u.byteOffset,u.byteOffset+u.byteLength);
};
const has=existsSync(new URL("lab-return.json",folder));
const local=(name,fn)=>test(name,{skip:!has},async()=>{
  const meta=JSON.parse(read("index.json"));
  const doc=JSON.parse(read("lab-return.json"));
  const index=meta.proposal.ranges.length+meta.habitat.ranges.length+1;
  await fn(meta,doc,index);
});

test("reserve one fade after the active ranges",()=>{
  const meta={proposal:{ranges:[[],[]]},habitat:{ranges:[[]]}};
  for(const n of [-1,1,2,63.5,64,NaN])assert.throws(()=>returnStudy(meta,n));
  const trial=returnStudy(meta,4);
  assert.deepEqual(trial.fade,[1700,2140]);
  assert.throws(()=>trial.tiles([0,0,0],[]));
});

local("reject stale source rows, duplicate owners and changed fade", (meta,doc)=>{
  checkReturn(meta,doc);
  for(const corrupt of [
    d=>d.cells[0].n++,d=>d.cells[0].rows.push(d.cells[0].rows[0]),
    d=>d.cells[0].rows[0]=-1,d=>d.cells[0].xy[0]++,d=>d.cells[0].rows.pop(),
    d=>d.cells[1]=d.cells[0],d=>d.guards.water--,d=>d.count--,d=>d.fade.reverse()
  ]){
    const invalid=structuredClone(doc); corrupt(invalid);
    assert.throws(()=>checkReturn(meta,invalid));
  }
});

local("exactly one copy across load, stream eviction, replacement and a far turn",async(meta,doc,offset)=>{
  const fetched=[],original=globalThis.fetch;
  try{
    globalThis.fetch=async path=>{
      fetched.push(path);return new Response(read(path.substring(root.length)));
    };
    const trial=returnStudy(meta,offset);
    assert.deepEqual(await Promise.all([trial.load(),trial.load()]),[5026,0]);
    assert.equal(await trial.load(),0);
    assert.deepEqual(fetched,[root+"lab-return.json",root+doc.packet.file]);
    const active=doc.cells.map(c=>{
      const r=meta.proposal.cells.find(r=>r.file===c.file);
      const data=roots(unpack(r),r,1,true,meta.proposal.ranges,true);
      return {record:r,data,bounds:rootBounds(data),dist:400};
    });
    const before=active.map(r=>r.data.slice());
    const eye=[241,-2929,0],absent=trial.tiles(eye,[]);
    const small=trial.resident;
    assert.equal(absent.length,13);
    assert.equal(small,192*(64+8+4));
    const every=trial.tiles(eye,active);
    assert.equal(trial.resident,small+2908*64);
    const other={record:{file:"other"}};
    assert.equal(trial.tiles(eye,[other])[0],other);
    const key=(tile,k)=>tile.record.file+"#"+(tile.sourceRows?.[k]??k);
    const changed=tiles=>{
      const seen=new Map();
      for(const tile of tiles)for(let i=0;i<tile.data.length;i+=16){
        if(tile.data[i+15]!==offset)continue;
        const id=key(tile,i/16);
        assert(!seen.has(id));
        seen.set(id,tile.data.slice(i,i+16));
      }
      return seen;
    };
    const target=changed(absent);
    assert.equal(target.size,192);
    assert.deepEqual(changed(every),target);
    for(let n=0;n<=active.length;n++)assert.deepEqual(changed(trial.tiles(eye,active.slice(n))),target);
    assert(trial.tiles([-9000,10000,0],[]).length===0);
    assert.equal(trial.resident,small);
    assert.throws(()=>trial.tiles(eye,[active[0],active[0]]));
    const bad={...active[0],data:before[0].slice()};
    bad.data[doc.cells[0].rows[0]*16]+=1;
    assert.throws(()=>trial.tiles(eye,[bad]));
    for(const [k,a] of active.entries()){
      assert.deepEqual(a.data,before[k]);
      const changedRows=new Set(doc.cells[k].rows);
      const copy=before[k].slice();
      for(const i of changedRows){assert.equal(copy[i*16+15],13);copy[i*16+15]=offset}
      assert.deepEqual(every[k].data,copy);
    }
  }finally{globalThis.fetch=original}
});

// Real bins must agree as source packets arrive or leave, including trim and wind holds.
local("selected placements and canopy bins match under streaming across 241 eyes",async(meta,doc,offset)=>{
  const route=drive(unpack(meta.drive));
  const ranges=[...meta.proposal.ranges,...meta.habitat.ranges,[880,1020]],index=ranges.length;
  assert.equal(offset,index);
  const trial=returnStudy(meta,index);
  ranges.push(trial.fade);
  const original=globalThis.fetch;
  try{
    globalThis.fetch=async path=>new Response(read(path.substring(root.length)));
    await trial.load();
  }finally{globalThis.fetch=original}
  const active=doc.cells.map(c=>{
   const record=meta.proposal.cells.find(x=>x.file===c.file);
   const data=roots(unpack(record),record,1,true,meta.proposal.ranges,true);
   return {record,data,bounds:rootBounds(data),dist:400};
  });
  let comparisons=0,maximum=0;
  for (const trim of [false,true]){
   const bins=makeBins(ranges,null,true,trim?canopyTrimIndex:null,trim);
   for(let m=3200;m<=8000;m+=20){
    const view=viewpoint(route,{m,yaw:31,pitch:-7,fov:94,height:1.4,lateral:-1.45},1002/564);
    function submitted(tiles){
     const list=[];
     bins.gather(view,trial.tiles(view.eye,tiles),false,true);
     bins.bins.forEach((b,slot)=>{
      for(let i=0;i<16*b.count;i+=16)if(b.data[i+15]===index)list.push([slot,...b.data.slice(i,i+16)].join(","));
     });
     assert.equal(list.length,new Set(list).size);
     return list.sort();
    }
    const full=submitted(active);
    maximum=Math.max(maximum,full.length);

    for(const section of [[],active.slice(6)]){
      assert.deepEqual(submitted(section),full);
      comparisons++;
    }
   }
  }
  assert.equal(comparisons,964);
  assert.equal(maximum,192);
});
