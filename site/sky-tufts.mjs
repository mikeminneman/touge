// Additional rooted fans for the five signed short-herb volumes in V7.
// Local geometry is east, south, up in metres before the instance transform.
// A row stays in exactly one source LOD, including at a threshold crossing.
export const tuftProfiles=[
  // model, first browser bin, LOD0 position check, clumps, central half-width
  [26,42,740421009,19,.023],
  [27,45,1384226151,18,.028],
  [28,48,1901779298,16,.019],
  [0,0,253683765,21,.034],
  [2,6,105966547,21,.036]
];

// V7-only driver review. Hold all additional blades on these eleven plants,
// even in the faint part of their fade. Match the seed *after* GPU packing.
// The procedural shape and all unrelated roots remain available unchanged.
export const tuftHolds=new Map([
  [0,new Set([472581280,649049536,746428736,852015552,1126174592,1696861056,2809885184,3222953472,3926987008])],
  [27,new Set([417999200,1600711040])]
]);

// One fade per root. Adjacent roots do not vanish in a travelling ring.
// The metric hull inset below exceeds the permitted local wind displacement.
export const tuftGLSL=`
float tuftFade(float seed,float model,float d){
  float end=(model<8.||model==27.?22.:18.)-3.*seed;
  return 1.-smoothstep(end-6.,end,d);
}
vec3 tuftLimit(vec3 origin,vec3 breeze,vec4 size){
  vec3 shift=breeze-origin;
  float slack=.014*min(min(size.x,size.y),size.z);
  return origin+shift*min(1.,slack/max(1e-7,length(shift)));
}
`;

const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];

// Incremental 3-D convex hull. Keep *all* sides, including the underside of
// the spreading leaves. A 2-D roof test alone could invent a floating corner.
export function tuftPlanes(p){
  function furthest(value){
    let result=-1,best=1e-15;
    for(let i=0;i<p.length;i++){
      const s=value(p[i]);
      if(s>best){result=i;best=s;}
    }
    if(result===-1)throw Error("Flat tuft volume");
    return result;
  }
  const a=0,b=furthest(q=>Math.hypot(...sub(q,p[a])));
  const v=sub(p[b],p[a]);
  const c=furthest(q=>Math.hypot(...cross(v,sub(q,p[a]))));
  const n=cross(v,sub(p[c],p[a]));
  const d=furthest(q=>Math.abs(dot(n,sub(q,p[a]))));
  const centre=p[a].map((x,i)=>(x+p[b][i]+p[c][i]+p[d][i])/4);
  function face(i,j,k){
    const axis=cross(sub(p[j],p[i]),sub(p[k],p[i]));
    const length=Math.hypot(...axis);
    if(length<1e-12)throw Error("Degenerate tuft face");
    const sign=dot(axis,sub(p[i],centre))>0?1:-1;
    const normal=axis.map(x=>x*sign/length);
    return {ids:[i,j,k],normal,h:dot(p[i],normal)};
  }
  let faces=[face(a,b,c),face(a,b,d),face(a,c,d),face(b,c,d)];
  for(const [i,q] of p.entries()){
    const edges=new Map();
    faces=faces.filter(f=>{
      if(dot(f.normal,q)<=f.h+1e-10)return true;
      f.ids.forEach((j,m)=>{
        const k=f.ids[(m+1)%3],id=Math.min(j,k)*p.length+Math.max(j,k);
        if(!edges.delete(id))edges.set(id,[j,k]);
      });
      return false;
    });
    for(const [j,k] of edges.values())faces.push(face(i,j,k));
  }
  if(!faces.length||faces.some(f=>p.some(x=>dot(f.normal,x)>f.h+1e-7)))
    throw Error("Invalid tuft boundary");
  return faces;
}

