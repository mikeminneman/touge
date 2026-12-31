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
