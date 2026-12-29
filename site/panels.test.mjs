import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {
  registration,neighbourhood,projection,outline,tracks,links,
  sceneStatus,startingIndex,nextMatch,
} from "./panels.mjs";

// Synthetic profile. Keep geographic extracts in the generated directory.
function fixture(){
  const sample={points:[[1200,5,4000,0],[1570,2,4300,1]],lp_base:2000,red_base:1,peak:8,
    photo:Array.from({length:17},(_,i)=>[-3100,(i-8)*200,3100,(i-8)*200,Array(63).fill(0)])};
  const run=(project,frame,a,b,count,flagged,lateral_m,tile)=>{
    const panels=Array.from({length:count},(_,i)=>{
      const guide_m=a+1+3*i,offset_m=i===4?-.3:0;
      const half=()=>({ratio:1.8,red_contrast:i===1?6.9:7,points:[8,7,9]});
      return {guide_m,project,offset_m,photo_m:guide_m+offset_m,slope:.1,
        apparent_lp_width_m:.64,apparent_photo_width_m:.6,p95_height_residual_m:.03,
        support:{inner:half(),outer:half(),held:{ratio:1.9,points:[4,3,2]},
          opposite:{ratio:1.01,red_contrast:0,points:[13,12,14]}},
        corners_en_m:[[1,1],[1,2],[1.5,2],[1.5,1]],context:sample};
    });
    const flags=Array.from({length:(b-a)*2+1},(_,i)=>i<flagged?["Survey review"]:[]);
    return {project,frame,review_m:[a,b],lateral_m,ortho:[tile],panels,flags};
  };
  return {
    project:"skyline",frame:"a4d5ebe7fbf8424ccc68",schema:1,samples:382,flagged_samples:376,
    binary_sha256:"a".repeat(64),route_flags_sha256:"b".repeat(64),
    evidence_sha256:"8e3c68c336a20250d353bcfbf013d415073a97ce15b53f950b9facb066b4b9ff",
    credit:"Synthetic samples · CC BY 4.0",runs:[
      run("shakushi","5621c0e59c07872fefa1",9946,10010,22,129,[.7,2.32],"08MF9150"),
      run("minami","211f490a6569c7f08419",11448,11574,40,247,[.48,2.42],"08MF9173"),
    ],
  };
}
test("both run selectors retain every warning row exactly once",()=>{
  const items=registration(fixture());
  assert.equal(items.length,62);
  assert.equal(items[22].spacing,null);
  assert.equal(items[21].within,22);
  assert.equal(items[22].within,1);
  assert.equal(items[23].spacing,3);
  assert.deepEqual(items[22].flags,["Survey review"]);
  const rows=items.flatMap(neighbourhood);
  assert.equal(rows.length,382);
  assert.equal(new Set(rows.map(r=>r.station)).size,382);
  assert.equal(rows.filter(r=>r.flags.length).length,376);
  assert.equal(rows.at(-1).station,11574);
});
test("review shortcuts and deep links preserve guide metres",()=>{
  const items=registration(fixture());
  assert.ok(items[1].weak&&!items[2].weak);
  assert.ok(items[4].apart);
  assert.equal(nextMatch(items,0,"weak"),1);
  assert.equal(nextMatch(items,23,"weak"),1);
  assert.equal(nextMatch(items,4,"apart"),26);
  assert.equal(startingIndex(items,new URLSearchParams("m=11449.15")),22);
  assert.equal(startingIndex(items,new URLSearchParams("m=11449.15&panel=20")),19);
  assert.equal(startingIndex(items,new URLSearchParams("panel=0")),0);
  const live=links(11449.123);
  assert.match(live.driver,/layer=stage&view=lane&m=11441\.123$/);
  assert.match(live.above,/view=high&m=11449\.123$/);
  assert.match(live.map,/section=skyline&m=11449\.123$/);
  assert.match(links(9947.1,37).driver,/layer=reference&vs=37&view=lane&m=9939\.100$/);
  assert.throws(()=>links(9947,1.5));
  assert.throws(()=>links(NaN));
});
test("travel points up, positive offsets left, outline follows measured skew",()=>{
  const {xy}=projection(620,310,true);
  assert.deepEqual(xy(0,0),[310,155]);
  assert.deepEqual(xy(1,.5),[210,105]);
  const lane=projection(310,310,false);
  assert.deepEqual(lane.xy(1.55,0),[155,155]);
  const entry=registration(fixture())[4];
  const corners=outline(entry);
  assert.deepEqual(corners.map(p=>p[0]),[.7,2.32,2.32,.7]);
  assert.ok(Math.abs(corners[0][1]-corners[3][1]-.5)<1e-6);
  assert.ok(corners[1][1]>corners[0][1]);
  const [a,l,d]=tracks(entry.row);
  assert.equal(d.span,25);
  assert.equal(l.left+l.span/2,50);
  assert.equal(a.left+a.span/2,35);
});
test("a missing pass cannot look like a matched archive",()=>{
  const doc=fixture(),hash="e".repeat(64);
  const scene={project:"skyline",frame:doc.frame,archive:37,
    hashes:{"render/touge_vermilion.json":hash,"render/touge_vermilion.bin":doc.binary_sha256},
    meshes:[{name:"touge_vermilion"}]};
  assert.equal(sceneStatus(doc,scene,36),"unavailable");
  assert.equal(sceneStatus(doc,null,null),"unavailable");
  assert.equal(sceneStatus(doc,scene,37),"unpainted");
  scene.vermilion={sha256:hash,binary_sha256:doc.binary_sha256,samples:382,flagged_samples:376,panels:62};
  assert.equal(sceneStatus(doc,scene,37),"matched");
  scene.hashes["render/touge_vermilion.bin"]="f".repeat(64);
  assert.equal(sceneStatus(doc,scene,37),"other");
  scene.frame="unrelated";
  assert.equal(sceneStatus(doc,scene,37),"unavailable");
});
test("reject stale contexts, altered detector checks and impossible registration",()=>{
  for(const mutate of [
    d=>d.frame="different",
    d=>d.evidence_sha256="d".repeat(64),
    d=>d.runs[1].flags[0]=[],
    d=>d.runs[0].panels.reverse(),
    d=>d.runs[0].lateral_m[0]=.23,
    (_,p)=>p.offset_m=.11,
    (_,p)=>p.p95_height_residual_m=.051,
    (_,p)=>p.support.inner.red_contrast=3.49,
    (_,p)=>p.support.outer.points[1]=5,
    (_,p)=>p.support.held.ratio=1.49,
    (_,p)=>p.support.opposite.ratio=1.29,
    (_,p)=>p.support.opposite.red_contrast=3.51,
    (_,p)=>p.context.photo[2][4].pop(),
    (_,p)=>p.context.photo.reverse(),
    (_,p)=>p.context.points[0][3]=1,
    (_,p)=>p.context.lp_base=0,
  ]){
    const d=fixture();
    mutate(d,d.runs[0].panels[0]);assert.throws(()=>registration(d));
  }
});

const local=new URL("./generated/projects/skyline/panels/index.json",import.meta.url);
test("registered local detector evidence when available",{skip:!existsSync(local)},()=>{
  const rows=registration(JSON.parse(readFileSync(local,"utf8")));
  assert.deepEqual(rows.filter(r=>r.weak).map(r=>r.number),[14,17,18,19,20,21,22]);
  assert.deepEqual(rows.filter(r=>r.apart).map(r=>r.number),[32,33,39,40,42,43,45,46,47,49,60,62]);
  assert.equal(rows.reduce((sum,r)=>sum+r.row.support.held.points[0],0),515);
  assert.equal(rows.flatMap(neighbourhood).length,382);
  for(const r of rows){
    const p=r.row;
    const peak=p.context.photo[p.context.peak];
    assert.ok(Math.abs((peak[1]+peak[3])/2000-p.offset_m)<.025);
    assert.equal(neighbourhood(r).find(x=>x.station===r.station).flags,r.flags);
  }
});
