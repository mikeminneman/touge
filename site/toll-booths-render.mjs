import {compileScene} from "./stage-render.js";
import {axes,groundPlane,projection,tangent} from "./toll-booths-model.mjs";

const vertex = `#version 300 es
layout(location=0) in vec3 xyz;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 texcoord;
uniform mat4 clip;
out vec3 p, n;
out vec2 uv;
void main(){
  p=xyz; n=normal; uv=texcoord;
  gl_Position=clip*vec4(p,1.);
}`;
const caster = `#version 300 es
precision highp float;
in vec3 p;
uniform bool contact;
uniform vec2 grade;
void main(){
  if(contact && p.z>dot(grade,p.xy)+.48) discard;
}`;

// The first map resolves the roof, columns and small fittings. A second
// vertical pass clips out overhangs to shade only the feet touching the apron.
const finish = `#version 300 es
precision highp float;
in vec3 p,n;
in vec2 uv;
uniform mat4 sunClip,baseClip;
uniform vec3 sun,eye;
uniform vec2 grade;
uniform bool apron,plan;
uniform highp sampler2DShadow shadow,feet;
uniform sampler2D atlas;
out vec4 pixel;
float sunlight(vec3 norm){
  vec3 q=(sunClip*vec4(p+.018*norm,1.)).xyz*.5+.5;
  if(max(abs(q.x-.5),abs(q.y-.5))>.49 || q.z>=1.) return 1.;
  q.z-=.00012;
  vec2 s=1./vec2(textureSize(shadow,0));
  float light=0.;
  for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++){
    light+=texture(shadow,q+vec3(s*vec2(x,y),0.));
  }
  return light/9.;
}
float contact(){
  vec3 q=(baseClip*vec4(p,1.)).xyz*.5+.5;
  if(max(abs(q.x-.5),abs(q.y-.5))>.48) return 1.;
  float occlusion=0.;
  for(int i=0;i<12;i++){
    float a=float(i)*2.4;
    vec2 d=vec2(cos(a),sin(a))*(.0008+.00065*float(i));
    occlusion+=1.-texture(feet,vec3(q.xy+d,q.z-.0005));
  }
  return 1.-.52*occlusion/12.;
}
float grain(vec2 st){
  vec3 a=fract(vec3(st.xyx)*.1031);
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z)-.5;
}
float line(vec2 pos){
  vec2 d=abs(fract(pos-.5)-.5)/max(fwidth(pos),vec2(.0001));
  return 1.-smoothstep(.08,1.,min(d.x,d.y));
}
void main(){
  vec3 normal=normalize(n);
  vec3 view=normalize(eye-p);
  if(dot(normal,view)<0.)normal=-normal;
  float visibility=sunlight(normal);
  float direct=max(0.,dot(normal,sun))*visibility;
  vec3 albedo;
  float ao;
  if(apron){
    float footprint=max(length(dFdx(p.xy)),length(dFdy(p.xy)));
    float aggregate=.075*grain(floor(p.xy*67.))*(1.-smoothstep(.009,.038,footprint))
                    +.037*grain(floor(p.xy*16.))*(1.-smoothstep(.035,.12,footprint))
                    +.022*grain(gl_FragCoord.xy);
    albedo=vec3(.405,.421,.428)+aggregate;
    if(plan) albedo+=.058*line(p.xy)+.116*line(p.xy*.2);
    ao=contact();
  }else{
    albedo=texture(atlas,uv).rgb;
    ao=mix(.69,1.,smoothstep(0.,.66,p.z-dot(p.xy,grade)));
  }
  vec3 bounce=mix(vec3(.55,.535,.515),vec3(.625,.67,.73),.5+.5*normal.z);
  float gloss=pow(max(dot(normal,normalize(sun+view)),0.),30.);
  vec3 lit=albedo*(bounce+direct*vec3(.53,.49,.41))*ao;
  lit+=direct*gloss*(apron?.029:.073);
  float fog=smoothstep(12.,64.,length(p.xy));
  pixel=vec4(mix(lit,vec3(.823,.865,.878),fog),1.);
}`;

function depthTarget(gl,side){
  const texture=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,side,side);
  for(const [key,value] of [
    [gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],
    [gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE],[gl.TEXTURE_COMPARE_FUNC,gl.LEQUAL]
  ]) gl.texParameteri(gl.TEXTURE_2D,key,value);
  const buffer=gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER,buffer);
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,texture,0);
  gl.drawBuffers([gl.NONE]);
  gl.readBuffer(gl.NONE);
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)
    throw Error("Shadow depth buffer unavailable.");
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  return {buffer,texture,side};
}

