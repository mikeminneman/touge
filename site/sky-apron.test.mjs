import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {apronGLSL,apronRoofs} from "./sky-apron.mjs";
import {plazaShader} from "./growth-paving.mjs";
import {mikuniShader} from "./sky-mikuni.mjs";
import {control} from "./growth-shaders.mjs";

test("Both eaves reproduce the measured roof centres, axes and half-extents",()=>{
  const plan=JSON.parse(readFileSync(new URL("../routes/skyline.toll-survey.json",import.meta.url)));
  const origin=[43072.8238889594,-82134.17447920142];
  for(const [i,key] of ["hakone","minami"].entries()){
    const gate=plan.gates[key],roof=gate.roof;
    const [u,v]=roof.center_uv_m;
    const [x,y]=origin.map((a,j)=>gate.origin_EN_m[j]-a+u*gate.forward_EN[j]+v*gate.left_EN[j]);
    const yaw=roof.yaw_deg*Math.PI/180;
    const [dx,dy]=gate.forward_EN.map((s,j)=>s*Math.cos(yaw)+gate.left_EN[j]*Math.sin(yaw));
    const survey=[x,y,dx,dy,roof.length_m*.5,roof.width_m*.5];
    assert.ok(apronRoofs[i].every((value,j)=>Math.abs(value-survey[j])<1e-7));
    // The Hakone survey stores a 0.9999999697 m direction vector.
    assert.ok(Math.abs(Math.hypot(dx,dy)-1)<1e-7);
    assert.ok(apronGLSL.includes("vec2("+apronRoofs[i].slice(0,2).join(",")+")"));
  }
});

test("Aprons are independent of the two optional hardstanding masks",()=>{
  const survey=apronGLSL.slice(apronGLSL.indexOf("vec2 apronSurvey("),apronGLSL.indexOf("vec3 apronWeather("));
  assert.match(survey,/if\(slot==7\)return vec2\(1\.,0\.\);\s+if\(slot!=1&&slot!=12\)return vec2\(0\.\);/);
  const [bay,gates]=survey.split("if(!paving)return vec2(0.);");
  assert.match(bay,/if\(mikuniStudy\)/);
  assert.doesNotMatch(bay,/plaza1|apronStation/);
  assert.match(bay,/texelFetch\(plaza0,q,0\)/);
  assert.match(bay,/return vec2\(amount,0\.\);\s*\}/);
  for(const token of ["vec2(500.,-4651.)","ivec2(896,1280)","smoothstep(185.,300.,"]){
    assert.ok(mikuniShader.includes(token)&&bay.includes(token));
  }
  assert.match(gates,/apronStation\(plaza0,plazaBox0/);
  assert.match(gates,/apronStation\(plaza1,plazaBox1/);
  for(const token of ["stripe(paint0,","stripe(paint1,","paintWidth>0.","roadSample(mask,"]){
    assert.ok(plazaShader.includes(token)&&apronGLSL.includes(token));
  }
});

test("No extra texture unit, changed vertices, runoff buffer or dry response",()=>{
  assert.doesNotMatch(apronGLSL,/uniform sampler|gl_Position|gl_FragDepth|discard|runoffSignal/);
  assert.doesNotMatch(control.groundFragment,/apronWeather|wetAprons/);
  assert.match(apronGLSL,/uniform bool wetAprons;/);
  assert.match(apronGLSL,/vec3 original=rainSurface\(rgb,pos,normal,ray,beam,pixelStep\);/);
  assert.match(apronGLSL,/!wetAprons\|\|\(weatherMode!=1&&weatherMode!=3\)/);
  assert.match(apronGLSL,/if\(moisture<=0\.\)return original;/);
  assert.match(apronGLSL,/if\(support\.x<=0\.\)return original;/);
});
