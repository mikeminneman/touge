import {joinModes} from "./art-pass-shaders.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import {advance,attachTags,bc1levels,bounds,budget,conversion,driveRows,link,modes,
  partition,planes,readTags,restore,sectionIndex,terrainData,toeData,validateIndex,visible} from "./art-pass-model.mjs";

function sample(){
  const side={samples:1,unknown:0};
  return {version:1,project:"skyline",release:"4.196",frame:"a4d5ebe7fbf8424ccc68",
    id:"7171951259e27c59",registration:"461bc7a0866b921010fe23a4e088e31b407975083d35134f9d19cd7ad485d75b",
    summary:{protected:{events:31,contacts:27},seam:{same_direction:0},mixed:{bytes:240},rock:{bytes:80}},
    tiles:{soil:{bc1:11},forest:{bc1:120},straw:{bc1:164}},
    views:[{guide:41,pitch:-5,yaw:27}],drive:{count:3},sward:{count:21782},
    windows:Array.from({length:141},(_,i)=>({from:i*100,to:i===140?14006.401:(i+1)*100,right:side,left:side}))};
}

test("the combined surface rejects drift in registration, holds and gaps in the guide",()=>{
  const model=validateIndex(sample());
  assert.equal(sectionIndex(model.windows,100),1);
  assert.equal(sectionIndex(model.windows,14006.401),140);
  for(const change of [d=>d.windows[31].from++,d=>d.windows[10].left.unknown=2,
    d=>d.summary.seam.same_direction++,d=>d.sward.count--,d=>d.registration="unknown",d=>d.frame="stale",
    d=>d.summary.protected.events--,d=>d.windows.pop(),d=>d.views[0].guide=NaN]){
    const x=sample();change(x);
    assert.throws(()=>validateIndex(x));
  }
});

test("per-view parameters and the split survive a copy, invalid parameters fall back",()=>{
  const m=sample();
  for(const mode of modes){
    const pose=restore("?mode="+mode+"&plants=0&pace=90&split=0&m=3710.25&yaw=-16&layout=fixed",m);
    assert.equal(pose.mode,mode);
    assert.deepEqual(restore(link(pose),m),pose);
  }
  const q=restore("?m=NaN&view=1.2&pace=47&yaw=925&split=-5&mode=unknown",m);
  assert.deepEqual([q.guide,q.pace,q.yaw,q.split,q.mode],[41,60,180,0,"detail"]);
});

test("forward movement follows travelled distance and preserves guide and timing offsets",()=>{
  const m=sample();
  const data=new Float64Array([0,0,1,4,-5,0, 25,40,1,4,35,40, 14006.401,200,1,4,165,170]);
  const path=driveRows(data.buffer,m);
  assert.equal(advance(path,{guide:0,pace:72},1),12.5);
  assert.equal(conversion(path,12.5),15);
  assert.equal(conversion(path,15,4,0),12.5);
  data[11]=0;
  assert.throws(()=>driveRows(data.buffer,m),/out of order/);
});

test("registered BC1 consumes every mip including a whole block in the smallest levels",()=>{
  const packet=new ArrayBuffer(128+32+8*3);
  const header=new Uint32Array(packet,0,32);
  header[0]=0x20534444;header[21]=0x31545844;header[3]=header[4]=8;header[7]=4;
  assert.deepEqual(bc1levels(packet,8).map(x=>x.bytes.length),[32,8,8,8]);
  assert.throws(()=>bc1levels(packet.slice(0,-1),8),/Truncated/);
  assert.throws(()=>bc1levels(packet,4));
  const longer=new Uint8Array(packet.byteLength+1);longer.set(new Uint8Array(packet));
  assert.throws(()=>bc1levels(longer.buffer,8),/trailing/);
});

