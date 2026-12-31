import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {control,groundFragment} from "./growth-shaders.mjs";
import {pavementWeather} from "./sky-weather.mjs";
import {impactShader} from "./sky-impact.mjs";
import {noise} from "./art-pass-shaders.mjs";
import {runoffGLSL} from "./sky-runoff.mjs";
import {wetGrainPavement,wetGrainMirror} from "./sky-wetgrain.mjs";

// Test the actual private mirror template before it reaches compileScene.
// Constructing these strings does not start the renderer or require a GPU.
const code=readFileSync(new URL("./sky-mirror.mjs",import.meta.url),"utf8").replaceAll("\r","");
const mirror=code.match(/`(#version 300 es[^`]*)`/)[1]
  .replace("${noise}",noise).replace("${runoffGLSL}",runoffGLSL).replace("${impactShader}",impactShader);
const lane=wetGrainPavement(pavementWeather);
const glass=wetGrainMirror(mirror);

test("One gate per program and strict rejection of stale or doubled fragments",()=>{
  for(const [wrap,before,after,anchor] of [
    [wetGrainPavement,pavementWeather,lane,"if(runoffStudy)reflection*=1.+.27*pocket;"],
    [wetGrainMirror,mirror,glass,"if(runoffStudy)rough*=1.-.69*pocket;"]
  ]){
    assert.equal(after.split("uniform bool wetGrain;").length,2);
    for(const stale of [null,"#version 300 es",before.replace(anchor,""),before+anchor,after])
      assert.throws(()=>wrap(stale),/Unexpected|Expected/);
  }
  assert.throws(()=>wetGrainPavement(pavementWeather.replace("slot==11","slot==7")));
  assert.throws(()=>wetGrainPavement(pavementWeather.replace("damp<=0.","false")));
  assert.throws(()=>wetGrainMirror(mirror.replace("vec3 reference=","vec3 x=")));
});

test("The disabled shader body retains every reference statement in order",()=>{
  const strip=src=>src.replace(/uniform bool wetGrain;\n/,"")
    .replace(/\n  if\(wetGrain(?:&&asphalt)?\)\{[^{}]*\}/g,"")
    .replace("\n  float softLane=0.;","");
  assert.equal(strip(lane),pavementWeather);
  assert.equal(strip(glass),mirror);
  assert.doesNotMatch(control.groundFragment+control.groundVertex,/wetGrain/);
  assert.ok(groundFragment.includes(lane)||groundFragment.includes(pavementWeather));
  assert.ok(lane.indexOf("if(weatherMode==0||damp<=0.)return rgb;")<lane.indexOf("if(wetGrain&&asphalt)"));
  assert.match(lane,/bool asphalt=slot==2\|\|slot==11;/);
  assert.match(lane,/if\(wetGrain&&asphalt\)/);
  assert.match(glass,/^#version 300 es/);
  assert.doesNotMatch(glass,/\$\{/);
});

test("No added texture reads, ray traces, depth writes, runoff reads or noise",()=>{
  const calls=s=>s.match(/\b(?:sampler\w*|texture\w*|texelFetch|trace|depth|discard|noise|runoffWater|gl_FragDepth)\b/g);
  assert.deepEqual(calls(glass),calls(mirror));
  assert.deepEqual(calls(lane),calls(pavementWeather));
  assert.equal(glass.split("vec2 size=")[0],mirror.split("vec2 size=")[0].replace(
    "uniform float strength;","uniform float strength;\nuniform bool wetGrain;"));
  assert.match(glass,/float contrast=abs\(dot\(c-reference,/);
  assert.match(glass,/rough\*=1\.\+\.18\*softLane;/);
  assert.match(glass,/factor\*=1\.-softLane\*\(\.08\+\.26\*smoothstep\(\.064,\.33,contrast\)\);/);
  assert.match(lane,/diffuse\+=rgb\*\(\.175\*aggregate\*detail\*damp\*roughLane\);/);
  assert.match(lane,/reflection\*=1\.-\.12\*roughLane\*smoothstep\(\.045,\.23,reflection\);/);
});

function smooth(a,b,x){
  const t=Math.min(1,Math.max(0,(x-a)/(b-a)));
  return t*t*(3-2*t);
}
test("Response tapers to zero under a full pool, beyond 57 metres or without film",()=>{
  for(const d of [1,22,39,57,100])for(const pool of [0,.35,1])for(const strength of [0,.2,.4,.76,.82]){
    const lane=(1-pool)*(1-smooth(22,57,d));
    const soft=lane*smooth(.2,.76,strength);
    const sky=1-.12*lane*smooth(.045,.23,strength);
    const rough=1+.18*soft;
    const mirror=1-soft*(.08+.26*smooth(.064,.33,strength));
    assert.ok(rough>=1&&rough<=1.18&&mirror>=.65999&&mirror<=1&&sky>=.88&&sky<=1);
    if(pool===1||d>=57||strength===0)assert.deepEqual([rough,mirror,sky],[1,1,1]);
    if(strength<=.2)assert.equal(mirror,1);
  }
  for(const footprint of [0,.009,.022,.036,.1]){
    const detail=1-smooth(.009,.036,footprint);
    const max=.175*.5*.99*detail;
    assert.ok(max<.087);
    if(footprint>=.036)assert.equal(max,0);
  }
});
