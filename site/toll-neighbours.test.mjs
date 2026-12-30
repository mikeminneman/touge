import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {digest} from "./divider-model.mjs";
import {loadInscription,loadNeighbours} from "./toll-neighbours.mjs";
import {localMesh} from "./toll-booths-model.mjs";
import {unpack} from "./stage-model.mjs";

const folder="generated/projects/skyline/";
const root=folder+"toll-neighbours/";
const stamp="a".repeat(64),models="b".repeat(64);
const archive="33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58";
const roof="toll_hakone_roof",letters="toll_hakone_inscription";
const clay="touge_landmark_clay",siding="touge_landmark_siding",slate="touge_landmark_slate";
const mesh=(name,triangles=1,texture="toll_yard.png")=>({
  name,file:name+".bin",kind:"fixture",vertices:3,indices:triangles*3,triangles,
  texture,texture_sha256:stamp,sha256:stamp
});
const oldRoof={...mesh(roof,2,"toll_finish.png"),group:"roof"};
const other=mesh("toll_minami_roof",3,"toll_finish.png");
const original={meshes:[oldRoof,mesh("toll_hakone_booth")],count:3};

function fixture(gate="both") {
  const frame={project:"skyline",archive:43,frame:"a4d5ebe7fbf8424ccc68",
    origin:[43072.8238889594,-82134.17447920142,907.9273217012517]};
  const scene={...frame,meshes:[[clay,108],[siding,292],[slate,652]].map(([name,n])=>({
    ...mesh(name,n,name+".png"),kind:"plaza"
  }))};
  const study={meshes:[...(gate==="minami"?[]:[oldRoof]),...(gate==="hakone"?[]:[other]),
    mesh("hakone_exit_kerb"),mesh("toll_both_route_signs")]};
  const files=new Map(study.meshes.map(m=>[m.file,"old/"]));
  const input={scene,folder,hash:archive,models,gate,study,files,replace:new Set(["road"])};
  const n=[mesh("toll_n1"),mesh("toll_n2"),mesh(letters,5,"toll_finish.png")];
  const s=[mesh("toll_s1"),mesh("toll_s2"),mesh("toll_s3")];
  const keep=(gate,name,count)=>mesh("toll_"+gate+"_"+name,count,name+".png");
  const variants={
    both:{replace:[clay,siding,slate],meshes:structuredClone([...n,...s])},
    hakone:{replace:[clay,siding,slate],meshes:[...n,keep("hakone",siding,164),keep("hakone",slate,328)]},
    minami:{replace:[siding,slate],meshes:[...s,keep("minami",siding,128),keep("minami",slate,324)]}
  };
  const record={...structuredClone(frame),version:1,axes:"ENU",collision_changed:false,
    archive_sha256:archive,model_manifest_sha256:models,variants:structuredClone(variants)};
  return {input,record};
}

test("each station replaces only its own yard and preserves neighbouring station detail",async t=>{
  let current;
  t.mock.method(globalThis,"fetch",async url=>{
    assert.equal(url,root+"index.json");
    return Response.json(current);
  });
  for (const gate of ["both","hakone","minami"]) {
    const {input,record}=fixture(gate);
    current=record;
    assert.equal(await loadNeighbours(input),true);
    const {study,files,replace}=input;
    const names=study.meshes.map(m=>m.name);
    assert.deepEqual([...replace],["road",...record.variants[gate].replace]);
    assert.equal(names.includes(roof),false);
    assert.equal(names.includes(letters),gate!=="minami");
    assert.equal(names.includes(other.name),gate!=="hakone");
    assert.ok(!files.has(roof+".bin"));
    assert.equal(files.get("hakone_exit_kerb.bin"),"old/");
    assert.equal(files.get("toll_both_route_signs.bin"),"old/");
    for (const m of record.variants[gate].meshes) {
      assert.ok(names.includes(m.name));
      assert.equal(files.get(m.file),root);
      assert.equal(files.get(m.texture),root);
    }
  }
});

test("inactive gates and unavailable optional exports preserve the two frozen viewers",async t=>{
  const {input}=fixture(),copy=structuredClone(input);
  const minami={meshes:[other]};
  const request=t.mock.method(globalThis,"fetch",async()=>new Response(null,{status:404}));
  assert.equal(await loadNeighbours({...input,gate:"none"}),false);
  assert.equal(await loadInscription(folder,models,minami),minami);
  assert.equal(request.mock.callCount(),0);
  assert.equal(await loadNeighbours(input),false);
  assert.equal(await loadInscription(folder,models,original),original);
  assert.deepEqual(input,copy);
  request.mock.mockImplementation(async()=>new Response(null,{status:500}));
  await assert.rejects(loadNeighbours(input),/matching Build 43/);
  await assert.rejects(loadInscription(folder,models,original),/matching Build 43/);
});

