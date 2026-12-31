// Original folded foliage volumes. Model space for the reference shapes
// is radius, radius, height. The eight sward meshes retain their native cm.
import {branchcutMark} from "./sky-branchcut.mjs";
import {visibleRoot} from "./growth-model.mjs";
import {species} from "./growth-crown.mjs";
import {visible} from "./art-pass-model.mjs";
import {windPins} from "./sky-wind-pins.mjs";

export function authoringMesh(model){
  const vertices=[];
  model.pos.forEach(([x,y,z],i)=>vertices.push(.01*x,.01*y,.01*z,...model.uv[i],1));
  return {vertices,indices:model.indices};
}

function volume(tree,cone,level,patch=0){
  const vertices=[],indices=[];
  function put(point,u,v,tone){vertices.push(...point,u,v,tone);return vertices.length/6-1;}
  function limb(a,b,w,r,n){
    for(let i=0;i<n;i++){
      function section(f){
        const x=Math.cos(f*Math.PI*2/n),y=Math.sin(f*Math.PI*2/n);
        const diffuse=.76+.22*(.25*x-.82*y);
        return [put([a[0]+x*w,a[1]+y*w,a[2]],0,-1,diffuse),put([b[0]+x*r,b[1]+y*r,b[2]],0,-1,diffuse)];
      }
      const [j,k]=section(i),[l,m]=section(i+1);
      indices.push(j,k,l,l,k,m);
    }
  }
  // Fold the centre band toward and away from sunlight. Texture coordinates
  // stay on the same blade or leaf cluster, including at the hinge.
  function spray(x,y,z,span,rise,heading,outward,ink,bend=true){
    const row=patch===1?0:.5,col=tree?.5:0;
    const cs=Math.cos(heading),sn=Math.sin(heading);
    const width=bend?2:1;
    let prev;
    for(let i=0;i<=width;i++){
      const q=i*2/width-1;
      function corner(h){
        const side=span*q*(1-.09*h);
        const push=outward*h+(i===1&&bend?.21*span:0);
        const point=[x+cs*side-sn*push,y+sn*side+cs*push,z+rise*h];
        return put(point,col+.002+.246*i/width,row+.496-.492*h,ink*(.78+.22*h));
      }
      const a=corner(0),b=corner(1);
      if(prev!==undefined)indices.push(prev,prev+1,a,a,prev+1,b);
      prev=a;
    }
  }
  if(tree){
    const close=level===0;
    if(level<2)limb([0,0,-.014],[.038,-.02,.73],.066,.019,close?6:4);
    else limb([0,0,-.012],[0,0,.62],.057,.025,3);
    const count=[18,9,4][level];
    for(let i=0;i<count;i++){
      const a=i*2.39996;
      const f=i/(count-1);
      const z=(cone?.115:.26)+f*(cone?.58:.39);
      const s=(cone?(.96-.68*f):(.72+.18*Math.sin(f*4.2)));
      const drift=level===2?0:s*(.21+.16*Math.sin(a*2.17));
      const span=level===2?(cone?1.02:1.04):s*(.71+.095*Math.cos(a*1.3));
      const x=-drift*Math.sin(a),y=drift*Math.cos(a);
      const rise=(1-z)*(.74+.26*f);
      spray(x,y,z,span,rise,a,.14*s,.84+.16*Math.cos(a*.6),close);
      if(close&&i%2===0){
        limb([0,0,z-.06],[x*1.35,y*1.35,z+.14],.022,.006,3);
      }
    }
  }else{
    const count=[8,5,3][level];
    for(let i=0;i<count;i++){
      const a=i*2.404;
      const outside=i>2;
      const span=outside?.48:.99;
      const shift=outside?.19:0;
      const high=outside?.41+.15*Math.sin(a):i===0?1:.8+.14*Math.sin(a);
      spray(-shift*Math.sin(a),shift*Math.cos(a),-.024,span,high,a,outside?.41:.055,.95+.12*Math.cos(a),level===0);
    }
  }
  return {vertices,indices};
}

export function plantShapes(kit){
  // 0–7 are exact Susuki. 8–11 are stock grass, shrub, deciduous and pine proxies.
  return [...kit.map(group=>group.map(authoringMesh)),
    ...[8,9,10,11].map(i=>[0,1,2].map(l=>volume(i>=10,i===11,l,i===8?1:2)))];
}

