// Display colour only, trial side of slot 38 after skyDistance. ENU metres.
// Keep both optional canopy switches. The two smooth windows have separate
// geographic and evidence tests in integrations/sector_f_shelf.py.
export const shelfShader=`
vec3 sectorFShelf(vec3 rgb,vec3 p,vec3 n,float d,vec2 uv,vec3 sun){
  if(d<=72.||d>=1390.)return rgb;
  vec2 t=(p.xy-vec2(2144.,-8664.))/vec2(2016.,1824.);
  if(any(lessThan(t,vec2(0.)))||any(greaterThan(t,vec2(1.))))return rgb;
  // The registered stand straddles the regional/local chart seam.
  // The general BA layer is for regional UVs only.
  vec2 field=uv.x<.5?textureLod(maskAshi,t,0.).ba:vec2(0.);
  vec2 toe=p.xy-vec2(2751.,-8054.);
  toe.x+=.40*toe.y;
  float meadow=1.-smoothstep(.58,1.,length(toe/vec2(24.,62.4)));
  float stand=1.-smoothstep(.57,1.,length((p.xy-vec2(2793.,-7465.))/vec2(109.,162.)));
  float added=max(stand,meadow);
  float cover=max(added,field.x*smoothstep(105.,187.,d));
  cover*=smoothstep(72.,97.,d)*(1.-smoothstep(916.,1390.,d));
  if(cover<=.002)return rgb;

  // A low, straw-coloured apron under the isolated windbreak and a darker
  // adjacent peninsula. Only the archived atlas contributes outside them.
  float forest=field.y;
  if(added>0.)forest=stand>0. ? .90 : 0.;
  float leaf=smoothstep(.06,.70,forest);
  vec2 en=p.xy+vec2(.23,-.21)*p.z;
  float fold=noise(en/41.5)-.5;
  float group=noise((en+fold*9.)/12.8)-.5;
  vec2 q=mat2(.8,-.6,.6,.8)*en+vec2(6.*group,7.*fold);
  vec2 sunward=mat2(.8,-.6,.6,.8)*sun.xy;
  float a=noise(q/4.85);
  float b=noise(q/2.34);
  float fringe=1.-smoothstep(462.,950.,d);
  float blade=fringe*(noise(q/1.19)-.5);
  float mass=.57*a+.43*b+.15*group;
  float clump=smoothstep(.31,.69,mass+.18*blade);
  float slope=mass-(.57*noise((q+sunward*3.1)/4.85)+.43*noise((q+sunward*2.0)/2.34)+.15*group);
  float light=max(0.,dot(n,sun));
  float broad=.087*fold+.086*group;
  float relief=.085*(clump-.5)+.186*slope+.056*blade;
  float sunlit=.035*max(0.,clump+.52*slope-.59)*light;
  float fine=1.-.52*smoothstep(610.,1140.,d);
  float delta=broad+mix(.36,1.,leaf)*fine*relief;
  vec3 low=mix(vec3(.292,.310,.171),vec3(.304,.318,.193),meadow);
  vec3 tone=mix(low,vec3(.151,.217,.171),leaf);
  tone*=.83+.25*light;
  tone+=delta*vec3(.96,1.,.74)+sunlit*vec3(1.4,1.,.45);
  tone=mix(tone,vec3(.493,.564,.677),.045+.224*smoothstep(305.,1360.,d));
  float k=mix(.61,.81,added);
  return mix(rgb,clamp(tone,.052,.66),cover*k);
}
`;
