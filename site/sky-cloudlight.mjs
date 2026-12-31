// Candidate-only world registration of the existing Touge cloud hemisphere.
// All distances in the local ENU projection used by growth-model.mjs.
import {cycleFrame} from "./sky-cycle.mjs";
import {windFrame} from "./sky-wind.mjs";

const width=2048,height=512,span=12,step=128;
const east=-768,north=-9472,level=4096;
const slots=new WeakMap(),lastGrid=new WeakMap();
const clamp=x=>Math.max(0,Math.min(1,x));
const mix=(a,b,t)=>a+(b-a)*t;
function smooth(a,b,x){
  const t=clamp((x-a)/(b-a));
  return t*t*(3-2*t);
}

// Keep A only. The directional RGB channels remain on the existing sky sampler.
// Repeat S, clamp T, texel centres and alpha ramp follow skyCloud().
export function cloudField(rgba){
  if(!(rgba instanceof Uint8Array)||rgba.length!==4*width*height)throw Error("Expected a 2048 by 512 RGBA8 cloud map");
  const alpha=new Uint8Array(width*height);
  for(let i=0;i<alpha.length;i++)alpha[i]=rgba[4*i+3];
  function sample(x,y,z=level){
    if(z<=0)return 0;
    const r=Math.sqrt(x*x+y*y),elevation=z/Math.sqrt(r*r+z*z);
    if(elevation<=.083)return 0;
    const u=(1-elevation*elevation>1e-10?Math.atan2(x,y)*width/(2*Math.PI):0)-.5;
    const v=Math.atan2(z,r)*(2*height/Math.PI)-.5;
    const i=Math.floor(u),j=Math.floor(v),l=i&(width-1),h=(i+1)&(width-1);
    const p=Math.max(0,j)*width,q=Math.min(height-1,j+1)*width;
    const a=mix(mix(alpha[p+l],alpha[p+h],u-i),mix(alpha[q+l],alpha[q+h],u-i),v-j)/255;
    return mix(a,smooth(.07,.96,a),.52)*smooth(.083,.248,elevation);
  }
  return {sample,bytes:alpha.byteLength,copyAlpha:()=>alpha.slice()};
}

// Low-pass the aperture before sampling the coarser receiver grid. The centre
// ray of each tap uses the same intersection as the corresponding sky ray.
function soft(field,x,y){
  let sum=0;
  const radius=step*.48;
  for(let j=-1;j<=1;j++)for(let i=-1;i<=1;i++)
    sum+=(i?1:2)*(j?1:2)*field.sample(x+i*radius,y+j*radius);
  return sum/16;
}
function grid(field,ox,oy,sx,sy){
  const cached=lastGrid.get(field);
  if(cached&&cached.ox===ox&&cached.oy===oy&&cached.sx===sx&&cached.sy===sy)return cached.grid;
  const values=new Float32Array(span*span);
  for(let j=0;j<span;j++)for(let i=0;i<span;i++)values[j*span+i]=soft(field,ox+step*i+sx,oy+step*j+sy);
  lastGrid.set(field,{ox,oy,sx,sy,grid:values});
  return values;
}

// A closed ellipse gives a seamless 64 s preview, including the tangent at
// the loop boundary. The drift is illustrative.
export function cloudLightFrame(field,eye,axis,state,cycle=null){
  if(!state?.cloudLight||!state.clouds||state.mode==="before"||state.mode==="bare")return null;
  if(!field?.sample||eye?.length!==3||axis?.length!==3||![...eye,...axis].every(Number.isFinite)||axis[2]<=0)
    throw Error("Missing cloud field or invalid ENU camera and solar axis");
  const [seconds,wind]=windFrame(state.phase??0,state.wind??0);
  const t=seconds*(Math.PI/32),along=132*wind*Math.sin(t),across=52*wind*(1-Math.cos(t));
  const cx=east+.8*along-.6*across,cy=north+.6*along+.8*across;
  const a=axis[0]/axis[2],b=axis[1]/axis[2];
  // Intersect each receiver's sun ray with z=0 before indexing. Tall crowns
  // and their projected spots on the asphalt then share the same opacity.
  const x=eye[0]-a*eye[2],y=eye[1]-b*eye[2];
  const ox=(Math.floor(x/step)-5)*step,oy=(Math.floor(y/step)-5)*step;
  const overcast=state.weather==="mist"?1:state.weather!=="shower"?0:
    state.cycle?(cycle??cycleFrame(state.phase??0,wind)).cloud:1;
  if(!Number.isFinite(overcast)||overcast<0||overcast>1)throw Error("Invalid weather envelope");
  const amplitude=.44*(1-overcast);
  return {
    sky:[(eye[0]-cx)/level,(eye[1]-cy)/level,1-eye[2]/level,1],
    base:[ox,oy,(x-ox)/step,(y-oy)/step],
    cast:[a,b,1/step,amplitude],
    grid:amplitude>0?grid(field,ox,oy,a*level-cx,b*level-cy):null
  };
}

