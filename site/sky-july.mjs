// New illumination on the original cloud volumes. Reuse the dome's alpha
// page and its registered clock so the old and new shadows have one source.
import {root,packet,check} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";
import {solarFrame} from "./sky-shadow.mjs";

export const julyPin="2f41db881b94e2a9cafc8448aa8d50e967132325909fb5d660cf235d50a5ec35";
const blue="bdf66052606b3e825be7ed547aa4afdfd13d19f91902ec22629113494500359b.bin";
const paired="bbb50c0b066e8d7eba22e177b0a7d192dfca5e344d9e091a62108e14d3603f5e";
export function checkJuly(doc,base){
  const axis=solarFrame([0,0,0],"july").basis.slice(6);
  check(doc?.version===1&&doc.base+".bin"===base&&Array.isArray(doc.axis)&&doc.axis.length===3&&
    axis.every((v,i)=>Number.isFinite(doc.axis[i])&&Math.abs(v-doc.axis[i])<1e-10)&&
    doc.packet?.file===blue&&doc.packet.compressed===true&&doc.packet.bytes===202455&&
    doc.packet.size===1048576,"Mismatched July lighting");
}
export function julyPixels(light,alpha){
  check(light instanceof Uint8Array&&alpha instanceof Uint8Array&&
    light.length===1048576&&light.length===alpha.length,"Incomplete July illumination");
  const data=new Uint8Array(light.length*2);
  for(let i=0;i<light.length;i++){
    if(light[i]>alpha[i])throw Error("July brightness exceeds coverage");
    data[2*i]=light[i];data[2*i+1]=alpha[i];
  }
  return data;
}
export async function julyCloud(base,alpha){
  const res=await fetch(root+"lab-july-cloud.json",{cache:"no-store"});
  check(res.ok,"July cloud lighting is unavailable.");
  const buf=await matching(await res.arrayBuffer(),julyPin,"July lighting");
  const doc=JSON.parse(new TextDecoder().decode(buf));
  checkJuly(doc,base);
  const light=new Uint8Array(await packet(doc.packet));
  const data=julyPixels(light,alpha);
  await matching(data,paired,"July illumination and coverage");
  return {data,bytes:buf.byteLength+doc.packet.bytes};
}
