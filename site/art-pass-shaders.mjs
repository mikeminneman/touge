// Shared light and geometry for all study modes. Display-referred visual approximations.
import {receiver} from "./fuji-shadow.js";
export const skyVertex=`#version 300 es
precision highp float;
uniform vec3 forward,up,right;
uniform vec2 focal;
out vec3 ray;
void main(){
  vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
  gl_Position=vec4(p,-1.,1.);
  ray=forward+p.x*right/focal.x+p.y*up/focal.y;
}`;
export const noise=`
float h(vec2 p){
  // Integer mixing keeps texture noise stable on long local-coordinate roads.
  highp uint v=uint(int(p.x))*1664525u ^ uint(int(p.y))*22695477u;
  v^=v>>16;
  v*=2246822519u;
  v^=v>>13;
  v*=3266489917u;
  return float((v^(v>>16))>>8)*(1./16777216.);
}
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);
}
`;
export const skyFragment=`#version 300 es
precision highp float;
in vec3 ray;
out vec4 result;
${noise}
void main(){
  vec3 d=normalize(ray);
  float a=smoothstep(-.11,.19,d.z)*.11+max(.0,d.z-.11);
  vec3 sky=mix(vec3(.803,.836,.863),vec3(.373,.578,.74),pow(a,.42));
  vec2 uv=d.xy/(.155+a);
  float cloud=.54*noise(uv*1.25)+.26*noise(uv*2.8)+.14*noise(uv*7.)+.06*noise(uv*15.);
  sky=mix(sky,vec3(.961,.96,.93),smoothstep(.34,.75,cloud)*(.14+.78*smoothstep(.0,.25,a)));
  float day=max(.0,dot(d,normalize(vec3(.29,-.51,.805))));
  sky+=pow(day,5.)*vec3(.15,.12,.08);
  result=vec4(sky,1.);
}`;

// The projected regional UV and its material sample must use the same modes.
export const joinModes=[1,2,12,14,15,16,17,21];
const joinCondition=joinModes.map(n=>"finish=="+n).join("||");
export const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 xyz;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 tile;
layout(location=3) in vec4 colours;
layout(location=4) in float sourceId;
flat out float areaId;
layout(location=5) in float groundTag;
layout(location=6) in vec4 proxy;
out vec4 bank;
uniform vec4 cameraChart;
uniform highp int kind,finish;
out vec2 marginST,blend;

