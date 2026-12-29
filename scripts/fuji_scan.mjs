// Offline geometric comparison of an unplanted Skyline archive with trackside
// v3/v4 planting envelopes. One metre in both directions, 80° and 65° HFOV.
// Use a fresh OUT, then feed its files to scripts/fuji_windows.py.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync,lstatSync,mkdirSync,readFileSync,writeFileSync} from "node:fs";
import {basename,join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {direction,readPath,readSites} from "../site/fuji-model.mjs";
import {unpack} from "../site/stage-model.mjs";
import {hierarchy} from "./fuji_hits.mjs";

const usage="node scripts/fuji_scan.mjs ARCHIVE V3 V4 OUT --target 20674.427934839438,-70886.67185253251,3776";
const sha=data=>createHash("sha256").update(data).digest("hex");
const isHash=x=>typeof x==="string" && /^[0-9a-f]{64}$/.test(x);
const valid=(row,n)=>Array.isArray(row)&&row.length===n&&row.every(Number.isFinite);
const eyes={centre:[1.32,0],"low-left":[.965,-1.10],"low-right":[.965,1.10]};
const high=3200; // Absolute stage metres. Upper relief proxy, independent of snow.

function load(folder,name) {
  const file=join(folder,name);
  if(!lstatSync(file).isFile())throw Error("Expected a regular file for "+name);
  return readFileSync(file);
}
function binary(folder,spec) {
  if(typeof spec.file!=="string" || !/^[a-z0-9_]+\.bin$/.test(spec.file))
    throw Error("Expected a local binary filename");
  const b=load(folder,spec.file);
  if(sha(b)!==spec.sha256)throw Error("Digest mismatch for "+spec.file);
  return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
}

// Kengamine from GSI's summit list, projected to EPSG:6676 east, north, height.
// Distinct from both the rounded relief focus and the highest sampled vertex.
function extended(archive,scene,after,proof) {
  if(proof?.scheme!=="skyline-fringe15-v1"||proof.archive!==archive||
     proof.stage!==scene.hashes["stage.json"]||proof.report!==scene.hashes.report||
     proof.path!==after.pathSha256||proof.low!==after.native.sha256||
     proof.low!==after.earlier.sha256||!Array.isArray(proof.trees)||proof.trees.length!==20||
     !Array.isArray(proof.extra)||proof.extra.length!==4||
     !Array.isArray(proof.plans)||proof.plans.length!==3||new Set(proof.plans).size!==3||
     !Array.isArray(proof.files)||proof.files.length!==3||
     !Array.isArray(proof.registers)||proof.registers.length!==2||
     proof.registers[0]===proof.registers[1]||
     proof.plans[0]!==after.earlier.digest||proof.plans[2]!==after.native.digest||
     !Array.isArray(proof.sources)||!proof.sources.length||
     !proof.sheets||!Object.keys(proof.sheets).length||
     ![proof.index,proof.manifest,proof.preview,proof.stage,proof.report,proof.path,proof.low,
       proof.before,proof.after,proof.scanner,...proof.files,...proof.plans,...proof.registers,
       ...Object.values(proof.sheets)].every(isHash))
    throw Error("Unregistered 15-tree fringe proof");
  assert.deepEqual(proof.sources,after.native.credit,"Different planting sources");
  assert.deepEqual(after.native.trees,[...proof.trees,...proof.extra],"Changed 24-tree envelope");
}

export function register(archive,scene,before,after,target,proof) {
  if(!valid(target,3) || Math.hypot(target[0]-20674.427935,target[1]+70886.671853)>.01 ||
     target[2]!==3776)throw Error("Expected GSI Kengamine E,N,H in metres");
  if(!Number.isSafeInteger(scene.archive)||scene.archive<1||archive!=="b"+scene.archive||
     !valid(scene.origin,3)||typeof scene.frame!=="string"||!scene.frame||
     !Number.isFinite(scene.length)||scene.length<=0||
     !Array.isArray(scene.trees)||scene.build?.trees!==scene.trees.length||
     !Array.isArray(scene.sources)||!scene.sources.length)throw Error("Invalid Skyline archive");
  for(const j of [scene,before,after]) {
    if(j.project!=="skyline"||j.surface!=="visual"||j.axes!=="ENU"||
       j.frame!==scene.frame||j.length!==scene.length||!Array.isArray(j.cover)||j.cover.length)
      throw Error("Expected the same unplanted Skyline frame");
    assert.deepEqual(j.origin,scene.origin,"Different ENU origin");
    assert.deepEqual(j.trees,scene.trees,"Different survey trees");
    for(const key of ["road.npz","mesh.npz","tree-review.json"])
      if(!isHash(j.hashes?.[key])||j.hashes[key]!==scene.hashes[key])
        throw Error("Different survey for "+key);
  }
  if(before.type!=="trackside"||after.type!=="trackside"||before.previous!==false||
     after.previous!==true||!isHash(after.pathSha256)||!Number.isFinite(after.total)||
     !Number.isSafeInteger(after.pathRows)||after.pathRows<2||!Number.isFinite(after.clockStart)||
     after.clockStart<0||after.clockStart+scene.length>after.total)
    throw Error("Expected trackside v3 and v4 with a registered guide");
  for(const key of ["native","earlier","pathSha256","pathRows","total","clockStart"])
    assert.deepEqual(before[key],after[key],"Different trackside "+key);
  const prior=after.earlier?.trees, trees=after.native?.trees;
  if(!Array.isArray(prior)||!Array.isArray(trees)||prior.length!==9||
     trees.length!==(proof===undefined?20:24))
    throw Error("Unexpected tree count for the selected fringe");
  if(proof!==undefined)extended(archive,scene,after,proof);
  assert.deepEqual(prior,trees.slice(0,9),"Changed prior tree positions");
  for(const row of [...scene.trees,...trees])
    if(!valid(row,5)||row[3]<=0||row[4]<=0)throw Error("Invalid tree dimensions");
  const names=new Set(scene.meshes.map(m=>m.name));
  if(names.size!==scene.meshes.length || !["ground","road","touge_grove","touge_vista"].every(n=>names.has(n)))
    throw Error("Missing or repeated stage surface");
  for(const s of scene.meshes)
    if(typeof s.name!=="string" || !/^[a-z0-9_]+$/.test(s.name) || s.file!==s.name+".bin")
      throw Error("Invalid stage surface filename");
}

function planting(scene,after,v4) {
  const survey=[],prior=[],fringe=[],earlier=[],native=[];
  for(const [x,y,z,h,r] of scene.trees){
    survey.push([x,y,z+.28*h,z+.28*h+.72*h,1.18*r],[x,y,z-.22*h,z-.22*h+h,.056*r]);
  }
  // Upper bound from the scaled SilverBirch11 half diagonal and 5 mm tolerance.
  for(const [i,[x,y,z,h]] of after.native.trees.entries())
    (i<9?prior:fringe).push([x,y,z-.005,z-.005+(h+.01),Math.hypot(2.71,2.31)*h/10.2+.005]);
  for(const [label,items] of [["earlier",earlier],["native",native]]){
    const spec=after[label];
    if(spec.file!==label+".bin"||!Number.isSafeInteger(spec.mixed)||spec.mixed<1)
      throw Error("Invalid trackside planting file");
    for(const [x,y,z,r,h] of readSites(binary(v4,spec),spec))
      items.push([x,y,z-.005,z-.005+(h+.01),Math.SQRT2*r+.005]);
  }
  return [survey,prior,fringe,earlier,native];
}

function terrain(scene,folder,centre) {
  const surfaces=[], threshold=high-scene.origin[2];
  let capHit,peak=[0,0,-Infinity],highest=0;
  for(const spec of scene.meshes) {
    const {points:v,faces:t}=unpack(binary(folder,spec),spec);
    if(spec.name==="touge_vista"){
      // First hit on the mountain alone, retaining its own slopes for occlusion.
      const ids=[],volcano=new Uint8Array(v.length/8);
      for(let i=0;i<volcano.length;i++){
        volcano[i]=+(Math.hypot(v[8*i]-centre[0],v[8*i+1]-centre[1])<5500);
        if(v[8*i+2]>peak[2])peak=Array.from(v.slice(8*i,8*i+3));
      }
      for(let j=0;j<t.length;j+=3){
        const a=t[j],b=t[j+1],c=t[j+2];
        if(Math.max(v[8*a+2],v[8*b+2],v[8*c+2])>=threshold)highest++;
        if(volcano[a]||volcano[b]||volcano[c])ids.push(a,b,c);
      }
      if(!highest || Math.hypot(...peak.map((x,i)=>x-centre[i]))>100)
        throw Error("Unregistered summit or missing refined vista");
      capHit=hierarchy(v,Uint32Array.from(ids));
    }
    surfaces.push({layer:spec.name,hit:hierarchy(v,t)});
  }
  surfaces.sort((a,b)=>Number(a.layer!=="ground")-Number(b.layer!=="ground"));
  return {surfaces,peak,capHit,highest};
}
const D=Math.PI/180,rad=Math.tan(40*D),narrow=Math.tan(32.5*D);
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function sight(eye,target){
  const d=target.map((x,j)=>x-eye[j]),r=Math.hypot(...d);
  return {r,d:d.map(x=>x/r),az:Math.atan2(d[1],d[0]),elev:Math.asin(d[2]/r)};
}
function inside(cam,ray,FOV=rad){
  const z=dot(cam.forward,ray);
  return z>0&&Math.abs(dot(cam.right,ray))<=FOV*z&&Math.abs(dot(cam.up,ray))<=FOV*z*9/16;
}
function nearby(ref,eye,items){
  // For this guide, the ±4° cone lies within a 6° wedge and rises by
  // more than 4 cm per metre. Keep radius margins on both tests.
  const out=[];
  for(let j=0;j<items.length;j++){
    let [x,y,lo,hi,r]=items[j];
    if(hi<=eye[2])continue;
    x-=eye[0];y-=eye[1];
    const d=x*ref[0]+y*ref[1],w=Math.abs(x*ref[1]-y*ref[0]);
    if(d < -2*r||w>Math.max(d,0)*.105+1.14*r||hi-eye[2] < (d-2*r)*.04)continue;
    out.push([x,y,lo-eye[2],hi-eye[2],r]);
  }
  return out;
}
function treeHit(item,ray){
  const [dx,dy,dz]=ray,k=dx*dx+dy*dy;
  for(let j=0;j<item.length;j++){
    let [x,y,lo,hi,r]=item[j],b=x*dx+y*dy,s=x*dy-y*dx,w=r*r*k-s*s;
    if(w<0)continue;
    const a=Math.sqrt(w),first=Math.max(.12,(b-a)/k),last=(b+a)/k;
    if(last>=first&&last*dz>=lo&&first*dz<=hi)return true;
  }
  return false;
}

const header="guide_m,direction,eye,official_u,official_yaw_deg,official_inside,official_result,"+
  "mesh_inside,mesh_result,cap,framed,solid_clear,survey_clear,earlier_clear,trial_clear,trial_65,"+
  "left_visible,right_visible,fringe_intercept,native_intercept,apex_u,apex_v";
export function sampler({surfaces,peak,capHit},origin,centre,plants) {
  function blocked(o,d,dist) {
    for(let k=0;k<surfaces.length;k++){
      const layer=surfaces[k];
      const hit=layer.hit(o,d,dist-.001);
      if(hit<Infinity) {
        if(layer.layer==="touge_vista"&&o[2]+hit*d[2]+origin[2]>=high)continue;
        return layer.layer;
      }
    }
    return "";
  }
  function label(eye,ray,dist,groups){
    const near=blocked(eye,ray,dist);
    if(near)return near;
    if(treeHit(groups[0],ray))return "survey_tree";
    if(treeHit(groups[1],ray))return "prior_nine";
    if(treeHit(groups[2],ray))return plants[2].length===15?"fringe_fifteen":"fringe_eleven";
    if(treeHit(groups[4],ray))return "low_native";
    return "clear";
  }
  return function sample(d,reverse,mode,cam){
    const eye=cam.eye,ref=sight(eye,centre),apex=sight(eye,peak);
    const yaw=Math.atan2(dot(cam.right,ref.d),dot(cam.forward,ref.d))/D;
    if(Math.abs(yaw)>46.5)return;
    if(ref.elev-1.44*D<Math.atan(.04))throw Error("Guide outside the Skyline elevation range");
    const groups=plants.map(items=>nearby(ref.d,eye,items));
    const official=label(eye,ref.d,ref.r,groups),top=label(eye,apex.d,apex.r,groups);
    const xy=ray=>[.5+.5*dot(cam.right,ray)/dot(cam.forward,ray)/rad,.5-.5*dot(cam.up,ray)/dot(cam.forward,ray)/rad*16/9];
    const row=[d,reverse?"N":"S",mode,xy(ref.d)[0].toFixed(6),yaw.toFixed(5),+inside(cam,ref.d),official,+inside(cam,apex.d),top];
    let count=0,view=0,solid=0,survey=0,earlier=0,trial=0,tight=0,left=0,right=0,touched=0,small=0;
    // Fixed angular samples in the local horizon frame. Denominator is the same
    // upper terrain with nearer terrain, vegetation and lens edges removed.
    for(let i=-10;i<=10;i++){
      const az=ref.az-i*.40*D,ca=Math.cos(az),sa=Math.sin(az);
      for(let j=0;j<12;j++){
        const el=ref.elev-(j+.5)*.12*D,ce=Math.cos(el);
        const ray=[ca*ce,sa*ce,Math.sin(el)];
        const dist=capHit(eye,ray);
        if(!Number.isFinite(dist)||eye[2]+dist*ray[2]+origin[2]<high)continue;
        count++;
        if(!inside(cam,ray))continue;
        view++;
        if(blocked(eye,ray,dist))continue;
        solid++;
        // Count raw overlaps before the existing canopy masks some of them.
        const fringeHit=treeHit(groups[2],ray),lowHit=treeHit(groups[4],ray);
        if(fringeHit)touched++;
        if(lowHit)small++;
        if(treeHit(groups[0],ray))continue;
        survey++;
        if(treeHit(groups[1],ray))continue;
        if(!treeHit(groups[3],ray))earlier++;
        if(!fringeHit&&!lowHit){
          trial++;
          if(inside(cam,ray,narrow))tight++;
          if(i<0)left++;
          if(i>0)right++;
        }
      }
    }
    assert.ok(count>30,"Insufficient upper mountain samples at guide "+d);
    return row.concat([count,view,solid,survey,earlier,trial,tight,left,right,touched,small],xy(apex.d).map(x=>x.toFixed(6)));
  };
}

export function scan(folder,v3,v4,out,target,proofPath) {
  if(existsSync(out))throw Error("Choose an unused output directory");
  const archive=basename(resolve(folder));
  const indices=[folder,v3,v4].map(dir=>load(dir,"index.json"));
  const [scene,before,after]=indices.map(data=>JSON.parse(data));
  const proof=proofPath===undefined?undefined:JSON.parse(readFileSync(proofPath));
  register(archive,scene,before,after,target,proof);
  if(proof!==undefined&&(
      proof.index!==sha(indices[0])||proof.before!==sha(indices[1])||proof.after!==sha(indices[2])||
      proof.scanner!==sha(readFileSync(fileURLToPath(import.meta.url)))))
    throw Error("Different archive, scanner or paired planting inputs");
  const {origin}=scene;
  const centre=target.map((x,i)=>x-origin[i]);
  const guide=readPath(binary(v4,{file:"path.bin",sha256:after.pathSha256}),after);
  if(guide.path[0].some(x=>x!==0))throw Error("Guide does not begin at the ENU origin");
  const plants=planting(scene,after,v4);
  const relief=terrain(scene,folder,centre);
  const sample=sampler(relief,origin,centre,plants);
  const tables={};
  for(const [name,[height,lateral]] of Object.entries(eyes)) {
    const rows=[header];
    for(const back of [false,true])for(let d=0;d<=Math.floor(guide.total);d++) {
      const cam=direction(guide,d,back,{yaw:0,pitch:-3,height,lateral});
      const row=sample(d,back,name,cam);
      if(row)rows.push(row.join(","));
    }
    if(rows.length<2)throw Error("No sightline candidates");
    tables[name]=rows.join("\n")+"\n";
    console.log(name,rows.length-1,"candidate frames");
  }
  const pins={archive,sceneIndex:sha(indices[0]),mesh_frame:scene.frame,origin,build:scene.build,
    paths:{total:guide.total,timed:after.clockStart,sha:after.pathSha256},
    official:target,rendered_peak:relief.peak.map((x,i)=>x+origin[i]),high_faces:relief.highest,
    native:after.native.sha256,earlier:after.earlier.sha256,base_trees:scene.trees.length,
    native_trees:after.native.trees,coverCount:plants[4].length,priorCount:plants[3].length,
    v4:sha(indices[2]),v3:sha(indices[1]),source:scene.sources};
  if(proof!==undefined)pins.fringe15=proof;
  mkdirSync(out);
  for(const [name,data] of Object.entries(tables))
    writeFileSync(join(out,archive+"-"+name+".csv"),data,{flag:"wx"});
  writeFileSync(join(out,archive+"-pin.json"),JSON.stringify(pins,null,2)+"\n",{flag:"wx"});
}

if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const options={target:{type:"string"},"fringe15-proof":{type:"string"},help:{type:"boolean",short:"h"}};
  const {values,positionals}=parseArgs({allowPositionals:true,options});
  if(values.help)console.log(usage+"\nSupply an unplanted bN archive, trackside v3 and v4 folders, "+
    "a fresh output folder, and GSI Kengamine east,north,height in EPSG:6676 metres.");
  else {
    if(positionals.length!==4 || !values.target)throw Error(usage);
    scan(...positionals,values.target.split(",").map(Number),values["fringe15-proof"]);
  }
}
