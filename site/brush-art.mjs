// Browser stand-ins only. Original, stationary sprays in local east/north/up metres.
import {compileScene} from "./stage-render.js";

const tile=256, layers=8, reach=150, cell=40;
const pigment=(rgb,light)=>"rgb("+rgb.map(c=>Math.round(c*light)).join(",")+")";

// Short grass, broadleaf and wind-cut scrub, bamboo and silvergrass.
// Branches fork and the two faces of a folded blade catch different light.
function paint(c,layer) {
  let seed=13171+layer*373;
  const random=()=> (seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296;
  function stem(x,y,u,v,width,colour) {
    c.beginPath(); c.moveTo(x,y); c.lineTo(u,v);
    c.lineWidth=width; c.strokeStyle=colour; c.stroke();
  }
  function blade(x,y,u,v,bend,w,base,light) {
    const dx=u-x,dy=v-y, length=Math.hypot(dx,dy)||1;
    const mx=x+.52*dx+dy*bend, my=y+.52*dy-dx*bend;
    for(const side of [-1,1]) {
      c.beginPath(); c.moveTo(x,y);
      c.quadraticCurveTo(mx+side*w*dy/length,my-side*w*dx/length,u,v);
      c.quadraticCurveTo(mx,my,x,y);
      c.fillStyle=pigment(base,light*(1+.13*side)); c.fill();
    }
  }
  if(layer<2 || layer>=6) {
    const tall=layer>=6;
    const lean=layer%2===0?1:-1;
    for(let i=0;i<(tall?198:145);i++) {
      const t=2*random()-1, x=128+44*t;
      const span=48*t+39*(random()-.5)+lean*13;
      const rise=(.43+.57*random())*((tall?188:235)-68*Math.abs(t)+15*lean*t);
      const dry=random()<(layer%2 ? .24 : .07);
      const base=dry?[157,127,75]:tall?[118,125,65]:[102,116,61];
      blade(x,256,x+span,254-rise,span/165,1.7+random()*3.3,base,.52+.62*random());
    }
    // A few arched, tapering seed heads above the mass, some still green.
    if(tall) for(let i=0;i<(layer===7?7:3);i++) {
      const t=2*random()-1,x=127+t*74,y=64+Math.abs(t)*54+random()*52;
      const col=layer===7?[221,193,129]:[184,161,99];
      stem(128+t*35,256,x,y,1.2,"#8a8046");
      for(let j=0;j<24;j++) {
        const f=j/24, a=x+f*f*22, b=y-46*f;
        const spread=(j%2?1:-1)*(2+6*(1-f));
        blade(a,b,a+spread+4,b-11,.12,1.4,col,.81+random()*.31);
      }
    }
    return;
  }
  const bamboo=layer>=4,scrub=layer===3,count=bamboo?18:scrub?11:14;
  for(let i=0;i<count;i++) {
    const t=2*(i+random())/count-1;
    // Uneven upper edge and a crooked, sheltered side on exposed bushes.
    const x=128+t*(bamboo?70:82);
    const edge=scrub?52*(1-t)+13*Math.sin(8*t):22*(1+Math.sin(7*t+layer));
    const y=(bamboo?50:37)+edge+random()*(scrub?39:88);
    const foot=128+t*(bamboo?58:38), knee=.63*foot+.37*x+random()*27-(scrub?32:13);
    const wood=bamboo?"#49462a":"#403321", joint=190+random()*32;
    stem(foot,256,knee,joint,bamboo?2:3.5,wood);
    stem(knee,joint+1,x,y,bamboo?1:2.5,wood);
    for(let j=0;j<7;j++) {
      const f=j/7,a=x+(knee-x)*f,b=y+(joint-y)*f;
      const sign=j%2?1:-1, dx=sign*(9+11*random()),dy=-5-random()*9;
      const base=random()<.09?[135,128,68]:bamboo?[76,104,54]:scrub?[103,109,59]:[76,94,53];
      const light=(.72+.49*random())*(1.16-.57*f);
      stem(a,b,a+dx,b+dy,1.35,wood);
      for(let k=0;k<(bamboo?6:7);k++) {
        const s=.12+.88*random(),u=a+s*dx,v=b+s*dy;
        const angle=sign*(.18+random()*2.32);
        const length=bamboo?17+random()*16:9+random()*12;
        blade(u,v,u+Math.sin(angle)*length,v-Math.cos(angle)*length,
          .20*sign,bamboo?3+3*random():5+6*random(),base,light*(.68+.59*random()));
      }
    }
  }
  // Ragged basal leaves between the culms interrupt a straight brush of stems.
  for(let i=0;i<72;i++) {
    const x=66+random()*124,dx=58*(random()-.5);
    blade(x,256,x+dx,162+random()*69,dx/140,2+random()*3,[76,79,38],.54+.52*random());
  }
}

function atlas(gl) {
  // Separate array layers keep mips from leaking between plant silhouettes.
  const canvas=document.createElement("canvas");
  canvas.width=tile; canvas.height=tile*layers;
  const c=canvas.getContext("2d");
  for(let i=0;i<layers;i++) {
    c.save(); c.translate(0,tile*i);
    c.beginPath(); c.rect(0,0,tile,tile); c.clip(); paint(c,i); c.restore();
  }
  const data=c.getImageData(0,0,tile,tile*layers).data;
  for(let k=0;k<data.length;k+=4) {
    const a=data[k+3]/255;
    data[k]*=a; data[k+1]*=a; data[k+2]*=a;
  }
  const target=gl.TEXTURE_2D_ARRAY;
  gl.texImage3D(target,0,gl.RGBA8,tile,tile,layers,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(data.buffer));
  for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T]) gl.texParameteri(target,p,gl.CLAMP_TO_EDGE);
  gl.texParameteri(target,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(target);
}