export function selection(view,root,i,shadow=false,ranges=[],natural=false,radius){
  const x=root[i]-view.eye[0],y=root[i+1]-view.eye[1],z=root[i+2]-view.eye[2];
  const d2=x*x+y*y+z*z;
  const source=root[i+13],kind=root[i+14],sward=source<8;
  const extra=source>=24,mat=source>=26;
  const enhanced=natural&&source>=10&&!extra;
  const shape=enhanced?species(source,root[i+3]):extra?source-12:sward?source:kind===2?(source===15||source===16?11:10):kind===1?9:8;
  const tree=kind===2;
  const last=ranges[root[i+15]]?.[1]??(tree?700:mat?105:extra?205:kind===1?240:sward?150:155);
  if(!shadow&&d2>last*last)return -1;
  radius??=Math.hypot(root[i+11],root[i+12]);
  const reach=shadow?90+radius:last;
  if(d2>reach*reach||(!shadow&&!visibleRoot(view,x,y,z,radius)))return -1;
  let lod;
  if(sward||extra){
    const scale=Math.max(root[i+8],root[i+9],root[i+10]);
    const size=1.47*scale/(view.tx*Math.max(.12,Math.sqrt(d2)));
    lod=size>=.105?0:size>=.043?1:2;
  }else{
    const first=tree?65:16,last=tree?172:45;
    lod=d2<first*first?0:d2<last*last?1:2;
  }
  return 3*shape+(shadow&&tree?1:lod);
}

export function makeBins(ranges=[],holds=null,freezeWind=false,crownIndex=null,allLevels=false,ridgeRows=null,cuts=null){
  const bins=Array.from({length:ridgeRows?105:crownIndex?(allLevels?99:87):holds?81:75},()=>({count:0,data:new Float32Array(16*64),version:0}));
  let lastKey,lastSeasons,lastGap,total;
  function gather(view,tiles,shadow,natural=false,key,seasonRows=null,omitMats=false){
    const seasons=shadow?null:seasonRows;
    if(key!==undefined&&key===lastKey&&lastSeasons===seasons&&omitMats===lastGap)return total;
    let n=0;
    for(const b of bins){b.count=0;b.version++;}
    for(const tile of tiles){
      if(tile.bounds&&!shadow&&view.clip&&!visible(tile.bounds.box,view.clip))continue;
      if(tile.bounds&&shadow&&tile.dist>170)continue;
      const data=tile.data;
      const zones=seasons?.get(tile.record.file);
      const keep=holds?.get(tile.record.file);
      const ridge=ridgeRows?.get(tile.record.file);
      const picks=cuts?.get(tile.record.file);
      const frozen=freezeWind?windPins.get(tile.record?.file):null;
      for(let i=0;i<data.length;i+=16){
        let index=selection(view,data,i,shadow,ranges,natural,tile.bounds?.radii[i/16]);
        // Skip just the registered 26–28 models before shadows and near tufts.
        if(index<0||(omitMats&&index>=42&&index<=50))continue;
        const sourceRow=tile.sourceRows?.[i/16]??i/16;
        if(holds&&index>=36&&index<42&&!keep?.has(sourceRow))index+=ridge?.has(sourceRow)?63:39;
        if(crownIndex&&natural&&!shadow&&index>=51&&index<=68&&(allLevels||index%3===0)){
          const alternate=crownIndex(index,tile.record.file,sourceRow);
          if(alternate>=0)index=81+alternate;
        }
        const b=bins[index];
        if(b.count*16===b.data.length){
          const a=new Float32Array(b.data.length*2);
          a.set(b.data);b.data=a;
        }
        for(let j=0;j<16;j++)b.data[16*b.count+j]=data[i+j];
        // Use the sign bit only in the GPU copy. The immutable tile stays
        // unsigned for culling, the root ledger and the ground shade mask.
        // GPU copy only. The integer part still describes the tree layer.
        // Compact return packets use the corresponding parent row.
        if(picks&&(index===75||index===76)){
          const bits=picks.get(sourceRow);
          if(bits)b.data[16*b.count+14]=branchcutMark(index,bits,data[i+13],data[i+14]);
        }
        if(zones&&data[i+14]===2)b.data[16*b.count+14]=2+zones[sourceRow]/16;
        if(frozen?.has(sourceRow))b.data[16*b.count+11]*=-1;
        b.count++;n++;
      }
    }
    lastKey=key;lastSeasons=seasons;lastGap=omitMats;total=n;
    return n;
  }
  return {bins,gather};
}
