import test from "node:test";
import assert from "node:assert/strict";
import {meadowVertex,meadowFragment} from "./sky-meadow.mjs";
import {plantVertex,plantFragment,control} from "./growth-shaders.mjs";

test("meadow grows no geometry and has no coverage, depth or texture dependency",()=>{
  const src=(meadowVertex+meadowFragment).replace(/\/\/[^\n]*/g,"");
  assert.doesNotMatch(src,/sampler|texture|gl_|discard|alpha|fwidth|dFdx|dFdy|uniform (?!bool meadowStudy;)/);
  assert.equal((src.match(/out highp vec4 meadowBand/g)||[]).length,1);
  assert.equal((src.match(/in highp vec4 meadowBand/g)||[]).length,1);
  assert.doesNotMatch(src,/\b(?:eye|view|seconds|wind|frame|time|phase)\b|inout/);
  assert.match(meadowVertex,/!meadowStudy\|\|!authored\|\|size\.w<=0\.\|\|type\.z>=1\.5/);
  assert.match(meadowVertex,/model>7&&model<24/);
  assert.match(meadowVertex,/model>28/);
  assert.match(meadowFragment,/if\(meadowBand\.x==0\.\)return rgb;/);
});

test("reserves exclude the start, central crest and ledge on both grass variants",()=>{
  assert.match(meadowVertex,/smoothstep\(700\.,780\.,-p.y\)/);
  assert.match(meadowVertex,/smoothstep\(2700\.,2800\.,-p.y\)/);
  assert.match(meadowVertex,/smoothstep\(4750\.,4830\.,-p.y\)/);
  assert.match(meadowVertex,/smoothstep\(3100\.,3168\.,p.x\)/);
  assert.match(meadowVertex,/smoothstep\(3420\.,3500\.,p.x\)/);
  const soft=meadowVertex.split("void meadowRootSoft(")[1];
  assert.match(soft,/meadowRoot\(root,stem,size,type,authored\);/);
  assert.match(soft,/if\(meadowBand\.x<=0\.\)return;/);
  assert.match(soft,/float pressed=shortMat\?1\.-smoothstep\(\.46,1\.01,size\.z\):0\.;/);
});

test("use rest coordinates before the breeze and apply colour after the ground fringe",()=>{
  assert.ok(plantVertex.includes(meadowVertex)&&plantFragment.includes(meadowFragment));
  assert.doesNotMatch(control.plantVertex+control.plantFragment,/meadow/i);
  const bind=plantVertex.indexOf("meadowRootSoft(root,stem,sz,type,sward)");
  assert.ok(bind>0&&bind<plantVertex.indexOf("xyz=skyWind("));
  const colour=plantFragment.indexOf("rgb=meadowColour(rgb,light,uv)");
  assert.ok(colour>plantFragment.indexOf("rgb=featherColour("));
  assert.ok(colour<plantFragment.indexOf("pixel=vec4(atmosphere("));
});