// Reuse one compact visible buffer. The camera may leave the road or turn
// backwards. Test the whole crown against the frustum, not just its pivot.
export function brushGrid(rows) {
  const cells=new Map(), visible=new Float32Array(10*rows.length), distant=[];
  for(const row of rows) {
    if(!Array.isArray(row) || ![7,8,10].includes(row.length) || !row.slice(0,7).every(Number.isFinite))
      throw Error("Invalid brush row");
    const [x,y,z,r,h,kind,seed,habitat="bamboo",east=0,north=0]=row;
    if(r<=0 || h<=0 || ![0,1,2].includes(kind) || !Number.isSafeInteger(seed) ||
        seed<0 || seed>0xffffffff || !["grass","bamboo","wood","scrub"].includes(habitat) ||
        !Number.isFinite(east) || !Number.isFinite(north))
      throw Error("Invalid brush dimensions or habitat");
    const key=Math.floor(x/cell)+","+Math.floor(y/cell);
    if(!cells.has(key)) cells.set(key,[]);
    const roll=(Math.imul(seed,2654435761)>>>0)/4294967296;
    const mood=(seed%997)/997-.5+(habitat==="wood" ? -.48 : habitat==="grass" ? .16 : 0);
    const form=kind && habitat==="scrub" ? 4 : kind===2 && habitat==="grass" ? 3 : kind;
    cells.get(key).push([x,y,z,r,h,form,roll,mood,east,north]);
  }
  return function collect({eye,forward,right,up},tanX,tanY) {
    const dx=Math.hypot(1,tanX),dy=Math.hypot(1,tanY);
    let n=0;
    distant.length=0;
    for(let i=Math.floor((eye[0]-reach)/cell);i<=Math.floor((eye[0]+reach)/cell);i++)
      for(let j=Math.floor((eye[1]-reach)/cell);j<=Math.floor((eye[1]+reach)/cell);j++) {
        const group=cells.get(i+","+j);
        if(!group) continue;
        for(const row of group) {
          const x=row[0]-eye[0],y=row[1]-eye[1],z=row[2]-eye[2];
          const d2=x*x+y*y+z*z;
          if(d2>=reach*reach) continue;
          const mid=z+.5*row[4], radius=Math.hypot(row[3],.58*row[4]+.025);
          const d=x*forward[0]+y*forward[1]+mid*forward[2];
          if(d+radius<.12 || Math.abs(x*right[0]+y*right[1]+mid*right[2])>d*tanX+radius*dx ||
              Math.abs(x*up[0]+y*up[1]+mid*up[2])>d*tanY+radius*dy) continue;
          if(d2>=65*65) distant.push(row);
          else { visible.set(row,n); n+=10; }
        }
      }
    const near=n/10;
    for(const row of distant) { visible.set(row,n); n+=10; }
    return {points:visible.subarray(0,n),near};
  };
}

