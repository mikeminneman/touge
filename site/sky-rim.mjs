// Separate localhost overlay. The registered near tiles and vista stay intact.
// Call near() on the proposed colour pass only. The sky flag excludes casting.
import {matching} from "./art-stream.mjs";
import {check,packet,root} from "./growth-model.mjs";

export const rimDigest="36418bd62532968fc7e0f26c1262796e768dbab0eae17110ac3558ae0342e7c7";
const dataFile="25ce38b6b2000c0974a30cd02f0d49cce64ddcbd0f80024a1050598bb842dd9b.bin";

export function checkRimParts(parts){
  let vertices=0,corners=0;
  for(const [slot,n,k,...b] of parts){
    check(slot===38&&Number.isSafeInteger(n)&&n>=3&&Number.isSafeInteger(k)&&k>0&&k%3===0&&
      b.length===6&&b.every(Number.isFinite)&&[0,1,2].every(i=>b[i]<=b[i+3]),"Invalid vista strip");
    vertices+=n;corners+=k;
  }
  return {vertices,corners};
}

export async function registerRim(meta,doc){
  check(doc.version===1&&doc.control==="bceeb93f22d4a11d"&&doc.control===meta.id&&
    doc.frame===meta.frame&&doc.mesh===meta.mesh&&meta.drive.file===doc.drive+".bin",
    "Different terrain for the rim study");
  const files=new TextEncoder().encode(JSON.stringify(meta.terrain.map(row=>[row.id,row.file])));
  await matching(files,doc.files,"rim terrain");
  const desc=doc.packet;
  const {vertices,corners}=checkRimParts(desc.parts);
  check(desc.id==="vista-rim"&&desc.file===dataFile&&desc.compressed&&
    desc.bytes===169767&&desc.size===vertices*28+corners*4&&
    vertices===10126&&corners===6810*3&&doc.report.accepted===5046&&
    doc.report.held_summit===22&&doc.report.held_water===26,"Incomplete rim study");
  return desc;
}

// The near stream draws to 1,220 m with a cached origin. The 40 m reserve
// includes the 12 m origin lag. Require the entire group within that range.
export function rimInRange(box,eye){
  const dx=Math.max(Math.abs(eye[0]-box[2]),Math.abs(eye[0]-box[5]));
  const dy=Math.max(Math.abs(eye[1]-box[3]),Math.abs(eye[1]-box[6]));
  return dx*dx+dy*dy<=1180*1180;
}

export function rimStudy(meta,geometry){
  let job=null,geo=null,closed=false,bytes=0;
  async function open(){
    const response=await fetch(root+"lab-rim.json",{cache:"no-store"});
    check(response.ok,"Generate the local vista rim study first");
    const raw=await response.arrayBuffer();
    await matching(raw,rimDigest,"vista rim");
    const desc=await registerRim(meta,JSON.parse(new TextDecoder().decode(raw)));
    const body=await packet(desc);
    check(!closed&&body.byteLength===desc.size,"Invalid rim buffer");
    geo=geometry(body,desc);
    bytes=body.byteLength;
    return desc.bytes;
  }
  function load(){
    check(!closed,"Disposed rim study");
    if(job)return job.then(()=>0);
    job=open().catch(e=>{job=null;throw e;});
    return job;
  }
  function near(view){
    if(!geo)return [];
    const parts=geo.parts.filter(part=>rimInRange(part.box,view.eye));
    return parts.length?[{geo:{...geo,parts},sky:true,dist:0,record:geo.record}]:[];
  }
  function dispose(){closed=true;geo?.dispose();geo=null;bytes=0;}
  return {load,near,dispose,get bytes(){return bytes;}};
}
