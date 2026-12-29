// Direct sunlight on the near road, banks and ground cover. Rebuild only on a
// grid crossing or when the source geometry changes. Both sides cast into their
// own maps, so moving the comparison divider never changes the shadows.
import {compileScene} from "./stage-render.js";

export const side=1536;
const basis=`
uniform vec3 lightOrigin;
const vec3 lightAxis=normalize(vec3(.29,-.51,.805));
const vec3 col=normalize(vec3(.51,.29,0.));
const vec3 row=cross(lightAxis,col);
vec3 sunlight(vec3 point){
  vec3 rel=point-lightOrigin;
  return vec3(dot(rel,col),dot(rel,row),dot(rel,lightAxis))/vec3(72.,72.,120.);
}`;

export const receiver=`
${basis}
uniform highp sampler2DShadow baseShade,trialShade;
uniform bool shadows;
uniform float divider;
float visibility(vec3 pt,vec3 delta){
  if(!shadows || dot(delta,delta)>3600.)return 1.;
  vec3 q=.5+.5*sunlight(pt);
  q.z+=.00031;
  vec2 s=vec2(.88,.33)/vec2(textureSize(baseShade,0));
  vec2 t=vec2(-s.y,s.x);
  // Four bilinearly filtered footprint samples soften thin branch edges.
  float lit;
  if(gl_FragCoord.x<divider){
    lit=texture(baseShade,q+vec3(s,0))+texture(baseShade,q-vec3(s,0))+
        texture(baseShade,q+vec3(t,0))+texture(baseShade,q-vec3(t,0));
  }else{
    lit=texture(trialShade,q+vec3(s,0))+texture(trialShade,q-vec3(s,0))+
        texture(trialShade,q+vec3(t,0))+texture(trialShade,q-vec3(t,0));
  }
  return mix(lit*.25,1.,smoothstep(42.,60.,length(delta)));
}`;

const empty=`#version 300 es
precision highp float;
void main(){}`;
const shadowLeaf=`#version 300 es
precision highp float;
uniform sampler2D atlas;
uniform highp int kind;
in vec2 uv;
in float alpha;
void main(){
  if(kind!=4&&kind!=6&&texture(atlas,uv).a*alpha<.48)discard;
}`;
const depthVs=`#version 300 es
precision highp float;
layout(location=0) in vec3 location;
${basis}
void main(){gl_Position=vec4(sunlight(location),1.);}`;

// A single fixed light basis for both profiles prevents the shadow direction
// or projected texel positions changing with heading.
export function shadowMap(gl,plantVs,project,leaf,meshes,groups) {
  const depth=compileScene(gl,depthVs,empty);
  const cards=compileScene(gl,plantVs.replace(project,basis+
    "\nuniform vec3 eye;vec4 project(vec3 p){return vec4(sunlight(p),1.);}"),shadowLeaf);
  const at=(program,name)=>gl.getUniformLocation(program,name);
  const placed=at(depth,"lightOrigin"),plantOrigin=at(cards,"lightOrigin");
  const kind=at(cards,"kind"),native=at(cards,"nativePlant"),eye=at(cards,"eye");
  function allocate(){
    const texture=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,texture);
    gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,side,side);
    for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],
      [gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE],[gl.TEXTURE_COMPARE_FUNC,gl.GEQUAL]]){
      gl.texParameteri(gl.TEXTURE_2D,k,v);
    }
    const framebuffer=gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER,framebuffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,texture,0);
    gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
    const ok=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    return {texture,framebuffer,ok};
  }
  const a=allocate(), b=allocate();
  const available=a.ok&&b.ok;
  let center=[0,0,0], stamp="",calls,triangles;
  function cast(map,settings,level){
    const key=stamp+"/"+settings.trees+"/"+level;
    if(map.key===key)return;
    map.key=key;
    gl.bindFramebuffer(gl.FRAMEBUFFER,map.framebuffer);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(depth);
    gl.uniform3fv(placed,center);
    const near=(x,y,z,r)=>Math.hypot(center[0]-x,center[1]-y,center[2]-z)<100+r;
    for(const m of meshes){
      if(m.profile||m.kind==="vista"||m.kind==="paint"||m.name==="touge_apron")continue;
      gl.bindVertexArray(m.vao);
      for(const [i,n,x,y,z,r] of m.ranges)if(near(x,y,z,r)){
        gl.drawElements(gl.TRIANGLES,n,gl.UNSIGNED_INT,i*4);
        calls++;triangles+=n/3;
      }
    }
    gl.useProgram(cards);
    gl.uniform3fv(eye,center);gl.uniform3fv(plantOrigin,center);
    gl.bindTexture(gl.TEXTURE_2D,leaf);
    for(const g of groups) {
      if(g.kind===5||!groupVisible(g.level,level,settings.trees))continue;
      gl.uniform1i(kind,g.kind);gl.uniform1i(native,+(g.level===3||g.level===5));
      gl.bindVertexArray(g.vao);gl.bindBuffer(gl.ARRAY_BUFFER,g.buffer);
      for(const [i,n,x,y,z,r] of g.ranges)if(near(x,y,z,r)){
        for(let j=0;j<2;j++)gl.vertexAttribPointer(j,4,gl.FLOAT,false,32,i*32+j*16);
        gl.drawArraysInstanced(gl.TRIANGLES,0,g.cards*6,n);
        calls++;triangles+=2*g.cards*n;
      }
    }
  }
  function update(pose,settings){
    calls=0;triangles=0;
    const enabled=available&&settings.shadows;
    const fixed=["snow","finish","grove"].includes(settings.compare);
    const before=settings.split>0&&!fixed;
    if(enabled){
      // Project the anchor itself onto whole shadow texels to avoid crawl.
      const w=[.29,-.51,.805],u=[.51,.29,0];
      const dot=(v,p)=>v.reduce((s,n,i)=>s+n*p[i],0);
      const unit=v=>v.map(n=>n/Math.hypot(...v));
      const forward=unit(w),right=unit(u);
      const up=[-forward[2]*right[1],forward[2]*right[0],forward[0]*right[1]-forward[1]*right[0]];
      const axes=[right,up,forward];
      const anchor=axes.map(axis=>Math.round(dot(axis,pose.eye)/6)*6);
      stamp=anchor.join("/");
      center=[0,1,2].map(i=>axes.reduce((sum,axis,j)=>sum+axis[i]*anchor[j],0));
      gl.viewport(0,0,side,side);
      gl.disable(gl.SCISSOR_TEST);gl.depthMask(true);
      gl.activeTexture(gl.TEXTURE0);
      if(before)cast(a,settings,0);
      if(settings.split<1||fixed)cast(b,settings,settings.plants);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    }
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,before?a.texture:b.texture);
    gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,b.texture);
    gl.activeTexture(gl.TEXTURE0);
    return {enabled,calls,triangles,center};
  }
  return {available,update,bytes:2*side*side*4};
}

export function groupVisible(group,level,trees){
  if(group===0)return trees;
  if(group===5)return level===0;
  if(group===6)return trees&&level===0;
  if(group===4)return trees&&level===3;
  if(group===3)return level===3;
  return level!==3 && group<=level;
}
