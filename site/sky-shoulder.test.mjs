import test from "node:test";
import assert from "node:assert/strict";
import {shoulderMap,shoulderOverlay} from "./sky-shoulder.mjs";

// Independent bitwise fixture, including Node builds without zlib.crc32.
function crc(bytes){
  let value=0xffffffff;
  for(const byte of bytes){
    value^=byte;
    for(let j=0;j<8;j++)value=(value>>>1)^((value&1)?0xedb88320:0);
  }
  return (value^0xffffffff)>>>0;
}
function fixture(){
  const record={id:"3_-8",file:"original.bin",parts:[[11,1,3],[12,3,3],[1,1,3]]};
  const control={id:"bceeb93f22d4a11d",mesh:"v9",frame:"enu",origin:[123,230,50],
    cell:128,vertices:28,terrain:[record]};
  const raw=new Uint8Array(5*28),view=new DataView(raw.buffer);
  for(let i=0;i<5;i++){
    raw[i*28+15]=[11,12,12,12,1][i];
    view.setFloat32(i*28,i===2?1.000001:1,true);
    view.setFloat32(i*28+4,-2,true);
    view.setFloat32(i*28+8,4,true);
  }
  const row=new Uint8Array(16),newShares=[89,89,255,89];
  row.set(raw.subarray(0,12));row.set(newShares,12);
  const changed=raw.slice();
  for(const i of [1,3])changed.set(newShares,28*i+24);
  const cell={id:record.id,source:record.file,count:2,
    original:crc(raw.subarray(28,112)),updated:crc(changed.subarray(28,112))};
  const doc={version:1,control:control.id,mesh:control.mesh,frame:control.frame,
    parent:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    origin:[...control.origin],cell:128,slot:12,vertexStride:28,stride:16,
    count:1,rows:2,packet:{size:16,compressed:true},crc32:crc(row),cells:[cell]};
  return {record,control,raw,changed,row,doc,cell};
}

test("Original, alternative and original keep distinct storage at every toggle",()=>{
  const {record,control,raw,changed,row,doc}=fixture();
  const apply=shoulderMap(doc,row.buffer,control),base=raw.slice();
  assert.deepEqual([...apply.ids],[record.id]);
  row.fill(0);
  for(let i=0;i<3;i++){
    const next=apply.copy(raw,record);
    assert.deepEqual(next,changed);
    next.fill(0);
    assert.deepEqual(raw,base);
  }
  const privateCopy=raw.slice();
  assert.equal(apply(privateCopy,record),2);
  assert.deepEqual(privateCopy,changed);
  assert.throws(()=>apply(privateCopy,record),/input/);
  assert.equal(apply.copy(raw,{...record,file:"wall.bin"}),null);
  assert.equal(apply.copy(raw,{...record,id:"4_-8"}),null);
  assert.deepEqual(raw,base);
});

test("Reject wrong frame, original, duplicate cell and truncated streams",()=>{
  const {doc,row,control,record}=fixture();
  const read=options=>shoulderMap({...doc,...options},row.buffer,control);
  for(const options of [{frame:"different"},{origin:[1,2,3]},{mesh:"x"},{slot:11},
    {control:"other"},{packet:{size:32,compressed:true}},{cells:[...doc.cells,...doc.cells]},
    {cells:[]},{rows:3},{crc32:0}]){
    assert.throws(()=>read(options),/shoulder/);
  }
  record.file="other.bin";
  assert.throws(()=>read({}),/cell/);
  record.file=doc.cells[0].source;
  for(const id of ["0_-10","-1_-10","25_-66"]){
    record.id=doc.cells[0].id=id;
    assert.throws(()=>read({}),/cell/);
  }
});

test("Repeated packet positions and invalid coordinates are rejected",()=>{
  const {doc,row,control}=fixture();
  const two=new Uint8Array(32);
  two.set(row);two.set(row,16);
  assert.throws(()=>shoulderMap({...doc,count:2,packet:{size:32,compressed:true},
    crc32:crc(two)},two.buffer,control),/Repeated/);
  new DataView(row.buffer).setFloat32(4,NaN,true);
  assert.throws(()=>shoulderMap({...doc,crc32:crc(row)},row.buffer,control),/row/);
});

test("A failed receipt leaves even the caller's private copy unchanged",()=>{
  const {doc,row,control,raw,record,cell}=fixture();
  const base=raw.slice();
  cell.updated++;
  const apply=shoulderMap(doc,row.buffer,control);
  assert.throws(()=>apply(raw,record),/replay/);
  assert.deepEqual(raw,base);
  assert.throws(()=>apply(raw,{...record,parts:record.parts.slice(1)}),/offset/);
  raw[28+24]=1;
  assert.throws(()=>apply.copy(raw,record),/input/);
});

