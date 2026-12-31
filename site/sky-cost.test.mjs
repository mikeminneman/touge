import test from "node:test";
import assert from "node:assert/strict";
import {evaluate,orders,plan,summarize,verifyDraws} from "../scripts/sky_cost.mjs";

const args=["--name","wire-a","--base","scene=v9","--variant","wire=1","--at","3995,13550","--rounds","8","--yaw","31","--plan"];
const withValue=(k,v)=>args.map((x,i)=>i&&args[i-1]===k?v:x);
function block(order,cost=.5,step=.03){
  // Absolute GPU cost drifts linearly, the centred A/B estimate cancels that drift.
  return {order,draws:[...order].map((side,i)=>({side,cpu:0,gpu:4+i*step+(side==="B"?cost:0)}))};
}
function pose(m,i,quads){
  const a={width:982,height:552,triangles:450000,plants:[271,2401],lods:[[27,200,44],[50,100,2251]],
    guide:m+1,lighting:true,origin:[1,2,3],version:13,cells:"same",projection:[0,1,2],calls:210};
  const b={...a,wireQuads:quads,triangles:a.triangles+quads*2,calls:a.calls+Number(!!quads)};
  const zero=()=>({changed:0,above1:0,peak:0,mean:0});
  const visible=()=>quads?{changed:80,above1:51,peak:8,mean:.002}:zero();
  return {m,registration:{id:"test"},stats:{A:a,B:b},snapshot:{A:{drift:zero()},B:{drift:zero()}},
    blocks:orders(8,i).map(order=>block(order)),before:visible(),after:visible()};
}

test("cost plan expands the same live scene, fixes camera and activates exactly one material",()=>{
  const run=plan(args);
  assert.equal(run.initial,"B");
  assert.equal(run.key,"wire");
  assert.equal(run.plan,true);
  assert.deepEqual(run.trial.state,{...run.control.state,wire:true});
  assert.equal(run.control.state.phase,7);
  assert.equal(run.control.state.yaw,31);
  assert.equal(run.control.state.pitch,-7);
  assert.equal(run.control.state.resolution,982);
  const reverse=plan(["--name","wet","--base","scene=storm&wire=1","--variant","wire=0","--at","3995"]);
  assert.equal(reverse.initial,"A");
  assert.deepEqual(reverse.trial.state,{...reverse.control.state,wire:false});
  const other=plan(withValue("--variant","leaf=1"));
  assert.equal(other.key,"leaf");
});

test("rejects aliases, scene edits, changed placement options, inactive dependencies and invalid timing plans",()=>{
  for(const bad of ["","mode=before","wire=0","wire=yes","wire=1&leaf=1","wire=1&wire=1","wire=1&yaw=2","scene=tour",
    "plants=1","trim=1","sectors=1","tips=1","aggregate=1","runoff=1","horizonCache=1","sprays=1","m=17"]){
    assert.throws(()=>plan(withValue("--variant",bad)),bad);
  }
  for(const [k,v] of [["--at",""],["--at",","],["--at","1,1"],["--at","-1"],["--at","13597"],
    ["--rounds","9"],["--rounds","0"],["--rounds","128"],["--name","../file"],["--name","com1"],
    ["--pitch","-49"],["--phase","0/0"],["--yaw","190"],["--speed","151"]]){
    assert.throws(()=>plan(args.includes(k)?withValue(k,v):[...args,k,v]),k+" "+v);
  }
});

test("ABBA and BAAB timing separates activation cost from linear timing drift and order",()=>{
  assert.deepEqual(orders(4,0),["ABBA","BAAB","ABBA","BAAB"]);
  assert.deepEqual(orders(2,1),["BAAB","ABBA"]);
  const blocks=orders(8).map(o=>block(o,-.23));
  const out=summarize(blocks);
  assert.equal(out.control.n,16);
  assert.equal(out.trial.n,16);
  assert.equal(out.paired.n,8);
  for(const result of [out.paired,out.ABBA,out.BAAB])assert.ok(Math.abs(result.median+.23)<1e-9);
  assert.equal(summarize(blocks,"cpu").control.median,0);
  assert.throws(()=>summarize(blocks.slice(1)),/Unbalanced/);
  blocks[0].draws[1].gpu=0;
  assert.throws(()=>summarize(blocks),/timer/);
  blocks[0].draws[1].side="A";
  assert.throws(()=>summarize(blocks),/block/);
});

test("any deployment, placement, pose, cull or geometry drift fails closed",()=>{
  const {A,B}=pose(3995,0,42).stats;
  verifyDraws(A,B,"wire");
  for(const key of ["plants","lods","version","guide","origin","cells","projection","lighting","triangles","horizonTriangles"]){
    assert.throws(()=>verifyDraws(A,{...B,[key]:-1},"wire"),key);
  }
  assert.throws(()=>verifyDraws(A,B,"leaf"),/wire/);
  verifyDraws(A,{...A,mirror:"traced",triangles:A.triangles+21,mirrorTriangles:21},"mirror");
  assert.throws(()=>verifyDraws(A,{...A,mirror:"traced",triangles:A.triangles+21,mirrorTriangles:21},"leaf"),/wet/);
});

test("exposure groups keep empty controls distinct and alert on any drift",()=>{
  const run=plan(args);
  const rows=[pose(3995,0,400),pose(13550,1,0)];
  const first=evaluate(run,rows);
  assert.deepEqual(first.faults,[]);
  assert.deepEqual(first.notes,[]);
  assert.equal(first.summary.empty.gpu.control.n,16);
  assert.equal(first.summary.visible.gpu.control.n,16);
  assert.equal(first.summary.all.gpu.paired.n,16);
  rows[1].before={changed:3,above1:0,peak:1};
  assert.match(evaluate(run,rows).notes.join(),/without selected/);
  rows[1].before={changed:3,above1:1,peak:2};
  assert.match(evaluate(run,rows).faults.join(),/without selected/);
  rows[0].snapshot.A.drift={changed:1,peak:2};
  assert.match(evaluate(run,rows).faults.join(),/repeats drifted/);
  rows[0].after={changed:0,peak:0,above1:0};
  assert.match(evaluate(run,rows).faults.join(),/No reproducible/);
  rows[0].stats.B.wireQuads=undefined;
  assert.throws(()=>evaluate(run,rows));
});

test("a missing or swapped pose and an altered timing sequence are rejected",()=>{
  const run=plan(args);
  const rows=[pose(3995,0,400),pose(13550,1,0)];
  assert.throws(()=>evaluate(run,rows.slice(1)),/Missing pose/);
  assert.throws(()=>evaluate(run,[rows[1],rows[0]]),/Mismatched/);
  rows[1].blocks.reverse();
  assert.throws(()=>evaluate(run,rows),/Unexpected order/);
});
