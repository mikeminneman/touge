// Optional habitat tags for existing V9 tree roots only. Original packet
// order is shared by all views, canopy overrides and long-fade substitutions.
import {matching} from "./art-stream.mjs";
import {check,packet,root} from "./growth-model.mjs";

export const seasonDigest="f9a122814fcd83568faa1fbe6b147cac6da072f0130ea2f5d30195b238cd4e3d";
const rawDigest="fe99c8b74c7bd7921bfcb8ff3dc652bc7712ef0b0b135901f90563e6b8c7daeb";
const ordering="c44757b9f39888365b49812cb687629e65bdf8751d84bef2aabfd34449314f20";
const counts={conifer:4029,bamboo:3826,broad:1808,unresolved:15101,scrub:27997};

export async function checkSeasonHabitat(meta,doc){
  check(meta?.id==="bceeb93f22d4a11d"&&doc?.schema===1&&doc.control===meta.id&&
    doc.frame===meta.frame&&doc.mesh===meta.mesh&&doc.files===541&&doc.order===ordering&&
    doc.parent==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    doc.habitat==="13a123917d85afcb2eadc0a2ba8d31cd30209d7a9b3fd3313fd39a145d48fc0f"&&
    doc.packet?.file==="0221623263f398675864be8d11ac3026471ad685d076e47c27babef66bc1bf7b.bin"&&
    doc.packet.size===52761&&doc.packet.bytes===6618&&doc.packet.compressed===true&&
    doc.raw===rawDigest&&Object.entries(counts).every(([k,n])=>doc.counts?.[k]===n),
    "Unregistered seasonal habitat");
  const records=[...meta.parent.cells,...meta.proposal.cells].filter(r=>r.trees);
  check(records.length===doc.files&&new Set(records.map(r=>r.file)).size===doc.files&&
    records.every(r=>r.trees===true&&r.compressed&&r.n>0&&r.size===36*r.n),
    "Changed seasonal canopy");
  const order=records.map(r=>r.file+" "+r.n+"\n").join("");
  await matching(new TextEncoder().encode(order),ordering,"autumn packet rows");
  return records;
}

export async function seasonHabitatRows(meta,doc,raw){
  const records=await checkSeasonHabitat(meta,doc);
  const data=new Uint8Array(raw);
  check(data.length===doc.packet.size,"Incomplete seasonal packet");
  await matching(data,rawDigest,"autumn tree classes");
  const rows=new Map();
  let start=0;
  for(const {file,n} of records){
    rows.set(file,data.subarray(start,start+n));
    start+=n;
  }
  check(start===data.length,"Changed seasonal row count");
  return rows;
}

export async function loadSeasonHabitat(meta){
  const response=await fetch(root+"lab-autumn.json",{cache:"no-store"});
  check(response.ok,"Missing private autumn study");
  const bytes=await response.arrayBuffer();
  await matching(bytes,seasonDigest,"autumn registration");
  const doc=JSON.parse(new TextDecoder().decode(bytes));
  await checkSeasonHabitat(meta,doc);
  return seasonHabitatRows(meta,doc,await packet(doc.packet));
}
