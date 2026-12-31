// All vegetation geometry and textures here are Touge-authored. Stock layer
// colours and lighting are an approximation for comparing placements.
import {receiver} from "./fuji-shadow.js";
import {noise} from "./art-pass-shaders.mjs";
import {fieldShader} from "./growth-surface.mjs";
import {runoffVertex,runoffGLSL} from "./sky-runoff.mjs";
import {apronGLSL} from "./sky-apron.mjs";
import {mikuniShader} from "./sky-mikuni.mjs";
import {footingShader} from "./sky-footing.mjs";
import {thresholdShader} from "./sky-threshold.mjs";
import {plazaShader} from "./growth-paving.mjs";
import {leafVertex,leafFragment} from "./sky-leaf.mjs";
import {windGLSL} from "./sky-wind.mjs";
import {castShader} from "./sky-cast.mjs";
import {distanceShader} from "./sky-distance.mjs";
import {soilShader} from "./sky-soil.mjs";
import {vergeShader} from "./sky-verge.mjs";
import {wetGrainPavement} from "./sky-wetgrain.mjs";
import {lakeShader} from "./sky-lake.mjs";
import {waterShader} from "./sky-water.mjs";
import {litterShader,litterShaderFine} from "./sky-litter.mjs";
import {glassShader} from "./sky-glass.mjs";
import {branchcutVertex} from "./sky-branchcut.mjs";
import {brushVertex,brushFragment} from "./sky-brush.mjs";
import {soilfaceHeldShader as soilfaceShader} from "./sky-soilface.mjs";
import {bankShader} from "./sky-bank.mjs";
import {autumnVistaShader} from "./sky-season-vista.mjs";
import {secondShader} from "./sky-second.mjs";
import {standShader} from "./sky-stand.mjs";
import {reliefShader,reliefShaderFine} from "./sky-relief.mjs";
import {shelfShader} from "./sky-shelf.mjs";
import {cloudLightGLSL} from "./sky-cloudlight.mjs";
import {pavementWeather} from "./sky-weather.mjs";
import {veiledAirShader as airShader} from "./sky-veil.mjs";
import {cutfaceShader,cutfaceShaderFine,cutfaceShaderSmall} from "./sky-cutface.mjs";
import {foliageShader,foliageShaderFine} from "./sky-foliage.mjs";
import {courseShader,courseVertex} from "./sky-course.mjs";
import {inkShader} from "./sky-ink.mjs";
import {asphaltShader} from "./sky-asphalt.mjs";
import {flankShader,flankShaderFine} from "./sky-flank.mjs";
import {understoryGLSL,understoryFine} from "./sky-understory.mjs";
import {meadowVertex,meadowFragment} from "./sky-meadow.mjs";
import {coverVertex,coverFragment} from "./sky-cover.mjs";
import {featherVertex,featherFragment} from "./sky-feather.mjs";
import {seasonVertex,seasonFragment} from "./sky-season.mjs";
import {rollGLSL} from "./sky-roll.mjs";
import {tuftGLSL} from "./sky-tufts.mjs";

