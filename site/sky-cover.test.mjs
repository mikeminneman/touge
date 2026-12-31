import test from "node:test";
import assert from "node:assert/strict";
import {coverVertex,coverFragment} from "./sky-cover.mjs";
import {plantVertex,plantFragment,control} from "./growth-shaders.mjs";
import {viewState} from "./growth-model.mjs";

test("Cover reuses the unused part of the fringe field only on unfrozen original model 0 cards",()=>{
  const text=(coverVertex+coverFragment).replace(/\/\/[^\n]*/g,"");
  assert.doesNotMatch(text,/\b(?:in|out|sampler\w*|texture|discard|wind|seconds)\b|gl_/);
  assert.match(coverVertex,/coverMode==0\|\|model!=0\|\|extra\|\|size\.w<=0\.\|\|foot\.w!=0\./);
  assert.match(coverVertex,/foot\.xyz=vec3\(1\.\+seed,stem\.z\*size\.z,size\.z\);/);
  assert.doesNotMatch(coverVertex,/foot(?:\.w)?\s*=[^=]/);
  assert.equal(coverFragment.match(/foot\.w!=0\.\|\|foot\.x<\.5/g).length,2);
  assert.match(coverFragment,/coverMode!=2.*opacity<=\.166\)return opacity/);
  assert.match(coverFragment,/min\(opacity,\.265-\.099\*edge\)/);
});

test("slot partition and both opacity cutoffs are preserved in the assembled study",()=>{
  assert.ok(plantVertex.includes(coverVertex)&&plantFragment.includes(coverFragment));
  assert.doesNotMatch(control.plantVertex+control.plantFragment,/coverRoot|coverAlpha|coverColour/);
  const root=plantVertex.indexOf("coverRoot(featherLocal,stem,sz,model,fineBlades,seed);");
  const clear=plantVertex.indexOf("featherRoot(stem,sz,model,fineBlades);");
  assert.ok(clear>0&&root>clear&&root<plantVertex.indexOf("xyz=skyWind("));
  const opacity=plantFragment.indexOf("leaf.a=coverAlpha(leaf.a,uv,featherLocal);");
  assert.ok(opacity>plantFragment.indexOf("leaf.a=featherAlpha("));
  assert.ok(opacity<plantFragment.indexOf("if(depthOnly)"));
  assert.match(plantFragment,/leaf\.a<\(sward\?\.1:/);
  assert.match(plantFragment,/sward\?smoothstep\(\.045,\.265,leaf\.a\)/);
  const tint=plantFragment.indexOf("rgb=coverColour(rgb,light,uv,featherLocal);");
  assert.ok(tint>plantFragment.indexOf("rgb=meadowColour(")&&tint<plantFragment.indexOf("pixel=vec4(atmosphere("));
});

test("only the named Cover modes can be selected in a registered study",()=>{
  for(const [requested,value] of [["1",1],["2",2],["0",0],["3",0],["-1",0],["",0]]){
    const query="?cover="+requested;
    assert.equal(viewState(query,true).cover,value);
    assert.equal(viewState(query,false).cover,0);
  }
});
