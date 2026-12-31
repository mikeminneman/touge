import test from "node:test";
import assert from "node:assert/strict";
import {viewState,viewURL} from "./growth-model.mjs";
import {makeBins} from "./growth-plants.mjs";
import {hedgeHolds} from "./sky-bamboo.mjs";
import {checkVerge} from "./sky-verge.mjs";
import {cloudy,checkCloud} from "./sky-atmosphere.mjs";
import {skyVertex,skyFragment} from "./art-pass-shaders.mjs";
import {plantFragment,plantVertex,groundFragment,groundVertex} from "./growth-shaders.mjs";
import {directional} from "./sky-shadow.mjs";

test("lab links retain fixed gusts and separate V9 from Detailed",()=>{
  const options="?mode=split&ref=v9&leaf=1&distance=1&bamboo=1&verge=1&clouds=1&sun=low&phase=0&wind=.65";
  const a=viewState(options,true);
  assert.equal(a.animate,false);
  assert.equal(a.clouds,true);
  assert.equal(a.leaf&&a.verge&&a.bamboo&&a.distance,true);
  assert.equal(a.ref,"v9");
  assert.deepEqual(viewState(viewURL(a),true),a);
  const b=viewState(options,false);
  assert.equal(b.ref,"base");
  assert.equal(b.wind,0);
  assert.equal(b.clouds,false);
  assert.equal(b.leaf||b.verge||b.bamboo||b.distance||b.animate,false);
  const c=viewState("?wind=2&sun=wild&ref=v8",true);
  assert.equal(c.wind,1);assert.equal(c.sun,"");assert.equal(c.ref,"base");
  assert.equal(c.animate,true);
  assert.ok(!viewURL(c).includes("phase="));
  assert.deepEqual(viewState(viewURL(c),true),c);
});

test("sky is a separate pass with the correct sun band and V9 registration",()=>{
  const doc={bake:"2d7be60c07ea30d0fcebc2f67b9f0696c1b60b6bab81f80affb7adda0f032ca3",
    mask:{size:4194304,bytes:960874,compressed:true,file:"6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09.bin"}};
  const meta={id:"bceeb93f22d4a11d"};
  checkCloud(doc,meta);
  assert.throws(()=>checkCloud(doc,{}));
  for(const change of [{compressed:false},{size:1},{bytes:0},{file:"stale.bin"}])
    assert.throws(()=>checkCloud({...doc,mask:{...doc.mask,...change}},meta));
  const [,combined]=directional(skyVertex,cloudy(skyFragment),"sky");
  assert.ok(combined.includes("if(clouds&&gl_FragCoord.x>=divider)"));
  assert.ok(!skyFragment.includes("cloudMap"));
  assert.throws(()=>cloudy("void main(){}"));
});

test("a hedge hold uses packet row indices before visibility filtering",()=>{
  const meta={proposal:{cells:[{file:"x",n:4}]},habitat:{cells:[{file:"y",n:12}]}};
  const holds=hedgeHolds(meta,{x:[1],y:[0,11]},3);
  const data=new Float32Array(4*16);
  for(const [i,source] of [24,25,24,25].entries()){
    data.set([0,i?12:800,0,.52,0,0,0,1,1,1,1,1,2,source,1,-1],i*16);
  }
  const tiles=[{record:{file:"x"},data}];
  const camera={eye:[0,0,0],forward:[0,1,0],right:[1,0,0],up:[0,0,1],tx:1,ty:.56};
  for(const cast of [true,false]){
    const changed=makeBins([],holds),base=makeBins();
    assert.equal(changed.gather(camera,tiles,cast,true),3);
    assert.equal(base.gather(camera,tiles,cast,true),3);
    assert.equal(base.bins[39].count,2);
    assert.equal(changed.bins[39].count,1);
    assert.equal(changed.bins[78].count,1);
    assert.equal(changed.bins[75].count,1);
  }
  for(const rows of [{x:[1,1]},{y:[12]},{y:[-1]},{y:[1.5]},{x:[2,1]},{z:[3]}])
    assert.throws(()=>hedgeHolds(meta,rows,rows[Object.keys(rows)[0]].length));
  assert.throws(()=>hedgeHolds(meta,{x:[0]},2));
});

