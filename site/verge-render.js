import {camera} from "./stage-model.mjs";
import {compileScene} from "./stage-render.js";
import {sprigs} from "./verge-atlas.mjs";
import {batches, groundMask, shadeSize} from "./verge-model.mjs";

// Crossed and splayed sprays, rooted in ENU. Positions never turn with the eye.
// Each instance has independent colour, yaw, spread and leaf silhouettes.
const vert=`#version 300 es
precision highp float;
layout(location=0) in vec4 root;
layout(location=1) in vec4 variation;
uniform vec3 eye, forward, right, up;
uniform vec2 focal;
uniform int kind;
out vec2 uv;
out vec3 tint;
out float fog;
out float fade;
const vec2 corners[6]=vec2[6](vec2(0,0),vec2(1,0),vec2(0,1),vec2(0,1),vec2(1,0),vec2(1,1));
void main(){
  float card=float(gl_VertexID/6);
  vec2 st=corners[gl_VertexID%6];
  vec3 seed=variation.yzw;
  float range=length(root.xyz-eye);
  float end=kind==0 ? 110. : kind==1 ? 174. : 258.;
  fade=kind==3 ? 1. : 1.-smoothstep(.66*end,end,range);
  if(fade==0.) { gl_Position=vec4(2.,2.,2.,1.); return; }
  float az=seed.x*6.283185+card*2.4;
  vec2 axis=vec2(cos(az),sin(az));
  float roll=fract(card*.38197+seed.z);
  float spread=card<1. ? 0. : (.13+.46*roll);
  float width=card<1. ? .95 : .55+.23*seed.y;
  float top=card<1. ? 1. : .58+.41*fract(roll+seed.y);
  float lateral=(st.x*2.-1.)*width;
  vec2 offset=lateral*axis+vec2(-axis.y,axis.x)*spread*mix(.32,1.,st.y);
  float z=mix(kind==3?0.:-.34,top,st.y);
  vec3 p=root.xyz-eye+vec3(offset*root.w,z*variation.x);
  float depth=dot(p,forward);
  gl_Position=vec4(vec2(dot(p,right),dot(p,up))*focal,.24-depth,depth);
  float tile=float(kind)*2.+floor(roll*2.);
  uv=(vec2(mod(tile,4.),floor(tile*.25))+vec2(st.x,1.-st.y))/vec2(4.,2.);
  float sun=dot(offset,vec2(-.41,-.54));
  float pocket=sin(dot(root.xy,vec2(.53,.29)))+sin(dot(root.xy,vec2(.11,.39)));
  vec3 season=mix(vec3(.82,.90,.87),vec3(1.15,1.,.89),clamp(seed.y+.19*pocket,0.,1.));
  float bright=.79+.25*seed.z+.08*pocket;
  tint=season*bright*(.50+.48*st.y+.18*sun);
  if(kind==3) tint*=vec3(.75,.81,.88);
  if(kind==1) tint*=vec3(.84,.88,.95);
  fog=1.-exp(-.000095*range);
}`;
const frag=`#version 300 es
precision highp float;
uniform sampler2D atlas;
uniform float wipe;
uniform bool aa;
in vec2 uv;
in vec3 tint;
in float fog;
in float fade;
out vec4 pixel;
void main(){
  vec4 texel=texture(atlas,uv);
  float a=smoothstep(.13,.63,texel.a*fade);
  if(gl_FragCoord.x<wipe || a<.02 || (!aa && a<.5)) discard;
  // Mipmaps contain premultiplied pigments. Undo that once for covered samples.
  vec3 rgb=texel.rgb/max(texel.a,.01)*tint;
  rgb=mix(rgb,vec3(dot(rgb,vec3(.213,.715,.072))),.27);
  vec3 col=mix(rgb,vec3(.58,.674,.765),fog);
  pixel=vec4(col,aa?a:1.);
}`;

function upload(gl,write) {
  const t=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,t);
  write();
  for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])
    gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);
  return t;
}

export function vegetation(canvas, {path,trees}, sites) {
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true,premultipliedAlpha:true});
  if(!gl) throw Error("WebGL 2 unavailable. Check browser hardware acceleration.");
  const program=compileScene(gl,vert,frag);
  const uniforms=Object.fromEntries(["eye","forward","up","right","focal","wipe","aa","kind"]
    .map(k=>[k,gl.getUniformLocation(program,k)]));
  const aa=gl.getContextAttributes().antialias && gl.getParameter(gl.SAMPLES)>1;
  gl.uniform1i(uniforms.aa,+aa);
  const {data,extent}=groundMask(sites);
  const contact=upload(gl,()=>gl.texImage2D(gl.TEXTURE_2D,0,gl.RG8,shadeSize,shadeSize,0,
    gl.RG,gl.UNSIGNED_BYTE,data));
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
  const atlas=upload(gl,()=>gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,sprigs()));
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
  const groups=batches(sites,trees).map(({points,...info})=>{
    const vao=gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER,points,gl.STATIC_DRAW);
    for(const i of [0,1]){
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,4,gl.FLOAT,false,32,i*16);
      gl.vertexAttribDivisor(i,1);
    }
    return {vao,...info};
  });
  function draw(settings) {
    if(!settings.planting) return;
    gl.useProgram(program);
    gl.bindTexture(gl.TEXTURE_2D,atlas);
    const pose=camera(path,settings.distance,settings);
    for(const [key,axis] of Object.entries(pose)) gl.uniform3fv(uniforms[key],axis);
    const f=1/Math.tan(settings.fov*Math.PI/360);
    gl.uniform2f(uniforms.focal,f,f*canvas.width/canvas.height);
    gl.uniform1f(uniforms.wipe,canvas.width*settings.split);
    // Keep opaque ground alpha, but allow leaves to cover transparent sky.
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.ONE,gl.ZERO,gl.ONE,gl.ONE);
    if(aa) gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    for(const {vao,kind,cards,count} of groups){
      if(kind && settings.planting===1) continue;
      gl.bindVertexArray(vao);
      gl.uniform1i(uniforms.kind,kind);
      gl.drawArraysInstanced(gl.TRIANGLES,0,6*cards,count);
    }
    gl.disable(gl.BLEND);
    gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
  }
  return {draw,groups,extent,contact,aa};
}
