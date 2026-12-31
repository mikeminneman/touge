// Candidate only, after both existing stand treatments, before weather.
// During slot 38 alone the caller lends this mask the idle soil sampler.
// Old colour/relief pairs stay in their original textures, without repacking.
import {matching} from "./art-stream.mjs";
import {check,packet,root} from "./growth-model.mjs";

export const autumnVistaDigest="4d8af9b907b7b024260ec05e617eba0810fe95db31d4184bf49b662ae2f025fd";
const contentDigest="deab4116bc6fab4468a97455dcb0bf45f475034f3151a704ad5a1b64feb08784";
const width=620,height=1800;

export const autumnVistaShader=`
uniform bool autumnVistaStudy;
vec3 skyAutumnVista(vec3 rgb,vec3 p,float d,int surface){
  if(!autumnVistaStudy||surface!=38||d<=255.||d>=2600.||p.z>=390.)return rgb;
  vec2 tc=(p.xy-vec2(-320.,-6720.))/vec2(2480.,7200.);
  if(any(lessThanEqual(tc,vec2(0.)))||any(greaterThanEqual(tc,vec2(1.))))return rgb;
  float w=textureLod(soil,tc,0.).r;
  if(w<=.002)return rgb;
  const vec3 level=vec3(.21,.72,.07);
  float y=dot(rgb,level);
  vec2 q=p.xy+p.z*vec2(.12,-.13);
  float clump=noise(q/46.)-.5;
  float spray=noise(q/13.8)-.5;
  float high=smoothstep(-76.,118.,p.z);
  float age=smoothstep(.05,.87,.43+.83*clump+.36*spray+.24*high);
  float reach=smoothstep(255.,420.,d)*(1.-smoothstep(1450.,2600.,d))*(1.-smoothstep(235.,390.,p.z));
  float shade=smoothstep(.07,.14,y)*(1.-smoothstep(.34,.53,y))*(1.-smoothstep(.035,.125,rgb.b-rgb.g));
  vec3 pigment=mix(vec3(1.04,1.04,.70),vec3(1.62,.87,.50),age);
  // Match incoming luma so cloud shadows, slope and stand texture survive.
  vec3 target=pigment*(y/dot(pigment,level));
  return mix(rgb,target,.68*w*reach*shade);
}
`;

export function checkAutumnVista(meta,doc){
  check(meta?.id==="bceeb93f22d4a11d"&&doc?.schema===1&&doc.control===meta.id&&
    doc.frame===meta.frame&&doc.mesh===meta.mesh&&doc.vista===meta.textures?.[38]?.file&&
    doc.vista==="14901a645febf3e1ad00a5011bf7880f53cf939a51c19dacddce0a5d294ccef6.dds"&&
    doc.origin?.length===2&&doc.origin[0]===-320&&doc.origin[1]===-6720&&doc.cell===4&&
    doc.size?.length===2&&doc.size[0]===width&&doc.size[1]===height&&doc.nonzero===30578&&
    doc.raw===contentDigest&&doc.packet?.size===width*height&&doc.packet.compressed===true&&
    doc.packet.bytes===16402&&doc.packet.file==="b84797be9ed2855c0b570dda9bac7db87d6479879a46f1d404491a4fc898ec55.bin",
    "Unregistered autumn hills");
}

function upload(gl,bytes){
  const t=gl.TEXTURE_2D,prior=gl.getParameter(gl.TEXTURE_BINDING_2D);
  const alignment=gl.getParameter(gl.UNPACK_ALIGNMENT);
  const texture=gl.createTexture();
  check(texture,"Autumn hill texture unavailable");
  try{
    gl.bindTexture(t,texture);
    if(alignment===8)gl.pixelStorei(gl.UNPACK_ALIGNMENT,4);
    gl.texStorage2D(t,1,gl.R8,width,height);
    gl.texSubImage2D(t,0,0,0,width,height,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array(bytes));
    for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(t,k,gl.CLAMP_TO_EDGE);
    for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(t,k,gl.LINEAR);
    check(gl.getError()===gl.NO_ERROR,"Autumn hill mask transfer failed");
    return texture;
  }catch(error){
    gl.deleteTexture(texture);
    throw error;
  }finally{
    if(alignment===8)gl.pixelStorei(gl.UNPACK_ALIGNMENT,alignment);
    gl.bindTexture(t,prior);
  }
}

export function autumnVistaMap(meta,gl){
  let texture=null,pending=null;
  async function read(){
    const response=await fetch(root+"lab-autumn-vista.json",{cache:"no-store"});
    check(response.ok,"Missing autumn hill study");
    const data=await response.arrayBuffer();
    await matching(data,autumnVistaDigest,"autumn hill registration");
    const doc=JSON.parse(new TextDecoder().decode(data));
    checkAutumnVista(meta,doc);
    const bytes=await packet(doc.packet);
    await matching(bytes,contentDigest,"autumn hill coverage");
    texture=upload(gl,bytes);
    return doc.packet.bytes;
  }
  return {
    get texture(){return texture},
    get resident(){return texture?width*height:0},
    async load(){
      if(texture)return 0;
      if(pending){await pending;return 0;}
      pending=read();
      try{return await pending;}finally{pending=null;}
    }
  };
}
