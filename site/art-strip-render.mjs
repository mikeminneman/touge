import {camera} from "./art-strip-model.mjs";
import {noise} from "./art-pass-shaders.mjs";
import {compileScene} from "./stage-render.js";

const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 position;
layout(location=1) in vec2 material;
uniform highp int cols;
uniform vec3 eye,forward,right,up;
uniform vec2 lens;
out vec3 p;
out vec2 field;
out float column;
void main(){
  column=float(gl_VertexID%cols);
  p=position;
  field=material;
  vec3 e=position-eye;
  float d=dot(e,forward);
  gl_Position=vec4(lens*vec2(dot(e,right),dot(e,up)),.32-d,d);
}`;
const fragment=`#version 300 es
precision highp float;
uniform highp int cols;
uniform vec3 eye;
uniform sampler2D ground;
uniform bool mask;
uniform float split;
in vec3 p;
in vec2 field;
in float column;
out vec4 result;
${noise}
void main(){
  vec3 n=normalize(cross(dFdx(p),dFdy(p)));
  if(n.z<0.)n=-n;
  vec2 q=p.xy+p.z*vec2(.24,.37);
  float coarse=.62*noise(q*.21)+.38*noise(mat2(.8,-.6,.6,.8)*q*.67);
  float grain=.54*noise(q*3.9)+.46*noise(q*13.);
  float slope=1.-smoothstep(.47,.88,abs(n.z));
  vec3 soil=mix(vec3(.354,.366,.208),vec3(.38,.304,.217),slope);
  soil+=.17*(coarse-.5)+.12*(grain-.5);
  vec3 w=pow(abs(n),vec3(5.));
  w/=max(.00001,dot(w,vec3(1.)));
  vec3 leaf=w.x*texture(ground,p.yz/2.7).rgb+w.y*texture(ground,p.xz/2.7).rgb+w.z*texture(ground,p.xy/2.7).rgb;
  vec2 second=mat2(.78,.63,-.63,.78)*q*.19;
  float fleck=texture(ground,second).g-.32;
  float wild=.37*(coarse-.5)+.34*fleck;
  float litter=clamp(field.r*.81+field.g*.26,0.,1.);
  float floorTone=clamp(field.g*(1.+wild),.0,1.);
  vec3 green=leaf*vec3(.93,1.03,.86);
  green=mix(green,green*vec3(.83,.84,.92),slope);
  vec3 humus=leaf*vec3(.72,.70,.87)+vec3(.016,.011,.004);
  humus=mix(humus,leaf*vec3(.92,.75,.85),smoothstep(.55,.8,coarse)*.64);
  vec3 under=mix(green,humus,floorTone)+.11*(coarse-.53)+.29*fleck;
  vec3 change=mix(soil,under,litter)*(1.-.13*field.g);
  if(mask){
    change=vec3(.62,.66,.64)*(1.-max(field.x,field.y))
      +vec3(.25,.52,.27)*field.x+vec3(.10,.31,.56)*field.y;
  }
  vec3 colour=gl_FragCoord.x>=split?change:soil;
  if(column>=10.&&column<=float(cols-11)){
    colour=vec3(.287,.309,.314)+.044*(coarse-.5)+.092*(grain-.5);
  }
  float beam=max(.0,dot(n,normalize(vec3(.29,-.51,.805))));
  float light=.66+.44*beam;
  float fade=smoothstep(65.,147.,length(eye-p));
  result=vec4(mix(colour*light,vec3(.906,.929,.922),fade),1.);
}`;

export function display(canvas){
  const gl=canvas.getContext("webgl2",{alpha:false,antialias:true});
  if(!gl)throw Error("WebGL 2 is needed for the bank comparison.");
  const program=compileScene(gl,vertex,fragment);
  const u=Object.fromEntries("eye forward right up lens cols mask split ground".split(" ").map(k=>[k,gl.getUniformLocation(program,k)]));
  const vao=gl.createVertexArray();
  const vertices=gl.createBuffer(),faces=gl.createBuffer(),tile=gl.createTexture();
  gl.useProgram(program);
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,vertices);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,faces);
  gl.enableVertexAttribArray(0);gl.enableVertexAttribArray(1);
  gl.vertexAttribPointer(0,3,gl.FLOAT,false,16,0);
  gl.vertexAttribPointer(1,2,gl.UNSIGNED_BYTE,true,16,12);
  gl.clearColor(.906,.929,.922,1.);
  gl.clearDepth(0);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.GREATER);
  gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,tile);
  gl.uniform1i(u.ground,0);
  function upload(model,image){
    gl.bufferData(gl.ARRAY_BUFFER,model.vertices,gl.STATIC_DRAW);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,model.indices,gl.STATIC_DRAW);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.uniform1i(u.cols,model.cols);
    if(gl.getError()!==gl.NO_ERROR)throw Error("Could not prepare the cross sections.");
  }
  function render(model,state){
    const pose=camera(model,state);
    const w=canvas.width,h=canvas.height;
    gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    for(const k of Object.keys(pose))gl.uniform3fv(u[k],pose[k]);
    const tx=Math.max(.92,.48*w/h);
    gl.uniform2f(u.lens,1/tx,w/h/tx);
    gl.uniform1i(u.mask,+state.mask);gl.uniform1f(u.split,state.split*w/100);
    const {count,first}=model.extent(state.m);
    gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,first*4);
    return count/3;
  }
  return {render,upload,gl};
}
