// Structural checks on the real assembled source. No context or GPU required.
import {test} from "node:test";
import assert from "node:assert/strict";
import {distanceShader} from "./sky-distance.mjs";
import {waterShader} from "./sky-water.mjs";
import {groundVertex,groundFragment,control} from "./growth-shaders.mjs";
import {directional,solarFrame} from "./sky-shadow.mjs";
import {viewState} from "./growth-model.mjs";

test("distance and water stay optional on the original material units",()=>{
  const base=viewState("",true);
  assert.equal(base.water,false);
  assert.equal(base.distance,false);
  for(const key of ["distance","water"]){
    const q="?ref=v9&mode=split&woods=1&"+key+"=1";
    const trial=viewState(q,true);
    assert.equal(trial.distance,key==="distance");
    assert.equal(trial.water,key==="water");
    assert.equal(trial.ref,"v9");
    assert.equal(viewState(q,false)[key],false);
  }
  assert.doesNotMatch(control.groundFragment,/skyDistance|skyWater/);
  for(const code of [distanceShader,waterShader]){
    assert.doesNotMatch(code,/uniform|gl_FragDepth|gl_FragCoord|discard|sampler2D/);
    assert.ok(groundFragment.indexOf(code)>groundFragment.indexOf("float noise("));
  }
  assert.equal((distanceShader.match(/textureLod\(/g)??[]).length,1);
  assert.doesNotMatch(waterShader,/texture/);
});

test("the two studies are gated independently after the original landscape pass",()=>{
  const [,shader]=directional(groundVertex,groundFragment,"ground");
  const main=shader.slice(shader.indexOf("void main(){")).replace(/\s+/g,"");
  assert.ok(main.indexOf("distanceSource=rgb;")>main.indexOf("rgb=texture(tile,uv).rgb;"));
  assert.match(main,/if\(distanceStudy&&slot==38&&gl_FragCoord.x>=divider&&dist>230\.\)pixel.rgb=skyDistance\(pixel.rgb,distanceSource,xyz,norm,dist,uv,foliageSun\);/);
  assert.match(main,/if\(waterStudy&&slot==21&&gl_FragCoord.x>=divider\)pixel.rgb=lakeStudy\?skyLake\(pixel.rgb,xyz,dist,foliageSun\):skyWater\(pixel.rgb,xyz,dist,foliageSun\);/);
  assert.match(distanceShader,/if\(!clearRidge\|\|d<=585\.\)return original;/);
  assert.ok(distanceShader.includes("woodland&&chart.x<.5&&d>950.&&d<5000."));
  assert.ok(distanceShader.includes("textureLod(maskAshi,t,0.).rg"));
  for(const mode of ["low","overhead"]){
    const axis=solarFrame([0,0,0],mode).basis.slice(6);
    assert.ok(Math.abs(Math.hypot(...axis)-1)<1e-6);
  }
});
