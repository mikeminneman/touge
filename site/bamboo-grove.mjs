// Minami experiment. Only the two cutout planes have any alpha testing.
import {prototype,thicket,replaceRoots} from "./brush-model.mjs";
import {compileScene} from "./stage-render.js";

const folder="generated/projects/skyline/brush/grove/";
const pins={rows:"f571d6d2fac92185c50d3d5e502cd735f2ba6b42cdb3207f9824a25c705e2d1a",cards:"ba2dc933365515a2d4f21830486aa92daa17d752050fe9056bb145c54010e8f7"};
async function checked(name,pin) {
  const response=await fetch(folder+name);
  if(!response.ok)throw Error("Missing grove file "+name);
  const bytes=await response.arrayBuffer();
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
  if(hash!==pin)throw Error("Changed grove data "+name);
  return bytes;
}

const vs=`#version 300 es
layout(location=0) in vec3 xyz;
layout(location=1) in vec2 yawScale;
layout(location=2) in vec2 rise;
uniform vec3 eye,right,up,forward;
uniform vec2 focal;
uniform bool shade;
out vec2 uv;
flat out float tile;
out float lighting,fade;
const vec2 corner[6]=vec2[6](vec2(-1,0),vec2(1,0),vec2(-1,.62),vec2(1,.62),vec2(-.47,1),vec2(.47,1));
const int triangles[12]=int[12](0,1,2,2,1,3,2,3,4,4,3,5);
void main(){
  vec3 center=xyz-eye;
  float d=length(center);
  float size=yawScale.y;
  vec2 st=corner[triangles[gl_VertexID%12]];
  int plane=gl_VertexID/12;
  float variation=fract(yawScale.x*19.347);
  tile=2.*float(plane)+floor(variation*2.);
  float a=yawScale.x-tile*.78539816;
  vec2 delta=size*1.44*st.x*vec2(cos(a),sin(a));
  float z=st.y*size*1.72;
  uv=vec2(st.x*.5+.5,1.-st.y);
  lighting=.9+variation*.16;
  fade=1.-smoothstep(112.,150.,d);
  if(shade){
    uv=vec2(st.x,st.y*2./.62-1.);
    delta=uv*size*.78;
    z=dot(delta,rise)+.032;
    fade=.49*(1.-smoothstep(35.,58.,d));
  }
  vec3 p=center+vec3(delta,z);
  float depth=dot(p,forward);
  gl_Position=vec4(vec2(dot(p,right),dot(p,up))*focal,.24-depth,depth);
}`;
const fs=`#version 300 es
precision highp float;
in vec2 uv;
flat in float tile;
in float lighting,fade;
uniform sampler2D atlas;
uniform vec2 limits;
uniform bool shade,msaa;
out vec4 pixel;
void main(){
  if(gl_FragCoord.x<limits.x||gl_FragCoord.x>=limits.y)discard;
  if(shade){
    float k=max(0.,1.-dot(uv,uv));
    pixel=vec4(0.,0.,0.,k*k*fade);
    return;
  }
  // Premultiplied colour keeps black texels out of leaf edges at small mips.
  vec4 sampleLeaf=texture(atlas,vec2((tile+uv.x)*.25,uv.y));
  float a=smoothstep(.16,.57,sampleLeaf.a*fade);
  if(a<.04||(!msaa&&a<.5))discard;
  pixel=vec4(lighting*sampleLeaf.rgb/max(.01,sampleLeaf.a),msaa?a:1.);
}`;

