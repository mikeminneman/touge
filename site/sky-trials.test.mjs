import test from "node:test";
import assert from "node:assert/strict";
import {hakoneHolds,checkWall} from "./sky-trials.mjs";

test("only registered A plants can take the new geometry",()=>{
  assert.equal(hakoneHolds.get("d0fe5d47b449035b7879bfb076cb20cceebb35b790d01265fe51892af8c9bf5c.bin"),null);
  for(const n of [0,1,335,721,10785])assert.ok(hakoneHolds.get("unrelated").has(n));
});

test("the two wall halves must travel together without moving the road",()=>{
  const terrain=["-1_-10","0_-10"].map((id,i)=>({id,file:i+".bin",size:12,box:[2,3,4,5,6,7],
    parts:[[2,3,3,2,3,4],[30,4,6,2,3,4]]}));
  const meta={id:"bceeb93f22d4a11d",mesh:"match",frame:"ENU",origin:[0,0,0],terrain};
  const cells=terrain.map((cell,i)=>({key:cell.id,original:String(i),slots:[30,32,33],
    cell:structuredClone(cell),group:"plinth_hypothesis"}));
  const doc={version:1,control:meta.id,mesh:"match",frame:"ENU",origin:[0,0,0],vertexStride:28,cell:128,cells};
  checkWall(meta,doc);
  for(const change of [{vertexStride:36},{mesh:"other"},{cells:cells.slice(1)},{cells:[cells[0],cells[0]]}])
    assert.throws(()=>checkWall(meta,{...doc,...change}));
  cells[0].cell.parts[1][4]=1;
  checkWall(meta,doc);
  cells[0].cell.parts[0][4]=1;
  assert.throws(()=>checkWall(meta,doc));
});

import {checkCrest} from "./sky-trials.mjs";
import {viewState,viewURL} from "./growth-model.mjs";

test("ridge fade registration keeps the other planting ranges intact",()=>{
  const meta={id:"bceeb93f22d4a11d",frame:"a"};
  const cell={n:27,size:972,reach:1020,trees:true,xy:[-3,-15]};
  const doc={frame:"a",parent:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    fade:[880,1020],cells:[cell,{...cell,xy:[-4,-15]}]};
  checkCrest(meta,doc,63);
  for(const offset of [-1,64,1.5])assert.throws(()=>checkCrest(meta,doc,offset));
  for(const change of [{frame:"b"},{cells:[cell,cell]},{cells:[cell]},{fade:[500,700]}])
    assert.throws(()=>checkCrest(meta,{...doc,...change},3));
});
test("new trial toggles survive a link and cannot enable an absent study",()=>{
  const query="?crest=1&understory=1&blades=1&fineTufts=1&plinth=1&hakone=1";
  const state=viewState(query,true);
  const restored=viewState(viewURL(state),true);
  for(const key of ["tufts","fineTufts","understory","crest","plinth","hakone","sectors"]){
    assert.equal(restored[key],true,key);
    assert.equal(viewState(query,false)[key],false,key);
  }
  assert.equal(restored.blades,false);
});

import {checkStone} from "./sky-trials.mjs";
import {query} from "./sky-compare-model.mjs";

test("bank split accepts only the registered changes and keeps unrelated draws fixed",()=>{
  const terrain=[1,2,3,5,6,11,12,13].map(n=>[n,100,300,0,0,0,1,1,1]);
  const key="25_-66",origin=[1,2,3],box=[0,0,0,1,1,1],meta={
    id:"bceeb93f22d4a11d",mesh:"registered",frame:"x",origin,
    terrain:[{id:key,file:"cell.bin",box,parts:[...terrain,[31,1568,2352],[34,768,1152]]}]
  };
  const parts=structuredClone(terrain);
  parts[0][1]+=2655;parts[0][2]+=10239;parts[6][1]+=965;parts[6][2]+=3489;
  const item={key,cell:{id:key,box,parts:[...parts,[30,19866,19866]]},original:"cell",
    slots:[1,12,30,31,34],group:"rubble_hypothesis"};
  const doc={control:meta.id,version:1,cell:128,vertexStride:28,frame:"x",mesh:meta.mesh,origin,cells:[item]};
  checkStone(meta,doc,true);
  assert.throws(()=>checkStone(meta,doc));
  for(const part of item.cell.parts){
    part[2]+=3;
    assert.throws(()=>checkStone(meta,doc,true));
    part[2]-=3;
  }
  assert.throws(()=>query("stone=1&rubble=1"));
  const view=viewState("?stone=1&rubble=1&roll=1&trim=1&taper=1&litterFine=1&reliefFine=1&damped=1",true);
  assert.ok(view.rubble&&!view.stone&&view.roll&&!view.taper&&view.damped);
  const copy=viewState(viewURL(view),true);
  for(const key of ["canopy","canopyFine","trim","roll","fineTufts","tufts","rubble","litter","litterFine","relief","reliefFine"])
    assert.ok(copy[key]&&!viewState(viewURL(view),false)[key],key);
  assert.ok(copy.damped);
});

