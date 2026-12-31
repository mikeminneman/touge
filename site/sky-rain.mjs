// Rain is a camera study only. Positions are local east, north and up metres.
// No emitter follows the car. The camera only chooses a window of lattice IDs.
import {compileScene} from "./stage-render.js";
import {windFrame,windPeriod} from "./sky-wind.mjs";

export const rainExposure=1/96;
// 4.201 road, lining paint and dark edge tarmac only. All other surfaces
// can stop a drop, including the tops of roadside posts in slot 3.
export const rainSurfaces=Object.freeze([2,6,11]);
const side=640,extent=80,halfZ=64;
const width=56,levels=10,pitch=1.125,slab=4;
const count=width*width*levels;
const modes=[112,120,128,136]; // falls of exactly 7, 7.5, 8 or 8.5 m/s
const bytes=side*side*8;

export function rainFrame(eye,phase=0,wind=0){
  if(eye?.length!==3||!eye.every(Number.isFinite))throw new RangeError("Invalid rain origin");
  // Use the same phase for still foliage, so rain still falls in calm air.
  const [clock]=windFrame(phase,1);
  const [,amount,x,y]=windFrame(phase,wind);
  const drift=[.24*amount*x,.24*amount*y];
  // Round to an integer number of map texels IN the plane of falling rain.
  // Walking up a slope must never shift the footprint of a shelter.
  const plane=drift.map((s,i)=>eye[i]+s*eye[2]);
  const centre=[...plane,eye[2]].map(z=>Math.round(z/4)*4);
  const first=plane.map(z=>Math.floor(z/pitch)-width/2);
  return {clock,drift,centre,first,key:[...centre,...drift].join("/")};
}

// CPU reference for the same world IDs as the vertex shader. Inputs identify
// an absolute column and falling slab, not an index relative to a camera.
function scramble(x){
  x^=x>>>16;
  x=Math.imul(x,0x7feb352d);
  x^=x>>>15;
  x=Math.imul(x,0x846ca68b);
  return (x^(x>>>16))>>>0;
}
const unit=x=>(scramble(x)>>>8)/16777216;

export function dropAt(frame,x,y,k){
  const column=scramble(Math.imul(x,2654435761)^Math.imul(y,2246822519));
  const period=modes[column&3];
  const rate=slab*period/windPeriod;
  const id=((k%period)+period)%period;
  const seed=scramble(column^Math.imul(id,3266489917));
  const [u,v]=[x,y].map((p,i)=>pitch*(p+.02+.96*unit(seed+i)));
  const z=(k+unit(seed+2))*slab-frame.clock*rate;
  const [dx,dy]=frame.drift;
  return {plane:[u,v],position:[u-z*dx,v-z*dy,z],velocity:[dx*rate,dy*rate,-rate],period};
}

const shelterVertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 position;
layout(location=4) in float source;
uniform vec3 centre;
uniform vec2 drift;
out vec3 point;
flat out int slot;
void main(){
  point=position;slot=int(source+.5);
  vec2 q=position.xy+position.z*drift;
  gl_Position=vec4((q-centre.xy)/${extent/2}.,(position.z-centre.z)/${halfZ}.,1.);
}`;

// One top surface per falling line. Store relative height in two channels,
// normal in the two remaining channels. Reserve one bit for safe impacts.
const shelterFragment=`#version 300 es
precision highp float;
in vec3 point;
flat in int slot;
out vec4 info;
void main(){
  vec3 N=normalize(cross(dFdx(point),dFdy(point)));
  if(N.z<0.)N=-N;
  bool road=(${rainSurfaces.map(n=>"slot=="+n).join("||")})&&N.z>.80;
  vec2 en=floor((.5+.5*N.xy)*vec2(127.,255.)+.5);
  float code=floor(gl_FragCoord.z*65534.+.5)+1.;
  info=vec4(floor(code/256.),mod(code,256.),en.x+(road?128.:0.),en.y)/255.;
}`;

const dropVertex=`#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
uniform sampler2D shelter;
uniform vec3 eye,forward,right,up,olderEye,olderForward,olderRight,olderUp;
uniform vec3 centre;
uniform vec2 drift,focal,frameSize;
uniform ivec2 first;
uniform float phase,strength;
uniform bool drops,splashes;
out vec2 uv;
flat out vec4 style;
const int columns=${width};
const int cells=${side};
const float scale=${side/extent}.;
const float planeHalf=${extent/2}.;
const float altitude=${halfZ}.;

