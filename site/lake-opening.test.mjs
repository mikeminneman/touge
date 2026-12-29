import test from "node:test";
import assert from "node:assert/strict";
import {cameras,checkExtent,gap,measure,proposal,proxyBatch,register,verdict} from "../scripts/lake_opening.mjs";
import {hierarchy} from "../scripts/fuji_hits.mjs";
import {trees} from "./stage-render.js";

function fixtures(){
  const common={origin:[43000,-82000,900],frame:"registered",project:"skyline"};
  const ride={...common,single_lane:[[0,120]],path:[[0,0,0,0,5,0,0,0],[100,100,0,0,5,0,0,120]]};
  const meshes=["road","ground","touge_vista","touge_grove","touge_lake"].map(name=>
    ({name,file:name+".bin",kind:name==="touge_lake"?"water":name}));
  const archive=structuredClone({...common,axes:"ENU",archive:23,build:{trees:1},surface:"visual",
    trees:[[0,2,1,4,1]],cover:[],hashes:{"road.npz":"b".repeat(64),report:"a".repeat(64)},meshes});
  return [ride,archive,"b23"];
}

test("guard requires matching, unplanted visual inventory and exactly one water layer",()=>{
  register(...fixtures());
  for(const alter of [
    ([r])=>r.origin[1]++, ([r])=>r.frame="other", ([r])=>r.path[1][7]=0,
    ([r])=>r.path[1][4]=NaN, ([,s])=>s.archive++, ([,s])=>s.axes="EUN",
    ([,s])=>s.cover.push([0]), ([,s])=>s.build.infill=1, ([,s])=>s.hashes.report=true,
    ([,s])=>s.trees.pop(), ([,s])=>s.meshes.pop(), ([,s])=>s.meshes[1].kind="water",
    ([,s])=>s.meshes[1].file="../ground.bin",
  ]){
    const data=fixtures();alter(data);
    assert.throws(()=>register(...data),String(alter));
  }
});

test("guide metres map to the fitted stripe, two end witnesses and inclusive motion endpoint",()=>{
  const [ride]=fixtures();
  const views=cameras(ride,{reference:60,band:[59,61],motion:3,through:66});
  assert.deepEqual(views.map(q=>q.guide),[60,59,61,61,61,62,65,66]);
  assert.deepEqual(views[0].eye,[50,0,1.4]);
  assert.equal(views[3].eye[1],-.45);
  assert.equal(views[3].eye[2],1.32);
  assert.equal(views[4].eye[2],1.5);
  assert.equal(views[5].role,"motion");
  for(const opts of [{band:[9,1]},{band:[0,121]},{reference:-1},{motion:1.5},{motion:1,through:61}])
    assert.throws(()=>cameras(ride,{reference:60,band:[59,61],...opts}));
});

test("absolute EN and seated heights become finite local tree dimensions",()=>{
  const row={en:[43010,-82005],seat:899,top:906,radius:2.1,proxy:1.8};
  const decode=t=>proposal({trees:[t]},[43000,-82000,900]);
  assert.deepEqual(decode(row),[{base:[10,-5,-1],height:7,radius:2.1,proxy:1.8}]);
  const ground=[0,-10,-1,0,0,0,0,0,20,0,2,0,0,0,0,0];
  checkExtent(ground,decode(row));
  for(const patch of [{en:[10,-5]},{en:[-82005,43010]},{seat:-1,top:6}])
    assert.throws(()=>checkExtent(ground,decode({...row,...patch})),/outside survey extent/);
  for(const patch of [{en:[1]},{seat:Infinity},{radius:-2},{proxy:0},{top:899},{seat:"899"}])
    assert.throws(()=>decode({...row,...patch}));
});

test("finite ray clearance respects vertical span, seat and water endpoint",()=>{
  const tree={base:[4,1.25,4],height:5,radius:1};
  const clearance=base=>gap([0,0,10],[.8,0,-.6],10,{...tree,base});
  assert.equal(clearance(tree.base),.25);
  assert.equal(clearance([4,1,4]),0);
  assert.equal(clearance([4,0,-2]),Infinity);
  assert.equal(clearance([4,0,11]),Infinity);
  assert.ok(clearance([30,0,3])>20);
  assert.ok(clearance([-20,0,6])>19);
  assert.equal(gap([0,0,5],[1,0,0],10,tree),.25);
});

// Tiny patch against an unobstructed background. An existing bank hides the
// left half. Proposed envelopes covering the same ray count only once.
test("only unobstructed water is protected and union loss is bounded",()=>{
  const view={eye:[0,0,0],forward:[1,0,0],right:[0,-1,0],up:[0,0,1]};
  const points=[100,-.2,-.2,0,0,0,0,0, 100,.2,.2,0,0,0,0,0];
  const water={points,hit:(_,d)=>Math.abs(d[1])<.002&&Math.abs(d[2])<.002?100:Infinity};
  const blockers=[(_,d)=>d[1]>0?10:Infinity];
  const tree={base:[20,0,-1],height:2,radius:1,proxy:1};
  const hidden={...tree,base:[20,0,-10]};
  const result=measure(view,{water,blockers},[tree,tree],[[()=>20],[()=>Infinity]]);
  assert.equal(result.pixels,8);
  assert.equal(result.padded,8);
  assert.deepEqual(result.losses,[8,0]);
  assert.equal(measure(view,{water,blockers},[hidden]).padded,0);
});

test("proxy slot zero matches the separate viewer draw and seeded prefixes never block",()=>{
  const root={base:[12,0,1],height:8,radius:3,proxy:2};
  for(let offset=0;offset<4;offset++){
    const check=proxyBatch([root],offset);
    const rows=Array(offset).fill([0,1000,0,1,1]).concat([[12,0,1,8,2]]);
    const expected=trees(rows).map(m=>hierarchy(m.points,m.faces));
    for(let y=-2;y<=2;y+=.25){
      const args=[[0,y,7],[1,0,0],25];
      assert.deepEqual(check.map(hit=>hit(...args)),expected.map(hit=>hit(...args)));
    }
  }
});

test("approach occlusion rejects, later loss flags review, missing baselines fail closed",()=>{
  const guard=["reference","right","high"].map(role=>({role,pixels:100,padded:0,losses:[0,0,0,0]}));
  const moving={role:"motion",pixels:100,padded:90,losses:[5,4,6,0]};
  const result=verdict([...guard,moving]);
  assert.equal(result.pass,true);
  assert.equal(result.protectedPixels,300);
  assert.deepEqual(result.retained,[.95,.96,.94,1]);
  assert.equal(result.review,true);
  assert.equal(verdict([{...guard[0],padded:1},...guard.slice(1)]).pass,false);
  assert.throws(()=>verdict(guard.slice(1)));
  assert.throws(()=>verdict([...guard,{...moving,pixels:0}]));
});
