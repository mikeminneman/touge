import test from "node:test";
import assert from "node:assert/strict";
import {makeBins} from "./growth-plants.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {seasonBand,seasonVertex} from "./sky-season.mjs";
import {seasonDigest,seasonHabitatRows,checkSeasonHabitat} from "./sky-season-habitat.mjs";
import {windPins} from "./sky-wind-pins.mjs";

const view={eye:[0,0,0],forward:[1,0,0],right:[0,1,0],up:[0,0,1],tx:1,ty:.6};
function tree(x,range){
  return [x,0,0,.25,0,0,0,1,1,1,1,2,4,20,2,range];
}

test("both autumn choices are opt-in, mutually exclusive and round trip",()=>{
  for(const [query,basic,zoned] of [
      ["",false,false],["autumn=1",true,false],
      ["autumnZones=1",false,true],["autumn=1&autumnZones=1",false,true]]){
    const state=viewState(query,true);
    assert.deepEqual([state.autumn,state.autumnZones],[basic,zoned]);
    const replay=viewState(viewURL(state),true);
    assert.deepEqual([replay.autumn,replay.autumnZones],[basic,zoned]);
    const disabled=viewState(query,false);
    assert.equal(disabled.autumn||disabled.autumnZones,false);
  }
});

test("the untagged tree recipe remains independent of the optional community",()=>{
  assert.match(seasonVertex,/max\(0\.,type\.z-2\.\)\*16\./);
  for(let j=0;j<100;j++){
    const root=[105+21*j,-630-31*j,80,j/100];
    for(const i of [0,4,10,15,16,24,25,27,28])
      for(let zone=1;zone<=5;zone++)assert.deepEqual(seasonBand(root,i,6,zone),seasonBand(root,i,6));
    for(const m of [11,13,18,23]){
      const calc=z=>seasonBand(root,m,6,z);
      assert.deepEqual(calc(0),seasonBand(root,m,6));
      assert.deepEqual(calc(1),[0,0,0,0]);
      assert.ok(calc(2)[3]<=.3921);
      assert.ok(calc(3)[3]<=seasonBand(root,m,10,3)[3]);
      assert.ok(calc(3)[3]>=seasonBand(root,m,3,3)[3]);
      for(const z of [2,4,5])assert.ok(calc(z)[3]<=calc(0)[3]);
    }
  }
});

test("season tags use original row numbers in compact bins, preserving crown, wind, shadow and fade",()=>{
  const [file,frozen]=windPins.entries().next().value;
  const pin=[...frozen][0];
  const data=Float32Array.from([...tree(5,43),...tree(8,13)]);
  const original=data.slice();
  const tile={record:{file},data,sourceRows:Uint32Array.of(pin,0)};
  const codes=new Uint8Array(pin+1);
  codes[pin]=5;codes[0]=1;
  const rows=new Map([[file,codes]]);
  const hits=[];
  const bins=makeBins([],null,true,(index,f,row)=>{hits.push([index,f,row]);return 2;},true);
  const draw=(key,shadow,options)=>{
    assert.equal(bins.gather(view,[tile],shadow,true,key,options),2);
    const [bin]=bins.bins.filter(b=>b.count);
    assert.equal(bin.count,2);
    assert.equal(bin,bins.bins[shadow?64:83]);
    return bin.data.slice(0,32);
  };
  const base=draw("colour",false);
  assert.deepEqual(hits,[[63,file,pin],[63,file,0]]);
  assert.equal(base[11],-2);
  assert.equal(base[27],2);
  const tagged=draw("colour",false,rows);
  const expected=base.slice();
  expected[14]=2+5/16;expected[30]=2+1/16;
  assert.deepEqual(tagged,expected);
  assert.deepEqual(draw("colour",false),base);
  const beforeHits=hits.length;
  assert.deepEqual(draw("depth",true,rows),base);
  assert.equal(hits.length,beforeHits);
  assert.deepEqual(data,original);
  assert.equal(data[15],43);
  assert.equal(data[31],13);
});

test("an ordinary site without a registered habitat packet cannot enable the study",async()=>{
  await assert.rejects(checkSeasonHabitat({id:"bceeb93f22d4a11d"},{}),/Unregistered/);
  await assert.rejects(checkSeasonHabitat({id:"other"},{schema:1}),/Unregistered/);
});

