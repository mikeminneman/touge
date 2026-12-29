import assert from "node:assert/strict";
import test from "node:test";
import {patches,ridgeSample} from "./ridge-check.mjs";

function near(a,b,tolerance=1e-8){
  assert.ok(Math.abs(a-b)<tolerance,a+" differs from "+b);
}

test("fixed ridge and asphalt rectangles use every sRGB sample",()=>{
  assert.deepEqual(patches,[{name:"Ridge",x:1504,y:288},{name:"Road",x:1104,y:576}]);
  for(const p of patches){
    const v=ridgeSample(1920,1080,p,()=>[38,62,42]);
    assert.equal(v.n,12288);
    near(v.green,22);
    near(v.brightness,38*.2126+62*.7152+42*.0722);
    near(v.detail,0);
  }
});

test("detail reflects fine texture and includes a six pixel halo",()=>{
  const p=patches[0];
  const v=ridgeSample(1920,1080,p,(x,y)=>(x+y)%2?[55,55,55]:[75,75,75]);
  near(v.brightness,65);
  near(v.detail,10,1e-5);
  near(v.green,0);
  const r=ridgeSample(1920,1080,p,(x,y)=>
    x>=p.x && x<p.x+256 && y>=p.y && y<p.y+48 ? [55,55,55]:[75,75,75]);
  near(r.brightness,55);
  assert.ok(r.detail>1 && r.detail<3);
});

test("reject resized views, alternate crops and invalid pixels including the halo",()=>{
  const p=patches[0];
  assert.throws(()=>ridgeSample(1366,768,p,()=>[55,55,55]),/1920/);
  assert.throws(()=>ridgeSample(1920,1080,{...p,x:1510},()=>[55,55,55]),/fixed/);
  assert.throws(()=>ridgeSample(1920,1080,p,(x,y)=>[0,x===p.x-6&&y===p.y-6?256:0,0]),/pixel/);
});
