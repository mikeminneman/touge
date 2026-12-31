// Trial only, regional landscape (slot 38) between sectorFShelf and weather.
// Existing unit 10 is rebound for this draw. No new sampler or mesh.
export const reliefShader=`
float reliefPair(vec2 q,vec2 r,float t){
  return (mix(noise(r),noise(q),t)-.5)*(1.+.9*t*(1.-t));
}
vec3 skyRelief(vec3 rgb,vec3 p,vec3 n,float d,vec2 uv,vec3 sun){
  if(d<=255.||d>=4150.||p.z>=390.||uv.x>=.5)return rgb;
  vec2 xy=(p.xy-vec2(-5760.,-11920.))/15360.;
  if(any(lessThanEqual(xy,vec2(0.)))||any(greaterThanEqual(xy,vec2(1.))))return rgb;
  vec2 evidence=textureLod(cutfaceTex,xy,0.).rg;
  if(evidence.r<=.001)return rgb;
  float meadow=clamp(evidence.g/evidence.r,0.,1.);
  // Two upright projections keep colour groups legible when the surface
  // recedes at grazing angles. Only their blend follows the viewing axis.
  vec3 delta=(p-eye)/d;
  vec2 sq=delta.xy*delta.xy;
  vec2 fourth=sq*sq;
  float t=fourth.x/max(.001,fourth.x+fourth.y);
  mat2 axis=mat2(.8,-.6,.6,.8);
  vec2 q=axis*(p.yz+p.x*vec2(.075,.08));
  vec2 r=axis*(p.xz-p.y*vec2(.073,.09));
  float fold=reliefPair(q/36.4,r/36.4,t);
  q+=fold*vec2(11.,-15.);
  r+=fold*vec2(-16.,10.);
  float group=reliefPair(q/11.7,r/11.7,t);
  float detail=.062*fold+.079*group*(1.-smoothstep(1830.,3980.,d));
  float fine=0.;
  if(d<2590.){
    float incidence=smoothstep(.04,.23,abs(dot(n,delta)));
    fine=noise((p.xy+p.z*vec2(-.55,.65))/7.35+vec2(group,fold)*1.19)-.5;
    fine*=.38+.62*incidence;
    if(d<1620.){
      float tip=mix(noise((r+vec2(group,fold)*5.8)/3.25),
                    noise((q+vec2(fold,group)*5.8)/3.25),t)-.5;
      detail+=(.054*reliefPair(q/4.85,r/4.85,t)+.132*fine+.12*tip)
             *(1.-smoothstep(585.,1620.,d));
    }
  }
  detail*=.79+.33*(1.-smoothstep(.15,.84,meadow));
  float base=dot(rgb,vec3(.21,.72,.07));
  float haze=smoothstep(725.,3250.,d);
  float level=.046*(max(0.,dot(n,sun))-.8)+(.275+.107*meadow+.101*haze-base)*.41;
  vec3 tint=mix(vec3(-.008,.041,.004),vec3(.045,.057,-.062),meadow);
  vec3 change=tint*(1.-.79*haze)+level+detail*vec3(.95,1.,.83)
             +.068*fine*(1.-smoothstep(855.,2590.,d));
  float k=smoothstep(255.,465.,d)*(1.-smoothstep(2020.,4150.,d))
         *(1.-smoothstep(235.,390.,p.z))*.88*sqrt(evidence.r);
  return clamp(rgb+change*k,0.,1.);
}
`;

// Fine uses continuous world-space volumes. Both variants read one map and
// leave the depth, coverage and position of every vertex alone.
export const reliefShaderFine=`
float reliefVolume(vec3 p){
  float h=floor(p.z);
  vec2 offset=vec2(123.75,37.25);
  vec2 span=vec2(991.,1031.);
  float lo=noise(p.xy+mod(offset*h,span));
  float hi=noise(p.xy+mod(offset*(h+1.),span));
  return mix(lo,hi,smoothstep(0.,1.,p.z-h))-.5;
}
vec3 skyReliefFine(vec3 rgb,vec3 p,vec3 n,float d,vec2 uv,vec3 sun){
  if(d<=255.||d>=4150.||p.z>=390.||uv.x>=.5)return rgb;
  vec2 xy=(p.xy-vec2(-5760.,-11920.))/15360.;
  if(any(lessThanEqual(xy,vec2(0.)))||any(greaterThanEqual(xy,vec2(1.))))return rgb;
  vec2 evidence=textureLod(cutfaceTex,xy,0.).rg;
  if(evidence.r<=.001)return rgb;
  float meadow=clamp(evidence.g/evidence.r,0.,1.);
  float face=smoothstep(.045,.36,abs(dot(n,(p-eye)/d)));
  float sunlit=max(0.,dot(n,sun));
  vec3 a=vec3(.8*p.x+.6*p.y,.8*p.y-.6*p.x,p.z*1.36);
  vec3 b=vec3(.6*a.x-.8*a.z,.8*a.x+.6*a.z,a.y);
  float fold=reliefVolume(b/46.);
  float group=reliefVolume((a+fold*vec3(-7.,10.,-5.))/9.8);
  float edge=0.,tip=0.;
  if(d<1810.){
    edge=reliefVolume((b+vec3(group,fold,-group)*3.2)/4.15);
    if(d<995.){
      tip=reliefVolume((a.zyx+vec3(group,-edge,fold)*1.95)/2.05);
      tip*=1.-smoothstep(435.,995.,d);
    }
    edge*=1.-smoothstep(810.,1810.,d);
  }
  group*=1.-smoothstep(1820.,3720.,d);
  float detail=.085*fold+.099*group+(.077+.027*face)*edge+.097*tip;
  detail+=.018*(smoothstep(-.18,.35,group+.56*edge)-.36)*sunlit;
  detail*=(.85+.22*smoothstep(.19,.84,meadow))*(.63+.37*face);
  float haze=smoothstep(725.,3250.,d);
  float base=dot(rgb,vec3(.21,.72,.07));
  float level=.04*(sunlit-.8)+(.276+.107*meadow+.101*haze-base)*.397;
  vec3 tint=mix(vec3(.006,.041,.001),vec3(.045,.057,-.062),meadow);
  vec3 change=tint*(1.-.79*haze)+level+detail*vec3(.95,1.,.83);
  float k=smoothstep(255.,465.,d)*(1.-smoothstep(2020.,4150.,d))
         *(1.-smoothstep(235.,390.,p.z))*.88*pow(evidence.r,.625);
  return clamp(rgb+change*k,0.,1.);
}
`;
