import {test} from "node:test";
import assert from "node:assert/strict";
import {bins,textureLevels} from "./grass-render.mjs";
import {validate,pose,passes,stops,summary,registeredStudio,pilotFor,matchingStill,shadeValues} from "./grass.mjs";

test("the approach study leaves the driven crop alone and fades only its local shade",()=>{
  const p=pilotFor("?pilot=slopes");
  assert.deepEqual(p.range,[0,650]);
  assert.notEqual(p.field,pilotFor("?pilot=nagao").field);
  const shade={extent:[-392,-865,768]},src=new Uint8Array(768**2).fill(255);
  src[60*768+40]=0;
  const values=shadeValues(shade,src);
  assert.equal(values[0],0);
  assert.equal(values[60*768+40],0);
  assert.equal(values[60*768+35],153);
  assert.equal(src[0],255);
  assert.throws(()=>shadeValues(shade,src.slice(0,-1)),/shade bounds/);
  assert.throws(()=>shadeValues({extent:[NaN,0,768]},src),/shade bounds/);
});

test("Nagao starts at the timed gate and only uses local study files",()=>{
  const minami=pilotFor(""),nagao=pilotFor("?pilot=nagao");
  assert.equal(pilotFor("?pilot=../history"),minami);
  assert.equal(minami.initial,"bank");
  assert.equal(nagao.folder,"brush/nagao/");
  assert.deepEqual(nagao.stops[nagao.initial],[0,0,0]);
  assert.notEqual(nagao.field,minami.field);
  const gate=pose({timed:[-2,-1,-.6,.4,1.4]},...nagao.stops.driver);
  assert.equal(gate.distance,2.6);
  assert.equal(gate.pitch,-5);
  assert.equal(gate.lateral,-1.45);
  for(const pilot of [minami,nagao]){
    const [a,b]=pilot.range;
    assert.ok(Object.values(pilot.stops).every(([s])=>s>=a&&s<=b));
    for(const [s] of pilot.passes)assert.ok(s-4>=a&&s+19.5<=b);
  }
});

test("Nagao's two bare controls and camera positions belong to its own patch set",()=>{
  const nagao=pilotFor("?pilot=nagao");
  const frames=Object.fromEntries([...Object.keys(nagao.stops),"control","lod0","lod1","lod2","startControl"]
    .map(name=>[name,"a".repeat(64)]));
  const index={engine:"5.6.1-44394996",field:nagao.field,
    stops:{...nagao.stops,meadow:[68,0,30]},frames};
  assert.deepEqual(nagao.stops.meadow,[68,0,-32]);
  assert.ok(!registeredStudio({...index,stops:nagao.stops},nagao));
  assert.ok(registeredStudio(index,nagao));
  assert.ok(!registeredStudio(index));
  assert.ok(!registeredStudio({...index,field:pilotFor("").field},nagao));
  assert.ok(!registeredStudio({...index,stops},nagao));
  assert.ok(!registeredStudio({...index,frames:{...frames,startControl:null}},nagao));
  assert.ok(!registeredStudio({...index,stops:{...index.stops,driver:[249.6,0,0]}},nagao));
});

test("the studio comparison keeps the camera fixed and only offers available pairs",()=>{
  const nagao=pilotFor("?pilot=nagao"),minami=pilotFor("");
  for(const pilot of [nagao,minami]){
    assert.equal(matchingStill(pilot,"bank"),"control");
    assert.equal(matchingStill(pilot,"control"),"bank");
    assert.equal(matchingStill(pilot,"bend"),null);
  }
  assert.equal(matchingStill(nagao,"driver"),"startControl");
  assert.equal(matchingStill(nagao,"startControl"),"driver");
  assert.equal(matchingStill(minami,"driver"),null);
});

test("Unreal captures require matching field, camera poses and detail frames",()=>{
  const frames=Object.fromEntries([...Object.keys(stops),"control","lod0","lod1","lod2"].map(name=>[name,"e".repeat(64)]));
  const data={engine:"5.6.1-44394996",field:"0dbb5c48bde6552ddecb86063203350d78e2e23db1e4daa30d9e3cc85003d6aa",stops,frames};
  assert.ok(registeredStudio(data));
  assert.ok(!registeredStudio({...data,engine:"5.7.0-0"}));
  assert.ok(!registeredStudio({...data,field:"different"}));
  assert.ok(!registeredStudio({...data,stops:{...stops,bank:[11369,21,138]}}));
  assert.ok(!registeredStudio({...data,frames:{...frames,lod1:null}}));
});

