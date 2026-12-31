// Light within Hakone bamboo and the low woody hedge, in the existing
// per-root rest space. Leave the actual leaves, their opacity and silhouettes
// unchanged, including on the rows kept for views over the top of the stand.
export const brushVertex=`
flat out highp vec3 brushAxis;
void brushRoot(bool shrub,float seed,int model) {
  brushAxis=vec3(0.);
  if(!shrub || (model!=24 && model!=25))return;
  float a=6.2831853*fract(3.827*seed);
  brushAxis=vec3(cos(a),sin(a),(model==24?1.:-1.)*(.4+.6*seed));
}
`;

export const brushFragment=`
flat in highp vec3 brushAxis;
uniform bool brushStudy;
vec3 lightBrush(vec3 rgb,vec3 viewRay,float sun,float rib) {
  float d2=dot(viewRay,viewRay);
  if(brushAxis.z==0. || d2>=9216.)return rgb;
  // Follow the clump through wind bends and across all three LODs. The
  // broken shade on the secondary shoots crosses the UV seams of the cards.
  float h=clamp(bladeProfile.w,0.,1.);
  vec2 b=bladeProfile.xy;
  vec2 local=vec2(dot(b,brushAxis.xy),dot(b,vec2(-brushAxis.y,brushAxis.x)));
  float bamboo=step(0.,brushAxis.z);
  float phase=10.3*abs(brushAxis.z);
  float crown=h*(1.65-.39*bamboo);
  vec3 p=vec3(local-vec2(.25,-.09)*h,crown);
  vec3 lobes=sin(vec3(dot(vec3(3.9,2.7,-2.3),p)+phase,
                       dot(vec3(-1.7,6.1,3.5),p)-phase*.73,
                       dot(vec3(7.1,-3.8,5.8),p)+phase*.29));
  float fine=1.-smoothstep(196.,2025.,d2);
  float shade=dot(lobes,vec3(.50,.33,.17))+.1*fine*clamp(rib,-1.,1.);
  float light=smoothstep(-.60,.49,shade+.32*local.x);
  float leader=smoothstep(.18,.82,h+.28*local.x-.13*local.y);
  float base=smoothstep(.07,.62,h+.11*shade);
  float openness=.13+.60*light+.27*leader;
  float direct=clamp(sun,0.,1.);
  float gain=mix(.70-.02*bamboo,1.116+.048*direct,openness);
  vec3 tint=mix(vec3(.94,.97,1.115),vec3(.995,1.,.987),openness);
  vec3 col=rgb*tint*gain*(.935+.065*base);
  col+=vec3(.006,.011,.015)*(1.-openness);
  return mix(rgb,col,1.-smoothstep(2304.,9216.,d2));
}
`;
