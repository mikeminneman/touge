// Shared reference vegetation. Keep the hierarchy, extents, overlap and
// silhouettes of the Fuji study, with a single fixed shadow pass for A/B.
import {canopy} from "./fuji-canopy.mjs";
import {sprigs} from "./verge-atlas.mjs";
import {shadowMap,receiver} from "./fuji-shadow.js";
import {compileScene} from "./stage-render.js";
import {visible} from "./art-pass-model.mjs";

const project=`
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
vec4 project(vec3 p){
  vec3 d=p-eye;
  float z=dot(d,forward);
  return vec4(vec2(dot(d,right),dot(d,up))*focal,.24-z,z);
}`;
const vertex=`#version 300 es
layout(location=0) in vec4 root;
layout(location=1) in vec4 form;
uniform int kind;
uniform bool nativePlant;
out vec2 uv;
out vec3 tone,delta;
out float alpha;
${project}
const vec2 corner[6]=vec2[6](vec2(0,0),vec2(1,0),vec2(0,1),vec2(0,1),vec2(1,0),vec2(1,1));
void main(){
  vec2 st=corner[gl_VertexID%6]; float j=float(gl_VertexID/6);
  float distanceTo=length(root.xyz-eye);
  float reach=kind>=6?170.:6500.;
  alpha=1.-smoothstep(.67*reach,reach,distanceTo);
  float a=form.y*6.283185+j*2.4;
  vec2 e=vec2(cos(a),sin(a));
  float t=fract(j*.38197+form.w);
  float drift=j<1.?.0:.13+.46*t;
  float width=j<1.?.95:.55+.23*form.z;
  float top=j<1.?1.:.58+.41*fract(t+form.z);
  vec2 r=e*(st.x*2.-1.)*width+vec2(-e.y,e.x)*drift*mix(.32,1.,st.y);
  float z=st.y*top;
  float mood=sin(dot(root.xy,vec2(.53,.29)))+sin(dot(root.xy,vec2(.11,.39)));
  float sun=dot(r,vec2(.29,-.51));
  vec3 palette=mix(vec3(.73,.82,.78),vec3(1.05,.96,.83),clamp(form.z+.16*mood,0.,1.));
  tone=palette*(.86+.17*form.w+.07*mood)*(.59+.48*st.y+.17*sun);
  uv=(vec2(2.+floor(t*2.),1.)+vec2(st.x,1.-st.y))/vec2(4.,2.);
  if(kind==4||kind==6){
    r=e*(st.x*2.-1.)*(1.-.65*st.y);
    z=st.y;
    tone=vec3(.255,.216,.181)*(.72+.54*form.w);
  }
  vec3 p=root.xyz+vec3(r*root.w,z*form.x);
  if(kind==6)p.xy+=st.y*form.x*form.z*vec2(cos(form.y),sin(form.y));
  delta=p-eye;
  gl_Position=project(p);
}`;
const fragment=`#version 300 es
precision highp float;
uniform sampler2D atlas;
uniform highp int kind;
uniform bool aa;
uniform vec3 eye;
in vec2 uv;
in vec3 tone,delta;
in float alpha;
out vec4 result;
${receiver}
void main(){
  vec4 texel=kind==4||kind==6?vec4(1.):texture(atlas,uv);
  float coverage=smoothstep(.08,.61,texel.a*alpha);
  if(coverage<.02||(!aa&&coverage<.5))discard;
  vec3 rgb=texel.rgb/max(.01,texel.a)*tone;
  float light=visibility(eye+delta+lightAxis*.09,delta);
  rgb=mix(rgb,vec3(dot(rgb,vec3(.21,.72,.07))),.27);
  rgb*=mix(vec3(.66,.73,.81),vec3(1.),light);
  float fog=1.-exp(-.00013*length(delta));
  result=vec4(mix(rgb,vec3(.62,.67,.73),fog),aa?coverage:1.);
}`;

export function clumps(rows){
  const {near,far,branches}=canopy(rows),common=new Set(far);
  const cards=rows=>rows.map(([x,y,z,r,h,,id])=>[x,y,z,r,h,id%997/997,(id>>>6)%941/941,(id>>>12)%883/883]);
  const trunks=rows.map(([x,y,z,h,r])=>[x,y,z-.14,Math.min(.28,.083*r),.7*h,.61,.13,Math.abs(Math.cos(x))]);
  return [{kind:4,cards:3,data:trunks},{kind:6,cards:2,data:branches},
    {kind:3,cards:5,data:cards(far)},{kind:7,cards:5,data:cards(near.filter(a=>!common.has(a)))}];
}

function sphere(box){
  const [i,n,x,y,z,a,b,c]=box;
  return [i,n,(x+a)*.5,(y+b)*.5,(z+c)*.5,Math.hypot(a-x,b-y,c-z)*.5];
}

