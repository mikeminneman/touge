import test from "node:test";
import assert from "node:assert/strict";
import {featherVertex,featherFragment} from "./sky-feather.mjs";
import {plantVertex,plantFragment,control} from "./growth-shaders.mjs";
import {directional} from "./sky-shadow.mjs";

test("pressed and feather operate on the two low mat cards without displacing geometry",()=>{
  assert.ok(plantVertex.includes(featherVertex));
  assert.ok(plantFragment.includes(featherFragment));
  assert.match(featherVertex,/featherLocal=vec4\(0\.\);/);
  assert.match(featherVertex,/featherMode==0\|\|extra\|\|size.w<=0.\|\|\(model!=26&&model!=28\)/);
  assert.match(featherVertex,/1\.-smoothstep\(\.46,1\.01,size\.z\)/);
  const rest=plantVertex.search(/featherRoot\((?:point|stem),sz,model,fineBlades\);/);
  assert.ok(rest>0&&rest<plantVertex.indexOf("xyz=skyWind("));
  for(const source of [control.plantVertex,control.plantFragment]){
    assert.doesNotMatch(source,/feather/i);
  }
  assert.doesNotMatch(featherVertex+featherFragment,/gl_|sampler|texture|discard/);
});

test("pressed colour preserves opacity and the feather cap precedes both coverage tests",()=>{
  assert.match(featherFragment,/featherMode!=2\|\|strength<=0\.\)return opacity/);
  assert.match(featherFragment,/min\(opacity,\.265-\.220\*fade\)/);
  const alpha=plantFragment.indexOf("leaf.a=featherAlpha(leaf.a,uv,xyz);");
  const depth=plantFragment.indexOf("if(depthOnly)",alpha);
  const visible=plantFragment.indexOf("smoothstep(.045,.265,leaf.a)",depth);
  const colour=plantFragment.indexOf("rgb=featherColour(");
  const sky=plantFragment.indexOf("pixel=vec4(atmosphere(",colour);
  assert.ok(alpha>=0&&alpha<depth&&depth<visible&&visible<colour&&colour<sky);
});

test("actual directional plant shaders still use four material and two shadow samplers",()=>{
  const [v,f]=directional(plantVertex,plantFragment,"plant");
  const bindings=[...f.matchAll(/uniform\s+(?:highp\s+)?sampler\w+\s+([^;]+);/g)]
    .flatMap(group=>group[1].split(",").map(name=>name.trim()));
  assert.deepEqual(bindings.sort(),["baseShade","blades","detail","leaves","spec","trialShade"]);
  assert.equal(v.match(/^(?:flat )?out /gm).length,13);
  assert.match(v,/flat out highp vec3 brushAxis;/);
  assert.match(f,/flat in highp vec3 brushAxis;/);
  assert.match(v,/flat out int hasBark;/);
  assert.match(f,/flat in int hasBark;/);
  assert.match(v,/out .*meadowBand;/);
  assert.match(v,/out highp vec4 featherLocal;/);
  assert.match(f,/in highp vec4 featherLocal;/);
  for(const source of [v,f]){
    assert.equal(source.match(/uniform highp int featherMode;/g).length,1);
  }
});