export function tuftMesh(shape,model,fine=false){
  const profile=tuftProfiles.find(p=>p[0]===model);
  let checksum=2166136261;
  for(const row of shape.pos)for(const x of row)checksum=Math.imul(checksum^Math.round(x*1e5),16777619);
  if(!profile||checksum>>>0!==profile[2])throw Error("Check tuft volume and grounding again");
  const points=shape.pos.map(p=>p.map(x=>.01*x));
  const planes=tuftPlanes(points),inset=.022;
  const floor=Math.min(...points.map(p=>p[2]));
  const cap=Math.min(...planes.filter(f=>f.normal[2]>0).map(f=>(f.h-inset)/f.normal[2]));
  if(!(cap>.08))throw Error("Tuft crown collapsed");
  const vertices=[],indices=[];
  let state=profile[2];
  function sample(){
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    return state/4294967296;
  }
  const leafy=model===27,dry=model===28;
  const width=profile[4];
  const roots=[[width,0],[-width,0],[0,width],[0,-width]];
  const chords=[[0,1],[2,3],[0,2],[0,3],[1,2],[1,3]];
  function put(x,y,z,t,hue,shine){
    const p=[x,y,z];
    if(planes.some(f=>dot(p,f.normal)>f.h-(t?inset:0)+1e-7))throw Error("Tuft escaped its plant");
    vertices.push(...p,hue,.49*(1-t),shine);
  }
  function reach(theta,z){
    const dir=[Math.cos(theta),Math.sin(theta),0];
    let limit=Infinity;
    for(const {normal,h} of planes){
      const d=dot(normal,dir);
      if(d>1e-8)limit=Math.min(limit,(h-inset-z*normal[2])/d);
    }
    return limit;
  }
  if(fine){
    // Several shoots follow the same curved spine. Give each clump a
    // preferred lean and a different crest, with tips drooping away from
    // the high point. Preserve the same four registered base contacts.
    const axis=sample()*Math.PI*2;
    const mats=model>=26;
    const groups=leafy?12:mats?8:10;
    for(let i=0;i<groups;i++){
      const phi=axis+(i%3)*2.18+(.21+.41*sample())*(i%2?-1:1);
      const drift=(sample()-.5)*.64;
      const vigour=.68+.32*sample(),upright=i%4===1;
      const bladeColour=dry?1.16+.34*sample():leafy?.12+.43*sample():.10+.64*sample();
      const light=.81+.20*sample();
      const count=leafy?1:4;
      for(let j=0;j<count;j++){
        const a=phi+.147*(j-(count-1)/2)+.17*(sample()-.5);
        const colour=bladeColour+.135*(sample()-.5),shine=light*(.91+.21*sample());
        const crest=cap*vigour*(upright?.85+.14*sample():.68+.28*sample());
        const z=crest*(upright?1.03:.55+.38*sample());
        const heading=a+drift;
        const length=reach(heading,z)*(upright?.28+.36*sample():.82+.17*sample());
        const tx=length*Math.cos(heading),ty=length*Math.sin(heading);
        const centre=Math.min(length*(.41+.22*sample()),.73*reach(a,crest));
        const u=centre*Math.cos(a),v=centre*Math.sin(a);
        const tangent=a+1.57+.47*(sample()-.5);
        const dx=Math.cos(tangent),dy=Math.sin(tangent);
        const side=Math.round((tangent/Math.PI+4)*4)%4;
        const chord=chords[[0,sample()<.5?3:4,1,sample()<.5?2:5][side]];
        const base=chord.map(h=>roots[h]);
        if((base[0][0]-base[1][0])*dx+(base[0][1]-base[1][1])*dy>0)base.reverse();
        const k=vertices.length/6;
        for(const [x,y] of base)put(x,y,floor,0,colour,.64*shine);
        const half=width*(leafy?.29:.21+.26*sample());
        for(const sign of [-1,1])put(u+dx*half*sign,v+dy*half*sign,crest,.74,colour,shine*(1.+.10*sign));
        put(tx,ty,z,.89,colour,shine*.95);
        indices.push(k,k+1,k+2,k+1,k+3,k+2,k+2,k+3,k+4);
        if(!leafy)continue;
        // Short paired leaves on the fern-like mat. Each pair takes its
        // first vertex from the parent shoot, never an isolated point.
        for(const sign of [-1,1])for(let n=0;n<2;n++){
          const theta=a+sign*(.35+.43*sample())+.22*n*drift;
          const high=crest*(n?.46:.80)*(.92+.14*sample());
          const radius=reach(theta,high)*(.73+.22*sample());
          const x=radius*Math.cos(theta),y=radius*Math.sin(theta);
          const anchor=k+2+Number(sign>0),leaf=vertices.length/6;
          const tint=colour+.19*(sample()-.5);
          const cx=.53*u+.47*x,cy=.53*v+.47*y;
          const area=width*(.45+.35*sample());
          for(const t of [-1,1])put(cx+dy*t*area,cy-dx*t*area,(crest+high)*.49,.69,tint,shine*(.96+.08*t));
          put(x,y,high,.81,tint,.95*shine);
          indices.push(anchor,leaf,leaf+1,leaf+1,leaf,leaf+2);
        }
      }
    }
    return {vertices,indices};
  }
  // Tangled clumps share a bend direction and age. A folded central leaf
  // rises then spreads, flanked by pointed secondary shoots. Short roots
  // occupy four surveyed points in the existing basal plane.
  for(let i=0;i<profile[3];i++){
    const phi=2.39996323*i+.42*(sample()-.5);
    const angle=phi+.22*Math.sin(3*phi)+.11;
    const high=i%3===0;
    const top=cap*(high?.82+.17*sample():.44+.33*sample());
    const colour=dry?1.27+.47*sample():leafy?.02+.49*sample():.12+.81*sample();
    const age=.89+.37*sample();
    const span=high?.43+.41*sample():.80+.19*sample();
    const count=leafy||i%2===0?4:3;
    for(let j=0;j<count;j++){
      const a=angle+(j===0?0:(j%2?-1:1)*(.059+sample()*.33));
      const z=top*(j===0?1:.53+.46*sample());
      const distance=reach(a,z)*span*(j===0?1:.74+.26*sample());
      const tx=distance*Math.cos(a),ty=distance*Math.sin(a);
      const hue=colour+.19*(sample()-.5),shine=age*(.96+.30*sample());
      const k=vertices.length/6;
      const tangent=a+1.57+(.58*sample()-.29);
      const dx=Math.cos(tangent),dy=Math.sin(tangent);
      // Select a chord whose projection faces the clump's fan.
      const axis=Math.round((tangent/Math.PI+4)*4)%4;
      const chord=chords[[0,sample()<.5?3:4,1,sample()<.5?2:5][axis]];
      const base=chord.map(h=>roots[h]);
      if((base[0][0]-base[1][0])*dx+(base[0][1]-base[1][1])*dy>0)base.reverse();
      for(const [x,y] of base)put(x,y,floor,0,hue,.72*shine);
      if(j===0||j===2&&leafy){
        const rise=high?.61:Math.min(.92,.76+.22*sample());
        const x=tx*.50,y=ty*.50;
        const half=width*(leafy?1.07:.69)*(.84+.41*sample());
        for(const side of [-1,1])put(x+dx*half*side,y+dy*half*side,z*rise,.66,hue,shine*(1.+.12*side));
        indices.push(k,k+1,k+2,k+1,k+3,k+2,k+2,k+3,k+4);
      }else indices.push(k,k+1,k+2);
      put(tx,ty,z,1,hue,shine);
    }
  }
  return {vertices,indices};
}

