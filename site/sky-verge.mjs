// V9 only. Local EN metres, southwest origin, row zero south. One mask is
// rebound on a foliage unit between draws. Never filter across an exclusion.
import {root,packet,check} from "./growth-model.mjs";

const maskID="ef88612b2cea45b8ca950b1b851880969d5fb27e87e123d19e24e05543a3ba51.bin";
const survey="c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7";
export function checkVerge(doc,meta){
  check(meta.id==="bceeb93f22d4a11d"&&doc?.survey===survey&&doc.mask?.file===maskID&&
    doc.mask.size===540*1264&&doc.mask.bytes===79403&&doc.mask.compressed===true,
    "Verge survey and display packets differ. Rebuild this study.");
}

export function vergeMap(gl,meta){
  const t=gl.TEXTURE_2D;
  let handle;
  function bind(){
    gl.activeTexture(gl.TEXTURE7);
    gl.bindTexture(t,handle);
  }
  async function load(){
    if(handle)return 0;
    const response=await fetch(root+"lab-verge.json",{cache:"no-store"});
    check(response.ok,"Missing verge survey.");
    const doc=await response.json();
    checkVerge(doc,meta);
    const bytes=new Uint8Array(await packet(doc.mask));
    check(!bytes.includes(128),"Empty verge tip code");
    handle=gl.createTexture();
    bind();
    gl.texImage2D(t,0,gl.R8,540,1264,0,gl.RED,gl.UNSIGNED_BYTE,bytes);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    return doc.mask.bytes;
  }
  return {bind,load};
}

export const vergeShader=`
uniform bool vergeStudy;
uniform sampler2D vergeMap;
vec3 vergeDetail(vec3 base,vec2 p,mat2 stepXY,float d){
  bool start=p.x<0.;
  vec2 origin=start?vec2(-193.,-238.):vec2(80.,-458.);
  vec2 grid=floor((p-origin)*10.);
  vec2 size=start?vec2(520.,672.):vec2(540.,592.);
  if(any(lessThan(grid,vec2(0.)))||any(greaterThanEqual(grid,size)))return base;
  int mask=int(255.*texelFetch(vergeMap,ivec2(grid)+ivec2(0,start?0:672),0).r+.5);
  if(mask==0)return base;
  float power=float(mask&127)/127.*(1.-smoothstep(21.,36.,d));
  float pixelWidth=max(length(stepXY[0]),length(stepXY[1]));
  float medium=1.-smoothstep(.058,.18,pixelWidth);
  float fine=1.-smoothstep(.012,.044,pixelWidth);
  float broken=noise(p*.87)-.5;
  float grains=noise(p*5.3)-.5;
  if(mask<128){
    float grit=noise(p*27.)-.5;
    return base*(1.+power*(.24*broken+.31*medium*grains+.47*fine*grit));
  }
  vec2 axis=start?vec2(-.52488628,-.85117236):vec2(.62440847,-.78109799);
  vec2 st=p*mat2(axis,vec2(-axis.y,axis.x));
  float m=noise(st*vec2(2.4,6.8));
  float straws=noise(st*vec2(8.,39.)+vec2(grains,2.*broken));
  float tips=smoothstep(.59,.83,straws)*fine*(.28+.72*m);
  return base*(1.+power*(.22*broken+.37*medium*(m-.5)+.35*fine*(straws-.53)))
      +vec3(.116,.087,.044)*(tips*power);
}
`;