test("Replay all registered cells with stable shared corners and unchanged other slots",
  {skip:!process.env.TOUGE_SHOULDER_REPLAY},async()=>{
    const {readFileSync}=await import("node:fs");
    const {createHash}=await import("node:crypto");
    const {join}=await import("node:path");
    const {inflateSync}=await import("node:zlib");
    const {unpack}=await import("./growth-assets.mjs");
    const folder=process.env.TOUGE_SHOULDER_REPLAY;
    const base="site/generated/projects/skyline/growth";
    function read(dir,file,pin){
      const b=readFileSync(join(dir,file));
      assert.equal(createHash("sha256").update(b).digest("hex"),pin);
      return b;
    }
    function binary(dir,rec){
      const raw=read(dir,rec.file,rec.file.slice(0,64));
      return new Uint8Array(rec.compressed?inflateSync(raw):raw).buffer;
    }
    const doc=JSON.parse(read(folder,"index.json","6de2e16175a618a2b813a2eb8948c87e123a1fbad41af3ee650c1380a8f53c58"));
    const control=JSON.parse(read(".work/skyline/growth-view/v9","index.json",doc.parent));
    const apply=shoulderMap(doc,binary(folder,doc.packet),control);
    const owners=new Map();
    let count=0;
    for(const record of control.terrain){
      if(!record.parts.some(([s])=>s===12))continue;
      const {vertices}=unpack(binary(base,record),record);
      const original=Buffer.from(vertices);
      const next=apply.copy(vertices,record);
      assert.equal(!!next,apply.ids.has(record.id));
      assert.equal(Buffer.compare(original,vertices),0);
      const bytes=next||vertices;
      for(let i=0;i<vertices.length;i+=28){
        if(vertices[i+15]===12){
          const key=original.toString("hex",i,i+12);
          const colour=new DataView(bytes.buffer,bytes.byteOffset+i+24,4).getUint32(0,true);
          if(owners.has(key))assert.equal(owners.get(key),colour);
          owners.set(key,colour);
          if(colour)count++;
        }
        if(next){
          const n=vertices[i+15]===12?24:28;
          for(let j=i;j<i+n;j++)if(bytes[j]!==vertices[j])assert.fail("Modified other byte");
        }
      }
    }
    assert.equal(owners.size,150718);
    assert.equal([...owners.values()].filter(Boolean).length,doc.count);
    assert.equal(count,doc.rows);
  });

test("streamed shoulders use only attribute 3 and restore the original VBO after each draw",async()=>{
  const {doc,row,control,record,raw}=fixture();
  doc.packet.bytes=123;
  let bound,deleted,uploaded,release=0;
  const calls=[];
  const gl={
    createBuffer:()=>({id:"overlay"}),bindBuffer:(_,b)=>{bound=b;},
    bufferData:(_,v)=>{uploaded=v.slice();},deleteBuffer:b=>{deleted=b;},
    vertexAttribPointer:(...args)=>calls.push([bound.id,...args]),UNSIGNED_BYTE:5121
  };
  const overlay=shoulderOverlay(gl,control,async()=>({index:doc,body:row.buffer}));
  const geo={record,vertexBuffer:{id:"original"},shoulder:raw.slice(28,112),dispose:()=>release++};
  assert.equal(overlay.begin(geo),false);
  assert.equal(await overlay.load(),123);
  assert.equal(await overlay.load(),0);
  const before=overlay.resident;
  assert.equal(overlay.begin({...geo,record:{...record,file:"other.bin"}}),false);
  assert.throws(()=>overlay.begin({...geo,shoulder:new Uint8Array(84)}),/input/);
  for(let i=0;i<2;i++){
    assert.ok(overlay.begin(geo));
    assert.deepEqual([...uploaded],[0,0,0,0,89,89,255,89,0,0,0,0,89,89,255,89]);
    assert.equal(overlay.resident,before+16);
    overlay.end(geo);
    assert.deepEqual(calls.splice(0),[["overlay",3,4,5121,true,4,0],["original",3,4,5121,true,28,24]]);
  }
  assert.deepEqual(geo.shoulder,raw.slice(28,112));
  geo.dispose();
  assert.equal(deleted.id,"overlay");
  assert.equal(overlay.resident,before);
  assert.equal(release,1);
});
