import assert from "node:assert/strict";
import test from "node:test";
import {bake,hash,volume,pack,suns} from "./sky-cloud-bake.mjs";
import {cloudShader} from "./sky-cloud.mjs";

test("low resolution CPU cloud bake repeats, respects optical limits and compass seam",()=>{
  const width=256,height=64;
  const a=bake(923,112,32,width,40);
  assert.equal(a.length,width*height*4);
  assert.equal(hash(a),hash(bake(923,112,32,width,40)));
  assert.notEqual(hash(a),hash(bake(924,112,32,width,40)));
  let cloudy=0,changed=0,summed=0,across=0;
  for(let i=0;i<a.length;i+=4){
    const alpha=a[i+3];
    assert.ok(Math.max(a[i],a[i+1],a[i+2])<=alpha);
    if(alpha>160)cloudy++;
    if(a[i]!==a[i+2])changed++;
    if(i<4*width*4)assert.equal(alpha,0);
    if(i>=a.length-4*width)assert.equal(alpha,a.at(-1));
    const edge=(i+4)%(width*4)===0;
    const delta=Math.abs(a[i+3]-a[i+3+(edge?4-width*4:4)]);
    if(edge)across+=delta;
    summed+=delta;
  }
  assert.ok(cloudy>300&&cloudy<width*height*.9&&changed>300);
  assert.ok(across/height < 3.5*summed/(height*width));
});
test("bake and shader sampling contract",()=>{
  assert.throws(()=>volume(1,2000,128));
  assert.throws(()=>pack(new Uint8Array(1024)));
  assert.throws(()=>bake(1,48,16,120,0));
  assert.deepEqual(suns.map(axis=>Math.round(Math.asin(axis[2])*180/Math.PI)),[54,68,26]);
  assert.match(cloudShader,/atan\(d.x,d.y\)/);
  assert.match(cloudShader,/if\(d.z<=.083\)return original/);
  assert.equal((cloudShader.match(/textureLod\(/g)||[]).length,1);
  assert.doesNotMatch(cloudShader,/uniform|gl_FragDepth|discard/);
});
