// Opt-in wet-road study for the local Skyline viewer. No changes to geometry,
// physical grip, shadows or the sky. Render the full candidate before any wipe.
import {visible} from "./art-pass-model.mjs";
import {noise} from "./art-pass-shaders.mjs";
import {impactShader} from "./sky-impact.mjs";
import {wetGrainMirror} from "./sky-wetgrain.mjs";
import {compileScene} from "./stage-render.js";
import {groundVertex,groundFragment} from "./growth-shaders.mjs";
import {directional} from "./sky-shadow.mjs";
import {runoffGLSL} from "./sky-runoff.mjs";

// Match the main vertex stage exactly. Even a mathematically equivalent
// projection can round differently and produce EQUAL-test bands under MSAA.
const [vertex]=directional(groundVertex,groundFragment,"ground");

const fragment=`#version 300 es
precision highp float;
precision highp sampler2D;
in vec3 xyz,n;
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
uniform sampler2D photo,rangeMap;
uniform bool ranges;
uniform float strength;
uniform float edgeFade;
out vec4 frag;
${noise}
${runoffGLSL}
uniform bool impactLive;
${impactShader}

vec2 screen(vec3 p,float z) {
  return .5+.5*focal*vec2(dot(p,right),dot(p,up))/max(.001,z);
}
float edge(vec2 p){
  vec2 inside=min(p,1.-p);
  return smoothstep(.012,.095,min(inside.x,inside.y));
}
float depth(vec2 uv){
  // Same reversed-Z projection as the camera, near plane = 12 cm.
  return .12/max(1e-7,texture(rangeMap,uv).r);
}

// Trace in projected space. Accept a forward crossing only when its depth
// is plausible. Dark roadside occluders nearer than the receiver cannot be
// a reflection of an object ahead. No screen-edge clamping into long streaks.
vec3 trace(vec3 v,vec3 ray){
  float a=dot(v,forward), b=dot(ray,forward);
  if(b<.04)return vec3(0.);
  vec2 far=screen(v+ray*190.,a+b*190.);
  if(!ranges)return vec3(far,.54*edge(far));
  vec2 rec=screen(v,a);
  float travel=length((far-rec)*vec2(textureSize(photo,0)));
  float lengthRay=clamp(1.7*a/(b*max(2.,travel-1.7)),.65,8.);
  float previous=lengthRay*.46;
  for(int i=0;i<16;i++){
    float z=a+b*lengthRay;
    vec2 uv=screen(v+ray*lengthRay,z);
    if(edge(uv)==0.)return vec3(0.);
    float found=depth(uv);
    if(found<z){
      if(found<=a+.07)return vec3(0.);
      float left=previous,rightT=lengthRay;
      for(int j=0;j<4;j++){
        float m=(left+rightT)*.5;
        float mz=a+b*m;
        if(depth(screen(v+m*ray,mz))<mz)rightT=m;else left=m;
      }
      z=a+b*rightT;
      uv=screen(v+ray*rightT,z);
      found=depth(uv);
      float tolerance=.33+.036*z;
      float valid=1.-.84*smoothstep(tolerance*.7,tolerance*2.5,abs(z-found));
      valid*=smoothstep(.09,.72,found-a);
      return vec3(uv,edge(uv)*valid);
    }
    previous=lengthRay;
    lengthRay=lengthRay*1.394+.195;
  }
  float fallback=smoothstep(a+b*115.,a+b*185.,depth(far));
  return vec3(far,.76*edge(far)*fallback);
}

void main(){
  vec3 v=xyz-eye;
  float dist=length(v);
  vec3 N=normalize(n);
  if(N.z<0.)N=-N;
  vec2 p=xyz.xy;
  float footprint=max(length(dFdx(p)),length(dFdy(p)));
  vec3 rippleDx=dFdx(xyz),rippleDy=dFdy(xyz);
  if(abs(N.z)<.7||dist>102.)discard;
  float near=1.-smoothstep(.02,.115,footprint);
  float mid=1.-smoothstep(.11,.48,footprint);
  float pools=.48*noise(p*.47)+.31*noise(p*.183)+.21*noise(p*1.4);
  float aggregate=.56*(noise(p*6.7)-.5)*mid+.44*(noise(p*37.8)-.5)*near;
  float pocket=0.;
  if(runoffStudy){
    vec2 filmData=runoffWater(pools,strength/.82,aggregate);
    pools=filmData.x;
    pocket=filmData.y;
    aggregate*=1.-.87*pocket;
    if(pocket>0.)N=normalize(mix(N,vec3(0.,0.,1.),.96*pocket));
  }
  float wet=smoothstep(.11,.986,strength*.49+pools*.67+.35*aggregate);
  float grain=.58*(noise(p*1.45)-.5)+.42*aggregate;
  if(runoffStudy)grain*=1.-.87*pocket;
  vec3 rayIn=normalize(v);
  float facing=clamp(-dot(N,rayIn),0.,1.);
  if(facing<.001)discard;
  vec3 offset=vec3(.013*aggregate,.018*grain,0.);
  if(impactLive)offset.xy+=surfaceWave(xyz,dist,footprint,wet,rippleDx,rippleDy);
  vec3 ray=reflect(rayIn,normalize(N+offset));
  vec3 hit=trace(v,ray);
  if(hit.z<.001)discard;
  // A vertical smear follows the projected reflected ray. The footprint
  // tapers with distance and is stable in world space while the camera moves.
  vec2 size=vec2(textureSize(photo,0));
  vec2 here=gl_FragCoord.xy/size;
  vec2 projected=(hit.xy-here)*size;
  float span=length(projected);
  vec2 along=projected/max(1.,span);
  vec2 across=vec2(-along.y,along.x);
  float rough=(1.02-.57*wet)*(.82+.41*mid*noise(p*2.15));
  if(runoffStudy)rough*=1.-.69*pocket;
  vec2 blur=along*min(span*.24,rough*size.y*.041)/size;
  vec2 side=across*max(1.,rough*size.y*.0043)/size;
  vec3 c=texture(photo,hit.xy).rgb*.24;
  c+=(texture(photo,hit.xy+blur*.33+side).rgb+texture(photo,hit.xy-blur*.33-side).rgb)*.17;
  c+=(texture(photo,hit.xy+blur*.68-side).rgb+texture(photo,hit.xy-blur*.68+side).rgb)*.13;
  c+=(texture(photo,hit.xy+blur).rgb+texture(photo,hit.xy-blur).rgb)*.08;
  float f=.025+.975*pow(1.-facing,5.);
  float breakup=clamp(.74+.48*grain+.90*mid*aggregate+.38*(pools-.5),.18,1.);
  float factor=(.156+.86*f)*strength*wet*breakup;
  if(runoffStudy)factor*=1.+.16*pocket;
  factor*=hit.z*(1.-smoothstep(59.,102.,dist))*smoothstep(2.,15.,span);
  vec3 base=texelFetch(photo,ivec2(gl_FragCoord.xy),0).rgb;
  vec3 reference=mix(base,vec3(.55,.60,.64),.25+.39*f);
  vec3 result=base+factor*(c-reference);
  if(edgeFade<0.){
    frag=vec4(result,1.);
  }else{
    // Only road samples pass the depth test. Writing a resolved photo here
    // would count the adjacent stripe again. Apply the change to each
    // destination sample, using minimum opacity for a negative component.
    vec3 delta=clamp(result,0.,1.)-base;
    vec3 need=-delta/max(base,vec3(1./255.));
    float alpha=clamp(max(need.r,max(need.g,need.b)),0.,1.);
    frag=vec4(max(delta+alpha*base,vec3(0.)),alpha)*edgeFade;
  }
}`;

