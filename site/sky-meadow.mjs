// Local dry/fresh transitions on the existing authored stems. No new
// geometry, coverage, textures, camera-dependent phase or growth claims.
export const meadowVertex=`
uniform bool meadowStudy;
out highp vec4 meadowBand;
float meadowArea(vec2 p){
  // Generous world-space reserves around the active Nagao, central crest
  // and final ledge trials. Neighbouring photographs overlap on purpose.
  float north=smoothstep(700.,780.,-p.y)*(1.-smoothstep(2700.,2800.,-p.y));
  float bench=smoothstep(3100.,3168.,p.x)*(1.-smoothstep(3420.,3500.,p.x));
  return north+smoothstep(4750.,4830.,-p.y)*(1.-bench);
}
void meadowRoot(vec4 root,vec3 stem,vec4 size,vec4 type,bool authored){
  meadowBand=vec4(0.);
  if(!meadowStudy||!authored||size.w<=0.||type.z>=1.5)return;
  int model=int(type.y+.5);
  if((model>7&&model<24)||model>28)return;
  float blend=meadowArea(root.xy);
  if(blend<=0.)return;
  // Incommensurate wavelengths across and along the ridge. Shared root
  // terms survive wind and changes of LOD. The small term follows each
  // original leaf at rest, including extra blades on the same stem.
  vec2 p=root.xy;
  vec3 wave=sin(vec3(dot(p,vec2(.129,.174)),dot(p,vec2(.67,-.253)),
                     dot(p,vec2(1.593,1.142))));
  float drift=dot(wave,vec3(.54,.32,.14));
  float leaf=sin(dot(stem,vec3(8.42,-5.37,1.72))+6.28*root.w);
  float join=.14*(root.w-.5)+.086*leaf;
  float rise=stem.z*size.z;
  bool hedge=model==24||model==25;
  float height=max(.08,type.x);
  float tip=smoothstep(.014,hedge?.88*height:.79*height,rise);
  float age=.37+.56*drift+join;
  // Low skirt, straw and cut margins carry more dry growth. Keep leafy
  // mats greener. Never infer a mowing boundary from the camera location.
  if(model==28)age+=.30;
  if(model==26||model==2||model==0)age+=.24*(1.-smoothstep(.08,.47,height));
  if(model==27)age-=.16;
  float richness=.55*wave.y-.32*wave.z+.13*leaf;
  meadowBand=vec4(hedge?-blend:blend,clamp(age,0.,1.),richness,tip);
}
// The low cards already take the underlying soil tone at their margins.
// Retain a buff centre without outlining an entire fan in orange. Give
// young shoots within a dry clump a greener tip. Preserve the tall hedge.
void meadowRootSoft(vec4 root,vec3 stem,vec4 size,vec4 type,bool authored){
  meadowRoot(root,stem,size,type,authored);
  if(meadowBand.x<=0.)return;
  int model=int(type.y+.5);
  float tip=meadowBand.w;
  bool shortMat=model==26||model==28;
  float pressed=shortMat?1.-smoothstep(.46,1.01,size.z):0.;
  float rim=smoothstep(.07,.445,length(stem.xy));
  float group=smoothstep(.34,.74,root.w+.21*meadowBand.z);
  float green=group*tip*(model==28?.24:.58);
  float body=shortMat?.73:model==27?.83:.94;
  meadowBand.x*=body*(1.-pressed*(.28+.48*rim));
  meadowBand.y=mix(meadowBand.y,.418,pressed*.53)*(1.-green);
  meadowBand.z*=.84-.42*pressed;
}
`;

export const meadowFragment=`
in highp vec4 meadowBand;
vec3 meadowColour(vec3 rgb,float light,vec2 tile){
  if(meadowBand.x==0.)return rgb;
  bool hedge=meadowBand.x<0.;
  float age=meadowBand.y,richness=meadowBand.z,tip=meadowBand.w;
  float y=dot(rgb,vec3(.213,.715,.072));
  float strength=abs(meadowBand.x)*smoothstep(.018,.117,y);
  float lit=clamp(light,0.,1.);
  // Preserve bright silver flowers and sunlit highlights without washing
  // out canopy shade. Avoid mixing the low leaf colour into an entire card.
  float warm=smoothstep(.11,.38,rgb.r-rgb.b);
  float pale=smoothstep(.44,.78,y)*(1.-smoothstep(.03,.19,rgb.g-rgb.b));
  strength*=1.-.86*pale;
  float fibre=.025*sin(dot(tile,vec2(74.3,41.7)));
  float weight=.53+.47*tip;
  vec3 gain;
  if(hedge){
    // Repeated lemon crowns are most obvious on the tall coppice.
    vec3 cool=vec3(.79,.89,1.19);
    vec3 mature=vec3(1.03,.942,.896);
    gain=mix(cool,mature,age)*(.96+.116*richness+fibre);
    gain*=1.-.12*warm*tip*lit;
  }else{
    vec3 fresh=vec3(.948,1.004,1.135);
    vec3 dry=vec3(1.39,1.075,1.106);
    gain=mix(fresh,dry,age)*(.983+.119*richness+fibre);
    gain*=1.+.088*age*(1.-warm);
  }
  vec3 delta=rgb*(gain-1.);
  // No emissive lift at the root and no extra direct light term.
  return rgb+strength*weight*clamp(delta,vec3(-.108),vec3(.106));
}
`;
