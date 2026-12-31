// Preview only. V7 authored, flattened skirt and cut straw cards, before any
// optional blade pass. Position is model space in metres. No depth texture.
export const featherVertex=`
uniform highp int featherMode;
out highp vec4 featherLocal;
void featherRoot(vec3 pos,vec4 size,int model,bool extra){
  featherLocal=vec4(0.);
  if(featherMode==0||extra||size.w<=0.||(model!=26&&model!=28))return;
  float flatness=1.-smoothstep(.46,1.01,size.z);
  if(flatness>0.)
    featherLocal=vec4(pos.xy,pos.z*size.z,model==28?-flatness:flatness);
}
`;

export const featherFragment=`
uniform highp int featherMode;
in highp vec4 featherLocal;
// Use the authored rest shape at every LOD and for shadow casting. The
// same irregular edge survives camera motion and wind without screen noise.
float featherAlpha(float opacity,vec2 tile,vec3 world){
  float strength=abs(featherLocal.w);
  if(featherMode!=2||strength<=0.)return opacity;
  vec2 p=featherLocal.xy;
  vec2 st=fract(tile*2.);
  float perimeter=length(p);
  float fleck=.047*sin(dot(p,vec2(43.,-27.)))+.026*sin(dot(p,vec2(19.,61.)));
  float curl=.075*smoothstep(.19,.48,abs(st.x-.5))+.052*(1.-st.y);
  float fade=strength*smoothstep(.176,.548,perimeter+fleck+curl);
  // Clamp inside the renderer's original coverage ramp. No transparent
  // texel is filled and samples retained in a depth pass can only shrink.
  return fade<=0.?opacity:min(opacity,.265-.220*fade);
}

// The soil estimate follows illumination. Keep the existing fibres and
// shine visible through the treatment, especially at upright tips.
vec3 featherColour(vec3 rgb,float light,vec2 tile,vec3 world){
  float strength=abs(featherLocal.w);
  if(featherMode==0||strength<=0.)return rgb;
  float margin=smoothstep(.07,.445,length(featherLocal.xy));
  float top=smoothstep(.018,.115,featherLocal.z);
  float dryness=featherLocal.w<0.?1.:0.;
  vec3 soil=mix(vec3(.359,.329,.207),vec3(.402,.340,.224),dryness);
  soil*=mix(vec3(.62,.681,.75),vec3(1.),clamp(light,0.,1.));
  float fibre=clamp(dot(rgb,vec3(.21,.72,.07))-.215,-.12,.14);
  float press=strength*(.54+.36*margin)*(1.-.42*top);
  return mix(rgb,soil+.34*fibre,press);
}
`;
