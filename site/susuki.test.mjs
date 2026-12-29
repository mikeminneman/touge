import {test} from "node:test";
import assert from "node:assert/strict";
import {cameras,cases,place,validate,compatible} from "./susuki.mjs";
function register(){
  const report={
    control:"50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354",
    count:3905,engine:"5.6.1",cameras:{}
  };
  for(const key of Object.keys(cameras))report.cameras[key]={
    offset_m:key==="bank"?-21:0,timed_m:11369,turn:138,height:1.33,fov:81,
    images:{before:"c".repeat(64),after:"b".repeat(64)},diff:{bare_changed:0}
  };
  return report;
}
test("Minami comparison keeps driver and off-road poses distinct",()=>{
  const report=register();
  validate(report);
  assert.deepEqual(cases(report,true),["bank"]);
  assert.ok(cases(report,false).includes("bend"));
  assert.match(place(report.cameras.bank),/11.369 km.*21 m left.*1.33 m eye.*138° right/);
  assert.match(place(report.cameras.bend),/Driver’s seat/);
});
test("Minami comparison rejects missing frames, resized populations and changed control views",()=>{
  for(const change of [r=>r.control="new",r=>r.count++,r=>r.cameras.bend.height=2,
    r=>r.cameras.bank.diff.bare_changed=4000,r=>r.cameras.bank.images.after="",
    r=>delete r.cameras.bend]){
    const report=register();change(report);assert.throws(()=>validate(report));
  }
});

test("Low cover stays on the registered pilot with verified audit and all camera controls",()=>{
  const original=register();
  const proposal=structuredClone(original);
  for(const k of ["forward","pass","summit","lip"])delete proposal.cameras[k];
  Object.assign(proposal,{
    profile:"Minami",original_count:3905,count:7300,patches:{Cover:3395},
    audit:{additional:3395,samples:4,counts:{field:2,returns:1,spacing:1}},
    map_sha256:"a".repeat(64),verification:{path_samples:69960,conflicts:{width:0,fuji:0,lake:0}}
  });
  validate(proposal,"Minami");
  assert.throws(()=>validate(proposal,"Nagao"));
  assert.ok(compatible(proposal,original));
  for(const change of [r=>r.count++,r=>r.audit.samples--,r=>r.patches.Cover++,
    r=>r.verification.conflicts.lake++,r=>r.map_sha256=""]) {
    const copy=structuredClone(proposal);change(copy);assert.throws(()=>validate(copy,"Minami"));
  }
  proposal.cameras.bank.position_cm=[0,0,1];
  assert.equal(compatible(proposal,original),false);
});
