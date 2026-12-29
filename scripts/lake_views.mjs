// Local-only sightline review. Uses the same camera and tree stand-ins as pass.html.
import {readFileSync,writeFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
import {camera,unpack} from "../site/stage-model.mjs";
import {sameScene} from "../site/pass.js";
import {trees} from "../site/stage-render.js";
import {groundCover} from "../site/cover-proxy.mjs";

// Binary spatial subdivision. All inputs are local ENU with eight floats per
// viewer vertex. Keep the vertex and triangle buffers shared with the caller.
export function occluder({points:p,faces:f}){
  if(p.length%8||f.length%3||!f.length)throw Error("Invalid sight mesh");
  const ids=Uint32Array.from({length:f.length/3},(_,i)=>i*3);
  function build(a,b){
    const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
    for(let i=a;i<b;i++){
      for(let j=ids[i];j<ids[i]+3;j++){
        const k=8*f[j];
        for(let t=0;t<3;t++){
          const v=p[k+t];
          lo[t]=Math.min(lo[t],v);
          hi[t]=Math.max(hi[t],v);
        }
      }
    }
    if(!lo.every(Number.isFinite)||!hi.every(Number.isFinite))throw Error("Bad sight vertex");
    const node={a,b,lo,hi};
    if(b-a<=16)return node;
    let axis=0;
    for(let i=1;i<3;i++)if(hi[i]-lo[i]>hi[axis]-lo[axis])axis=i;
    const split=1.5*(lo[axis]+hi[axis]);
    let m=a;
    for(let i=a;i<b;i++){
      const j=ids[i];
      if(p[8*f[j]+axis]+p[8*f[j+1]+axis]+p[8*f[j+2]+axis]<split){
        ids[i]=ids[m];ids[m++]=j;
      }
    }
    // Avoid deep recursion for coincident faces and long thin triangles.
    if(Math.min(b-m,m-a)<(b-a)/16)m=(a+b)>>1;
    node.left=build(a,m);
    node.right=build(m,b);
    return node;
  }
  const root=build(0,ids.length);
  return (eye,dir)=>{
    const [dx,dy,dz]=dir;
    function hit(node){
      let start=0,end=1;
      for(let k=0;k<3;k++){
        const l=node.lo[k]-eye[k],h=node.hi[k]-eye[k];
        if(!dir[k]){
          if(l>0||h<0)return false;
        }else{
          const x=l/dir[k],y=h/dir[k];
          start=Math.max(start,Math.min(x,y));
          end=Math.min(end,Math.max(x,y));
          if(end<start)return false;
        }
      }
      if(node.left)return hit(node.left)||hit(node.right);
      // Double-sided Möller–Trumbore. Exclude endpoints and degenerate faces.
      for(let i=node.a;i<node.b;i++){
        const j=ids[i],a=8*f[j],b=8*f[j+1],c=8*f[j+2];
        const x=p[b]-p[a],y=p[b+1]-p[a+1],z=p[b+2]-p[a+2];
        const l=p[c]-p[a],m=p[c+1]-p[a+1],n=p[c+2]-p[a+2];
        const rx=dy*n-dz*m,ry=dz*l-dx*n,rz=dx*m-dy*l;
        const det=x*rx+y*ry+z*rz;
        if(Math.abs(det)<1e-10)continue;
        const ex=eye[0]-p[a],ey=eye[1]-p[a+1],ez=eye[2]-p[a+2];
        const u=(ex*rx+ey*ry+ez*rz)/det;
        if(u<0||u>1)continue;
        const tx=ey*z-ez*y,ty=ez*x-ex*z,tz=ex*y-ey*x;
        const v=(dx*tx+dy*ty+dz*tz)/det;
        if(v<0||u+v>1)continue;
        const t=(l*tx+m*ty+n*tz)/det;
        if(t>1e-8&&t<1-1e-8)return true;
      }
      return false;
    }
    return hit(root);
  };
}

// Test the water triangles themselves at the centres of equal-area grid cells.
export function samples(mesh,step){
  if(!Number.isFinite(step)||step<1)throw Error("Invalid water spacing");
  const {points:p}=mesh, inside=occluder(mesh);
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
  for(let i=0;i<p.length;i+=8)for(let j=0;j<3;j++){
    lo[j]=Math.min(lo[j],p[i+j]);hi[j]=Math.max(hi[j],p[i+j]);
  }
  if(hi[2]-lo[2]>.01)throw Error("Expected flat water");
  const first=v=>(Math.ceil(v/step-.5)+.5)*step, out=[];
  for(let x=first(lo[0]);x<=hi[0];x+=step)for(let y=first(lo[1]);y<=hi[1];y+=step){
    if(inside([x,y,lo[2]+1],[0,0,-2]))out.push([x,y,lo[2]]);
  }
  if(!out.length)throw Error("No water samples");
  return out;
}

function mesh(root,spec){
  if(!/^[a-zA-Z0-9_-]+\.bin$/.test(spec.file))throw Error("Invalid mesh path");
  const bytes=readFileSync(join(root,spec.file));
  if(createHash("sha256").update(bytes).digest("hex")!==spec.sha256)
    throw Error("Changed archive mesh "+spec.file);
  const data=bytes.byteLength===bytes.buffer.byteLength ? bytes.buffer :
    bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
  return unpack(data,spec);
}

export function scan(ride,scene,root,step=100){
  if(!sameScene(ride,scene)||ride.project!==scene.project||scene.axes!=="ENU"||
     scene.surface!=="visual"||!Number.isInteger(scene.archive)||!scene.hashes?.report)
    throw Error("Expected matching visual archive and survey");
  const groups=[[],[],[]];
  let lake;
  for(const spec of scene.meshes){
    const data=mesh(root,spec);
    if(spec.kind==="water"){
      if(lake)throw Error("Multiple water surfaces");
      lake=samples(data,step);continue;
    }
    const tier=spec.name==="touge_grove"?2:
      ["vista","road","paint","ground","lining"].includes(spec.kind)?0:1;
    groups[tier].push(occluder(data));
  }
  if(!lake)throw Error("No water in archive");
  for(const data of [...trees(scene.trees),...groundCover(scene.cover||[])])
    if(data.faces.length)groups[2].push(occluder(data));
  const rows=[];
  const lens={height:1.4,lateral:-1.45,yaw:0,pitch:-6,fov:81};
  for(const point of ride.path){
    if(rows.length&&point[0]<rows.at(-1).distance+9.9)continue;
    const {eye,forward,right,up}=camera(ride.path,point[0],lens);
    const row={distance:point[0],guide:point[7]??point[0],ground:0,built:0,visible:0,front:0};
    let sumX=0,sumY=0;
    const tan=Math.tan(lens.fov*Math.PI/360);
    for(const target of lake){
      const ray=target.map((x,i)=>x-eye[i]);
      if(groups[0].some(fn=>fn(eye,ray)))continue;
      row.ground++;
      if(groups[1].some(fn=>fn(eye,ray)))continue;
      row.built++;
      if(groups[2].some(fn=>fn(eye,ray)))continue;
      row.visible++;
      const dot=v=>ray[0]*v[0]+ray[1]*v[1]+ray[2]*v[2];
      const w=dot(forward)*tan;
      if(Math.abs(dot(right))<=w&&Math.abs(dot(up))<=w*9/16)row.front++;
      sumX+=ray[0];sumY+=ray[1];
    }
    if(row.visible)row.yaw=Math.round(Math.atan2(sumX*right[0]+sumY*right[1],
      sumY*right[0]-sumX*right[1])*180/Math.PI);
    rows.push(row);
  }
  return {project:ride.project,archive:scene.archive,report:scene.hashes.report,
    frame:ride.frame,targets:lake.length,step,lens,rows,credits:scene.sources};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [project,build,out]=process.argv.slice(2);
  if(!/^[a-zA-Z0-9_-]+$/.test(project||"")||!/^b[1-9]\d{0,3}$/.test(build||"")||!out)
    throw Error("Usage: node scripts/lake_views.mjs PROJECT bNUMBER OUTPUT.json");
  const dir=join("site/generated/projects",project),root=join(dir,"history",build);
  const index=folder=>JSON.parse(readFileSync(join(folder,"index.json"),"utf8"));
  const scene=index(root);
  if("b"+scene.archive!==build||scene.project!==project)throw Error("Wrong archive");
  const result=scan(index(join(dir,"ride")),scene,root);
  writeFileSync(out,JSON.stringify(result)+"\n",{flag:"wx"});
  console.log(result.targets,"water samples,",result.rows.length,"cameras");
  for(const key of ["ground","built","visible","front"]){
    const candidates=result.rows.filter(r=>r[key]>0).sort((a,b)=>b[key]-a[key]);
    console.log(key,candidates.length,candidates[0]);
  }
}
