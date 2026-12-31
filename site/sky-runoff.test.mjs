import assert from "node:assert/strict";
import test from "node:test";
import {control} from "./growth-shaders.mjs";
import {runoffVertex,runoffGLSL,runoffBytes,attachRunoff,checkRunoff} from "./sky-runoff.mjs";

test("Only the candidate ground vertex gains a signal, no new sampler",()=>{
  const vertex=runoffVertex(control.groundVertex);
  assert.match(vertex,/layout\(location=5\) in vec2 runoffAttr;/);
  assert.match(vertex,/out vec2 runoffSignal;/);
  assert.match(vertex,/runoffSignal=runoffAttr;/);
  assert.match(vertex,/gl_Position=project\(position\);/);
  assert.match(runoffGLSL,/in vec2 runoffSignal;/);
  assert.doesNotMatch(runoffGLSL,/sampler/);
  assert.doesNotMatch(control.groundVertex+control.groundFragment,/runoff/);
  assert.throws(()=>runoffVertex(vertex),/Unexpected road vertex/);
  assert.throws(()=>runoffVertex("unknown"),/Unexpected road vertex/);
});

test("An enlarged wall cell keeps all three pavement bindings in place",()=>{
  const source=new Uint8Array([12,0,99,82,50,212,133,0]);
  const record={file:"a",parts:[[1,1],[2,2],[6,1],[7,1],[11,1]]};
  const row={versions:["a","b"],groups:[[2,2,0],[6,1,4],[11,1,6]]};
  const a=runoffBytes(source,row,record);
  assert.deepEqual([...a],[0,0,12,0,99,82,50,212,0,0,133,0]);
  const enlarged={file:"b",parts:[[1,48],...record.parts.slice(1)]};
  const b=runoffBytes(source,row,enlarged);
  assert.deepEqual(b.slice(47*2),a);
  assert.throws(()=>runoffBytes(source,row,{...record,file:"c"}),/Unknown runoff/);
  assert.throws(()=>runoffBytes(source.slice(1),row,record),/count/);
  assert.throws(()=>runoffBytes(source,row,{...record,parts:record.parts.slice(0,-1)}),/Missing/);
  assert.throws(()=>runoffBytes(source,row,{...record,parts:[[2,3]]}),/count/);
});

test("Registration rejects reordered layouts at the same approved stage",()=>{
  const terrain=Array.from({length:145},(_,i)=>({id:String(i),file:"a"+i,parts:[[2,i<144?6400:4921,9]]}));
  const meta={id:"bceeb93f22d4a11d",frame:"frame",mesh:"mesh",terrain};
  const doc={...meta,schema:1,parent:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    packet:{file:"55767b4c3d5c7fcf4f04e9c79c03d755717283cb4a7e36579fa3495c58a3493c.bin",
      bytes:884659,size:1853042,compressed:true},
    cells:terrain.map((r,i)=>[r.id,[r.file],[[2,r.parts[0][1],12800*i]]])};
  assert.equal(checkRunoff(meta,doc).size,145);
  const replacement="da661491f5ec674c0806288bf3460b23d47c0177e10773f2b030fa10cc6e1c88.bin";
  const cell=structuredClone(doc);
  const source=cell.terrain[0];
  source.id=cell.cells[0][0]="25_-66";
  assert.ok(!checkRunoff(cell,cell).get(source.id).versions.includes(replacement));
  source.file=cell.cells[0][1][0]="72d3ede49d1c276cdcc94c31305c0d9ae96884b924bfdedd5e28484223e229b6.bin";
  const allowed=checkRunoff(cell,cell).get(source.id).versions;
  assert.ok(allowed.includes(replacement)&&allowed.length===3);
  assert.equal(cell.cells[0][1].length,1);
  source.id=cell.cells[0][0]="25_-67";
  assert.ok(!checkRunoff(cell,cell).get(source.id).versions.includes(replacement));
  assert.throws(()=>checkRunoff(meta,{...doc,frame:"changed"}),/Unregistered/);
  assert.throws(()=>checkRunoff(meta,{...doc,cells:doc.cells.slice().reverse()}),/source/);
  doc.cells[144][2][0][2]-=2;
  assert.throws(()=>checkRunoff(meta,doc),/order/);
});