uint hash32(uint x){
  x^=x>>16u; x*=0x7feb352du;
  x^=x>>15u; x*=0x846ca68bu;
  return x^(x>>16u);
}
float random01(uint x){return float(hash32(x)>>8u)*(1./16777216.);}
vec4 column(ivec2 index){
  return floor(texelFetch(shelter,index,0)*255.+.5);
}
float top(vec4 data){
  return centre.z+altitude*((data.x*256.+data.y-1.)/32767.-1.);
}
vec4 project(vec3 p){
  vec3 v=p-eye;
  float z=dot(v,forward);
  return vec4(vec2(dot(v,right),dot(v,up))*focal,.24-z,z);
}
void main(){
  // Rejected quads degenerate outside the clip volume.
  gl_Position=vec4(0.,0.,2.,1.);uv=vec2(0.);style=vec4(0.);
  int i=gl_InstanceID;
  ivec2 cell=first+ivec2(i%columns,(i/columns)%columns);
  uint col=hash32(uint(cell.x)*2654435761u^uint(cell.y)*2246822519u);
  int period=112+8*int(col&3u);
  float speed=float(period)*(${slab}./${windPeriod}.);
  int k=int(floor((eye.z+phase*speed)/${slab}.))+i/(columns*columns)-${levels/2};
  uint id=uint(k-period*int(floor(float(k)/float(period))));
  uint seed=hash32(col^id*3266489917u);
  vec2 q=${pitch}*(vec2(cell)+.02+.96*vec2(random01(seed),random01(seed+1u)));
  float z=(float(k)+random01(seed+2u))*${slab}.-phase*speed;
  vec3 head=vec3(q-drift*z,z);
  vec3 delta=head-eye;
  float dist=length(delta);
  if(dist>24.||abs(delta.z)>15.4||dot(delta,forward)<.52)return;
  float fade=(1.-smoothstep(16.,24.,dist))*(1.-smoothstep(11.,15.4,abs(delta.z)));
  fade*=smoothstep(.85,2.65,dist);
  if(fade<=0.)return;
  vec2 ij=(q-centre.xy+planeHalf)*scale;
  if(any(lessThan(ij,vec2(1.)))||any(greaterThanEqual(ij,vec2(cells-1))))return;
  ivec2 index=ivec2(ij);
  vec4 hit=column(index);
  if(hit.r+hit.g<.5)return;
  vec2 off=fract(ij)-.5;
  ivec2 stepTo=ivec2(sign(off));
  float z0=top(hit);
  // Also check the closest neighbouring samples at eaves. Avoid making
  // airborne points visible again when they pass a thin canopy edge.
  float cap=max(max(z0,top(column(index+ivec2(stepTo.x,0)))),
     max(top(column(index+ivec2(0,stepTo.y))),top(column(index+stepTo))));
  vec2 corner=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));
  float variation=random01(seed+3u);
  if(z<=cap+.023){
    if(!splashes||hit.b<128.||dist>17.||cap>z0+.055)return;
    vec2 en=2.*vec2(hit.b-128.,hit.a)/vec2(127.,255.)-1.;
    vec3 N=vec3(en,sqrt(max(.001,1.-dot(en,en))));
    // Intersection of this exact inclined line with the local road plane.
    float surface=z0-dot(en,off/scale)/max(.5,N.z-dot(en,drift));
    float life=.108+.055*variation;
    float age=(surface-z)/speed;
    if(age<0.||age>=life)return;
    float t=age/life;
    float jump=4.905*age*(life-age);
    float spread=.014+age*(.22+.19*variation);
    vec3 origin=vec3(q-drift*surface,surface);
    vec3 side=normalize(right-dot(right,N)*N);
    uv=vec2(2.*corner.x-1.,corner.y);
    vec3 bloom=origin+side*(spread*uv.x)+N*(.003+(.010+1.35*jump)*uv.y);
    gl_Position=project(bloom);
    float a=strength*fade*(1.-smoothstep(10.,17.,dist))*sin(t*3.14159);
    style=vec4(.385*a,variation,1.,t);
    return;
  }
  if(!drops)return;
  vec3 tail=head+vec3(-drift,1.)*(speed*${rainExposure});
  vec3 old=tail-olderEye;
  float oldZ=dot(old,olderForward);
  if(oldZ<.38)return;
  vec4 now=project(head);
  vec2 start=now.xy/now.w;
  vec2 finish=focal*vec2(dot(old,olderRight),dot(old,olderUp))/oldZ;
  vec2 pixels=(finish-start)*(.5*frameSize);
  float span=length(pixels);
  if(span<.32)return;
  vec2 along=pixels/span;
  vec2 across=vec2(-along.y,along.x);
  float halfWidth=clamp(.65+2.1*frameSize.y/900./dist,.65,1.45);
  float amount=corner.y*min(1.,32./span);
  uv=vec2(corner.x*2.-1.,corner.y);
  vec2 ndc=mix(start,finish,amount)+2.*uv.x*across*halfWidth/frameSize;
  float depth=mix(now.w,oldZ,amount);
  gl_Position=vec4(ndc*depth,.24-depth,depth);
  float dim=clamp(1.5-.060*dist,.25,1.);
  float blur=clamp(sqrt(10./span),.44,1.);
  float beam=.169+.102*variation;
  style=vec4(beam*dim*blur*strength*fade,variation,0.,0.);
}`;

const dropFragment=`#version 300 es
precision highp float;
in vec2 uv;
flat in vec4 style;
out vec4 frag;
void main(){
  float x=uv.x,y=uv.y;
  float a=style.x;
  if(style.z>.5){
    // Two small asymmetric jets and a lower, fading central bead.
    float z=abs(x+.27*(style.y-.5));
    float slant=1.+.95*sign(x)*(style.y-.5);
    float arc=.13+slant*z*(1.33-z*.62);
    float edge=(1.-smoothstep(.46,.97,z))*smoothstep(.0,.23,z);
    float mist=edge*(1.-smoothstep(.035,.31,abs(y-arc)));
    float bead=length(vec2(2.*x+.8*(style.y-.5),y-.69));
    float jet=.55*mist+.72*(1.-smoothstep(.04,.30,bead));
    float base=(1.-smoothstep(.02,.6,y))*(1.-smoothstep(.04,.93,z));
    a*=max(base*(1.-.75*style.w),jet);
  }else{
    a*=(1.-smoothstep(.13,1.,abs(x)))*smoothstep(0.,.19,y)*(1.-smoothstep(.48,1.,y));
  }
  frag=vec4(.735,.792,.842,a);
}`;

// Conservative sheared box. No camera clipping here, because an unseen roof
// can shelter the visible road. Draw all local static triangles continuously.
export function shelterRanges(tile,frame){
  if(tile.sky||!tile.geo||tile.dist>96)return [];
  const {centre,drift}=frame,out=[];
  for(const {box:b,first,count:n} of tile.geo.parts){
    if(b[7]<centre[2]-halfZ||b[4]>centre[2]+halfZ)continue;
    let hit=true;
    for(let i=0;i<2;i++){
      const a=drift[i]*b[4],z=drift[i]*b[7];
      if(b[2+i]+Math.min(a,z)>centre[i]+extent*.5||
         b[5+i]+Math.max(a,z)<centre[i]-extent*.5)hit=false;
    }
    if(!hit)continue;
    const previous=out.at(-1);
    if(previous&&previous[0]+previous[1]===first)previous[1]+=n;
    else out.push([first,n]);
  }
  return out;
}

function build(gl,vertex,fragment,names){
  const id=compileScene(gl,vertex,fragment);
  const u=Object.fromEntries(names.split(" ").map(k=>[k,gl.getUniformLocation(id,k)]));
  return {id,u};
}

// Only the draw framebuffer is changed. Scissor and colour masks are lifted
// for the shelter pass and reinstated before drawing the visible drops.
function preserve(gl){
  const get=k=>gl.getParameter(k);
  const caps=[gl.DEPTH_TEST,gl.CULL_FACE,gl.SCISSOR_TEST,gl.DITHER,gl.BLEND,gl.SAMPLE_ALPHA_TO_COVERAGE];
  const enabled=caps.map(c=>gl.isEnabled(c));
  const frame=get(gl.DRAW_FRAMEBUFFER_BINDING),rbo=get(gl.RENDERBUFFER_BINDING);
  const viewport=get(gl.VIEWPORT),mask=get(gl.COLOR_WRITEMASK);
  const program=get(gl.CURRENT_PROGRAM),vao=get(gl.VERTEX_ARRAY_BINDING);
  const depth=get(gl.DEPTH_FUNC),writes=get(gl.DEPTH_WRITEMASK);
  const blend=[gl.BLEND_SRC_RGB,gl.BLEND_DST_RGB,gl.BLEND_SRC_ALPHA,gl.BLEND_DST_ALPHA].map(get);
  const equation=[get(gl.BLEND_EQUATION_RGB),get(gl.BLEND_EQUATION_ALPHA)];
  const active=get(gl.ACTIVE_TEXTURE);
  gl.activeTexture(gl.TEXTURE0);
  const tex=get(gl.TEXTURE_BINDING_2D);
  function toggle(k,yes){if(yes)gl.enable(k);else gl.disable(k);}
  function target(){
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,frame);
    gl.viewport(...viewport);
    gl.colorMask(...mask);
    toggle(gl.SCISSOR_TEST,enabled[2]);
    toggle(gl.DITHER,enabled[3]);
  }
  function restore(){
    target();
    gl.bindRenderbuffer(gl.RENDERBUFFER,rbo);
    gl.depthMask(writes);gl.depthFunc(depth);
    gl.blendFuncSeparate(...blend);
    gl.blendEquationSeparate(...equation);
    caps.forEach((k,i)=>toggle(k,enabled[i]));
    gl.useProgram(program);
    gl.bindVertexArray(vao);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.activeTexture(active);
  }
  return {restore,target};
}

export function createRain(gl){
  let tex,fb,rb,shelter,streaks,cached="",failed=false;
  const zero=new Float32Array(4);
  function dispose(){
    if(tex)gl.deleteTexture(tex);
    if(rb)gl.deleteRenderbuffer(rb);
    if(fb)gl.deleteFramebuffer(fb);
    if(shelter)gl.deleteProgram(shelter.id);
    if(streaks)gl.deleteProgram(streaks.id);
    tex=fb=rb=shelter=streaks=null;
    cached="";
  }
  function setup(){
    shelter=build(gl,shelterVertex,shelterFragment,"centre drift");
    streaks=build(gl,dropVertex,dropFragment,
      "eye forward right up olderEye olderForward olderRight olderUp focal frameSize shelter centre drift first phase strength drops splashes");
    gl.uniform1i(streaks.u.shelter,0);
    tex=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.texStorage2D(gl.TEXTURE_2D,1,gl.RGBA8,side,side);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    rb=gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER,rb);
    gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,side,side);
    fb=gl.createFramebuffer();
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,fb);
    gl.framebufferTexture2D(gl.DRAW_FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);
    gl.framebufferRenderbuffer(gl.DRAW_FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,rb);
    if(gl.checkFramebufferStatus(gl.DRAW_FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){
      dispose();failed=true;
    }
  }
  function capture(tiles,frame,report){
    gl.disable(gl.SCISSOR_TEST);
    gl.disable(gl.DITHER);
    gl.disable(gl.BLEND);
    gl.colorMask(true,true,true,true);
    gl.depthMask(true);
    gl.depthFunc(gl.GEQUAL);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,fb);
    gl.viewport(0,0,side,side);
    gl.clearBufferfv(gl.COLOR,0,zero);
    gl.clearBufferfv(gl.DEPTH,0,zero);
    gl.useProgram(shelter.id);
    gl.uniform3fv(shelter.u.centre,frame.centre);
    gl.uniform2fv(shelter.u.drift,frame.drift);
    for(const tile of tiles){
      const parts=shelterRanges(tile,frame);
      if(!parts.length)continue;
      gl.bindVertexArray(tile.geo.vao);
      for(const [start,n] of parts){
        gl.drawElements(gl.TRIANGLES,n,gl.UNSIGNED_INT,start*4);
        report.rainTriangles+=n/3;
        report.rainCalls++;
      }
    }
    report.rainMaps=1;
  }
  function draw(view,tiles,report,{phase=0,wind=0,strength=1,version,previous,drops=true,splashes=true,onShelter=null}={}){
    report.rain=false;
    report.rainCalls=report.rainMaps=report.rainTriangles=0;
    report.rainBytes=tex?bytes:0;
    if(failed||!(strength>0&&strength<=1)||(!drops&&!splashes)||gl.isContextLost())return;
    if(!gl.drawingBufferWidth||!gl.drawingBufferHeight||!gl.isEnabled(gl.DEPTH_TEST)||
       !gl.getParameter(gl.DEPTH_BITS)||!tiles.length)return;
    const frame=rainFrame(view.eye,phase,wind);
    const key=frame.key+"@"+version;
    const saved=preserve(gl);
    try{
      if(!tex)setup();
      if(failed)return;
      gl.disable(gl.CULL_FACE);
      gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
      if(key!==cached||version==null){
        capture(tiles,frame,report);
        cached=key;
      }
      // Borrow the already resolved shelter between the road draw and the
      // air pass. Restore the caller's state before tracing the reflection.
      if(onShelter){
        saved.restore();
        onShelter({texture:tex,frame,strength});
        gl.activeTexture(gl.TEXTURE0);
        gl.disable(gl.CULL_FACE);
        gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
      }
      saved.target();
      gl.depthMask(false);
      gl.depthFunc(gl.GEQUAL);
      gl.enable(gl.BLEND);
      gl.blendEquationSeparate(gl.FUNC_ADD,gl.FUNC_ADD);
      gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ZERO,gl.ONE);
      gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.bindVertexArray(null);
      gl.useProgram(streaks.id);
      const u=streaks.u;
      const old=previous??view;
      for(const name of ["eye","forward","right","up"]){
        const prev="older"+name[0].toUpperCase()+name.slice(1);
        gl.uniform3fv(u[name],view[name]);
        gl.uniform3fv(u[prev],old[name]);
      }
      gl.uniform2f(u.focal,1/view.tx,1/view.ty);
      gl.uniform2f(u.frameSize,gl.drawingBufferWidth,gl.drawingBufferHeight);
      gl.uniform3fv(u.centre,frame.centre);
      gl.uniform2fv(u.drift,frame.drift);
      gl.uniform2iv(u.first,frame.first);
      gl.uniform1f(u.phase,frame.clock);
      gl.uniform1f(u.strength,strength);
      gl.uniform1i(u.drops,+drops);
      gl.uniform1i(u.splashes,+splashes);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,count);
      report.rain=true;
      report.rainBytes=bytes;
      report.rainTriangles+=2*count;
      report.rainCalls++;
      report.maps+=report.rainMaps;
      report.triangles+=report.rainTriangles;
      report.calls+=report.rainCalls;
    }finally{
      saved.restore();
    }
  }
  return {draw,dispose,get resident(){return tex?bytes:0;}};
}
