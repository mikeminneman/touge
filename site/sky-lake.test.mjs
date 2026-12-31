import assert from "node:assert/strict";
import test from "node:test";
import {lakeShader} from "./sky-lake.mjs";
import {waterShader} from "./sky-water.mjs";
import {control,groundFragment} from "./growth-shaders.mjs";
import {viewState} from "./growth-model.mjs";

test("the original water control, split side and atmosphere stay independent",()=>{
  assert.equal(viewState("?water=1",true).lake,false);
  assert.equal(viewState("?lake=1",true).lake,false);
  assert.equal(viewState("?lake=1&water=1",false).lake,false);
  assert.equal(viewState("?lake=1&water=1",true).lake,true);
  assert.ok(groundFragment.indexOf(lakeShader)>groundFragment.indexOf("float noise("));
  const main=groundFragment.slice(groundFragment.indexOf("void main(){")).replace(/\s+/g,"");
  assert.ok(main.includes("if(waterStudy&&slot==21&&gl_FragCoord.x>=divider)pixel.rgb=lakeStudy?skyLake("));
  assert.ok(main.indexOf("skyLake(")>main.indexOf("pixel=vec4(atmosphere("));
  assert.ok(main.indexOf("skyLake(")<main.indexOf("weatherLight(pixel.rgb,shade)"));
});

test("Ashi takes the same inputs as Water and adds no samplers or depth changes",()=>{
  assert.match(waterShader,/vec3 skyWater\(vec3 base,vec3 pt,float d,vec3 axis\)/);
  assert.match(lakeShader,/vec3 skyLake\(vec3 base,vec3 pt,float d,vec3 axis\)/);
  assert.doesNotMatch(lakeShader,/sampler|texture|uniform|discard|gl_|dFdx|dFdy|weather|cycle/);
  assert.doesNotMatch(control.groundFragment,/ashiMargin|ashiBand|skyLake/);
  assert.equal(lakeShader.split("ashiBand(").length-1,4);
  assert.equal(lakeShader.split("ashiMargin(").length-1,3);
  assert.match(lakeShader,/vec3 lit=mix\(base,env,\.21\+\.32\*fresnel\)/);
  assert.match(lakeShader,/dot\(vec3\(v.xy,mu\),axis\)/);
  assert.match(lakeShader,/return clamp\(lit,0\.,1\.\)/);
});

test("reflected ray starts on the plane and the footprint is filtered along the wind",()=>{
  const code=lakeShader.replace(/\s+/g,"");
  assert.ok(code.includes("vec3t=max(vec3(0.),dx*bearing.x+dy*bearing.y-.5*slope/k);"));
  assert.ok(code.includes("vec3above=h-k*(dx*dx+dy*dy-t*t);"));
  assert.ok(code.includes("vec3ridge=max(north,south);"));
  assert.ok(code.includes("smoothstep(-.056,.056,margin-.011*gust-.030*rough)"));
  assert.ok(code.includes("floatfootprint=stretch*length(direction/scale)"));
  assert.ok(code.includes("1.-smoothstep(.40,1.30,footprint)"));
  assert.ok(code.includes("vec2p=windBasis*pt.xy;"));
  assert.doesNotMatch(code,/\bskyWater\(|\bskyWindBand\(/);
});