function geometry(gl,{group,points,faces,texture}){
  const vao=gl.createVertexArray();
  gl.bindVertexArray(vao);
  for(const [target,data] of [[gl.ARRAY_BUFFER,points],[gl.ELEMENT_ARRAY_BUFFER,faces]]){
    gl.bindBuffer(target,gl.createBuffer());
    gl.bufferData(target,data,gl.STATIC_DRAW);
  }
  for(const [id,size,offset] of [[0,3,0],[1,3,12],[2,2,24]]){
    gl.enableVertexAttribArray(id);
    gl.vertexAttribPointer(id,size,gl.FLOAT,false,32,offset);
  }
  gl.bindVertexArray(null);
  return {vao,group,texture,count:faces.length};
}

export function studio(canvas){
  const gl=canvas.getContext("webgl2",{antialias:true,alpha:false});
  if(!gl) throw Error("This model needs WebGL 2.");
  const depth=compileScene(gl,vertex,caster), scene=compileScene(gl,vertex,finish);
  const at=(program,key)=>gl.getUniformLocation(program,key);
  const sun={yaw:-27,tilt:47,target:[0,0,3],distance:40,ortho:true};
  const overhead={...sun,tilt:90,yaw:0};
  const sunClip=projection(sun,1,21,1,80),baseClip=projection(overhead,1,16,1,80);
  const shadow=depthTarget(gl,2048),feet=depthTarget(gl,1024);
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(.823,.865,.878,1);
  gl.useProgram(scene);
  gl.uniform3fv(at(scene,"sun"),axes(sun.yaw,sun.tilt).back);
  gl.uniformMatrix4fv(at(scene,"sunClip"),false,sunClip);
  gl.uniformMatrix4fv(at(scene,"baseClip"),false,baseClip);
  gl.uniform1i(at(scene,"atlas"),0);
  gl.uniform1i(at(scene,"shadow"),1);
  gl.uniform1i(at(scene,"feet"),2);
  function texture(image){
    const result=gl.createTexture();
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D,result);
    // First row in the atlas corresponds to v=0 in the model.
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
    gl.generateMipmap(gl.TEXTURE_2D);
    const ext=gl.getExtension("EXT_texture_filter_anisotropic");
    if(ext)gl.texParameterf(gl.TEXTURE_2D,ext.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(8,gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    return result;
  }
  function build(station,rows){
    const ground=geometry(gl,{...groundPlane(station.ground),group:"apron",texture:rows[0].texture});
    return {station,ground,rows,meshes:rows.map(row=>geometry(gl,row))};
  }
  function draw(mesh){
    gl.bindVertexArray(mesh.vao);
    gl.drawElements(gl.TRIANGLES,mesh.count,gl.UNSIGNED_INT,0);
  }
  let previous,covered,framed;
  function render(model,camera,roof,frame){
    const {station,meshes,ground}=model;
    const visible=meshes.filter(m=>(roof||m.group!=="roof")&&(frame||m.group!=="frame"));
    if(previous!==model||covered!==roof||framed!==frame){
      gl.useProgram(depth);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1,1);
      gl.uniform2fv(at(depth,"grade"),station.ground);
      for(const [target,clip] of [[shadow,sunClip],[feet,baseClip]]){
        gl.bindFramebuffer(gl.FRAMEBUFFER,target.buffer);
        gl.viewport(0,0,target.side,target.side);
        gl.clear(gl.DEPTH_BUFFER_BIT);
        gl.uniformMatrix4fv(at(depth,"clip"),false,clip);
        gl.uniform1i(at(depth,"contact"),+(target===feet));
        visible.forEach(draw);
      }
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      previous=model;covered=roof;framed=frame;
    }
    gl.useProgram(scene);
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix4fv(at(scene,"clip"),false,projection(camera,canvas.width/canvas.height));
    const {back}=axes(camera.yaw,camera.tilt);
    gl.uniform3fv(at(scene,"eye"),camera.target.map((v,i)=>v+camera.distance*back[i]));
    gl.uniform2fv(at(scene,"grade"),station.ground);
    gl.uniform1i(at(scene,"plan"),+(camera.ortho&&camera.tilt===90));
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,shadow.texture);
    gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,feet.texture);
    gl.activeTexture(gl.TEXTURE0);
    for(const mesh of [ground,...visible]){
      gl.uniform1i(at(scene,"apron"),+(mesh===ground));
      gl.bindTexture(gl.TEXTURE_2D,mesh.texture);
      draw(mesh);
    }
    return {pixelsPerMetre:canvas.clientHeight/(2*camera.distance*tangent)};
  }
  return {texture,build,render};
}
