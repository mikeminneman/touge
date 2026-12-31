import test from "node:test";
import assert from "node:assert/strict";
import {soilShader} from "./sky-soil.mjs";
import {groundVertex,groundFragment,control} from "./growth-shaders.mjs";
import {directional} from "./sky-shadow.mjs";

test("soil changes the material before the final hard plaza override",()=>{
  const [,shader]=directional(groundVertex,groundFragment,"ground");
  assert.ok(shader.includes(soilShader));
  assert.doesNotMatch(control.groundFragment,/soilDetail|soilStudy/);
  assert.match(shader,/soilStudy&&\(slot==1\|\|slot==12\)&&dist<38\.&&gl_FragCoord.x>=divider/);
  const call=shader.indexOf("rgb=soilDetail(rgb,xyz,norm,shares,slot,foliageSun,dist,pixelStep,dz);");
  assert.ok(call>shader.indexOf("rgb=vergeDetail("));
  assert.ok(call<shader.indexOf("rgb=forecourt(plaza0"));
  assert.ok(call<shader.indexOf("rgb=forecourt(plaza1"));
});

test("soil has no additional texture, animated, depth or geometry dependencies",()=>{
  assert.doesNotMatch(soilShader,/texture|sampler|dFdx|dFdy|gl_|discard|uniform|wind|\btime\b/i);
  assert.match(soilShader,/face!=1&&face!=12/);
  assert.match(soilShader,/slope-=norm\*dot\(norm,slope\);/);
  assert.match(soilShader,/return rgb\*\(1\.\+strength\*clamp\(grain\+relief,-\.195,\.195\)\);/);
});
