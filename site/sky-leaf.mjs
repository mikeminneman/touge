// Display-space study. Use a continuous crown normal instead of the normal
// of each crossed card, which would reveal the support planes in sunlight.
// No change to opacity, geometry, shadow casters, depth or LOD.
export const leafVertex=`
out vec4 bladeProfile;
void growthProfile(vec3 offset,float radius,float height,bool tree,float variation){
  float t=clamp(offset.z/max(.045,height),0.,1.);
  vec2 branch=offset.xy/max(.04,radius);
  float bend=tree?2.6*(t-.59):.15+.72*t;
  vec3 shell=vec3(branch,bend);
  bladeProfile=vec4(shell,t*(.84+.16*variation));
}
`;

export const leafFragment=`
in vec4 bladeProfile;
uniform bool scatterLeaves;
uniform vec3 foliageSun;
vec3 transmitted(vec3 albedo,vec3 viewRay,float beam,float wrinkle){
  vec3 side=bladeProfile.xyz;
  float h=smoothstep(.04,.94,bladeProfile.w);
  float exposure=dot(side,foliageSun)*inversesqrt(max(.14,dot(side,side)));
  // Broad wrap for the interrupted leaf masses. Dry bases and shaded
  // interiors take sky fill. The beam and transmission both need light.
  float face=clamp(.55+.52*exposure+.14*wrinkle,0.,1.);
  float align=max(0.,dot(viewRay,foliageSun));
  float rim=align*align;
  float hot=rim*rim;
  float low=1.-smoothstep(.40,.78,foliageSun.z);
  float thin=smoothstep(.015,.18,albedo.g-albedo.b);
  vec3 ambient=mix(vec3(.48,.587,.714),vec3(.607,.707,.796),h);
  vec3 sun=mix(vec3(.54,.46,.33),vec3(.70,.452,.20),low);
  vec3 diffuse=sun*(.11+.84*face)*(.74+.34*h);
  vec3 through=vec3(.32,.307,.092)*(.16+.84*thin)*(.25+.75*h)*(.21+hot);
  return albedo*(ambient+beam*(diffuse+through));
}
`;