const camera=`
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
uniform bool depthOnly;
uniform vec3 lightOrigin;
const vec3 lightAxis=normalize(vec3(.29,-.51,.805));
const vec3 col=normalize(vec3(.51,.29,0.));
const vec3 row=cross(lightAxis,col);
vec4 project(vec3 p){
  if(depthOnly){
    vec3 rel=p-lightOrigin;
    return vec4(vec3(dot(rel,col),dot(rel,row),dot(rel,lightAxis))/vec3(72.,72.,120.),1.);
  }
  vec3 v=p-eye;
  float z=dot(v,forward);
  return vec4(vec2(dot(v,right),dot(v,up))*focal,.24-z,z);
}
`;
const archiveGroundVertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 tex;
layout(location=3) in vec4 mask;
layout(location=4) in float source;
${camera}
out vec3 xyz,n;
out vec2 uv;
out vec4 shares;
flat out int slot;
void main(){
 xyz=position;n=normal;uv=tex;shares=mask;slot=int(source+.5);
 gl_Position=project(position);
}`;
const haze=`
uniform bool clearRidge;
vec3 atmosphere(vec3 rgb,float d){
 if(clearRidge&&d>245.){
   // Keep the near driver field intact. Lift only the low-contrast blue trough
   // and keep the summit distinct from its sky even at extreme distances.
   float near=smoothstep(245.,940.,d);
   float h=mix(.18,.59,1.-exp(-.000079*d));
   vec3 grey=mix(vec3(.358,.417,.482),vec3(.646,.709,.769),smoothstep(850.,7900.,d));
   float low=1.-smoothstep(.10,.34,dot(rgb,vec3(.21,.72,.07)));
   vec3 softened=mix(rgb,grey,min(.66,h+.14*low));
   float f=1.-exp(-.000149*d);
   vec3 old=mix(vec3(.47,.51,.62),vec3(.715,.785,.816),smoothstep(120.,2300.,d));
   return mix(mix(rgb,old,min(.85,f)),softened,near);
 }
 float fog=1.-exp(-.000149*d);
 vec3 air=mix(vec3(.47,.51,.62),vec3(.715,.785,.816),smoothstep(120.,2300.,d));
 return mix(rgb,air,min(.85,fog));
}
`;
function groundFragmentSource(trial){
 return `#version 300 es
