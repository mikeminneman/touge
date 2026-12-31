// Local material response for mixed earth and the grass verge. All lengths
// are ENU metres. The shader receives h(vec2) from art-pass-shaders.mjs.
// No additional textures, time, displacement, growth or silhouette.
export const soilShader=`
// C2 value and its analytic derivatives in cell coordinates. The gradient
// and colour use the same samples so rounded grains have a lit and a dull side.
vec3 soilCell(vec2 p){
  vec2 i=floor(p),q=fract(p);
  vec2 t=q*q*q*(q*(6.*q-15.)+10.);
  vec2 g=30.*q*q*(1.-q)*(1.-q);
  float a=h(i),b=h(i+vec2(1.,0.)),c=h(i+vec2(0.,1.)),d=h(i+1.);
  float lo=mix(a,b,t.x),hi=mix(c,d,t.x);
  return vec3(mix(lo,hi,t.y)-.5,mix(b-a,d-c,t.y)*g.x,(hi-lo)*g.y);
}

// Each octave uses a different fixed pair of world-space axes. Filter over
// the pixel projected onto that pair, including the vertical part on cuts.
// A second sample along the longest axis preserves more grain at grazing
// angles. The band decays to zero before either spacing is unresolved.
vec4 soilBand(vec3 pos,vec3 dx,vec3 dy,vec3 u,vec3 v,float rate){
  vec2 a=vec2(dot(dx,u),dot(dx,v))*rate;
  vec2 b=vec2(dot(dy,u),dot(dy,v))*rate;
  float xx=dot(a,a),yy=dot(b,b),xy=dot(a,b);
  float disc=length(vec2(xx-yy,2.*xy));
  float major=sqrt(max(0.,.5*(xx+yy+disc)));
  float minor=sqrt(max(0.,.5*(xx+yy-disc)));
  float fade=(1.-smoothstep(.39,.88,minor))*(1.-smoothstep(.55,1.34,major));
  if(fade<=0.)return vec4(0.);
  vec2 p=vec2(dot(pos,u),dot(pos,v))*rate;
  vec3 s;
  if(major>.32){
    // Principal direction in the projection plane, independent of roll.
    vec2 w=vec2(a.x*a.x+b.x*b.x-a.y*a.y-b.y*b.y,2.*(a.x*a.y+b.x*b.y));
    // Half-angle without trigonometry. Both directions are equivalent.
    float c=clamp(w.x/max(1e-8,disc),-1.,1.);
    vec2 axis=sqrt(.5*vec2(1.+c,1.-c));
    if(w.y<0.)axis.y=-axis.y;
    vec2 r=axis*(.25*major*smoothstep(.32,.75,major)*smoothstep(.0,.19,major-minor));
    s=.5*(soilCell(p-r)+soilCell(p+r));
  }else s=soilCell(p);
  return fade*vec4(s.x,u*s.y+v*s.z);
}

vec3 soilDetail(vec3 rgb,vec3 xyz,vec3 norm,vec4 shares,int face,vec3 sun,float dist,mat2 pixelStep,vec2 dz){
  if((face!=1&&face!=12)||dist>=38.)return rgb;
  float earth=(1.-smoothstep(.29,.68,shares.a))*smoothstep(.20,.47,norm.z);
  if(earth<=0.)return rgb;
  vec3 dx=vec3(pixelStep[0],dz.x),dy=vec3(pixelStep[1],dz.y);
  // Small cohesive patches, crumbs, then fine grit. Fixed wavelengths in
  // metres, irrespective of the mesh split or neighbouring material ID.
  vec4 cluster=soilBand(xyz,dx,dy,vec3(.8,.6,0.),vec3(-.576,.768,.28),1.93);
  vec4 crumb=soilBand(xyz,dx,dy,vec3(-.6,.8,0.),vec3(.64,.48,.6),6.71);
  vec4 grit=soilBand(xyz,dx,dy,vec3(.96,-.28,0.),vec3(.224,.768,-.6),17.17);
  vec4 fine=soilBand(xyz,dx,dy,vec3(.28,.96,0.),vec3(-.9216,.2688,.28),41.9);
  float pack=.66+.50*smoothstep(-.26,.33,cluster.x+.24*crumb.x);
  float material=.76+.24*shares.r-.08*shares.g;
  float strength=earth*material*(1.-smoothstep(20.,38.,dist));
  float grain=.118*cluster.x+.172*crumb.x+pack*(.186*grit.x+.148*fine.x);
  vec3 slope=.032*cluster.yzw+.067*crumb.yzw+pack*(.093*grit.yzw+.085*fine.yzw);
  // Project the world gradient onto the actual shading tangent plane.
  // A bounded diffuse ratio changes only the material response. The caller
  // keeps the original normal for weather, shadow bias and subsequent effects.
  slope-=norm*dot(norm,slope);
  slope*=min(1.,.24/max(1e-6,length(slope)));
  float before=max(0.,dot(norm,sun));
  float after=max(0.,dot(normalize(norm-slope),sun));
  float relief=.42*(after-before)/(.61+.42*before);
  return rgb*(1.+strength*clamp(grain+relief,-.195,.195));
}
`;
