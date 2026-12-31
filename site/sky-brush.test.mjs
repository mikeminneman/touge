import test from "node:test";
import assert from "node:assert/strict";
import {brushVertex,brushFragment} from "./sky-brush.mjs";
import {plantVertex,plantFragment,control} from "./growth-shaders.mjs";
import {viewState,viewURL} from "./growth-model.mjs";

test("Only the two authored hedge families use the branch-lighting frame",()=>{
  assert.ok(plantVertex.includes(brushVertex));
  assert.match(plantVertex,/brushRoot\(sward&&!fineBlades,seed,model\)/);
  assert.match(brushVertex,/model!=24 && model!=25/);
  assert.doesNotMatch(brushVertex,/gl_Position|texture\(|xyz\s*=/);
  assert.match(brushFragment,/brushAxis\.z==0\./);
  assert.doesNotMatch(brushFragment,/texture\(|discard|gl_FragDepth|\balpha\b|gl_FragCoord/);
  assert.doesNotMatch(control.plantVertex+control.plantFragment,/brushAxis|lightBrush/);
});
test("Lighting stays after the coverage and caster checks, before rain",()=>{
  const i=plantFragment.indexOf("rgb=lightBrush(");
  for(const gate of ["if(depthOnly)","cover<.01","rgb=transmitted(","if(brushStudy&&brushAxis.z!=0.&&gl_FragCoord.x>=divider)"]){
    assert.ok(plantFragment.indexOf(gate)>=0&&plantFragment.indexOf(gate)<i,gate);
  }
  assert.ok(plantFragment.includes(brushFragment));
  assert.ok(plantFragment.indexOf("if(understoryStudy")>i);
  assert.ok(plantFragment.indexOf("pixel=vec4(atmosphere")>i);
});
test("Brush and worn clearings round-trip independently and require a registered preview",()=>{
  const input=new URLSearchParams("brush=1&threshold=1&paving=1");
  const copy=viewState(viewURL(viewState(input,true)),true);
  assert.ok(copy.brush&&copy.threshold&&copy.paving);
  assert.ok(!viewState(input,false).brush&&!viewState(input,false).threshold);
  input.delete("paving");
  assert.ok(viewState(input,true).brush&&!viewState(input,true).threshold);
});
