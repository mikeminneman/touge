// Regional terrain, candidate after the distance pass. ENU metres.
// Footprint from integrations.sky_foliage_flank.survey(). The higher
// frequency layer fades out before reaching the satellite-only side.
export const flankShader=`
vec3 skyFlank(vec3 rgb,vec3 p,vec3 n,float d,vec3 sun){
  if(d<=116.||d>=1430.)return rgb;
  vec2 local=(p.xy-vec2(-280.,-2070.))/vec2(290.,210.);
  float r2=dot(local,local);
  if(r2>=1.)return rgb;
  float amount=(1.-smoothstep(.42,1.,r2))*smoothstep(116.,218.,d)
              *(1.-smoothstep(875.,1430.,d));
  float measured=smoothstep(-270.,-190.,p.x);
  vec2 t=p.xy+p.z*vec2(.26,-.37);
  float group=noise(t/51.6)-.5;
  vec2 q=mat2(.6,.8,-.8,.6)*t+vec2(19.,-25.)*group;
  float canopy=noise(q/13.1)-.5;
  float bough=noise(q/6.7)-.5;
  float lit=max(0.,dot(sun,n));
  // Attenuate fine detail as the incline turns edge-on to the ray.
  float face=smoothstep(.11,.39,abs(dot(n,(p-eye)/d)));
  float value=.105*group+(.041+.057*face)*canopy+.079*face*bough;
  if(measured>.001){
    float tuft=noise(q/3.26)-.5;
    float lightward=noise((q+mat2(.6,.8,-.8,.6)*sun.xy*3.9)/3.26)-.5;
    float relief=.081*tuft+.139*(tuft-lightward);
    value+=measured*face*(1.-smoothstep(595.,965.,d))*relief;
  }
  float depth=smoothstep(180.,1280.,d);
  vec3 leaves=vec3(.158,.225,.179)*(.80+.35*lit);
  leaves+=value*vec3(.95,1.,.81);
  vec3 air=mix(vec3(.48,.55,.66),vec3(.63,.68,.77),depth);
  vec3 colour=mix(leaves,air,.094+.27*depth);
  return mix(rgb,clamp(colour,.055,.68),amount*(.63+.18*measured));
}
`;

// Fixed projection fitted once in local ENU, independent of the moving camera.
// Re-fit the supported extent and aspect together for a different hillside.
// The same entry point permits selecting either source at assembly time.
export const flankShaderFine=`
vec3 skyFlank(vec3 rgb,vec3 p,vec3 n,float d,vec3 sun){
  if(d<=116.||d>=1430.)return rgb;
  vec2 local=(p.xy-vec2(-280.,-2070.))/vec2(290.,210.);
  float r2=dot(local,local);
  if(r2>=1.)return rgb;
  float amount=(1.-smoothstep(.42,1.,r2))*smoothstep(116.,218.,d)
              *(1.-smoothstep(875.,1430.,d));
  float measured=smoothstep(-270.,-190.,p.x);
  vec3 q=p-vec3(92.760,-2511.983,43.318);
  vec3 axis=vec3(-.62440,.76839,-.14038);
  vec3 across=vec3(.77607,.63064,0.);
  vec3 rise=vec3(-.08853,.10895,.99010);
  vec2 plane=vec2(dot(q,across),dot(q,rise))*(600./max(220.,dot(q,axis)));
  mat2 rot=mat2(.6,.8,-.8,.6);
  float group=noise(plane/42.3)-.5;
  vec2 t=rot*plane+vec2(14.,-17.)*group;
  float canopy=noise(t/11.6)-.5;
  float bough=noise((rot*t+vec2(5.,4.)*canopy)/4.8)-.5;
  float value=.082*group+.088*canopy+.125*bough;
  if(measured>.001){
    vec2 dir=rot*vec2(dot(sun,across),dot(sun,rise));
    float tuft=noise(t/2.9)-.5;
    float toward=noise((t+dir*3.1)/2.9)-.5;
    float relief=.071*tuft+.142*(tuft-toward);
    value+=measured*(1.-smoothstep(595.,965.,d))*relief*.69;
  }
  float depth=smoothstep(180.,1280.,d);
  vec3 leaves=vec3(.164,.229,.182)*(.92+.29*max(0.,dot(sun,n)));
  leaves+=value*vec3(.95,1.,.81);
  vec3 air=mix(vec3(.48,.55,.66),vec3(.63,.68,.77),depth);
  vec3 colour=mix(leaves,air,.094+.27*depth);
  return mix(rgb,clamp(colour,.055,.68),amount*(.72+.10*measured));
}
`;
