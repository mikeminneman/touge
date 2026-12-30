import assert from "node:assert/strict";
import test from "node:test";
import {existsSync, readFileSync} from "node:fs";
import {digest} from "./divider-model.mjs";
import {boothCameras, gateSelection, loadCivil, nearbyFrame, signCameras,
  validateBooths, validateSigns, validateStudy, validateTollDetail} from "./civil-study.mjs";
import {camera,unpack} from "./stage-model.mjs";
import {stripeAt} from "./pass.js";

test("nearby photos reflect guide neighbourhoods and do not fill long gaps",()=>{
  assert.equal(nearbyFrame(10540),51);
  assert.equal(nearbyFrame(12030),63);
  assert.equal(nearbyFrame(6800),36);
  assert.equal(nearbyFrame(3300),0);
});

function fixture() {
  const base={project:"skyline",archive:43,frame:"test",origin:[0,0,90],
    meshes:["road","paint","touge_side_blocks","touge_side_cap","touge_side_curb"].map(name=>({name,kind:name,file:name+".bin"}))};
  const study={...structuredClone(base),axes:"ENU",version:1,archive_sha256:"test",collision_changed:false,
    asphalt:{tile_m:2,texture:"civil-asphalt.png"}};
  for (const [name,kind] of [["civil_k4","fixture"],["civil_k5","fixture"],
    ["civil_yellow","paint"],["civil_40","paint"]]) study.meshes.push({name,kind,file:name+".bin",
      texture:kind==="fixture"?name+".png":undefined});
  return {base,study};
}

test("the study replaces only matching geometry and preserves other layers",()=>{
  const {base,study}=fixture();
  assert.deepEqual([...validateStudy(base,"test",study)],base.meshes.map(m=>m.name));
  assert.ok(validateStudy(base,"test",study).has("touge_side_curb"));
});

test("reject partial layers, stale frames, external paths and wrong units",()=>{
  for (const change of [
    s=>s.frame="changed",s=>s.origin[2]++,s=>s.archive_sha256="foreign",s=>s.archive=42,
    s=>s.meshes.shift(),s=>s.meshes.pop(),s=>s.meshes.push(s.meshes[0]),
    s=>s.meshes[0].file="../road.bin",s=>s.meshes[5].texture="../road.png",
    s=>s.meshes.splice(4,1),s=>s.meshes[5].texture="civil_k5.png",s=>delete s.meshes[6].texture,
    s=>s.meshes[5].kind="road",s=>s.collision_changed=true,s=>s.asphalt.tile_m=200,
    s=>s.axes="NEU"
  ]) {
    const {base,study}=fixture();
    change(study);
    assert.throws(()=>validateStudy(base,"test",study),/matching Build 43/);
  }
});

const path=new URL("generated/projects/skyline/",import.meta.url);
const signs=new URL("route-signs/index.json",path);
const tolls=new URL("toll-models/index.json",path);
const detail=new URL("toll-detail/index.json",path);

function boothFixture() {
  const {base,study}=fixture();
  for (const name of ["touge_plaza_roof","touge_plaza_kerb","touge_plaza_nose","touge_plaza_reflector"]) {
    base.meshes.push({name,kind:"plaza",file:name+".bin",texture:name+".png",texture_sha256:"old"});
  }
  const {meshes,asphalt,...record}=study;
  record.variants={};
  for (const gate of ["both","hakone","minami"]) {
    const meshes=["route_signs.png","toll_finish.png","touge_plaza_roof.png",null].map((texture,i)=>{
      const name="toll_"+gate+"_"+i;
      return {name,file:name+".bin",kind:"fixture",texture,texture_sha256:i===2?"old":"new"};
    });
    record.variants[gate]={replace:["touge_plaza_roof"],meshes};
  }
  return {base,study,record};
}

