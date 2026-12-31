// Inject into skyFragment after the stock sky noise functions.
// Caller binds cloudMap in sky pass only, controls divider and selects sun.
export const cloudShader=`
vec3 skyCloud(vec3 original,vec3 direction,int mode){
  vec3 d=normalize(direction);
  if(d.z<=.083)return original;
  // Compass bearing clockwise from local north. Repeat longitude only.
  float u=dot(d.xy,d.xy)>1.e-10?atan(d.x,d.y)*.159154943092:0.;
  float v=asin(clamp(d.z,0.,1.))*.636619772368;
  vec4 cloud=textureLod(cloudMap,vec2(u,v),0.);
  // July stores illumination and the original coverage as a two-channel map.
  if(mode==3){cloud=cloud.rrrg;mode=2;}
  float a=cloud.a;
  float l=mode==2?cloud.b:(mode==1?cloud.g:cloud.r);
  l=clamp(l/max(.004,a),0.,1.);
  vec3 dark=mode==2?vec3(.526,.562,.651):vec3(.507,.577,.681);
  vec3 white=mode==2?vec3(.987,.942,.854):vec3(.987,.977,.958);
  vec3 lit=mix(dark,white,.87*pow(smoothstep(0.,.91,l),.71)+.13*l);
  lit+=.078*(1.-a)*vec3(.87,.93,.98);
  lit=min(lit,vec3(.985,.982,.960));
  float weight=mix(a,smoothstep(.07,.96,a),.52)*smoothstep(.083,.248,d.z);
  return mix(original,lit,weight);
}
`;