uniform vec3 eye,forward,right,up;
uniform vec2 focal;
out vec3 n,p;
out vec2 uv;
out vec4 field;
void main(){
  vec3 d=xyz-eye;
  float z=dot(d,forward);
  gl_Position=vec4(vec2(dot(d,right),dot(d,up))*focal,.24-z,z);
  marginST=vec2(0.);
  blend=vec2(0.);
  if(groundTag>0.&&groundTag<128.){
    blend.x=groundTag/127.;
  }else if(groundTag>128.){
    blend.y=(groundTag-128.)/127.;
  }
  // Interpolate from the same vertex chart as the regional mesh, including
  // corners with zero weight adjacent to the edge.
  if((kind==1||kind==2)&&(${joinCondition})){
    vec2 planar=(xyz.xy-cameraChart.xy)*vec2(.002,-.002);
    vec2 chart=.5+.495*asinh(planar)/cameraChart.w;
    marginST=cameraChart.z+(1.-cameraChart.z)*chart;
  }
  bank=proxy;
  p=xyz; n=normal; uv=tile; field=colours;areaId=sourceId;
}`;
export const fragment=`#version 300 es
precision highp float;
precision highp int;
uniform vec3 eye,tint;
${receiver}
uniform vec4 shadowBounds;
uniform sampler2D colour,floorMap,reed,stone,shadeMap,foothills,patchMap,region,leaves;
uniform float wipe;
uniform int kind,finish;
uniform bool mapped;
uniform int audit;
in vec3 p,n;
in vec2 uv;
in vec4 field;
flat in float areaId;
in vec2 marginST,blend;
in vec4 bank;
out vec4 result;
${noise}
float luma(vec3 c){ return dot(c,vec3(.2126,.7152,.0722)); }
vec3 earth(sampler2D source,vec3 normal,float scale){
  // Blend three world projections. On steep faces XY alone stretches the map.
  vec3 w=pow(abs(normal),vec3(5.));
  w/=max(1.e-6,dot(w,vec3(1.)));
  vec3 lookup=p/scale;
  vec3 x=texture(source,lookup.yz).rgb;
  vec3 y=texture(source,lookup.xz).rgb;
  vec3 z=texture(source,lookup.xy).rgb;
  return x*w.x+y*w.y+z*w.z;
}
vec3 distant(vec3 rgb,float d){
  float y=luma(rgb);
  float w=smoothstep(90.,420.,d);
  float veil=smoothstep(350.,1750.,d);
  float snow=smoothstep(.43,.73,y);
  vec3 ridge=mix(y*vec3(.938,.983,1.067),rgb,.26-.18*snow);
  ridge+=veil*(1.-snow)*y*vec3(.039,-.017,.057);
  ridge=mix(ridge,y*vec3(.995,1.,1.035),snow);
  return mix(rgb,ridge,w);
}
void main(){
  vec3 normal=length(n)>.001?normalize(n):vec3(.0,.0,1.);
  // Shading normals only. Weighted vectors must not pass through zero.
  bool cheek=(kind==1||kind==5)&&finish>=18;
  float local=cheek&&gl_FragCoord.x>=wipe?bank.w:0.;
  if(local>0.&&finish!=20&&length(bank.xyz)>.01)
    normal=normalize(mix(normal,normalize(bank.xyz),.79*local));
  float d=length(p-eye);
  vec3 sun=lightAxis;
  float facing=abs(dot(normal,normalize(eye-p)));
  float beam=max(0.,dot(normal,sun));
  float light=.73+.37*beam;
  vec2 q=p.xy+vec2(.24,.37)*p.z;
  vec3 rgb=mapped?texture(colour,uv).rgb:tint;
  if(audit>0){
    // In this diagnostic render, reject pixels obscured by the ordinary
    // foreground draws. Green is reserved for poorly sampled near vista.
    vec2 size=vec2(textureSize(colour,0));
    vec2 a=dFdx(uv)*size, b=dFdy(uv)*size;
    float rate=sqrt(abs(a.x*b.y-a.y*b.x));
    float broad=((kind==8||kind==16)&&d<600.&&rate<.375)?1.:0.;
    float target=(kind==1||kind==2)?1.:0.;
    if(audit==6){
      result=vec4(kind==5?1.:0.,(kind==5||kind==1)?bank.w:0.,kind==1?1.:0.,1.);
    }else if(audit==5){
      float z=min(65535.,round(d*4.));
      result=vec4(floor(z/256.)/255.,mod(z,256.)/255.,1.,1.);
    }else if(audit==4){
      result=vec4(target,target*blend.x,(kind==8||kind==16)?1.:0.,1.);
    }else if(audit==3){
      result=kind==16?vec4(1.,0.,areaId/15.,1.)
        :vec4(0.,0.,0.,1.);
    }else if(audit==2){
      // Group the visible under-resolved surface into 4 by 4 atlas blocks.
      ivec2 ij=ivec2(floor(uv*512.));
      result=broad>.5&&all(greaterThanEqual(ij,ivec2(0)))&&all(lessThan(ij,ivec2(512)))
        ?vec4(vec3(ij.x%128,ij.y%128,240+ij.x/128+4*(ij.y/128))/255.,1.)
        :vec4(0.,0.,0.,1.);
    }else result=vec4(target,broad,d<600.&&kind==8?1.:0.,1.);
    return;
  }
  if(kind==1||kind==2){
    // Same base in both panes, including the pre-existing darker stone.
    float coarse=.62*noise(q*.21)+.38*noise(mat2(.8,-.6,.6,.8)*q*.67);
    float grain=.54*noise(q*3.9)+.46*noise(q*13.);
    float slope=1.-smoothstep(.47,.88,abs(normal.z));
    vec3 soil=mix(vec3(.354,.366,.208),vec3(.38,.304,.217),slope);
    soil+=.17*(coarse-.5)+.12*(grain-.5);
    vec3 mineral=earth(stone,normal,2.85)+.084*(grain-.52)+.067*(coarse-.5);
    rgb=kind==2?mineral:soil;
    if(finish!=0&&finish!=7&&finish!=9&&finish!=10&&(finish<12||finish==16||finish==17||finish==21)){
      vec3 leaf=earth(floorMap,normal,2.7);
      vec2 second=mat2(.78,.63,-.63,.78)*q*.19;
      float fleck=texture(floorMap,second).g-.32;
      vec3 hay=(finish==1||finish==11) ? vec3(.447,.362,.257)+(leaf.g-.332)*.85 : texture(reed,p.xy*.34).rgb;
      if(gl_FragCoord.x>=wipe){
        vec4 m=field;
        if(finish==3)m.rgb=vec3(.0);
        if(finish==4)m.ba=vec2(.0);
        if(finish==5)m.rga=vec3(.0);
        if(finish==6){
          vec3 key=vec3(.17,.49,.27)*m.r+vec3(.04,.19,.44)*m.g+vec3(.80,.43,.06)*m.b+vec3(.72,.13,.22)*m.a;
          result=vec4(mix(vec3(luma(rgb)*.51),key,min(1.,dot(m,vec4(1.6)))),1.);
          return;
        }
        float wild=.37*(coarse-.5)+.34*fleck;
        float litter=clamp(m.r*.81+m.g*.26,0.,1.);
        float floorTone=clamp(m.g*(1.+wild),.0,1.);
        // A yellow-green skirt in open light. Ochre under crowns, cool moss in the shade.
        vec3 green=leaf*vec3(.93,1.03,.86);
        green=mix(green,green*vec3(.83,.84,.92),slope);
        vec3 humus=leaf*vec3(.72,.70,.87)+vec3(.016,.011,.004);
        humus=mix(humus,leaf*vec3(.92,.75,.85),smoothstep(.55,.8,coarse)*.64);
        vec3 under=mix(green,humus,floorTone)+.11*(coarse-.53)+.29*fleck;
        if(kind==1) rgb=mix(rgb,under,litter);
        if(kind==1) rgb*=1.-.13*m.g;
        float mat=smoothstep(.19,.81,clamp(m.b+wild*m.b*(1.-m.b)*2.5,0.,1.));
        if(kind==1)rgb=mix(rgb,hay+.105*(coarse-.48)+fleck*.34,mat);
        // The same colour on the exact seam. No vertex displacement or decal.
        vec3 joint=mix(mineral,leaf*vec3(.80,.74,.84),.34+.26*coarse);
        joint*=1.-.13*m.g;
        float chipped=clamp(m.a+(fleck+grain*.3-.15)*m.a*(1.-m.a)*3.,.0,1.);
        rgb=mix(rgb,joint,smoothstep(.0,.87,chipped));
      }
    }
    if(kind==1&&(finish==1||finish==2||finish==13)){
      vec2 baseUV=mat2(.954,.30,-.30,.954)*p.xy*.46;
      vec3 leavesA=texture(leaves,baseUV).rgb;
      vec3 leavesB=texture(leaves,mat2(-.31,.95,-.95,-.31)*p.xy*.37).rgb;
      vec3 sasa=mix(leavesA,leavesB,smoothstep(.29,.68,coarse));
      sasa*=.78+.31*noise(q*.55)+.10*grain;
      if(gl_FragCoord.x>=wipe)rgb=mix(rgb,sasa,.89*blend.y);
    }
  }else if(kind==3){
    // Neutral road placeholder is deliberately identical in every study.
    rgb=vec3(.382,.375,.386)+.043*(noise(q*.53)-.5)+.068*(noise(q*19.)-.5);
  }else if(kind==4){
    rgb=vec3(.789,.768,.687)*(.87+.20*noise(q*27.));
  }else if(kind==5||kind==6){
    rgb=kind==5?vec3(.354,.39,.195):vec3(.316,.277,.217);
    rgb+=.11*(noise(q*17.)-.5)+.12*(noise(q*.85)-.5);
  }else if(kind==7){
    rgb=vec3(.395,.179,.154)*(.87+.22*noise(q*25.));
  }else if(kind==8||kind==15||kind==16){
    if((kind==8||kind==16)&&finish==7){
      vec3 trial=texture(foothills,uv).rgb;
      if(gl_FragCoord.x>=wipe)rgb=trial;
    }
    if(kind==16&&(finish==1||finish==2||finish==9||finish==10||finish==17)){
      vec3 stand=texture(patchMap,field.xy).rgb;
      if(gl_FragCoord.x>=wipe)rgb=stand;
    }
    rgb=distant(rgb,d);
    light=.82+.29*beam;
  }else if(kind==9){
    // A depth-stable deterministic canopy proxy. No template or host art.
    vec2 z=p.xy+vec2(.37,.615)*p.z;
    float feet=1.-smoothstep(48.,210.,d);
    float cluster=.6*noise(z*1.5)+.4*noise(z*5.6);
    float twig=mix(.5,noise(z*12.),feet);
    if(.62*cluster+.38*twig < .42-.28*facing)discard;
    rgb*=.50+.80*cluster+.27*twig+.22*noise(z*.27);
    light=.65+.55*abs(dot(normal,sun));
  }else if(kind==10){
    rgb*=.78+.36*noise(p.xy*17.+p.z*.28);
    light=.65+.35*beam;
  }else if(kind==11){
    rgb*=.85+.18*noise(q*13.);
  }else if(kind==12){
    rgb*=.82+.25*noise(q*9.);
  }else if(kind==13){
    rgb=earth(stone,normal,2.85)+.055*(noise(q*11.)-.5);
  }else if(kind==14){
    light=.94;
  }
  if(cheek&&finish!=19){
    vec3 toe=earth(stone,normal,2.85);
    float a=noise(q*.53);
    vec3 stain=mix(vec3(.249,.242,.181),vec3(.247,.281,.182),a);
    stain+=.56*(toe-vec3(.28,.27,.25))+.065*(noise(q*11.)-.5);
    rgb=mix(rgb,stain,local*.91);
  }
  if(kind<=7||kind==11||kind==13){
    vec2 xy=(p.xy-shadowBounds.xy)/shadowBounds.zw;
    float shade=texture(shadeMap,xy).r;
    if(all(greaterThan(xy,vec2(.0)))&&all(lessThan(xy,vec2(1.))))
      light*=1.-.22*shade;
  }
  if(kind!=8&&kind!=15&&kind!=16&&kind!=14)rgb*=mix(vec3(.62,.69,.78),vec3(1.),visibility(p,p-eye));
  vec3 air=vec3(.641,.691,.764);
  float fog=1.-exp(-((kind==8||kind==15||kind==16)?.000053:.000114)*d);
  if(kind==8||kind==15||kind==16)air+=vec3(.012,-.007,.006);
  vec3 composed=mix(rgb*light,air,min(.84,fog));
  // Atmospheric extension of the regional material onto the distant road-cut
  // terrain. Never apply it to the road, paint, plants, water or the sky.
  if((kind==1||kind==2)&&(${joinCondition})){
    vec3 neighbour=distant(texture(region,marginST).rgb,d)*(.82+.29*beam);
    vec3 edge=mix(neighbour,air+vec3(.012,-.007,.006),min(.84,1.-exp(-.000053*d)));
    float mixAt=smoothstep(.01,.99,blend.x);
    float broken=clamp(mixAt+(noise(q*.32)-.5)*mixAt*(1.-mixAt)*1.4,0.,1.);
    float haze=smoothstep(158.,715.,d);
    float foot=finish==14?0.:broken;
    float lookup=finish==12?foot:mix(foot,1.,haze);
    if(gl_FragCoord.x>=wipe) composed=mix(composed,edge,lookup);
  }
  result=vec4(composed,1.);
}`;
