import assert from "node:assert/strict";
import test from "node:test";
import {register,settings,station,trialCamera,recommended} from "./kojiri-model.mjs";
import {camera} from "./stage-model.mjs";

function baseline(){
  const path=[[0,0,0,0,0,0,0,0],[40,40,0,0,0,0,0,20]];
  const lens={width:1920,height:1080,fov:81,yaw:-70,pitch:-12};
  const views=[["reference",8],["band",9],["motion",10],["right",9],["high",9]].map(([role,guide])=>{
    const stripe=2*guide;
    const v={role,guide,stripe,lateral:role==="right"?.45:0,height:role==="right"?1.32:role==="high"?1.5:1.4,
      padded:0,losses:[0,0,0,0],pixels:100};
    return {...v,...camera(path,stripe,{...lens,...v})};
  });
  const stage={project:"skyline",frame:"a",archive:23,axes:"ENU",origin:[10,20,30],cover:[]};
  const gate={type:"touge/lake-opening/1",index:"hash",frame:"a",archive:"b23",
    origin:[...stage.origin],views,lens,pass:true};
  const rows=[{en:[14,25],seat:32,top:39,radius:Math.hypot(2.71,2.31)*7/10.2+.02,proxy:2.1}];
  return [{rows,path,gate,reference:8,protect:[8,9]},stage,"hash"];
}

test("A registered crown keeps its seated height in local ENU",()=>{
  const [data,stage,sha]=baseline(), info=register(data,stage,sha);
  assert.deepEqual(info.tree,[4,5,2,7,2.1]);
  assert.equal(station(data.path,8.2),16.4);
  const pose=trialCamera(data,{m:8,split:.7,forward:false});
  assert.equal(pose.distance,16);
  assert.equal(pose.yaw,-70);
  assert.equal(pose.trial,0);
  assert.throws(()=>station(data.path,21));
});

test("The archive, camera, extent and measured motion agree",()=>{
  for(const change of [
    (d,s)=>s.frame="b", (d,s)=>s.origin[1]++,
    d=>d.rows[0].proxy=.4, d=>d.path[1][7]=0,
    d=>d.gate.views[0].eye[1]+=.001, d=>d.gate.views[2].losses[1]=6,
    d=>d.gate.views[0].padded=1, d=>d.gate.views[0].pixels=0,
    d=>d.gate.views.pop(), d=>d.gate.views[3].lateral=0, d=>d.gate.lens.fov=95,
  ]){
    const args=baseline();
    change(...args);
    assert.throws(()=>register(...args));
  }
});

test("An explicit divider stays put while the suggested split follows the passing crown",()=>{
  const range={lo:4966,reference:4974,hi:5000};
  const a=settings(range,"?m=4974"),b=settings(range,"?m=4987");
  assert.ok(a.follow&&a.split>b.split);
  assert.equal(recommended(4972,true),0);
  const saved=settings(range,"?m=6000&split=.66&view=road&speed=1");
  assert.deepEqual(saved,{m:5000,split:.66,forward:true,follow:false,speed:1});
});
