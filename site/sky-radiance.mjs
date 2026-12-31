// Local sky study. RGB, distances in km. Direct single scattering on a
// spherical shell, with a deliberately separate display transform.
// See docs/SKY_RADIANCE.md for assumptions and references.
import {solarFrame} from "./sky-shadow.mjs";

const tau=2*Math.PI;
const radius=6371,eye=radius+.95,toa=radius+80;
const width=128,rows=80;
const wavelengths=[.68,.55,.44],beta=wavelengths.map(x=>.00124062*x**-4);
const white=[1.02,1,.925];
const altitude=[8,1.2];
const presets=["","overhead","low","july"];
export function sunVector(mode){
  if(!presets.includes(mode))throw Error("Unknown sky preset");
  if(mode)return solarFrame([0,0,0],mode).basis.slice(6);
  const v=[.29,-.51,.805];
  return v.map(c=>c/Math.hypot(...v));
}

// Solar column from an integration point. An exponential density along a
// tangent would overestimate path length. Approximate curvature to first order.
// The lowest supported solar elevation is 26 degrees.
function column(density,H,r,mu){
  return density*H/Math.sqrt(mu*mu+2*H*(1-mu*mu)/r);
}
function prepareRay(z,steps){
  const a=eye*z,rim=(toa-eye)*(toa+eye);
  const end=rim/(Math.sqrt(a*a+rim)+a);
  let ray=0,mist=0;
  const samples=[];
  for(let i=0;i<steps;i++){
    const s0=end*(i/steps)**2,s1=end*((i+1)/steps)**2;
    const ds=s1-s0,s=.5*(s0+s1);
    const r=Math.sqrt(eye*eye+s*(2*a+s));
    const air=Math.exp((radius-r)/altitude[0]),aerosol=Math.exp((radius-r)/altitude[1]);
    samples.push({s,r,air,aerosol,ar:air*ds,am:aerosol*ds,
      toAir:ray+air*ds*.5,toMist:mist+aerosol*ds*.5});
    ray+=air*ds;mist+=aerosol*ds;
  }
  return samples;
}
function integrate(samples,nu,sz,k){
  const rayleigh=3/(8*tau)*(1+nu*nu);
  const g=.78;
  const particle=(1-g*g)/(2*tau*Math.pow(1+g*g-2*g*nu,1.5));
  const rgb=[0,0,0];
  for(const p of samples){
    const slope=(eye*sz+p.s*nu)/p.r;
    const a=p.toAir+column(p.air,altitude[0],p.r,slope);
    const b=p.toMist+column(p.aerosol,altitude[1],p.r,slope);
    const molecular=p.ar*rayleigh;
    const drops=p.am*k*.91*particle;
    for(let c=0;c<3;c++){
      rgb[c]+=(molecular*beta[c]+drops)*Math.exp(-a*beta[c]-b*k);
    }
  }
  return rgb.map((value,c)=>value*white[c]);
}
// Each page represents one solar elevation and two aerosol loads. The
// horizontal coordinate is the sine of half the relative bearing. Sample
// elevation quadratically so the shallow part near the skyline gets more rows.
export function skyTable(mode,steps=36){
  if(!Number.isInteger(steps)||steps<8||steps>256)throw new RangeError("Invalid sky integration count");
  const sun=sunVector(mode),slope=sun[2],horizontal=Math.hypot(sun[0],sun[1]);
  const pixels=new Float32Array(width*rows*8);
  for(let j=0;j<rows;j++){
    const z=(j/(rows-1))**2,ray=prepareRay(z,steps);
    const cos=Math.sqrt(1-z*z)*horizontal;
    for(let i=0;i<width;i++){
      const nu=z*slope+cos*(1-2*(i/(width-1))**2);
      for(let layer=0;layer<2;layer++){
        const rgb=integrate(ray,nu,slope,layer?.041:.010);
        pixels.set([...rgb,1],4*(width*(j+rows*layer)+i));
      }
    }
  }
  return {pixels,width,height:2*rows};
}

export const radianceShader=`
uniform bool atmosphereStudy;
uniform highp sampler2D radianceTable;
vec3 skyRadiance(vec3 old,vec3 d,vec3 sun){
  if(d.z<=-.025)return old;
  float bearing=dot(d.xy,sun.xy)*inversesqrt(max(1e-12,dot(d.xy,d.xy)*dot(sun.xy,sun.xy)));
  vec2 uv=vec2(sqrt(clamp(.5-.5*bearing,0.,1.)),sqrt(max(d.z,0.)));
  uv=(uv*vec2(127.,79.)+.5)/vec2(128.,160.);
  vec3 dry=textureLod(radianceTable,uv,0.).rgb;
  vec3 moist=textureLod(radianceTable,uv+vec2(0.,.5),0.).rgb;
  float vapour=weatherMode==0?0.:weatherMode==1?.38:weatherMode==2?1.:hazeFactor();
  vec3 flux=mix(dry,moist,vapour);
  // Small approximation for diffuse high-altitude fill. Keep this separate
  // from the integrated direct rays and limit the shoulder on the sun side.
  float horizon=1.-smoothstep(0.,.25,d.z);
  float low=1.-smoothstep(.37,.78,sun.z);
  vec3 gain=mix(vec3(26.,28.,42.),vec3(30.,28.,38.),low);
  vec3 scatter=flux*gain+vec3(.036,.069,.119)+vec3(.26,.18,.42)*horizon;
  vec3 rgb=pow(1.-exp(-scatter),vec3(.454545));
  // Retain part of the original thin high cloud. The volume layer follows.
  float strength=smoothstep(-.025,.078,d.z)*.84;
  return mix(old,rgb,strength);
}
`;

// Use a sky-only texture unit. The first ground draw rebinds the station page.
// Keep only the active solar elevation on the GPU.
export function radiance(gl,program){
  const enabled=gl.getUniformLocation(program,"atmosphereStudy");
  const tables=new Map(),t=gl.TEXTURE_2D;
  let tex,loaded;
  function apply(state){
    gl.uniform1i(enabled,+!!state.radiance);
    if(!state.radiance)return;
    const key=state.sun||"";
    gl.activeTexture(gl.TEXTURE8);
    tex??=gl.createTexture();
    gl.bindTexture(t,tex);
    if(loaded===key)return;
    if(!tables.has(key))tables.set(key,skyTable(key));
    const data=tables.get(key);
    gl.texImage2D(t,0,gl.RGBA16F,width,2*rows,0,gl.RGBA,gl.FLOAT,data.pixels);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    loaded=key;
  }
  return {apply,get resident(){return tex?width*rows*16:0;}};
}
