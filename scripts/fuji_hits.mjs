// Offline two-sided surface ray tests with a compact bounding hierarchy.
// Positions and face indices are unmodified local ENU metres. Ray direction is unit length.
export function hierarchy(v, indices, stride=8, leaf=12) {
  if (!Number.isSafeInteger(stride) || stride<3 || v.length%stride ||
      !Number.isSafeInteger(leaf) || leaf<1 || !indices.length || indices.length%3)
    throw Error("Invalid sight mesh size");
  for (let i=0;i<v.length;i+=stride)
    if (!Number.isFinite(v[i]) || !Number.isFinite(v[i+1]) || !Number.isFinite(v[i+2]))
      throw Error("Non-finite sight vertex");
  for (const index of indices)
    if (!Number.isInteger(index) || index<0 || index>=v.length/stride)
      throw Error("Invalid sight mesh index");
  const n=indices.length/3, order=new Uint32Array(n), c=new Float32Array(3*n);
  for(let i=0;i<n;i++){
    order[i]=i;
    const a=stride*indices[i*3],b=stride*indices[i*3+1],r=stride*indices[i*3+2];
    for(let j=0;j<3;j++) c[j+i*3]=(v[a+j]+v[b+j]+v[r+j])/3;
  }
  const nodes=[];
  function make(a,b,depth) {
    const k=nodes.length, node=[Infinity,Infinity,Infinity,-Infinity,-Infinity,-Infinity,0,0];
    nodes.push(node);
    for(let j=a;j<b;j++){
      const p=3*order[j];
      for(let h=0;h<3;h++){
        const w=stride*indices[p+h],x=v[w],y=v[w+1],z=v[w+2];
        if(x<node[0])node[0]=x;if(y<node[1])node[1]=y;if(z<node[2])node[2]=z;
        if(x>node[3])node[3]=x;if(y>node[4])node[4]=y;if(z>node[5])node[5]=z;
      }
    }
    if(b-a<=leaf) {node[6]=-(a+1);node[7]=b;return k;}
    let axis=0;
    for(let j=1;j<3;j++)if(node[j+3]-node[j]>node[axis+3]-node[axis])axis=j;
    const pivot=(node[axis]+node[axis+3])*.5;
    let left=a,right=b-1;
    while(left<=right){
      if(c[3*order[left]+axis]<pivot)left++;
      else{let tmp=order[left];order[left]=order[right];order[right--]=tmp;}
    }
    // Bound recursion for pathological splits, including coincident triangles.
    if(left===a||left===b||depth>=48)left=Math.floor((a+b)/2);
    node[6]=make(a,left,depth+1);node[7]=make(left,b,depth+1);
    return k;
  }
  make(0,n,0);
  const bb=new Float64Array(nodes.length*8);
  for(let i=0;i<nodes.length;i++)bb.set(nodes[i],i*8);
  const stack=new Int32Array(256);
  function hit(o,d,far=45000){
    const ox=o[0],oy=o[1],oz=o[2],dx=d[0],dy=d[1],dz=d[2];
    const rx=1/dx,ry=1/dy,rz=1/dz;
    const xx=dx<0?3:0,yy=dy<0?4:1,zz=dz<0?5:2;
    let count=1,limit=far;
    stack[0]=0;
    while(count>0){
      const j=stack[--count]*8;
      // A parallel ray on a slab boundary still touches the node.
      const near=Math.max(.12,dx?(bb[j+xx]-ox)*rx:-Infinity,
        dy?(bb[j+yy]-oy)*ry:-Infinity,dz?(bb[j+zz]-oz)*rz:-Infinity);
      if(near>limit ||
         (dx ? near>(bb[j+3-xx]-ox)*rx : ox<bb[j]||ox>bb[j+3]) ||
         (dy ? near>(bb[j+5-yy]-oy)*ry : oy<bb[j+1]||oy>bb[j+4]) ||
         (dz ? near>(bb[j+7-zz]-oz)*rz : oz<bb[j+2]||oz>bb[j+5]))continue;
      const l=bb[j+6],r=bb[j+7];
      if(l>0){stack[count++]=l;stack[count++]=r;continue;}
      // Two-sided Möller–Trumbore. Exclude the camera and far endpoints.
      for(let i=-l-1;i<r;i++){
        const z=3*order[i],a=stride*indices[z],b=stride*indices[z+1],c=stride*indices[z+2];
        const ux=v[b]-v[a],uy=v[b+1]-v[a+1],uz=v[b+2]-v[a+2];
        const vx=v[c]-v[a],vy=v[c+1]-v[a+1],vz=v[c+2]-v[a+2];
        const fx=dy*vz-dz*vy,fy=dz*vx-dx*vz,fz=dx*vy-dy*vx;
        const det=fx*ux+fy*uy+fz*uz;
        if(Math.abs(det)<1.e-11)continue;
        const ax=ox-v[a],ay=oy-v[a+1],az=oz-v[a+2];
        const s=(ax*fx+ay*fy+az*fz)/det;
        if(s< -1e-9 || s>1.000000001)continue;
        const qx=ay*uz-az*uy,qy=az*ux-ax*uz,qz=ax*uy-ay*ux;
        const t=(dx*qx+dy*qy+dz*qz)/det;
        if(t< -1e-9||s+t>1.000000001)continue;
        const distance=(qx*vx+qy*vy+qz*vz)/det;
        if(distance>.12&&distance<limit)limit=distance;
      }
    }
    return limit===far?Infinity:limit;
  }
  return hit;
}
