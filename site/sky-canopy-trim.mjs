// Common branchlets carry the silhouette across both handoffs.
// Reproduce with integrations.sky_canopy_register in the private study.
import {crown} from "./growth-crown.mjs";
import {canopyFine,canopyFineIndex} from "./sky-canopy-fine.mjs";
export {canopyAtlas} from "./sky-canopy-fine.mjs";

// Preserve both original distant trunks and use a strict subset of the Fine
// spray corners. Numbering excludes wood and the original foot cards.
function sheets(shape){
  const {vertices:v,indices:ids}=canopyFine(shape);
  const pine=shape===19||shape===20;
  const foot=50+6*(pine?0:3+(shape-17)%2)+4*(shape>=21?7:9);
  const sheets=[];
  for(let i=0;i<ids.length;){
    const first=ids[i];let last=first;
    do{
      last=Math.max(last,ids[i],ids[i+1],ids[i+2]);
      i+=3;
    }while(i<ids.length&&ids[i]<=last);
    if(first<foot||v[first*6+4]>=.75)continue;
    if(last-first!==5&&last-first!==7)throw Error("Unknown branchlet order");
    sheets.push({vertices:[...v.slice(first*6,(first+2)*6),...v.slice((last-1)*6,(last+1)*6)],
                 indices:[0,1,2,2,1,3]});
  }
  return sheets;
}


function common(shape,size){
 const pool=sheets(shape);
 const points=[];
 for(const part of pool)for(let j=0;j<24;j+=6)points.push(part.vertices.slice(j,j+3));
 function corner(x,y,z){
   // Use only convex combinations of actual Fine spray corners. Retain a
   // smoother projected edge than the single closest corner provides.
   let u,v,w,a=Infinity,b=Infinity,c=Infinity;
   for(const p of points){
     const d=(x-p[0])**2+(y-p[1])**2+6.25*(z-p[2])**2;
     if(d<a){w=v;c=b;v=u;b=a;u=p;a=d;}
     else if(d<b){w=v;c=b;v=p;b=d;}
     else if(d<c){w=p;c=d;}
   }
   return u.map((q,j)=>.5*q+.3*v[j]+.2*w[j]);
 }
 const pine=shape===19||shape===20;
 const kind=(shape-17)>>1;
 const options=[];
 for(let k=0;k<57;k++){
   const angle=(k*2.39996+shape*.43);
   const radial=.12+.075*(k%5),height=.30+.438*((k%13)/12);
   const width=(.68+.14*Math.cos(k*1.55))*size*(pine?1.19-height*.62:1);
   const rise=(.19+.035*Math.sin(k*.98))*size;
   const c=Math.cos(angle),s=Math.sin(angle);
   const vertices=[];
   for(const f of [-1,1])for(const t of [-1,1]){
     const across=f*width*(1+.078*t);
     const depth=radial+t*(.14+.075*Math.sin(angle*7.3));
     const z=height+t*rise+f*.071*Math.sin(angle*3.61);
     const p=corner(c*depth-s*across,s*depth+c*across,z);
     vertices.push(...p,((k%3)+.5+.489*f)*.25,(kind+.5-.489*t)*.25,
        .735+.235*height+.101*t-.026*f);
   }
   options.push({vertices,indices:[0,1,2,2,1,3]});
 }
 return options;
}
function stacks(shape,selection,far){
  const {size,which}=selection;
  const all=common(shape,size).concat(sheets(shape));
  const source=crown(shape,far?2:1);
  const vertices=source.vertices.slice(0,far?48:72);
  const indices=source.indices.slice(0,far?18:30);
  for(const id of which.slice(0,far?(shape===19||shape===20?14:12):which.length)){
    const n=vertices.length/6;
    vertices.push(...all[id].vertices);
    indices.push(...all[id].indices.map(i=>i+n));
  }
  return {vertices,indices};
}

const groups=[
  [20,53,24,9,28,12,29,48,52,49,38,40,181,173,113,185,103,93,83,122,67,152,131,62,160,60,178,61,57,149,72],
  [8,40,12,13,44,49,14,37,4,25,52,33,113,181,152,64,93,83,140,153,63,103,149,131,184,73,121,59,80,108,160],
  [9,24,1,51,32,10,53,12,19,52,48,11,27,37,61,129,141,57,66,127,73,71,130,58,85,103,72,79,134,91,63,67,115],
  [12,0,48,44,33,11,38,52,29,37,23,51,18,32,67,61,141,129,58,66,134,85,73,130,59,65,121,138,75,89,79,97,83],
  [7,40,37,4,48,0,12,19,28,8,51,24,149,180,152,60,148,113,63,64,153,134,82,100,181,83,68,146,131,103,162],
  [7,25,4,53,37,8,28,9,13,23,19,12,143,64,152,163,145,103,59,160,181,148,97,113,62,166,154,63,131,116,83],
];

export function canopyTrim(shape,lod=0){
  if(!Number.isInteger(shape)||shape<17||shape>22||!Number.isInteger(lod)||lod<0||lod>2){
    throw RangeError("Unknown tree family or level");
  }
  if(lod===0)return canopyFine(shape);
  return stacks(shape,{size:.74,which:groups[shape-17]},lod===2);
}

export function canopyTrimIndex(index,file,row){
  if(!Number.isInteger(index)||index<51||index>68)return -1;
  const lod=index%3;
  const base=canopyFineIndex(index-lod,file,row);
  return base<0?-1:base+lod*6;
}
