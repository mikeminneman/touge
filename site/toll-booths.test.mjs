import test from "node:test";
import assert from "node:assert/strict";
import {checkFrame,groundPlane,localMesh,preset,presets,projection,rideLink,axes} from "./toll-booths-model.mjs";

const mock={
  forward:[0,-1],left:[1,0],origin:[234,-8700,14],ground:[.03,-.017],
  width:17.4,length:15.6,rise:8.8,clearance:4.6,setback:.5,cabin:[0,.3,1.5],cabinSize:[4.8,1.6,2.5]
};
function box(group,[a,b,h],[u,v,w]){
  const points=[];
  for(const x of [-a/2,a/2])for(const y of [-b/2,b/2])for(const z of [-h/2,h/2])
    points.push(x+u,y+v,z+w,0,0,1,0,0);
  return {group,points};
}
const rows=[
  box("roof",[mock.length,mock.width,mock.rise],[0,0,mock.rise/2]),
  box("island",[23,2,.45],[0,0,.225]),
  box("booth",mock.cabinSize,mock.cabin),
  box("booth",[.3,.4,.9],[2.5,.2,3.4]),
  box("booth",[3.5,1.2,2.4],[0,-5.4,1.2])
];

test("station basis is right-handed and orthonormal, dimensions are finite",()=>{
  checkFrame(mock);
  for(const change of [{left:[-1,0]},{left:[0,-1]},{origin:[0,0]},{forward:[.5,0]},
    {cabinSize:[0,1,1]},{rise:Infinity},{ground:[0,NaN]}]){
    assert.throws(()=>checkFrame({...mock,...change}),/Invalid station/);
  }
});

test("only positions translate into the local roof frame, preserving UV, normals and face order",()=>{
  const bytes=new ArrayBuffer(32*3+12);
  new Float32Array(bytes).set([
    236,-8703,15, 0,-1,0, 0,0, 236,-8703,16, 0,-1,0, 1,0, 235,-8703,16, 0,-1,0, 1,1
  ]);
  new Uint32Array(bytes,96).set([0,1,2]);
  const spec={vertices:3,triangles:1};
  const {points,faces}=localMesh(bytes.slice(),spec,mock);
  assert.deepEqual([...points],[3,2,1,1,0,0,0,0, 3,2,2,1,0,0,1,0, 3,1,2,1,0,0,1,1]);
  assert.deepEqual([...faces],[0,1,2]);
  assert.throws(()=>localMesh(bytes.slice(),spec,{...mock,origin:[0,0,0]}),/outside/);
  assert.throws(()=>localMesh(bytes.slice(0,96),spec,mock),/mesh size/);
  new Uint32Array(bytes,96)[2]=3;
  assert.throws(()=>localMesh(bytes,spec,mock),/mesh index/);
});

test("the inspection ground follows both measured slopes",()=>{
  const {points}=groundPlane(mock.ground);
  for(let i=0;i<points.length;i+=8)
    assert.ok(Math.abs(points[i+2]-points[i]*mock.ground[0]-points[i+1]*mock.ground[1])<1e-6);
});

function clip(m,xyz){
  const v=[...xyz,1];
  const q=[0,1,2,3].map(i=>v.reduce((sum,x,j)=>sum+x*m[4*j+i],0));
  assert.ok(q[3]>0);
  return q.slice(0,3).map(x=>x/q[3]);
}

test("presets frame island tips, lights and both counters on narrow and wide screens",()=>{
  for(const aspect of [.72,1,1.85,2.6])for(const key of Object.keys(presets)){
    const camera=preset(key,mock,aspect,rows),mat=projection(camera,aspect);
    const expected=key==="cabin"? rows.slice(2,4) : key==="counter"?rows.slice(2):rows;
    for(const {points} of expected)for(let i=0;i<points.length;i+=8){
      const pos=clip(mat,points.slice(i,i+3));
      assert.ok(pos.every(n=>Math.abs(n)<=1),key+" "+aspect+" "+pos);
    }
    if(key==="approach"||key==="reverse"){
      const {back}=axes(camera.yaw,camera.tilt);
      const [x,y,z]=camera.target.map((a,i)=>a+back[i]*camera.distance);
      assert.ok(Math.abs(z-x*mock.ground[0]-y*mock.ground[1]-1.65)<.00001);
    }
  }
});

test("positive X faces the overview and the canopy legend reads in increasing local Y",()=>{
  const view=preset("whole",mock,1.8,rows), matrix=projection(view,1.8);
  assert.ok(axes(view.yaw,view.tilt).back[0]>0);
  assert.ok(clip(matrix,[0,1,4])[0]>clip(matrix,[0,-1,4])[0]);
});

test("both ride links opt in to the same local Build 43 study at the correct camera",()=>{
  for(const [key,view] of [["hakone","hakoneSign"],["minami","southSign"]]){
    const url=new URL(rideLink(key),"http://127.0.0.1:8711/");
    assert.equal(url.pathname,"/pass.html");
    assert.deepEqual(Object.fromEntries(url.searchParams),{
      project:"skyline",layer:"reference",vs:"43",study:"booths",gate:"both",view,map:"0",tolls:"1"
    });
  }
});
