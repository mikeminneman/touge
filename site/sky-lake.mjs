// Ashi only, local ENU metres. The caller owns the slot 21 gate, Deep Blue,
// divider, unit sun direction and the later weather and atmospheric passes.
export const lakeShader=`
// Approximate three reflected horizons in parallel. At horizontal distance
// t along the ray, each ridge rises to h - k*|center - p - t*bearing|².
// Subtract slope*t, maximize over t >= 0, then soften by range. No march.
vec3 ashiMargin(vec2 p,vec2 bearing,float slope,vec3 east,vec3 north,vec3 h,vec3 radius){
  vec3 dx=east-p.x,dy=north-p.y;
  vec3 k=h/(radius*radius);
  vec3 t=max(vec3(0.),dx*bearing.x+dy*bearing.y-.5*slope/k);
  vec3 above=h-k*(dx*dx+dy*dy-t*t);
  return above/(t+780.);
}
float ashiBand(vec2 p,vec2 direction,float stretch,vec2 scale){
  float footprint=stretch*length(direction/scale);
  return (noise(p/scale)-.5)*(1.-smoothstep(.40,1.30,footprint));
}
vec3 skyLake(vec3 base,vec3 pt,float d,vec3 axis){
  vec3 v=(pt-eye)/max(.12,d);
  float mu=clamp(-v.z,0.,1.);
  float horizontal=max(length(v.xy),.001);
  vec2 bearing=v.xy/horizontal;
  float slope=mu/horizontal;
  // Heights above the 723 m lake. Rounded groups from the registered
  // vista, including the low southern spur. Radii are artistic estimates.
  vec3 north=ashiMargin(pt.xy,bearing,slope,vec3(4300.,4725.,6275.),
    vec3(-2825.,-3725.,-4900.),vec3(705.,630.,370.),vec3(1840.,1260.,1140.));
  vec3 south=ashiMargin(pt.xy,bearing,slope,vec3(6850.,5800.,3800.),
    vec3(-5675.,-7000.,-7425.),vec3(335.,220.,40.),vec3(520.,910.,150.));
  vec3 ridge=max(north,south);
  float margin=max(max(ridge.x,ridge.y),ridge.z);

  mat2 windBasis=mat2(.8,-.6,.6,.8);
  vec2 p=windBasis*pt.xy;
  vec2 dir=windBasis*v.xy;
  float gust=noise(p/vec2(365.,225.))-.5;
  p.y+=18.*gust;
  float stretch=.00158*d/max(.02,mu);
  float wave=ashiBand(p,dir,stretch,vec2(108.,23.));
  float ripple=ashiBand(p,dir,stretch,vec2(34.,11.));
  float fleck=ashiBand(p,dir,stretch,vec2(11.,26.));
  float rough=.35*wave+.44*ripple+.56*fleck;
  float sky=1.-smoothstep(-.056,.056,margin-.011*gust-.030*rough);
  vec3 shore=mix(vec3(.116,.178,.246),vec3(.25,.35,.437),smoothstep(.022,.19,mu+.024*gust));
  vec3 cloud=mix(vec3(.47,.60,.72),vec3(.665,.747,.802),smoothstep(-.35,.35,gust));
  vec3 env=mix(shore,cloud,.37*sky);
  float fresnel=.02+.98*pow(1.-mu,5.);
  vec3 lit=mix(base,env,.21+.32*fresnel);
  float delta=.034*gust+.080*rough;
  float glint=pow(max(0.,dot(vec3(v.xy,mu),axis)),12.);
  lit+=delta*vec3(.85,1.,1.02)+glint*(.084+.045*rough)*vec3(1.,.89,.72);
  return clamp(lit,0.,1.);
}
`;
