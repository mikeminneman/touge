// Offline Lake Ashi visibility. Supply an archived visual stage, its registered
// pass ride and a survey-metre proposal. Write only to a fresh report file.
// Exit 1 after writing a rejected approach. A downstream review flag is advisory.
import {createHash} from "node:crypto";
import {existsSync,lstatSync,readFileSync,writeFileSync} from "node:fs";
import {basename,join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {laneOffset,sameScene,sample,stripeAt} from "../site/pass.js";
import {camera,unpack} from "../site/stage-model.mjs";
import {trees} from "../site/stage-render.js";
import {hierarchy} from "./fuji_hits.mjs";

const lens={width:1920,height:1080,fov:81,yaw:-70,pitch:-12};
const focal=lens.width/2/Math.tan(lens.fov*Math.PI/360);
const margin=.25, reviewBelow=.95;
const hash=b=>createHash("sha256").update(b).digest("hex");
const finite=(a,n)=>Array.isArray(a)&&a.length===n&&a.every(Number.isFinite);

export function register(ride,stage,archive) {
  if(!finite(ride.origin,3)||!finite(stage.origin,3)||!sameScene(ride,stage)||
     stage.project!=="skyline"||stage.project!==ride.project||stage.axes!=="ENU"||
     stage.surface!=="visual"||!Number.isSafeInteger(stage.archive)||stage.archive<1||
     archive!=="b"+stage.archive||!["report","road.npz"].every(key=>/^[a-f0-9]{64}$/.test(stage.hashes?.[key]))||
     !Array.isArray(stage.cover)||stage.cover.length||stage.build?.infill||stage.build?.ground_cover||
     !stage.trees.length||stage.trees.length!==stage.build?.trees||
     stage.trees.some(t=>!finite(t,5)||t[3]<=0||t[4]<=0))
    throw Error("Expected matching unplanted Skyline visual archive and ride");
  const names=new Set(stage.meshes.map(m=>m.name));
  if(names.size!==stage.meshes.length||!["ground","road","touge_vista","touge_grove","touge_lake"].every(n=>names.has(n))||
     stage.meshes.some(m=>!/^[_a-z0-9]+$/.test(m.name)||m.file!==m.name+".bin"||
       (m.kind==="water")!==(m.name==="touge_lake")))
    throw Error("Incomplete or inconsistent lake archive");
  if(!Array.isArray(ride.path)||ride.path.length<2||!Array.isArray(ride.single_lane)||
     ride.single_lane.some(a=>!finite(a,2)||a[0]>a[1])||
     ride.path.some((p,i,a)=>!finite(p,8)||p[4]<=0||
       (i>0 ? p[0]<=a[i-1][0]||p[7]<=a[i-1][7] : p[7]!==0||p.slice(0,4).some(x=>x!==0))))
    throw Error("Expected registered stripe and guide distances");
}

// Absolute east, north in EPSG:6676 and original survey heights. Return the
// separate viewer batch in local ENU. The canopy height is top minus seat.
export function proposal(config,origin) {
  if(!finite(origin,3)||!Array.isArray(config?.trees)||!config.trees.length)
    throw Error("Expected at least one proposed tree");
  return config.trees.map(({en,seat,top,radius,proxy})=>{
    if(!finite(en,2)||![seat,top,radius,proxy].every(Number.isFinite)||
       !Number.isFinite(top-seat)||top<=seat||radius<=0||proxy<=0)throw Error("Invalid tree envelope");
    const base=[...en,seat].map((q,i)=>q-origin[i]);
    return {base,radius,height:top-seat,proxy};
  });
}

export function cameras(ride,{reference=4974,band=[4974,4982],motion=0,through=5000}={}) {
  const [start,end]=band;
  if(band.length!==2 || ![reference,start,end,motion,through].every(Number.isSafeInteger)||
     Math.min(start,reference)<0||start>end||motion<0||
     Math.max(reference,end)>ride.path.at(-1)[7]||
     (motion>0&&(through<=end||through>ride.path.at(-1)[7])))
    throw Error("Invalid reference, guard band or motion range");
  const poses=[];
  function add(guide,role,height=1.4,offset=0) {
    const stripe=stripeAt(ride.path,guide);
    const lateral=laneOffset(ride.single_lane,guide,sample(ride.path,stripe)[4])+offset;
    const view=camera(ride.path,stripe,{height,lateral,yaw:lens.yaw,pitch:lens.pitch});
    poses.push({guide,stripe,role,height,lateral,...view});
  }
  add(reference,"reference");
  for(let g=start;g<=end;g++)if(g!==reference)add(g,"band");
  add(end,"right",1.32,.45);
  add(end,"high",1.5);
  if(motion>0){
    for(let g=end+1;g<through;g+=motion)add(g,"motion");
    add(through,"motion");
  }
  return poses;
}

function surface(archive,spec) {
  const file=join(archive,spec.file);
  if(!lstatSync(file).isFile())throw Error("Expected a local mesh");
  const b=readFileSync(file);
  if(hash(b)!==spec.sha256)throw Error("Changed mesh "+spec.file);
  return unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),spec);
}