test("packed chart carries original coordinates, normals, UVs and all residual faces",()=>{
  const points=new Float32Array(32).map((_,i)=>i*.03125);
  const faces=Uint32Array.of(0,1,2,1,2,3,2,3,0);
  const packed=new ArrayBuffer(16*2+40*4);
  const ids=new Uint32Array(packed,0,2);
  ids.set([0,2]);
  const values=new Float32Array(packed,8,40);
  for(let i=0;i<4;i++){
    values.set(points.subarray(i*8,i*8+6),i*10);
    values.set([.5,.3,...points.subarray(i*8+6,i*8+8)],i*10+6);
  }
  const refs=new Uint32Array(packed,168,6);
  refs.set([0,1,2,2,3,0]);
  const tryIt=()=>partition(packed,{vertices:4,triangles:2},{points,faces});
  assert.deepEqual([...tryIt().rest],[1,2,3]);
  values[6]=NaN;assert.throws(tryIt,/address/);values[6]=.5;
  ids[1]=0;assert.throws(tryIt,/Duplicate/);ids[1]=2;
  refs[0]=1;assert.throws(tryIt,/Moved/);refs[0]=0;
  values[8]+=.001;assert.throws(tryIt,/Moved/);
});

test("only unused alignment bytes receive disjoint nonzero tags",()=>{
  const register={counts:2,slots:[3,2]};
  const read=(i,j)=>readTags(Uint32Array.of(i,j).buffer,register);
  const tags=read(2*256+127,3*256+129);
  assert.deepEqual([...tags.mixed],[0,0,127]);assert.deepEqual([...tags.rock],[129,0]);
  for(const args of [[1,1],[1,128],[1,256],[1,5*256+2],[257,129]])assert.throws(()=>read(...args));
  const buffer=new Uint8Array(60);
  buffer[55]=1;
  assert.throws(()=>attachTags(buffer,tags.mixed));
  buffer[55]=0;
  attachTags(buffer,tags.mixed);
  assert.deepEqual([...buffer.entries()].filter(([,x])=>x),[[55,127]]);
});

test("camera ranges cover each source triangle exactly once and retain the near plane",()=>{
  const points=[0,0,0, 1,0,0, 1,1,1, 0,1,1];
  const idx=[0,1,2,0,2,3];
  const chunks=bounds(points,idx,3,1);
  const box=planes({eye:[.5,-1,.5],right:[1,0,0],forward:[0,1,0],up:[0,0,1]},1,1);
  assert.equal(chunks.filter(c=>visible(c,box)).length,2);
  assert(!visible([0,3,0,-4,0,1,-2,1],box));
  const b=new ArrayBuffer(104);
  new Uint32Array(b,80).set(idx);
  const spec={vertices:4,faces:2,chunks};
  assert.deepEqual([...terrainData(b,spec).indices],idx);
  chunks[1][0]++;
  assert.throws(()=>terrainData(b,spec),/bounds/);
  assert.throws(()=>bounds(points,[0,2,4],3));
});

test("material budgets charge only enabled artwork and shared tags once",()=>{
  const count=(mode,split=0)=>budget({mode,split},sample(),{textures:{512:{bytes:55},1024:{bytes:88}}},{bytes:12,leaf:{bytes:16}});
  assert.equal(count("detail").total,320+120+164+88+12+16);
  assert.equal(count("lean").total,320+11+55+12+16);
  assert.equal(count("nearLean").total,331);
  assert.equal(count("balanced").total,320+11+164+12+55);
  assert.equal(count("roadside").total,320+120+164+12);
  assert.equal(count("route").total,320+120+164+12+10072);
  assert.equal(count("toeTint").total,10072);
  assert.equal(count("transition").total,12);
  assert.equal(count("air").total,0);
  assert.equal(count("detail",100).total,0);
});

test("bank lighting rejects duplicated or downward alternate normals",()=>{
  const model=sample();
  model.terrain=[{key:"mixed",vertices:1000},{key:"grass",vertices:500}];
  const m={version:1,ground:model.id,frame:model.frame,entries:1259,slots:[1000,500],proof:{min_setback:.05,nonzero:735}};
  const data=new Uint32Array(2*m.entries);
  for(let i=0;i<m.entries;i++){data[2*i]=i;data[2*i+1]=0x7f7f0000;}
  const run=()=>toeData(data.buffer,m,model);
  assert.equal(run().mixed[2],127);assert.equal(run().grass[3],127);
  data[1]=0x7f810000;assert.throws(run,/corner/);
  data[1]=0x7f7f0000;data[0]=1;assert.throws(run,/corner/);
  m.proof.min_setback=.01;assert.throws(run,/registration/);
});

test("the vertex chart and transition cover every declared landscape variant only",()=>{
  assert.deepEqual(joinModes.map(i=>modes[i-1]),["lean","detail","transition","air","verge","roadside","balanced","route"]);
});