test("malformed selections and stale frames fail before mutating the ride",async t=>{
  let current;
  t.mock.method(globalThis,"fetch",async()=>Response.json(current));
  for (const change of [
    r=>r.frame="other",r=>r.origin.reverse(),r=>r.project="other",r=>r.axes="NEU",
    r=>r.model_manifest_sha256=stamp,r=>r.archive_sha256=stamp,r=>r.archive=42,
    r=>r.collision_changed=true,r=>delete r.variants,r=>r.variants=null,
    (_,v)=>v.replace.push("ground"),(_,v)=>v.replace.push(clay),(_,v)=>v.replace.pop(),
    (_,v)=>v.meshes.shift(),(_,v)=>v.meshes.push(mesh("toll_s2")),
    (_,v)=>v.meshes.push(v.meshes[0]),(_,v)=>v.meshes[1].texture="../yard.png",
    (_,v)=>v.meshes[0].file="../n1.bin",(_,v)=>v.meshes[1].texture_sha256=models,
    (_,v)=>v.meshes[1].kind="road",(_,v)=>v.meshes[2].texture="toll_yard.png",
    (_,v)=>v.meshes[2].sha256=models,(_,v)=>v.meshes[2].group="wall",
    (_,v)=>v.meshes[3].triangles++,(_,v)=>v.meshes[3].texture_sha256=models,
    (_,v)=>v.meshes.pop(),(_,v,input)=>input.study.meshes.shift()
  ]) {
    const {input,record}=fixture("hakone");
    current=record;
    change(record,record.variants.hakone,input);
    const copy=structuredClone(input);
    await assert.rejects(loadNeighbours(input),/matching Build 43/,String(change));
    assert.deepEqual(input,copy);
  }
});

test("the orbit keeps the same atlas and verifies its replacement roof bytes",async t=>{
  const {record}=fixture();
  const bytes=new Uint8Array(3*32+5*12);
  const sha=await digest(bytes);
  for(const key of ["both","hakone"]) record.variants[key].meshes[2].sha256=sha;
  t.mock.method(globalThis,"fetch",async url=>{
    if (url===root+"index.json") return Response.json(record);
    assert.equal(url,root+letters+".bin");
    return new Response(bytes);
  });
  const next=await loadInscription(folder,models,original);
  assert.equal(next.count,6);
  assert.equal(next.meshes[0].group,"roof");
  assert.equal(next.meshes[0].texture,oldRoof.texture);
  assert.equal(await digest(next.meshes[0].bytes),sha);
  assert.equal(next.meshes[1],original.meshes[1]);
  assert.equal(original.meshes[0],oldRoof);
  bytes[0]++;
  await assert.rejects(loadInscription(folder,models,original),/matching Build 43/);
});

const local=new URL(folder,import.meta.url);
test("the local five-building export matches the ride, original materials and orbit frame",{
  skip:!existsSync(new URL("toll-neighbours/index.json",local))
},async t=>{
  const read=file=>readFileSync(new URL(file,import.meta.url));
  t.mock.method(globalThis,"fetch",async file=>new Response(read(file)));
  const modelsFile=read(folder+"toll-models/index.json"),base=read(folder+"history/b43/index.json");
  const scene=JSON.parse(base),index=JSON.parse(modelsFile);
  const models=await digest(modelsFile),hash=await digest(base);
  const next=await loadInscription(folder,models,index.stations.hakone);
  const newRoof=next.meshes.find(m=>m.name===letters);
  assert.ok(newRoof);
  assert.equal(localMesh(newRoof.bytes,newRoof,next).faces.length,newRoof.indices);
  for (const gate of ["both","hakone","minami"]) {
    const study=structuredClone(index.variants[gate]),files=new Map(),replace=new Set(study.replace);
    assert.equal(await loadNeighbours({folder,scene,hash,models,gate,study,files,replace}),true);
    for (const m of study.meshes.filter(spec=>files.has(spec.file))) {
      const bytes=read(files.get(m.file)+m.file);
      assert.equal(await digest(bytes),m.sha256);
      assert.equal(await digest(read(files.get(m.texture)+m.texture)),m.texture_sha256);
      assert.equal(unpack(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),m).faces.length,m.indices);
    }
  }
});
