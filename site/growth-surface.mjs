// Optional V6 field surface. Pages are addressed in local east/north metres.
// Bilinear taps crossing cell edges are resolved in the world grid, including
// zero support on the previously unpainted side of any missing neighbour.
import {check,packet,root} from "./growth-model.mjs";

export function surfacePlan(doc,meta,maxSide){
  check(meta.ticket&&doc.ticket===meta.ticket&&doc.mesh===meta.mesh&&doc.frame===meta.frame&&
    doc.cell===128&&doc.n===256&&doc.cells?.length>0&&doc.cells.length<=512,
    "This field study belongs to a different planting pass.");
  const columns=Math.ceil(Math.sqrt(doc.cells.length)),rows=Math.ceil(doc.cells.length/columns);
  check(columns*doc.n<=maxSide,"The field study needs a larger texture limit.");
  const page=new Uint8Array(256*256*2);
  const locations=doc.cells.map(({xy,size},i)=>{
    check(size===doc.n*doc.n*3&&xy.length===2&&xy.every(x=>Number.isInteger(x)&&x>=-128&&x<128),
      "Wrong field cell");
    const offset=2*(xy[0]+128+256*(xy[1]+128));
    check(!page[offset],"Repeated field cell");
    const col=i%columns,row=Math.floor(i/columns);
    page[offset]=col+1;page[offset+1]=row+1;
    return [doc.n*col,doc.n*row];
  });
  return {page,locations,width:columns*doc.n,height:rows*doc.n};
}

export function fieldMap(gl,meta){
  const t=gl.TEXTURE_2D;
  function allocate(unit,format,w,h,filter){
    gl.activeTexture(gl.TEXTURE0+unit);
    const handle=gl.createTexture();gl.bindTexture(t,handle);
    gl.texStorage2D(t,1,format,w,h);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,filter);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,filter);
    return handle;
  }
  const empty=[allocate(14,gl.RG8,1,1,gl.NEAREST),allocate(15,gl.RGB8,1,1,gl.LINEAR)];
  let loaded=false;
  return async function load(){
    if(loaded)return 0;
    const response=await fetch(root+"surface.json",{cache:"no-store"});
    check(response.ok,"No optional surface for this review.");
    const doc=await response.json();
    const {page,locations,width,height}=surfacePlan(doc,meta,gl.getParameter(gl.MAX_TEXTURE_SIZE));
    const {cells,n}=doc;
    const addresses=allocate(14,gl.RG8,256,256,gl.NEAREST);
    gl.texSubImage2D(t,0,0,0,256,256,gl.RG,gl.UNSIGNED_BYTE,page);
    const rgb=allocate(15,gl.RGB8,width,height,gl.LINEAR);
    let next=0;
    async function worker(){
      while(next<cells.length){
        const id=next++;
        const data=new Uint8Array(await packet(cells[id]));
        gl.activeTexture(gl.TEXTURE15);
        gl.bindTexture(t,rgb);
        gl.texSubImage2D(t,0,...locations[id],n,n,gl.RGB,gl.UNSIGNED_BYTE,data);
      }
    }
    const jobs=await Promise.allSettled(Array.from({length:6},worker));
    const failure=jobs.find(j=>j.status==="rejected");
    if(failure){
      gl.deleteTexture(rgb);gl.deleteTexture(addresses);
      for(let i=0;i<2;i++){
        gl.activeTexture(gl.TEXTURE0+14+i);gl.bindTexture(t,empty[i]);
      }
      throw failure.reason;
    }
    for(const handle of empty)gl.deleteTexture(handle);
    loaded=true;
    return cells.reduce((a,t)=>a+t.bytes,0);
  };
}

export const fieldShader=`
uniform sampler2D fieldPage,fieldRGB;
uniform bool fields;
ivec2 address(ivec2 tile){
 ivec2 record=ivec2(round(texelFetch(fieldPage,tile+128,0).rg*255.));
 return record-1;
}
vec3 fieldCell(ivec2 px){
 ivec2 page=address(ivec2(floor(vec2(px)/256.)));
 return page.x<0?vec3(0.):texelFetch(fieldRGB,page*256+(px&255),0).rgb;
}
vec3 readField(vec2 world){
 vec2 px=world*2.-.5;
 ivec2 base=ivec2(floor(px));
 vec2 f=fract(px);
 if(all(lessThan(base&255,ivec2(255)))){
   ivec2 page=address(ivec2(floor(px/256.)));
   vec2 local=vec2(page*256+(base&255))+.5+f;
   return page.x<0?vec3(0.):textureLod(fieldRGB,local/vec2(textureSize(fieldRGB,0)),0.).rgb;
 }
 return mix(mix(fieldCell(base),fieldCell(base+ivec2(1,0)),f.x),
            mix(fieldCell(base+ivec2(0,1)),fieldCell(base+1),f.x),f.y);
}
vec3 floorTint(vec3 base,vec2 pos,float reach,float cover){
 vec3 s=readField(pos);
 if(s.r<.001||cover<.001)return base;
 float close=1.-smoothstep(11.,36.,reach);
 float mottled=(noise(pos*.51)-.5)*.25+(noise(pos*.16)-.5)*.21;
 float ripple=noise(pos*2.9)-.5;
 float tips=0.;
 if(close>.001){
   // Small, broken hatching suggesting flattened tips. Rotate and stagger
   // the second pass so a uniform comb never appears across mown fields.
   vec2 t=mat2(.8,-.6,.6,.8)*pos;
   float a=noise(vec2(pos.x*11.,pos.y*3.8)+ripple);
   float b=noise(vec2(t.x*4.1,t.y*16.)-ripple);
   tips=close*(.43*(a-.5)+.42*(b-.5));
 }
 float lum=dot(base,vec3(.21,.72,.07));
 float dry=smoothstep(.11,.85,s.g+.11*ripple);
 vec3 target=mix(vec3(.195,.265,.127),vec3(.462,.412,.254),dry);
 target*=.57+1.30*lum+mottled+.22*ripple+tips;
 vec3 tinted=mix(base,target,.72)*(1.-.34*s.b);
 float density=s.r*(2.-s.r);
 return mix(base,tinted,density*cover*(1.-smoothstep(260.,540.,reach)));
}
`;
