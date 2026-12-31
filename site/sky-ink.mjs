// Coverage of existing, uninterrupted white stripes. No generated vertices.
// The road shaders for 2, 6 and 11 do not otherwise read the atlas on unit 0.
import {matching} from "./art-stream.mjs";
import {check,packet,root} from "./growth-model.mjs";

export const inkDigest="744facd16b25982b9cbb7a000c2db6dd046ba0d109d5f22c8f0e33b5f890740d";
const content="92be43392171fbcb1160d62dc463cca7b2c87f05500459ab8f7e2a32f837984b";

export function inkMap(gl,meta){
  let handle=null,pending;
  async function prepare(){
    const res=await fetch(root+"lab-ink.json",{cache:"no-store"});
    check(res.ok,"Missing paint study");
    const body=await res.arrayBuffer();
    await matching(body,inkDigest,"paint geometry");
    const desc=JSON.parse(new TextDecoder().decode(body));
    check(desc.id===meta.id&&desc.mesh===meta.mesh&&desc.frame===meta.frame&&
      desc.version===1&&desc.size[0]===2048&&desc.size[1]*32768===desc.packet.size,"Different paint source");
    const bytes=await packet(desc.packet);
    await matching(bytes,content,"paint samples");
    const t=gl.TEXTURE_2D,old=gl.getParameter(gl.TEXTURE_BINDING_2D);
    const texture=gl.createTexture();
    check(texture,"No space for the paint map");
    try{
      gl.bindTexture(t,texture);
      gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      gl.texImage2D(t,0,gl.RGBA32F,...desc.size,0,gl.RGBA,gl.FLOAT,new Float32Array(bytes));
      check(gl.getError()===gl.NO_ERROR,"Paint field upload failed");
      handle=texture;
    }catch(err){gl.deleteTexture(texture);throw err;}
    finally{gl.bindTexture(t,old);}
    return desc.packet.bytes;
  }
  return {get texture(){return handle;},get resident(){return handle?5832704:0;},
    load(){
      if(handle)return Promise.resolve(0);
      if(pending)return pending.then(()=>0);
      pending=prepare().finally(()=>{pending=null;});
      return pending;
    },
    dispose(){if(handle)gl.deleteTexture(handle);handle=null;}
  };
}

// Exact area under an affine signed-distance function over a unit pixel.
// Integrating the longer axis first leaves a linear middle and quadratic tails.
export function stripeArea(distance,half,dx,dy){
  const a=Math.max(.000001,Math.abs(dx),Math.abs(dy)),b=Math.max(.000001,Math.min(Math.abs(dx),Math.abs(dy)));
  const cdf=x=>{
    const t=Math.max(0,.5*(a+b)-Math.abs(x));
    const tail=(t<b?.5*t*t/b:t-.5*b)/a;
    return x<0?tail:1-tail;
  };
  return cdf(half-distance)-cdf(-half-distance);
}

export const inkShader=`
uniform bool inkStudy;
vec4 inkAt(int i){
  return texelFetch(tile,ivec2(i&2047,i>>11),0);
}
vec4 inkKnot(ivec2 p){
  ivec2 block=p>>ivec2(3);
  int header=block.y*576+block.x;
  int address=int(inkAt(header>>2)[header&3]);
  return address==0?vec4(0.):inkAt(address+(p.x&7)+(p.y&7)*8);
}
float inkCDF(float x,float a,float b){
  float t=max(0.,.5*(a+b)-abs(x));
  float tail=(t<b?.5*t*t/b:t-.5*b)/a;
  return x<0.?tail:1.-tail;
}
vec3 inkSurface(vec3 rgb,vec3 p,vec3 n,float range,mat2 stepM){
  if(range<=12.||range>=145.||n.z<.70)return rgb;
  vec2 cell=p.xy+vec2(512.,8704.);
  if(any(lessThan(cell,vec2(0.)))||any(greaterThanEqual(cell,vec2(4607.,8959.))))return rgb;
  ivec2 base=ivec2(floor(cell));
  vec2 f=fract(cell);
  float mass=0.;
  vec4 field=vec4(0.);
  vec4 anchor=vec4(0.);
  for(int j=0;j<4;j++){
    ivec2 corner=ivec2(j&1,j>>1);
    vec4 edge=inkKnot(base+corner);
    if(edge.w==0.)continue;
    vec2 t=f-vec2(corner);
    float weight=(1.-abs(t.x))*(1.-abs(t.y));
    if(weight<=.0001)continue;
    edge.z+=dot(edge.xy,t);
    if(anchor.w==0.)anchor=edge;
    if(dot(edge.xy,anchor.xy)<0.)edge.xyz*=-1.;
    if(edge.w*anchor.w<0.||abs(edge.z-anchor.z)>.035||dot(edge.xy,anchor.xy)<.982)return rgb;
    mass+=weight;
    field+=edge*weight;
  }
  if(mass<=.15)return rgb;
  field/=mass;
  vec2 width=abs(field.xy*stepM);
  float a=max(.000001,max(width.x,width.y));
  float b=max(.000001,min(width.x,width.y));
  float halfWidth=abs(field.w);
  if(abs(field.z)>.5*(a+b)+halfWidth+.02)return rgb;
  float t=smoothstep(.15,.75,mass)*smoothstep(12.,24.,range)*(1.-smoothstep(100.,145.,range));
  t*=1.-smoothstep(.98,1.66,a);
  t*=1.-smoothstep(.52,.92,abs(field.z));
  t*=1.-smoothstep(7.,12.,max(length(stepM[0]),length(stepM[1])));
  if(t<=0.)return rgb;
  float coverage=clamp(inkCDF(halfWidth-field.z,a,b)-inkCDF(-halfWidth-field.z,a,b),0.,1.);
  float nativePaint=slot==6?1.:0.;
  if(coverage==nativePaint)return rgb;
  bool apron=field.w<0.&&field.z>0.;
  // Carry the original shader's paint on the stripe and its asphalt on
  // the neighbour. Recover only the opposite material for boundary pixels.
  vec3 grey=vec3(.309,.322,.323)*(apron?.93:1.);
  vec3 white=vec3(.946,.934,.849);
  if(slot==6){
    white=rgb;
    if(asphaltStudy)grey=asphaltDetail(grey,p,n,2,range,stepM)*(apron?.93:1.);
  }else{
    grey=rgb;
    if(asphaltStudy)white=asphaltDetail(white,p,n,6,range,stepM);
  }
  inkAmount=mix(nativePaint,coverage,t);
  inkGrey=grey;
  inkWhite=white;
  return mix(grey,white,inkAmount);
}
`;
