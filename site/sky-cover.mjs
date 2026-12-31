// Original short Cover cards. featherRoot has already cleared this slot on
// model 0. Keep w at zero so neither Skirt nor Straw sees this as their data.
export const coverVertex=`
uniform highp int coverMode;
void coverRoot(inout vec4 foot,vec3 stem,vec4 size,int model,bool extra,float seed){
  if(coverMode==0||model!=0||extra||size.w<=0.||foot.w!=0.)return;
  foot.xyz=vec3(1.+seed,stem.z*size.z,size.z);
}
`;

export const coverFragment=`
uniform highp int coverMode;
// The four original atlas quadrants have the same orientation in height.
// Rest height in metres and local texture coordinates survive gusts and LOD.
vec2 coverSkirt(vec2 tile,vec3 foot){
  vec2 st=fract(tile*2.);
  float seed=foot.x-1.;
  float side=smoothstep(.19,.47,abs(st.x-.5));
  float tuft=sin(18.6*st.x+8.4*seed+2.1*st.y);
  float fibre=sin(52.3*st.x-6.3*st.y+5.7*seed);
  float lower=st.y+.099*tuft+.046*fibre+.13*side;
  float shallow=1.-smoothstep(.18,.45,foot.z);
  float ground=1.-smoothstep(.032,.205,foot.y);
  float dry=ground*smoothstep(.23,.81,lower);
  float taper=smoothstep(.32,.97,side+.25*tuft+.23*fibre);
  return vec2(dry*(.87+.13*shallow),taper);
}
float coverAlpha(float opacity,vec2 tile,vec4 foot){
  if(coverMode!=2||foot.w!=0.||foot.x<.5||opacity<=.166)return opacity;
  vec2 base=coverSkirt(tile,foot.xyz);
  // The cap bottoms out above both original thresholds. It can reduce
  // multisample coverage, but never creates a hole in the binary mask.
  float edge=base.x*(.42+.58*base.y);
  return edge<=0.?opacity:min(opacity,.265-.099*edge);
}
vec3 coverColour(vec3 rgb,float light,vec2 tile,vec4 foot){
  if(coverMode==0||foot.w!=0.||foot.x<.5)return rgb;
  vec2 base=coverSkirt(tile,foot.xyz);
  if(base.x<=0.)return rgb;
  // Dry sheaths catch ground bounce. Keep direct-light shading and local
  // detail from the existing plant. No assumed terrain depth or UV shift.
  float y=dot(rgb,vec3(.213,.715,.072));
  vec3 tint=mix(vec3(.232,.231,.149),vec3(.352,.333,.202),clamp(light,0.,1.));
  tint+=clamp(.36*(y-.19),-.035,.044);
  float weight=base.x*(.69+.21*base.y)*smoothstep(.024,.115,y);
  return rgb+weight*clamp(tint-rgb,vec3(-.105),vec3(.144));
}
`;
