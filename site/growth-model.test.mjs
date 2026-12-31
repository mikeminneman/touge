import {test} from "node:test";
import assert from "node:assert/strict";
import {length,viewState,viewURL,verify,roots,rootBounds,drive,packInfo,sideDistance,visibleRoot,showHabitat} from "./growth-model.mjs";
import {footprint,checkWoods,checkRidge,forestAtlas} from "./growth-woods.mjs";
import {surfacePlan} from "./growth-surface.mjs";
import {pavingPlan,validatePaving,checkLines} from "./growth-paving.mjs";
import {checkPalette,paletteInputs} from "./growth-botany.mjs";
import {crown,species} from "./growth-crown.mjs";
import {unpack,decodeBlock,parseDDS} from "./growth-assets.mjs";
import {selection,makeBins,plantShapes,authoringMesh} from "./growth-plants.mjs";
import {decisionRows} from "./growth-decisions.mjs";

function instance(index=0,kind=0){
 const a=new ArrayBuffer(36),d=new DataView(a);
 d.setFloat32(4,12,true);d.setInt16(18,32767,true);
 for(let k=0;k<5;k++)d.setUint16(20+2*k,15360,true);
 d.setUint8(30,index);d.setUint8(31,kind);
 return a;
}
const record={n:1,xy:[0,0],trees:false};
const camera={eye:[0,0,0],forward:[0,1,0],right:[1,0,0],up:[0,0,1],tx:1,ty:.56};

test("distance, framing and evidence filters can be linked",()=>{
 const state=viewState("?m=30000&yaw=222&pitch=-10&mode=after&shade=0&side=-2.5",true);
 assert.equal(state.m,length);
 assert.equal(state.yaw,180);
 assert.equal(state.shadows,false);
 assert.equal(state.lateral,-2.5);
 assert.equal(viewState("?mode=after",false).mode,"before");
 assert.equal(viewState("?mode=bare",false).mode,"bare");
 assert.equal(viewState("?mode=mistake",true).mode,"split");
 assert.equal(viewState("?m=nan",true).m,105);
 const query=viewURL({...state,filter:"soft",constraint:17});
 assert.equal(viewState(query,true).mode,"after");
 assert.equal(new URLSearchParams(query).get("decisions"),"soft");
 assert.throws(()=>verify({release:"4.196"}));
 assert.throws(()=>drive(new ArrayBuffer(144)));
});

test("negative grid coordinates, clipping and reach",()=>{
 const box=packInfo({xy:[-1,-2]});
 assert.equal(sideDistance(-128,-256,box),0);
 assert.equal(sideDistance(3,-124,box),5);
 assert.equal(visibleRoot(camera,5,10,0,1),true);
 assert.equal(visibleRoot(camera,-5,-10,0,1),false);
 assert.equal(visibleRoot(camera,5,10,20,1),false);
});

test("an unmoved eye reuses the instance stream until a new tile arrives",()=>{
 const a=roots(instance(),record,0),bounds=rootBounds(a);
 assert.equal(bounds.radii[0],Math.SQRT2);
 assert.equal(bounds.box[3],12-Math.SQRT2);
 assert.equal(bounds.box[6],12+Math.SQRT2);
 const group=makeBins(),tiles=[{data:a,bounds}];
 assert.equal(group.gather(camera,tiles,false,false,"pose/a"),1);
 const stamp=group.bins[0].version;
 assert.equal(group.gather(camera,tiles,false,false,"pose/a"),1);
 assert.equal(group.bins[0].version,stamp);
 assert.equal(group.gather(camera,[],false,false,"pose/b"),0);
 assert.equal(group.bins[0].version,stamp+1);
});

test("woodland contact is local and bounded even with repeated roots",()=>{
 const data=roots(instance(),record,0);
 const pixels=new Uint8Array(384*384);
 const layer=[{data,dist:0}];
 footprint(pixels,layer,0,12);
 assert.equal(pixels.some(Boolean),false);
 data[14]=1;
 footprint(pixels,layer,0,12);
 const peak=pixels[192*384+192];
 assert.ok(peak>=65&&peak<=74);
 assert.equal(pixels[198*384+192],0);
 const before=pixels.slice();
 footprint(pixels,layer,0,12);
 assert.deepEqual(pixels,before);
 pixels.fill(0);data[14]=2;
 footprint(pixels,layer,0,12);
 assert.ok(pixels[192*384+192]<peak);
});