precision highp float;
precision highp int;
uniform bool depthOnly;
uniform vec3 eye;
uniform ${trial?"highp sampler2D tile;\nuniform sampler2D ":"sampler2D tile,"}forest,straw,soil,rock;
uniform sampler2D maskAshi,contactOld,contactNew;
uniform bool woodland,nearRidge;
${trial?`uniform bool distanceStudy;
uniform bool waterStudy;
uniform bool shelfStudy;
uniform bool cutfaceStudy;
uniform bool finerBank;
uniform bool asphaltStudy;
uniform bool flankStudy;
uniform bool smallLeaves;
uniform bool roundFlank;
uniform bool aggregateStudy;
uniform vec3 foliageSun;
`:""}in vec3 xyz,n;
in vec2 uv;
in vec4 shares;
flat in int slot;
out vec4 pixel;
${receiver}
${haze}
${noise}
${trial?`${cloudLightGLSL}
${castShader}
${distanceShader}
${waterShader}
uniform bool lakeStudy;
${lakeShader}
${shelfShader}
${airShader}
${runoffGLSL}
${wetGrainPavement(pavementWeather)}
`:""}${fieldShader}
${trial?`${vergeShader}
uniform bool soilStudy;
${soilShader}
${bankShader}
uniform bool soilfaceStudy,glassStudy,gainStudy;
${soilfaceShader}
${glassShader}
${litterShader}
${litterShaderFine}
uniform bool litterFine;
${cutfaceShader}
${cutfaceShaderFine}
${cutfaceShaderSmall}
uniform bool secondStudy;
${secondShader}
${autumnVistaShader}
uniform bool standStudy;
${standShader}
uniform bool reliefStudy;
${reliefShader}
${reliefShaderFine}
uniform bool reliefFine,reliefJoin;
${asphaltShader}
${courseShader}
${inkShader}
${flankShader}
${flankShaderFine.replace("vec3 skyFlank(","vec3 skyFlankFine(")}
`:""}${plazaShader}${trial?`
uniform bool thresholdStudy,footingStudy;
${footingShader}
${thresholdShader}
uniform bool mikuniStudy,mikuniChip;
${mikuniShader}
${apronGLSL}`:""}
vec3 rockTone(vec3 normal){
 vec3 w=pow(abs(normal),vec3(3.5));
 w/=max(.01,dot(w,vec3(1.)));
 return texture(rock,xyz.yz*.37).rgb*w.x+texture(rock,xyz.xz*.37).rgb*w.y+texture(rock,xyz.xy*.37).rgb*w.z;
}
void main(){
 if(depthOnly){pixel=vec4(1.);return;}
 vec3 norm=length(n)>.001?normalize(n):vec3(0.,0.,1.);
 float dist=length(xyz-eye);
 float direct=dot(norm,lightAxis);
 float shade=visibility(xyz+norm*.058,xyz-eye);${trial?`
 if(slot!=21)shade=cloudBeam(shade,xyz);
 shade=coveredSun(shade);`:""}
 float brightness=.61+.42*max(0.,direct);
 float stand=0.;
${trial?` vec3 distanceSource=vec3(0.);
`:""} mat2 pixelStep=mat2(dFdx(xyz.xy),dFdy(xyz.xy));${trial?"\n vec2 dz=vec2(dFdx(xyz.z),dFdy(xyz.z));":""}
 vec3 rgb;
 if(slot==1||slot==5||slot==12||slot==13||slot==14){
   vec2 p=xyz.xy+xyz.z*vec2(.12,.11);
   float region=noise(p*.26)*.55+noise(p*.12)*.45;
   float speck=noise(p*2.5);
   vec3 rockColour=rockTone(norm)*vec3(1.05,1.,.95);
   if(slot==5||slot==14)rgb=rockColour;
   else{
     vec3 leaf=texture(forest,p*.39).rgb;
     vec3 dry=texture(straw,p*.32).rgb;
     vec3 dark=texture(soil,p*.51).rgb;
     rgb=mix(dry,leaf*vec3(.82,.97,.87),.24+.76*shares.g);
     rgb=mix(rgb,dark*vec3(1.04,.91,.89),slot==13?.86:shares.r);
     rgb=mix(rgb,rockColour,shares.a);
   }
   rgb*=.79+.35*region+.13*speck;
   if(fields&&(slot==1||slot==12)&&gl_FragCoord.x>=divider&&dist<540.){
     float cover=1.-smoothstep(.08,.60,max(shares.r,shares.a));
     rgb=floorTint(rgb,xyz.xy,dist,cover);${trial?`
     if(bankStudy)rgb=bankTint(rgb,xyz,norm,shares.a,cover,dist,pixelStep);
     if(cutfaceStudy){
       if(smallLeaves)rgb=cutFaceSmall(rgb,xyz,norm,foliageSun,xyz-eye,dist,cover,pixelStep);
       else if(finerBank)rgb=cutFaceFine(rgb,xyz,norm,foliageSun,xyz-eye,dist,cover,pixelStep);
       else rgb=cutFace(rgb,xyz,norm,foliageSun,xyz-eye,dist,cover,pixelStep);
     }
     if(litterStudy)rgb=litterFine?skyLitterFine(rgb,xyz,norm,foliageSun,dist,pixelStep,dz):skyLitter(rgb,xyz,norm,foliageSun,dist,pixelStep);`:""}
   }
${trial?`   if(vergeStudy&&(slot==1||slot==12)&&dist<36.&&gl_FragCoord.x>=divider)
     rgb=vergeDetail(rgb,xyz.xy,pixelStep,dist);
   if(soilStudy&&(slot==1||slot==12)&&dist<38.&&gl_FragCoord.x>=divider)
     rgb=soilDetail(rgb,xyz,norm,shares,slot,foliageSun,dist,pixelStep,dz);
   if(thresholdStudy&&(slot==1||slot==12)&&gl_FragCoord.x>=divider&&dist<86.)
     rgb=thresholdTone(rgb,xyz.xy,pixelStep,dist);
   if(footingStudy&&(slot==1||slot==12)&&gl_FragCoord.x>=divider&&dist<55.)
     rgb=tollFooting(rgb,xyz,shade,dist);
   if(soilfaceStudy&&slot==13)rgb=soilFaceHeld(rgb,xyz,norm,foliageSun,dist);
`:""}   if(woodland&&(slot==1||slot==12)&&dist<65.){
     vec2 q=.5+(xyz.xy-lightOrigin.xy)/144.;
     float contact=gl_FragCoord.x<divider?texture(contactOld,q).r:texture(contactNew,q).r;
     rgb*=1.-contact*(1.-smoothstep(45.,65.,dist));
   }
${trial?`   if(mikuniStudy&&(slot==1||slot==12)&&gl_FragCoord.x>=divider)
     rgb=mikuniChip?mikuniChipSurface(plaza0,rgb,xyz,pixelStep):mikuniSurface(plaza0,rgb,xyz,pixelStep);
   else `:""}   if(paving&&(slot==1||slot==12)&&gl_FragCoord.x>=divider){
     rgb=forecourt(plaza0,plazaBox0,rgb,xyz.xy,false,pixelStep);
     rgb=forecourt(plaza1,plazaBox1,rgb,xyz.xy,true,pixelStep);
   }
 }else if(slot==2||slot==11){
   vec2 p=xyz.xy;
   float wear=.70*noise(p*2.51)+.3*noise(p*17.);
   float chip=noise(p*68.);
   float grain=.041*(wear-.49)+.072*(chip-.47)+.025*(noise(p*.39)-.5);
   rgb=vec3(.309,.322,.323)+vec3(grain);
   if(slot==11)rgb*=.93;
 }else if(slot==3){
   rgb=vec3(.84,.83,.78);
 }else if(slot==6){
   rgb=vec3(.946,.934,.849);
 }else if(slot==37){
   rgb=vec3(.31,.314,.302);
 }else{
   rgb=texture(tile,uv).rgb;
${trial?`   distanceSource=rgb;
   if(gainStudy&&slot>=22&&slot<=24&&gl_FragCoord.x>=divider)rgb=tollGain(rgb);
`:""}   if(slot==38||slot==15){
     // Independent Minami support. The original east shore uses RG below.
     if(woodland&&nearRidge&&slot==38&&uv.x<.5&&gl_FragCoord.x>=divider&&dist>100.&&dist<950.){
       vec2 p=xyz.xy+xyz.z*vec2(.12,-.13);
       vec2 m=texture(maskAshi,(xyz.xy-vec2(2144.,-8664.))/vec2(2016.,1824.)).ba;
       float nearPatch=m.r*smoothstep(100.,175.,dist)*(1.-smoothstep(660.,950.,dist));
       if(nearPatch>.001){
         float k=m.g;
         float fold=noise(p/39.7)-.5;
         float sprays=noise(p/10.8)-.5;
         float bud=noise(p/4.35)-.5;
         float d=.079*fold+(.048+.056*k)*sprays+(.032+.063*k)*bud;
         float lift=.28*clamp(dot(rgb,vec3(.21,.72,.07))-.25,-.055,.065);
         vec3 tint=mix(vec3(.302,.313,.175),vec3(.144,.208,.139),k);
         rgb=mix(rgb,tint+(d+lift)*vec3(.97,1.,.78),nearPatch);
       }
     }
     float y=dot(rgb,vec3(.21,.72,.07));
     float support=0.;
     if(woodland&&slot==38&&dist>950.&&dist<5000.&&uv.x<.5){
       vec2 t=(xyz.xy-vec2(1600.,-8000.))/vec2(6720.,6080.);
       vec2 map=texture(maskAshi,t).rg;
       float slope=length(norm.xy);
       float relief=smoothstep(.043,.18,slope)*(1.-smoothstep(.72,.88,slope));
       float range=smoothstep(950.,1570.,dist)*(1.-smoothstep(4150.,5000.,dist));
       support=map.r*relief*range*(1.-smoothstep(270.,448.,xyz.z))*(1.-smoothstep(.31,.42,y));
       if(support>.001){
         vec2 p=xyz.xy+xyz.z*vec2(.12,-.13);
         float crown=.54*noise(p/24.7)+.46*noise(p/12.6)-.50;
         float fold=.44*noise(p/114.3)+.56*noise(p/61.8)-.50;
         stand=support*clamp((map.g-.502)*.064+crown*.061+fold*.069,-.055,.055);
       }
     }
     rgb=mix(rgb,y*vec3(.93,.987,1.08),(.60-.22*support)*smoothstep(225.,1190.,dist));
     if(clearRidge&&slot==38){
       float shadow=(1.-smoothstep(.11,.32,y))*smoothstep(110.,495.,dist);
       rgb=mix(rgb,vec3(.31,.39,.408),.34*shadow);
     }
     rgb+=support*vec3(-.002,.006,-.008);
     brightness=.81+.29*max(0.,direct);
   }else if(slot==21){
     brightness=1.;
   }else if(slot>=16){
     brightness=.71+.34*max(0.,direct);
   }
 }
${trial?` if(asphaltStudy&&gl_FragCoord.x>=divider){
   vec3 original=rgb;
   rgb=asphaltDetail(rgb,xyz,norm,slot,dist,pixelStep);
   if(aggregateStudy&&(slot==2||slot==11)){
     // Preserve a little of the old fine detail along the short pixel
     // axis. Taper the unfiltered reference before it breaks into specks.
     float near=min(length(pixelStep[0]),length(pixelStep[1]));
     float far=max(length(pixelStep[0]),length(pixelStep[1]));
     float detail=(1.-smoothstep(.008,.036,near))*(1.-smoothstep(.072,.31,far));
     vec3 oldMean=vec3(.309,.322,.323)*(slot==11?.93:1.);
     float chip=noise(xyz.xy*68.)-.47;
     rgb=mix(rgb,original,.33)+detail*(vec3(.029*chip)+.10*(original-oldMean));
   }
   if(courseStudy&&(slot==2||slot==11))rgb=courseSurface(rgb,xyz,norm,slot,uv,shares.r,dist,pixelStep);
 }
 if(inkStudy&&(slot==2||slot==6||slot==11)&&gl_FragCoord.x>=divider)
   rgb=inkSurface(rgb,xyz,norm,dist,pixelStep);
`:""} rgb*=brightness*mix(vec3(.58,.67,.78),vec3(1.),shade);
${trial?` if(glassStudy&&slot>=22&&slot<=24&&gl_FragCoord.x>=divider)
   rgb=tollLight(rgb,xyz,norm,uv,xyz-eye,foliageSun,shade);
`:""} pixel=vec4(atmosphere(rgb,dist)+stand*vec3(.938,1.,.845),1.);
${trial?` if(distanceStudy&&slot==38&&gl_FragCoord.x>=divider&&dist>230.)
   pixel.rgb=skyDistance(pixel.rgb,distanceSource,xyz,norm,dist,uv,foliageSun);
 if(flankStudy&&woodland&&slot==38&&gl_FragCoord.x>=divider)
   pixel.rgb=roundFlank?skyFlankFine(pixel.rgb,xyz,norm,dist,foliageSun):skyFlank(pixel.rgb,xyz,norm,dist,foliageSun);
 if(shelfStudy&&woodland&&nearRidge&&slot==38&&gl_FragCoord.x>=divider)
   pixel.rgb=sectorFShelf(pixel.rgb,xyz,norm,dist,uv,foliageSun);
 if(reliefStudy&&slot==38&&gl_FragCoord.x>=divider){
   // Only the relief lookup runs across both charts. The base colour keeps its own UV.
   bool detail=reliefJoin&&all(greaterThanEqual(uv,vec2(.625,.125)))&&all(lessThanEqual(uv,vec2(.875,.375)));
   pixel.rgb=reliefFine?skyReliefFine(pixel.rgb,xyz,norm,dist,detail?vec2(0.):uv,foliageSun):skyRelief(pixel.rgb,xyz,norm,dist,uv,foliageSun);
 }
 if(standStudy&&gl_FragCoord.x>=divider&&(slot==1||slot==12||slot==38))
   pixel.rgb=skyStand(pixel.rgb,xyz,norm,dist,slot,foliageSun);
 if(secondStudy&&gl_FragCoord.x>=divider&&(slot==1||slot==12||slot==38))
   pixel.rgb=skySecond(pixel.rgb,xyz,norm,dist,slot,foliageSun);
 if(autumnVistaStudy&&slot==38&&gl_FragCoord.x>=divider)
   pixel.rgb=skyAutumnVista(pixel.rgb,xyz,dist,slot);
 if(waterStudy&&slot==21&&gl_FragCoord.x>=divider)
   pixel.rgb=lakeStudy?skyLake(pixel.rgb,xyz,dist,foliageSun):skyWater(pixel.rgb,xyz,dist,foliageSun);
 if(weatherMode>0&&gl_FragCoord.x>=divider){
   vec3 lit=weatherLight(pixel.rgb,shade);
   if(inkAmount>=0.){
     vec3 illumination=brightness*mix(vec3(.58,.67,.78),vec3(1.),shade);
     inkGrey=weatherLight(atmosphere(inkGrey*illumination,dist),shade);
     inkWhite=weatherLight(atmosphere(inkWhite*illumination,dist),shade);
   }
   pixel.rgb=weatherPath(apronWeather(lit,xyz,norm,xyz-eye,shade,pixelStep),xyz-eye);
 }
`:""}}`;
}
export const groundVertex=courseVertex(runoffVertex(archiveGroundVertex));
export const groundFragment=groundFragmentSource(true);

function plantVertexSource(trial){
 return `#version 300 es