function pointer(gl,offset){
  gl.vertexAttribPointer(0,4,gl.FLOAT,false,32,offset*32);
  gl.vertexAttribPointer(1,4,gl.FLOAT,false,32,offset*32+16);
}

function instanced(gl,{data,cards,kind}){
  const cells=new Map();
  for(const a of data){
    const id=Math.floor(a[0]/72)+","+Math.floor(a[1]/72);
    if(!cells.has(id))cells.set(id,[]);
    cells.get(id).push(a);
  }
  const points=new Float32Array(data.length*8);
  const boxes=[],ranges=[];
  let start=0;
  for(const rows of cells.values()){
    let loX=Infinity,loY=Infinity,loZ=Infinity,x1=-Infinity,y1=-Infinity,z1=-Infinity;
    const first=start;
    for(const row of rows){
      const [x,y,z,r,h,,slope]=row;
      const width=kind===6?r+h*slope:r;
      loX=Math.min(loX,x-width);loY=Math.min(loY,y-width);loZ=Math.min(loZ,z);
      x1=Math.max(x1,x+width);y1=Math.max(y1,y+width);z1=Math.max(z1,z+h);
      points.set(row,start*8);start++;
    }
    const box=[first,start-first,loX,loY,loZ,x1,y1,z1];
    boxes.push(box);ranges.push(sphere(box));
  }
  const vao=gl.createVertexArray(),buffer=gl.createBuffer();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,points,gl.STATIC_DRAW);
  for(const i of [0,1]){gl.enableVertexAttribArray(i);gl.vertexAttribDivisor(i,1);}
  pointer(gl,0);
  return {vao,buffer,boxes,ranges,level:0,cards,kind,bytes:points.byteLength};
}

export function lightParameters(gl,program){
  const locations=Object.fromEntries(["lightOrigin","baseShade","trialShade","shadows","divider"]
    .map(k=>[k,gl.getUniformLocation(program,k)]));
  return ({enabled,center})=>{
    gl.uniform1i(locations.baseShade,1);gl.uniform1i(locations.trialShade,2);
    gl.uniform1i(locations.shadows,+enabled);
    gl.uniform1f(locations.divider,0);
    gl.uniform3fv(locations.lightOrigin,center);
  };
}

export function forest(gl,rows,batches){
  const groups=clumps(rows).map(g=>instanced(gl,g));
  const atlas=sprigs();
  const texture=gl.createTexture();
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,atlas);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
  gl.generateMipmap(gl.TEXTURE_2D);
  const casts=batches.filter(b=>b.chunks&&[1,2,5,6,13].includes(b.kind))
    .map(b=>({vao:b.vao,ranges:b.chunks.map(sphere)}));
  const shadow=shadowMap(gl,vertex,project,texture,casts,groups);
  const program=compileScene(gl,vertex,fragment);
  const aa=gl.getContextAttributes().antialias&&gl.getParameter(gl.SAMPLES)>1;
  const u=Object.fromEntries(["eye","forward","right","up","focal","aa","kind","atlas"]
    .map(k=>[k,gl.getUniformLocation(program,k)]));
  const light=lightParameters(gl,program);
  function draw(pose,clip,tx,ty,shade,merge=true){
    gl.useProgram(program);
    for(const k of ["eye","forward","right","up"])gl.uniform3fv(u[k],pose[k]);
    gl.uniform2f(u.focal,1/tx,1/ty);
    light(shade);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D,texture);
    gl.uniform1i(u.atlas,0);
    gl.uniform1i(u.aa,+aa);
    if(aa)gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    let calls=0,triangles=0;
    const [px,py,pz]=pose.eye;
    for(const g of groups){
      gl.uniform1i(u.kind,g.kind);
      gl.bindVertexArray(g.vao);gl.bindBuffer(gl.ARRAY_BUFFER,g.buffer);
      let first=-1,count=0;
      const flush=()=>{
        if(!count)return;
        pointer(gl,first);
        gl.drawArraysInstanced(gl.TRIANGLES,0,6*g.cards,count);
        calls++;
      };
      for(let i=0;i<g.boxes.length;i++){
        const [start,n,x,y,z,r]=g.ranges[i];
        if(g.kind>=6&&Math.hypot(px-x,py-y,pz-z)>170+r)continue;
        if(!visible(g.boxes[i],clip))continue;
        if(merge&&start===first+count)count+=n;
        else{flush();first=start;count=n;}
        triangles+=g.cards*2*n;
      }
      flush();
    }
    if(aa)gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    gl.bindVertexArray(null);
    return {calls,triangles};
  }
  return {draw,shadow,bytes:groups.reduce((n,g)=>n+g.bytes,0)+Math.round(16*atlas.width*atlas.height/3)+shadow.bytes};
}
