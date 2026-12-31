// Optional surveyed cross-material grade. Caller owns draw and split guards.
// Bind the same RG8 to tile for 1 and 12, forest for 38. Restore before
// other draws. Colour only, applied after relief and before weather.
export const standShader=`
vec3 skyStand(vec3 rgb,vec3 p,vec3 normal,float d,int surface,vec3 sun){
  if((surface!=1&&surface!=12&&surface!=38)||d<=255.||d>=2600.)return rgb;
  vec2 tc=(p.xy-vec2(-64.,-4832.))/vec2(1280.,1792.);
  if(any(lessThanEqual(tc,vec2(0.)))||any(greaterThanEqual(tc,vec2(1.))))return rgb;
  vec2 cover;
  if(surface==38)cover=textureLod(forest,tc,0.).rg;
  else cover=textureLod(tile,tc,0.).rg;
  if(cover.r<=.002)return rgb;
  // Preserve the same mean canopy colour as instances fade away. The
  // measured crown residual is premultiplied to avoid black rims at gaps.
  float top=cover.g/cover.r;
  float haze=smoothstep(410.,1790.,d);
  vec2 q=p.xy+p.z*vec2(.09,-.17);
  float fold=noise(q/33.8)-.5;
  float clump=noise(q/11.6)-.5;
  float light=max(0.,dot(sun,normal));
  float shade=(.048*fold+.055*clump+.131*(top-.44))*(1.-.41*haze)+.023*(light-.57);
  float level=dot(rgb,vec3(.21,.72,.07))-.039+.026*haze+shade;
  vec3 tone=mix(vec3(-.035,.014,-.027),vec3(-.042,.011,.012),haze);
  float reach=smoothstep(255.,365.,d)*(1.-smoothstep(1910.,2600.,d));
  return clamp(mix(rgb,level+tone,.86*reach*pow(cover.r,.74)),0.,1.);
}
`;
