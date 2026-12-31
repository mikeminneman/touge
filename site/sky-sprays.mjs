// The second Ridge selection reuses its existing six uploaded shapes.
// Keep the first control available for side-by-side and moving comparisons.
import {matching} from "./art-stream.mjs";
import {check,packet,verify} from "./growth-model.mjs";
import {windPins} from "./sky-wind-pins.mjs";

export const sprayPacket=Object.freeze({
  file:"63f12793225325b8aa58abe955e434e5655bd79efa0524600ed2f11e78c18c78.bin",
  bytes:16626,size:38157,compressed:true
});
const holds="b9d9cdf2321fb5db008bd6dc94067496fd115842f08f120bd217f0d9261e8daa";
const earlier="571f717e3b55a7b99aaf35176fcdb0111a6092a537263fd17a2f08f9cceb1ed7";
const documentHash="f743919826e89966cc4dc513150366d5f564aa344bdac28d2e042f2ff8cff3ec";

async function copy(table,digest){
  check(table instanceof Map,"Missing shrub rows");
  const plain={};
  for(const file of Array.from(table.keys()).sort()){
    const refs=table.get(file);
    check(/^[0-9a-f]{64}\.bin$/.test(file)&&refs instanceof Set,"Bad shrub row map");
    plain[file]=Array.from(refs).sort((a,b)=>a-b);
  }
  await matching(new TextEncoder().encode(JSON.stringify(plain)),digest,"earlier shrub rows");
  return new Map(Object.entries(plain).map(([f,rows])=>[f,new Set(rows)]));
}

export function appendSprays(table,allowed,base,protectedRows,fixed){
  let total=0,runs=0;
  // Work on a fully independent map. Even an invalid final run cannot
  // partially change the baseline, a different camera or a cached shadow.
  const ridgeRows=new Map(Array.from(base,([f,rows])=>[f,new Set(rows)]));
  for(const [file,values] of Object.entries(table)){
    const size=allowed.get(file);
    check(Number.isSafeInteger(size)&&size>0&&Array.isArray(values)&&
      values.length>0&&values.length%2===0,"Missing proposal row ranges");
    const used=ridgeRows.get(file)??new Set();
    const prior=protectedRows.get(file),frozen=fixed.get(file);
    let end=-1;
    for(let j=0;j<values.length;j+=2){
      const start=values[j],count=values[j+1];
      check(Number.isSafeInteger(start)&&Number.isSafeInteger(count)&&
        start>end&&count>0&&start+count<=size,"Invalid shrub row range");
      end=start+count;
      for(let i=start;i<end;i++){
        check(!used.has(i)&&!prior?.has(i)&&!frozen?.has(i),"Duplicate or protected shrub");
        used.add(i);
      }
      runs++;total+=count;
    }
    ridgeRows.set(file,used);
  }
  return {ridgeRows,total,runs};
}

export async function sprayShapes(meta,ridge){
  verify(meta);
  check(meta.id==="bceeb93f22d4a11d"&&
    meta.ticket==="4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"&&
    meta.models[24]==="touge_hedge_bamboo"&&meta.models[25]==="touge_hedge_coppice"&&
    ridge?.shapes?.length===6&&ridge?.alternate?.length===6,"Expected the original Ridge study");
  const [raw,protectedRows,base]=await Promise.all([
    packet(sprayPacket),copy(ridge.holds,holds),copy(ridge.ridgeRows,earlier)
  ]);
  await matching(raw,documentHash,"additional shrub registration");
  const doc=JSON.parse(new TextDecoder().decode(raw));
  check(doc.version===1&&doc.registration==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    doc.kit==="7699d4e536645745f59616250fb779cc170afe01a42cfc8333f0f8091beedd68"&&
    doc.held===holds&&doc.ridge===earlier&&doc.classes[0]===4383&&doc.classes[1]===3444,
    "Unknown shrub study");
  const allowed=new Map(meta.proposal.cells.filter(cell=>!cell.trees).map(c=>[c.file,c.n]));
  const {ridgeRows,total,runs}=appendSprays(doc.rows,allowed,base,protectedRows,windPins);
  check(total===7827&&runs===4341&&Object.keys(doc.rows).length===95,"Incomplete shrub registration");
  return {...ridge,holds:protectedRows,ridgeRows,bytes:sprayPacket.bytes};
}
