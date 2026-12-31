// Slot 21 only. The caller supplies the current normalized ENU sun direction.
// Preserve Deep Blue. Estimate broad reflected radiance from viewing elevation,
// with wind-roughened patches in metres. No reflected scene buffer is sampled.
export const waterShader=`
float skyWindBand(vec2 p,vec2 direction,float stretch,vec2 scale){
  float footprint=stretch*length(direction/scale);
  return (noise(p/scale)-.5)*(1.-smoothstep(.38,1.34,footprint));
}

vec3 skyWater(vec3 base,vec3 pt,float d,vec3 axis){
  vec3 v=(pt-eye)/max(.12,d);
  float mu=clamp(-v.z,0.,1.);
  // Same .8 east, .6 north wind direction as the plant preview.
  mat2 windBasis=mat2(.8,-.6,.6,.8);
  vec2 p=windBasis*pt.xy;
  vec2 dir=windBasis*v.xy;
  float gust=noise(p/vec2(411.,262.))-.5;
  float stretch=.00158*d/max(.02,mu);
  float swell=skyWindBand(p,dir,stretch,vec2(163.,64.));
  float wave=skyWindBand(p,dir,stretch,vec2(46.,22.));
  float ripple=(noise(p/vec2(16.6,13.4))-.5)*(1.-smoothstep(13.,46.,stretch));
  float rough=.38*swell+.62*wave+.72*ripple;

  // Ashi's surrounding ridges dominate at grazing incidence. Higher reflected
  // angles let through a broader sky highlight. Keep dark patches legible.
  float openSky=smoothstep(.104,.209,mu+.055*gust+.082*rough);
  float fresnel=.02+.98*pow(1.-mu,5.);
  vec3 shore=mix(vec3(.116,.178,.246),vec3(.277,.389,.489),smoothstep(.01,.185,mu+.061*gust));
  vec3 cloud=mix(vec3(.479,.620,.721),vec3(.727,.789,.841),smoothstep(-.21,.29,gust));
  vec3 env=mix(shore,cloud,openSky*.67);
  vec3 lit=mix(base,env,.22+.31*fresnel);
  float delta=.073*gust+.081*rough+.068*max(0.,ripple+.23*swell);
  float glint=pow(max(0.,dot(vec3(v.xy,mu),axis)),12.);
  lit+=delta*vec3(.85,1.,1.02)+glint*(.084+.084*rough)*vec3(1.,.89,.72);
  return clamp(lit,0.,1.);
}
`;
