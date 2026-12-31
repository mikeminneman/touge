import test from "node:test";
import assert from "node:assert/strict";
import {viewState,viewURL} from "./growth-model.mjs";
import {makeBins} from "./growth-plants.mjs";
import {groundFragment,control} from "./growth-shaders.mjs";
import {sceneOptions,initialView} from "./sky-scenes.mjs";
import {castShader} from "./sky-cast.mjs";

test("Optional studies require the correct base layer and survive copying the view",()=>{
  const codes="matGap=1&cast=1&filmEdges=1&course=1";
  const plain=viewState(codes,true,false);
  assert.ok(plain.matGap&&!plain.course&&!plain.cast&&!plain.filmEdges);
  const state=viewState(codes+"&distance=1&cloudDome=1&mirror=1&asphalt=1",true,false);
  const copy=viewState(viewURL(state),true,false);
  for(const k of ["matGap","cast","filmEdges","course"]){
    assert.ok(state[k]&&copy[k],k);
    assert.equal(viewState(viewURL(state),false,false)[k],false);
    assert.equal(initialView("scene=v9",true,false)[k],false);
  }
  assert.ok(!viewState(codes+"&cloudDome=1",true,false).cast);
  assert.ok(!viewState(codes+"&distance=1&cloudLight=1",true,false).cast);
  assert.ok(!viewState(sceneOptions("tour"),true,false).matGap);
});

test("A stationary change of ground-cover families rebuilds both bins without disturbing Susuki",()=>{
  const data=[];
  for(const model of [0,2,24,25,26,27,28])for(const x of [2,18,72]){
    data.push(x,0,0,.37,1,0,0,0,1,1,1,1,1,model,model===24||model===25?1:0,0);
  }
  const tile={data:Float32Array.from(data),record:{file:"local"}},old=tile.data.slice();
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,1,0],up:[0,0,1],tx:1,ty:.6};
  for(const cast of [true,false]){
    const p=makeBins();
    const collect=gap=>{
      p.gather(view,[tile],cast,false,"same",null,gap);
      return p.bins.map(b=>b.data.slice(0,b.count*16));
    };
    const full=collect(false),held=collect(true);
    for(let i=0;i<full.length;i++){
      if(i>=42&&i<=50){
        assert.ok(full[i].length>0);
        assert.equal(held[i].length,0);
      }else assert.deepEqual(held[i],full[i]);
    }
    assert.ok(held[0].length>0&&held[6].length>0);
    assert.deepEqual(collect(true),held);
    assert.deepEqual(collect(false),full);
    assert.deepEqual(tile.data,old);
  }
});

test("The distant receiver consumes cloud coordinates before the trial air pass",()=>{
  assert.doesNotMatch(control.groundFragment,/castFold|castGrid|inkAmount/);
  const at=groundFragment.indexOf(castShader);
  assert.ok(at>0&&groundFragment.indexOf("uniform highp vec4 cloudBase")<at);
  assert.ok(at<groundFragment.indexOf("+castFold(pt,d,side)"));
  assert.equal(groundFragment.split("+castFold(pt,d,side)").length,2);
});
