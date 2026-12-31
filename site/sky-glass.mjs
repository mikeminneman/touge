// Original display-space reflection study for the Touge facade atlas.
// Supplied by the existing ground fragment after airShader. The caller
// restricts this to the registered atlas on material slots 22 through 24.
export const glassShader=`
// The native encoder divides linear light by 1.5. Restore that factor
// before illumination. Above the sRGB knee both powers cancel exactly.
vec3 tollGain(vec3 rgb){
  vec3 high=(rgb+.055)*1.1840535874-.055;
  if(all(greaterThan(rgb,vec3(.04045))))return min(high,vec3(1.));
  vec3 scaled=rgb*(1.5/12.92);
  vec3 toe=1.055*pow(max(scaled,vec3(0.)),vec3(1./2.4))-.055;
  toe=mix(toe,scaled*12.92,lessThanEqual(scaled,vec3(.0031308)));
  return clamp(mix(high,toe,lessThanEqual(rgb,vec3(.04045))),0.,1.);
}
vec3 tollLight(vec3 rgb,vec3 pos,vec3 n,vec2 uv,vec3 ray,vec3 sun,float shade){
  // integrations/toll_facades.py uses palette entry 14 for glass. The
  // actual pane UVs sit at least seven texels inside this 1024 px atlas.
  if(uv.x<.5||uv.x>=.75||uv.y<.75||uv.y>=1.||abs(n.z)>.05)return rgb;
  float rangeM=length(ray);
  if(rangeM<.001||rangeM>=110.)return rgb;
  vec3 incident=ray/rangeM;
  vec3 reflected=reflect(incident,n);
  float facing=clamp(abs(dot(n,incident)),0.,1.);
  float edge=1.-facing;
  float fresnel=.048+.15*edge*edge*edge*edge*edge;
  float deck=weatherMode==2?1.:weatherMode==3?cloudCover():0.;
  // A broad angular split approximates an olive foreground and blue sky.
  // No per-window threshold, camera-space gradient or assumed horizon mesh.
  float upper=smoothstep(-.064,.119,reflected.z);
  vec3 horizon=mix(vec3(.187,.227,.202),vec3(.646,.738,.813),upper);
  float glow=smoothstep(.61,.995,dot(reflected,sun));
  horizon+=vec3(.158,.126,.078)*(glow*shade);
  horizon=mix(horizon,vec3(.422,.465,.504),.72*deck);
  float exposure=(.82+.18*shade)*(1.-smoothstep(49.,110.,rangeM));
  return mix(rgb,horizon,fresnel*exposure*(1.-.30*deck));
}
`;
