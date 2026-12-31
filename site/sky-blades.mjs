// Detail on existing short grass only. Construct a small permanent tuft
// in metres and let the viewer instance it over the original root poses.
// The support planes of the source fan are also the placement limits.
export function roofPlanes(points){
  const result=[];
  for(let i=0;i<points.length;i++){
    const [x,y,z]=points[i];
    for(let j=0;j<i;j++){
      const dx=points[j][0]-x,dy=points[j][1]-y,dz=points[j][2]-z;
      for(let k=0;k<j;k++){
        const ex=points[k][0]-x,ey=points[k][1]-y,ez=points[k][2]-z;
        const d=dx*ey-ex*dy;
        if(Math.abs(d)<1e-9)continue;
        const a=(dz*ey-ez*dy)/d,b=(dx*ez-ex*dz)/d,c=z-a*x-b*y;
        if(points.every(p=>p[2]<=a*p[0]+b*p[1]+c+1e-7))result.push([a,b,c]);
      }
    }
  }
  if(!result.length)throw Error("Empty tuft envelope");
  return result;
}

export function bladeTuft(model,perFoot=4){
  const points=model.pos.map(row=>row.map(v=>.01*v));
  const planes=roofPlanes(points);
  const ground=points.filter(p=>p[2]<0);
  if(ground.length!==26||!ground.every(p=>Math.abs(p[2]+.058)<1e-7))
    throw Error("The registered skirt attachments have changed");
  const vertices=[],indices=[];
  let state=371;
  function sample(){
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    return state/4294967296;
  }
  const put=(x,y,z,t,hue,shine)=>vertices.push(x,y,z,hue,.49*(1-t),shine);
  for(const [i,foot] of ground.entries()){
    const partner=ground[i^1];
    const bearing=sample()*2*Math.PI;
    const dx=partner[0]-foot[0],dy=partner[1]-foot[1];
    const span=Math.hypot(dx,dy);
    const group=.65*sample();
    for(let j=0;j<perFoot;j++){
      const hue=group+.35*sample();
      const t=(.012+.112*sample())/span;
      const x=foot[0]+dx*t,y=foot[1]+dy*t;
      const angle=bearing+(sample()-.5)*3.1;
      const extent=.015+.064*sample();
      const tx=x+extent*Math.cos(angle),ty=y+extent*Math.sin(angle);
      const high=Math.min(.162,...planes.map(([a,b,c])=>a*tx+b*ty+c));
      if(high<.092)continue;
      const top=high*(.71+.265*sample());
      const half=(.005+.005*sample())/span;
      const ex=dx*half,ey=dy*half;
      const shine=.82+.36*sample();
      const mx=x+.30*(tx-x),my=y+.30*(ty-y);
      const k=vertices.length/6;
      for(const s of [-1,1])put(x+ex*s,y+ey*s,foot[2],0,hue,shine);
      for(const s of [-1,1])put(mx+.62*ex*s,my+.62*ey*s,top*.38,.57,hue,shine);
      put(tx,ty,top,1,hue,shine);
      indices.push(k,k+1,k+2,k+1,k+3,k+2,k+2,k+3,k+4);
    }
  }
  return {vertices,indices};
}

// Only send roots within the camera's fine-detail radius. Use the same
// selection bins for both sides. The hold flags are in GPU copy space.
export function nearTufts(view,bins,dest){
  const [ex,ey,ez]=view.eye;
  let n=0;
  for(const bin of bins.slice(42,45)){
    for(let j=0;j<bin.count*16;j+=16){
      const p=bin.data;
      if(p[j+11]<0)continue;
      const x=p[j]-ex,y=p[j+1]-ey,z=p[j+2]-ez;
      if(x*x+y*y+z*z>=144)continue;
      if(n+16>dest.data.length){
        const next=new Float32Array(Math.max(n+16,2*n));
        next.set(dest.data);dest.data=next;
      }
      for(let k=0;k<16;k++)dest.data[n++]=p[j+k];
    }
  }
  dest.count=n/16;dest.version++;
}
