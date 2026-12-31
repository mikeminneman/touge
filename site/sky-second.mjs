// Optional second wooded slope in the private Skyline preview.
// Keep skyStand's lighting and colour consistent across the two hillsides.
// Rebind maskAshi on 1/12 only, straw on 38 only. Restore at slot changes
// and after the last far draw. No extra texture units or geometry.
export const secondShader=`
vec3 skySecond(vec3 rgb,vec3 p,vec3 normal,float d,int surface,vec3 sun){
  if((surface!=1&&surface!=12&&surface!=38)||d<=255.||d>=2600.)return rgb;
  vec2 tc=(p.xy-vec2(832.,-6704.))/vec2(1152.,1536.);
  if(any(lessThanEqual(tc,vec2(0.)))||any(greaterThanEqual(tc,vec2(1.))))return rgb;
  vec2 cover;
  if(surface==38)cover=textureLod(straw,tc,0.).rg;
  else cover=textureLod(maskAshi,tc,0.).rg;
  if(cover.r<=.002)return rgb;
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