test("Normalized auxiliary buffers restore the current VAO and release on tile disposal",()=>{
  const states={vao:"previous",array:"old"};
  let frees=0,releases=0,disposed=0;
  const geo={vao:"target",dispose(){disposed++;}};
  const driver={
    ARRAY_BUFFER:"buffer",ARRAY_BUFFER_BINDING:"array",VERTEX_ARRAY_BINDING:"vao",
    UNSIGNED_BYTE:"u8",STATIC_DRAW:"static",NO_ERROR:0,
    getParameter:p=>states[p],bindVertexArray:v=>states.vao=v,
    createBuffer:()=>"new",bindBuffer:(k,x)=>states.array=x,
    bufferData:(k,d,usage)=>{assert.equal(usage,"static");assert.equal(d[0],100);},
    vertexAttribPointer(...args){
      assert.equal(states.vao,"target");assert.equal(states.array,"new");
      assert.deepEqual(args,[5,2,"u8",true,2,0]);
    },
    enableVertexAttribArray:k=>assert.equal(k,5),disableVertexAttribArray:k=>assert.equal(k,5),
    isContextLost:()=>false,getError:()=>0,deleteBuffer:()=>frees++
  };
  const data=new Uint8Array([100,199]);
  const reset=()=>releases++;
  assert.throws(()=>attachRunoff({...driver,getError:()=>1281},geo,data,reset),/upload failed/);
  assert.deepEqual([frees,releases,disposed],[1,0,0]);
  assert.deepEqual(states,{vao:"previous",array:"old"});
  attachRunoff(driver,geo,data,reset);
  assert.deepEqual(states,{vao:"previous",array:"old"});
  geo.dispose();geo.dispose();
  assert.deepEqual([frees,releases,disposed],[2,1,1]);
});

test("Full local replay verifies both bytes at each duplicate corner and all wall revisions",
  {skip:!process.env.TOUGE_RUNOFF_REPLAY},async()=>{
    const {readFileSync}=await import("node:fs");
    const {join}=await import("node:path");
    const {createHash}=await import("node:crypto");
    const {inflateSync}=await import("node:zlib");
    const {runoffDigest}=await import("./sky-runoff.mjs");
    const base="site/generated/projects/skyline/growth";
    const folder=process.env.TOUGE_RUNOFF_REPLAY;
    const get=(dir,file,sha)=>{
      const bytes=readFileSync(join(dir,file));
      if(sha)assert.equal(createHash("sha256").update(bytes).digest("hex"),sha);
      return bytes;
    };
    const binary=(dir,file)=>inflateSync(get(dir,file,file.slice(0,64)));
    const meta=JSON.parse(get(base,"index.json"));
    const doc=JSON.parse(get(folder,"lab-runoff.json",runoffDigest));
    const rows=checkRunoff(meta,doc);
    const field=binary(folder,doc.packet.file);
    const records=[...meta.terrain];
    for(const trial of ["toe","plinth","stone","rubble"]){
      records.push(...JSON.parse(get(base,"lab-"+trial+".json")).cells.map(r=>r.cell));
    }
    function pavement(record){
      const bytes=binary(base,record.file),road=[];
      let start=0;
      for(const [slot,n,count] of record.parts){
        const end=start+n*28+count*4;
        if([2,6,7,8,9,10,11,26,35].includes(slot))road.push([slot,bytes.subarray(start,end)]);
        start=end;
      }
      assert.equal(start,bytes.length);
      return road;
    }
    const original=records.find(r=>r.id==="25_-66");
    for(const [trial,hash] of [
      ["bench","5dc888deb69b5030572867d02d7518709134ea8ca220641c62e6ca63ba94004a"],
      ["terrace","e3b0230969d3a7ede35487e00a0966efb78bf1f19b07eb8f71b890d2dd76f575"]
    ]){
      const {cells}=JSON.parse(get(base,"lab-"+trial+".json",hash));
      assert.equal(cells.length,1);
      assert.equal(cells[0].original+".bin",original.file);
      assert.equal(cells[0].cell.id,original.id);
      assert.deepEqual(pavement(cells[0].cell),pavement(original));
      records.push(cells[0].cell);
    }
    const seen=new Map();
    let samples=0,tiles=0;
    for(const record of records){
      const row=rows.get(record.id);
      if(!row)continue;
      const data=runoffBytes(field,row,record);
      const raw=binary(base,record.file);
      let at=0,offset=0;
      for(const [slot,n,count] of record.parts){
        if([2,6,11].includes(slot)){
          for(let i=0;i<n;i++){
            const key=raw.toString("hex",at+28*i,at+28*i+12);
            const value=data[offset+2*i]*256+data[offset+2*i+1];
            if(seen.has(key))assert.equal(seen.get(key),value);
            else seen.set(key,value);
          }
          samples+=n;
        }
        at+=28*n+4*count;
        offset+=2*n;
      }
      assert.equal(at,raw.length);
      assert.equal(offset,data.byteLength);
      tiles++;
    }
    assert.equal(seen.size,576696);
    assert.equal(tiles,153);
    assert.ok(samples>926521);
  });