export function tuftRange(seed,model){
  return (model<8||model===27?22:18)-3*seed;
}

// Read the visible strict proposal after its normal LOD selection and
// wind holds. Never update the caller's instance data, pins or LOD counts.
export function tuftGather(view,bins,dest,profile){
  const [model,start]=profile,[x,y,z]=view.eye;
  const held=tuftHolds.get(model);
  let count=0;
  for(let i=start;i<start+3;i++){
    const bin=bins[i],data=bin.data;
    for(let j=0;j<bin.count*16;j+=16){
      if(data[j+13]!==model||!(data[j+11]>0))continue;
      const dx=data[j]-x,dy=data[j+1]-y,dz=data[j+2]-z;
      const reach=tuftRange(data[j+3],model);
      if(dx*dx+dy*dy+dz*dz>=reach*reach)continue;
      if(held?.has(data[j+3]*4294967296))continue;
      if(count*16===dest.data.length){
        const expanded=new Float32Array(Math.max(16*32,32*count));
        expanded.set(dest.data);dest.data=expanded;
      }
      for(let k=0;k<16;k++)dest.data[16*count+k]=data[j+k];
      count++;
    }
  }
  dest.count=count;dest.version++;
}

// Invoke for the proposed side of layer 2 only, outside the shadow pass,
// with sward, fineBlades and tuftStudy enabled, natural disabled.
export function tuftStudy(mats,lod,upload,fine=false){
  const passes=tuftProfiles.map(profile=>{
    const model=profile[0];
    const draw=upload(tuftMesh(model>=26?mats[model-26]:lod[model],model,fine));
    return {profile,draw,cache:new WeakMap()};
  });
  return (view,plants,report,pose)=>{
    let total=0;
    for(const {profile,draw,cache} of passes){
      let bin=cache.get(plants);
      if(!bin){
        bin={count:0,data:new Float32Array(0),version:0};
        cache.set(plants,bin);
      }
      if(pose===undefined||pose!==bin.pose){
        tuftGather(view,plants.bins,bin,profile);
        bin.pose=pose;
      }
      if(bin.count){
        const tris=draw(bin,report);
        report.calls++;report.triangles+=tris;
        report.tuftTriangles=(report.tuftTriangles||0)+tris;
        total+=bin.count;
      }
    }
    report.tufts=total;
    return total;
  };
}
