// V9 only. Packing the two original verge swatches in their exact old texels
// leaves space for an independent ground material on the same texture unit.
import {check,packet,root} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";
import {checkVerge} from "./sky-verge.mjs";

export const litterDigest="9960a571ac44d161227b2b8faea39db72e383e0a28883a72a3360bb760bdc26c";
const field="816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87";
const terrain="9c6cea71d8878131ec45b91a136fe5709e035245ea24d9d0a57b7a2607d32786.bin";
const support="85180e2c4fad90f34480ea1667a5921f44a42e1fdb74e0a1894b8d31f61c7018";
const side=2048,rows=1264;
export const litterBytes=(2048**2+1024**2+512**2+256**2+128**2);

export function checkLitter(meta,doc,base,map){
  checkVerge(base,meta);
  check(meta.id==="bceeb93f22d4a11d"&&doc.id===meta.id&&doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    map.ticket===meta.ticket&&map.frame===meta.frame&&map.mesh===meta.mesh&&map.cell===128&&
    map.n===256&&map.cells.length===191&&doc.schema===1&&doc.surface===field&&
    doc.verge+".bin"===base.mask.file&&doc.screen===support&&doc.eligible===2025898&&
    doc.mask.file===terrain&&doc.mask.compressed===true&&doc.mask.bytes===857686&&doc.mask.size===side**2&&
    JSON.stringify(doc.layout)==="[2048,1264,256,191,14]","Unknown V9 litter registration");
}

// All three levels of the original 10 cm verge codes keep the same bytes.
// The existing texelFetch(...,0) always uses the unfiltered first level.
export function combineLitter(raw,verge){
  check(raw.byteLength===side**2&&verge.byteLength===540*rows,"Incomplete litter pages");
  const data=new Uint8Array(raw),source=new Uint8Array(verge);
  check(!source.includes(128),"Unexpected verge code");
  for(let i=0;i<rows;i++){
    const dst=data.subarray(side*i,side*i+540);
    check(!dst.some(x=>x),"Litter overlaps the original verge");
    dst.set(source.subarray(540*i,540*(i+1)));
  }
  check(!data.subarray(side*(rows+191*4)).some(x=>x),"Unknown litter page");
  return data;
}

async function local(name,digest){
  const reply=await fetch(root+name+".json",{cache:"no-store"});
  check(reply.ok,"Missing local "+name+" study");
  const bytes=await reply.arrayBuffer();
  if(digest)await matching(bytes,digest,name);
  return JSON.parse(new TextDecoder().decode(bytes));
}

export function litterMap(gl,meta){
  const t=gl.TEXTURE_2D;
  let handle,waiting;
  function bind(){
    check(handle,"Load litter before drawing");
    gl.activeTexture(gl.TEXTURE7);
    gl.bindTexture(t,handle);
  }
  async function prepare(){
    const [doc,base,map]=await Promise.all([
      local("lab-litter",litterDigest),local("lab-verge"),local("surface",field)
    ]);
    checkLitter(meta,doc,base,map);
    check(gl.getParameter(gl.MAX_TEXTURE_SIZE)>=side,"Litter needs a 2048 texture");
    const packed=combineLitter(...await Promise.all([packet(doc.mask),packet(base.mask)]));
    const tex=gl.createTexture();
    check(tex,"No memory for litter");
    const last=gl.getParameter(gl.ACTIVE_TEXTURE);
    gl.activeTexture(gl.TEXTURE7);
    const old=gl.getParameter(gl.TEXTURE_BINDING_2D);
    try{
      gl.bindTexture(t,tex);
      gl.texStorage2D(t,5,gl.R8,side,side);
      gl.texSubImage2D(t,0,0,0,side,side,gl.RED,gl.UNSIGNED_BYTE,packed);
      gl.texParameteri(t,gl.TEXTURE_MAX_LEVEL,4);
      gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      gl.generateMipmap(t);
      check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Litter upload failed");
    }catch(e){gl.deleteTexture(tex);throw e;}
    finally{gl.bindTexture(t,old);gl.activeTexture(last);}
    handle=tex;
    return doc.mask.bytes+base.mask.bytes;
  }
  return {bind,load(){
    if(handle)return Promise.resolve(0);
    waiting??=prepare().catch(e=>{waiting=null;throw e;});
    return waiting;
  }};
}

