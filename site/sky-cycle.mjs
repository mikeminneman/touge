// A compressed, seekable shower for local comparisons. Droplets and leaves
// always move at the viewer's normal speed. The envelope advances one
// illustrative weather minute per preview second. No weather measurements.
import {windFrame} from "./sky-wind.mjs";

const locations=new WeakMap();
function ramp(t,start,finish){
  const u=Math.max(0,Math.min(1,(t-start)/(finish-start)));
  return u*u*(3-2*u);
}

export function cycleFrame(phase=0,wind=0){
  const [minute]=windFrame(phase,1);
  const [,air]=windFrame(phase,wind);
  const cloud=ramp(minute,1,10)*(1-ramp(minute,21,37));
  const rain=ramp(minute,6,12)*(1-ramp(minute,16,22));
  // The dark asphalt appears first. A continuous reflective film develops
  // more slowly and drains quickly after the last drops.
  const runOff=ramp(minute,22,27);
  const stagnant=1-ramp(air,0,.65);
  const drying=ramp(minute,27,55+8*stagnant);
  const damp=ramp(minute,6,10)*(1-.14*runOff)*(1-drying);
  const film=ramp(minute,7,14)*(1-.74*runOff)*(1-ramp(minute,27,42));
  const mirror=.82*film;
  return {minute,cloud,rain,film,damp,mirror,values:[cloud,rain,film,damp]};
}

// Disabled and never-bound programs keep the original static preset. An
// offset distinguishes a fully dry start from the WebGL default of zero.
export function bindCycle(gl,program,frame){
  if(!locations.has(program))locations.set(program,gl.getUniformLocation(program,"cycleWeather"));
  const loc=locations.get(program);
  if(loc==null)return;
  if(!frame)gl.uniform4f(loc,-1,0,0,0);
  else gl.uniform4f(loc,1+frame.cloud,frame.rain,frame.film,frame.damp);
}

export const cycleGLSL=`
uniform vec4 cycleWeather;
bool cycling(){return weatherMode==3&&cycleWeather.x>0.;}
float cloudCover(){return cycling()?cycleWeather.x-1.:1.;}
float hazeFactor(){
  if(!cycling())return 1.;
  // Approaching cloud mutes sunlight first. Rain further reduces contrast.
  return .46*cloudCover()+.54*cycleWeather.y;
}
// Keep the existing wet preset at full saturation. As drying progresses,
// aggregate and shade retain the last traces. Never seed noise by time.
float residualWater(float wet,float beam,float pools,float aggregate){
  float shelter=1.-clamp(beam,0.,1.);
  float storage=clamp(pools+.42*aggregate+.24*(shelter-.5),0.,1.);
  float threshold=mix(.48,.02,storage);
  float localWet=smoothstep(threshold,.97,wet);
  return mix(wet,localWet,.69);
}
`;
