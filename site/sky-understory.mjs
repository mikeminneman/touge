// Near-field material response for authored leaves and grass. In the viewer
// this is evaluated after transmission, before the air path. All weather
// terms use the same exposure as the road. No alpha or geometry effects.

// Both trials share the same weather envelope, solar gate and silhouette.
// On short ground cover a tip can sit far below the protective height.
function response(variant){
  const main=variant?"understoryFine":"understory";
  const film=variant?"leafFilmFine":"leafFilm";
  const p=variant?
    {height:".52",tip:".07,.47",base:".068",lift:".056",dark:".041",sky:".024+.074"}:
    {height:".79",tip:".18,.80",base:".102",lift:".048",dark:".069",sky:".013+.049"};
  return `
float ${film}(float direct){
  if(cycling()){
    // Exposed tips drain rapidly, but a smaller film survives into the
    // bright break. Sheltered leaves dry slightly more slowly in this model.
    float damp=cycleWeather.w;
    float hold=.06*(1.-direct)*damp*(1.-cycleWeather.y);
    return .10*cycleWeather.y+.33*cycleWeather.z+.57*damp+hold;
  }
  return weatherMode==3?1.:weatherMode==1?.37:0.;
}

vec3 ${main}(vec3 rgb,vec3 v,float direct,float wrinkle,bool fine){
  float d2=dot(v,v);
  if(d2>=625.)return rgb;
  float weightNear=1.-smoothstep(100.,625.,d2);
  float height=smoothstep(.035,${p.height},bladeProfile.w);
  float tip=smoothstep(${p.tip},bladeProfile.w);
  float recess=(1.-height)*(1.-height);
  float openSky=.64+.36*direct;
  float wet=${film}(direct);
  // A soft contact gradient keeps low clusters grounded. Raised blades
  // receive a small amount of cool light even in directional shade.
  float base=1.-${p.base}*recess+${p.lift}*height-${p.dark}*wet;
  vec3 result=rgb*base+vec3(.004,.008,.013)*height*(1.-direct);
  if(wet>0.){
    // The rounded clump profile avoids showing crossed support planes.
    // Reuse the filtered fold already read for these leaves. Very fine
    // extra blades have no normal map and need a wider, softer highlight.
    float rib=clamp(wrinkle,-1.,1.)*(1.-smoothstep(36.,324.,d2));
    vec2 side=.84*bladeProfile.xy+rib*vec2(.31,-.23);
    vec3 N=normalize(vec3(side,.58+.32*height));
    vec3 V=v*inversesqrt(max(.0001,d2));
    vec3 R=reflect(V,N);
    float sky=clamp(.14+.86*R.z,0.,1.);
    float wetTips=wet*tip*(fine?.84:1.);
    float catchLight=max(0.,dot(R,foliageSun));
    float lobe=catchLight*catchLight;
    lobe*=lobe;
    lobe*=lobe;
    if(!fine)lobe*=lobe;
    // Real visibility gates direct sunlight. The overcast ambient floor
    // used for leaf transmission cannot create sun glints under a canopy.
    float beam=weatherMode==3?1.-.94*cloudCover():1.;
    float sun=.124*direct*beam*lobe;
    float veil=(${p.sky}*sky)*openSky;
    result+=wetTips*(veil*vec3(.78,.91,1.)+sun*vec3(1.,.947,.817));
  }
  return mix(rgb,result,weightNear);
}
`;
}

export const understoryGLSL=`
uniform bool understoryStudy;
${response(false)}`;
export const understoryFine=response(true);
