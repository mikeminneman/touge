// Preview trial for the near and middle Edge Bamboo mesh left over after Sprays.
// No append, position change or replacement of the source packet.
import {matching} from "./art-stream.mjs";
import {check,root,verify} from "./growth-model.mjs";
import {windPins} from "./sky-wind-pins.mjs";

export const branchcutDigest="e90d2068ee9832c2a52cdb76c5835232a58a22eafed45f6e58bac1948b05e6ba";
const free=[2,4,6,8,9,11,12];
const allowed=free.reduce((mask,i)=>mask|(1<<i),0);

// Float32 attribute 14 is 1 exactly for these hedge records. The trial uses
// its fractional part only in a temporary draw copy. The stratum tests remain
// .5<z<1.5, and the tree zone and wind pin fields cannot overlap this code.
export function branchcutMark(index,bits,model,stratum){
  check((index===75||index===76)&&model===24&&stratum===1,"Unexpected Bamboo binding");
  check(Number.isInteger(bits)&&bits>0&&bits<=allowed&&(bits&~allowed)===0&&
    free.filter(i=>bits&(1<<i)).length===3,"Invalid branch selection");
  return 1+(bits*2+index-75)/65536;
}

export async function branchcutRows(meta,shrubs){
  verify(meta);
  const size=map=>Array.from(map.values()).reduce((n,set)=>n+set.size,0);
  check(meta.id==="bceeb93f22d4a11d"&&
    meta.ticket==="4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"&&
    meta.models[24]==="touge_hedge_bamboo"&&shrubs?.bytes===16626&&
    shrubs.shapes?.length===6&&shrubs.alternate?.length===6&&
    size(shrubs.holds)===829&&size(shrubs.ridgeRows)===14692,"Expected complete V9 Sprays selection");
  const response=await fetch(root+"lab-branchcut.json",{cache:"no-store"});
  check(response.ok,"Missing branch trial");
  const bytes=await response.arrayBuffer();
  await matching(bytes,branchcutDigest,"Bamboo branch trial");
  const doc=JSON.parse(new TextDecoder().decode(bytes));
  check(doc.version===1&&doc.frame===meta.frame&&doc.eligible===17&&doc.rows.length===3&&
    doc.index==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    doc.sprays==="f743919826e89966cc4dc513150366d5f564aa344bdac28d2e042f2ff8cff3ec",
    "Changed branch study");
  const counts=new Map(meta.proposal.cells.filter(c=>!c.trees).map(c=>[c.file,c.n]));
  const cuts=new Map();
  for(const [file,row,bits] of doc.rows){
    const packet=cuts.get(file)??new Map();
    check(Number.isSafeInteger(row)&&row>=0&&row<counts.get(file)&&!packet.has(row)&&
      !shrubs.holds.get(file)?.has(row)&&!shrubs.ridgeRows.get(file)?.has(row)&&
      !windPins.get(file)?.has(row),"Missing, duplicate or protected branch");
    branchcutMark(75,bits,24,1);
    packet.set(row,bits);
    cuts.set(file,packet);
  }
  cuts.bytes=bytes.byteLength;
  return cuts;
}

// Each card is an isolated indexed strip. Every vertex of an omitted card
// takes the same branch. The caller clips the entire strip at (2,2,0,1).
// The far mesh and all cards feeding its four blades remain unchanged.
export const branchcutVertex=`
bool branchcutDrop(vec4 plant,bool authored,int vertex){
 if(!authored||plant.y!=24.||plant.z<=1.||plant.z>=1.5)return false;
 int code=int((plant.z-1.)*65536.+.5);
 bool middle=(code&1)!=0;
 int id=vertex/(middle?6:8);
 if(vertex<0||id>=(middle?14:24))return false;
 if(id>=14){
   switch(id){
     case 14:id=9;break;
     case 16:id=11;break;
     case 17:id=4;break;
     case 19:id=6;break;
     case 21:id=8;break;
     case 23:id=2;break;
     default:return false;
   }
 }
 return (((code>>1)&${allowed})&(1<<id))!=0;
}
`;