precision highp float;
layout(location=0) in vec3 point;
layout(location=1) in vec2 tile;
layout(location=2) in float weight;
layout(location=3) in vec4 root;
layout(location=4) in vec4 q;
layout(location=5) in vec4 sz;
layout(location=6) in vec4 type;
${camera}
uniform bool sward,natural,woodland;
${trial?`uniform bool fineBlades;
`:""}uniform vec2 fades[64];
out vec2 uv;
out vec3 xyz;
out float tone;
flat out float alpha;
flat out vec3 colour;
${trial?`${leafVertex}
${brushVertex}
${branchcutVertex}
${windGLSL}
uniform bool tuftStudy;
layout(location=7) in vec3 rollOffset;
${rollGLSL}
${tuftGLSL}
${featherVertex}
${coverVertex}
${meadowVertex}
uniform bool meadowSoft;
// Mark actual branch triangles before MSAA can extrapolate UVs past a blade tip.
flat out int hasBark;
flat out highp ivec2 atlasTile;
${seasonVertex}
`:""}void main(){
 float seed=root.w;
 float d=length(root.xyz-eye);
 int model=int(type.y+.5);
 bool tree=type.z>1.5;
${trial?` vec3 stem=fineBlades&&tuftStudy?rollPosition(point,rollOffset,d):point;
 hasBark=tile.y<0.?1:0;
 seasonRoot(root,model);
 brushRoot(sward&&!fineBlades,seed,model);
 atlasTile=sward&&!fineBlades&&model>=0&&model<8?ivec2(floor(2.*tile)):ivec2(-1);
 featherRoot(stem,sz,model,fineBlades);
 coverRoot(featherLocal,stem,sz,model,fineBlades,seed);
 float r=abs(sz.w);
`:` float r=sz.w;
`} float h=type.x;
 uv=tile;
 if(sward){
   vec3 p=${trial?"stem":"point"}*sz.xyz;
   vec4 rotation=normalize(q);
   p+=2.*cross(rotation.xyz,cross(rotation.xyz,p)+rotation.w*p);
   xyz=root.xyz+p*vec3(1.,-1.,1.);
   tone=.75+.32*smoothstep(-.01,1.2,${trial?"stem":"point"}.z);
   colour=mix(vec3(.90,.91,.86),vec3(1.08,1.04,.93),seed);
 }else{
   float angle=6.283185*seed;
   vec2 axis=vec2(sin(angle),cos(angle));
   vec2 p=axis*point.x+vec2(-axis.y,axis.x)*point.y;
   // Fixed-world geometry. Orientation and overlap do not track the viewer.
   xyz=root.xyz+vec3(p*r,point.z*h);
   float facing=dot(p,vec2(.34,-.61));
   tone=weight*(.79+.26*point.z+.17*facing)*(.88+.24*seed);
   colour=tree?mix(vec3(.69,.74,.78),vec3(.93,.89,.83),seed):vec3(.86,.87,.94);
   if(model==15||model==16)colour*=vec3(.74,.82,.93);
   if(natural){
     bool trunk=tile.y>=.75;
     tone=weight*(.76+.14*point.z+.12*facing)*(.95+.11*seed);
     colour=mix(vec3(.9,.94,.98),vec3(1.06,.99,.88),fract(5.41*seed));
     if(trunk){colour=vec3(.91,.94,.91);tone=weight*(.83+.23*point.z);}
   }else if(tile.y>=0.&&seed>.48)uv.x+=.25;
 }
 if(woodland){
   float local=sward?${trial?"stem":"point"}.z*sz.z/max(.13,h):point.z;
   float under=1.-smoothstep(-.04,tree?.61:.48,local);
   tone*=1.-(tree?.18:.23)*under;
   if(!tree){
     float clump=sin(root.x*.39+root.y*.28)*.24+.39+.22*seed;
     colour*=mix(vec3(.77,.86,.94),vec3(1.09,1.02,.93),clump);
   }
 }
${trial?` growthProfile(xyz-root.xyz,r,h,tree,seed);
 if(fineBlades){
   float tip=1.-tile.y/.49;
   colour*=mix(vec3(.65,.78,.87),vec3(1.12,1.02,.89),tile.x);
   tone*=mix(.61,1.31,tip)*weight;
 }
 vec3 still=xyz;
 if(meadowSoft)meadowRootSoft(root,stem,sz,type,sward);
 else meadowRoot(root,stem,sz,type,sward);
 if(sz.w>0.)xyz=skyWind(xyz,root,stem,tile,sz,type);
 if(tuftStudy&&fineBlades)xyz=tuftLimit(still,xyz,sz);
`:""} vec2 range=tree?vec2(500.,700.):model>=26?vec2(70.,105.):model>=24?vec2(140.,205.):type.z>.5?vec2(160.,240.):sward?vec2(100.,150.):vec2(110.,155.);
 if(type.w>=0.)range=fades[int(type.w+.5)];
 alpha=1.-smoothstep(range.x,range.y,d);
${trial?` if(fineBlades)alpha*=tuftStudy?tuftFade(root.w,type.y,d):1.-smoothstep(6.,12.,d);
`:""} gl_Position=project(xyz);${trial?`
 if(branchcutDrop(type,sward,gl_VertexID))gl_Position=vec4(2.,2.,0.,1.);`:""}
}`;
}
export const plantVertex=plantVertexSource(true);

function plantFragmentSource(trial){
 return `#version 300 es
