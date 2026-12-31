// Optional display-space landscape pass. Inject after noise in groundFragment.
// Caller limits this to the candidate side of the existing slot 38 draw.
// All axes are local ENU in metres. Lighting follows the caller's lightAxis.
export const distanceShader=`
vec3 skyDistance(vec3 original,vec3 source,vec3 pt,vec3 normal,float d,vec2 chart,vec3 axis){
  if(!clearRidge||d<=585.)return original;
  const vec3 weights=vec3(.21,.72,.07);
  float y=dot(source,weights);
  float z=pt.z-eye.z;
  float direct=max(0.,dot(normal,axis));
  float side=clamp(direct-axis.z,-.48,.34);
  float farMountain=smoothstep(5100.,13800.,d);
  float high=smoothstep(80.,1850.,z);
  float valley=(1.-smoothstep(-380.,140.,z))*smoothstep(2200.,8200.,d);

  // Keep the existing regional colours and bright settlement pattern.
  // A broad moving viewpoint sees the same lit folds from either direction.
  vec3 land=mix(source,vec3(y)*vec3(.925,1.01,1.07),.46);
  float standMask=0.;
  float detail=0.;
  if(woodland&&chart.x<.5&&d>950.&&d<5000.){
    vec2 t=(pt.xy-vec2(1600.,-8000.))/vec2(6720.,6080.);
    if(all(greaterThanEqual(t,vec2(0.)))&&all(lessThanEqual(t,vec2(1.)))){
      vec2 woods=textureLod(maskAshi,t,0.).rg;
      float slope=length(normal.xy);
      standMask=woods.r*smoothstep(.043,.18,slope)*(1.-smoothstep(.72,.88,slope))
         *smoothstep(950.,1570.,d)*(1.-smoothstep(4150.,5000.,d))
         *(1.-smoothstep(270.,448.,pt.z))*(1.-smoothstep(.31,.42,y));
      if(standMask>.001){
        vec2 p=pt.xy+pt.z*vec2(.47,-.33);
        float group=noise(p/73.)-.5;
        float crown=noise(p/19.1)-.5;
        float spray=(noise(p/10.4)-.5)*(1.-smoothstep(2250.,4270.,d));
        detail=clamp(.124*(woods.g-.502)+.116*group+.107*crown+.088*spray,-.085,.093);
        float rim=max(0.,crown-(noise((p+axis.xy*14.)/19.1)-.5)-.024);
        float gleam=rim*(.107+.154*direct)*(1.-smoothstep(3000.,5300.,d));
        vec3 leaves=vec3(.138,.211,.149)+(.59*(y-.237)+detail)*vec3(.93,1.,.77);
        leaves+=gleam*vec3(1.12,1.05,.60);
        land=mix(land,leaves,standMask*.90);
      }
    }
  }

  // Sunlit facets and broad, world-stationary breaks in cloud light.
  float pool=noise(pt.xy/983.)-.5;
  float local=clamp(.324*side+.165*pool+castFold(pt,d,side),-.102,.145);
  land+=vec3(.99,.95,.80)*local+max(local,0.)*vec3(.21,.13,-.11);
  land=mix(land,vec3(.220,.238,.317)+.51*(y-.25)+.61*local,.76*farMountain);

  // A bounded optical depth avoids losing the cone in an opaque horizon.
  // Thinner high paths, a cooler elevated ridge and dustier low valleys.
  float path=.000183*d/(1.+d*.000122)+.158*smoothstep(1990.,4360.,d);
  float haze=1.-exp(-path*(1.+.15*valley-.56*high));
  vec3 air=mix(vec3(.588,.710,.860),vec3(.716,.794,.937),smoothstep(1300.,4700.,d));
  air+=vec3(.048,.005,-.029)*valley;
  air+=vec3(-.101,-.072,-.041)*high;
  vec3 lit=mix(land,air,haze);

  // Preserve the authored snow line. Never infer snow from elevation alone.
  float cap=high*smoothstep(.45,.72,y);
  vec3 snow=vec3(.618,.694,.813)+vec3(.76,.59,.33)*clamp(side-.055,-.177,.146)
           +vec3(.42,.40,.28)*(y-.74);
  lit=mix(lit,snow,cap);
  float strength=.89*smoothstep(585.,1420.,d);
  return clamp(mix(original,lit,strength),0.,1.);
}
vec3 skyDistance(vec3 original,vec3 source,vec3 pt,vec3 normal,float d,vec2 chart){
  return skyDistance(original,source,pt,normal,d,chart,lightAxis);
}
`;