if(process.env.TOUGE_SEASON_REPLAY==="1")test("private keyed canopy replay matches all 541 original files and rejects edits",async t=>{
  const {readFileSync}=await import("node:fs");
  const {inflateSync}=await import("node:zlib");
  const {createHash}=await import("node:crypto");
  const {verify,roots}=await import("./growth-model.mjs");
  const base=new URL("./generated/projects/skyline/growth/",import.meta.url);
  const study=new URL("../.work/skyline/lab/season/",import.meta.url);
  const meta=verify(JSON.parse(readFileSync(new URL("index.json",base))));
  const bytes=readFileSync(new URL("lab-autumn.json",study));
  assert.equal(createHash("sha256").update(bytes).digest("hex"),seasonDigest);
  const doc=JSON.parse(bytes);
  const packet=readFileSync(new URL(doc.packet.file,study));
  assert.equal(createHash("sha256").update(packet).digest("hex")+".bin",doc.packet.file);
  const raw=inflateSync(packet);
  const rows=await seasonHabitatRows(meta,doc,raw);
  assert.equal(rows.size,541);
  const changed=structuredClone(meta);
  const [a,b]=changed.proposal.cells.filter(r=>r.trees);
  [a.file,b.file]=[b.file,a.file];
  await assert.rejects(seasonHabitatRows(changed,doc,raw));
  await assert.rejects(seasonHabitatRows(meta,{...doc,mesh:"bad"},raw));
  await assert.rejects(seasonHabitatRows(meta,doc,raw.subarray(1)),/Incomplete/);
  const edited=Uint8Array.from(raw);
  edited[0]^=1;
  await assert.rejects(seasonHabitatRows(meta,doc,edited));
  const counts=[0,0,0,0,0,0],classes=[0,0,0],strong=counts.slice();
  let crimson=0;
  for(const group of [meta.parent,meta.proposal])for(const record of group.cells){
    if(!record.trees)continue;
    const codes=rows.get(record.file);
    assert.equal(codes.length,record.n);
    const buf=inflateSync(readFileSync(new URL(record.file,base)));
    const data=roots(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength),
      record,group===meta.parent?0:1,true,group.ranges,true);
    for(let i=0;i<record.n;i++){
      const zone=codes[i],j=i*16;
      assert.equal(data[j+14],2);
      assert.ok(zone>=1&&zone<=5);
      const [,g,,w]=seasonBand(data.subarray(j,j+4),data[j+13],data[j+12],zone);
      counts[zone]++;
      classes[w<.22?0:w<.62?1:2]++;
      if(w>=.62){strong[zone]++;if(g<.60)crimson++;}
    }
  }
  assert.deepEqual(counts,[0,4029,3826,1808,15101,27997]);
  assert.equal(strong[1]+strong[2],0);
  assert.ok(strong[3]/counts[3]>strong[5]/counts[5]);
  assert.ok(classes[2]>13000&&classes[2]<22000&&crimson>450&&crimson<1200);
  t.diagnostic(JSON.stringify({counts,classes,strong,crimson}));
});

if(process.env.TOUGE_SEASON_REPLAY==="1")test("all 192 long-fade trees keep their tags when their source stream unloads",async()=>{
  const {readFileSync}=await import("node:fs");
  const {inflateSync}=await import("node:zlib");
  const {root,roots,verify}=await import("./growth-model.mjs");
  const {loadSeasonHabitat}=await import("./sky-season-habitat.mjs");
  const {returnStudy}=await import("./sky-return.mjs");
  const {canopyTrimIndex}=await import("./sky-canopy-trim.mjs");
  const base=new URL(root,import.meta.url);
  const read=name=>readFileSync(new URL(name,base));
  const meta=verify(JSON.parse(read("index.json")));
  const distant=JSON.parse(read("lab-return.json"));
  const ranges=[...meta.proposal.ranges,...meta.habitat.ranges,[880,1020]],fade=ranges.length;
  const trial=returnStudy(meta,fade);
  ranges.push(trial.fade);
  const folder=new URL("../.work/skyline/lab/season/",import.meta.url);
  const manifest=JSON.parse(readFileSync(new URL("lab-autumn.json",folder)));
  const original=globalThis.fetch;
  let seasons;
  try{
    globalThis.fetch=async url=>{
      const name=url.substring(root.length);
      const source=name==="lab-autumn.json"||name===manifest.packet.file?
        readFileSync(new URL(name,folder)):read(name);
      return new Response(source);
    };
    seasons=await loadSeasonHabitat(meta);
    await trial.load();
  }finally{
    globalThis.fetch=original;
  }
  const active=distant.cells.map(({file})=>{
    const record=meta.proposal.cells.find(c=>c.file===file);
    const bytes=inflateSync(read(file));
    const data=roots(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),
      record,1,true,meta.proposal.ranges,true);
    return {data,record};
  });
  const eye=[241,-2929,0];
  const bins=makeBins(ranges,null,true,canopyTrimIndex,true);
  function collect(tiles,enabled){
    const result=new Map();
    for(const tile of tiles)for(let i=0;i<tile.data.length;i+=16){
      if(tile.data[i+15]!==fade)continue;
      const pose={...view,eye:[tile.data[i]-14,tile.data[i+1],tile.data[i+2]]};
      const row=tile.sourceRows?.[i/16]??i/16;
      const key=tile.record.file+"#"+row;
      const point={record:tile.record,data:tile.data.slice(i,i+16),sourceRows:[row]};
      assert.equal(bins.gather(pose,[point],false,true,undefined,enabled?seasons:null),1);
      const idx=bins.bins.findIndex(b=>b.count===1);
      const output=bins.bins[idx].data.slice(0,16);
      const zone=seasons.get(tile.record.file)[row];
      assert.equal(output[14],enabled?2+zone/16:2);
      assert.equal(output[15],fade);
      output[14]=2;
      assert.ok(!result.has(key));
      result.set(key,[idx,...output]);
    }
    assert.equal(result.size,192);
    return result;
  }
  const full=trial.tiles(eye,active),sparse=trial.tiles(eye,[]);
  const baseline=collect(full,false);
  assert.deepEqual(collect(full,true),baseline);
  assert.deepEqual(collect(sparse,true),baseline);
});
