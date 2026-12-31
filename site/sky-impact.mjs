// A short travelling wave in the reflected direction at a real preview drop.
// Only the mirror pass on tarmac consults this code. The road, light, depth,
// stencil, paint and the separate air and splash draws stay as they were.
import {dropAt} from "./sky-rain.mjs";

const pitch=1.125;
const smooth=(a,b,x)=>{
  const k=Math.min(1,Math.max(0,(x-a)/(b-a)));
  return k*k*(3-2*k);
};
// Scalar check on a level surface or tangent patch. A non-road sample, a
// missing hit or an adjacent obstruction invalidates the entire contact.
export function waveAt(frame,point,sample){
  if(point?.length!==3||!point.every(Number.isFinite))throw Error("Invalid wave point");
  const [x,y,z]=point,plane=frame.drift.map((v,i)=>point[i]+v*z);
  const cell=plane.map(v=>Math.floor(v/pitch));
  const speed=-dropAt(frame,...cell,0).velocity[2];
  const first=Math.floor((z+frame.clock*speed)/4);
  let dx=0,dy=0,hits=0;
  for(const i of [first,first-1]){
    const drop=dropAt(frame,...cell,i),data=sample(drop.plane),q=drop.plane;
    if(!data?.road||!Number.isFinite(data.z)||data.neighbour>data.z+.055)continue;
    const age=(data.z-drop.position[2])/speed;
    if(age<=0||age>=.32)continue;
    const a=x-q[0]+data.z*frame.drift[0],b=y-q[1]+data.z*frame.drift[1];
    const d=Math.hypot(a,b,data.z-z);
    const within=Math.min(...plane.map((v,j)=>Math.min(v-cell[j]*pitch,(cell[j]+1)*pitch-v)));
    const k=ring(d,age,.003)*smooth(0,.024,within);
    dx+=a*k;dy+=b*k;
    hits+=Number(k!==0);
  }
  return {dx,dy,hits};
}
export function ring(d,t,width){
  if(d<=0||t<=0||t>=.32||width>=.05)return 0;
  const blur=.011+.38*width;
  const x=(d-.014-.32*t)/blur;
  if(Math.abs(x)>4)return 0;
  return x*Math.exp(-.75*x*x)*(.011/blur)**2*smooth(0,.032,t)*
    (1-smooth(.05,.32,t))*(1-smooth(.012,.05,width))/Math.max(.012,d);
}

export const impactShader=`
uniform highp sampler2D impactMap;
uniform highp vec4 impactCentre;
uniform highp vec4 impactDrift;
highp uint ringHash(highp uint x){
  x^=x>>16u;x*=0x7feb352du;
  x^=x>>15u;x*=0x846ca68bu;
  return x^(x>>16u);
}
float ringUnit(highp uint x){return float(ringHash(x)>>8u)/16777216.;}
vec4 surfaceSample(ivec2 ij){
  return floor(texelFetch(impactMap,ij,0)*255.+.5);
}
float impactZ(vec4 hit){
  return impactCentre.z+64.*((hit.x*256.+hit.y-1.)/32767.-1.);
}
// Reconstruct exactly one candidate from the same wind-sheared sky column
// and four-metre slab as the streak shader. There can be two active slabs.
vec2 oneImpact(vec3 p,vec2 plane,highp ivec2 cell,highp uint col,highp int period,
               highp int k,float speed,vec3 dx,vec3 dy){
  highp int loop=k-period*int(floor(float(k)/float(period)));
  highp uint seed=ringHash(col^(uint(loop)*3266489917u));
  float z=(float(k)+ringUnit(seed+2u))*4.-impactCentre.w*speed;
  float gap=p.z-z;
  if(gap<-.19||gap>speed*.32+.19)return vec2(0.);
  vec2 q=1.125*(vec2(cell)+.02+.96*vec2(ringUnit(seed),ringUnit(seed+1u)));
  if(dot(q-plane,q-plane)>.045)return vec2(0.);
  vec2 ij=(q-impactCentre.xy+40.)*8.;
  if(any(lessThan(ij,vec2(1.)))||any(greaterThanEqual(ij,vec2(639.))))return vec2(0.);
  ivec2 at=ivec2(ij);
  vec4 hit=surfaceSample(at);
  if(hit.b<128.||hit.r+hit.g<.5)return vec2(0.);
  float z0=impactZ(hit);
  vec2 off=fract(ij)-.5;
  ivec2 s=ivec2(sign(off));
  float cap=max(max(z0,impactZ(surfaceSample(at+ivec2(s.x,0)))),
    max(impactZ(surfaceSample(at+ivec2(0,s.y))),impactZ(surfaceSample(at+s))));
  if(cap>z0+.055)return vec2(0.);
  vec2 en=2.*vec2(hit.b-128.,hit.a)/vec2(127.,255.)-1.;
  float height=z0-dot(en,off/8.)/max(.5,sqrt(max(.001,1.-dot(en,en)))-dot(en,impactDrift.xy));
  float age=(height-z)/speed;
  if(age<=0.||age>=.32)return vec2(0.);
  vec3 v=p-vec3(q-impactDrift.xy*height,height);
  float d=length(v);
  // The view can span several cm along the road but a few mm across it.
  // Only the component across the wave crest blurs the ring profile.
  vec3 radial=v/max(.012,d);
  float width=max(abs(dot(radial,dx)),abs(dot(radial,dy)));
  if(width>=.05)return vec2(0.);
  float blur=.011+.38*width;
  float x=(d-.014-.32*age)/blur;
  if(abs(x)>4.)return vec2(0.);
  float atten=.011/blur;
  float kAmp=x*exp(-.75*x*x)*atten*atten*smoothstep(0.,.032,age)*(1.-smoothstep(.05,.32,age));
  return radial.xy*kAmp*(1.-smoothstep(.012,.05,width));
}
vec2 surfaceWave(vec3 p,float dist,float footprint,float wet,vec3 dx,vec3 dy){
  if(impactDrift.z<=0.||wet<=0.||dist>=13.||footprint>=.1)return vec2(0.);
  vec2 plane=p.xy+impactDrift.xy*p.z;
  highp ivec2 cell=ivec2(floor(plane/1.125));
  highp uint col=ringHash(uint(cell.x)*2654435761u^uint(cell.y)*2246822519u);
  highp int period=112+8*int(col&3u);
  float speed=float(period)*.0625;
  highp int k=int(floor((p.z+impactCentre.w*speed)*.25));
  vec2 wave=oneImpact(p,plane,cell,col,period,k,speed,dx,dy)
    +oneImpact(p,plane,cell,col,period,k-1,speed,dx,dy);
  vec2 margin=.5625-abs(plane-1.125*(vec2(cell)+.5));
  float fade=smoothstep(0.,.024,min(margin.x,margin.y))*(1.-smoothstep(.06,.1,footprint));
  fade*=smoothstep(.85,2.65,dist)*(1.-smoothstep(7.,13.,dist));
  return wave*(.12*fade*wet*impactDrift.z);
}
`;
