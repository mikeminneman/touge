// The two roof footprints derive from routes/skyline.toll-survey.json.
// Local ENU metres. Axis within each footprint points along the surveyed
// roof, including its yaw relative to the road. The buffer at each edge
// allows windblown rain under an eave. No new coverage outside the masks.
export const apronRoofs=Object.freeze([
  Object.freeze([89.16434283,-436.30110212,.5493997932,-.8355595770,7.7728165,8.6753915]),
  Object.freeze([2985.82486381,-8095.74130953,.5272697520,-.8496979503,3.9027485,8.570666])
]);

function roof([x,y,dx,dy,halfLength,halfWidth]){
  return `apronShelter(pos,vec2(${x},${y}),vec2(${dx},${dy}),vec2(${halfLength},${halfWidth}))`;
}

// Include after the Mikuni and station samplers in the trial fragment.
// Only the original renderer controls which ground map is bound to unit 8.
export const apronGLSL=`
uniform bool wetAprons;
float apronShelter(vec2 p,vec2 centre,vec2 axis,vec2 extent){
  vec2 d=p-centre;
  vec2 local=vec2(dot(d,axis),dot(d,vec2(-axis.y,axis.x)));
  vec2 inward=extent-abs(local);
  return smoothstep(0.,1.35,min(inward.x,inward.y));
}
float apronRoof(vec2 pos){
  return max(${roof(apronRoofs[0])},${roof(apronRoofs[1])});
}
vec2 apronStation(sampler2D mask,vec4 box,vec2 p,mat2 pixelStep,bool south){
  ivec2 q=ivec2(floor((p-box.xy)*10.));
  if(roadSample(mask,q,ivec2(box.zw))<.5)return vec2(0.);
  float ink=south&&paintWidth>0.?max(stripe(paint0,p,pixelStep),stripe(paint1,p,pixelStep)):
                                step(.75,texelFetch(mask,q,0).r);
  return vec2(1.,ink);
}
// x is the already visible paved fraction, y the analytic paint core.
vec2 apronSurvey(vec2 p,mat2 pixelStep){
  if(slot==7)return vec2(1.,0.);
  if(slot!=1&&slot!=12)return vec2(0.);
  if(mikuniStudy){
    // plaza0 is now the two bays. Never read it as a toll station.
    ivec2 q=ivec2(floor((p-vec2(500.,-4651.))*10.));
    if(any(lessThan(q,ivec2(0)))||any(greaterThanEqual(q,ivec2(896,1280))))return vec2(0.);
    float amount=texelFetch(plaza0,q,0).r*(1.-smoothstep(185.,300.,length(p-eye.xy)));
    return vec2(amount,0.);
  }
  if(!paving)return vec2(0.);
  vec2 measured=apronStation(plaza0,plazaBox0,p,pixelStep,false);
  if(measured.x==0.)measured=apronStation(plaza1,plazaBox1,p,pixelStep,true);
  return measured;
}
vec3 apronWeather(vec3 rgb,vec3 pos,vec3 normal,vec3 ray,float beam,mat2 pixelStep){
  vec3 original=rainSurface(rgb,pos,normal,ray,beam,pixelStep);
  if(!wetAprons||(weatherMode!=1&&weatherMode!=3)||normal.z<.70)return original;
  float moisture=cycling()?cycleWeather.w:1.;
  if(moisture<=0.)return original;
  vec2 p=pos.xy;
  vec2 support=apronSurvey(p,pixelStep);
  if(support.x<=0.)return original;
  float d=length(ray);
  if(d>=510.)return original;
  float footprint=max(length(pixelStep[0]),length(pixelStep[1]));
  float mid=1.-smoothstep(.105,.51,footprint);
  float fine=1.-smoothstep(.023,.104,footprint);
  // Reuse the running lane's world-space fields across the painted edge.
  float grain=.56*(noise(p*6.7)-.5)*mid+.44*(noise(p*37.8)-.5)*fine;
  float wash=.48*noise(p*.47)+.31*noise(p*.183)+.21*noise(p*1.4);
  float exposure=1.-.78*apronRoof(p);
  float damp=weatherMode==3?.91:.59;
  if(moisture<1.)damp*=residualWater(moisture,beam,wash,grain);
  damp*=exposure;
  float wet=smoothstep(.16,.99,.45*damp+.67*wash+.33*grain);
  float facing=clamp(abs(dot(normal,normalize(ray))),0.,1.);
  float grazing=.023+.977*pow(1.-facing,5.);
  float slope=smoothstep(.977,.999,normal.z);
  float gloss=(.05+.44*grazing)*wet*(.60+.40*slope)*exposure*exposure;
  if(cycling()&&cycleWeather.z<1.)gloss*=residualWater(cycleWeather.z,beam,wash,grain);
  gloss*=(.80+.20*mid*noise(p*1.83))*mix(1.,.41,support.y);
  vec3 diffuse=rgb*(1.-damp*mix(.378+.090*wet,.098,support.y));
  vec3 film=weatherAir()*(.28+.60*(.39+.61*beam)+.11*grain);
  return mix(original,mix(diffuse,film,gloss),support.x*(1.-smoothstep(180.,510.,d)));
}
`;
