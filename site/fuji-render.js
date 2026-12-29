import {compileScene} from "./stage-render.js";
import {unpack} from "./stage-model.mjs";
import {sprigs} from "./verge-atlas.mjs";
import {batches} from "./verge-model.mjs";
import {canopy} from "./fuji-canopy.mjs";
import {shadowMap,receiver,groupVisible} from "./fuji-shadow.js";
import {direction,frustum,readPath,readSites} from "./fuji-model.mjs";

const project=`
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
vec4 project(vec3 point){
  vec3 v=point-eye;
  float z=dot(forward,v);
  return vec4(vec2(dot(right,v),dot(up,v))*focal,.24-z,z);
}`;
const vs=`#version 300 es
precision highp float;
layout(location=0) in vec3 location;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 tex;
out vec3 pt,n;
out vec2 uv;
${project}
void main(){pt=location; n=normal; uv=tex;gl_Position=project(pt);}`;
const air=`
uniform float haze;
vec3 atmosphere(vec3 rgb,vec3 delta){
  float range=length(delta);
  float level=clamp(delta.z/max(range,.1),-.4,.5);
  // Clear spring daylight study. At high elevation the intervening air is thinner.
  float height=1.-.39*smoothstep(300.,2600.,delta.z);
  float transmission=exp(-.000081*range*height*haze);
  vec3 dust=mix(vec3(.627,.683,.764),vec3(.665,.673,.755),smoothstep(800.,8500.,range));
  dust+=.056*max(-level,0.);
  return mix(dust,rgb,transmission);
}`;
const fs=`#version 300 es
precision highp float;
uniform vec3 eye;
uniform sampler2D atlas;
uniform highp int kind;
in vec3 pt,n;
in vec2 uv;
out vec4 pixel;
${air}
${receiver}
float rand(vec2 p) {
  vec3 a=fract(vec3(p.xyx)*vec3(.1031,.11369,.13787));
  a+=dot(a,a.yzx+19.19);
  return fract((a.x+a.y)*a.z);
}
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(rand(i),rand(i+vec2(1,0)),f.x),
    mix(rand(i+vec2(0,1)),rand(i+1.),f.x),f.y);
}
void main(){
  vec3 normal=normalize(n);
  if (!gl_FrontFacing && kind==5) normal=-normal;
  vec3 delta=pt-eye;
  float dist=length(delta);
  vec2 p=pt.xy+pt.z*vec2(.27,.39);
  float sun=max(0.,dot(normal,normalize(vec3(.29,-.51,.805))));
  vec3 light=vec3(.64,.68,.76)+sun*vec3(.47,.429,.34);
  float near=1.-smoothstep(14.,58.,dist);
  vec3 rgb;
  if(kind==0){
    rgb=texture(atlas,uv).rgb;
    light=vec3(.755,.78,.82)+vec3(.31,.30,.265)*sun;
  } else if(kind==1||kind==6){
    float grit=noise(p*39.)-.5;
    float grain=.065*grit*near+.042*(noise(p*3.6)-.5)+.032*(noise(p*.27)-.5);
    rgb=vec3(.276,.272,.284)+grain;
    if(kind==6)rgb+=vec3(.057,.054,.052)+.055*(noise(p*.4)-.5);
  } else if(kind==2) {
    float rough=(.48*noise(p*.16)+.31*noise(p*1.6)+.21*noise(p*11.))-.5;
    float earth=1.-smoothstep(.48,.83,normal.z+.21*rough);
    float fallow=smoothstep(.47,.82,noise(p*.064)+.25*rough);
    rgb=mix(vec3(.295,.335,.183),vec3(.459,.402,.248),fallow);
    rgb=mix(rgb,vec3(.337,.291,.243),earth);
    rgb+=.25*rough+.10*near*(noise(p*26.)-.5);
  } else if(kind==7) {
    rgb=vec3(.397,.389,.352)+.07*(noise(p*4.)-.5)+.09*(noise(p*27.)-.5)*near;
  } else if(kind==3) {
    rgb=vec3(.86,.85,.79)*(.95+.1*noise(p*18.));
  } else if(kind==4) {
    rgb=vec3(.85,.85,.805);
    if(uv.x>.05 && uv.y>.05)rgb*=.87;
  } else rgb=texture(atlas,uv).rgb;
  float lit=visibility(pt+normal*.048,delta);
  vec3 dark=mix(vec3(.57,.62,.70),vec3(1.),lit);
  pixel=vec4(atmosphere(rgb*light*dark,delta),1.);
}`;
const skyVs=`#version 300 es
out vec2 p;
void main(){
  p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
  gl_Position=vec4(p,-1.,1.);
}`;
const skyFs=`#version 300 es
precision highp float;
in vec2 p;
uniform vec3 forward,right,up;
uniform vec2 focal;
out vec4 pixel;
void main(){
  vec3 v=normalize(forward+right*p.x/focal.x+up*p.y/focal.y);
  float t=pow(max(0.,v.z),.64);
  vec3 c=mix(vec3(.867,.876,.883),vec3(.323,.559,.772),t);
  float glow=pow(max(0.,dot(v,normalize(vec3(.29,-.51,.805)))),4.);
  pixel=vec4(c+glow*vec3(.18,.145,.107),1.);
}`;
const plantVs=`#version 300 es
precision highp float;
layout(location=0) in vec4 anchor;
layout(location=1) in vec4 params;
uniform int kind;
uniform bool nativePlant;
out vec2 uv;
out vec3 tint,delta;
out float alpha;
${project}
const vec2 corner[6]=vec2[6](vec2(0,0),vec2(1,0),vec2(0,1),vec2(0,1),vec2(1,0),vec2(1,1));
void main(){
  vec2 st=corner[gl_VertexID%6]; float card=float(gl_VertexID/6);
  vec3 seed=params.yzw;
  float r=length(anchor.xyz-eye);
  float cutoff=nativePlant?150.:kind==0?110.:kind==1?174.:kind==2?258.:kind>=6?170.:6500.;
  alpha=1.-smoothstep(.67*cutoff,cutoff,r);
  if(alpha<=.001){gl_Position=vec4(2.,2.,2.,1.);return;}
  float az=seed.x*6.283185+card*2.4;
  vec2 axis=vec2(cos(az),sin(az));
  float roll=fract(card*.38197+seed.z);
  float spread=card<1.?0.:.13+.46*roll;
  float width=card<1.?.95:.55+.23*seed.y;
  float top=card<1.?1.:.58+.41*fract(roll+seed.y);
  vec2 offset=(st.x*2.-1.)*width*axis+vec2(-axis.y,axis.x)*spread*mix(.32,1.,st.y);
  float z=mix(kind==3||kind==7?0.:-.34,top,st.y);
  int art=kind==7?3:nativePlant&&kind==2?0:kind;
  float tile=float(art)*2.+floor(roll*2.);
  uv=(vec2(mod(tile,4.),floor(tile*.25))+vec2(st.x,1.-st.y))/vec2(4.,2.);
  float pocket=sin(dot(anchor.xy,vec2(.53,.29)))+sin(dot(anchor.xy,vec2(.11,.39)));
  float sun=dot(offset,vec2(.29,-.51));
  vec3 season=mix(vec3(.82,.90,.89),vec3(1.14,1.,.89),clamp(seed.y+.19*pocket,0.,1.));
  tint=season*(.79+.25*seed.z+.08*pocket)*(.49+.52*st.y+.17*sun);
  if(art==3)tint*=vec3(.72,.80,.87);
  if(kind==1)tint*=vec3(.83,.89,.95);
  if(kind==4||kind==6){
    z=st.y;
    offset=axis*(st.x*2.-1.)*(1.-.65*z);
    tint=vec3(.219,.179,.154)*(.78+.52*seed.z);
  }
  if(kind==5){
    z=0.;
    offset=2.*st-1.;
    uv=offset;
  }
  vec3 p=anchor.xyz+vec3(offset*anchor.w,z*params.x);
  if(kind==6)p.xy+=st.y*params.x*params.z*vec2(cos(params.y),sin(params.y));
  delta=p-eye;
  gl_Position=project(p);
}`;
const plantFs=`#version 300 es
precision highp float;
uniform sampler2D atlas;
uniform bool aa;
uniform bool calibrated;
uniform bool nativePlant;
uniform vec3 eye;
uniform highp int kind;
in vec2 uv;
in vec3 tint,delta;
in float alpha;
out vec4 pixel;
${air}
${receiver}
void main(){
  if(kind==5){
    float k=clamp(1.-dot(uv,uv),0.,1.);
    pixel=vec4(.06,.074,.092,k*k*.37*alpha);
    return;
  }
  vec4 texel=kind==4||kind==6?vec4(1.):texture(atlas,uv);
  float a=smoothstep(.08,.58,texel.a*alpha);
  if(a<.02||(!aa&&a<.5))discard;
  vec3 rgb=texel.rgb/max(texel.a,.01)*tint;
  rgb=mix(rgb,vec3(dot(rgb,vec3(.213,.715,.072))),.23);
  // The stationary midday comparison separates pale tall culms and lower
  // green shoots. Both sides use these approximations in the paired study.
  if(calibrated&&nativePlant){
    float l=dot(rgb,vec3(.213,.715,.072));
    if(kind==2)rgb=vec3(1.15,1.,.89)*(.17+.92*l);
    if(kind==1)rgb=vec3(.94,1.08,.68)*(.09+1.10*l);
  }
  float lit=visibility(eye+delta+lightAxis*.09,delta);
  rgb*=mix(vec3(.62,.69,.75),vec3(1.),lit);
  pixel=vec4(atmosphere(rgb,delta),aa?a:1.);
}`;