// Insert after fieldShader, vergeShader and bankShader. Every contributing
// texel centre cleared the full bilinear footprint plus the road hold.
// The fieldPage lookup is performed anew across each 128 m page edge.
export const litterShader=`
uniform bool litterStudy;
float litterBit(ivec2 px,ivec2 page){
  if(page.x<0||page.y<0)return 0.;
  int tile=page.x+14*page.y;
  if(tile>=191)return 0.;
  int within=32*(px.y&255)+((px.x&255)>>3);
  ivec2 location=ivec2(within&2047,1264+4*tile+(within>>11));
  int code=int(texelFetch(vergeMap,location,0).r*255.+.5);
  return float((code>>(px.x&7))&1);
}
float litterSupport(vec2 p){
  vec2 pos=2.*p-.5;
  ivec2 a=ivec2(floor(pos));
  ivec2 origin=ivec2(floor(pos/256.));
  ivec2 page=address(origin);
  bool ex=(a.x&255)==255,ey=(a.y&255)==255;
  ivec2 rightPage=ex?address(origin+ivec2(1,0)):page;
  ivec2 topPage=ey?address(origin+ivec2(0,1)):page;
  ivec2 cornerPage=ex&&ey?address(origin+1):ex?rightPage:topPage;
  vec2 f=fract(pos);
  return mix(mix(litterBit(a,page),litterBit(a+ivec2(1,0),rightPage),f.x),
             mix(litterBit(a+ivec2(0,1),topPage),litterBit(a+1,cornerPage),f.x),f.y);
}

// Each 512-square band has 48 pixels of toroidal gutter on each side. Mips
// stop at level 4. The derivative ignores fract() so repetitions stay local.
vec2 litterPlane(vec2 p,mat2 dp,float hay){
  const mat2 turn=mat2(.8,-.6,.6,.8);
  vec2 a=(vec2(832.,64.)+512.*fract(p/3.6))/2048.;
  vec2 b=(vec2(832.,704.)+512.*fract((turn*p)/3.13))/2048.;
  mat2 i=dp*(.25/3.6);
  mat2 j=turn*dp*(.25/3.13);
  const vec2 offset=vec2(.3125,0.);
  vec2 leaf=vec2(textureGrad(vergeMap,a,i[0],i[1]).r,
                 textureGrad(vergeMap,a+offset,i[0],i[1]).r);
  vec2 dry=vec2(textureGrad(vergeMap,b,j[0],j[1]).r,
                textureGrad(vergeMap,b+offset,j[0],j[1]).r);
  return mix(leaf,dry,hay);
}

vec3 skyLitter(vec3 rgb,vec3 pos,vec3 norm,vec3 sun,float reach,mat2 pixelStep){
  if(reach>=40.||shares.a>=.60||abs(norm.z)<.25)return rgb;
  float gate=bankClear(pos.xy);
  if(gate<=.001)return rgb;
  float allowed=litterSupport(pos.xy);
  if(allowed<=.001)return rgb;
  vec3 field=readField(pos.xy);
  vec3 nrm=norm.z>=0.?norm:-norm;
  gate*=smoothstep(.0,.95,allowed)*smoothstep(.06,.47,field.r)
        *(1.-smoothstep(.24,.60,shares.a))*smoothstep(.25,.48,nrm.z)
        *(1.-smoothstep(18.,40.,reach));
  if(gate<.002)return rgb;
  vec2 dz=-(nrm.xy*pixelStep)/nrm.z;
  float footprint=max(length(vec3(pixelStep[0],dz.x)),length(vec3(pixelStep[1],dz.y)));
  float grain=1.-smoothstep(.037,.139,footprint);
  float coarse=1.-smoothstep(.11,.34,footprint);
  if(coarse<.001)return rgb;

  // Fixed axes preserve continuity across differently oriented triangles.
  // Slowly varying phase bends break the repeat at the scale of a root mass.
  const mat2 axes=mat2(.96,-.28,.28,.96);
  vec3 q=vec3(axes*pos.xy,pos.z);
  vec3 s=vec3(axes*nrm.xy,nrm.z);
  mat2 plane=axes*pixelStep;
  vec3 wave=.125*sin(.91*q.yzx+.54*q.zxy);
  q+=wave;
  float shade=smoothstep(.14,.73,field.b);
  float drift=noise(.54*q.xy+.36*q.z);
  float scatter=noise(1.67*q.xy+q.z*vec2(-1.24,.92));
  float hay=smoothstep(.16,.81,field.g+.26*(drift-.5)-.19*shade);
  float litterPatch=smoothstep(.20,.79,.63*drift+.37*scatter);
  float coarseTone=(.19*(drift-.5)+.25*(scatter-.5));
  vec3 loam=mix(vec3(.215,.17,.119),vec3(.325,.264,.156),hay);
  loam*=.58+1.32*dot(rgb,vec3(.21,.72,.07))-.16*shade;
  vec3 soil=mix(rgb,loam,.12+.16*litterPatch)*(1.+coarseTone);
  if(grain<.001)return mix(rgb,soil,coarse*gate);

  // Normal-weighted triplanar projection, only for contributions above 0.
  vec3 w=max(abs(s)-.22,vec3(0.));
  w=w*w*w;
  w/=max(.001,w.x+w.y+w.z);
  vec2 stamp=vec2(0.);
  if(w.z>0.)stamp+=w.z*litterPlane(q.xy,plane,hay);
  if(w.x>0.)stamp+=w.x*litterPlane(q.yz,mat2(plane[0].y,dz.x,plane[1].y,dz.y),hay);
  if(w.y>0.)stamp+=w.y*litterPlane(q.xz,mat2(plane[0].x,dz.x,plane[1].x,dz.y),hay);
  float exposure=.78+.22*max(0.,dot(nrm,sun));
  float fragments=smoothstep(.04,.67,stamp.g);
  vec3 plant=mix(vec3(.364,.255,.132),vec3(.557,.471,.262),hay);
  plant*=exposure*(.67+dot(rgb,vec3(.21,.72,.07))-.14*shade);
  float amount=grain*(.61+.39*litterPatch);
  vec3 colour=mix(soil,plant,amount*fragments*.69);
  colour*=1.+amount*(stamp.r-.5)*1.46;
  return mix(rgb,max(colour,vec3(0.)),coarse*gate);
}
`;

