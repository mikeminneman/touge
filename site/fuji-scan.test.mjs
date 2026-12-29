import test from "node:test";
import assert from "node:assert/strict";
import {hierarchy} from "../scripts/fuji_hits.mjs";
import {register,sampler} from "../scripts/fuji_scan.mjs";

test("two-sided nearest surface, parallel boundary and excluded endpoints",()=>{
  const vertices=[];
  for(const x of [15,5,-2])vertices.push(x,0,0, x,2,0, x,0,2);
  const hit=hierarchy(vertices,[0,1,2, 5,4,3, 6,7,8],3,1);
  assert.equal(hit([0,.5,.5],[1,0,0]),5);
  assert.equal(hit([0,.5,.5],[-1,0,0]),2);
  assert.equal(hit([0,2,0],[1,0,0]),5);
  assert.equal(hit([0,2,.01],[1,0,0]),Infinity);
  assert.equal(hit([0,.5,.5],[1,0,0],5),Infinity);
  assert.equal(hit([4.9,.5,.5],[1,0,0]),10.1);
});

test("invalid coordinates and faces fail before building the ray index",()=>{
  for(const faces of [[],[0,0],[0,-1,0],[0,1,0],[0,.5,0]])
    assert.throws(()=>hierarchy([0,0,0],faces,3));
  assert.throws(()=>hierarchy([0,NaN,0],[0,0,0],3));
  const hit=hierarchy([0,0,0],new Uint32Array(300),3,1);
  assert.equal(hit([0,0,1],[0,0,-1]),Infinity);
});

function fixture(){
  const digest="a".repeat(64);
  const shared={project:"skyline",surface:"visual",axes:"ENU",origin:[1,2,3],length:100,
    frame:"test",trees:[[1,2,3,10,3]],cover:[],
    hashes:{"road.npz":digest,"mesh.npz":digest,"tree-review.json":digest}};
  const meshes=["road","ground","touge_vista","touge_grove"].map(name=>({name,file:name+".bin"}));
  const scene={...shared,archive:42,meshes,sources:["fixture"],build:{trees:1}};
  const trees=Array.from({length:20},(_,i)=>[i,1,1,8,2]);
  const tracks={...shared,type:"trackside",previous:false,total:150,clockStart:25,pathRows:3,
    pathSha256:digest,native:{trees},earlier:{trees:trees.slice(0,9)}};
  return ["b42",scene,structuredClone(tracks),structuredClone({...tracks,previous:true}),
    [20674.427934839438,-70886.67185253251,3776]];
}

function supplement(){
  const [tag,s,a,b,target]=fixture();
  const hash="9".repeat(64),plans=["1","2","3"].map(k=>k.repeat(64));
  const trees=structuredClone(a.native.trees),extra=Array.from({length:4},(_,i)=>[20+i,1,1,9,2]);
  const sources=["observed high points"],sheets={survey:hash};
  Object.assign(s.hashes,{"stage.json":hash,report:hash});
  for(const j of [a,b]){
    Object.assign(j.native,{digest:plans[2],sha256:hash,credit:sources,trees:structuredClone([...trees,...extra])});
    Object.assign(j.earlier,{digest:plans[0],sha256:hash});
  }
  return [tag,s,a,b,target,{scheme:"skyline-fringe15-v1",index:hash,stage:hash,manifest:hash,
    preview:hash,report:hash,archive:tag,scanner:hash,low:hash,path:a.pathSha256,trees,extra,
    before:hash,after:hash,plans,files:plans.slice(),sources,sheets,registers:plans.slice(0,2)}];
}

test("24 trees require an explicit, matching registered extension",()=>{
  register(...supplement());
  assert.throws(()=>register(...supplement().slice(0,5)));
  assert.throws(()=>register(...fixture(),supplement()[5]));
  for(const alter of [
    p=>p.extra.pop(),p=>p.extra[0][1]+=.1,p=>p.trees[19][2]++,p=>p.low="0".repeat(64),
    p=>p.archive="b99",p=>p.report="bad",p=>p.path="d".repeat(64),
    p=>p.registers[1]=p.registers[0],p=>p.plans[2]=p.plans[0],
    p=>p.sources=[],p=>p.sheets={},p=>p.files.pop(),
  ]){
    const args=supplement();alter(args[5]);assert.throws(()=>register(...args));
  }
});