export async function scene(canvas,dir,index,update,{pathDir=dir,partition}={}) {
  const gl=canvas.getContext("webgl2",{alpha:false,antialias:true});
  if(!gl)throw Error("This comparison needs WebGL 2 with hardware acceleration.");
  const aa=gl.getContextAttributes().antialias && gl.getParameter(gl.SAMPLES)>1;
  function program(a,b){
    const p=compileScene(gl,a,b);
    return {p,...Object.fromEntries(["forward","eye","right","up","focal","atlas","kind","haze","aa","nativePlant",
      "baseShade","trialShade","divider","lightOrigin","shadows","calibrated"].map(k=>[k,gl.getUniformLocation(p,k)]))};
  }
  const ground=program(vs,fs),plants=program(plantVs,plantFs),sky=program(skyVs,skyFs);
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.GEQUAL);gl.clearDepth(0);
  const aniso=gl.getExtension("EXT_texture_filter_anisotropic"),textures=new Map();
  let bytes=0;
  function texture(img,mask=false) {
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,mask);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    if(aniso)gl.texParameterf(gl.TEXTURE_2D,aniso.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(4,gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    gl.generateMipmap(gl.TEXTURE_2D);
    bytes+=img.width*img.height*4*4/3;
    return t;
  }
  function buffer(type,data){
    gl.bindBuffer(type,gl.createBuffer()); gl.bufferData(type,data,gl.STATIC_DRAW);
    bytes+=data.byteLength;
  }
  function attributes(sizes,divisor) {
    let offset=0;
    sizes.forEach((s,i)=>{
      gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,s,gl.FLOAT,false,32,offset);
      gl.vertexAttribDivisor(i,divisor);offset+=4*s;
    });
  }
  async function load(name,hash){
    if(!/^[a-z0-9_-]+\.(png|bin)$/.test(name))throw Error("Invalid local filename");
    const res=await fetch((name==="path.bin"?pathDir:dir)+name);
    if(!res.ok)throw Error("Missing "+name);
    const data=await res.arrayBuffer();
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),n=>n.toString(16).padStart(2,"0")).join("");
    if(digest!==hash)throw Error("Changed local asset "+name+". Refresh when the export finishes.");
    return data;
  }
  const paths=readPath(await load("path.bin",index.pathSha256),index);
  const trackside=index.type==="trackside";
  for(const version of Object.values(index.coatings?.versions??{})){
    for(const {file,sha256} of Object.values(version.maps)){
      if(textures.has(file))throw Error("Duplicate material file");
      const bmp=await createImageBitmap(new Blob([await load(file,sha256)]));
      textures.set(file,texture(bmp));bmp.close();
    }
  }
  const meshes=[];
  for(const spec of index.meshes){
    update("Reading "+spec.kind+" · "+(meshes.length+1)+" / "+index.meshes.length);
    const {points,faces}=unpack(await load(spec.file,spec.sha256),spec);
    const ranges=spec.ranges??partition?.(points,faces,spec.kind);
    if(!ranges?.length)throw Error("Missing draw ranges for "+spec.name);
    const vao=gl.createVertexArray();gl.bindVertexArray(vao);
    buffer(gl.ARRAY_BUFFER,points);attributes([3,3,2],0);buffer(gl.ELEMENT_ARRAY_BUFFER,faces);
    if(spec.texture&&!textures.has(spec.texture)){
      const bmp=await createImageBitmap(new Blob([await load(spec.texture,spec.texture_sha256)]));
      textures.set(spec.texture,texture(bmp));bmp.close();
    }
    meshes.push({...spec,ranges,vao,tex:textures.get(spec.texture)});
  }
  const leaf=texture(sprigs(!!index.earlier),true), groups=[];
  const sites=index.plants?readSites(await load(index.plants.file,index.plants.sha256),index.plants):[];
  function vegetation({points,cards,kind},level){
    if(!points.length)return;
    const cells=new Map();
    for(let n=0;n<points.length;n+=8){
      const x=Math.floor(points[n]/128),y=Math.floor(points[n+1]/128),key=x*65536+y;
      if(!cells.has(key))cells.set(key,[]);
      cells.get(key).push(n);
    }
    const sorted=new Float32Array(points.length),ranges=[];
    let start=0;
    for(const ids of cells.values()){
      const v=ids[0], x=Math.floor(points[v]/128)*128+64,y=Math.floor(points[v+1]/128)*128+64;
      let lo=Infinity,hi=-Infinity;
      ids.forEach((i,j)=>{sorted.set(points.subarray(i,i+8),(start+j)*8);lo=Math.min(lo,points[i+2]);hi=Math.max(hi,points[i+2]+points[i+4]);});
      ranges.push([start,ids.length,x,y,(lo+hi)*.5,Math.hypot(100,(hi-lo)*.5)+10]);
      start+=ids.length;
    }
    const vao=gl.createVertexArray();gl.bindVertexArray(vao);
    buffer(gl.ARRAY_BUFFER,sorted);attributes([4,4],1);
    groups.push({vao,buffer:gl.getParameter(gl.ARRAY_BUFFER_BINDING),ranges,cards,kind,level});
  }
  function grove(trees,level) {
    const timber=trees.map(([x,y,z,h,r])=>[x,y,z-.2,Math.min(.28,r*.083)*(index.earlier?.60:1),.7*h,.61,.13,Math.abs(Math.cos(x))]);
    const shade=trees.map(([x,y,z,h,r])=>[x,y,z+.14,1.4*r,0,0,0,0]);
    const {near,far,branches}=canopy(trees,!!index.earlier), permanent=new Set(far);
    const wood=(rows,kind,cards)=>vegetation({points:new Float32Array(rows.flat()),cards,kind},level);
    wood(shade,5,1);wood(timber,4,3);wood(branches,6,2);
    for (const [rows,kind] of [[far,3],[near.filter(r=>!permanent.has(r)),7]]) {
      const points=new Float32Array(rows.length*8);
      rows.forEach(([x,y,z,r,h,,id],i)=>points.set([x,y,z,r,h,
        id%997/997,(id>>>6)%941/941,(id>>>12)%883/883],i*8));
      vegetation({points,cards:index.earlier?3:5,kind},level);
    }
  }
  grove(index.trees,0);
  for(const group of batches(sites.filter(s=>s[7])))vegetation(group,1);
  for(const group of batches(sites.filter(s=>!s[7])))vegetation(group,2);
  for(const [spec,level] of [[index.native,3],[index.earlier,5]])if(spec){
    const rows=readSites(await load(spec.file,spec.sha256),spec);
    for(const group of batches(rows))vegetation(group,level);
    grove(spec.trees,level+1);
  }
  const lighting=shadowMap(gl,plantVs,project,leaf,meshes,groups);
  bytes+=lighting.bytes;
  const draw=settings=>{
    const pose=direction(paths,settings.d,settings.back,settings);
    const w=canvas.width,h=canvas.height,f=1/Math.tan(settings.fov*Math.PI/360);
    const sees=frustum(pose,settings.fov,w/h);
    const split=Math.round(settings.split*w);
    const shade=lighting.update(pose,settings);
    let {calls,triangles}=shade;
    const apply=pr=>{
      gl.useProgram(pr.p);
      for(const [k,v] of Object.entries(pose))gl.uniform3fv(pr[k],v);
      gl.uniform1f(pr.haze,settings.air);gl.uniform2f(pr.focal,f,f*w/h);
      gl.uniform1i(pr.shadows,+shade.enabled);
      gl.uniform3fv(pr.lightOrigin,shade.center);
      gl.uniform1f(pr.divider,split);
      gl.uniform1i(pr.baseShade,1);gl.uniform1i(pr.trialShade,2);
    };
    gl.disable(gl.SCISSOR_TEST);gl.viewport(0,0,w,h);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    apply(sky); gl.bindVertexArray(null);gl.drawArrays(gl.TRIANGLES,0,3);
    apply(ground);
    function mesh(m,tex=m.tex){
      gl.bindVertexArray(m.vao);
      gl.bindTexture(gl.TEXTURE_2D,tex||leaf);
      gl.uniform1i(ground.kind,m.name==="markers"?4:m.name==="touge_apron"?6:({vista:0,road:1,ground:2,paint:3,lining:7})[m.kind]??5);
      if(m.kind==="paint"){gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,2);}
      for(const [a,count,x,y,z,r] of m.ranges){
        if(!sees(x,y,z,r))continue;
        gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,a*4);
        triangles+=count/3;calls++;
      }
      gl.disable(gl.POLYGON_OFFSET_FILL);gl.disable(gl.SCISSOR_TEST);
    }
    // Restrict only the layer under review to the relevant half of the canvas.
    function half(m,left,texture=m.tex) {
      const x=left?0:split, width=left?split:w-split;
      if(!width)return;
      gl.enable(gl.SCISSOR_TEST);gl.scissor(x,0,width,h);mesh(m,texture);
    }
    const finish=settings.compare==="finish";
    const grove=settings.compare==="grove";
    const maps=finish?index.coatings.versions[settings.finish].maps:{};
    for(const m of meshes){
      if(m.profile)continue;
      if(m.name==="previous_grove"){if(grove)half(m,true);continue;}
      if(grove&&m.name==="touge_grove"){half(m,false);continue;}
      if(maps[m.name]){
        half(m,true);half(m,false,textures.get(maps[m.name].file));
      }else mesh(m);
    }
    const find=id=>meshes.find(m=>m.profile===id);
    const snow=settings.compare==="snow";
    if(!trackside&&split>0){
      gl.enable(gl.SCISSOR_TEST);gl.scissor(0,0,split,h);
      if(snow)mesh(find("refined"),find("lean").tex);
      else mesh(find(settings.compare==="cover"?settings.profile:settings.compare));
    }
    if(!trackside&&split<w){
      gl.enable(gl.SCISSOR_TEST);gl.scissor(split,0,w-split,h);
      mesh(find(settings.profile));
    }
    gl.disable(gl.SCISSOR_TEST);
    apply(plants);gl.uniform1i(plants.aa,+aa);gl.bindTexture(gl.TEXTURE_2D,leaf);
    gl.uniform1i(plants.calibrated,+!!index.earlier);
    const pairedPlants=!snow&&!finish&&!grove;
    for(const group of groups) {
      const {kind,cards,level,ranges}=group;
      const prior=level===5||level===6;
      if(prior&&(!pairedPlants||!split))continue;
      if(!groupVisible(level,prior?0:settings.plants,settings.trees))continue;
      if(!prior&&level&&pairedPlants&&split===w)continue;
      if(kind===5&&shade.enabled)continue;
      const low=level===3||level===5;
      gl.uniform1i(plants.nativePlant,+low);
      if(level&&pairedPlants){gl.enable(gl.SCISSOR_TEST);gl.scissor(prior?0:split,0,prior?split:w-split,h);}
      if(kind===5){
        gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
      }else if(aa)gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
      gl.uniform1i(plants.kind,kind);gl.bindVertexArray(group.vao);
      gl.bindBuffer(gl.ARRAY_BUFFER,group.buffer);
      for(const [a,count,x,y,z,r] of ranges){
        if(!sees(x,y,z,r,low?150:[110,174,258,6500,6500,6500,170,170][kind]))continue;
        for(let i=0;i<2;i++)gl.vertexAttribPointer(i,4,gl.FLOAT,false,32,a*32+i*16);
        gl.drawArraysInstanced(gl.TRIANGLES,0,6*cards,count);triangles+=2*cards*count;calls++;
      }
      gl.disable(gl.BLEND);gl.depthMask(true);gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);gl.disable(gl.SCISSOR_TEST);
    }
    return {pose,triangles,calls:calls+1};
  };
  const info=gl.getExtension("WEBGL_debug_renderer_info");
  return {draw,aa,bytes,shadows:lighting.available,renderer:info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)};
}
