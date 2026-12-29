// Minami grass. Meshes, scale and quaternions are ESU. Camera and pivots are ENU.
import {compileScene} from "./stage-render.js";

const vertex=`#version 300 es
layout(location=0) in vec3 esu;
layout(location=1) in vec2 uv;
layout(location=2) in vec3 pivot;
layout(location=3) in vec4 q;
layout(location=4) in vec3 scale;
uniform vec3 eye,forward,right,up,footprint;
uniform vec2 focal;
uniform sampler2D canopy;
out vec2 tex;
out float light;
flat out float fade;
void main(){
  vec3 v=esu*scale;
  v+=2.*cross(q.xyz,cross(q.xyz,v)+q.w*v);
  vec3 p=pivot-eye+v*vec3(1.,-1.,1.);
  float depth=dot(p,forward);
  gl_Position=vec4(vec2(dot(p,right),dot(p,up))*focal,.24-depth,depth);
  tex=uv;
  float sun=.87+.16*smoothstep(.0,.9,esu.z);
  float under=textureLod(canopy,(pivot.xy-footprint.xy)/footprint.z,0.).r;
  light=sun*(.92+.14*fract(q.z*33.17))*(1.-.36*under);
  fade=1.-smoothstep(100.,150.,length(pivot-eye));
}`;
const fragment=`#version 300 es
precision highp float;
in vec2 tex;
in float light;
flat in float fade;
uniform sampler2D blades,surface,spec;
out vec4 pixel;
void main(){
  vec4 leaf=texture(blades,tex);
  vec4 nr=texture(surface,tex);
  float highlight=texture(spec,tex).r;
  if(leaf.a<.10)discard;
  if(fade<1. && fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))>fade)discard;
  // Browser light on the two sides of the folded blades. No wind or interaction.
  vec2 fold=nr.xy*2.-1.;
  float direct=1.+dot(fold,vec2(-.19,.18));
  vec3 rgb=leaf.rgb*light*direct+vec3(.14,.13,.09)*highlight*(1.-nr.a);
  pixel=vec4(rgb,1.);
}`;

export function textureLevels(compressed) {
  const levels=[];
  let at=0;
  for(const [index,width] of [1024,512,512].entries()){
    for(let n=width,mip=0;n;n>>=1,mip++){
      const length=compressed?Math.ceil(n/4)**2*(index===2?8:16):4*n*n;
      levels.push({index,mip,n,at,length});
      at+=length;
    }
  }
  return levels;
}

function textures(gl,program,bytes,ext){
  const levels=textureLevels(!!ext),last=levels.at(-1);
  if(bytes.length!==last.at+last.length)throw Error("Incomplete grass textures");
  for(const [index,name] of ["blades","surface","spec"].entries()){
    gl.activeTexture(gl.TEXTURE3+index);
    gl.uniform1i(gl.getUniformLocation(program,name),3+index);
    const target=gl.TEXTURE_2D;
    gl.bindTexture(target,gl.createTexture());
    for(const {mip,n,at,length} of levels.filter(v=>v.index===index)){
      const data=bytes.subarray(at,at+length);
      if(ext){
        const fmt=index===2?ext.COMPRESSED_RGB_S3TC_DXT1_EXT:ext.COMPRESSED_RGBA_S3TC_DXT5_EXT;
        gl.compressedTexImage2D(target,mip,fmt,n,n,0,data);
      }else gl.texImage2D(target,mip,gl.RGBA8,n,n,0,gl.RGBA,gl.UNSIGNED_BYTE,data);
    }
    gl.texParameteri(target,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(target,key,gl.CLAMP_TO_EDGE);
  }
  gl.activeTexture(gl.TEXTURE0);
}

function upload(gl,mesh,capacity){
  const vao=gl.createVertexArray();
  gl.bindVertexArray(vao);
  function attr(id,n,stride,offset){
    gl.enableVertexAttribArray(id);
    gl.vertexAttribPointer(id,n,gl.FLOAT,false,stride*4,offset*4);
    if(id>=2)gl.vertexAttribDivisor(id,1);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(mesh.pos.flatMap((p,i)=>
    [...p.map(v=>v*.01),...mesh.uv[i]])),gl.STATIC_DRAW);
  attr(0,3,5,0);attr(1,2,5,3);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(mesh.indices),gl.STATIC_DRAW);
  const buffer=gl.createBuffer(),packed=new Float32Array(capacity*10);
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,packed.byteLength,gl.DYNAMIC_DRAW);
  attr(2,3,10,0);attr(3,4,10,3);attr(4,3,10,7);
  return rows=>{
    if(!rows.length)return 0;
    for(let i=0;i<rows.length;i++)packed.set(rows[i],10*i);
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferSubData(gl.ARRAY_BUFFER,0,packed,0,rows.length*10);
    gl.drawElementsInstanced(gl.TRIANGLES,mesh.indices.length,gl.UNSIGNED_SHORT,0,rows.length);
    return rows.length*mesh.indices.length/3;
  };
}

