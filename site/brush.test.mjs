import {test} from "node:test";
import assert from "node:assert/strict";
import {validate,offsetCamera,station,summary,stops} from "./brush.mjs";

function pair() {
  const model={frame:"local",origin:[1,2,3]},scene={...model,archive:43,project:"skyline",axes:"ENU"};
  const views={frame:"local",ride:"r",preview:"p",timed:[-1,0,1],height:[[1.1,.1,null]],offsets:[-12]};
  const brush={frame:"local",preview:"p",archive:43,rows:[[1]],checks:{added:1}};
  return [model,scene,views,brush,"r","p"];
}
test("different origin, archived control, curve, row count or digest stops the view",()=>{
  validate(...pair());
  for(const [i,k,v] of [[0,"origin",[1,2,2.9]],[1,"archive",42],[1,"axes","NEU"],
    [2,"timed",[1,1,3]],[2,"preview","other"],[3,"frame","other"],[3,"rows",[]]]) {
    const data=pair();data[i][k]=v;
    assert.throws(()=>validate(...data),/matching Build/);
  }
});
test("camera stays on measured height runs and uses signed offsets",()=>{
  const [, ,views]=pair();
  const eye=offsetCamera(views,.5,-12,0);
  assert.ok(Math.abs(eye.height-2.2)<1e-6);
  assert.equal(eye.lateral,-12);
  assert.equal(offsetCamera(views,1.2,-12,0),null);
  assert.equal(offsetCamera(views,.5,21,0),null);
  assert.equal(offsetCamera(views,.5,0,21).yaw,21);
  assert.equal(station(views.timed,-.5),.5);
});
test("sections run north to south and p95 uses nearest rank",()=>{
  assert.equal(new Set(stops.map(row=>row[0])).size,6);
  assert.ok(stops.every((row,i)=>!i||row[2]>stops[i-1][2]));
  assert.deepEqual(summary(Array.from({length:20},(_,i)=>20-i)),["10.0","19.0","20.0"]);
});