function cards(gl,bitmap,capacity) {
  const tex=gl.createTexture(),vao=gl.createVertexArray(),buffer=gl.createBuffer();
  const msaa=gl.getContextAttributes().antialias&&gl.getParameter(gl.SAMPLES)>1;
  const previous=gl.getParameter(gl.CURRENT_PROGRAM),mesh=gl.getParameter(gl.VERTEX_ARRAY_BINDING),
    data=gl.getParameter(gl.ARRAY_BUFFER_BINDING),image=gl.getParameter(gl.TEXTURE_BINDING_2D);
  const program=compileScene(gl,vs,fs);
  gl.bindTexture(gl.TEXTURE_2D,tex);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,bitmap);
  bitmap.close();
  for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAX_LEVEL,6);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,capacity*28,gl.DYNAMIC_DRAW);
  [0,12,20].forEach((offset,i)=>{
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===0?3:2,gl.FLOAT,false,28,offset);gl.vertexAttribDivisor(i,1);
  });
  gl.bindTexture(gl.TEXTURE_2D,image);gl.bindVertexArray(mesh);
  gl.bindBuffer(gl.ARRAY_BUFFER,data);gl.useProgram(previous);
  const u=Object.fromEntries(["eye","right","up","forward","atlas","msaa","limits","shade","focal"].map(k=>[k,gl.getUniformLocation(program,k)]));
  const packed=new Float32Array(capacity*7);
  return function draw(pose,fov,rows,lo,hi,shade=false){
    if(!rows.length)return 0;
    const flags=[gl.BLEND,gl.SAMPLE_ALPHA_TO_COVERAGE,gl.POLYGON_OFFSET_FILL],enabled=flags.map(k=>gl.isEnabled(k));
    const [last,vbo,array,img,depth,a,b,c,d]=[gl.CURRENT_PROGRAM,gl.ARRAY_BUFFER_BINDING,gl.VERTEX_ARRAY_BINDING,
      gl.TEXTURE_BINDING_2D,gl.DEPTH_WRITEMASK,gl.BLEND_SRC_RGB,gl.BLEND_DST_RGB,gl.BLEND_SRC_ALPHA,gl.BLEND_DST_ALPHA].map(k=>gl.getParameter(k));
    try {
      gl.useProgram(program);gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
      for(let i=0;i<rows.length;i++)packed.set(rows[i],7*i);
      gl.bufferSubData(gl.ARRAY_BUFFER,0,packed,0,rows.length*7);
      gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.uniform1i(u.atlas,gl.getParameter(gl.ACTIVE_TEXTURE)-gl.TEXTURE0);
      for(const k of ["eye","right","up","forward"])gl.uniform3fv(u[k],pose[k]);
      const focal=1/Math.tan(fov*Math.PI/360);
      gl.uniform2f(u.focal,focal,focal*gl.drawingBufferWidth/gl.drawingBufferHeight);
      gl.uniform1i(u.shade,+shade);gl.uniform1i(u.msaa,+msaa);
      gl.uniform2f(u.limits,lo*gl.drawingBufferWidth,hi*gl.drawingBufferWidth);
      gl.disable(gl.POLYGON_OFFSET_FILL);
      if(shade){
        gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);gl.enable(gl.BLEND);
        gl.depthMask(false);gl.blendFuncSeparate(gl.ZERO,gl.ONE_MINUS_SRC_ALPHA,gl.ZERO,gl.ONE);
      }else{
        gl.depthMask(true);
        if(msaa){
          gl.enable(gl.BLEND);gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
          gl.blendFuncSeparate(gl.ONE,gl.ZERO,gl.ONE,gl.ONE);
        }else{gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);gl.disable(gl.BLEND);}
      }
      gl.drawArraysInstanced(gl.TRIANGLES,0,shade?6:24,rows.length);
    }finally{
      gl.depthMask(depth);gl.blendFuncSeparate(a,b,c,d);
      flags.forEach((flag,i)=>enabled[i]?gl.enable(flag):gl.disable(flag));
      gl.useProgram(last);gl.bindVertexArray(array);gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bindTexture(gl.TEXTURE_2D,img);
    }
    return (shade?2:8)*rows.length;
  };
}

// Distance from the current eye includes the height difference on a cutbank.
// Drawing opaque stems first lets them reject fragments in the masked planes.
export function bins(positions,view,fov,aspect,mode) {
  const near=[],mid=[],far=[],shadows=[];
  const tx=Math.tan(fov*Math.PI/360),ty=tx/aspect,dx=Math.hypot(1,tx),dy=Math.hypot(1,ty);
  for(const p of positions){
    const x=p[0]-view.eye[0],y=p[1]-view.eye[1],z=p[2]+p[4]*.85-view.eye[2];
    const dot=v=>x*v[0]+y*v[1]+z*v[2],r=p[4]*1.70;
    const dist=Math.hypot(x,y,z),depth=dot(view.forward);
    if(dist>=150||depth+r<.12||Math.abs(dot(view.right))>tx*depth+dx*r||Math.abs(dot(view.up))>ty*depth+dy*r)continue;
    // Spreading transitions by root avoids changing a whole row at once.
    const shift=1.5*Math.sin(13*p[3]);
    if(mode==="hybrid"&&dist>19+shift)far.push(p);
    else (dist<(mode==="hybrid"?8+shift:22)?near:mid).push(p.slice(0,5));
    if(p.length===7&&dist<58)shadows.push(p);
  }
  return {near,mid,far,shadows};
}