import {setBenchHeight} from "./sky-trials.mjs";
test("the shelf can only lower its own mat pivots and never writes to the parent",()=>{
  const data=new Float32Array(10505*16);
  const rows=[7290,7335,...Array.from({length:23},(_,j)=>9391+j),9473,9474,9475,9476,9477].map(row=>{
    const seed=row*77,model=row%2?26:28;
    data.set([3319,-8411,-4,seed/4294967296],row*16);data[row*16+13]=model;
    return {row,seed,model,x:3319,y:-8411,old:-4,z:-4.25};
  });
  const before=data.slice(),patched=setBenchHeight(data,rows);
  assert.deepEqual(data,before);
  assert.equal(patched.filter((v,i)=>v!==data[i]).length,30);
  for(const {row} of rows)assert.equal(patched[16*row+2],-4.25);
  for(const change of [{row:0},{seed:9},{z:-3},{z:-5},{x:3},{old:5},{model:24}])
    assert.throws(()=>setBenchHeight(data,[{...rows[0],...change},...rows.slice(1)]));
  assert.throws(()=>setBenchHeight(patched,rows));
  assert.throws(()=>setBenchHeight(data,rows.slice(1)));
});

test("optional surface and sky controls keep dependencies after sharing a link",()=>{
  const next=viewState("?ledge=1&rubble=1&stone=1&horizon4=1&horizon3=1&mikuniChip=1&cloudDome=1&reliefEdge=1",true);
  const url=viewURL(next),copy=viewState(url,true),disabled=viewState(url,false);
  for(const key of ["ledge","horizon4","mikuni","mikuniChip","cloudLight","cloudDome","clouds","reliefEdge","relief","reliefFine","reliefJoin"]){
    assert.equal(copy[key],true,key);assert.equal(disabled[key],false,key);
  }
  for(const key of ["stone","rubble","horizon3"])assert.equal(copy[key],false,key);
  for(const s of ["ledge=1&rubble=1","ledge=1&stone=1","horizon2=1&horizon4=1"])
    assert.throws(()=>query(s));
});

import {makeBins} from "./growth-plants.mjs";
import {plantFragment,plantVertex} from "./growth-shaders.mjs";

test("the terrace adds only nine western rows and keeps the eastern limits",()=>{
  const data=new Float32Array(10505*16);
  const rows=[7290,7335,9314,9315,9316,9317,9318,9319,9320,9322,...Array.from({length:23},(_,i)=>i+9391),9440,9473,9474,9475,9476,9477].map(row=>{
    const seed=row*13;
    data.set([3319,-8411,-4,seed/4294967296],row*16);data[row*16+13]=26;
    return {row,seed,model:26,x:3319,y:-8411,old:-4,z:row===9314?-4.6875:-4.25};
  });
  const before=data.slice(),trial=setBenchHeight(data,rows,true);
  assert.equal(trial.filter((v,i)=>v!==before[i]).length,39);
  assert.deepEqual(data,before);
  assert.throws(()=>setBenchHeight(data,rows));
  for(const [j,change] of [[0,{z:-4.6875}],[2,{z:-4.75}],[2,{row:9321}],[3,{model:25}]]){
    const copy=rows.slice();copy[j]={...copy[j],...change};
    assert.throws(()=>setBenchHeight(data,copy,true));
  }
});

test("the ridge selector honours original rows, shadow holds and fallbacks",()=>{
  const data=new Float32Array(16*3),record={file:"tile"};
  const tile={data,record,sourceRows:Uint32Array.of(19,27,49)};
  for(let i=0;i<3;i++){
    data[i*16]=3;data[i*16+8]=1;data[i*16+13]=24;data[i*16+15]=-1;
  }
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,1,0],up:[0,0,1],tx:1,ty:1};
  const held=new Map([["tile",new Set([19])]]),selected=new Map([["tile",new Set([19,49])]]);
  const group=makeBins([],held,false,null,false,selected);
  for(const cast of [true,false]){
    assert.equal(group.gather(view,[tile],cast),3);
    for(const i of [36,75,99])assert.equal(group.bins[i].count,1);
  }
});