const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec4 root;
layout(location=1) in vec4 variation;
layout(location=2) in vec2 rise;
uniform vec3 eye,forward,right,up;
uniform vec2 focal;
uniform bool contact;
out vec3 uv, tint;
out float fade, fog;
const vec2 corner[6]=vec2[6](vec2(0,0),vec2(1,0),vec2(0,1),vec2(0,1),vec2(1,0),vec2(1,1));
void main() {
  vec2 st=corner[gl_VertexID%6];
  vec3 center=root.xyz-eye;
  float dist=length(center);
  if(contact) {
    // Compact contact patch tangent to the sampled ground. No collision or depth writes.
    vec2 q=2.*st-1.;
    vec2 delta=(q*.78+vec2(.045,.065))*root.w;
    vec3 pos=center+vec3(delta,dot(delta,rise)+.024);
    float d=dot(pos,forward);
    gl_Position=vec4(vec2(dot(pos,right),dot(pos,up))*focal,.24-d,d);
    uv=vec3(q,0.);
    fade=(variation.y==0.?.32:.52)*(1.-smoothstep(35.,65.,dist));
    return;
  }
  float card=float(gl_VertexID/6);
  float form=variation.y, roll=variation.z, mood=variation.w;
  float j=fract(roll*47.23+card*.618034);
  float turn=fract(roll*143.82+card*.272);
  float az=roll*6.283185+card*2.17+turn*.28;
  vec2 axis=vec2(cos(az),sin(az));
  // Three crossed cores and three low, outward leaning sprays, all within
  // the radius of the original cylinder. Neither set rotates with the eye.
  bool outer=card>=3.;
  float span=outer?.37+.20*j:.74+.24*j;
  float drift=outer?mix(.16,.74,st.y):(.5-j)*.32*st.y;
  float top=outer?.33+.47*turn:card<1.?1.:.59+.40*turn;
  vec2 offset=(st.x*2.-1.)*span*axis+drift*vec2(-axis.y,axis.x);
  float lean=form==4.?.42:form==3.?.32:.18;
  vec2 wind=vec2(.89,.37+.29*sin(dot(root.xy,vec2(.14,.21))));
  offset+=wind*lean*st.y*(.63+.62*j);
  offset/=max(1.,length(offset));
  top*=1.-abs(dot(axis,wind))*.28*abs(st.x-j);
  float h=variation.x;
  // A horizontal bottom edge floats on the downhill side of a bank. Fit
  // only the buried ends of the stems, retaining the upright upper sprays.
  float base=min(0.,dot(root.w*offset,rise))-.075*h-.03;
  vec3 p=center+vec3(root.w*offset,mix(base,h*top,st.y));
  float depth=dot(p,forward);
  gl_Position=vec4(vec2(dot(p,right),dot(p,up))*focal,.24-depth,depth);
  float layer=form==4.?3.:form==1.?2.:2.*form+floor(2.*j);
  if(outer && form>0. && turn<.38) layer=floor(2.*j);
  if(form==4. && turn>.81) layer=2.;
  uv=vec3(turn<.5?st.x:1.-st.x,1.-st.y,layer);
  fade=1.-smoothstep(100.,150.,dist);
  if(outer) fade*=1.-smoothstep(50.,85.,dist);
  float sun=dot(offset,vec2(-.41,-.54));
  float patchTone=.11*sin(dot(root.xy,vec2(.26,.18)))+.07*sin(dot(root.xy,vec2(.11,-.31)));
  vec3 season=vec3(1.)+mood*vec3(.26,.17,-.06);
  tint=season*(.84+.19*j+patchTone)*(.32+.75*st.y+.17*sun);
  fog=1.-exp(-.000095*dist);
}`;

const fragment=`#version 300 es
precision highp float;
uniform highp sampler2DArray leaves;
uniform float wipe;
uniform bool aa,contact;
in vec3 uv,tint;
in float fade,fog;
out vec4 pixel;
void main() {
  if(contact) {
    if(gl_FragCoord.x<wipe) discard;
    float falloff=max(0.,1.-dot(uv.xy,uv.xy));
    pixel=vec4(0.,0.,0.,fade*falloff*falloff);
    return;
  }
  vec4 sampleLeaf=texture(leaves,uv);
  float a=smoothstep(.10,.64,sampleLeaf.a*fade);
  if(gl_FragCoord.x<wipe || a<.02 || (!aa && a<.5)) discard;
  vec3 rgb=sampleLeaf.rgb/max(sampleLeaf.a,.01)*tint;
  rgb=mix(rgb,vec3(dot(rgb,vec3(.213,.715,.072))),.18);
  pixel=vec4(mix(rgb,vec3(.58,.674,.765),fog),aa?a:1.);
}`;

// Overlay the current stage without clearing its reversed depth buffer or
// leaking the brush shader, texture or blending state into the next frame.
function withBindings(gl,fn) {
  const program=gl.getParameter(gl.CURRENT_PROGRAM);
  const vao=gl.getParameter(gl.VERTEX_ARRAY_BINDING);
  const buffer=gl.getParameter(gl.ARRAY_BUFFER_BINDING);
  const texture=gl.getParameter(gl.TEXTURE_BINDING_2D_ARRAY);
  try { return fn(); }
  finally {
    gl.useProgram(program);
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY,texture);
  }
}

export function brushArt(gl,rows,shadowRoots=[]) {
  const collect=brushGrid(rows);
  const collectShadow=shadowRoots.length?brushGrid(shadowRoots):null;
  const vao=gl.createVertexArray(), buffer=gl.createBuffer(), texture=gl.createTexture();
  const aa=gl.getContextAttributes().antialias && gl.getParameter(gl.SAMPLES)>1;
  const program=withBindings(gl,()=>{
    gl.bindTexture(gl.TEXTURE_2D_ARRAY,texture); atlas(gl);
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferData(gl.ARRAY_BUFFER,Math.max(rows.length,shadowRoots.length)*40,gl.DYNAMIC_DRAW);
    for(const i of [0,1,2]) {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,i===2?2:4,gl.FLOAT,false,40,16*i);
      gl.vertexAttribDivisor(i,1);
    }
    return compileScene(gl,vertex,fragment);
  });
  const u=Object.fromEntries(["eye","forward","up","right","focal","leaves","wipe","aa","contact"]
    .map(k=>[k,gl.getUniformLocation(program,k)]));
  function draw(pose,fovDegrees,splitFraction=0) {
    const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
    if(splitFraction>=1 || !w || !h) return {calls:0,count:0,triangles:0};
    const tx=Math.tan(fovDegrees*Math.PI/360),ty=tx*h/w;
    const {points,near}=collect(pose,tx,ty),count=points.length/10;
    const extra=collectShadow?.(pose,tx,ty);
    const shadows=extra?.near??0;
    if(!count&&!shadows) return {calls:0,count:0,triangles:0};
    withBindings(gl,()=>{
      gl.useProgram(program);
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
      if(shadows)gl.bufferSubData(gl.ARRAY_BUFFER,0,extra.points);
      else gl.bufferSubData(gl.ARRAY_BUFFER,0,points);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY,texture);
      gl.uniform1i(u.leaves,gl.getParameter(gl.ACTIVE_TEXTURE)-gl.TEXTURE0);
      for(const axis of ["eye","forward","right","up"]) gl.uniform3fv(u[axis],pose[axis]);
      gl.uniform2f(u.focal,1/tx,1/ty);
      gl.uniform1f(u.wipe,Math.round(splitFraction*w));
      gl.uniform1i(u.aa,+aa);
      const msaa=gl.isEnabled(gl.SAMPLE_ALPHA_TO_COVERAGE),blend=gl.isEnabled(gl.BLEND);
      const depthWrite=gl.getParameter(gl.DEPTH_WRITEMASK);
      const factors=[gl.BLEND_SRC_RGB,gl.BLEND_DST_RGB,gl.BLEND_SRC_ALPHA,gl.BLEND_DST_ALPHA]
        .map(k=>gl.getParameter(k));
      try {
        if(near||shadows) {
          gl.uniform1i(u.contact,1);
          gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
          gl.enable(gl.BLEND);
          gl.blendFuncSeparate(gl.ZERO,gl.ONE_MINUS_SRC_ALPHA,gl.ZERO,gl.ONE);
          gl.depthMask(false);
          if(shadows){
            gl.drawArraysInstanced(gl.TRIANGLES,0,6,shadows);
            gl.bufferSubData(gl.ARRAY_BUFFER,0,points);
          }
          if(near)gl.drawArraysInstanced(gl.TRIANGLES,0,6,near);
          gl.depthMask(depthWrite);
        }
        gl.uniform1i(u.contact,0);
        if(aa) {
          gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
          gl.enable(gl.BLEND);
          // Retain opaque terrain alpha while adding covered samples over sky.
          gl.blendFuncSeparate(gl.ONE,gl.ZERO,gl.ONE,gl.ONE);
        } else {
          gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
          gl.disable(gl.BLEND);
        }
        if(count)gl.drawArraysInstanced(gl.TRIANGLES,0,36,count);
      } finally {
        if(msaa) gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE); else gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
        if(blend) gl.enable(gl.BLEND); else gl.disable(gl.BLEND);
        gl.blendFuncSeparate(...factors);
        gl.depthMask(depthWrite);
      }
    });
    return {calls:+!!near + +!!count + +!!shadows,count,triangles:count*12+2*(near+shadows)};
  }
  draw.bytes=Math.max(rows.length,shadowRoots.length)*40+4*layers*(4*tile*tile-1)/3;
  return draw;
}
