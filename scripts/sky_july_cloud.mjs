// Optional, local-only Hakone cloud lighting. Keep the registered summer
// volume and observer fixed. Only the premultiplied blue direction changes.
import {readFileSync,existsSync,mkdirSync,writeFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {inflateSync,deflateSync} from "node:zlib";
import {volume,illuminate,integrate,hash} from "../site/sky-cloud-bake.mjs";

export const base="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09";
const raw="ab217d1180574377bb795f387971403c439a6ec2983f2b04565b8a7408e88401";
const count=2048*512;
// 2025-07-15 16:30 JST. Grid north compensates for EPSG:6676 convergence.
// Match solarFrame's angular conversion and exact order of operations.
export const azimuth=277.47806271496654-0.27221804077442846;
export const elevation=28.135192531766926;
const radians=Math.PI/180,a=azimuth*radians,h=elevation*radians;
export const axis=Object.freeze([Math.sin(a)*Math.cos(h),Math.cos(a)*Math.cos(h),Math.sin(h)]);
const source=resolve("site/generated/projects/skyline/growth");
const output=resolve(".work/skyline/lab/july-cloud");

function require(ok,reason){if(!ok)throw Error(reason);}

export function summer(){
  const packet=readFileSync(join(source,base+".bin"));
  require(hash(packet)===base,"Wrong summer packet");
  const day=inflateSync(packet,{maxOutputLength:4*count});
  require(day.length===4*count&&hash(day)===raw,"Wrong summer volume");
  return day;
}

export function replaceBlue(day,blue){
  require(day instanceof Uint8Array&&blue instanceof Uint8Array&&day.length===4*blue.length&&
    blue.length>0,"Bad cloud channel dimensions");
  // Buffer.slice would alias the original in Node.
  const result=new Uint8Array(day);
  for(let i=0;i<blue.length;i++){
    require(blue[i]<=day[4*i+3],"Light above opacity");
    result[4*i+2]=blue[i];
  }
  return result;
}

export function july(){
  const day=summer();
  const t0=performance.now(),grid=volume(),t1=performance.now();
  illuminate(grid,axis,2);
  const t2=performance.now(),image=integrate(grid),t3=performance.now();
  const blue=new Uint8Array(count);
  for(let i=0;i<count;i++){
    require(image[4*i+3]===day[4*i+3],"Summer opacity changed");
    blue[i]=image[4*i+2];
  }
  const merged=replaceBlue(day,blue);
  let changed=0,absolute=0,peak=0;
  for(let p=2;p<day.length;p+=4){
    const delta=Math.abs(merged[p]-day[p]);
    changed+=+(delta>0);absolute+=delta;peak=Math.max(peak,delta);
  }
  require(changed>0,"New sun required");
  const packed=deflateSync(blue,{level:9});
  const packet={file:hash(packed)+".bin",bytes:packed.length,size:count,compressed:true};
  const doc={version:1,base,axis,packet,blueSha256:hash(blue),mergedSha256:hash(merged)};
  const text=JSON.stringify(doc)+"\n";
  const ms={volume:t1-t0,light:t2-t1,integrate:t3-t2,pack:performance.now()-t3};
  return {doc,text,packed,stats:{ms,changed,absolute,peak,manifest:hash(text)}};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  if(process.argv.length!==2)throw Error("Use node scripts/sky_july_cloud.mjs");
  const {doc,text,packed,stats}=july();
  mkdirSync(output,{recursive:true});
  const files=[[doc.packet.file,packed],["lab-july-cloud.json",Buffer.from(text)]];
  for(const [name,data] of files){
    const file=join(output,name);
    if(existsSync(file))require(readFileSync(file).equals(data),"Keep the previous sky study");
  }
  for(const [name,data] of files){
    const file=join(output,name);
    if(!existsSync(file))writeFileSync(file,data,{flag:"wx"});
  }
  console.log(JSON.stringify({doc,stats}));
}