// CPU counterparts for verifying the world transform and the fragment code.
export function cloudRay(frame,d){
  if(!frame||d[2]<=.083)return d;
  const [dx,dy,z]=frame.sky,t=smooth(.083,.23,d[2]);
  const v=[mix(d[0],d[0]*z+dx*d[2],t),mix(d[1],d[1]*z+dy*d[2],t),d[2]];
  const n=Math.hypot(...v);
  return v.map(x=>x/n);
}
export function cloudBeam(frame,beam,[x,y,z]){
  if(!frame?.grid||beam<=0)return beam;
  const [ox,oy,cx,cy]=frame.base,[a,b,k,strength]=frame.cast;
  const u=(x-z*a-ox)*k,v=(y-z*b-oy)*k,r=(u-cx)**2+(v-cy)**2;
  if(r>=25)return beam;
  const i=Math.max(0,Math.min(10,Math.floor(u))),j=Math.max(0,Math.min(10,Math.floor(v)));
  const p=j*span+i,g=frame.grid;
  const mask=mix(mix(g[p],g[p+1],u-i),mix(g[p+span],g[p+span+1],u-i),v-j);
  return beam*(1-strength*mask*(1-smooth(9,25,r)));
}

export function bindCloudLight(gl,program,frame){
  let rec=slots.get(program);
  if(!rec){
    const at=name=>gl.getUniformLocation(program,name);
    rec={sky:at("cloudShift"),base:at("cloudBase"),cast:at("cloudCast"),grid:at("cloudGrid[0]")};
    slots.set(program,rec);
  }
  if(rec.sky!=null){
    if(frame)gl.uniform4fv(rec.sky,frame.sky);
    else gl.uniform4f(rec.sky,0,0,0,0);
  }
  if(rec.cast==null)return;
  if(!frame?.grid){gl.uniform4f(rec.cast,0,0,0,0);return;}
  gl.uniform4fv(rec.base,frame.base);
  gl.uniform4fv(rec.cast,frame.cast);
  if(rec.last!==frame.grid){
    gl.uniform4fv(rec.grid,frame.grid);
    rec.last=frame.grid;
  }
}

export const cloudSkyGLSL=`
uniform highp vec4 cloudShift;
vec3 cloudRay(vec3 d){
  if(cloudShift.w==0.||d.z<=.083)return d;
  vec2 p=d.xy*cloudShift.z+d.z*cloudShift.xy;
  return normalize(vec3(mix(d.xy,p,smoothstep(.083,.23,d.z)),d.z));
}
`;

export const cloudLightGLSL=`
uniform highp vec4 cloudBase,cloudCast;
uniform highp vec4 cloudGrid[36];
float cloudTap(ivec2 cell){
  return cloudGrid[cell.y*3+(cell.x>>2)][cell.x&3];
}
float cloudBeam(float beam,vec3 p){
  if(cloudCast.w<=0.||beam<=0.)return beam;
  vec2 uv=(p.xy-p.z*cloudCast.xy-cloudBase.xy)*cloudCast.z;
  vec2 offset=uv-cloudBase.zw;
  float r=dot(offset,offset);
  if(r>=25.)return beam;
  ivec2 cell=clamp(ivec2(floor(uv)),ivec2(0),ivec2(10));
  vec2 f=uv-vec2(cell);
  float a=mix(cloudTap(cell),cloudTap(cell+ivec2(1,0)),f.x);
  float b=mix(cloudTap(cell+ivec2(0,1)),cloudTap(cell+ivec2(1,1)),f.x);
  return beam*(1.-cloudCast.w*mix(a,b,f.y)*(1.-smoothstep(9.,25.,r)));
}
`;