// Prevent a local/absolute or EN/NE mix-up from producing a false clear result.
// These coarse bounds do not establish ground contact at the proposed seat.
export function checkExtent(points,rows) {
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
  for(let i=0;i<points.length;i+=8)for(let j=0;j<3;j++){
    lo[j]=Math.min(lo[j],points[i+j]);
    hi[j]=Math.max(hi[j],points[i+j]);
  }
  for(const row of rows)
    if(row.base.some((v,i)=>v<lo[i]-(i===2?row.height:0)||v>hi[i]))
      throw Error("Tree outside survey extent. Check absolute E, N and height.");
}

function geometry(archive,stage,rows) {
  let water;
  const blockers=[];
  for(const spec of stage.meshes) {
    const {points,faces}=surface(archive,spec);
    const hit=hierarchy(points,faces);
    if(spec.kind==="water")water={points,hit};
    else if(spec.name==="ground"){
      checkExtent(points,rows);
      blockers.unshift(hit);
    }
    else blockers.push(hit);
  }
  for(const m of trees(stage.trees))blockers.push(hierarchy(m.points,m.faces));
  return {water,blockers};
}

// Slot zero is exactly trees(rows), independent of the archive's existing
// crown count. Advance the generator by whole trees for sensitivity checks.
export function proxyBatch(proposed,skip=0) {
  const rows=proposed.map(t=>[...t.base,t.height,t.proxy]);
  return trees([...Array(skip).fill(rows[0]),...rows]).map(({points,faces})=>{
    const first=skip*faces.length/(rows.length+skip);
    if(!Number.isSafeInteger(first)||first%3)throw Error("Nonuniform tree proxy");
    return hierarchy(points,faces.subarray(first));
  });
}

// Intersect the finite sightline with the vertical interval first. Distance
// is the minimum horizontal clearance to the axis within that interval.
export function gap(eye,dir,range,{base,height,radius}) {
  const x=base[0]-eye[0],y=base[1]-eye[1],z=base[2]-eye[2];
  const [dx,dy,dz]=dir;
  let near=.12, far=range-.001;
  if(dz===0){
    if(z>0||z+height<0)return Infinity;
  }else{
    const a=z/dz,b=(z+height)/dz;
    near=Math.max(near,Math.min(a,b));
    far=Math.min(far,Math.max(a,b));
  }
  if(far<near)return Infinity;
  const k=dx*dx+dy*dy;
  const t=k?Math.max(near,Math.min(far,(x*dx+y*dy)/k)):near;
  return Math.hypot(x-t*dx,y-t*dy)-radius;
}

function bounds({eye,right,up,forward},points) {
  let left=lens.width,rightmost=0,top=lens.height,bottom=0;
  for(let i=0;i<points.length;i+=8){
    const x=points[i]-eye[0],y=points[i+1]-eye[1],z=points[i+2]-eye[2];
    const dot=a=>a[0]*x+a[1]*y+a[2]*z;
    const depth=dot(forward);
    if(depth<=0)return [0,lens.width,0,lens.height];
    const col=960+focal*dot(right)/depth, row=540-focal*dot(up)/depth;
    left=Math.min(left,col);rightmost=Math.max(rightmost,col);
    top=Math.min(top,row);bottom=Math.max(bottom,row);
  }
  return [Math.max(0,Math.floor(left)),Math.min(lens.width,Math.ceil(rightmost)),
          Math.max(0,Math.floor(top)),Math.min(lens.height,Math.ceil(bottom))];
}