export function poseFromRow(p){
  const [x,y,z,r,h,kind,seed,zone,e,n]=p;
  if(p.length!==10||![x,y,z,r,h,seed,e,n].every(Number.isFinite)||kind!==2||zone!=="bamboo"||
     !(Number.isSafeInteger(seed)&&seed>=0&&r>0&&h>0))throw Error("Bad bamboo root");
  const size=Math.min(r/1.44,h/1.72),sink=.31*Math.hypot(e,n)*size;
  if(sink>.25)throw Error("Unseated bamboo root");
  return [x,y,z-sink,seed*2*Math.PI/2**24,size,e,n];
}

export function assemble(brush,pilot,grove){
  const rows=replaceRoots(brush,pilot);
  if(grove.frame!==brush.frame||grove.stage_plan!==brush.plan||!grove.rows?.length)throw Error("Changed Minami control");
  const extra=[...grove.rows,...(grove.satellites??[])];
  const keys=new Set(brush.rows.map(p=>p[0]+","+p[1]));
  const plants=extra.map(p=>{
    const key=p[0]+","+p[1];
    if(keys.has(key))throw Error("Duplicate bamboo");
    keys.add(key);
    return poseFromRow(p);
  });
  const keep=new Set(rows);
  return {rows,shadowRoots:brush.rows.filter(row=>!keep.has(row)),plants:pilot.positions.concat(plants)};
}

export async function groveRenderer(gl,brush) {
  const [doc,raw,png]=await Promise.all([thicket(),checked("grove.json",pins.rows),checked("cards.png",pins.cards)]);
  const data=JSON.parse(new TextDecoder().decode(raw));
  const {rows,shadowRoots,plants}=assemble(brush,doc,data);
  const image=await createImageBitmap(new Blob([png],{type:"image/png"}),{
    premultiplyAlpha:"none",colorSpaceConversion:"none"});
  if(image.width!==2048||image.height!==512)throw Error("Changed cutout texture");
  const masked=cards(gl,image,plants.length);
  const [close,reduced]=await Promise.all(["mesh","reduced"].map(k=>
    prototype(gl,{file:doc[k],sha256:doc[k+"_sha256"]},plants.length)));
  function draw(camera,fov,split,reference="sparse"){
    const aspect=gl.drawingBufferWidth/gl.drawingBufferHeight;
    let count=0,triangles=0,cutouts=0;
    const pass=(mode,lo,hi)=>{
      if(lo>=hi)return;
      const set=mode==="sparse"?doc.positions:plants;
      const {near,mid,far,shadows}=bins(set,camera,fov,aspect,mode);
      triangles+=masked(camera,fov,shadows,lo,hi,true);
      triangles+=close(camera,fov,near,lo,false,.24,hi);
      triangles+=reduced(camera,fov,mid,lo,false,.24,hi);
      triangles+=masked(camera,fov,far,lo,hi);
      count+=near.length+mid.length+far.length;
      cutouts+=far.length;
    };
    pass(reference,0,split);
    pass("hybrid",split,1);
    return {count,triangles,cutouts};
  }
  return {draw,rows,shadowRoots,total:plants.length};
}

// Read GPU timers on later frames. Never busy-wait or reuse disjoint results.
export function gpuTimer(gl){
  const ext=gl.getExtension("EXT_disjoint_timer_query_webgl2");
  const queue=[],times=[[],[]];
  if(ext)gl.getParameter(ext.GPU_DISJOINT_EXT);
  function poll(){
    if(!ext)return;
    const invalid=gl.getParameter(ext.GPU_DISJOINT_EXT);
    while(queue.length){
      const [q,k]=queue[0];
      if(!invalid&&!gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE))break;
      if(!invalid){
        const value=gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6;
        if(Number.isFinite(value)&&value>0)times[k].push(value);
      }
      gl.deleteQuery(q);queue.shift();
    }
  }
  return {
    draw(k,fn){
      if(!ext)return fn();
      poll();
      const q=gl.createQuery();
      gl.beginQuery(ext.TIME_ELAPSED_EXT,q);
      try{return fn();}
      finally{gl.endQuery(ext.TIME_ELAPSED_EXT);queue.push([q,k]);}
    },
    async finish(){
      for(let i=0;queue.length&&i<24;i++){
        await new Promise(requestAnimationFrame);poll();
      }
      for(const [q] of queue)gl.deleteQuery(q);
      queue.length=0;
      return times;
    }
  };
}
