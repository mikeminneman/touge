// Optional close tier over the signed fine tufts. Geometry in model metres,
// offsets in the same frame, all existing vertex and instance fields intact.
import {tuftGather,tuftMesh,tuftProfiles} from "./sky-tufts.mjs";

// Above ten metres the extra corner pairs coincide exactly in shader space.
// Keep the detailed mesh for a centimetre beyond that, to absorb roundoff
// between the JS and GLSL distance tests over the whole stage.
export const rollGLSL=`
vec3 rollPosition(vec3 point,vec3 offset,float d){
  return point+offset*(1.-smoothstep(6.,10.,d));
}
`;
const tier=10.01;

const zero=[0,0,0];
const mid=(a,b)=>a.map((x,i)=>(x+b[i])*.5);
const delta=(a,b)=>a.map((x,i)=>x-b[i]);
const times=(p,k)=>p.map(x=>x*k);
const dot=(a,b)=>a.reduce((r,v,i)=>r+v*b[i],0);

// Equal sections on the incoming and outgoing ray halve a small angle.
// For larger angles the intermediate pair divides it into thirds. The
// endpoints, rest-colours and original blades at full distance are fixed.
export function bendSections(base,crest,tip,leaf=false){
  const incoming=delta(mid(...base),mid(...crest));
  const outgoing=delta(tip,mid(...crest));
  const a=Math.hypot(...incoming),b=Math.hypot(...outgoing);
  if(!(Math.min(a,b)>1e-5))throw Error("Collapsed tuft joint");
  const angle=Math.acos(Math.min(1,Math.max(-1,-dot(incoming,outgoing)/(a*b))));
  const small=!leaf&&angle<Math.PI/3;
  const reach=Math.min(.31*a,.61*b);
  const rise=crest.map((p,i)=>times(delta(base[i],p),reach/a));
  const fall=crest.map(p=>times(delta(tip,p),reach/b));
  if(small)return [rise,fall];
  const k=1/(1+2*Math.cos(angle/3));
  return [rise,rise.map((v,i)=>times(mid(v,fall[i]),2*k)),fall];
}

// The two original vertices at a joint become two or three *pairs* of
// identical GPU inputs. Only the extra attribute changes. At roll=0 the
// extra connecting triangles are degenerate, remaining triangles match Fine.
export function rollMesh(fine,model){
  const leaf=model===27,stride=leaf?17:5,step=leaf?33:9;
  const n=fine.vertices.length/6;
  if(!n||n%stride||fine.indices.length!==n/stride*step)
    throw Error("Changed fine tuft topology");
  const vertices=[],indices=[],roll=[];
  const vertex=k=>fine.vertices.slice(k*6,k*6+3);
  function put(k,offset=zero){
    const i=vertices.length/6;
    vertices.push(...fine.vertices.slice(6*k,6*k+6));
    roll.push(...offset);
    return i;
  }
  for(let k=0;k<n;k+=stride){
    const offset=k/stride*step;
    if(![0,1,2,1,3,2,2,3,4].every((i,j)=>fine.indices[offset+j]===k+i))
      throw Error("Changed blade winding");
    const sections=bendSections([vertex(k),vertex(k+1)],[vertex(k+2),vertex(k+3)],vertex(k+4),leaf);
    const map=[put(k),put(k+1)];
    let [l,r]=map;
    for(const [i,section] of sections.entries()){
      const a=put(k+2,section[0]),b=put(k+3,section[1]);
      if(i===1)map.push(a,b);
      indices.push(l,r,a,r,b,a);
      l=a;r=b;
    }
    const tip=put(k+4);
    map.push(tip);
    indices.push(l,r,tip);
    // Short lateral leaflets remain attached at their exact shared anchor.
    if(leaf){
      for(let j=5;j<stride;j++)map.push(put(k+j));
      for(let j=9;j<step;j++){
        const i=map[fine.indices[offset+j]-k];
        if(i===undefined)throw Error("Detached leaflet");
        indices.push(i);
      }
    }
  }
  return {vertices,indices,roll:new Float32Array(roll)};
}

function bin(){
  return {data:new Float32Array(0),count:0,version:0};
}

// Partition once, after the existing LOD, hold and distance decisions.
export function rollSplit(view,source,near,far){
  near.count=far.count=0;
  const [x,y,z]=view.eye;
  for(let i=0;i<source.count*16;i+=16){
    const data=source.data;
    const dx=data[i]-x,dy=data[i+1]-y,dz=data[i+2]-z;
    const dest=dx*dx+dy*dy+dz*dz<tier*tier?near:far;
    if(dest.count*16===dest.data.length){
      const next=new Float32Array(Math.max(512,dest.count*32));
      next.set(dest.data);dest.data=next;
    }
    for(let j=0;j<16;j++)dest.data[16*dest.count+j]=data[i+j];
    dest.count++;
  }
  near.version++;
  far.version++;
}

export function rollStudy(mats,lod,upload){
  const passes=tuftProfiles.map(profile=>{
    const model=profile[0];
    const fine=tuftMesh(model>=26?mats[model-26]:lod[model],model,true);
    return {profile,near:upload(rollMesh(fine,model)),far:upload(fine),cache:new WeakMap()};
  });
  return (view,plants,report,pose)=>{
    let total=0,rolled=0;
    for(const {profile,near,far,cache} of passes){
      let split=cache.get(plants);
      if(!split){
        split={all:bin(),near:bin(),far:bin()};cache.set(plants,split);
      }
      if(pose===undefined||pose!==split.pose){
        tuftGather(view,plants.bins,split.all,profile);
        rollSplit(view,split.all,split.near,split.far);
        split.pose=pose;
      }
      if(split.near.count)submit(near,split.near,report);
      if(split.far.count)submit(far,split.far,report);
      rolled+=split.near.count;total+=split.all.count;
    }
    report.tufts=total;
    report.rolled=rolled;
    return total;
  };
}

function submit(draw,bin,report){
  const tris=draw(bin,report);
  report.calls++;
  report.triangles+=tris;
  report.tuftTriangles=(report.tuftTriangles||0)+tris;
}
