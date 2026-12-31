import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {initialView} from "./sky-scenes.mjs";
import {groundFragment,control} from "./growth-shaders.mjs";
import {secondShader} from "./sky-second.mjs";
import {standShader} from "./sky-stand.mjs";

test("the second woodland checkbox has a unique id and works independently",()=>{
  const markup=readFileSync(new URL("growth.html",import.meta.url),"utf8");
  assert.equal(markup.match(/\bid=["']second["']/g)?.length,1);
  assert.match(markup,/<input\b(?=[^>]*type="checkbox")(?=[^>]*id="second")[^>]*>/);
  for(const stand of [false,true])for(const second of [false,true]){
    const query="?scene=tour&stand="+Number(stand)+"&second="+Number(second);
    const view=initialView(query,true,false);
    assert.equal(view.stand,stand);
    assert.equal(view.second,second);
    assert.equal(initialView(query,false,false).second,false);
  }
});

test("the second study limits its lookups to the registered area and supported terrain",()=>{
  assert.match(secondShader,/surface!=1&&surface!=12&&surface!=38/);
  assert.match(secondShader,/d<=255\.\|\|d>=2600\./);
  assert.match(secondShader,/vec2\(832\.,-6704\.\)\)\/vec2\(1152\.,1536\.\)/);
  const before=secondShader.split("textureLod(")[0];
  assert.match(before,/lessThanEqual\(tc/);
  assert.match(before,/greaterThanEqual\(tc/);
  assert.doesNotMatch(secondShader,/uniform |discard|gl_Position|gl_FragDepth/);
  assert.equal(secondShader.match(/textureLod\(/g)?.length,2);
  assert.match(secondShader,/if\(surface==38\)cover=textureLod\(straw,tc,0\.\)\.rg;/);
  assert.match(secondShader,/else cover=textureLod\(maskAshi,tc,0\.\)\.rg;/);
  assert.match(secondShader,/if\(cover.r<=\.002\)return rgb;/);
  assert.equal(secondShader.split("float top=")[1],standShader.split("float top=")[1]);
});

test("the second grade appears once on the proposal side only, after the original stand",()=>{
  assert(!control.groundFragment.includes("skySecond("));
  assert(groundFragment.includes(secondShader));
  const text=groundFragment.replace(/\s/g,"");
  assert.equal(text.match(/pixel\.rgb=skySecond\(/g)?.length,1);
  assert.match(text,/if\(secondStudy&&gl_FragCoord\.x>=divider&&\(slot==1\|\|slot==12\|\|slot==38\)\)pixel\.rgb=skySecond\(/);
  const start=text.indexOf("pixel.rgb=skyStand(");
  const grade=text.indexOf("pixel.rgb=skySecond(");
  assert(start>=0&&start<grade&&grade<text.indexOf("weatherLight(pixel.rgb"));
});