test("gate variants cannot hide original ground, island details or civil meshes",()=>{
  const {base,record}=boothFixture();
  base.meshes.push({name:"ground",kind:"ground"});
  for (const gate of ["both","hakone","minami"]) {
    assert.equal(validateBooths(base,"test",record,gate),record.variants[gate]);
  }
  for (const gate of ["none","invalid","__proto__"]) {
    assert.throws(()=>validateBooths(base,"test",record,gate),/matching Build 43/);
  }
  for (const name of ["ground","paint","road","touge_plaza_kerb","touge_plaza_nose",
      "touge_plaza_reflector","touge_plaza_glazing","missing"]) {
    const copy=structuredClone(record);
    copy.variants.both.replace.push(name);
    assert.throws(()=>validateBooths(base,"test",copy,"both"),/matching Build 43/);
  }
  for (const change of [
    r=>r.frame="stale",r=>r.origin[1]++,r=>r.archive_sha256="other",r=>r.archive=42,
    r=>r.collision_changed=true,r=>r.axes="NUE",r=>delete r.variants.hakone,
    (r,v)=>v.meshes.shift(),(r,v)=>v.meshes.push(v.meshes[1]),
    (r,v)=>v.meshes[0].kind="road",(r,v)=>v.meshes[0].file="../toll_hakone_0.bin",
    (r,v)=>v.meshes[1].texture="../road.png",(r,v)=>v.meshes[1].texture="civil_k5.png",
    (r,v)=>v.meshes[2].texture_sha256="other"
  ]) {
    const copy=structuredClone(record);
    change(copy,copy.variants.hakone);
    assert.throws(()=>validateBooths(base,"test",copy,"hakone"),/matching Build 43/);
  }
});

test("gate switches select exactly one sign source and retain the civil study",async t=>{
  const {base,study,record}=boothFixture();
  const raw=new TextEncoder().encode(JSON.stringify(base));
  study.archive_sha256=record.archive_sha256=await digest(raw);
  const signs={...record,meshes:[{name:"route_signs",kind:"fixture",file:"route_signs.bin",texture:"route_signs.png"}]};
  const calls=[];
  t.mock.method(globalThis,"fetch",async file=>{
    calls.push(file);
    if (file==="civil/index.json") return Response.json(study);
    if (file==="route-signs/index.json") return Response.json(signs);
    if (file==="toll-models/index.json") return Response.json(record);
    if (file==="toll-detail/index.json" || file==="toll-neighbours/index.json") return new Response(null,{status:404});
    return new Response(raw);
  });
  for (const [h,m,gate] of [[true,true,"both"],[true,false,"hakone"],[false,true,"minami"],[false,false,"none"]]) {
    calls.length=0;
    assert.equal(gateSelection(h,m),gate);
    const civil=await loadCivil("",base,raw,true,gate);
    const prefix=gate==="none"?"route-signs/":"toll-models/";
    assert.deepEqual(calls,["civil/index.json",prefix+"index.json",...(h?["toll-detail/index.json"]:[]),
      ...(h||m?["toll-neighbours/index.json"]:[])]);
    assert.equal(civil.wing,undefined);
    assert.ok(!civil.replace.has("touge_plaza_kerb"));
    assert.equal(civil.signs,boothCameras);
    assert.equal(civil.replace.has("touge_plaza_roof"),gate!=="none");
    assert.ok(civil.replace.has("road"));
    const expected=[...study.meshes,...(gate==="none"?signs:record.variants[gate]).meshes];
    assert.deepEqual(civil.study.meshes.map(m=>m.name),expected.map(m=>m.name));
    await civil.bytes("route_signs.png",study.archive_sha256);
    await civil.bytes("road.bin",study.archive_sha256);
    assert.deepEqual(calls.slice(-2),[prefix+"route_signs.png","civil/road.bin"]);
    await assert.rejects(()=>civil.bytes("route_signs.png","corrupt"),/matching Build 43/);
  }
});

test("local booth variants match each archive, mesh and image",{
  skip:!existsSync(tolls)
},async()=>{
  const file=readFileSync(new URL("history/b43/index.json",path));
  const record=JSON.parse(readFileSync(tolls));
  const archive=JSON.parse(file),hash=await digest(file);
  for (const gate of ["both","hakone","minami"]) {
    const {meshes}=validateBooths(archive,hash,record,gate);
    for (const spec of meshes) {
      const bytes=readFileSync(new URL(spec.file,tolls));
      assert.equal(await digest(bytes),spec.sha256);
      const {faces}=unpack(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),spec);
      assert.equal(faces.length,spec.indices);
      if (spec.texture) assert.equal(await digest(readFileSync(new URL(spec.texture,tolls))),spec.texture_sha256);
    }
  }
});