test("experimental looks require explicit URL choices and registered fields",()=>{
 const normal=viewState("",true);
 assert.ok(normal.trees&&normal.air&&!normal.woods&&!normal.fields);
 const params="?fields=1&woods=1&paving=1&trees=0&air=0&botany=1";
 const active=viewState(params,true);
 assert.ok(!active.trees&&!active.air&&active.woods&&active.fields&&active.paving&&active.botany);
 assert.equal(normal.botany,false);
 assert.deepEqual(viewState(viewURL(active),true),active);
 assert.equal(viewState(params,false).fields,false);
 const meta={ticket:"pass",mesh:"base",frame:"datum"};
 const tile=xy=>({xy,size:256*256*3});
 const doc={...meta,cell:128,n:256,cells:[tile([-1,-1]),tile([0,-1]),tile([0,0])]};
 const map=surfacePlan(doc,meta,4096);
 assert.deepEqual(map.locations,[[0,0],[256,0],[0,256]]);
 const page=(x,y)=>map.page.slice(((y+128)*256+x+128)*2,((y+128)*256+x+129)*2);
 assert.deepEqual([...page(-1,-1)],[1,1]);
 assert.deepEqual([...page(0,-1)],[2,1]);
 assert.deepEqual([...page(0,0)],[1,2]);
 assert.deepEqual([...page(-1,0)],[0,0]);
 for(const diff of [{ticket:"old"},{frame:"moved"},{mesh:"other"},{n:128},{cell:127},
     {cells:[...doc.cells,tile([0,0])]},{cells:[tile([0,128])]},{cells:[tile([.5,0])]}]){
   assert.throws(()=>surfacePlan({...doc,...diff},meta,4096));
 }
 assert.throws(()=>surfacePlan(doc,meta,256));
 assert.throws(()=>checkWoods({frame:"old"},meta));
});

test("plaza masks are discrete, separate and pinned to the registered display",()=>{
 const meta={mesh:"stage",frame:"origin"};
 const area=(x,y)=>({origin:[x,y],size:[61,29],packet:{size:61*29}});
 const doc={...meta,cell:.1,areas:[area(-6,1),area(809,2011)]};
 assert.deepEqual(pavingPlan(doc,meta,2048),[[-6,1,61,29],[809,2011,61,29]]);
 validatePaving(new Uint8Array([0,128,255]));
 for(const invalid of [[0,255],[128,254],[0],[128,128],[0,128,1]]) {
   assert.throws(()=>validatePaving(new Uint8Array(invalid)));
 }
 for(const change of [{cell:.2},{mesh:"old"},{frame:"shift"},{areas:[doc.areas[0]]},
      {areas:[area(0,0),area(2,2)]},{areas:[area(0,0),area(NaN,900)]},
      {areas:[area(0,0),{...area(800,2000),packet:{size:61*30}}]}]){
   assert.throws(()=>pavingPlan({...doc,...change},meta,2048));
 }
 assert.throws(()=>pavingPlan(doc,meta,60));
});

test("a dark forest support map cannot be shifted, resized or sampled from another pass",()=>{
 const meta={mesh:"scene",frame:"origin"};
 const doc={...meta,cell:10,origin:[1600,-8000],size:[672,608],
   sentinel:"865ae72e63acf2cf539f81a348d9d606913bd073b9a48fa7b72f752c6b8bf0c7",
   shore:"af3ea2108e20c2f9d69efc380c85c2b8d31ec39ac32af68ed2849e4a1ed8fe1d",
   packet:{file:"f862cb1f976656ffd08c15b21c00328dc3bf52c995a6b4c7d1236e0338b548ed.bin",size:672*608*2}};
 checkWoods(doc,meta);
 for(const edit of [{cell:9},{origin:[1600,-7990]},{size:[608,672]},{sentinel:"alt"},
     {shore:"old"},{mesh:"old"},{frame:"wrong"},{packet:{...doc.packet,file:"stale.bin"}}]){
   assert.throws(()=>checkWoods({...doc,...edit},meta));
 }
});