precision highp float;
uniform bool depthOnly,sward,aa,natural;
${trial?`uniform bool fineBlades;
`:""}uniform sampler2D leaves,blades,detail,spec;
uniform vec3 eye;
in vec2 uv;
in vec3 xyz;
in float tone;
flat in float alpha;
flat in vec3 colour;
out vec4 pixel;
${receiver}
${haze}
${trial?`${leafFragment}
${brushFragment}
${foliageShader}
${foliageShaderFine.replace("vec3 foliageGrade(","vec3 foliageWarm(")}
uniform bool foliageStudy;
uniform bool warmerTips;
${airShader}
${cloudLightGLSL}
${understoryGLSL}
${understoryFine}
uniform bool wetTips;
${featherFragment}
${coverFragment}
${meadowFragment}
flat in int hasBark;
flat in highp ivec2 atlasTile;
uniform bool atlasEdges;
${seasonFragment}
uniform bool cardEdges;
`:""}void main(){
 vec3 v=xyz-eye;
${trial?` vec4 leaf=fineBlades?vec4(.357,.409,.158,1.):uv.y<0.?vec4(.254,.206,.153,1.):sward?texture(blades,uv):texture(leaves,uv);
 if(cardEdges&&!fineBlades&&uv.y<0.&&hasBark==0)discard;
 if(atlasEdges&&atlasTile.x>=0&&any(notEqual(floor(2.*uv),vec2(atlasTile))))discard;
 leaf.a=featherAlpha(leaf.a,uv,xyz);
 leaf.a=coverAlpha(leaf.a,uv,featherLocal);
`:` vec4 leaf=uv.y<0.?vec4(.254,.206,.153,1.):sward?texture(blades,uv):texture(leaves,uv);
`} if(depthOnly){
   if(leaf.a<(sward?.1:natural?.29:.46))discard;
   pixel=vec4(1.);return;
 }
 float cover=sward?smoothstep(.045,.265,leaf.a):natural?smoothstep(.08,.59,leaf.a):smoothstep(.10,.71,leaf.a);
 cover*=alpha;
 if(cover<.01||(!aa&&cover<.5))discard;
 float light=visibility(xyz+lightAxis*.095,v);${trial?`
 light=cloudBeam(light,xyz);
 float direct=light;
 light=coveredSun(light);`:""}
 vec3 rgb=leaf.rgb;
${trial?` float wrinkle=0.;
 if(sward&&!fineBlades){
`:` if(sward){
`}   vec4 fold=texture(detail,uv);
${trial?`   wrinkle=dot(fold.xy*2.-1.,vec2(.69,.71));
`:""}   float specular=texture(spec,uv).r*(1.-fold.a);
   rgb=rgb*(1.+dot(fold.xy*2.-1.,vec2(-.11,.13)))+vec3(.12,.105,.09)*specular;
 }else if(uv.y>=0.)rgb/=max(.03,leaf.a);