test("a changed registration cannot borrow a verge mask",()=>{
  const meta={id:"bceeb93f22d4a11d"};
  const doc={survey:"c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7",
    mask:{file:"ef88612b2cea45b8ca950b1b851880969d5fb27e87e123d19e24e05543a3ba51.bin",
    compressed:true,bytes:79403,size:682560}};
  checkVerge(doc,meta);
  assert.throws(()=>checkVerge(doc,{id:"different"}));
  for(const mask of [{file:"else"},{compressed:false},{size:540},{bytes:0}]){
    assert.throws(()=>checkVerge({...doc,mask:{...doc.mask,...mask}},meta));
  }
});

test("sunlight, transmission and motion compose without shading the depth pass",()=>{
  const [v,f]=directional(plantVertex,plantFragment,"plant");
  assert.equal(v.match(/xyz=skyWind\(/g).length,1);
  assert.ok(f.indexOf("if(depthOnly)")<f.indexOf("rgb=transmitted("));
  assert.ok(f.includes("scatterLeaves&&gl_FragCoord.x>=divider"));
  const ground=directional(groundVertex,groundFragment,"ground")[1];
  assert.ok(ground.includes("vergeStudy&&(slot==1||slot==12)"));
  assert.ok(ground.indexOf("rgb=vergeDetail(")<ground.indexOf("rgb=forecourt("));
  assert.ok(ground.includes("distanceStudy&&slot==38"));
});

import {createHash} from "node:crypto";
import {control} from "./growth-shaders.mjs";
import {windPins} from "./sky-wind-pins.mjs";
import {bladeTuft,nearTufts,roofPlanes} from "./sky-blades.mjs";

test("reference shader text matches the V9 archive",()=>{
  const expected={
    groundVertex:"d4c6c5ddabcac049887512803ded680c36bad87d6c890642d992e0c1cc1ab91d",
    groundFragment:"20d577aec729ef5149ed2e1827a84a25dff8d21c1a7cd56068e964203598d4da",
    plantVertex:"31b2bc388115ea9a218265b5197c07e2996e77b2c958869d7f633fd6551d9740",
    plantFragment:"2fa130309d37ac45bb76b5a47480d9f8da2c0335e6e9425f31a8db3f17050e40"
  };
  for(const [key,hash] of Object.entries(expected)){
    assert.equal(createHash("sha256").update(control[key].replaceAll("\r\n","\n")).digest("hex"),hash);
  }
});

test("wind holds stay on GPU copies and never mutate terrain shading data",()=>{
  const [file,ids]=windPins.entries().next().value;
  const first=Math.min(...ids),data=new Float32Array(16*(first+1));
  data.set([0,3,0,.5,0,0,0,1,1,.52,.4,.64,.11,26,0,-1],first*16);
  const camera={eye:[0,0,0],forward:[0,1,0],right:[1,0,0],up:[0,0,1],tx:1,ty:.56};
  for(const frozen of [false,true]){
    const b=makeBins([],null,frozen),tiles=[{record:{file},data}];
    b.gather(camera,tiles,false,true);
    const skirt=b.bins[42];
    assert.equal(skirt.count,1);
    assert.equal(skirt.data[11]<0,frozen);
    assert.ok(data[first*16+11]>0);
    const small={data:new Float32Array(0),version:0};
    nearTufts(camera,b.bins,small);
    assert.equal(small.count,frozen?0:1);
    nearTufts({...camera,eye:[0,15,0]},b.bins,small);
    assert.equal(small.count,0);
  }
});

test("fine grass uses only the skirt and refuses broken foot positions",()=>{
  const pts=[[-1,-1,.12],[1,-1,.13],[1,1,.13],[-1,1,.12]];
  const roof=roofPlanes(pts);
  assert.ok(roof.length);
  for(const [a,b,c] of roof)for(const [x,y,z] of pts)assert.ok(z<=a*x+b*y+c+1e-7);
  assert.throws(()=>bladeTuft({pos:pts}),/attachments/);
  assert.throws(()=>roofPlanes([[0,0,0],[0,0,0],[0,0,0]]));
});

test("options are explicit and store only one active hedge",()=>{
  const state=viewState("?wind=.7&phase=2&broad=1&bamboo=1&edge=1&blades=1&water=1",true);
  assert.ok(state.blades&&state.water&&state.edge);
  assert.equal(state.broad||state.bamboo,false);
  assert.deepEqual(viewState(viewURL(state),true),state);
});

import {checkSectors} from "./sky-sectors.mjs";
import {pavementWeather,weatherCode} from "./sky-weather.mjs";
test("extra plants, terrain, lighting and weather are independent preview choices",()=>{
  const keys=["sectors","horizon","bank","cutface","foliage","mirror","shelf","grain","tips","asphalt","flank"];
  for(const name of ["damp","mist","shower"]){
    const q="?mode=split&ref=v9&woods=1&fields=1&weather="+name+"&"+keys.map(k=>k+"=1").join("&");
    const a=viewState(q,true);
    assert.equal(a.weather,name);
    assert.ok(keys.every(k=>a[k]));
    assert.deepEqual(viewState(viewURL(a),true),a);
    const b=viewState(q,false);
    assert.equal(b.weather,"");
    assert.ok(keys.every(k=>!b[k]));
  }
  assert.equal(weatherCode("unexpected"),0);
  assert.equal(viewState("?weather=unknown",true).weather,"");
  assert.match(pavementWeather,/bool paint=slot==6;/);
  assert.match(pavementWeather,/bool asphalt=slot==2\|\|slot==11;/);
  assert.doesNotMatch(pavementWeather,/slot==3\b/);
});

test("sector packets require compatible frames, byte stride, clearances and owners",()=>{
  const meta={id:"bceeb93f22d4a11d",frame:"abc"};
  const section={name:"c",total:2,data:{size:72},cells:[[-2,-3,2]]};
  const doc={version:1,parent:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    clearance:{to_existing:.25,among_proposals:.17},frame:"abc",sections:[section],total:2};
  checkSectors(doc,meta);
  for(const delta of [{frame:"bad"},{total:3},{clearance:{to_existing:.13,among_proposals:1}},
      {sections:[{...section,data:{size:70}}]},{sections:[{...section,cells:[[1,1,3]]}]},
      {sections:[section,section],total:4}]){
    assert.throws(()=>checkSectors({...doc,...delta},meta));
  }
});

test("rain plays only in showers, and a paused phase of zero survives a copy",()=>{
  for(const phase of ["","&phase=0","&phase=21"]){
    const view=viewState("?mode=after&rain=1&weather=shower"+phase,true);
    assert.equal(view.rain,true);
    assert.equal(view.animate,!phase);
    assert.deepEqual(viewState(viewURL(view),true),view);
  }
  assert.equal(viewState("?rain=1&weather=damp",true).rain,false);
  assert.equal(viewState("?rain=1&weather=shower",false).rain,false);
});

test("road detail and the second material tests leave archive strings alone",()=>{
  for(const key of ["cutFaceFine(","asphaltDetail(","skyFlank("]){
    assert.ok(groundFragment.includes(key));
    assert.ok(!control.groundFragment.includes(key));
  }
  assert.ok(plantFragment.includes("foliageWarm("));
  assert.ok(!control.plantFragment.includes("foliageWarm("));
  assert.ok(groundFragment.indexOf("rgb=asphaltDetail(")<groundFragment.indexOf("rgb*=brightness"));
});
