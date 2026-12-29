import {clamp} from "./stage-model.mjs";

export const presets=["Bare","Grass","Mixed"];
export const panes=[3,5,7,5];
export const atlasSize=256, shadeSize=1024;
export function mapFrames(rect,bytes){
  if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isSafeInteger))
    throw Error("Invalid map region");
  const [x,y,w,h]=rect,n=4*w*h;
  if(x<0||y<0||w<=0||h<=0||x+w>1024||y+h>1024||bytes.length!==2*n)
    throw Error("Invalid map region size");
  return [bytes.subarray(0,n),bytes.subarray(n)];
}
export function choices(p) {
  function number(name,fallback,lo,hi) {
    const n=Number(p.get(name)??fallback);
    return Number.isFinite(n)?clamp(n,lo,hi):fallback;
  }
  const version=["bare","grass","mixed"].indexOf(p.get("v"));
  return {distance:number("m",391,0,650),yaw:number("yaw",0,-35,45),
    planting:version<0?2:version,split:number("wipe",0,0,1),
    study:Math.max(0,["lit","raw","light"].indexOf(p.get("view"))),relief:p.get("valley")==="soft"};
}

export function validate(base,report,plants) {
  if(!plants.frame || plants.frame!==base.frame || base.axes!=="ENU" ||
     plants.stage!==report.lean.stage_ucas_sha256 || !plants.stage ||
     plants.length!==base.length || !Array.isArray(plants.meshes) ||
     plants.meshes.length!==base.meshes.length ||
     base.meshes.some((m,i)=>m.sha256!==plants.meshes[i] || !m.sha256) ||
     plants.indexHashes?.["mesh.npz"]!==base.hashes["mesh.npz"] ||
     !plants.sites?.length) throw Error("Different survey or build. Regenerate the verge review.");
  for(const s of plants.sites) {
    if (s.length!==9 || !s.every(Number.isFinite) || s[3]<=0 || s[4]<=0 ||
        ![0,1,2].includes(s[5]) || !Number.isSafeInteger(s[6]) ||
        !Number.isSafeInteger(s[8]) || !plants.runs[s[8]])
      throw Error("Invalid verge instance.");
  }
}

// World-space masks remain fixed through the ride. R is grass and G includes scrub.
export function groundMask(sites,size=shadeSize) {
  const xs=sites.map(s=>s[0]),ys=sites.map(s=>s[1]);
  const x0=Math.min(...xs)-6,y0=Math.min(...ys)-6;
  const span=6+Math.max(10,Math.max(...xs)-x0,Math.max(...ys)-y0);
  const scale=size/span, data=new Uint8Array(size*size*2);
  for(const [x,y,,r,,kind] of sites) {
    const u=(x-x0)*scale-.5, v=(y-y0)*scale-.5, radius=Math.max(1.35,r*scale*1.48);
    for(let j=Math.max(0,Math.ceil(v-radius));j<=Math.min(size-1,v+radius);j++)
      for(let i=Math.max(0,Math.ceil(u-radius));i<=Math.min(size-1,u+radius);i++){
        const w=1-((i-u)**2+(j-v)**2)/(radius*radius);
        if(w<=0) continue;
        const index=2*(j*size+i), level=Math.round((kind?250:194)*w*w);
        if(!kind) data[index]=Math.max(level,data[index]);
        data[index+1]=Math.max(level,data[index+1]);
      }
  }
  return {data,extent:[x0,y0,span]};
}

// Reuse the original 235 trunk positions and height/radius estimates. The
// clusters fill a tapered crown within that envelope, including the top tuft.
export function crowns(trees) {
  const out=[];
  for(const [x,y,z,h,r] of trees) {
    let seed=(Math.round(x*100)*7421+Math.round(y*100)*197)>>>0;
    const rnd=()=> (seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296;
    const az=rnd()*6.28,low=.26+rnd()*.17;
    for(let i=0;i<23;i++){
      const t=i/22, angle=az+i*2.4+.6*rnd();
      const radius=r*(.34+.19*rnd());
      const offset=i<2?0:(r-radius)*(.45+.55*rnd())*Math.sqrt(1-t*t);
      const size=.22+.15*rnd();
      const rise=Math.min(1,low+.14+t*(1-low-.14)+.12*(rnd()-.5));
      out.push([x+offset*Math.cos(angle),y+offset*Math.sin(angle),z+h*(rise-size),
        radius,h*size,3,Math.floor(rnd()*16777216)]);
    }
  }
  return out;
}

// One instanced draw per growth form. Each vertex stays in the tested cylinder.
export function batches(sites,trees=[]) {
  return panes.map((cards,kind)=>{
    const rows=kind===3?crowns(trees):sites.filter(s=>s[5]===kind);
    const points=new Float32Array(rows.length*8);
    rows.forEach(([x,y,z,r,h,,id],i)=>{
      const seed=id>>>0;
      points.set([x,y,z,r,h,(seed%997)/997,((seed>>>6)%941)/941,((seed>>>12)%883)/883],i*8);
    });
    return {points,cards,kind,count:rows.length,triangles:rows.length*cards*2};
  });
}
export function gpuBytes(count) {
  const mip=(w,h,b)=>{let size=0;
    while(true){
      size+=w*h*b;
      if(w===1&&h===1) return size;
      w=Math.max(1,w>>1); h=Math.max(1,h>>1);
    }
  };
  return mip(4*atlasSize,2*atlasSize,4)+mip(shadeSize,shadeSize,2)+count*32;
}
