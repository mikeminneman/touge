// Original near/middle decisions only. This diagnostic never classifies
// later plantings or infers why an area outside the original sample is empty.
import {root,check} from "./growth-model.mjs";
import {compileScene} from "./stage-render.js";

export const decisions=[
  ["accepted","Placed",0],["rock","Rock",1],["steep","Too steep",1],
  ["survey","Insufficient survey",2],["reserve","Reserved area",3],
  ["existing","Existing plants",4],["built","Built area",5],
  ["hard","Hard clearance",5],["contact","Poor ground contact",1],
  ["soft","Soft clearance",5],["spacing","Spacing",4],["summit","Summit view",3],
  ["lake","Lake view",3],["manual","Manual decision",3]
];
export const categories=[
  ["Placed","#79e499"],["Slope or contact","#ff9d53"],["Survey gap","#e7a2ff"],
  ["Protected opening","#80ddff"],["Plant spacing","#fee689"],["Built or clearance","#fe6e77"]
];
export function registered(doc,meta){
  check(doc.release===meta.release&&doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    doc.field==="106677a2d655287c8552bd1b2b752eb0a257571811e4814bab0b0c2744b58a5c"&&
    doc.sites==="f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244"&&
    doc.limits==="6a2d284177f9322f9cc962c93785a33ece07f2a60e102d1b9a48daee55acc7e9"&&
    doc.reasons.length===decisions.length&&decisions.every(([id],i)=>doc.reasons[i]===id)&&
    doc.density.length===272&&doc.cells.reduce((n,c)=>n+c.n,0)===875677,"Changed screening evidence");
  return doc;
}
export async function ledger(meta){
  const response=await fetch(root+"decisions.json",{cache:"no-store"});
  check(response.ok,"Build the first-pass diagnostic with --decisions.");
  return registered(await response.json(),meta);
}

export function decisionRows(raw,record,doc){
  check(raw.byteLength===record.n*16,"Wrong screening packet length");
  const bytes=new DataView(raw);
  for(let i=0;i<raw.byteLength;i+=16){
    const x=bytes.getFloat32(i,true),y=bytes.getFloat32(i+4,true),z=bytes.getFloat32(i+8,true);
    const why=bytes.getUint8(i+12),limit=bytes.getUint8(i+13),band=bytes.getUint16(i+14,true);
    check(Number.isFinite(x+y+z)&&Math.floor(x/128)===record.xy[0]&&Math.floor(y/128)===record.xy[1]&&
      why<decisions.length&&limit<doc.constraints.length&&(band===65535||band<272),"Shifted decision point");
  }
  return raw;
}

export function uploadPoints(gl,raw,record,doc){
  const vao=gl.createVertexArray(),buffer=gl.createBuffer();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,decisionRows(raw,record,doc),gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,16,0);
  gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,2,gl.UNSIGNED_BYTE,false,16,12);
  gl.bindVertexArray(null);
  return {vao,dispose(){gl.deleteVertexArray(vao);gl.deleteBuffer(buffer);}};
}

const vs=`#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec2 diagnostic;
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
uniform float screen;
uniform int which,limit;
uniform vec3 tint[14];
flat out vec3 shade;
void main(){
 int code=int(diagnostic.x+.5);
 int bound=int(diagnostic.y+.5);
 vec3 delta=pos-eye+vec3(0.,0.,.044);
 float z=dot(delta,forward);
 gl_PointSize=clamp(screen*.10/max(.12,z),2.3,12.);
 if((which>=0&&which!=code)||(limit>0&&limit!=bound)||z<=.15||dot(delta,delta)>4900.){
    gl_Position=vec4(2.,2.,2.,1.);
 }else{
    gl_Position=vec4(vec2(dot(delta,right),dot(delta,up))*focal,.24-z,z);
 }
 shade=tint[code];
}`;
const fs=`#version 300 es
precision highp float;
flat in vec3 shade;
out vec4 pixel;
void main(){
 vec2 uv=gl_PointCoord-.5;
 float d=length(uv);
 if(d>.5)discard;
 pixel=vec4(mix(shade,vec3(.08,.12,.11),smoothstep(.34,.5,d)),1.);
}`;
export function overlay(gl){
  const p=compileScene(gl,vs,fs);
  const names=["eye","forward","right","up","focal","screen","which","limit","tint[0]"];
  const u=Object.fromEntries(names.map(name=>[name,gl.getUniformLocation(p,name)]));
  const colors=decisions.flatMap(([,,group])=>categories[group][1].slice(1).match(/../g).map(x=>parseInt(x,16)/255));
  gl.useProgram(p);
  gl.uniform3fv(u["tint[0]"],colors);
  return function draw(view,tiles,state,report){
    gl.useProgram(p);
    for(const key of ["eye","forward","right","up"])gl.uniform3fv(u[key],view[key]);
    gl.uniform2f(u.focal,1/view.tx,1/view.ty);
    gl.uniform1f(u.screen,gl.drawingBufferWidth*.5/view.tx);
    gl.uniform1i(u.which,decisions.findIndex(([id])=>id===state.filter));
    gl.uniform1i(u.limit,state.constraint||0);
    for(const tile of tiles){
      if(tile.dist>86)continue;
      gl.bindVertexArray(tile.geo.vao);
      gl.drawArrays(gl.POINTS,0,tile.record.n);
      report.calls++;
    }
  };
}
