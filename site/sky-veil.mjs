// Illustrative camera-local atmospheric paths on the passing shower.
// No surface, radiance, shadow, weather or precipitation controls are written.
import {inversionGLSL} from "./sky-mist.mjs";
import {airShader,skyWeather} from "./sky-weather.mjs";

const locations=new WeakMap();

// The supplied eye uses the renderer's east, north, up metres. Keep the
// projection unclipped so a ray leaving the end of the valley can turn back.
export function veilFrame(cycle,eye,sun){
  if(!cycle||cycle.cloud===0||!Number.isFinite(cycle.phase))return null;
  if(eye?.length!==3||sun?.length!==3||![...eye,...sun].every(Number.isFinite)||
      sun[2]<=0||Math.abs(1-Math.hypot(...sun))>1e-5)throw Error("Expected an ENU eye and unit sun");
  return [cycle.phase,(.8*eye[0]+.6*eye[1]+1580)/390,sun[0],sun[1]];
}

export function bindVeil(gl,program,frame){
  if(!locations.has(program))locations.set(program,gl.getUniformLocation(program,"showerView"));
  const loc=locations.get(program);
  if(loc==null)return;
  if(frame)gl.uniform4fv(loc,frame);
  else gl.uniform4f(loc,0,0,0,0);
}

// Four midpoint samples in one vector. Beyond the valley retain a low
// extinction tail so high mountain silhouettes fade in an intense squall.
// When the deck is gone all moving shower haze has lifted, even though
// the verge and road may still be wet. No second fade to a denser fog.
const pathSource=`
${inversionGLSL}
uniform highp vec4 showerView;
vec4 veilSegment(vec3 direction,float distanceM){
  float phaseTime=showerView.x;
  float reach=min(4800.,distanceM);
  float across=dot(direction.xy,vec2(.8,.6))*reach/390.;
  vec4 shifts=clamp(showerView.y+across*vec4(.125,.375,.625,.875),-4.,4.);
  // The trailing taper of the 64 s loop starts only after all cloud has lifted.
  vec4 times=phaseTime-shifts*smoothstep(0.,8.,phaseTime);
  vec4 deck=smoothstep(1.,10.,times)*(1.-smoothstep(21.,37.,times));
  vec4 rain=smoothstep(6.,12.,times)*(1.-smoothstep(16.,22.,times));
  vec4 quarter=vec4(.25);
  float water=dot(rain,quarter);
  float cloud=cloudCover();
  float density=(.24*dot(deck,quarter)+.76*water)*cloud*1.08/(cloud+.08);
  float heightWeight=exp(clamp(-direction.z*reach*.00134,-.43,.33));
  float valley=.00068*reach+.56*(1.-exp(-reach/440.));
  float depth=density*(valley*heightWeight+.00055*(distanceM-reach));
  vec2 axis=showerView.zw;
  float facing=dot(direction,vec3(axis,sqrt(max(0.,1.-dot(axis,axis)))));
  float beam=max(0.,facing);
  beam*=beam;
  float tint=-.074*water+.028*facing+.06*beam*beam-.023*clamp(direction.z*1.2,-.3,.6);
  vec3 air=weatherAir()+tint*vec3(1.17,1.,.75);
  return vec4(air,1.-exp(-min(12.,depth)));
}
vec3 weatherPath(vec3 rgb,vec3 delta){
  if(weatherMode==2&&inversionEye.w>0.)return mistColour(rgb,delta,regularPath(rgb,delta));
  if(showerView.x<=0.||!cycling()||dot(delta,delta)<=10000.)return regularPath(rgb,delta);
  float rangeM=length(delta);
  vec4 segment=veilSegment(delta/rangeM,rangeM);
  vec3 result=mix(rgb,segment.rgb,segment.a);
  if(rangeM>=350.)return result;
  return mix(regularPath(rgb,delta),result,smoothstep(100.,350.,rangeM));
}
`;

const skySource=`
vec3 weatherSky(vec3 rgb,vec3 ray){
  vec3 original=regularSky(rgb,ray);
  if(weatherMode==2&&inversionEye.w>0.){
    vec4 f=cloudLayer(ray,24000.);
    return mix(mix(rgb,f.rgb,f.a),mix(original,rgb,.25),smoothstep(.045,.30,ray.z));
  }
  if(showerView.x<=0.||!cycling()||ray.z>=.34)return original;
  // The input already includes radiance and lit cloud colour. Retain its
  // structure above the low bank and match distant terrain at the horizon.
  vec4 segment=veilSegment(ray,24000.);
  vec3 lower=mix(rgb,segment.rgb,segment.a);
  return mix(lower,original,smoothstep(.08,.34,ray.z));
}
`;

function wrap(source,name,alias,body){
  const call="vec3 "+name+"(";
  if(source.split(call).length!==2)throw Error("Expected one "+name+" shader");
  return source.replace(call,"vec3 "+alias+"(")+body;
}
export const veiledAirShader=wrap(airShader,"weatherPath","regularPath",pathSource);
export const veiledSkyWeather=wrap(skyWeather,"weatherSky","regularSky",skySource);
