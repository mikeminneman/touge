// A shallow, moving inversion in local ENU metres. This describes an
// illustrative cloud layer, not a measured cloud base or visibility forecast.
// Positions use the Skyline origin at 907.927 m. Wind shares the 64 s loop.
import {windFrame,windPeriod} from "./sky-wind.mjs";

const cache=new WeakMap();
export function mistFrame(eye,sun,phase=0,wind=0){
  if(eye?.length!==3||sun?.length!==3||![...eye,...sun,phase,wind].every(Number.isFinite)||
    sun[2]<=0||Math.abs(1-Math.hypot(...sun))>1e-5)throw Error("Invalid mist camera");
  const [t,w]=windFrame(phase,wind);
  return {eye:[...eye,1],sun:[...sun,2*Math.PI*t/windPeriod],strength:w};
}

export function bindMist(gl,p,frame){
  if(!cache.has(p))cache.set(p,["inversionEye","inversionSun","inversionWind"].map(k=>gl.getUniformLocation(p,k)));
  const [eye,sun,wind]=cache.get(p);
  if(eye==null)return;
  if(!frame){gl.uniform4f(eye,0,0,0,0);return;}
  gl.uniform4fv(eye,frame.eye);
  gl.uniform4fv(sun,frame.sun);
  gl.uniform1f(wind,frame.strength);
}

// Integrate a continuous vertical density profile through four ranges. The
// secant form is exact for a horizontal lid, even in a level view. Each range
// uses its full interval's centre on the wind-driven surface, even for a
// partial segment. Extending a ray can only add density.
// Ranges end at fixed distances so a new far surface does not move all the
// earlier samples. Both sky and terrain use this same integral.
export const inversionGLSL=`
uniform highp vec4 inversionEye;
uniform highp vec4 inversionSun;
uniform highp float inversionWind;
vec4 cloudLayer(vec3 dir,float metres){
  vec3 o=inversionEye.xyz;
  float span=min(metres,3600.);
  vec4 hi=min(vec4(span),vec4(200.,480.,1120.,3600.));
  vec4 lo=vec4(min(64.,span),hi.xyz);
  vec4 mid=vec4(132.,340.,800.,2360.);
  vec2 axis=vec2(.8,.6);
  vec2 crossAxis=vec2(-.6,.8);
  vec4 across=dot(o.xy,axis)+mid*dot(dir.xy,axis);
  vec4 along=dot(o.xy,crossAxis)+mid*dot(dir.xy,crossAxis);
  vec4 valley=sin(.0037*along+.0019*across)+.56*sin(.0061*across-.0026*along+1.72);
  vec4 tendril=sin(.022*across+.0071*along-inversionSun.w);
  vec4 lid=14.+18.*valley+inversionWind*vec4(16.,13.,8.,3.)*tendril;
  vec4 a=(o.z+dir.z*lo-lid)/26.;
  vec4 b=(o.z+dir.z*hi-lid)/26.;
  vec4 depth=.5-.5*(a+b)/(sqrt(1.+a*a)+sqrt(1.+b*b));
  vec4 mass=(hi-lo)*depth;
  float fog=dot(mass,vec4(.0046,.0038,.0029,.0016));
  float distant=max(0.,metres-3600.);
  float first=min(metres,64.);
  float nearby=.0049*max(0.,first-3.)*exp(clamp(-dir.z*first*.0045,-1.,.78));
  float optical=nearby+.00019*max(0.,span-64.)+fog+.000095*distant;
  float forwardLight=max(dot(dir,inversionSun.xyz),0.);
  float glow=forwardLight*forwardLight;
  float soft=1.-exp(-min(10.,fog));
  float tilt=smoothstep(-.12,.31,dir.z);
  vec3 scatter=mix(vec3(.694,.752,.803),vec3(.775,.801,.815),soft);
  scatter+=glow*glow*vec3(.054,.041,.020)+.018*tilt;
  return vec4(scatter,1.-exp(-min(optical,12.)));
}
vec3 mistColour(vec3 base,vec3 delta,vec3 ordinary){
  float d=length(delta);
  if(d<=64.)return ordinary;
  vec4 fog=cloudLayer(delta/d,d);
  return mix(ordinary,mix(base,fog.rgb,fog.a),smoothstep(64.,160.,d));
}
`;

// Independent scalar replay for testing density, seams, distant limits and
// continuity at the weather loop. Fractional lengths are in metres.
export function mistSegment({eye,sun,strength},dir,d){
  if(!Number.isFinite(d)||d<0||dir?.length!==3||!dir.every(Number.isFinite)||
     Math.abs(1-Math.hypot(...dir))>1e-5)throw Error("Invalid mist ray");
  const [x,y,z]=eye,[vx,vy,vz]=dir;
  const span=Math.min(3600,d),first=Math.min(64,d);
  let lo=first,fog=0;
  for(const [end,amplitude,coefficient] of [[200,16,.0046],[480,13,.0038],[1120,8,.0029],[3600,3,.0016]]){
    const hi=Math.min(end,span);
    if(hi<=lo)break;
    const mid=(lo+end)/2,e=x+mid*vx,n=y+mid*vy;
    const u=.8*e+.6*n,v=-.6*e+.8*n;
    const lid=14+18*(Math.sin(.0037*v+.0019*u)+.56*Math.sin(.0061*u-.0026*v+1.72))
      +strength*amplitude*Math.sin(.022*u+.0071*v-sun[3]);
    const a=(z+lo*vz-lid)/26,b=(z+hi*vz-lid)/26;
    const amount=.5*(1-(a+b)/(Math.hypot(1,a)+Math.hypot(1,b)));
    fog+=amount*(hi-lo)*coefficient;
    lo=hi;
  }
  const firstDepth=.0049*Math.max(0,first-3)*Math.exp(-vz*first*.0045);
  const optical=firstDepth+.00019*(span-first)+fog+.000095*Math.max(0,d-span);
  return {opacity:-Math.expm1(-Math.min(12,optical)),fog};
}
