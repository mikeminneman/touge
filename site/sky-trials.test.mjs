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
