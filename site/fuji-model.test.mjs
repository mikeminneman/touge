import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {direction,frustum,readPath,readSites,shots,sightline,start} from "./fuji-model.mjs";
import {unpack} from "./stage-model.mjs";

const close=(a,b,tol=1e-9)=>assert.ok(Math.abs(a-b)<tol,a+" expected near "+b);
const path=[[0,20,30,2],[5,20,35,2.5],[20,20,50,4]];
const encode=rows=>new Float32Array(rows.flat()).buffer;
const index={pathRows:3,total:20};
const settings={yaw:0,pitch:0,height:1.32,lateral:0};

test("forward and reverse cameras share a survey position and reverse the grade and lateral offset",()=>{
  const paths=readPath(encode(path),index);
  assert.deepEqual(paths.path,path);
  assert.deepEqual(paths.reverse,[[0,20,50,4],[15,20,35,2.5],[20,20,30,2]]);
  for(const d of [0,3,5,8.5,20]){
    const a=direction(paths,d,false,settings), b=direction(paths,d,true,settings);
    const eye=[20,30+d,3.32+d/10];
    for(let i=0;i<3;i++){
      close(a.eye[i],eye[i]);close(b.eye[i],eye[i]);
      close(a.forward[i],-b.forward[i]);close(a.right[i],-b.right[i]);
    }
    close(a.forward[2]/a.forward[1],.1);
  }
  const right={...settings,lateral:1.4,yaw:90};
  close(direction(paths,8,false,right).eye[0],21.4);
  close(direction(paths,8,true,right).eye[0],18.6);
  assert.ok(direction(paths,8,false,right).forward[0]>.99);
});

test("a path needs complete finite rows, increasing stations and the original survey extent",()=>{
  assert.throws(()=>readPath(encode(path).slice(0,-4),index));
  assert.throws(()=>readPath(encode([path[0]]),{pathRows:1,total:0}));
  for(const total of [undefined,NaN,Infinity,0,-1,"20"])
    assert.throws(()=>readPath(encode(path),{...index,total}));
  assert.throws(()=>readPath(encode(path),{...index,pathRows:"3"}));
  assert.throws(()=>readPath(encode(path).slice(0,-4),{...index,pathRows:2.75}));
  for(const [i,j,x] of [[0,0,1],[1,0,0],[1,0,21],[2,0,19.99],[1,3,NaN],[2,1,Infinity]]){
    const rows=structuredClone(path);
    rows[i][j]=x;
    assert.throws(()=>readPath(encode(rows),index));
  }
  // Binary stations are float32, while the dashboard keeps the double-precision total.
  const total=13996.757395;
  assert.equal(readPath(encode([...path.slice(0,2),[total,20,50,4]]),{...index,total}).total,total);
});

test("URL camera overrides keep distance, lens and split within the review bounds",()=>{
  const state=start("?m=99999&back=0&yaw=-220&pitch=60&fov=110&split=-1&profile=lean&compare=snow",14000);
  assert.deepEqual([state.d,state.back,state.yaw,state.pitch,state.fov,state.split],
    [14000,false,-170,18,100,0]);
  assert.equal(state.compare,"snow");
  const shot=shots.findIndex(([name])=>name==="Right glance");
  const fallback=start("?view="+shot+"&m=NaN&yaw=Infinity",14000);
  assert.equal(fallback.d,3200);
  close(fallback.yaw,69.41);
});

const north={eye:[5,-4,2],forward:[0,1,0],right:[1,0,0],up:[0,0,1]};
test("sightlines use horizontal distance and lens angle, including off-screen bearings",()=>{
  const elevated=sightline(north,[5,1996,2002],90);
  close(elevated.elevation,45);close(elevated.km,2);close(elevated.u,.5);
  for(const side of [-1,1]){
    const target=[5+10*side,6,2];
    const edge=sightline(north,target,90);
    close(edge.yaw,45*side);close(edge.u,(side+1)/2);
    assert.ok(side*(sightline(north,target,60).u-.5)>.5);
  }
  assert.equal(sightline(north,[6,-7,2],80).u,null);
});