export function mirrorRanges(tile,view){
  if(tile.sky||tile.dist>104)return [];
  const [x,y]=view.eye;
  const ranges=[];
  for(const part of tile.geo.parts){
    if(part.slot!==2&&part.slot!==11)continue;
    const b=part.box;
    if(Math.hypot(Math.max(0,b[2]-x,x-b[5]),Math.max(0,b[3]-y,y-b[6]))>104||
        !visible(b,view.clip))continue;
    const tail=ranges.at(-1);
    if(tail&&tail[0]+tail[1]===part.first)tail[1]+=part.count;
    else ranges.push([part.first,part.count]);
  }
  return ranges;
}

function allocate(gl,width,height,format,filter){
  const t=gl.TEXTURE_2D;
  const tex=gl.createTexture();
  gl.bindTexture(t,tex);
  gl.texStorage2D(t,1,format,width,height);
  gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,filter);
  gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,filter);
  gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
  gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  return tex;
}

export function createMirror(gl){
  let program,u,width=0,height=0,photo,ranges,fb;
  // Budget four bytes for the RGB8 image in case the driver expands it.
  const bytes=()=>width*height*(ranges?8:4);
  function release(){
    if(fb)gl.deleteFramebuffer(fb);
    if(photo)gl.deleteTexture(photo);
    if(ranges)gl.deleteTexture(ranges);
    width=height=0;
    photo=ranges=fb=null;
  }
  function resize(w,h){
    release();
    width=w;height=h;
    photo=allocate(gl,w,h,gl.RGB8,gl.LINEAR);
    const bits=gl.getParameter(gl.DEPTH_BITS);
    // A 24-bit default depth buffer with no *exposed* stencil may use
    // D24S8 internally. Never guess the underlying format for a depth blit.
    if(bits!==24||gl.getParameter(gl.STENCIL_BITS)!==8)return;
    gl.activeTexture(gl.TEXTURE1);
    ranges=allocate(gl,w,h,gl.DEPTH24_STENCIL8,gl.NEAREST);
    fb=gl.createFramebuffer();
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,fb);
    gl.framebufferTexture2D(gl.DRAW_FRAMEBUFFER,gl.DEPTH_STENCIL_ATTACHMENT,gl.TEXTURE_2D,ranges,0);
    gl.drawBuffers([gl.NONE]);
    if(gl.checkFramebufferStatus(gl.DRAW_FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){
      gl.deleteFramebuffer(fb);gl.deleteTexture(ranges);
      fb=ranges=null;
    }
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,null);
  }
  function draw(view,tiles,report,{strength=0,depth=true,runoff=false,wetGrain=false,edges=false,impact=null}={}){
    report.mirror=false;
    report.mirrorTriangles=report.mirrorCalls=0;
    report.mirrorBytes=bytes();
    const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
    if(!(strength>0&&strength<=1)||!w||!h||gl.isContextLost())return;
    // A clipped candidate would sample the other side of a comparison.
    if(gl.isEnabled(gl.SCISSOR_TEST)||gl.getParameter(gl.READ_FRAMEBUFFER_BINDING)||
        gl.getParameter(gl.DRAW_FRAMEBUFFER_BINDING)||!gl.isEnabled(gl.DEPTH_TEST)||
        !gl.getParameter(gl.DEPTH_BITS))return;
    const visibleParts=[];
    for(const tile of tiles){
      const blocks=mirrorRanges(tile,view);
      if(blocks.length)visibleParts.push([tile.geo.vao,blocks]);
    }
    if(!visibleParts.length)return;
    const active=gl.getParameter(gl.ACTIVE_TEXTURE);
    const previous=gl.getParameter(gl.CURRENT_PROGRAM);
    const vao=gl.getParameter(gl.VERTEX_ARRAY_BINDING);
    const write=gl.getParameter(gl.DEPTH_WRITEMASK);
    const func=gl.getParameter(gl.DEPTH_FUNC);
    const blend=gl.isEnabled(gl.BLEND);
    // At the tail of a transition the resolved colour in the reflection
    // snapshot differs from individual MSAA samples along road boundaries.
    // Blend back to the destination samples as the film disappears.
    const fade=strength<.10?strength/.10:1;
    const blendState=edges||fade<1?[
      gl.getParameter(gl.BLEND_COLOR),
      gl.getParameter(gl.BLEND_SRC_RGB),gl.getParameter(gl.BLEND_DST_RGB),
      gl.getParameter(gl.BLEND_SRC_ALPHA),gl.getParameter(gl.BLEND_DST_ALPHA),
      gl.getParameter(gl.BLEND_EQUATION_RGB),gl.getParameter(gl.BLEND_EQUATION_ALPHA)]:null;
    gl.activeTexture(gl.TEXTURE1);
    const unit1=gl.getParameter(gl.TEXTURE_BINDING_2D);
    gl.activeTexture(gl.TEXTURE0);
    const unit0=gl.getParameter(gl.TEXTURE_BINDING_2D);
    let unit2;
    try{
      if(!program){
        program=compileScene(gl,vertex,wetGrainMirror(fragment));
        const names="eye forward right up focal photo rangeMap ranges strength edgeFade runoffStudy wetGrain impactLive impactMap impactCentre impactDrift";
        u=Object.fromEntries(names.split(" ").map(k=>[k,gl.getUniformLocation(program,k)]));
        gl.uniform1i(u.photo,0);
        gl.uniform1i(u.rangeMap,1);
      }
      if(w!==width||h!==height)resize(w,h);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D,photo);
      gl.copyTexSubImage2D(gl.TEXTURE_2D,0,0,0,0,0,w,h);
      if(depth&&fb){
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,fb);
        gl.blitFramebuffer(0,0,w,h,0,0,w,h,gl.DEPTH_BUFFER_BIT,gl.NEAREST);
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,null);
      }
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D,ranges||photo);
      gl.useProgram(program);
      for(const k of ["eye","forward","right","up"])gl.uniform3fv(u[k],view[k]);
      gl.uniform2f(u.focal,1/view.tx,1/view.ty);
      gl.uniform1f(u.strength,strength);
      gl.uniform1f(u.edgeFade,edges?fade*fade*(3-2*fade):-1);
      gl.uniform1i(u.runoffStudy,+!!runoff);
      gl.uniform1i(u.wetGrain,+!!wetGrain);
      gl.uniform1i(u.impactLive,+!!impact);
      gl.uniform1i(u.impactMap,impact?2:0);
      if(impact){
        gl.activeTexture(gl.TEXTURE2);
        unit2=gl.getParameter(gl.TEXTURE_BINDING_2D);
        gl.bindTexture(gl.TEXTURE_2D,impact.texture);
        const {centre,clock,drift}=impact.frame;
        gl.uniform4f(u.impactCentre,...centre,clock);
        gl.uniform4f(u.impactDrift,...drift,impact.strength,0);
      }
      gl.uniform1i(u.ranges,+(depth&&!!fb));
      gl.depthMask(false);
      gl.depthFunc(gl.EQUAL);
      if(blendState){
        gl.enable(gl.BLEND);
        gl.blendEquationSeparate(gl.FUNC_ADD,gl.FUNC_ADD);
        if(edges)gl.blendFuncSeparate(gl.ONE,gl.ONE_MINUS_SRC_ALPHA,gl.ZERO,gl.ONE);
        else{
          gl.blendColor(0,0,0,fade*fade*(3-2*fade));
          gl.blendFuncSeparate(gl.CONSTANT_ALPHA,gl.ONE_MINUS_CONSTANT_ALPHA,gl.ZERO,gl.ONE);
        }
      }else if(blend)gl.disable(gl.BLEND);
      for(const [array,ranges] of visibleParts){
        gl.bindVertexArray(array);
        for(const [start,count] of ranges){
          gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,start*4);
          report.mirrorTriangles+=count/3;
          report.mirrorCalls++;
        }
      }
      report.mirror=depth&&fb?"traced":"projected";
      report.mirrorBytes=bytes();
      report.calls+=report.mirrorCalls;
      report.triangles+=report.mirrorTriangles;
    }finally{
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,null);
      gl.depthMask(write);
      gl.depthFunc(func);
      if(blendState){
        gl.blendColor(...blendState[0]);
        gl.blendFuncSeparate(...blendState.slice(1,5));
        gl.blendEquationSeparate(...blendState.slice(5));
        if(!blend)gl.disable(gl.BLEND);
      }else if(blend)gl.enable(gl.BLEND);
      gl.useProgram(previous);
      gl.bindVertexArray(vao);
      if(unit2!==undefined){gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,unit2);}
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,unit1);
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,unit0);
      gl.activeTexture(active);
    }
  }
  function dispose(){
    release();
    if(program)gl.deleteProgram(program);
    program=null;
  }
  return {draw,dispose,get resident(){return bytes();}};
}
