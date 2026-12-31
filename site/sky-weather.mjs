// Separate from ACR's surface, tyre and climate data. These are illustrative
// display-space light studies in metres. They do not encode a grip coefficient.
import {cycleGLSL} from "./sky-cycle.mjs";

export const weatherModes=["","damp","mist","shower"];
export const weatherLabel=["Dry","Clearing rain","Low cloud","Rain cloud"];
export function weatherCode(mode){return Math.max(0,weatherModes.indexOf(mode))}

export const airShader=`
uniform int weatherMode;
${cycleGLSL}
float coveredSun(float direct){
  // A cloud deck turns the low-contrast shadow into indirect skylight.
  if(weatherMode<2)return direct;
  float filtered=mix(.74,direct,weatherMode==2?.095:.22);
  if(cycling()&&cloudCover()<1.)return mix(direct,filtered,cloudCover());
  return filtered;
}
vec3 weatherAir(){
  if(weatherMode==2)return vec3(.772,.796,.813);
  if(weatherMode==3)return vec3(.634,.682,.724);
  return vec3(.739,.793,.844);
}
vec3 weatherPath(vec3 rgb,vec3 delta){
  if(weatherMode==0)return rgb;
  float d=length(delta);
  // Midpoint height integration. A ridge rising above the driver is clearer
  // than the valley below it. Limit density at very long draw distances.
  float k=weatherMode==2?.0049:weatherMode==3?.00195:.00019;
  float altitude=clamp(-delta.z*.0045,-1.,.78);
  float optical=k*max(0.,d-3.)*exp(altitude);
  if(cycling()&&hazeFactor()<1.){
    if(hazeFactor()<=0.)return rgb;
    optical*=hazeFactor();
  }
  return mix(rgb,weatherAir(),1.-exp(-min(12.,optical)));
}
vec3 weatherLight(vec3 rgb,float beam){
  if(weatherMode==1)return rgb*vec3(.976,.988,1.006);
  float dim=weatherMode==3?.82:.974;
  float indirect=.975-.102*beam;
  float lum=dot(rgb,vec3(.21,.72,.07));
  vec3 cool=mix(rgb,vec3(lum),.092)*vec3(.936,.986,1.013);
  vec3 lit=cool*(dim*indirect)+vec3(.008,.015,.021);
  if(cycling()&&cloudCover()<1.)return mix(rgb,lit,cloudCover());
  return lit;
}
`;
export const skyWeather=`
vec3 weatherSky(vec3 rgb,vec3 ray){
  if(weatherMode==1)return mix(rgb,weatherAir(),.24*(1.-smoothstep(.015,.34,ray.z)));
  float y=dot(rgb,vec3(.21,.72,.07));
  vec2 point=ray.xy/(.20+max(0.,ray.z));
  float soft=noise(point*1.43)-.5;
  float lower=noise(point*4.4+.731)-.5;
  float sculpt=.48*(y-.757)+.151*soft+.063*lower;
  float h=smoothstep(.0,.39,ray.z);
  float amount=weatherMode==2?.33:.91;
  vec3 cloud=weatherAir()+vec3((sculpt-.047)*h*amount);
  if(cycling()&&cloudCover()<1.)return mix(rgb,cloud,cloudCover());
  return cloud;
}
`;
export const pavementWeather=`
float inkAmount=-1.;
vec3 inkGrey,inkWhite;
// A water film suppresses diffuse response in porous asphalt. Grazing light
// is brighter on smooth areas. Stable world texture and broad slopes drive
// variation, without inventing drains, puddle positions or water depth.
vec3 rainSurface(vec3 rgb,vec3 pos,vec3 normal,vec3 ray,float beam,mat2 stepXY){
  bool paint=slot==6;
  bool asphalt=slot==2||slot==11;
  float damp=weatherMode==3?.91:weatherMode==1?.59:0.;
  if(cycling())damp*=cycleWeather.w;
  if(weatherMode==0||damp<=0.)return rgb;
  if(!paint&&!asphalt){
    if(slot==1||slot==5||slot==12||slot==13||slot==14)
      rgb*=1.-.155*damp;
    return rgb;
  }
  if(abs(normal.z)<.70)return rgb;
  float d=length(ray);
  float footprint=max(length(stepXY[0]),length(stepXY[1]));
  float fine=1.-smoothstep(.023,.104,footprint);
  float mid=1.-smoothstep(.105,.51,footprint);
  vec2 p=pos.xy;
  float pools=noise(p*.47)*.48+noise(p*.183)*.31+.21*noise(p*1.4);
  float aggregate=.56*(noise(p*6.7)-.5)*mid+.44*(noise(p*37.8)-.5)*fine;
  float pocket=0.;
  if(runoffStudy){
    float filmAmount=cycling()?cycleWeather.z:weatherMode==1?.55/.82:1.;
    vec2 filmData=runoffWater(pools,filmAmount,aggregate);
    pools=filmData.x;
    pocket=filmData.y;
  }
  if(cycling()&&cycleWeather.w<1.)
    damp=.91*residualWater(cycleWeather.w,beam,pools,aggregate);
  if(runoffStudy){
    float transport=runoffSignal.x-128./255.;
    damp=min(.99,damp*(1.+min(0.,transport)*.61+max(0.,transport)*.16));
    aggregate*=1.-.87*pocket;
    if(pocket>0.)normal=normalize(mix(normal,vec3(0.,0.,sign(normal.z)),.96*pocket));
  }
  float wet=smoothstep(.11,.986,damp*.45+pools*.67+.35*aggregate);
  float facing=clamp(abs(dot(normal,normalize(ray))),0.,1.);
  float fresnel=.023+.977*pow(1.-facing,5.);
  float skyAccess=.39+.61*beam;
  float slope=smoothstep(.977,.999,abs(normal.z));
  float reflectivity=(.069+.61*fresnel)*wet*(.62+.38*slope);
  if(cycling()&&cycleWeather.z<1.)
    reflectivity*=residualWater(cycleWeather.z,beam,pools,aggregate);
  // Shade both surfaces under the same film before resolving their areas.
  // Wet grain belongs to the pavement endpoint only.
  if(inkAmount>=0.){
    rgb=inkGrey;
    paint=false;
    asphalt=true;
  }
  vec3 diffuse=rgb*(1.-damp*(paint?.098:.355+.104*wet));
  vec3 film=weatherAir()*(.28+.60*skyAccess+.11*aggregate);
  float breakup=.80+.20*mid*noise(p*1.83);
  float reflection=reflectivity*breakup*(paint?.41:1.);
  if(runoffStudy)reflection*=1.+.27*pocket;
  if(inkAmount>=0.){
    float gloss=reflectivity*breakup*.41;
    if(runoffStudy)gloss*=1.+.27*pocket;
    vec3 stripe=mix(inkWhite*(1.-damp*.098),film,gloss);
    return mix(mix(diffuse,film,reflection),stripe,inkAmount);
  }
  return mix(rgb,mix(diffuse,film,reflection),1.-smoothstep(180.,510.,d));
}
`;