export function bins(rows,pose,fov,aspect,fixed){
  const groups=[[],[],[]];
  const tx=Math.tan(fov*Math.PI/360),ty=tx/aspect;
  const dx=Math.hypot(1,tx),dy=Math.hypot(1,ty);
  const [ex,ey,ez]=pose.eye;
  for(const p of rows){
    const x=p[0]-ex,y=p[1]-ey,z=p[2]-ez;
    const d2=x*x+y*y+z*z;
    if(d2>=150*150)continue;
    // Conservative sphere around the planted pivot, includes tilted and scaled blades.
    const r=1.8*Math.max(p[7],p[8],p[9]);
    const dot=v=>v[0]*x+v[1]*y+v[2]*z;
    const depth=dot(pose.forward);
    if(depth+r<.12||Math.abs(dot(pose.right))>tx*depth+dx*r||
      Math.abs(dot(pose.up))>ty*depth+dy*r)continue;
    const size=1.47*Math.max(p[7],p[8],p[9])/(tx*Math.max(.12,Math.sqrt(d2)));
    groups[fixed||size>=.105?0:size>=.043?1:2].push(p);
  }
  return groups;
}

export function grassRenderer(gl,field,bytes,ext){
  const stage=gl.getParameter(gl.CURRENT_PROGRAM);
  // stageRenderer owns sampler 1 and the tree-shadow footprint.
  const footprint=gl.getUniform(stage,gl.getUniformLocation(stage,"footprint"));
  const program=compileScene(gl,vertex,fragment);
  const location=name=>gl.getUniformLocation(program,name);
  const axes=["eye","forward","right","up"].map(k=>[k,location(k)]);
  const focal=location("focal");
  textures(gl,program,bytes,ext);
  gl.uniform3fv(location("footprint"),footprint);
  gl.uniform1i(location("canopy"),1);
  const meshes=field.meshes.map(m=>upload(gl,m,field.count));
  function restore(){
    gl.disable(gl.SCISSOR_TEST);gl.bindVertexArray(null);
    gl.bindBuffer(gl.ARRAY_BUFFER,null);gl.useProgram(stage);
  }
  restore();
  return (pose,fov,fixed,lo,hi)=>{
    const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
    const groups=bins(field.patches,pose,fov,w/h,fixed);
    let triangles=0;
    gl.useProgram(program);gl.disable(gl.POLYGON_OFFSET_FILL);
    try {
      const left=Math.round(w*lo);
      gl.enable(gl.SCISSOR_TEST);gl.scissor(left,0,Math.round(w*hi)-left,h);
      for(const [k,u] of axes)gl.uniform3fv(u,pose[k]);
      const f=1/Math.tan(fov*Math.PI/360);
      gl.uniform2f(focal,f,f*w/h);
      meshes.forEach((mesh,i)=>{triangles+=mesh(groups[i]);});
    } finally {restore();}
    const counts=groups.map(g=>g.length);
    return {counts,triangles,patches:counts.reduce((a,b)=>a+b,0)};
  };
}