test("only revised Hakone loads the local exit cap and wing without hiding original ground",{
  skip:!existsSync(detail)
},async t=>{
  const raw=readFileSync(new URL("history/b43/index.json",path)),base=JSON.parse(raw);
  const record=JSON.parse(readFileSync(detail));
  const requested=[];
  t.mock.method(globalThis,"fetch",async file=>{
    requested.push(file);
    if (file==="toll-neighbours/index.json" && !existsSync(new URL(file,path)))
      return new Response(null,{status:404});
    return new Response(readFileSync(new URL(file,path)));
  });
  for (const gate of ["both","hakone","minami","none"]) {
    requested.length=0;
    const civil=await loadCivil("",base,raw,true,gate);
    const enabled=gate==="both" || gate==="hakone";
    assert.equal(requested.includes("toll-detail/index.json"),enabled);
    assert.equal(civil.replace.has("touge_plaza_kerb"),enabled);
    assert.ok(!civil.replace.has("ground") && !civil.replace.has("touge_plaza_nose"));
    assert.deepEqual(civil.wing,enabled?record.ground:undefined);
    const additions=civil.study.meshes.filter(m=>m.name.startsWith("hakone_"));
    assert.deepEqual(additions,enabled?record.meshes:[]);
    for (const spec of additions) {
      const bytes=await civil.bytes(spec.file,spec.sha256);
      assert.equal(requested.at(-1),"toll-detail/"+spec.file);
      assert.equal(unpack(bytes,spec).faces.length,spec.indices);
    }
  }
});

test("the packaged booth view bypasses the later buildings without losing the wing",{
  skip:!existsSync(detail)
},async t=>{
  const raw=readFileSync(new URL("history/b43/index.json",path)),base=JSON.parse(raw);
  t.mock.method(globalThis,"fetch",async file=>{
    assert.ok(!file.includes("toll-neighbours/"));
    return new Response(readFileSync(new URL(file,path)));
  });
  const civil=await loadCivil("",base,raw,true,"both",false);
  assert.equal(civil.neighbours,false);
  assert.equal(civil.wing.length,756);
  assert.ok(civil.replace.has("touge_plaza_kerb"));
  assert.ok(!civil.replace.has("touge_landmark_siding"));
  assert.ok(civil.study.meshes.some(spec=>spec.name==="toll_hakone_roof"));
  assert.ok(!civil.study.meshes.some(spec=>spec.name==="toll_hakone_inscription"));
});

test("the local wing and kerb reject stale selections, moved frames and unrelated layers",{
  skip:!existsSync(detail)
},async()=>{
  const raw=readFileSync(new URL("history/b43/index.json",path));
  const base=JSON.parse(raw),hash=await digest(raw),models=await digest(readFileSync(tolls));
  const original=JSON.parse(readFileSync(detail));
  assert.equal(await validateTollDetail(base,hash,models,original),original);
  for (const change of [
    r=>r.origin[1]++,r=>r.archive=42,r=>r.frame="unknown",r=>r.axes="NEU",
    r=>r.collision_changed=true,r=>r.archive_sha256="changed",r=>r.model_manifest_sha256="changed",
    r=>r.prior_paving_sha256="changed",r=>r.wing_sha256="changed",
    r=>r.ground_sha256="changed",r=>r.kerb_sha256="changed",
    r=>r.ground.pop(),r=>r.ground[0]++,r=>r.ground.reverse(),r=>r.meshes.pop(),
    r=>r.meshes[0].file="../kerb.bin",r=>r.meshes[1].kind="road",
    r=>r.meshes.push(r.meshes[0]),r=>r.meshes[2].name="ground",
    r=>r.meshes[0].texture="civil_k4.png",r=>r.meshes[1].indices-=3
  ]) {
    const record=structuredClone(original);
    change(record);
    await assert.rejects(()=>validateTollDetail(base,hash,models,record),/matching Build 43/);
  }
});

