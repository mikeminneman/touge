import test from "node:test";
import assert from "node:assert/strict";
import {register,settings} from "./ashi.mjs";
import {existsSync,readFileSync} from "node:fs";
import {createHash} from "node:crypto";

const local=new URL("generated/projects/skyline/",import.meta.url);
const read=file=>readFileSync(new URL(file,local));
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");

test("the local water comparison selects the approved Deep Blue tile on the complete stage",{
  skip:!existsSync(new URL("lake-finish/deep.png",local))
},async t=>{
  const board=JSON.parse(readFileSync(new URL("progress.json",import.meta.url)));
  const demo=board.demos.find(d=>d.key==="ashi");
  assert.equal(demo.src,"ashi.html?view=south&tone=deep");
  assert.equal(demo.requires,"generated/projects/skyline/lake-finish/deep.png");
  const scene=JSON.parse(read("history/b43/index.json")),ride=JSON.parse(read("ride/index.json"));
  t.mock.method(globalThis,"fetch",async url=>new Response(readFileSync(new URL(url,import.meta.url))));
  await register(scene,ride);
  assert.equal(sha(read("lake-finish/deep.png")),"a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42");
});

test("both registered terrain studies share all three morning cameras and unmodified captures",{
  skip:!existsSync(new URL("cutbank-smooth.json",local))
},()=>{
  const previous=read("cutbank.json"),updated=read("cutbank-smooth.json");
  assert.equal(sha(previous),"a5d04385571e6ca6db2941a166546386bfcbe312b038bfb00d3a95d8036b28d5");
  assert.equal(sha(updated),"33e809b24e406acd9ee0191b0a9c26b298ad6e6452a2b78eca258d0ba6fa8e12");
  const rows=JSON.parse(previous),after=JSON.parse(updated);
  assert.deepEqual(after.map(r=>r.id),[11,12,34]);
  const camera=({id,guide,photo,sha})=>({id,guide,photo,sha});
  assert.deepEqual(rows.map(camera),after.map(camera));
  for(const row of after){
    assert.equal(sha(read("runs/morning43/"+row.photo)),row.sha);
    assert.ok(row.moved>0);
    assert.notEqual(row.light,row.dark);
  }
});

test("all tones share the same 81° sightline and exactly one texture choice",()=>{
  for(const view of ["lane","bank","south"]){
    for(const metres of [-40,0,40]){
      const control=settings(view,"original",metres);
      assert.equal(control.fov,81);
      assert.equal(control.height,1.4);
      assert.equal(control.lateral,-1.45);
      assert.deepEqual(control.overrides,{});
      for(const tone of ["slate","deep"]){
        assert.deepEqual(settings(view,tone,metres),{...control,overrides:{touge_lake:tone+".png"}});
      }
    }
  }
  assert.equal(settings("bank","slate").yaw,-39);
  assert.equal(settings("south","slate").yaw,-101);
  assert.equal(settings("lane","slate").distance,11679.12169);
  for(const args of [["south","unknown"],["lane","constructor"],["unknown","slate"],["lane","slate",41]]){
    assert.throws(()=>settings(...args),/Lake study/);
  }
});
test("mismatched archive, shoreline and viewpoints fail before loading any tiles",async()=>{
  const water={name:"touge_lake",file:"touge_lake.bin",indices:3672,texture:"touge_lake.png",
    sha256:"9bc6feafd86dd0715b1a6ebb47c882a5b42878ea03c9f875aa0886b1447a1c97",
    texture_sha256:"d701cd6052462d75652d1caa471018a52c9ccf89d401a6f776706813b38a57dd"};
  const scene={project:"skyline",frame:"a4d5ebe7fbf8424ccc68",archive:43,surface:"visual",meshes:[water],
    hashes:{"collision.glb":"eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56"}};
  const ride={frame:scene.frame,path:[[11679.12169,,,,,,,11690.55308],[13779.90761,,,,,,,13792.56736]]};
  for(const change of [{archive:42},{frame:"wrong"},{hashes:{}},{meshes:[water,water]},
    {meshes:[{...water,sha256:"changed"}]},{meshes:[{...water,texture_sha256:"other"}]}]){
    await assert.rejects(register({...scene,...change},ride),/Lake study/);
  }
  await assert.rejects(register(scene,{...ride,path:ride.path.slice(1)}),/Lake study/);
});
