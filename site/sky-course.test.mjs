import test from "node:test";
import assert from "node:assert/strict";
import {control,groundFragment} from "./growth-shaders.mjs";
import {runoffVertex,attachRunoff} from "./sky-runoff.mjs";
import {wireSources} from "./sky-wire.mjs";
import {directional} from "./sky-shadow.mjs";
import {root} from "./growth-model.mjs";
import {courseVertex,courseShader,courseIndex,courseBytes,courseMap,bindCourse} from "./sky-course.mjs";

test("Only unallocated asphalt shares in the enabled candidate receive the signal",()=>{
  const wet=runoffVertex(control.groundVertex),candidate=courseVertex(wet);
  assert.doesNotMatch(wet+control.groundFragment,/courseAttr|courseStudy/);
  assert.match(candidate,/shares=mask;[\s\S]*if\(courseStudy&&\(slot==2\|\|slot==11\)&&all\(equal\(mask,vec4\(0\.\)\)\)\)shares\.r=courseAttr;/);
  assert.match(candidate,/runoffSignal=runoffAttr;/);
  assert.match(candidate,/gl_Position=project\(position\);/);
  assert.throws(()=>courseVertex(candidate),/Changed/);
  assert.throws(()=>courseVertex(control.groundVertex),/Changed/);
  const [wire]=wireSources(...directional(candidate,groundFragment,"ground"));
  assert.deepEqual([...wire.matchAll(/layout\(location=(\d+)\)/g)].map(m=>+m[1]).sort((a,b)=>a-b),
    [0,1,2,3,4,5,6,7,8,9,10]);
  assert.match(wire,/slot=31/);
  assert.doesNotMatch(wire,/shares\.r=courseAttr/);
  assert.match(courseShader,/face!=2&&face!=11/);
  assert.match(courseShader,/signal<=0\.\|\|d>=104\./);
  assert.doesNotMatch(courseShader,/texture|sampler|gl_Position/);
});

test("Unregistered cell revisions, missing asphalt, stale index order and offsets fail",()=>{
  const terrain=Array.from({length:144},(_,i)=>({id:String(i),file:"v"+i,parts:[[2,i<143?4800:5960,3]]}));
  const meta={id:"bceeb93f22d4a11d",mesh:"road",frame:"origin",terrain};
  const doc={...meta,schema:1,parent:"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    packet:{compressed:true,bytes:315250,size:692360,
      file:"46da090e631e80820497fa86b94c3f6d98b0983d3b9eeb5d5cf7395d3392f2a3.bin"},
    cells:terrain.map((r,i)=>[r.id,i<8?[r.file,"extra"+i]:[r.file],[[2,r.parts[0][1],3,4800*i]]])};
  assert.equal(courseIndex(meta,doc).size,144);
  for(const change of [d=>d.id="old",d=>d.schema=2,d=>d.mesh="new",d=>d.packet.file="new",
    d=>d.frame="moved",d=>d.cells.reverse(),d=>d.cells[0][1].pop(),
    d=>d.cells[0][1][1]="v0",d=>d.cells[0][2][0][3]++,d=>d.cells[4][2][0][2]+=3]){
    const bad=structuredClone(doc);
    change(bad);assert.throws(()=>courseIndex(meta,bad));
  }
});

test("Indexed placement follows the actual alternate VAO and skips paint, walls and soil",()=>{
  const row={id:"1",versions:["a","b"],groups:[[2,2,3,0],[11,1,6,2]]};
  const record={id:"1",file:"a",parts:[[1,1],[2,2,3],[6,1],[11,1,6],[13,1]]};
  const bytes=new Uint8Array([128,136,75]);
  const read=other=>Array.from(courseBytes(bytes,row,{...record,...other}));
  assert.deepEqual(read({}),[0,128,136,0,75,0]);
  assert.deepEqual(read({file:"b",parts:[[1,4],...record.parts.slice(1)]}),[0,0,0,0,128,136,0,75,0]);
  for(const change of [{file:"c"},{id:"2"},{parts:record.parts.slice(0,3)},{parts:[[2,2,6]]},
    {parts:[[2,3,3]]},{parts:record.parts.toReversed()}])assert.throws(()=>read(change));
  assert.throws(()=>courseBytes(bytes.slice(1),row,record));
});