${trial?` if(gl_FragCoord.x>=divider)rgb=seasonColour(rgb,uv,leaf.rgb);
`:""} vec3 shade=natural&&uv.y>=.75?vec3(.77,.81,.84):vec3(.57,.68,.76);
${trial?` if(scatterLeaves&&gl_FragCoord.x>=divider&&uv.y>=0.&&(!natural||uv.y<.75)){
   rgb=transmitted(rgb*colour*tone,normalize(v),light,wrinkle);
 }else
`:""} rgb*=colour*tone*mix(shade,vec3(1.),light);
${trial?` if(foliageStudy&&natural&&uv.y>=0.&&uv.y<.75&&gl_FragCoord.x>=divider)
   rgb=warmerTips?foliageWarm(rgb,xyz,v,light,foliageSun):foliageGrade(rgb,xyz,v,light,foliageSun);
 if(brushStudy&&brushAxis.z!=0.&&gl_FragCoord.x>=divider)
   rgb=lightBrush(rgb,v,light,wrinkle);
 if(understoryStudy&&sward&&!natural&&gl_FragCoord.x>=divider)
   rgb=wetTips?understoryFine(rgb,v,direct,wrinkle,fineBlades):understory(rgb,v,direct,wrinkle,fineBlades);
 rgb=featherColour(rgb,light,uv,xyz);
 if(gl_FragCoord.x>=divider)rgb=meadowColour(rgb,light,uv);
 if(gl_FragCoord.x>=divider)rgb=coverColour(rgb,light,uv,featherLocal);
`:""} pixel=vec4(atmosphere(rgb,length(v)),aa?cover:1.);${trial?`
 if(weatherMode>0&&gl_FragCoord.x>=divider)
   pixel.rgb=weatherPath(weatherLight(pixel.rgb,light),v);`:""}
}`;
}
export const plantFragment=plantFragmentSource(true);

// Keep the archived V9 program text identical even when an experiment
// would otherwise shift vertex interpolation by a fraction of a pixel.
export const control={groundVertex:archiveGroundVertex,groundFragment:groundFragmentSource(false),
  plantVertex:plantVertexSource(false),plantFragment:plantFragmentSource(false)};
