// Offline diagnostic. Run from the checkout with the ignored local preview
// available. JSON goes to stdout. No browser, web server or network required.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import {planes,visible} from "../site/art-pass-model.mjs";
import {drive,viewpoint} from "../site/growth-model.mjs";
import {horizonSelection,horizonV3Digest,registerHorizonV3,horizonSections,horizonCells,maskedHorizon}
  from "../site/sky-horizon.mjs";
import {horizonPrewarm,horizonV4Digest,registerHorizonV4} from "../site/sky-horizon-v4.mjs";

const directory=new URL("../site/generated/projects/skyline/growth/",import.meta.url);
function bytes(name,digest){
  assert(/^[a-z0-9-]+[.](json|bin)$/.test(name));
  const raw=readFileSync(new URL(name,directory));
  assert.equal(createHash("sha256").update(raw).digest("hex"),digest);
  return raw;
}
const meta=JSON.parse(bytes("index.json","fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"));
const v3=registerHorizonV3(meta,JSON.parse(bytes("lab-horizon-v3.json",horizonV3Digest)));
const v4=registerHorizonV4(meta,JSON.parse(bytes("lab-horizon-v4.json",horizonV4Digest)));
function packet(record){
  const data=bytes(record.file,record.file.slice(0,64));
  assert.equal(data.length,record.bytes);
  const buffer=record.compressed?inflateSync(data,{maxOutputLength:record.size}):data;
  assert.equal(buffer.length,record.size);
  return buffer.buffer.slice(buffer.byteOffset,buffer.byteOffset+buffer.length);
}
const path=drive(packet(meta.drive));
const empty=new Set();

function checkPackets(){
  const keys=new Map(v4.rows.map((row,id)=>[row.source.file,id]));
  let inherited=0,pairs=0,batches=0;
  for(const [i,band] of v3.windows.entries()){
    for(const [id,mask] of band){
      const current=v4.windows[i].get(keys.get(v3.rows[id].source.file));
      assert(current&&mask.every((word,j)=>(word&~current[j])===0));
      inherited++;
    }
  }
  // Decode the same packed buffers as the browser. Every mask must emit
  // a non-empty list of complete faces on this particular source packet.
  for(const [id,row] of v4.rows.entries()){
    const source=horizonSections(packet(row.source),row);
    const labels=horizonCells(source,row.source.id);
    const visited=new Set();
    for(const band of v4.windows){
      const mask=band.get(id);
      if(!mask)continue;
      pairs++;
      if(visited.has(mask))continue;
      const batch=maskedHorizon(source,labels,mask);
      assert(batch.parts.length&&batch.parts.every(p=>p.count>0&&p.count%3===0));
      visited.add(mask);batches++;
    }
    assert(visited.size>0);
  }
  return {sources:v4.rows.length,inherited,pairs,batches};
}

function cameras(yaw,pitch,fov,lateral){
  return Array.from({length:272},(_,i)=>{
    const settings={m:i*50,yaw,pitch,fov,height:1.4,lateral};
    return {...viewpoint(path,settings,982/552),...settings};
  });
}

function summary(rows,key){
  const sorted=rows.map(x=>x[key]).sort((a,b)=>a-b);
  return {nonzero:sorted.filter(x=>x>0).length,peak:sorted.at(-1),
    p95:sorted[Math.ceil(sorted.length*.95)-1],sum:sorted.reduce((a,b)=>a+b,0)};
}

function requests(reg,idList,owned){
  const missing=idList.filter(id=>!owned.has(id));
  return {n:missing.length,bytes:missing.reduce((s,id)=>s+reg.rows[id].source.bytes,0)};
}

function steady(reg,poses,gate){
  let owned=empty,peak=0;
  const rows=[];
  for(const p of poses){
    const {draw}=horizonSelection(reg,p.eye,p.guide,true);
    const selected=gate?horizonPrewarm(reg,draw,p,owned,empty).draw:draw;
    const keep=new Set(selected);
    for(const id of draw){
      if(keep.has(id))continue;
      assert(!owned.has(id));
      for(const part of reg.rows[id].parts)assert(!visible(part.slice(1),p.clip));
    }
    rows.push(requests(reg,selected,owned));
    owned=keep;
    peak=Math.max(peak,keep.size);
  }
  return {n:summary(rows,"n"),bytes:summary(rows,"bytes"),peakPackets:peak};
}

// Each pan starts cold, settles entirely at the first heading, then rotates
// around world up. AABB hits are conservative. Pixels may still be occluded.
function quick(poses,degrees){
  const angle=degrees*Math.PI/180,c=Math.cos(angle),s=Math.sin(angle);
  const spin=([x,y,z])=>[c*x-s*y,s*x+c*y,z];
  const rows=poses.map(p=>{
    const {draw}=horizonSelection(v4,p.eye,p.guide,true);
    const held=new Set(horizonPrewarm(v4,draw,p,empty,empty).draw);
    const q={...p,forward:spin(p.forward),up:spin(p.up),right:spin(p.right)};
    q.clip=planes(q,p.tx,p.ty);
    const pulls=horizonPrewarm(v4,draw,q,held,empty);
    return {...requests(v4,[...pulls.urgent],held),timed_m:p.m,yaw:p.yaw};
  });
  const n=summary(rows,"n");
  return {n,bytes:summary(rows,"bytes"),worst:n.peak?rows.find(row=>row.n===n.peak):null};
}

const paired=[...cameras(-31,-7,94,-1.45),...cameras(31,-7,94,-1.45)];
const result={parent:horizonV3Digest,trial:horizonV4Digest,settled:{},coldPanCCW:{}};
if(process.argv.includes("--check-packets"))result.checked=checkPackets();
for(const [name,poses] of Object.entries({
  paired,forward81:cameras(0,-4,81,-1.45),reverse81:cameras(180,-4,81,1.45),
  reverse94:cameras(180,-7,94,1.45)
})){
  result.settled[name]={poses:poses.length,v3:steady(v3,poses,false),ungated:steady(v4,poses,false),
    gated:steady(v4,poses,true)};
}
for(const degrees of [-90,-45,-30,-15,0,15,30,45,90,180]){
  result.coldPanCCW[degrees]=quick(paired,degrees);
}
console.log(JSON.stringify(result,null,2));
