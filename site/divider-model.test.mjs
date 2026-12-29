import assert from "node:assert/strict";
import {test} from "node:test";
import {digest,matchReview,pavingGroups,retain} from "./divider-model.mjs";

const seq=n=>Array.from({length:n},(_,i)=>i);
const sha="a".repeat(64);
function fixture(){
  const names=["touge_plaza_kerb","touge_plaza_hazard","touge_plaza_reflector","ground","touge_apron","paint","road"];
  const common={project:"skyline",frame:"origin",archive:38};
  const scene={...common,meshes:names.map(name=>({name,indices:3000,sha256:sha}))};
  const report={...common,schema:"touge.divider-study.v1",index:sha,flagged:[780.5,781],breaks:[[788,791]],
    measures:{removed:840,min_clearance_m:.35,plane_error_m:1e-6,rounding_m2:.001,
      triangles:3000,displayed_m2:39,apron_preserved_m2:.5,footprint_m2:39.5},
    removed:{touge_plaza_kerb:seq(800),touge_plaza_hazard:seq(20),touge_plaza_reflector:seq(20)},
    inputs:Object.fromEntries(names.map(n=>[n,sha]))};
  return {scene,report};
}

test("a matched preview supplies the existing kerb material",()=>{
  const {scene,report}=fixture();
  assert.equal(matchReview(report,scene,sha),scene.meshes[0]);
  assert.throws(()=>matchReview(report,scene,"b".repeat(64)));
  for (const bad of [{archive:39},{project:"other"},{frame:"moved"},{inputs:{}},{breaks:[]},{flagged:null}])
    assert.throws(()=>matchReview({...report,...bad},scene,sha));
});

test("the browser refuses missing ground or an edited face range",()=>{
  for (const edit of [
    r=>delete r.inputs.ground,
    r=>r.inputs.paint="e".repeat(64),
    r=>r.removed.touge_plaza_kerb[1]=0,
    r=>r.removed.touge_plaza_reflector[19]=1000,
    r=>r.removed.touge_plaza_hazard.pop(),
    r=>r.removed.road=[0],
    r=>r.measures.min_clearance_m=.29,
    r=>r.measures.plane_error_m=.01,
    r=>r.measures.apron_preserved_m2=0
  ]){
    const {scene,report}=fixture();
    edit(report);
    assert.throws(()=>matchReview(report,scene,sha));
  }
});

test("removal is by triangle, leaving the archive buffer unchanged",()=>{
  const ids=new Uint32Array(seq(15));
  assert.deepEqual([...retain(ids,[0,2,4])],[3,4,5,9,10,11]);
  assert.deepEqual([...ids],seq(15));
  assert.throws(()=>retain(ids,[5]));
});

test("preview digest covers the bytes of the fetched buffer",async()=>{
  const bytes=new Uint8Array([0,1,2,3]);
  const before=await digest(bytes.buffer);
  assert.match(before,/^[0-9a-f]{64}$/);
  bytes[0]=1;
  assert.notEqual(await digest(bytes.buffer),before);
});

function withPaving(){
  const a=fixture();
  const source=a.scene.meshes.find(r=>r.name==="touge_apron");
  Object.assign(source,{kind:"road",color:"#666467"});
  a.report.paving={strict:{ids:seq(306),area:16.47321},material:{ids:seq(319),area:21.82566},overlap_m2:.00780434,
    clip:{source_area:5.35245,area:5.34045,remaining_m2:.012,triangles:1,plane_error_m:1e-6,clearance_m:.0001,points:seq(24)}};
  return a;
}

test("paving copies only the reviewed faces and separates disputed and trimmed edges",()=>{
  const {report,scene}=withPaving();
  const build=pavingGroups(report,scene);
  const mesh={points:Float32Array.from(seq(3*319*8)),faces:Uint32Array.from(seq(3*319))};
  const orig=mesh.points.slice();
  assert.deepEqual(build({name:"paint"},mesh),[]);
  const parts=build({name:"ground"},mesh);
  assert.deepEqual(parts.map(x=>[x.variant,x.faces.length]),[["base",918],["material",39],["clip",3]]);
  assert.deepEqual(parts[1].points,orig.slice(306*24));
  assert.deepEqual(mesh.points,orig);
  assert.equal(pavingGroups({},scene),null);
});

test("reject a changed pair of boundaries or a malformed apron",()=>{
  for(const edit of [
    (r,s)=>s.meshes.find(m=>m.name==="touge_apron").texture="other.png",
    r=>r.archive++,
    r=>r.paving.strict.ids[305]=320,
    r=>r.paving.material.ids[5]=2,
    r=>r.paving.clip.points[15]=Infinity,
    r=>r.paving.clip.clearance_m=-.1,
    r=>r.paving.clip.area-=.1
  ]){
    const {report,scene}=withPaving();
    edit(report,scene);
    assert.throws(()=>pavingGroups(report,scene));
  }
});
