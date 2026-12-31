// Preserve the registered Minami plaza in rows 0..599. The extra pages
// contain only independent, unpainted material weights on the same grid.
import {check,packet,root} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";

export const thresholdDigest="c0cb6ac6236e2d80e8b3cf0b7f77c1258048a487f4b33787061a59810a8a8676";
const base="ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521";
const south="043087a78c1cad0dde7c70c9fe0b5dd159b74e43e627ced8dee7c9e026c0beb8.bin";
const raw="43cb1a531739b736514f06270877fe8d7eab42444dda37643a9bd529b35bd3a9";
const southRaw="163ced7a679db559204cf8a0e3588ba286e38fc4b6a5097ce77bccabb2a0dc90";
const payload="f5b6502a1fcabb1785a0b1a1426fb4be1fdaae2a2c72585618148e2ab0fa5252.bin";
const width=380,height=1180;
const pages=[[64,-423,300,340,0,600],[2970,-8084,220,240,0,940],[3015,-8126,160,240,220,940]];

export function checkThreshold(doc,meta){
  check(meta?.id==="bceeb93f22d4a11d"&&meta.frame==="a4d5ebe7fbf8424ccc68"&&
    meta.mesh==="6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"&&
    doc?.schema===1&&doc.id===meta.id&&doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    doc.base===base&&doc.south===south&&doc.cell===.1&&JSON.stringify(doc.layout)===JSON.stringify(pages)&&
    doc.packet?.file===payload&&doc.packet.compressed===true&&doc.packet.bytes===6498&&
    doc.packet.size===width*height,"Unregistered threshold surface");
}

export async function thresholdBytes(data){
  check(data.byteLength===width*height,"Wrong threshold height");
  await matching(data.slice(0,width*600),southRaw,"original south plaza");
  return matching(data,raw,"threshold pages");
}

export function thresholdMap(gl,meta){
  const t=gl.TEXTURE_2D;
  let texture=null,pending=null;
  async function prepare(){
    const get=async(name,hash)=>{
      const reply=await fetch(root+name+".json",{cache:"no-store"});
      check(reply.ok,"Missing "+name+" registration");
      return matching(await reply.arrayBuffer(),hash,name);
    };
    const [bytes]=await Promise.all([get("lab-threshold",thresholdDigest),get("hardstanding",base)]);
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    checkThreshold(doc,meta);
    const data=await thresholdBytes(await packet(doc.packet));
    check(gl.getParameter(gl.MAX_TEXTURE_SIZE)>=height,"Thresholds require a 1180-pixel texture");
    const handle=gl.createTexture();
    check(handle,"Cannot allocate threshold surface");
    const active=gl.getParameter(gl.ACTIVE_TEXTURE);
    gl.activeTexture(gl.TEXTURE9);
    const previous=gl.getParameter(gl.TEXTURE_BINDING_2D);
    const alignment=gl.getParameter(gl.UNPACK_ALIGNMENT);
    try{
      gl.bindTexture(t,handle);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
      gl.texImage2D(t,0,gl.R8,width,height,0,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array(data));
      gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Threshold texture failed");
      texture=handle;
    }catch(error){gl.deleteTexture(handle);throw error;}
    finally{
      gl.pixelStorei(gl.UNPACK_ALIGNMENT,alignment);
      gl.bindTexture(t,previous);
      gl.activeTexture(active);
    }
    return doc.packet.bytes;
  }
  function load(){
    if(texture)return Promise.resolve(0);
    if(!pending)pending=prepare().finally(()=>{pending=null;});
    return pending;
  }
  // Call after stations.bind() on the candidate only. Leave plaza0 and
  // the original world extents for both stations unchanged.
  function bind(){
    check(texture,"Load the thresholds first");
    gl.activeTexture(gl.TEXTURE9);
    gl.bindTexture(t,texture);
  }
  return {load,bind,get resident(){return texture?width*height:0;}};
}

// Unit 9 is an R8 lookup with unfiltered 10 cm cells. Material grain is
// procedural, in local EN metres. Do not turn the weights into wet asphalt.
function pageTest([x,y,w,h,i,j]){
  return `
  q=ivec2(floor((p-vec2(${x}.,${y}.))*10.));
  if(all(greaterThanEqual(q,ivec2(0)))&&all(lessThan(q,ivec2(${w},${h}))))
    return texelFetch(plaza1,q+ivec2(${i},${j}),0).r;`;
}
export const thresholdShader=`
float thresholdWeight(vec2 p){
  ivec2 q;${pages.map(pageTest).join("")}
  return 0.;
}
vec3 thresholdTone(vec3 rgb,vec2 p,mat2 pixelStep,float d){
  if(!paving||(slot!=1&&slot!=12)||d>=86.)return rgb;
  float amount=thresholdWeight(p);
  if(amount<=0.)return rgb;
  float stepM=max(length(pixelStep[0]),length(pixelStep[1]));
  float large=(noise(p*.89)-.5)*(1.-smoothstep(.28,.72,stepM));
  float medium=(noise(p*4.7)-.5)*(1.-smoothstep(.05,.15,stepM));
  float small=(noise(p*23.)-.5)*(1.-smoothstep(.009,.03,stepM));
  vec3 dust=p.x<1000.?vec3(.394,.362,.303):vec3(.391,.388,.354);
  float grain=.083*large+.093*medium+.110*small;
  float worn=amount*(1.-smoothstep(39.,86.,d));
  return mix(rgb,dust+vec3(grain),.78*worn);
}
`;