test("other builds must match the unplanted guide and use the projected GSI reference",()=>{
  register(...fixture());
  for(const mutate of [
    ([,s])=>s.archive++, ([,s])=>s.cover.push([1,2,3]), ([,s])=>s.axes="EUN",
    ([,s])=>s.meshes.pop(), ([,s])=>s.meshes.push(s.meshes[0]),
    ([,s])=>s.meshes[0].file="../road.bin", ([,s])=>s.frame="other",
    ([,,v])=>v.origin[2]+=.1, ([,,v])=>v.trees[0][2]++,
    ([,,v])=>v.hashes["road.npz"]="b".repeat(64),
    ([,,v,w])=>v.total=w.total=Infinity,
    ([,,v,w])=>v.native.trees[15][3]=w.native.trees[15][3]=0,
    ([,,,v])=>v.pathSha256="c".repeat(64), ([,,,v])=>v.clockStart++,
    ([,,,v])=>v.native.trees.pop(), ([,,,v])=>v.native.trees[5][0]++,
    ([,,,,g])=>g.reverse(), ([,,,,g])=>g[0]++, ([,,,,g])=>g[2]=3753.626,
  ]){
    const args=fixture();
    mutate(args);
    assert.throws(()=>register(...args),String(mutate));
  }
});

// An isolated sheet at 25 km. Its lowest angular row lies below 3,200 m,
// leaving 21 columns × 11 rows of high terrain.
const origin=[0,0,1000], summit=[25000,0,2776];
const eye={eye:[0,0,0],forward:[1,0,0],right:[0,-1,0],up:[0,0,1]};
const mock={peak:summit,surfaces:[],capHit:(_,d)=>25000/d[0]};
const plants=[[],[],[],[],[]];
const tree=[20,0,0,10,3];

test("a fringe interception can coincide with an existing obstruction",()=>{
  const run=groups=>sampler(mock,origin,summit,groups)(42,true,"centre",eye);
  const open=run(plants);
  assert.deepEqual(open.slice(0,9),[42,"N","centre","0.500000","0.00000",1,"clear",1,"clear"]);
  assert.deepEqual(open.slice(9,16),Array(7).fill(231));
  const fringe=run([[],[],[tree],[],[]]);
  assert.equal(fringe[8],"fringe_eleven");
  assert.deepEqual(fringe.slice(12,16),[231,231,0,0]);
  const both=run([[tree],[],[tree],[],[]]);
  assert.equal(both[8],"survey_tree");
  assert.deepEqual(both.slice(12,16),[0,0,0,0]);
  assert.equal(both[18],231);
  const extended=run([[],[],Array(15).fill(tree),[],[]]);
  assert.equal(extended[8],"fringe_fifteen");
  assert.equal(extended[18],231);
});

test("GSI point alone can falsely indicate an opening when lower terrain blocks the mesh peak",()=>{
  const ridge={layer:"ground",hit:(_,d)=>d[2]/d[0] < 2770/25000 ? 35 : Infinity};
  const sample=sampler({...mock,peak:[25000,0,2754],surfaces:[ridge]},origin,summit,plants);
  const row=sample(12,false,"centre",eye);
  assert.deepEqual(row.slice(6,12),["clear",1,"ground",231,231,0]);
  assert.equal(sample(12,false,"centre",{...eye,forward:[-1,0,0]}),undefined);
  const empty=sampler({...mock,capHit:()=>Infinity},origin,summit,plants);
  assert.throws(()=>empty(0,false,"centre",eye),/Insufficient/);
});

test("lens clipping preserves the isolated denominator and follows the lens width",()=>{
  const sample=sampler(mock,origin,summit,plants);
  const a=40*Math.PI/180, c=Math.cos(a), s=Math.sin(a);
  const row=sample(0,false,"centre",{...eye,forward:[c,s,0],right:[s,-c,0]});
  assert.equal(row[9],231);
  assert.ok(row[10]>0 && row[10]<row[9]);
  assert.equal(row[14],row[10]);
  assert.equal(row[15],0);
  const low=sampler(mock,origin,[25000,0,1000],plants);
  assert.throws(()=>low(0,false,"centre",eye),/elevation range/);
});