export function measure(view,{water,blockers},proposed,proxies=[]) {
  const {eye,forward,right,up}=view;
  const [x0,x1,y0,y1]=bounds(view,water.points),dir=[0,0,0];
  const losses=proxies.map(()=>0);
  let pixels=0,padded=0,closest=Infinity;
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
    const u=(x-959.5)/focal,v=(539.5-y)/focal;
    for(let j=0;j<3;j++)dir[j]=forward[j]+right[j]*u+up[j]*v;
    const norm=Math.hypot(dir[0],dir[1],dir[2]);
    for(let j=0;j<3;j++)dir[j]/=norm;
    const range=water.hit(eye,dir);
    if(range===Infinity||blockers.some(hit=>hit(eye,dir,range-.001)<Infinity))continue;
    pixels++;
    let clearance=Infinity;
    for(const tree of proposed)clearance=Math.min(clearance,gap(eye,dir,range,tree));
    closest=Math.min(closest,clearance);
    if(clearance<=margin)padded++;
    for(let i=0;i<proxies.length;i++){
      if(proxies[i].some(hit=>hit(eye,dir,range-.001)<Infinity))losses[i]++;
    }
  }
  return {...view,pixels,padded,marginLeftM:Number.isFinite(closest)?closest-margin:null,losses};
}

export function verdict(views) {
  const guard=views.filter(p=>p.role!=="motion");
  if(!["reference","right","high"].every(key=>guard.some(p=>p.role===key&&p.pixels>0)))
    throw Error("Missing baseline water in reference or witness view");
  const blocked=guard.reduce((s,p)=>s+p.padded,0);
  const protectedPixels=guard.reduce((s,p)=>s+p.pixels,0);
  const proxyBlocked=guard.some(p=>p.losses.some(n=>n>0));
  const active=views.filter(p=>p.role==="motion"&&p.pixels);
  const result={pass:!blocked&&!proxyBlocked,protectedPixels,blocked,proxyBlocked};
  if(!active.length){
    if(views.some(p=>p.role==="motion"))throw Error("No water in motion range");
    return result;
  }
  const retained=active[0].losses.map((_,i)=>Math.min(...active.map(p=>1-p.losses[i]/p.pixels)));
  return {...result,retained,review:Math.min(...retained)<reviewBelow};
}

export function scan(archive,rideFolder,file,options={}) {
  const sources=[join(archive,"index.json"),join(rideFolder,"index.json"),file].map(p=>readFileSync(p));
  const [stage,ride,config]=sources.map(s=>JSON.parse(s));
  const tag=basename(resolve(archive));
  register(ride,stage,tag);
  const rows=proposal(config,stage.origin);
  const poses=cameras(ride,options);
  const {origin,frame}=stage;
  const proxies=options.motion?[0,1,2,3].map(i=>proxyBatch(rows,i)):[];
  const data=geometry(archive,stage,rows);
  const views=poses.map(p=>measure(p,data,rows,proxies));
  return {type:"touge/lake-opening/1",archive:tag,index:hash(sources[0]),ride:hash(sources[1]),
    proposal:hash(sources[2]),frame,origin,lens,margin,reviewBelow,views,
    ...verdict(views),credits:stage.sources};
}

const usage="node scripts/lake_opening.mjs ARCHIVE RIDE TREES.json OUT.json "+
  "[--reference 4974] [--band 4974:4982] [--motion STEP] [--through 5000]";
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const number={type:"string"};
  const {positionals,values}=parseArgs({allowPositionals:true,options:{
    reference:number,band:number,motion:number,through:number,help:{type:"boolean",short:"h"}}});
  if(values.help){
    console.log(usage+"\nUse an unplanted bN archive, survey ride, and {trees:[{en:[E,N],seat,top,radius,proxy}]} "+
      "in projected survey metres. --motion adds downstream frames and four proxy batches.");
  }else{
    if(positionals.length!==4)throw Error(usage);
    const [archive,ride,file,out]=positionals;
    if(existsSync(out))throw Error("Choose a new report path");
    const integer=x=>{
      if(!/^[0-9]+$/.test(x))throw Error(usage);
      return Number(x);
    };
    const settings={reference:integer(values.reference??"4974"),
      band:(values.band??"4974:4982").split(":").map(integer),motion:integer(values.motion??"0"),
      through:integer(values.through??"5000")};
    const report=scan(archive,ride,file,settings);
    writeFileSync(out,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
    console.log(report.archive,report.pass?"PASS":"FAIL",report.blocked,"of",report.protectedPixels,
      "protected pixels lost",report.review?"review motion":"");
    if(!report.pass)process.exitCode=1;
  }
}