test("booth closeups aim at the estimated cabins in survey coordinates",{
  skip:!existsSync(new URL("ride/index.json",path))
},()=>{
  const ride=JSON.parse(readFileSync(new URL("ride/index.json",path)));
  // EPSG:6676 east, north, LAS height. Targets are visual proposals.
  const targets={hakoneClose:[43159.8566,-82571.8916,960.20],southClose:[46058.0436,-90230.2953,909.75],
    nagaoYard:[43155.054,-82537.5993,960],nagaoDoor:[43148.7962,-82528.0704,959],
    nagaoOffice:[43158.1705,-82544.1664,960.55],southBay:[46058.6765,-90196.6491,909.4],
    southYard:[46089.6724,-90230.7703,910.4]};
  for (const [key,target] of Object.entries(targets)) {
    const view=boothCameras[key];
    const basis=camera(ride.path,stripeAt(ride.path,view.guide),view);
    const vector=target.map((v,j)=>v-ride.origin[j]-basis.eye[j]);
    const project=axis=>axis.reduce((sum,v,j)=>sum+v*vector[j],0);
    assert.ok(project(basis.forward)>0 && Math.hypot(project(basis.right),project(basis.up))<.05,key);
  }
});

test("additional sign data must match the archive without replacing an existing fixture",()=>{
  const {base,study}=fixture();
  study.meshes=[{name:"route_signs",kind:"fixture",file:"route_signs.bin",texture:"route_signs.png"}];
  assert.equal(validateSigns(base,"test",study),study.meshes[0]);
  for (const change of [s=>s.frame="other",s=>s.origin.reverse(),s=>s.archive_sha256="wrong",
      s=>s.collision_changed=true,s=>s.meshes.push(s.meshes[0]),s=>s.meshes[0].file="../road.bin",
      s=>s.meshes[0].texture="civil_k5.png",s=>s.meshes[0].kind="ground"]) {
    const copy=structuredClone(study);
    change(copy);
    assert.throws(()=>validateSigns(base,"test",copy),/matching Build 43/);
  }
  base.meshes.push(study.meshes[0]);
  assert.throws(()=>validateSigns(base,"test",study),/matching Build 43/);
});

test("signed approaches show the front, all four corners and the right texture",{
  skip:!existsSync(signs)
},async()=>{
  const file=readFileSync(new URL("history/b43/index.json",path));
  const record=JSON.parse(readFileSync(signs));
  const spec=validateSigns(JSON.parse(file),await digest(file),record);
  const bytes=readFileSync(new URL(spec.file,signs));
  assert.equal(await digest(bytes),spec.sha256);
  assert.equal(await digest(readFileSync(new URL(spec.texture,signs))),spec.texture_sha256);
  const {points}=unpack(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),spec);
  const ride=JSON.parse(readFileSync(new URL("ride/index.json",path)));
  assert.equal(ride.frame,record.frame);
  const panels={hakoneSign:[0,6],hakoneBack:[12,18],southSign:[24,168],
    distances:[186],parking:[204],mikuni:[222],lakeBranch:[234]};
  const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  for (const [name,view] of Object.entries(signCameras)) {
    const basis=camera(ride.path,stripeAt(ride.path,view.guide),view);
    for (const quad of panels[name]) {
      for(let j=0;j<4;j++){
        const start=8*(4*quad+j), n=points.subarray(start+3,start+6);
        const p=basis.eye.map((v,k)=>points[start+k]-v);
        const width=dot(p,basis.forward)*Math.tan(view.fov*Math.PI/360);
        assert.ok(width>0 && dot(p,n)<0,name+" faces approach");
        assert.ok(Math.abs(dot(p,basis.right))<width && Math.abs(dot(p,basis.up))<width/3,name+" fits");
      }
    }
  }
});
const local=new URL("civil/index.json",path);
test("local comparison matches the original archive and every display buffer",{
  skip:!existsSync(local)
},async()=>{
  const file=readFileSync(new URL("history/b43/index.json",path));
  const study=JSON.parse(readFileSync(local)),base=JSON.parse(file);
  validateStudy(base,await digest(file),study);
  for (const spec of study.meshes) {
    const bytes=readFileSync(new URL(spec.file,local));
    assert.equal(await digest(bytes),spec.sha256);
    const {faces}=unpack(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),spec);
    assert.equal(faces.length,spec.indices);
    if (spec.texture) {
      const origin=spec.kind==="wall" ? new URL("history/b43/",path) : local;
      assert.equal(await digest(readFileSync(new URL(spec.texture,origin))),spec.texture_sha256);
    }
  }
  assert.equal(await digest(readFileSync(new URL(study.asphalt.texture,local))),study.asphalt.sha256);
});
