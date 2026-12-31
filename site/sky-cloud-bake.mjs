// Private CPU bake, Node only. No media inputs. Coordinates are ENU metres.
import {createHash} from "node:crypto";
import {mkdirSync,writeFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {deflateSync} from "node:zlib";
import {solarFrame} from "./sky-shadow.mjs";

const tau=2*Math.PI;
const clip=x=>Math.min(1,Math.max(0,x));
function smooth(a,b,x){const f=clip((x-a)/(b-a));return f*f*(3-2*f)}
const skyAxis=[.29,-.51,.805],normal=Math.hypot(...skyAxis);
export const suns=[skyAxis.map(v=>v/normal),...["overhead","low"].map(key=>solarFrame([0,0,0],key).basis.slice(6))];

function field(seed){
  const table=new Float32Array(64**3);
  let state=seed>>>0;
  for(let i=0;i<table.length;i++){
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    table[i]=state/4294967296-.5;
  }
  return function noise(x,y,z){
    const u=Math.floor(x),v=Math.floor(y),w=Math.floor(z);
    let a=x-u,b=y-v,c=z-w;
    a*=a*(3-2*a);b*=b*(3-2*b);c*=c*(3-2*c);
    const i=u&63,j=(u+1)&63,k=(v&63)*64,m=((v+1)&63)*64,q=(w&63)*4096,s=((w+1)&63)*4096;
    return (1-c)*((1-b)*((1-a)*table[q+k+i]+a*table[q+k+j])+b*((1-a)*table[q+m+i]+a*table[q+m+j]))+
      c*((1-b)*((1-a)*table[s+k+i]+a*table[s+k+j])+b*((1-a)*table[s+m+i]+a*table[s+m+j]));
  };
}

// Build updrafts from broad humid areas. A shallow condensation layer keeps
// the darker bases relatively level while tops and margins erode independently.
export function volume(seed=923,n=640,h=64){
  if(!Number.isInteger(n)||!Number.isInteger(h)||n<32||n>768||h<8||h>80)throw Error("Cloud grid");
  const dx=14720/n,dz=1408/h,base=782,vox=new Uint8Array(n*n*h*4);
  const noise=field(seed);
  for(let y=1;y<n-1;y++)for(let x=1;x<n-1;x++){
    const e=(x-(n-1)*.5)*dx,r=(y-(n-1)*.5)*dx;
    const radius=Math.hypot(e,r);
    if(radius>7240)continue;
    const cover=.77*noise(e/2190,r/2190,12.8)+.73*noise(e/973,r/973,7.15)
      +.39*noise(e/531,r/531,9.2)-.046;
    if(cover<-.19)continue;
    const top=195+1180*smooth(-.14,.48,cover);
    const floor=54+79*noise(e/468,r/468,21.1)+31*noise(e/121,r/121,9.4);
    const margin=(1-smooth(5750,7190,radius))*smooth(-.19,.025,cover)*(.62+.38*smooth(2000,4300,radius));
    for(let k=0;k<h;k++){
      const z=k*dz;
      if(z<floor-23||z>top+265)continue;
      const u=e-.31*z,v=r-.2*z;
      const shape=.37*noise(u/411,v/411,z/328+5.4)+.28*noise(u/170,v/170,z/155+11.1)
        +.191*noise(u/91,v/91,z/82+7.8)+.148*noise(u/42,v/42,z/39+8.4)+.096*noise(u/25,v/25,z/27+19.);
      const cap=smooth(top*.14,top+230,z);
      const moist=.60*cover-.013+shape-.34*cap;
      const q=margin*smooth(-.014,.098,moist)*smooth(-20,48,z-floor)*smooth(-85,108,top-z);
      vox[((k*n+y)*n+x)*4+3]=Math.round(255*q);
    }
  }
  return {n,h,base,dx,dz,vox};
}

// Sweep from the top in the sun direction. Interpolate the previous optical
// depth, allowing each layer to shade the next even over an empty interval.
export function illuminate(grid,axis,channel){
  const {n,h,dx,dz,vox}=grid;
  const u=axis[0]/axis[2]*dz/dx,v=axis[1]/axis[2]*dz/dx;
  const i=Math.floor(u),j=Math.floor(v),a=u-i,b=v-j;
  const edge=Math.max(Math.abs(i),Math.abs(j))+2;
  let above=new Float32Array(n*n),now=new Float32Array(n*n);
  const scale=.015*dz/(255*axis[2]);
  for(let k=h-1;k>=0;k--){
    const height=k/h;
    for(let y=edge;y<n-edge;y++)for(let x=edge;x<n-edge;x++){
      const p=y*n+x,id=(k*n*n+p)*4,r=p+j*n+i;
      const tau=(1-b)*((1-a)*above[r]+a*above[r+1])+b*((1-a)*above[r+n]+a*above[r+n+1]);
      const q=vox[id+3];
      now[p]=tau+q*scale;
      if(q){
        const depth=tau+.5*q*scale;
        const lit=.44*Math.exp(-depth)+.21*Math.exp(-.28*depth)+.28*Math.exp(-.067*depth)
          +.07*smooth(.05,.76,height);
        vox[id+channel]=Math.round(q*lit);
      }
    }
    const swap=above;above=now;now=swap;
  }
}

function trilerp(grid,p,n,a,b,c){
  const o=n*4,t=n*o;
  return (1-c)*((1-b)*((1-a)*grid[p]+a*grid[p+4])+b*((1-a)*grid[p+o]+a*grid[p+o+4]))
      +c*((1-b)*((1-a)*grid[p+t]+a*grid[p+t+4])+b*((1-a)*grid[p+t+o]+a*grid[p+t+o+4]));
}

export function integrate(grid,width=2048,height=512,step=18){
  const {n,h,base,dx,dz,vox}=grid;
  if(!(width>=4&&width<=2048&&height===width/4&&step>=6))throw Error("Sky dimensions");
  const out=new Uint8Array(width*height*4);
  const centre=(n-1)*.5,scale=.0138*step/255;
  for(let j=0;j<height;j++){
    const theta=(j+.5)*Math.PI/(2*height);
    const s=Math.sin(theta),c=Math.cos(theta);
    const start=base/s,end=Math.min((base+(h-1)*dz)/s,7290/c);
    if(start>=end)continue;
    for(let i=0;i<width;i++){
      const phi=tau*(i+.5)/width;
      const east=Math.sin(phi)*c/dx,north=Math.cos(phi)*c/dx;
      let T=1,l0=0,l1=0,l2=0;
      for(let d=start+.5*step;d<end&&T>.004;d+=step){
        const u=centre+d*east,v=centre+d*north,w=(d*s-base)/dz;
        const x=Math.floor(u),y=Math.floor(v),z=Math.floor(w);
        if(x<0||y<0||z<0||x>=n-1||y>=n-1||z>=h-1)continue;
        const p=((z*n+y)*n+x)*4,a=u-x,b=v-y,f=w-z;
        const q=trilerp(vox,p+3,n,a,b,f);
        if(q<.2)continue;
        const alpha=1-Math.exp(-scale*q);
        const gain=alpha*T/q;
        l0+=gain*trilerp(vox,p,n,a,b,f);
        l1+=gain*trilerp(vox,p+1,n,a,b,f);
        l2+=gain*trilerp(vox,p+2,n,a,b,f);
        T*=1-alpha;
      }
      const idx=(j*width+i)*4;
      out[idx]=Math.round(l0*255);
      out[idx+1]=Math.round(l1*255);
      out[idx+2]=Math.round(l2*255);
      out[idx+3]=Math.round((1-T)*255);
    }
  }
  // Every longitude at the zenith converges to the same sky colour.
  const last=(height-1)*width*4;
  for(let k=0;k<4;k++){
    let sum=0;
    for(let x=0;x<width;x++)sum+=out[last+4*x+k];
    for(let x=0;x<width;x++)out[last+4*x+k]=Math.round(sum/width);
  }
  return out;
}

export function bake(seed=923,n=640,h=64,width=2048,step=18){
  const grid=volume(seed,n,h);
  suns.forEach((axis,i)=>illuminate(grid,axis,i));
  return integrate(grid,width,width/4,step);
}

export const hash=b=>createHash("sha256").update(b).digest("hex");
export function pack(data){
  if(data.byteLength!==2048*512*4)throw Error("Unexpected sky size");
  const buf=deflateSync(data,{level:9});
  const meta={version:1,profile:"summer",size:[2048,512],format:"RGBA8",
    sun:["original","overhead","low"],
    packet:{file:hash(buf)+".bin",bytes:buf.length,size:data.length,compressed:true},
    rawSha256:hash(data)};
  return {buf,meta};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const name=process.argv[2];
  if(!/^[a-z][a-z0-9-]{0,31}$/.test(name??""))throw Error("Choose a new study name");
  const root=resolve(".work/skyline/lab/cloud"),folder=join(root,name);
  mkdirSync(root,{recursive:true});mkdirSync(folder);
  const {buf,meta}=pack(bake());
  writeFileSync(join(folder,meta.packet.file),buf,{flag:"wx"});
  const doc=JSON.stringify(meta)+"\n";
  writeFileSync(join(folder,"cloud.json"),doc,{flag:"wx"});
  console.log(hash(doc),doc);
}