const sight={eye:[0,0,0],forward:[0,1,0],right:[1,0,0],up:[0,0,1]};
const point=(d,x=0,z=0,s=1)=>[x,d,z,0,0,0,1,s,s,s];

test("screen-size LOD preserves the same roots across both passes",()=>{
  const near=point(16),mid=point(17),other=point(39),far=point(41),last=point(149);
  const rows=[near,mid,other,far,last,point(150),point(-4),point(60,80),point(20,0,30)];
  assert.deepEqual(bins(rows,sight,81,16/9,false),[[near],[mid,other],[far,last]]);
  assert.deepEqual(bins(rows,sight,81,16/9,true),[[near,mid,other,far,last],[],[]]);
  const large=point(18,0,0,1.3),small=point(18,0,0,.4);
  assert.deepEqual(bins([large,small],sight,81,16/9,false),[[large],[],[small]]);
  assert.deepEqual(bins([mid],sight,70,16/9,false),[[mid],[],[]]);
});

test("frustum includes camera-height clumps which straddle a screen edge",()=>{
  const visible=point(10,10.5);
  assert.deepEqual(bins([visible,point(10,12)],sight,81,16/9,false),[[visible],[],[]]);
});

test("all atlas mip offsets include padded BC tails and the RGBA fallback",()=>{
  for(const [compressed,size] of [[true,1922456],[false,8388604]]){
    const levels=textureLevels(compressed);
    assert.deepEqual(levels.filter(v=>!v.mip).map(v=>v.n),[1024,512,512]);
    assert.deepEqual(levels.filter(v=>v.n===1).map(v=>v.length),compressed?[16,16,8]:[4,4,4]);
    for(const [i,level] of levels.entries()){
      assert.equal(i?levels[i-1].at+levels[i-1].length:0,level.at);
    }
    assert.equal(levels.at(-1).at+levels.at(-1).length,size);
  }
});

test("off-road inspection uses survey height without crossing a gap",()=>{
  const v={timed:[11000,11200,11300,11400],offsets:[12,-12],height:[[null,3,5,2],[2,-3,-5,null]]};
  const a=pose(v,11225,12,140);
  assert.deepEqual(a,{height:5,lateral:12,pitch:-11,distance:1.25,yaw:140});
  assert.equal(pose(v,11225,-12,0).height,-2);
  assert.equal(pose(v,11225,0,0).height,1.33);
  assert.throws(()=>pose(v,11225,9,0),/surveyed/);
  assert.throws(()=>pose(v,11320,-12,0),/surveyed/);
  for(const [start] of passes)assert.ok(start-4>=11200&&start+19.5<=11400);
  assert.ok(Object.values(stops).every(([at])=>at>=11200&&at<=11400));
  assert.deepEqual(summary([5,2,3,1,4]),[3,5]);
});

test("reject a mismatched field, camera path, scale or rotation",()=>{
  const model={frame:"minami",origin:[1,2,3]};
  const scene={...model,archive:43,axes:"ENU"};
  const views={...model,preview:"33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    ride:"2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51"};
  const field={...scene,preview:views.preview,count:1,patches:[point(1)]};
  validate(model,scene,views,field);
  const nagao=pilotFor("?pilot=nagao");
  validate(model,scene,views,{...field,timed_m:nagao.range},nagao);
  assert.throws(()=>validate(model,scene,views,{...field,timed_m:pilotFor("").range},nagao),/Mismatched/);
  for(const change of [{count:2},{origin:[1,2,4]},{frame:"elsewhere"},{archive:42},
    {patches:[point(1,0,0,0)]},{patches:[[0,1,2,0,0,0,0,1,1,1]]},{patches:[point(NaN)]}])
    assert.throws(()=>validate(model,scene,views,{...field,...change}),/Mismatched/);
  assert.throws(()=>validate(model,scene,{...views,ride:"stale"},field),/Mismatched/);
});
