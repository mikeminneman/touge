import {test} from "node:test";
import {stops} from "./drive-check.mjs";
import assert from "node:assert/strict";
import {readings,comparisons,selectBuild,tasks,points,trace} from "./morning.mjs";

const build=(number,installed=false,shot=false)=>({
  number,installed,features:[],size:6000,triangles:1200,trees:80,plants:16,
  captures:shot?{start:"Nagao start"}:{}, collision:"a".repeat(64)
});
const record=builds=>({checked:"2026-12-29T05:26-05:00",builds});

test("a later candidate must not replace the installation or borrow its photo",()=>{
  const log=record([build(1,false,true),build(2,true),build(3,false,true)]);
  const {row,prior,frame,info}=selectBuild(log);
  assert.equal(row.number,2);
  assert.equal(info.latest,3);
  assert.equal(frame,null);
  assert.equal(prior.number,1);
  log.builds[1].installed=false;
  const archive=selectBuild(log);
  assert.equal(archive.info.matched,null);
  assert.equal(archive.frame.number,3);
  assert.equal(archive.prior.number,1);
});

test("an ambiguous or invalid installation has no checklist",()=>{
  for (const h of [null,record([]),record([build(1,true),build(2,true)]),record([build(2),build(1)])])
    assert.throws(()=>selectBuild(h));
});

test("route points use guide metres and the recorded profile",()=>{
  const sample=(m,h)=>[m*.98,0,0,h,0,0,0,m];
  const model={project:"skyline",guide:"skylines",path:[sample(0,0),sample(1000,100),sample(14000,-50)]};
  const {path,marks}=trace(model);
  assert.match(path,/^M0.00,/);
  assert.equal(marks.length,6);
  assert.ok(Math.abs(marks[0][0]-250/14)<1e-6);
  assert.ok(marks[1][1]<marks[0][1]);
  for(const bad of [{...model,guide:"other"},{...model,path:model.path.slice(0,2)},{...model,path:[sample(0,0),sample(2,0),sample(1,0),sample(14000,0)]}])
    assert.throws(()=>trace(bad));
});

test("a drive log supplies only the six results for the selected build",()=>{
  const saved=JSON.stringify([{guide_m:710,result:"flag",notes:"private"},{guide_m:7495,result:"pass"},{guide_m:12857,result:"pass"}]);
  const row=build(41,true,true);
  row.features=["Toll warning","62 red panels","Warm bands (extended)"];
  const rows=tasks(saved,row);
  assert.equal(rows.length,points.length);
  assert.equal(rows[1].result,"flag");
  assert.equal(rows.filter(r=>r.result).length,2);
  assert.ok(rows.every(r=>r.scene.includes("&vs=41&") && r.log.endsWith("build=41&m="+r.m)));
  assert.ok(!JSON.stringify(rows).includes("private"));
  assert.match(rows.at(-1).text,/lettering/);
  assert.match(rows[4].text,/red markings/);
  assert.doesNotMatch(tasks(null,build(2)).at(-1).text,/lettering/);
  assert.doesNotMatch(tasks(null,build(2))[4].text,/red markings/);
});

function chain(){
  const one=build(10,false,true),two=build(12,false,true),three=build(13,true,true);
  two.features=["Muted white lines"];
  two.control={check:"paint",number:10};
  three.features=[...two.features,"Grove colour trial"];
  three.control={check:"ridge",number:12};
  return record([one,build(11,false,true),two,three]);
}

test("each pigment opens its registered pair without switching log",()=>{
  const h=chain();
  assert.deepEqual(comparisons(h).map(x=>x.href),[
    "drive-check.html?build=13&m=250&check=paint&left=10&right=12",
    "drive-check.html?build=13&m=250&check=ridge&left=12&right=13"
  ]);
  h.builds[3].installed=false;
  h.builds[2].installed=true;
  assert.deepEqual(comparisons(h).map(x=>x.check),["paint"]);
});

test("missing photographs, missing links or an unrelated change cannot substitute a control",()=>{
  const h=chain();
  h.builds[2].captures={};
  assert.deepEqual(comparisons(h),[]);
  for(const change of [{control:null},{control:{check:"ridge",number:13}},
    {control:{check:"ridge",number:7}},{trees:95},{features:["Grove colour trial","Other"]}]){
    const copy=chain();
    Object.assign(copy.builds[3],change);
    assert.deepEqual(comparisons(copy),[]);
  }
  const earlier=chain();
  earlier.builds[0].captures={};
  assert.deepEqual(comparisons(earlier).map(x=>x.check),["ridge"]);
});

test("every card opens the named stop in the notebook",()=>{
  for (const [m,name] of points){
    const stop=stops.find(r=>r[0]===m);
    assert.equal(stop?.[1],m===250?"Nagao":name);
  }
});

test("the morning comparison keeps asphalt beside the actual paint or ridge sample",()=>{
  const paint=(v,weak=0)=>({lines:[{faint:weak},{value:v},{},{value:66}]});
  const ridge=(brightness,green)=>[{brightness,green},{brightness:70}];
  assert.deepEqual(readings("paint",[paint(225),paint(220)]),["Centre white 225.0 → 220.0","Asphalt 66.0 → 66.0",""]);
  assert.match(readings("paint",[paint(225,1),paint(220)])[2],/Low contrast/);
  assert.deepEqual(readings("ridge",[ridge(85,9),ridge(82,6)]),
    ["Ridge brightness 85.0 → 82.0","Excess green 9.0 → 6.0","Road brightness 70.0 → 70.0"]);
  assert.throws(()=>readings("other",[]));
});

test("the drive card distinguishes timed distances from survey references between stops",()=>{
  const row={...build(43),features:["62 red panels"]};
  const clock=m=>new Map([[9948,9698.13],[12206,11947.4]]).get(m);
  const card=tasks(null,row,clock);
  assert.match(card[3].text,/9\.698 km timed \(guide 9,948 m\)/);
  assert.match(card[4].text,/11\.947 km timed \(guide 12,206 m\)/);
  assert.doesNotMatch(tasks(null,row)[3].text,/km timed/);
  assert.doesNotMatch(tasks(null,row,()=>null)[4].text,/km timed/);
  assert.doesNotMatch(tasks(null,build(42),clock)[4].text,/red markings/);
});