function driver(){
  const state={vao:"keep",vbo:"save",bindings:[],released:0};
  const gl={ARRAY_BUFFER_BINDING:"vbo",VERTEX_ARRAY_BINDING:"vao",UNSIGNED_BYTE:"byte",NO_ERROR:0,
    getParameter:k=>state[k],createBuffer:()=>({}),bindVertexArray:v=>state.vao=v,
    bindBuffer:(k,v)=>state.vbo=v,deleteBuffer:()=>state.released++,bufferData(){},
    vertexAttribPointer:(...args)=>state.bindings.push([state.vao,...args]),
    enableVertexAttribArray(){},disableVertexAttribArray(){},isContextLost:()=>false,getError:()=>0};
  return {gl,state};
}

test("Runoff and course can bind and unbind in either order without touching the original VAO",()=>{
  for(const order of [[bindCourse,attachRunoff],[attachRunoff,bindCourse]]){
    const {gl,state}=driver();
    let calls=0,disposed=0;
    const geo={vao:"target",dispose(){disposed++;}},data=new Uint8Array(4);
    assert.throws(()=>bindCourse({...gl,getError:()=>1},geo,data,()=>calls++),/upload failed/);
    assert.equal(state.released,1);
    for(const bind of order)bind(gl,geo,data,()=>calls++);
    assert.deepEqual(state.bindings.slice(1).sort((a,b)=>a[1]-b[1]),
      [["target",5,2,"byte",true,2,0],["target",10,1,"byte",true,1,0]]);
    assert.deepEqual([state.vao,state.vbo],["keep","save"]);
    geo.dispose();geo.dispose();
    assert.deepEqual([state.released,calls,disposed],[3,2,1]);
  }
});

test("Local V9 replay validates every shared XY code and eight alternative VAOs",
  {skip:process.env.TOUGE_COURSE_REPLAY!=="1"},async t=>{
    const {readFileSync}=await import("node:fs");
    const {inflateSync}=await import("node:zlib");
    const folder=".work/skyline/lab/course/",base="site/"+root;
    const read=path=>JSON.parse(readFileSync(path));
    const meta=read(base+"index.json"),doc=read(folder+"lab-course.json");
    const index=courseIndex(meta,doc),field=inflateSync(readFileSync(folder+doc.packet.file));
    const {gl,state}=driver(),map=courseMap(gl,meta);
    t.mock.method(globalThis,"fetch",async url=>{
      assert.ok([root+"lab-course.json",root+doc.packet.file].includes(url));
      return new Response(readFileSync(folder+url.slice(root.length)));
    });
    assert.throws(()=>map.attach([]),/Load/);
    const [load,reload]=await Promise.all([map.load(),map.load()]);
    assert.ok(load>315250);assert.equal(reload,0);
    const records=meta.terrain.filter(r=>index.has(r.id));
    for(const label of ["toe","plinth","stone","rubble","bench","terrace"])
      records.push(...read(base+"lab-"+label+".json").cells.map(c=>c.cell));
    const seen=new Map();
    for(const record of records){
      const row=index.get(record.id);
      const data=courseBytes(field,row,record);
      const raw=inflateSync(readFileSync(base+record.file));
      let p=0,offset=0;
      for(const [slot,n,k] of record.parts){
        for(let i=0;i<n;i++){
          const code=data[offset+i];
          if(slot!==2&&slot!==11){assert.equal(code,0);continue;}
          const at=p+i*28,xy=raw.toString("hex",at,at+8);
          assert.equal(raw.readUInt32LE(at+24),0);
          assert.ok(code>0);
          if(seen.has(xy))assert.equal(seen.get(xy),code);
          else seen.set(xy,code);
        }
        p+=n*28+k*4;offset+=n;
      }
      const geo={record,vao:record.id,dispose(){}},tile={geo,record,dist:100};
      map.attach([{...tile,dist:226},{...tile,sky:true}]);
      assert.equal(map.resident,field.length);
      map.attach([tile,tile]);
      assert.equal(map.resident,field.length+data.length);
      geo.dispose();
      assert.equal(map.resident,field.length);
    }
    assert.equal(state.bindings.length,152);
    assert.equal(seen.size,557349);
});
