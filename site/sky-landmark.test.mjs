import test from "node:test";
import assert from "node:assert/strict";
import {checkLandmark} from "./sky-landmark.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
const meta={id:"bceeb93f22d4a11d",frame:"frame",mesh:"mesh",textures:{
  22:{file:"n1"},23:{file:"n2"},24:{file:"s"}
}};
const manifest={
  version:1,id:meta.id,frame:meta.frame,mesh:meta.mesh,
  control:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
  slots:[22,23,24],original:["n1","n2","s"],
  packet:{file:"2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7.dds",bytes:699192,size:699192,compressed:false}
};
test("landmark atlas requires three specific original bindings in order",()=>{
  checkLandmark(meta,manifest);
  for(const delta of [{id:"other"},{mesh:"x"},{frame:"x"},{original:["s","n2","n1"]},{original:[]},
    {slots:[21,23,24]},{slots:[22,23,24,25]},{packet:{...manifest.packet,compressed:true}},
    {packet:{...manifest.packet,bytes:0}},{packet:{...manifest.packet,file:"new.dds"}}])
    assert.throws(()=>checkLandmark(meta,{...manifest,...delta}));
});
test("alternate facade, water and season require a candidate and preserve dependencies",()=>{
  const q="landmark=1&autumnVista=1&wetGrain=1&lake=1";
  const state=viewState(q,true);
  assert.ok(state.landmark&&state.wetGrain&&!state.autumnVista&&!state.lake);
  for(const enabled of [true,false]){
    const test=viewState(q+"&water=1&autumnZones=1",enabled);
    for(const k of ["landmark","wetGrain","autumnVista","lake"]){
      assert.equal(test[k],enabled);
      assert.equal(viewState(viewURL(test),enabled)[k],enabled);
    }
  }
});