// Optional finer treatment. Supply the screen derivatives of local Z from
// outside the terrain branch. Reuse the same texture, registration and mask.
export const litterShaderFine=`
vec3 skyLitterFine(vec3 rgb,vec3 pos,vec3 norm,vec3 sun,float reach,mat2 pixelStep,vec2 dz){
  if(reach>=40.||shares.a>=.60||abs(norm.z)<.25)return rgb;
  float gate=bankClear(pos.xy);
  if(gate<=.001)return rgb;
  float allowed=litterSupport(pos.xy);
  if(allowed<=.001)return rgb;
  vec3 field=readField(pos.xy);
  vec3 nrm=norm.z>=0.?norm:-norm;
  gate*=smoothstep(.0,.95,allowed)*smoothstep(.06,.47,field.r)
        *(1.-smoothstep(.24,.60,shares.a))*smoothstep(.25,.48,nrm.z)
        *(1.-smoothstep(18.,40.,reach));
  if(gate<.002)return rgb;
  vec3 dx=vec3(pixelStep[0],dz.x),dy=vec3(pixelStep[1],dz.y);
  float footprint=max(length(dx),length(dy));
  float coarse=1.-smoothstep(.11,.34,footprint);
  if(coarse<.001)return rgb;

  // The bank normals can be smooth across a steep actual face. Bias the
  // detail projection toward the true face while keeping the lighting intact.
  vec3 face=cross(dx,dy);
  float stretch=length(face);
  face=stretch>.00000001?face/stretch:nrm;
  if(face.z<0.)face=-face;
  float steep=1.-smoothstep(.48,.93,.59*nrm.z+.41*face.z);
  const mat2 axes=mat2(.96,-.28,.28,.96);
  vec3 q=vec3(axes*pos.xy,pos.z);
  vec3 s=abs(vec3(axes*nrm.xy,nrm.z));
  vec3 fs=abs(vec3(axes*face.xy,face.z));
  // Plane gradients follow the same mild phase bend as the print.
  dx.xy=axes*dx.xy;dy.xy=axes*dy.xy;
  vec3 phase=.91*q.yzx+.54*q.zxy;
  vec3 rate=.145*cos(phase);
  q+=.145*sin(phase);
  dx+=rate*(.91*dx.yzx+.54*dx.zxy);
  dy+=rate*(.91*dy.yzx+.54*dy.zxy);
  float drift=noise(.51*q.xy+q.z*vec2(-.43,.27));
  float scatter=noise(1.97*q.xy+q.z*vec2(-1.48,1.21));
  float shade=smoothstep(.14,.73,field.b);
  float hay=smoothstep(.16,.81,field.g+.26*(drift-.5)-.19*shade);
  float density=smoothstep(.16,.78,.61*drift+.39*scatter);
  // Retain the broad soil variation under low-pass filtering. Exposed
  // banks carry less amber leaf colour than horizontal sheltered ground.
  float tone=.21*(drift-.5)+.26*(scatter-.5);
  vec3 loam=mix(vec3(.213,.182,.127),vec3(.31,.259,.158),hay);
  loam*=.58+1.32*dot(rgb,vec3(.21,.72,.07))-.16*shade;
  vec3 soil=mix(rgb,loam,.11+.15*density)*(1.+tone);
  float grain=1.-smoothstep(.027,.093,footprint);
  if(grain<.001)return mix(rgb,soil,coarse*gate);

  // The first print spans 2.37 m here. Tangential wash on steeper banks
  // favours finer straw fragments and short twigs over bright broad leaves.
  vec3 w=max(mix(s,fs,.58)-.24,vec3(0.));
  w=w*w*w;
  w/=max(.001,w.x+w.y+w.z);
  q*=1.52;dx*=1.52;dy*=1.52;
  float straw=mix(hay,.68,.64*steep);
  vec2 stamp=vec2(0.);
  if(w.z>0.)stamp+=w.z*litterPlane(q.xy,mat2(dx.xy,dy.xy),straw);
  if(w.x>0.)stamp+=w.x*litterPlane(q.yz,mat2(dx.yz,dy.yz),straw);
  if(w.y>0.)stamp+=w.y*litterPlane(q.xz,mat2(dx.xz,dy.xz),straw);
  float exposure=.78+.22*max(0.,dot(nrm,sun));
  float fragments=smoothstep(.10,.64,stamp.g);
  vec3 plant=mix(vec3(.354,.266,.151),vec3(.528,.457,.265),hay);
  plant*=exposure*(.67+dot(rgb,vec3(.21,.72,.07))-.14*shade);
  float amount=grain*(.57+.43*density);
  vec3 colour=mix(soil,plant,amount*fragments*(.62-.34*steep));
  colour*=1.+amount*(stamp.r-.5)*(1.54-.25*steep);
  return mix(rgb,max(colour,vec3(0.)),coarse*gate);
}
`;