test("analytic parking paint matches all surveyed white cells and leaves the blocked gap",()=>{
 const area={origin:[-1,0],size:[15,5]};
 const doc={areas:[null,area],lines:[[-.9,.25,-.5,.25],[0,.25,.4,.25]],halfWidth:.065};
 const bytes=new Uint8Array(75).fill(128);
 bytes.fill(255,31,35);bytes.fill(255,40,44);
 assert.equal(checkLines(doc,bytes),doc.lines);
 assert.equal(checkLines({areas:doc.areas},bytes),null);
 for(const edit of [{halfWidth:.15},{lines:[[-.9,.35,-.5,.35],doc.lines[1]]},
     {lines:[[-.9,.25,.4,.25],doc.lines[1]]},{lines:[doc.lines[0],doc.lines[0]]},
     {lines:[doc.lines[0],[0,.25,2,.25]]}]){
   assert.throws(()=>checkLines({...doc,...edit},bytes));
 }
 const extra=bytes.slice();
 extra[37]=255;
 assert.throws(()=>checkLines(doc,extra));
 bytes[32]=0;
 assert.throws(()=>checkLines(doc,bytes));
});

test("near ridge and east shore can share a texture without sharing registration or values",()=>{
 const meta={mesh:"scene",frame:"origin"};
 const doc={...meta,cell:3,origin:[2144,-8664],size:[672,608],
   packet:{file:"bff426f234c8fa1030b024b6c6bc38bcfa97ee4b6e2c5430b58eb623a5286304.bin",
     compressed:true,size:672*608*2}};
 checkRidge(doc,meta);
 for(const edit of [{cell:10},{origin:[2144,-8661]},{size:[608,672]},{mesh:"old"},
     {frame:"old"},{packet:{...doc.packet,file:"stale.bin"}}]){
   assert.throws(()=>checkRidge({...doc,...edit},meta));
 }
 const shore=Uint8Array.from({length:24},(_,i)=>i*9);
 const near=new Uint8Array(24);
 near.set([110,10,245,221],10);
 const baseline=forestAtlas(shore,null,4,3);
 const combined=forestAtlas(shore,near,4,3);
 for(let i=0;i<12;i++){
    assert.deepEqual([...combined.slice(4*i,4*i+4)],[shore[2*i],shore[2*i+1],near[2*i],near[2*i+1]]);
    assert.deepEqual([...baseline.slice(4*i,4*i+4)],[shore[2*i],shore[2*i+1],0,0]);
 }
 assert.throws(()=>forestAtlas(shore,near.subarray(2),4,3));
 near[4]=1;
 assert.throws(()=>forestAtlas(shore,near,4,3));
 const old=viewState("?woods=1&ridge=0",true);
 assert.equal(old.ridge,false);
 assert.equal(viewState(viewURL(old),true).ridge,false);
 assert.equal(viewState("?woods=1",true).ridge,true);
});

test("signed quaternion, exact transforms and compact range selector",()=>{
 const a=instance(24,1|(2<<2)),rec={...record,reach:205};
 assert.throws(()=>roots(a,rec,1));
 assert.throws(()=>roots(a,rec,1,true,[[80,120]]));
 const ranges=[[60,80],[80,120],[140,205]];
 const row=roots(a,rec,1,true,ranges);
 assert.deepEqual([...row],[0,12,0,0,0,0,0,1,1,1,1,1,1,24,1,2]);
 assert.equal(selection(camera,row,0,false,ranges),36);
 row[1]=204;
 assert.equal(selection(camera,row,0,false,ranges),38);
 row[1]=206;
 assert.equal(selection(camera,row,0,false,ranges),-1);
 assert.throws(()=>roots(a,rec,0,true,ranges));
 assert.throws(()=>roots(a,{...rec,reach:204},1,true,ranges));
});

