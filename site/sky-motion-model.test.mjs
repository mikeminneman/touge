import test from "node:test";
import assert from "node:assert/strict";
import {deflateRawSync} from "node:zlib";
import {clips,luminance,repeatMismatch,scenes,scoreClip,splitMismatch,temporal,verifyPair} from "./sky-motion-model.mjs";
import {plan,combine,csv,html} from "../scripts/sky_motion.mjs";

const first=clips()[0].poses[0];
test("matched driving clips are centred on timed metres and phase",()=>{
  assert.deepEqual(clips().map(c=>c.centre),[4800,5700,11250,3430]);
  const [c]=clips({section:"A",fps:20,speed:72,phase:0,advance:true});
  assert.equal(c.poses[3].m,c.centre-1);
  assert.equal(c.poses[4].phase,0);
  assert.ok(Math.abs(c.poses[3].phase-63.95)<1e-10);
  assert.ok(Math.abs(c.poses[5].phase-.05)<1e-10);
  assert.equal(clips({at:[5700],phase:64})[0].poses[1].phase,0);
  assert.ok(clips({preset:"survey"}).some(c=>c.centre===6410));
  assert.ok(clips({section:"F"}).every(c=>c.centre>=11300));
  for(const bad of [{at:[0]},{at:[13596]},{at:[100,100]},{at:[NaN]},{frames:4},{section:"Z"},
    {at:[3430],section:"B"},{fps:0},{phase:66},{speed:NaN},{yaw:181},{preset:"survey",frames:41}]){
    assert.throws(()=>clips(bad));
  }
});
test("scene union and expanded inputs differ only in declared settings or their dependencies",()=>{
  const base="leaf=1&weather=shower&rain=1&sun=low&wind=.4";
  const basePlan=scenes({base,variant:"feather=1&wetTips=1"},first);
  const full=scenes({base,candidate:base+"&feather=1&wetTips=1"},first);
  assert.deepEqual(basePlan,full);
  assert.deepEqual(full.changes.sort(),["feather","understory","wetTips"]);
  assert.equal(full.control.state.animate,false);
  assert.equal(full.trial.state.ref,"v9");
  const flags=scenes({candidate:"small=1&aggregate=1&tips=1&round=1&hakone=1"},first).trial.state;
  for(const k of ["small","grain","cutface","fields","asphalt","flank","woods","foliage","sectors"])assert.ok(flags[k],k);
  assert.deepEqual(scenes({base,candidate:base},first).changes,[]);
  for(const variant of ["foo=1","wetTip=1","hack=1","pitch=3","mode=split","phase=1","width=985","ref=base",
    "leaf=1&leaf=0","wind=2","rain=1","feather=3","mirror=1","tips=1&foliage=0","horizon=1&horizon3=1",
    "shelf=1&ridge=0","small=1&cutface=0","blades=1&fineTufts=1","filter=all","constructor=1"]){
    assert.throws(()=>scenes({variant},first),variant);
  }
  assert.throws(()=>scenes({variant:"leaf=1",candidate:""},first));
});
test("dry plan does not start a browser, and confines names to local subfolders",()=>{
  const args=["--plan","--variant","sun=low","--at","4800,11250","--frames","5"];
  const run=plan(["--name","first",...args]);
  assert.equal(run.plan,true);assert.equal(run.clips.length,2);
  for(const name of ["..","D:\\tmp","x/y","con","NUL","lpt9","a.b"])assert.throws(()=>plan(["--name",name,...args]));
});
test("distributed runs span all six sections, retain reviewed centres and expand live scene names",()=>{
  const run=plan(["--plan","--name","full","--base","scene=v9","--candidate","scene=shower&canopy=1",
    "--preset","route","--phase","14","--advance"]);
  assert.equal(run.clips.length,72);
  assert.equal(run.trial.state.canopy,true);
  assert.ok(run.trial.state.rain&&run.trial.state.cycle&&!run.control.state.rain);
  assert.equal(run.clips[5].poses[4].phase,14);
  const centres=run.clips.map(c=>c.centre);
  assert.ok(centres.every((m,i)=>!i||m>centres[i-1]&&m-centres[i-1]<315));
  assert.ok(clips({preset:"survey"}).every(c=>centres.includes(c.centre)));
  assert.deepEqual([..."ABCDEF"].flatMap(section=>clips({preset:"route",section})),run.clips.map(c=>
    ({...c,poses:c.poses.map(p=>({...p,phase:0}))})));
  assert.throws(()=>scenes({candidate:"scene=unknown"},first));
  assert.throws(()=>scenes({variant:"scene=v9"},first));
  assert.throws(()=>scenes({candidate:"scene=v9&scene=mist"},first));
});
test("raw GL rows are flipped once and thin edges survive the odd 2×2 footprint",()=>{
  const rgba=Uint8Array.from([10,20,30,40,50,60,70,80,90].flatMap(x=>[x,x,x,255]));
  assert.deepEqual(Array.from(luminance(rgba,3,3)),[60,75,15,30]);
  assert.throws(()=>luminance(new Uint8Array(20),5,1),/Blank/);
  assert.throws(()=>temporal([1],[1],1,1));
});
test("active split agrees up to the exact odd-pixel cut, catches bleed on either side",()=>{
  const w=5,h=4,a=new Uint8Array(w*h*4),b=a.slice().fill(20),wipe=b.slice();
  for(let j=0;j<h;j++)wipe.fill(0,j*w*4,(j*w+3)*4);
  assert.deepEqual(splitMismatch(a,b,wipe,w,h),{left:0,right:0,max:0});
  wipe[2*4+2]=4;wipe[3*4]=0;
  assert.deepEqual(splitMismatch(a,b,wipe,w,h),{left:1,right:1,max:20});
});
test("the first unstable pixel uses top-left coordinates and records all channels plus peak delta",()=>{
  const a=new Uint8Array(2*3*4),b=a.slice();
  b[1]=193;
  b[23]=1;
  const r=repeatMismatch(a,b,2,3);
  assert.equal(r.count,2);assert.equal(r.max,193);
  assert.deepEqual(r.first,{x:1,y:0,glY:2,from:[0,0,0,0],to:[0,0,0,1]});
  assert.deepEqual(r.worst,{x:0,y:2,glY:0,from:[0,0,0,0],to:[0,193,0,0]});
  assert.deepEqual(repeatMismatch(a,a,2,3),{count:0,max:0,first:null,worst:null});
  assert.throws(()=>repeatMismatch(a,b,2,2));
});
const run=plan(["--name","unit","--at","5700","--frames","9","--variant","sun=low"]);
function frames(){
  return run.clips[0].poses.map(({m,phase},i)=>({
    m,phase,guide:m+39,w:32,h:18,projection:[m,2,3,1,0,0,0,1,0,0,0,1,.8,.45],
    cells:"tiles",pending:0,blocked:false,calls:7,triangles:70,plants:[2,5],lods:[[1,1,0],[3,1,1]],cpu:1,gpu:null,
    luma:new Uint8Array(16*9).fill(20+i),jpeg:"small",instability:0,split:i===4?{left:0,right:0}:null,
    retries:0,rawSha:"test",repeatSha:"test"}));
}
test("camera, packets and finished draw pair are required",()=>{
  const [a]=frames();
  for(const change of [{m:9},{phase:1},{guide:2},{w:898},{h:534},{projection:Array(14).fill(0)},
    {projection:[]},{cpu:NaN},{gpu:Infinity},{cells:"other"},{pending:1},{blocked:true},{glError:1282}]){
    assert.throws(()=>verifyPair(a,{...a,...change}));
  }
});
test("the residual rejects common movement and constant treatment offsets",()=>{
  const a=frames(),b=frames();
  for(const row of b)row.luma=row.luma.map(x=>x+25);
  const rows=scoreClip(a,b);
  assert.ok(rows.every(r=>!r.flags.length));
  assert.equal(rows[3].candidate.mean,1);
  assert.equal(rows[3].effect.mean,0);
  b[3].luma.fill(100);a[3].luma.fill(75);
  const shared=scoreClip(a,b)[3];
  assert.ok(shared.flags.includes("base jump"));
  assert.equal(shared.effect.mean,0);
});
test("a local one-frame failure is detected, attributed to a tile and paired with its LOD change",()=>{
  const a=frames(),b=frames();
  b[3].luma[37]=255;b[3].lods[1][1]=800;
  const rows=scoreClip(a,b);
  assert.deepEqual(rows[3].peak,{col:5,row:2,excess:232});
  assert.ok(rows[3].flags.includes("local effect"));
  assert.ok(rows[3].flags.includes("LOD count step"));
  assert.ok(rows[4].flags.includes("effect reversal"));
  a[4].projection[4]=b[4].projection[4]=.02;
  assert.ok(scoreClip(a,b)[4].flags.includes("camera curvature"));
});
test("contact sheet is bounded and the receipt excludes images and pixel arrays",()=>{
  const side=()=>({registration:{id:"same"},samples:[{results:frames()}]});
  const a=side(),b=side();
  b.samples[0].results[3].retries=2;
  b.samples[0].results[6].instability=1;
  b.samples[0].results[4].split.left=1;
  const {sheets,...r}=combine(run,a,b);
  assert.equal(r.summary.trial.n,7);assert.equal(r.summary.trial.gpu,null);
  assert.equal(r.faults.length,2);
  assert.ok(sheets.length<=6);
  assert.ok(!JSON.stringify(r.captures).includes('"luma"'));
  assert.ok(!JSON.stringify(r.captures).includes('"jpeg"'));
  const lines=csv(r.captures).trim().split("\r\n");
  assert.equal(lines.length,19);
  assert.ok(lines.every(row=>row.split(",").length===lines[0].split(",").length));
  const body=html({...run,...r,name:"<script>"});
  assert.ok(!body.includes("<script>"));assert.ok(body.includes("Invalid comparison"));
  assert.throws(()=>combine(run,side(),{...side(),registration:{id:"new"}}));
});
test("identical scenes must have the same complete framebuffer digest",()=>{
  const a={registration:{},samples:[{results:frames()}]},b=structuredClone(a);
  b.samples[0].results[8].rawSha="different";
  assert.match(combine({...run,changes:[]},a,b).faults[0],/identical/);
});
test("a recovered third draw cannot erase an unstable first repeat, and a hash mismatch fails independently",()=>{
  const a={registration:{},samples:[{results:frames()}]},b=structuredClone(a);
  const row=b.samples[0].results[0];
  row.instability=1;row.repeatSha="other";row.version=81;
  row.forensics={mismatch:{first:{x:20,y:8},max:1},thirdSha:row.rawSha,thirdVsInitial:{count:0},thirdVsRepeat:{count:1}};
  b.samples[0].results[1].repeatSha="different";
  const r=combine(run,a,b);
  assert.equal(r.faults.length,2);
  assert.match(csv(r.captures),/,81,20,8,1,0,1,/);
});
function settledSides(){
  const a={registration:{},samples:[{results:frames()}]};
  for(const row of a.samples[0].results){
    row.settledSha=row.repeatSha;
    row.settledInstability=0;
    row.settledSplit=structuredClone(row.split);
  }
  return [a,structuredClone(a)];
}
test("settled mode keeps a cold discrepancy as a hard failure even when B equals C",()=>{
  const args=["--name","check","--variant","leaf=1","--plan","--settled"];
  assert.equal(plan(args).settled,true);
  assert.throws(()=>plan([...args,"--debug"]));
  const [a,b]=settledSides();
  const measured=b.samples[0].results[0];
  measured.rawSha="initial";
  measured.instability=1;
  const result=combine({...run,settled:true},a,b);
  assert.equal(result.faults.length,1);
  assert.deepEqual(result.verification.cold,{checked:18,failed:1});
  assert.deepEqual(result.verification.settled,{checked:18,failed:0});
  assert.deepEqual(result.verification.settledSplit,{checked:2,failed:0});
  assert.match(html({...run,...result,settled:true}),/Settled B→C 0 \/ 18/);
});
test("a discrepancy appearing only after B is reported, including independent split and hash failures",()=>{
  const [a,b]=settledSides(),rows=b.samples[0].results;
  rows[1].settledInstability=1;
  rows[1].forensics={mismatch:{first:null,max:0},thirdVsRepeat:{first:{x:21,y:19},max:9,count:1},thirdVsInitial:{count:1}};
  rows[4].settledSplit.left=1;
  rows[6].settledSha="different";
  const result=combine({...run,settled:true,changes:[]},a,b);
  assert.deepEqual(result.verification.cold,{checked:18,failed:0});
  assert.deepEqual(result.verification.settled,{checked:18,failed:2});
  assert.equal(result.verification.identicalSettled.failed,1);
  assert.equal(result.verification.settledSplit.failed,1);
  assert.equal(result.verification.split.failed,0);
  assert.equal(result.faults.length,4);
  assert.match(csv(result.captures),/,21,19,9\r\n/);
});
test("missing settled reads cannot be reported as clean",()=>{
  const [a,b]=settledSides();
  delete a.samples[0].results[2].settledSha;
  delete a.samples[0].results[4].settledSplit;
  const result=combine({...run,settled:true},a,b);
  assert.equal(result.verification.settled.failed,1);
  assert.equal(result.verification.settledSplit.failed,1);
});
test("sustained routes unpack only one clip at a time and reject unexpected plant-count changes",()=>{
  const a={registration:{},samples:[{results:frames()}]},b=structuredClone(a);
  for(const side of [a,b])for(const row of side.samples[0].results){
    row.packed=deflateRawSync(row.luma);
    delete row.luma;
  }
  b.samples[0].results[2].plants[0]++;
  const receipt=combine(run,a,b);
  assert.match(receipt.faults[0],/unrelated planting/);
  assert.ok(!JSON.stringify(receipt.captures).includes('"packed"'));
});

