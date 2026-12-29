// Screen additive brush against the existing Build 43 lake sweep. Input and
// output positions are local east, north, up metres from the preview origin.
import {createHash} from "node:crypto";
import {existsSync,readFileSync,writeFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {camera,unpack} from "../site/stage-model.mjs";
import {sameScene,stripeAt} from "../site/pass.js";
import {trees} from "../site/stage-render.js";
import {groundCover} from "../site/cover-proxy.mjs";
import {checkExtent,gap} from "./lake_opening.mjs";
import {occluder,samples} from "./lake_views.mjs";

const indexHash="33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58";
const rideHash="2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51";
const pad=.25;

function checked(file,digest) {
  const bytes=readFileSync(file);
  if(createHash("sha256").update(bytes).digest("hex")!==digest)
    throw Error("Changed lake control "+file);
  return bytes;
}

export function envelopes(doc,frame) {
  if(!frame||doc.frame!==frame||doc.preview!==indexHash||doc.archive!==43||
     !Array.isArray(doc.rows)||!doc.rows.length)
    throw Error("Expected brush envelopes for the registered Build 43 frame");
  const used=new Set();
  return doc.rows.map(row=>{
    if(!Array.isArray(row)||row.length!==8||!row.slice(0,7).every(Number.isFinite))
      throw Error("Invalid brush row");
    const [x,y,z,r,h,kind,seed,habitat]=row;
    if(r<=0||h<=0||!Number.isFinite(z+h)||![0,1,2].includes(kind)||
       !Number.isSafeInteger(seed)||seed<0||seed>0xffffffff||
       !["grass","bamboo","wood","scrub"].includes(habitat))throw Error("Invalid brush envelope");
    const id=x+","+y;
    if(used.has(id))throw Error("Duplicate brush root");
    used.add(id);
    return {base:[x,y,z],radius:r,height:h};
  });
}

// Group by plan cell for a cheap conservative rejection. Keep every hit along
// a ray, including plants hidden by another candidate that will be held back.
export function screen(roots) {
  const cells=new Map(), held=new Set();
  for(const root of roots) {
    const {base:[x,y,z],radius,height}=root;
    const a=32*Math.floor(x/32)+16,b=32*Math.floor(y/32)+16;
    const key=a+","+b;
    if(!cells.has(key))cells.set(key,{base:[a,b,Infinity],radius:0,top:-Infinity,items:[]});
    const cell=cells.get(key);
    cell.base[2]=Math.min(cell.base[2],z-pad);
    cell.top=Math.max(cell.top,z+height+pad);
    cell.height=cell.top-cell.base[2];
    cell.radius=Math.max(cell.radius,Math.hypot(x-a,y-b)+radius+pad);
    cell.items.push({root,base:[x,y,z-pad],height:height+2*pad,radius:radius+pad});
  }
  function trace(eye,ray) {
    const range=Math.hypot(...ray),dir=ray.map(x=>x/range);
    let hit=false;
    for(const cell of cells.values()) {
      if(gap(eye,dir,range,cell)>1e-8)continue;
      for(const item of cell.items)if(gap(eye,dir,range,item)<=1e-8){
        held.add(item.root);
        hit=true;
      }
    }
    return hit;
  }
  return {trace,coordinates:()=>roots.filter(r=>held.has(r)).map(r=>r.base.slice(0,2))};
}

export function sweep(doc) {
  const folder="site/generated/projects/skyline",root=join(folder,"history/b43");
  const scene=JSON.parse(checked(join(root,"index.json"),indexHash));
  const ride=JSON.parse(checked(join(folder,"ride/index.json"),rideHash));
  if(!sameScene(ride,scene)||scene.axes!=="ENU"||scene.surface!=="visual")
    throw Error("Mismatched lake survey");
  const roots=envelopes(doc,scene.frame),guard=screen(roots);
  const blocks=[];
  let lake;
  for(const spec of scene.meshes) {
    const bytes=checked(join(root,spec.file),spec.sha256);
    const mesh=unpack(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),spec);
    if(spec.name==="ground")checkExtent(mesh.points,roots);
    if(spec.kind==="water")lake=samples(mesh,100);
    else blocks.push(occluder(mesh));
  }
  for(const mesh of [...trees(scene.trees),...groundCover(scene.cover)])
    if(mesh.faces.length)blocks.push(occluder(mesh));
  // Reproduce lake_views.mjs at 100 m. Trace only rays clear of every prior
  // blocker. Include peripheral views and omit any distance or frustum culling.
  let last=-Infinity,poses=0,open=0,lost=0;
  for(const [distance] of ride.path) {
    if(distance<last+9.9)continue;
    last=distance;
    poses++;
    const {eye}=camera(ride.path,distance,{height:1.4,lateral:-1.45,yaw:0,pitch:-6});
    for(const target of lake) {
      const ray=target.map((v,i)=>v-eye[i]);
      if(blocks.some(hit=>hit(eye,ray)))continue;
      open++;
      if(guard.trace(eye,ray))lost++;
    }
  }
  if(poses!==1346||lake.length!==718||open!==30116)throw Error("Changed Build 43 water sweep");
  for(const guide of [11691,13793]) {
    const {eye,forward,right,up}=camera(ride.path,stripeAt(ride.path,guide),
      {height:1.4,lateral:-1.45,yaw:-101,pitch:-6});
    let visible=0,covered=0;
    for(const target of lake){
      const ray=target.map((v,i)=>v-eye[i]);
      const dot=b=>ray.reduce((s,x,i)=>s+x*b[i],0);
      const w=dot(forward)*Math.tan(81*Math.PI/360);
      if(Math.abs(dot(right))>w||Math.abs(dot(up))>w*9/16||blocks.some(hit=>hit(eye,ray)))continue;
      visible++;
      if(guard.trace(eye,ray))covered++;
    }
    console.log("Guide",guide,"m at -101 degrees",visible,"visible,",covered,"intercepted");
  }
  return {poses,open,lost,held:guard.coordinates()};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [input,out]=process.argv.slice(2);
  if(!input||!out||process.argv.length!==4)throw Error("node scripts/brush_lake.mjs ENVELOPES.json HOLD.json");
  if(existsSync(out))throw Error("Choose a fresh output path");
  const {poses,open,lost,held}=sweep(JSON.parse(readFileSync(input)));
  writeFileSync(out,JSON.stringify(held)+"\n",{flag:"wx"});
  console.log(poses,"poses,",lost,"of",open,"open lake rays intercepted,",held.length,"roots held");
}