test("only interpolated false bark is removed, leaving branches, tufts and shadows",()=>{
  assert.match(plantVertex,/flat out int hasBark;/);
  assert.match(plantVertex,/hasBark=tile\.y<0\.\?1:0;/);
  assert.match(plantFragment,/flat in int hasBark;/);
  assert.match(plantFragment,/if\(cardEdges&&!fineBlades&&uv\.y<0\.&&hasBark==0\)discard;/);
  assert.ok(plantFragment.indexOf("hasBark==0")<plantFragment.indexOf("if(depthOnly)"));
});

test("the new individual toggles survive shared links and cannot displace controls",()=>{
  const keys=["cover","horizonCache","returnTrees","cardEdges","meadowSoft","meadow","front","runoff","wetAprons","stand","ridgeHedge","terrace"];
  const settings=keys.map(k=>k+"=1").join("&")+"&weather=shower&cycle=1";
  query(settings);
  const chosen=viewState(settings+"&stone=1&rubble=1&ledge=1&horizon4=1",true);
  const link=viewURL(chosen),restored=viewState(link,true),held=viewState(link,false);
  for(const key of keys){assert.ok(restored[key],key);assert.ok(!held[key],key);}
  for(const key of ["stone","rubble","ledge","horizon4"])assert.ok(!restored[key]);
  assert.equal(viewState("front=1&weather=shower",true).front,false);
  for(const wrong of ["front=1","terrace=1&ledge=1","horizon4=1&horizonCache=1","ridgeHedge=1&edge=1","cover=3"])
    assert.throws(()=>query(wrong));
});

import {canopyTrimIndex} from "./sky-canopy-trim.mjs";
import {driveTrimIndex} from "./sky-transition.mjs";

test("the Nagao pine keeps the original shape at every distance without holding its neighbours",()=>{
  const file="0762acabe86e64fd14685ffb0055e768deb817642c5d798a3ace953becdbe373.bin";
  for(const index of [60,61,62]){
    assert.ok(canopyTrimIndex(index,file,14)>=0);
    assert.equal(driveTrimIndex(index,file,14),-1);
    for(const row of [12,13,15,16])assert.equal(driveTrimIndex(index,file,row),canopyTrimIndex(index,file,row));
  }
  assert.equal(driveTrimIndex(60,"unknown",14),-1);
});

test("forest zones follow source rows and invalidate a stationary bin without mutating source or shadow data",()=>{
  const data=Float32Array.of(12,0,0,.35,0,0,0,1,1,1,1,1,2,17,2,-1);
  const original=data.slice(),tile={data,record:{file:"stand"},sourceRows:[3]};
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,1,0],up:[0,0,1],tx:1,ty:1};
  const zones=new Map([["stand",Uint8Array.of(1,2,3,4)]]);
  const group=makeBins();
  for(const [shadow,map,value] of [[false,null,2],[false,zones,2.25],[false,null,2],[true,zones,2]]){
    assert.equal(group.gather(view,[tile],shadow,true,shadow?"depth":"same",map),1);
    const visible=group.bins.find(b=>b.count);
    assert.equal(visible.data[14],value);
    assert.deepEqual(data,original);
  }
});

test("the grass guard owns a single UV quadrant only on the eight indexed plant models",()=>{
  assert.match(plantVertex,/sward&&!fineBlades&&model>=0&&model<8\?ivec2\(floor\(2\.\*tile\)\):ivec2\(-1\)/);
  assert.match(plantFragment,/atlasTile\.x>=0&&any\(notEqual\(floor\(2\.\*uv\),vec2\(atlasTile\)\)\)/);
  assert.ok(plantFragment.indexOf("if(atlasEdges")<plantFragment.indexOf("leaf.a=featherAlpha"));
  assert.ok(plantFragment.indexOf("rgb=seasonColour")>plantFragment.indexOf("if(depthOnly)"));
});

test("new visual studies are distinct from archived and ordinary scene settings",()=>{
  for(const key of ["wire","shoulder","sprays","atlasEdges","autumn","autumnZones"]){
    const option=key+"=1";
    const state=viewState(option,true,true);
    assert.equal(state[key],true,key);
    assert.equal(viewState(option,false,false)[key],false,key);
    assert.ok(viewURL(state).includes(option));
  }
  assert.throws(()=>query("sprays=1&edge=1"));
  assert.throws(()=>query("autumn=1&autumnZones=1"));
});