test("reject stale, truncated, shifted and non-finite roots",()=>{
 assert.throws(()=>roots(instance().slice(0,35),record,0));
 assert.throws(()=>roots(instance(),{...record,xy:[-1,0]},0));
 assert.throws(()=>roots(instance(26),record,0));
 assert.throws(()=>roots(instance(10,2),record,0));
 for(const [at,wrong] of [[18,0],[20,31744],[22,32768],[24,0],[26,65535]]){
   const bytes=instance();
   new DataView(bytes).setUint16(at,wrong,true);
   assert.throws(()=>roots(bytes,record,0));
 }
});

test("the nearest grass and trees stay in distinct bins after moving",()=>{
 const a=roots(instance(0),record,0),b=roots(instance(15,2),{...record,trees:true},0);
 assert.equal(selection(camera,a,0),0);
 assert.equal(selection(camera,b,0),33);
 a[1]=80;b[1]=184;
 assert.equal(selection(camera,a,0),2);
 assert.equal(selection(camera,b,0),35);
 const bins=makeBins();
 assert.equal(bins.gather(camera,Array.from({length:140},()=>({data:b})),false),140);
 assert.equal(bins.bins[35].count,140);
 assert.equal(bins.gather(camera,[{data:a}],false),1);
 assert.equal(bins.bins[35].count,0);
 assert.equal(bins.bins[2].count,1);
});

test("centimetre model positions, leaves folded through actual depth",()=>{
 const native={pos:[[100,200,300]],uv:[[.3,.5]],indices:[0]};
 assert.deepEqual(authoringMesh(native).vertices,[1,2,3,.3,.5,1]);
 const groups=plantShapes([]);
 assert.equal(groups.length,4);
 for(const g of groups){
   assert.equal(g.length,3);
   assert.ok(g[0].indices.length>g[2].indices.length);
   for(const mesh of g){
     assert.ok(mesh.indices.every(i=>i>=0&&i<mesh.vertices.length/6));
     for(let k=0;k<3;k++){
       const p=mesh.vertices.filter((_,i)=>i%6===k);
       assert.ok(Math.max(...p)-Math.min(...p)>.15);
     }
   }
 }
});

test("terrain merges preserve material, order and shared corners",()=>{
 const rec={parts:[[2,3,3,0,0,0,128,1,2],[6,3,3,127,0,0,130,1,2]]};
 const raw=new ArrayBuffer(192),data=new Uint8Array(raw);
 for(let i=0;i<2;i++){
   for(let k=0;k<3;k++)data[i*96+k*28+15]=i===0?2:6;
   new Uint32Array(raw,96*i+84,3).set([2,0,1]);
 }
 const result=unpack(raw,rec);
 assert.deepEqual([...result.indices],[2,0,1,5,3,4]);
 assert.equal(result.parts[1].box[2],127);
 assert.throws(()=>unpack(raw.slice(0,96),rec));
 data[15]=5;
 assert.throws(()=>unpack(raw,rec));
 data[15]=2;data[84]=3;
 assert.throws(()=>unpack(raw,rec));
});

test("complete BC1 and BC3 mip chains and software decode",()=>{
 for(const masked of [false,true]){
   const raw=new ArrayBuffer(128+3*(masked?16:8));
   const header=new DataView(raw);
   for(const [i,v] of [[0,0x20534444],[12,4],[16,4],[28,3],[84,masked?0x35545844:0x31545844]])
     header.setUint32(i,v,true);
   const d=parseDDS(raw);
   assert.deepEqual(d.levels.map(l=>l.n),[4,2,1]);
   assert.equal(d.masked,masked);
   for(const {bytes,n} of d.levels){
     bytes[masked?9:1]=0xf8;
     if(masked)bytes[0]=200;
     assert.deepEqual([...decodeBlock(bytes,n,masked).slice(0,4)],[255,0,0,masked?200:255]);
   }
   assert.throws(()=>parseDDS(raw.slice(0,-1)));
   header.setUint32(28,2,true);
   assert.throws(()=>parseDDS(raw));
 }
});

