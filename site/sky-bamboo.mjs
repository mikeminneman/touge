// An accepted root may use a new shape. A hold keeps the exact V9 draw
// binding at every distance, for both the shadow and the visible mesh.
import {check,packet,root} from "./growth-model.mjs";
import {authoringMesh} from "./growth-plants.mjs";

const options={
  edge:["0ac0128685ec97e9e390785270443c944ae2fe6ae662b082dbfea24a8ddc77ba",
    "7966fef64052fad5afdab13dcabcb6e65e3f20405b36126a4b13e05c24cd2e5c.bin",
    "128a1616bf50cd8b6a01ad51ed6e52bf07a154a372bcbfb1578598149e2fd01d.bin"],
  broad:["e835392056454f64941a36d18fd5477b24bc0fd79b9899c98e3e2e4884e4d81b",
    "25519cce42d1423b95cb3bdc3fe5f73335810e4809ff5b9bdb162699afc3b587.bin",
    "3ee1a796d3e67f6528aac6dd533c3d6452637dd65088d9c24a73ebe96cc8c8be.bin"],
  bamboo:["1fa6f336f30084f144591a648860b91c7c27e8e0a46daac5f08ebfdd2503da0e",
    "098907dc871c35787ea548196d8c909f3b409c0a5a4dfd35ea1d4727be6281df.bin",
    "3ee1a796d3e67f6528aac6dd533c3d6452637dd65088d9c24a73ebe96cc8c8be.bin"]
};

export function hedgeHolds(meta,rows,count){
  const packets=new Map([...meta.proposal.cells,...meta.habitat.cells].map(c=>[c.file,c.n]));
  const holds=new Map();
  let size=0;
  for(const [file,list] of Object.entries(rows)){
    const n=packets.get(file);
    check(n&&Array.isArray(list)&&list.length>0&&list.length<=n&&
      list.every((i,j)=>Number.isInteger(i)&&i>=0&&i<n&&(!j||i>list[j-1])),
      "Incorrect road protection rows");
    holds.set(file,new Set(list));size+=list.length;
  }
  check(size===count,"Incomplete bamboo road holds");
  return holds;
}

export async function hedgeOption(meta,option,upload){
  const pins=options[option];
  check(pins&&meta.id==="bceeb93f22d4a11d"&&meta.hedges&&meta.habitat,"Expected V9 with shrubs");
  const response=await fetch(root+"lab-"+option+".json",{cache:"no-store"});
  check(response.ok,"No registered "+option+" geometry");
  const doc=await response.json();
  check(doc.kit===pins[0]&&doc.lod?.file===pins[1]&&doc.holds?.file===pins[2]&&
    doc.lod.compressed&&doc.holds.compressed,"Different hedge registration");
  const read=async record=>JSON.parse(new TextDecoder().decode(await packet(record)));
  const [kit,rows]=await Promise.all([read(doc.lod),read(doc.holds)]);
  const holds=hedgeHolds(meta,rows,option==="edge"?829:2692);
  check(kit.length===2&&kit.every(g=>g.length===3),"Wrong number of shrub variants");
  const shapes=kit.flat().map(mesh=>upload(authoringMesh(mesh)));
  return {holds,shapes,bytes:doc.lod.bytes+doc.holds.bytes};
}