// Second option. A bounded translation of the stereographic disk, expressed
// directly on the unit hemisphere. Its angular Jacobian is a scaled rotation.
// Every local direction gets the same scale, including across the horizon.
const domeCache=new WeakMap();
function diskX(q,wind){return .186*Math.tanh((q-768-.65*wind)/768)-wind/13440;}
function diskY(q,wind){return .248*Math.tanh((q+1120-.65*wind)/1024)-wind/13440;}
function domeField(field,axis,dx,dy){
  const [a,b,c]=axis,previous=domeCache.get(field);
  if(previous&&previous.a===a&&previous.b===b&&previous.c===c&&previous.dx===dx&&previous.dy===dy)return previous;
  const layer={a,b,c,dx,dy,sample(e,n){
    const x=diskX(e,dx),y=diskY(n,dy);
    const k=1-x*x-y*y,g=2*(1+a*x+b*y);
    return field.sample(k*a+g*x,k*b+g*y,k*c);
  }};
  domeCache.set(field,layer);
  return layer;
}

export function cloudDomeFrame(field,eye,axis,state,cycle=null){
  if(!state?.cloudDome||!state.clouds||state.mode==="before"||state.mode==="bare")return null;
  if(!field?.sample||eye?.length!==3||axis?.length!==3||![...eye,...axis].every(Number.isFinite)||
    axis[2]<=0||Math.abs(Math.hypot(...axis)-1)>.00001)throw Error("Expected a cloud field and unit solar axis");
  const [seconds,wind]=windFrame(state.phase??0,state.wind??0);
  const t=seconds*(Math.PI/32),along=132*wind*Math.sin(t),across=52*wind*(1-Math.cos(t));
  const dx=.8*along-.6*across,dy=.6*along+.8*across;
  const a=axis[0]/axis[2],b=axis[1]/axis[2];
  const x=eye[0]-a*eye[2],y=eye[1]-b*eye[2];
  const ox=(Math.floor(x/step)-5)*step,oy=(Math.floor(y/step)-5)*step;
  const deck=state.weather==="mist"?1:state.weather!=="shower"?0:
    state.cycle?(cycle??cycleFrame(state.phase??0,wind)).cloud:1;
  if(!Number.isFinite(deck)||deck<0||deck>1)throw Error("Invalid weather envelope");
  const amplitude=.44*(1-deck),u=diskX(x,dx),v=diskY(y,dy);
  return {
    sky:[u,v,1-u*u-v*v,2],
    base:[ox,oy,(x-ox)/step,(y-oy)/step],
    cast:[a,b,1/step,amplitude],
    grid:amplitude>0?grid(domeField(field,axis,dx,dy),ox,oy,0,0):null
  };
}

// Existing off and plane paths retain the same direction. All dome inputs,
// including the sun, use a unit vector in native local east/north/up.
export function cloudDomeRay(frame,d){
  if(!frame||frame.sky[3]<1.5)return cloudRay(frame,d);
  const [x,y,k]=frame.sky,g=2*(1+d[0]*x+d[1]*y);
  const ray=[k*d[0]+g*x,k*d[1]+g*y,k*d[2]];
  const n=Math.hypot(...ray);
  return ray.map(v=>v/n);
}

export const cloudDomeGLSL=`
vec3 cloudDomeRay(vec3 d){
  if(cloudShift.w<1.5)return cloudRay(d);
  vec3 centre=vec3(cloudShift.xy,0.);
  return normalize(cloudShift.z*d+2.*(1.+dot(centre,d))*centre);
}
`;
