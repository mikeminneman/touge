// Static plant prototypes authored by integrations.brush_assets. No external buffers.
import {compileScene} from "./stage-render.js";
const base="generated/projects/skyline/brush/plants/";
async function file(name,stamp) {
  const response=await fetch(base+name);
  if(!response.ok)throw Error("Missing "+name);
  const buffer=await response.arrayBuffer();
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",buffer));
  if(Array.from(digest,n=>n.toString(16).padStart(2,"0")).join("")!==stamp)
    throw Error("Changed plant file "+name);
  return buffer;
}

export async function catalogue() {
  return JSON.parse(new TextDecoder().decode(await file("plants.json",
    "fa41d4f87161e455b334e22ac9c31b0bcb0b8a33eee6a5b9a1a5669cee6cd64d")));
}

export function decode(bytes) {
  const header=new DataView(bytes),u32=k=>header.getUint32(k,true),offset=28+u32(12);
  if(u32(0)!==0x46546c67||u32(4)!==2||u32(8)!==bytes.byteLength||u32(16)!==0x4e4f534a||
     u32(offset-4)!==0x004e4942||offset+u32(offset-8)!==bytes.byteLength)
    throw Error("Unexpected plant container");
  const model=JSON.parse(new TextDecoder().decode(new Uint8Array(bytes,20,u32(12))));
  const [xyz,colour,indices]=model.bufferViews, n=model.accessors[0].count;
  if(xyz.byteOffset!==0||xyz.byteLength!==12*n||colour.byteOffset!==12*n||colour.byteLength!==8*n||
      indices.byteOffset!==20*n||indices.byteLength%6||!model.materials[0].doubleSided)
    throw Error("Unexpected plant layout");
  return {points:new Float32Array(bytes,offset,n*3),colour:new Uint16Array(bytes,offset+12*n,n*4),
    indices:new Uint16Array(bytes,offset+20*n,indices.byteLength/2)};
}

const vs=`#version 300 es
layout(location=0) in vec3 vertex;
layout(location=1) in vec4 rgb;
layout(location=2) in vec3 xyz;
layout(location=3) in vec2 angleScale;
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
uniform bool shadow;
uniform float plane;
out vec3 pigment,world;
void main() {
  float a=angleScale.x, c=cos(a),s=sin(a);
  vec3 p=vec3(mat2(c,s,-s,c)*vec2(vertex.x,-vertex.z),vertex.y)*angleScale.y;
  if(shadow) p=vec3(p.xy+vec2(.47,.19)*p.z,0.);
  world=xyz-eye+p;
  float z=dot(world,forward);
  gl_Position=vec4(vec2(dot(world,right),dot(world,up))*focal,plane-z,z);
  pigment=rgb.xyz*(.90+.13*fract(a*43.1));
}`;
const fs=`#version 300 es
precision highp float;
in vec3 pigment,world;
uniform vec2 limits;
uniform bool shadow;
out vec4 pixel;
void main(){
  if(gl_FragCoord.x<limits.x||gl_FragCoord.x>=limits.y)discard;
  if(shadow){pixel=vec4(.69,.71,.625,1.);return;}
  vec3 n=normalize(cross(dFdx(world),dFdy(world)));
  float diff=dot(n,normalize(vec3(-.47,-.19,1.)));
  float light=.61+max(0.,diff)*.76+max(0.,-diff)*.34;
  vec3 colour=pow(pigment*light,vec3(.45455));
  pixel=vec4(mix(colour,vec3(.58,.674,.765),smoothstep(45.,175.,length(world))*.48),1.);
}`;