import {extendedCrowns,matchingPlants} from "./sky-motion-model.mjs";

test("only visible crowns newly inside the longer far range can change the counted plants",()=>{
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,1,0],up:[0,0,1],tx:1,ty:1};
  const data=new Float32Array(16*6);
  [1100,1101,2140,2141,1200,-1350].forEach((x,k)=>{data[k*16]=x;data[k*16+14]=2;});
  data[16*4+1]=1250;
  const compact={data,bounds:{radii:new Float64Array(6).fill(1)}};
  assert.equal(extendedCrowns(view,[compact]),2);
  data[30]=1;
  assert.throws(()=>extendedCrowns(view,[compact]));
  const base={plants:[4,2],lods:[[1,1,2],[1,0,1]],strata:[[0,1,3],[1,0,1]]};
  const trial={plants:[4,4],lods:[[1,1,2],[1,0,3]],strata:[[0,1,3],[1,0,3]],extraCrowns:2};
  assert.ok(matchingPlants(base,trial)&&matchingPlants(trial,base));
  assert.ok(!matchingPlants(base,{...trial,extraCrowns:1}));
  assert.ok(!matchingPlants(base,{...trial,lods:[[1,1,2],[0,1,3]]}));
  assert.ok(!matchingPlants(base,{...trial,strata:[[0,1,3],[0,1,3]]}));
  assert.throws(()=>matchingPlants(base,{...trial,extraCrowns:193}));
});