test("sphere culling keeps partial batches across lateral, vertical, near and distance planes",()=>{
  const sees=frustum(north,90,2);
  for(const side of [-1,1]){
    // At depth 10 the viewport spans +/-10 horizontally and +/-5 vertically.
    assert.ok(sees(5+side*11.4,6,2,1));
    assert.ok(!sees(5+side*11.5,6,2,1));
    assert.ok(sees(5,6,2+side*6.1,1));
    assert.ok(!sees(5,6,2+side*6.2,1));
  }
  assert.ok(sees(5,-4.5,2,1));
  assert.ok(!sees(5,-5.1,2,1));
  assert.ok(sees(5,96.5,2,1,100));
  assert.ok(!sees(5,97.1,2,1,100));
  assert.ok(sees(5,30000,2,1));
});

test("planting keeps double precision, valid kinds and the exact lean subset size",()=>{
  const rows=[[1/3,2,-3,.8,1.2,1,123,0],[8,9,5,.4,.5,2,456,1]];
  const buffer=rows=>new Float64Array(rows.flat()).buffer;
  const counts={mixed:2,lean:1};
  assert.deepEqual(readSites(buffer(rows),counts),rows);
  assert.throws(()=>readSites(buffer(rows),{...counts,lean:2}));
  assert.throws(()=>readSites(buffer(rows).slice(8),counts));
  for(const [i,x] of [[0,NaN],[3,0],[4,-1],[5,3],[6,Infinity],[7,.5]]){
    const bad=structuredClone(rows);
    bad[0][i]=x;
    assert.throws(()=>readSites(buffer(bad),counts));
  }
});

// Independent two-sided segment/triangle test against the survey ground only.
function screened({points:p,faces},eye,target){
  const [x,y,z]=target.map((v,i)=>v-eye[i]);
  for(let i=0;i<faces.length;i+=3){
    const a=8*faces[i],b=8*faces[i+1],c=8*faces[i+2];
    const bx=p[b]-p[a],by=p[b+1]-p[a+1],bz=p[b+2]-p[a+2];
    const cx=p[c]-p[a],cy=p[c+1]-p[a+1],cz=p[c+2]-p[a+2];
    const hx=y*cz-z*cy,hy=z*cx-x*cz,hz=x*cy-y*cx;
    const det=bx*hx+by*hy+bz*hz;
    if(Math.abs(det)<1e-9)continue;
    const sx=eye[0]-p[a],sy=eye[1]-p[a+1],sz=eye[2]-p[a+2];
    const u=(sx*hx+sy*hy+sz*hz)/det;
    if(u<0||u>1)continue;
    const qx=sy*bz-sz*by,qy=sz*bx-sx*bz,qz=sx*by-sy*bx;
    const v=(x*qx+y*qy+z*qz)/det;
    if(v<0||u+v>1)continue;
    const t=(cx*qx+cy*qy+cz*qz)/det;
    if(t>0&&t<1)return true;
  }
  return false;
}

const study=new URL("generated/skyline-art/v5/index.json",import.meta.url);
test("registered Skyline shots distinguish a bank-screened summit from an open sightline",
  {skip:!existsSync(study)},()=>{
    const meta=JSON.parse(readFileSync(study));
    const read=file=>{
      const data=readFileSync(new URL(file,study));
      return data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
    };
    const paths=readPath(read("path.bin"),meta);
    const mesh=meta.meshes.find(m=>m.kind==="ground");
    const ground=unpack(read(mesh.file),mesh);
    const summit=[20674.427934839438,-70886.67185253251,3776].map((x,i)=>x-meta.origin[i]);
    for(const [name,back,u,hidden] of [
      ["Open ridge",true,.422,false],
      ["Southbound glimpse",false,.950,false],
      ["Screened bend",false,.823,true],
      ["Right glance",false,.5,false],
    ]){
      const id=shots.findIndex(s=>s[0]===name);
      assert.ok(id>=0,name);
      const state=start("?view="+id,meta.total);
      assert.equal(state.back,back);
      const pose=direction(paths,state.d,state.back,state);
      close(sightline(pose,summit,state.fov).u,u,.005);
      assert.ok(frustum(pose,state.fov,16/9)(...summit,0),name);
      assert.equal(screened(ground,pose.eye,summit),hidden,name);
    }
  });