export async function prototype(gl,record,capacity=64) {
  const {points,colour,indices}=decode(await file(record.file,record.sha256));
  const previous=gl.getParameter(gl.CURRENT_PROGRAM);
  const program=compileScene(gl,vs,fs);
  gl.useProgram(previous);
  const saved=gl.getParameter(gl.VERTEX_ARRAY_BINDING), prior=gl.getParameter(gl.ARRAY_BUFFER_BINDING);
  const vao=gl.createVertexArray();
  gl.bindVertexArray(vao);
  function buffer(target,data) {
    const id=gl.createBuffer();
    gl.bindBuffer(target,id); gl.bufferData(target,data,gl.STATIC_DRAW);
    return id;
  }
  const position=buffer(gl.ARRAY_BUFFER,points);
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
  const colours=buffer(gl.ARRAY_BUFFER,colour);
  gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.UNSIGNED_SHORT,true,0,0);
  const index=buffer(gl.ELEMENT_ARRAY_BUFFER,indices);
  const instances=buffer(gl.ARRAY_BUFFER,capacity*20);
  for(const i of [2,3]){
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i,i===2?3:2,gl.FLOAT,false,20,i===2?0:12);
    gl.vertexAttribDivisor(i,1);
  }
  gl.bindVertexArray(saved);gl.bindBuffer(gl.ARRAY_BUFFER,prior);
  const u=Object.fromEntries(["eye","forward","right","up","focal","limits","shadow","plane"]
    .map(k=>[k,gl.getUniformLocation(program,k)]));
  function draw(camera,fov,rows,wipe=0,shadow=false,plane=.24,end=1) {
    if(!rows.length)return 0;
    if(rows.length>capacity)throw Error("Too many plant instances");
    const old=gl.getParameter(gl.CURRENT_PROGRAM),array=gl.getParameter(gl.VERTEX_ARRAY_BINDING);
    const vbo=gl.getParameter(gl.ARRAY_BUFFER_BINDING),poly=gl.isEnabled(gl.POLYGON_OFFSET_FILL);
    gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.useProgram(program);gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,instances);
    gl.bufferSubData(gl.ARRAY_BUFFER,0,new Float32Array(rows.flat()));
    const focal=1/Math.tan(fov*Math.PI/360);
    for(const key of ["eye","forward","right","up"])gl.uniform3fv(u[key],camera[key]);
    gl.uniform2f(u.focal,focal,focal*gl.drawingBufferWidth/gl.drawingBufferHeight);
    gl.uniform1i(u.shadow,+shadow);
    gl.uniform1f(u.plane,plane);
    gl.uniform2f(u.limits,wipe*gl.drawingBufferWidth,end*gl.drawingBufferWidth);
    gl.drawElementsInstanced(gl.TRIANGLES,indices.length,gl.UNSIGNED_SHORT,0,rows.length);
    gl.bindVertexArray(array);gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.useProgram(old);
    if(poly)gl.enable(gl.POLYGON_OFFSET_FILL);
    return rows.length*indices.length/3;
  }
  draw.dispose=()=>{
    for(const id of [position,colours,index,instances])gl.deleteBuffer(id);
    gl.deleteVertexArray(vao);gl.deleteProgram(program);
  };
  return draw;
}

export function replaceRoots(brush,pilot) {
  const keys=new Set(pilot.positions.map(([x,y])=>x+","+y));
  const rows=brush.rows.filter(([x,y,,,,kind,,zone])=>kind!==2||zone!=="bamboo"||!keys.has(x+","+y));
  if(brush.frame!==pilot.frame||brush.plan!==pilot.stage_plan||keys.size!==64||
     pilot.positions.length!==64||brush.rows.length-rows.length!==64||
     pilot.positions.some(p=>p.length!==5||!p.every(Number.isFinite)||p[4]<=0))throw Error("Different Minami pilot");
  return rows;
}

export function groups(positions,camera,fov,aspect) {
  const out=[[],[]],tx=Math.tan(fov*Math.PI/360),ty=tx/aspect;
  for(const p of positions){
    const delta=camera.eye.map((v,i)=>p[i]-v+(i===2?.85*p[4]:0));
    const distance=Math.hypot(...delta);
    const dot=b=>b.reduce((s,v,i)=>s+v*delta[i],0);
    const z=dot(camera.forward),r=p[4]*1.5;
    if(distance>=150||z+r<.12||Math.abs(dot(camera.right))>tx*z+r*Math.hypot(1,tx)||
       Math.abs(dot(camera.up))>ty*z+r*Math.hypot(1,ty))continue;
    out[distance<22?0:1].push(p);
  }
  return out;
}

const original="1dd48fe5421a164cc033a91e8ae7ce8def0103bd4e4cb268e0d359d039cdc2e3";
export async function thicket() {
  return JSON.parse(new TextDecoder().decode(await file("thicket.json",
    "0ed231c08ec8591c1f14f6e65770ba5b48e4372b98dc0cfb71176a12d8a84579")));
}

export function sameRoots(pilot,dense) {
  if(dense.original!==original||dense.frame!==pilot.frame||dense.stage_plan!==pilot.stage_plan||
     JSON.stringify(dense.positions)!==JSON.stringify(pilot.positions))
    throw Error("Mismatched bamboo placements");
}

export async function bamboo(gl,brush,compare=false) {
  const pilot=JSON.parse(new TextDecoder().decode(await file("instances.json",original)));
  const rows=replaceRoots(brush,pilot);
  const remaining=new Set(rows);
  const shadowRoots=brush.rows.filter(row=>!remaining.has(row));
  const load=doc=>Promise.all(["mesh","reduced"].map(k=>prototype(gl,{file:doc[k],sha256:doc[k+"_sha256"]})));
  const first=await load(pilot);
  let draws=first;
  if(compare){
    const dense=await thicket();
    sameRoots(pilot,dense);
    draws=await load(dense);
  }
  return {rows,shadowRoots,draw(camera,fov,split){
    let count=0,triangles=0;
    if(compare||split<1)groups(pilot.positions,camera,fov,gl.drawingBufferWidth/gl.drawingBufferHeight).forEach((list,i)=>{
      count+=list.length;
      if(compare&&split>0)triangles+=first[i](camera,fov,list,0,false,.24,split);
      if(split<1)triangles+=draws[i](camera,fov,list,split);
    });
    return {count,triangles};
  }};
}
