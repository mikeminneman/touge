// Optional far receiver for the existing moving cloud dome. Units are
// local east, north and up metres. Only the landscape material reads this.
import {windFrame} from "./sky-wind.mjs";

const cache=new WeakMap(),locations=new WeakMap();
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const mix=(a,b,t)=>a+(b-a)*t;
function ramp(a,b,x){
  const t=clamp((x-a)/(b-a),0,1);
  return t*t*(3-2*t);
}

// Sample the same translated stereographic disk as cloudDomeRay. A grid
// covering its bounded image can be reused for every eye position. Its
// boundary texels represent the infinite limits of the tanh projection.
function table(field,axis,dx,dy){
  const [a,b,c]=axis,last=cache.get(field);
  if(last&&last.a===a&&last.b===b&&last.c===c&&last.dx===dx&&last.dy===dy)return last;
  const words=new Uint32Array(64);
  function at(x,y){
    const k=1-x*x-y*y,g=2*(1+a*x+b*y);
    return field.sample(k*a+g*x,k*b+g*y,k*c);
  }
  const sx=.186*2/15,sy=.248*2/15;
  for(let j=0;j<16;j++)for(let i=0;i<16;i++){
    const x=sx*(i-7.5)-dx/13440,y=sy*(j-7.5)-dy/13440;
    // Soft five-tap aperture. Do not wander beyond the dome at an edge.
    const u=i===0||i===15?0:sx*.47,v=j===0||j===15?0:sy*.47;
    const value=(4*at(x,y)+at(x-u,y)+at(x+u,y)+at(x,y-v)+at(x,y+v))/8;
    words[4*j+(i>>2)]|=Math.round(value*255)<<((i&3)*8);
  }
  const result={a,b,c,dx,dy,x:768+.65*dx,y:-1120+.65*dy,words};
  cache.set(field,result);
  return result;
}

export function castFrame(field,axis,state,frame){
  if(!state?.cast||!state.distance||!state.cloudDome||!state.cloudLight||!state.clouds||
     !frame?.grid||frame.sky[3]!==2||frame.cast[3]<=0||state.mode==="before"||state.mode==="bare")
    return frame?.distant?{...frame,distant:null}:frame;
  if(!field?.sample||axis?.length!==3||!axis.every(Number.isFinite)||axis[2]<=0||
     !frame.cast.every(Number.isFinite)||frame.cast[2]!==1/128||
     Math.abs(Math.hypot(...axis)-1)>.00001||Math.abs(axis[0]/axis[2]-frame.cast[0])>.00001||
     Math.abs(axis[1]/axis[2]-frame.cast[1])>.00001||!(frame.cast[3]<=.44))
    throw Error("Unregistered distant cloud receiver");
  const [seconds,wind]=windFrame(state.phase??0,state.wind??0);
  const t=seconds*(Math.PI/32),along=132*wind*Math.sin(t),across=52*wind*(1-Math.cos(t));
  const dx=.8*along-.6*across,dy=.6*along+.8*across;
  const [ox,oy,u,v]=frame.base;
  const skyX=.186*Math.tanh((ox+128*u-768-.65*dx)/768)-dx/13440;
  const skyY=.248*Math.tanh((oy+128*v+1120-.65*dy)/1024)-dy/13440;
  if(!(Math.abs(frame.sky[0]-skyX)<1e-6&&Math.abs(frame.sky[1]-skyY)<1e-6))
    throw Error("Distant and near cloud positions do not match");
  const distant=table(field,axis,dx,dy);
  return {...frame,distant};
}

export function bindCast(gl,program,frame){
  let slot=locations.get(program);
  if(!slot){
    const at=name=>gl.getUniformLocation(program,name);
    slot={origin:at("castOrigin"),grid:at("castGrid[0]")};
    locations.set(program,slot);
  }
  if(slot.origin==null)return;
  const map=frame?.distant;
  if(!map){gl.uniform3f(slot.origin,0,0,0);return;}
  gl.uniform3f(slot.origin,map.x,map.y,frame.cast[3]/.44);
  if(slot.last!==map){
    gl.uniform4uiv(slot.grid,map.words);
    slot.last=map;
  }
}

// CPU counterpart for registered camera and aperture checks.
export function castOpacity(frame,[x,y,z]){
  const map=frame.distant;
  const u=7.5+7.5*Math.tanh((x-z*frame.cast[0]-map.x)/768);
  const v=7.5+7.5*Math.tanh((y-z*frame.cast[1]-map.y)/1024);
  const i=Math.min(14,Math.floor(u)),j=Math.min(14,Math.floor(v));
  const tap=(a,b)=>((map.words[4*b+(a>>2)]>>>((a&3)*8))&255)/255;
  return mix(mix(tap(i,j),tap(i+1,j),u-i),mix(tap(i,j+1),tap(i+1,j+1),u-i),v-j);
}

export function castFold(frame,p,d,side){
  if(!frame?.distant||d<=640||d>=14500)return 0;
  const [ox,oy,u,v]=frame.base,[a,b,k,amplitude]=frame.cast;
  const x=(p[0]-p[2]*a-ox)*k-u,y=(p[1]-p[2]*b-oy)*k-v;
  const near=x*x+y*y;
  if(near<=25)return 0;
  const w=ramp(640,1150,d)*ramp(25,54,near)*(1-ramp(6600,14500,d));
  return (amplitude/.44)*w*mix(.006+.25*clamp(side,-.19,.20),
    -.015-.035*clamp(side,-.36,.25),castOpacity(frame,p));
}

// Insert after cloudLightGLSL in the trial ground fragment and call inside
// skyDistance's local lighting clamp, before scattering and the snow layer.
export const castShader=`
uniform highp uvec4 castGrid[16];
uniform highp vec3 castOrigin;
float castTap(ivec2 p){
  highp uint word=castGrid[p.y][p.x>>2];
  return float((word>>((p.x&3)*8))&255u)*(1./255.);
}
float castFold(vec3 pt,float d,float side){
  if(castOrigin.z<=0.||d<=640.||d>=14500.)return 0.;
  vec2 ray=pt.xy-pt.z*cloudCast.xy;
  vec2 q=(ray-cloudBase.xy)*cloudCast.z-cloudBase.zw;
  float r=dot(q,q);
  if(r<=25.)return 0.;
  vec2 uv=7.5+7.5*tanh(clamp((ray-castOrigin.xy)/vec2(768.,1024.),vec2(-10.),vec2(10.)));
  ivec2 p=clamp(ivec2(floor(uv)),ivec2(0),ivec2(14));
  vec2 f=uv-vec2(p);
  float a=mix(castTap(p),castTap(p+ivec2(1,0)),f.x);
  float b=mix(castTap(p+ivec2(0,1)),castTap(p+ivec2(1,1)),f.x);
  float mask=mix(a,b,f.y);
  float w=smoothstep(640.,1150.,d)*smoothstep(25.,54.,r)*(1.-smoothstep(6600.,14500.,d));
  float lit=.006+.25*clamp(side,-.19,.20);
  float covered=-.015-.035*clamp(side,-.36,.25);
  return castOrigin.z*w*mix(lit,covered,mask);
}
`;
