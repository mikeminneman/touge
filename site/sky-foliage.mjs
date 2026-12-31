// Opt-in crown lighting in display RGB. Call only on leaf cards between
// transmission and atmosphere. bladeProfile.w is the interpolated tip weight.
// Pick one at program assembly. Fine darkens lower branches earlier and
// reduces the amount of compression on the lightest tips.
function shader(fine){
  const gate=fine?".034,.126":".015,.096";
  const chroma=fine?".061,.248":".115,.247";
  const intensity=fine?".081,.343":".177,.408";
  const blue=fine?".079+.153*bright+.128*farFill+.043*down-.069*glow":".103+.176*bright+.114*farFill+.043*down-.091*glow";
  const bias=fine?".971-.067*bright,.995,1.033":".937-.053*bright,.995,1.05";
  const air=fine?".922,1.,1.121":".888,1.,1.125";
  const lower=fine?".059+.099":".067+.122";
  const light=fine?"(.050+.046*bright+.049*(1.-h))":".133*bright";
  return `
vec3 foliageGrade(vec3 rgb,vec3 p,vec3 v,float beam,vec3 sun){
  float green=rgb.g-rgb.b;
  float live=smoothstep(${gate},green)*smoothstep(-.038,.024,rgb.g-rgb.r);
  if(live<=.001)return rgb;

  float d=length(v);
  float y=dot(rgb,vec3(.21,.72,.07));
  float h=smoothstep(.13,.93,bladeProfile.w);
  float bright=smoothstep(${chroma},green)*smoothstep(${intensity},y);
  float farFill=smoothstep(36.,124.,d);
  float rim=smoothstep(.44,.98,dot(v/max(.01,d),sun));
  float glow=rim*rim*h*clamp(beam,0.,1.);
  float down=smoothstep(4.,76.,-v.z);

  // A softer yellow shoulder and blue skylight through the crown.
  // Protect transmitted sunlight along the viewing axis.
  float veil=${blue};
  vec3 base=rgb*vec3(${bias});
  vec3 cool=mix(base,y*vec3(${air}),veil);

  // The cascade no longer shades other trees after 60 m. Approximate
  // occlusion in lower branches without darkening the silhouette uniformly.
  float fill=farFill*(${lower}*(1.-h)+.033*down);
  float shoulder=${light}*(1.-.46*glow);
  float daylight=.66+.34*clamp(beam,0.,1.);
  float gain=1.-daylight*(shoulder+fill);
  return mix(rgb,cool*gain,live);
}
`;
}
export const foliageShader=shader(false);
export const foliageShaderFine=shader(true);
