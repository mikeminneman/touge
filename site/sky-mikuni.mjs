// Only the local V9 ground preview in the vicinity of Mikuni. Never enter
// the stock, reference, plant, shadow or physical-surface passes.
import {check,packet,root} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";

export const mikuniDigest="38a698f23d36d1c3f7eb7816574bef2c69f6ef638b4eed08e1f5052cd31c6109";
const compressed="4f66ef8df8ecdf799abf72ce532498981c07c308412d5f71544b7dad6fa77562.bin";
const raw="c5ae5ed00963741bb52fb366fb7a3e102b3b7b4d5beceb6d037db557a33bcf41";
const w=896,h=1280,size=w*h;
export function checkMikuni(doc,meta){
  check(meta?.id==="bceeb93f22d4a11d"&&meta.frame==="a4d5ebe7fbf8424ccc68"&&
    meta.mesh==="6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"&&
    doc?.version===1&&doc.id===meta.id&&doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    doc.cell===.1&&JSON.stringify(doc.origin)==="[500,-4651]"&&
    JSON.stringify(doc.size)==="[896,1280]"&&doc.cells===206854&&
    doc.radius===3.9&&JSON.stringify(doc.island)==="[519.576111040602,-4608.025520798576]"&&
    doc.mask?.compressed===true&&doc.mask.file===compressed&&doc.raw===raw&&
    doc.mask.size===size&&doc.mask.bytes===14702,"Unregistered Mikuni paving");
}

export function nearMikuni(view){
  const [x,y]=view.eye;
  return Math.hypot(Math.max(500-x,x-589.6,0),Math.max(-4651-y,y+4523,0))<350;
}

export function mikuniMap(gl,meta){
  let handle=null,loading=null;
  const t=gl.TEXTURE_2D;
  async function prepare(){
    const res=await fetch(root+"lab-mikuni.json",{cache:"no-store"});
    check(res.ok,"Mikuni study is unavailable");
    const bytes=await matching(await res.arrayBuffer(),mikuniDigest,"Mikuni registration");
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    checkMikuni(doc,meta);
    const data=await matching(await packet(doc.mask),raw,"Mikuni surface");
    check(gl.getParameter(gl.MAX_TEXTURE_SIZE)>=h,"Mikuni requires a 1280-pixel texture");
    const tex=gl.createTexture();
    check(tex,"No memory for Mikuni");
    const last=gl.getParameter(gl.ACTIVE_TEXTURE);
    gl.activeTexture(gl.TEXTURE8);
    const prev=gl.getParameter(gl.TEXTURE_BINDING_2D);
    try{
      gl.bindTexture(t,tex);
      gl.texImage2D(t,0,gl.R8,w,h,0,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array(data));
      gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
      gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Mikuni upload failed");
      handle=tex;
    }catch(error){
      gl.deleteTexture(tex);throw error;
    }finally{
      gl.bindTexture(t,prev);
      gl.activeTexture(last);
    }
    return doc.mask.bytes;
  }
  function load(){
    if(handle)return Promise.resolve(0);
    if(!loading)loading=prepare().finally(()=>{loading=null;});
    return loading;
  }
  // Call immediately after stations.bind() for each ground pass. Return
  // false without changing any GL state on controls or distant views.
  function bind(view,active){
    if(!active||!nearMikuni(view))return false;
    check(handle,"Load the Mikuni study first");
    gl.activeTexture(gl.TEXTURE8);
    gl.bindTexture(t,handle);
    return true;
  }
  return {load,bind};
}

// Ground slots 1 and 12 exclusively. Use plaza0 only while bound.
// Drop to the unmodified surface with fifty metres of spare binding range.
export const mikuniShader=`
vec3 mikuniSurface(sampler2D mask,vec3 base,vec3 world,mat2 pixelStep){
  if(slot!=1&&slot!=12)return base;
  vec2 p=world.xy;
  ivec2 q=ivec2(floor((p-vec2(500.,-4651.))*10.));
  if(any(lessThan(q,ivec2(0)))||any(greaterThanEqual(q,ivec2(896,1280))))return base;
  float fade=1.-smoothstep(185.,300.,length(p-eye.xy));
  float material=texelFetch(mask,q,0).r;
  if(fade<=0.||material<=0.)return base;
  float footprint=max(length(pixelStep[0]),length(pixelStep[1]));
  float clusters=noise(p*.44)-.5;
  float wear=(noise(p*2.34)-.5)*(1.-smoothstep(.14,.48,footprint));
  float grit=(noise(p*29.)-.5)*(1.-smoothstep(.013,.055,footprint));
  float value=.064*clusters+.060*wear+.082*grit;
  vec3 surface=vec3(.397,.392,.363)+value;
  surface+=vec3(.068,.043,.012)*((1.-material)*(.8+.4*clusters));
  return mix(base,surface,material*fade);
}
// Alternate aggregate for the shoulder view. Keep the same survey packet
// and mix. The two distances are ground metres per pixel, including skew.
vec3 mikuniChipSurface(sampler2D mask,vec3 base,vec3 world,mat2 pixelStep){
  if(slot!=1&&slot!=12)return base;
  vec2 p=world.xy;
  ivec2 q=ivec2(floor((p-vec2(500.,-4651.))*10.));
  if(any(lessThan(q,ivec2(0)))||any(greaterThanEqual(q,ivec2(896,1280))))return base;
  float range=length(p-eye.xy);
  float material=texelFetch(mask,q,0).r;
  if(range>=300.||material<=0.)return base;
  float a=length(pixelStep[0]),b=length(pixelStep[1]);
  float shortAxis=min(a,b),longAxis=max(a,b);
  float detail=(1.-smoothstep(.008,.036,shortAxis))*(1.-smoothstep(.072,.31,longAxis));
  float medium=(1.-smoothstep(.036,.106,shortAxis))*(1.-smoothstep(.21,.86,longAxis));
  float wash=noise(p*.44)-.5;
  float binder=(noise(p*2.34)-.5)*(1.-smoothstep(.14,.48,longAxis));
  // Limit short-axis residual detail before it aliases at grazing angles.
  float fine=(noise(p*68.)-.47)*detail;
  float mineral=(noise(p*19.)-.50)*medium;
  float speck=(noise(p*7.4)-.50)*(1.-smoothstep(.12,.48,longAxis));
  float grit=.052*fine+.056*mineral+.039*speck;
  // The two disjoint bays have different mean brightness. The southern
  // surround darkens gently towards the reserved centre in the survey.
  float south=1.-smoothstep(-4579.,-4572.,p.y);
  float ring=length(p-vec2(519.576111,-4608.025521));
  float margin=(1.-smoothstep(4.4,7.6,ring))*(.92+.24*wash);
  float tone=.016*south-.011-.034*margin+.039*wash+.035*binder;
  vec3 surface=vec3(.397,.392,.363)+tone+grit;
  surface+=vec3(.068,.043,.012)*((1.-material)*(.8+.4*wash));
  return mix(base,surface,material*(1.-smoothstep(185.,300.,range)));
}
`;