test("survey display rejects misregistration and wrong labels",()=>{
 const r=new ArrayBuffer(16),doc={constraints:["","edge"]};
 assert.equal(decisionRows(r,record,doc),r);
 for(const [k,v] of [[12,14],[13,2],[15,2]]){
   const altered=r.slice();
   new DataView(altered).setUint8(k,v);
   assert.throws(()=>decisionRows(altered,record,doc));
 }
 assert.throws(()=>decisionRows(r,{...record,xy:[-1,0]},doc));
});

test("botanical colour preserves every mip's BC3 alpha endpoints and selectors",()=>{
 const bytes=new ArrayBuffer(128+3*16);
 const dv=new DataView(bytes);
 for(const [i,v] of [[0,0x20534444],[12,4],[16,4],[28,3],[84,0x35545844]])
    dv.setUint32(i,v,true);
 const next=bytes.slice(0);
 new Uint8Array(next)[143]=77;
 checkPalette(bytes,next);
 assert.throws(()=>checkPalette(bytes,bytes));
 for(let mip=0;mip<3;mip++)for(let offset=0;offset<8;offset++){
   const changed=next.slice(0);
   new Uint8Array(changed)[128+16*mip+offset]=5;
   assert.throws(()=>checkPalette(bytes,changed),/coverage/);
 }
 const info=(a,b)=>({mesh:"stage",frame:"base",textures:{color:{file:a,size:176}},
   hedges:{maps:{color:{file:b,size:176}}}});
 const original=info("grass.dds","hedge.dds");
 const doc={source:["grass.dds","hedge.dds"],...info(
   "2f00480411bd3380a8d1c7a2696338e37b58a275b77168f3f7088487b1fc7770.dds",
   "795eccccb186579eacd6f6c961bb1336d151481fc7d0cdcf47588f8b8699f9e4.dds")};
 assert.equal(paletteInputs(doc,original).next.length,2);
 assert.throws(()=>paletteInputs({...doc,source:doc.source.slice().reverse()},original));
 assert.throws(()=>paletteInputs({...doc,mesh:"old"},original));
});

test("a summit exception requires a loaded opt-in and never changes baseline modes",()=>{
 const key="?habitat=thickets&mode=";
 for(const mode of ["before","bare","after","split"]){
   assert.equal(showHabitat(viewState("?mode="+mode,true,true)),false);
   assert.equal(showHabitat(viewState(key+mode,true,false)),false);
   const state=viewState(key+mode,true,true);
   const expected=mode==="after"||mode==="split";
   assert.equal(showHabitat(state),expected);
   assert.equal(viewURL(state).includes("habitat=thickets"),expected);
   assert.equal(showHabitat({...state,mode:"before"}),false);
   assert.equal(showHabitat({...state,mode:"bare"}),false);
 }
});

test("mats bind independently and share no cull indices with the habitat study",()=>{
 const ranges=[[70,105]],rec={...record,reach:105};
 for(const id of [26,27,28]){
   const bytes=instance(id);
   assert.throws(()=>roots(bytes,rec,1,true,ranges));
   const row=roots(bytes,rec,1,false,ranges,true,3);
   assert.equal(row[15],3);
   assert.equal(selection(camera,row,0,false,[[],[],[],[70,105]]),42+3*(id-26));
   row[1]=106;
   assert.equal(selection(camera,row,0,false,[[],[],[],[70,105]]),-1);
 }
});

test("every procedural scaffold fits its registered cylinder and retains its seed",()=>{
 for(const i of [10,11,15,17]){
   for(const seed of [.17,.93]){
     const shape=species(i,seed);
     const levels=[0,1,2].map(lod=>crown(shape,lod));
     assert.deepEqual(levels[1],crown(shape,1));
     assert.ok(levels[0].indices.length>levels[1].indices.length);
     assert.ok(levels[1].indices.length>levels[2].indices.length);
     for(const {vertices,indices} of levels){
       assert.ok(indices.every(k=>k>=0&&k<vertices.length/6));
       for(let j=0;j<vertices.length;j+=6){
         const [x,y,z,u,v,tint]=vertices.slice(j,j+6);
         assert.ok(Math.hypot(x,y)<=1+1e-7&&z<=1&&z>=-.007);
         assert.ok(u>0&&u<1&&v>0&&v<1&&tint>0);
       }
     }
   }
 }
});
