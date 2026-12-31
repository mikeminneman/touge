import {test} from "node:test";
import assert from "node:assert/strict";
import {standShader} from "./sky-stand.mjs";

test("the stand selector preserves other surfaces, near detail and distant sky",()=>{
  assert.match(standShader,/surface!=1&&surface!=12&&surface!=38/);
  assert.match(standShader,/d<=255\.\|\|d>=2600\./);
  assert.match(standShader,/vec2\(-64\.,-4832\.\)\)\/vec2\(1280\.,1792\.\)/);
  assert(standShader.indexOf("greaterThanEqual(tc") < standShader.indexOf("textureLod("));
  assert(standShader.indexOf("if(cover.r<=.002)return rgb") < standShader.indexOf("cover.g/cover.r"));
  assert.doesNotMatch(standShader,/gl_FragDepth|gl_Position|discard|uniform /);
});
test("the two materials share one registered lookup and identical colour response",()=>{
  assert.match(standShader,/if\(surface==38\)cover=textureLod\(forest,tc,0\.\)\.rg;/);
  assert.match(standShader,/else cover=textureLod\(tile,tc,0\.\)\.rg;/);
  assert.doesNotMatch(standShader.slice(standShader.indexOf("if(cover.r")) ,/surface|forest|tile|textureLod/);
});
