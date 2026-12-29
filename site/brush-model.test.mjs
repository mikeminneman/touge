import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {groups,replaceRoots,decode,sameRoots} from "./brush-model.mjs";

test("one original plant per registered tall bamboo proposal",()=>{
  const positions=Array.from({length:64},(_,i)=>[i,0,0,.1,1]);
  const pilot={frame:"a",stage_plan:"x",positions};
  const brush={frame:"a",plan:"x",rows:positions.map(([x])=>[x,0,.02,.7,1,2,1,"bamboo"])};
  brush.rows.push([42,2,.02,.7,1,2,1,"wood"]);
  assert.deepEqual(replaceRoots(brush,pilot),[brush.rows.at(-1)]);
  for(const patch of [{frame:"x"},{stage_plan:"old"},{positions:positions.map(()=>positions[0])}])
    assert.throws(()=>replaceRoots(brush,{...pilot,...patch}));
  brush.rows[0][7]="wood";
  assert.throws(()=>replaceRoots(brush,pilot));
});

test("two detail ranges protect edge silhouettes and cull distant or rear clumps",()=>{
  const camera={eye:[0,0,1],forward:[0,1,0],right:[1,0,0],up:[0,0,1]};
  const roots=[[0,21],[0,23],[0,151],[0,-4],[11,10],[14,10]].map(([x,y])=>[x,y,0,1,1]);
  assert.deepEqual(groups(roots,camera,90,1),[[roots[0],roots[4]],[roots[1]]]);
});

const base=new URL("./generated/projects/skyline/brush/plants/",import.meta.url);
test("model catalogue and stages load the same GLB bytes",{skip:!existsSync(new URL("instances.json",base))},()=>{
  const load=name=>readFileSync(new URL(name,base));
  const index=JSON.parse(load("plants.json")),pilot=JSON.parse(load("instances.json"));
  assert.equal(Object.keys(index).length,6);
  for(const plant of Object.values(index)){
    assert.equal(plant.files.length,4);
    for(const record of plant.files){
      const raw=load(record.file),buf=raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length);
      assert.equal(createHash("sha256").update(raw).digest("hex"),record.sha256);
      const model=decode(buf);
      assert.equal(model.indices.length,3*record.triangles);
      assert.equal(model.points.length,3*record.vertices);
      assert.ok(model.indices.every(i=>i<record.vertices));
      assert.throws(()=>decode(buf.slice(0,-1)));
    }
  }
  assert.equal(pilot.mesh_sha256,index.bamboo.files[0].sha256);
  assert.equal(pilot.reduced_sha256,index.bamboo.files[1].sha256);
  const brush=JSON.parse(load("../brush.json"));
  assert.equal(replaceRoots(brush,pilot).length,brush.rows.length-64);
});

test("the Minami density comparison keeps every transform",{skip:!existsSync(new URL("thicket.json",base))},()=>{
  const load=name=>readFileSync(new URL(name,base));
  const dense=JSON.parse(load("thicket.json")),first=JSON.parse(load("instances.json"));
  sameRoots(first,dense);
  for(const key of ["mesh","reduced"]){
    const raw=load(dense[key]);
    assert.equal(createHash("sha256").update(raw).digest("hex"),dense[key+"_sha256"]);
    const model=decode(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length));
    assert.equal(model.indices.length/3,key==="mesh"?3528:900);
  }
  for(const k of ["frame","stage_plan","original"])assert.throws(()=>sameRoots(first,{...dense,[k]:"moved"}));
  dense.positions[0][2]+=.1;
  assert.throws(()=>sameRoots(first,dense));
});
