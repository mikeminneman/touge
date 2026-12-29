import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {forestPair,matchForest} from "./grove-study.mjs";
import {promptAt} from "./drive-check.mjs";

const hash=n=>n.toString(16).padStart(64,"0");

function example(){
  const base={stage:hash(1),collision:hash(2),triangles:2,size:7,trees:8,plants:5};
  const builds=[{...base,number:5,manifest:hash(3),preview:hash(4),features:["Muted white lines"]},
    {...base,number:11,manifest:hash(5),preview:hash(6),features:["Muted white lines","Grove colour trial"],
     control:{check:"ridge",number:5}}];
  const [before,after]=builds.map((r,i)=>({
    project:"skyline",archive:r.number,frame:"origin",
    hashes:{"stage.json":r.stage,"collision.glb":r.collision,
      "render/touge_grove.dds":hash(7),"render/touge_grove.glb":hash(8)},
    meshes:[{name:"touge_grove",kind:"vista",texture:"touge_grove.png",file:"touge_grove.bin",
      indices:15,vertices:6,sha256:hash(9),texture_sha256:hash(10+i)}]
  }));
  after.hashes["render/touge_grove_finish.dds"]=hash(12);
  after.hashes["render/touge_grove_finish.json"]=hash(13);
  after.grove_finish={outside_identical:true,stage_sha256:hash(1),reference_sha256:hash(3),sha256:hash(13),
    png_sha256:hash(11),source_sha256:hash(7),texture_sha256:hash(12),glb_sha256:hash(8)};
  return {history:{builds},before,after};
}

test("both cameras follow the named control and keep the paint comparison separate",()=>{
  const {history,before,after}=example(),trial=history.builds[1];
  const [a,b]=matchForest(forestPair(history,11),before,after);
  assert.equal(a.texture,b.texture);
  assert.notEqual(a.texture_sha256,b.texture_sha256);
  const links=promptAt(250,trial,history).references.map(([,url])=>new URL(url,"http://localhost/").searchParams);
  assert.equal(links.length,3);
  assert.equal(links[0].get("prior"),"50");
  for(const url of links.slice(1)){
    assert.equal(url.get("layer"),"reference");
    assert.equal(url.get("vs"),"11");
    assert.equal(url.get("study"),"forest");
    assert.equal(url.has("prior"),false);
  }
  assert.equal(links[1].get("forest"),"65");
  assert.equal(links[2].get("forest"),"8");
  assert.equal(links[2].get("view"),"back");
  assert.equal(links[2].get("m"),"620");
});

test("stale or ambiguous registrations never offer a forest comparison",()=>{
  for(const edit of [
    (a,b)=>b.control.check="paint",(a,b)=>b.control.number=10,
    a=>delete a.preview,(a,b)=>b.features.push("Another change"),
    a=>a.size++,a=>a.trees++,a=>a.stage=hash(14),
    (a,b,rows)=>rows.push({...a,number:9}), (a,b,rows)=>rows.push({...b})
  ]){
    const {history:h}=example();
    edit(...h.builds,h.builds);
    assert.throws(()=>forestPair(h,11));
    assert.equal(promptAt(250,h.builds[1],h).references.length,1);
  }
});

test("reject an unrelated package, mesh, source or atlas",()=>{
  for(const edit of [
    (a,b)=>b.grove_finish.outside_identical=false,(a,b)=>b.grove_finish.reference_sha256=hash(44),
    (a,b)=>b.grove_finish.texture_sha256=hash(7),a=>a.hashes["render/touge_grove.dds"]=hash(0),
    a=>a.frame="elsewhere",a=>a.archive=10,a=>a.meshes[0].sha256=hash(77),
    (a,b)=>b.meshes[0].texture_sha256=hash(10),a=>a.meshes.push(a.meshes[0]),
    a=>a.meshes[0].texture="../touge_grove.png"
  ]){
    const {history,before,after}=example();
    edit(before,after);
    assert.throws(()=>matchForest(forestPair(history,11),before,after));
  }
});

const root=new URL("./generated/projects/skyline/",import.meta.url);
const read=path=>readFileSync(new URL(path,root));
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const history=existsSync(new URL("builds.json",root))?JSON.parse(read("builds.json")):null;
const trials=history?.builds.filter(b=>b.control?.check==="ridge" && b.preview)??[];
test("local archived forest meshes and both same-name images match their own build",{skip:!trials.length},()=>{
  for(const row of trials){
    const pair=forestPair(history,row.number);
    const folder=i=>"history/b"+pair[i].number+"/";
    const indices=pair.map((r,i)=>{
      const data=read(folder(i)+"index.json");
      assert.equal(sha(data),r.preview);
      return JSON.parse(data);
    });
    matchForest(pair,...indices).forEach((m,i)=>{
      assert.equal(sha(read(folder(i)+m.file)),m.sha256);
      assert.equal(sha(read(folder(i)+m.texture)),m.texture_sha256);
    });
  }
});
