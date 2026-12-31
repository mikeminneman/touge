// Colour-only filtering for registered two-sided roadside cable strips.
// The existing opaque geometry remains responsible for shadow and depth samples.
import {matching} from "./art-stream.mjs";
import {check,packet,root,sideDistance} from "./growth-model.mjs";

export const wireDigest="091c012c492f836a9ff3b3e4d41ac539e84123ac25fb25e1b38c7a87bd502ead";
const parent="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03";
const survey="e022ca152484fe63768ab063d4accba04219719e5c31cdbe2d3ce202cf740ed0";
const binary="7ec1a70fd2a318d0e09548bf37e55699bbbe1e0a6656834fd67a87bdf0c66834.bin";
const stride=44,words=stride/4;

// Each range starts at an index within slot 31, independent of preceding slots.
// The second coordinate is in quads. One intact quad has 12 original indices.
export function wireIndex(meta,doc){
  check(doc?.version===1&&doc.id==="bceeb93f22d4a11d"&&doc.id===meta.id&&
    doc.frame===meta.frame&&doc.mesh===meta.mesh&&doc.control===parent&&doc.survey===survey&&
    doc.slot===31&&doc.stride===stride&&doc.runs===232&&doc.excluded===914&&doc.split===28&&
    doc.count===23976&&doc.cells?.length===59&&doc.packet?.compressed===true&&
    doc.packet.bytes===390976&&doc.packet.size===doc.count*stride&&doc.packet.file===binary,
    "Unregistered cable study");
  const tiles=new Map(meta.terrain.map(row=>[row.id,row]));
  const result=new Map();
  let offset=0;
  for(const {id,file,count,ranges} of doc.cells){
    const tile=tiles.get(id);
    check(tile&&file===tile.file&&!result.has(id)&&ranges?.length>0&&
      tile.parts.filter(p=>p[0]===31).length===1&&tile.parts.find(p=>p[0]===31)[2]===count,
      "Changed cable source");
    let end=0;
    const sub=[];
    for(const [first,n] of ranges){
      check(Number.isInteger(first)&&first%6===0&&first>=end&&Number.isInteger(n)&&n>0&&
        first+12*n<=count,"Invalid or duplicate cable range");
      sub.push({first,n,offset});
      offset+=n;end=first+12*n;
    }
    result.set(id,{file,count,sub,box:tile.box});
  }
  check(offset===doc.count,"Missing cable rows");
  return result;
}

export function wireRecords(raw,count){
  check(raw.byteLength===count*stride,"Truncated cable rows");
  const f=new Float32Array(raw),bytes=new Uint8Array(raw);
  for(let i=0;i<f.length;i+=words){
    for(let j=i;j<i+10;j++)check(Number.isFinite(f[j]),"Non-finite cable");
    const a=f[i+2]-f[i+3],b=f[i+6]-f[i+7];
    check(a>=.0259&&a<=.0261&&b>=.0259&&b<=.0261&&bytes[4*i+43]===31,
      "Missing original cable profile");
  }
  return f;
}

// The regular draw is retained near the eye, nearly edge-on, beyond the
// test distance and when an alternate civil packet owns this cell.
function rangeDepth(data,index,view){
  const i=index*words,e=view.eye,d=view.forward;
  const ax=data[i]-e[0],ay=data[i+1]-e[1],az=data[i+2]-e[2];
  const bx=data[i+4]-e[0],by=data[i+5]-e[1],bz=data[i+6]-e[2];
  const a=ax*d[0]+ay*d[1]+az*d[2],b=bx*d[0]+by*d[1]+bz*d[2];
  if(Math.min(a,b)<9.03||Math.max(a,b)>69.97)return -1;
  const dx=bx-ax,dy=by-ay,dist=ax*dy-ay*dx;
  if(dist*dist<=.25*(dx*dx+dy*dy))return -1;
  // A sphere enclosing both ends and their low edges. Test against the
  // original projection before transferring ownership of a whole quad.
  const z=.5*(a+b),x=.5*(ax+bx),y=.5*(ay+by),h=.5*(az+bz);
  const r=.5*Math.hypot(dx,dy,bz-az)+.027;
  for(const k of [0,1]){
    const v=k?view.up:view.right,t=k?view.ty:view.tx;
    if(Math.abs(v[0]*x+v[1]*y+v[2]*h)>z*t+r*Math.hypot(1,t))return -1;
  }
  return z;
}

export function wireRanges(row,part,view,data){
  check(part.slot===31&&part.count===row.count,"Shifted cable part");
  const selected=[],taken=[],regular=[];
  let at=part.first;
  for(const {first,n,offset} of row.sub){
    for(let j=0;j<n;j++){
      const index=offset+j,z=rangeDepth(data,index,view);
      if(z<0)continue;
      selected.push({index,z});
      const start=part.first+first+j*12;
      if(at<start)regular.push([at,start-at]);
      if(taken.length&&at===start)taken.at(-1)[1]+=12;
      else taken.push([start,12]);
      at=start+12;
    }
  }
  if(at<part.first+part.count)regular.push([at,part.first+part.count-at]);
  return {regular,taken,selected};
}

// Render a pixel-aligned bounding rectangle solely as invocation support.
// The four projected corners below remain the original 26 mm strip.
// Inverse depth on its vertical face plane is affine in screen coordinates.
const vertexMain=String.raw`
layout(location=6) in vec4 cableA;
layout(location=7) in vec4 cableB;
layout(location=8) in vec2 cableU;
layout(location=9) in vec3 cableN;
uniform vec2 cableSize;
flat out vec4 cable01,cable23;
vec2 cablePoint(vec3 p){
 vec4 q=project(p);
 return (.5+.5*q.xy/q.w)*cableSize;
}
void main(){
 vec2 a=cablePoint(cableA.xyz),b=cablePoint(cableB.xyz);
 vec2 c=cablePoint(cableB.xyw),d=cablePoint(cableA.xyw);
 cable01=vec4(a,b);cable23=vec4(c,d);
 vec2 low=floor(min(min(a,b),min(c,d)));
 vec2 high=ceil(max(max(a,b),max(c,d)));
 vec2 xy=mix(low,high,vec2(float(gl_VertexID&1),float(gl_VertexID>>1)));
 vec2 ndc=xy*(2./cableSize)-1.;
 vec2 axis=cableB.xy-cableA.xy;
 vec2 perpendicular=vec2(-axis.y,axis.x);
 vec3 ray=forward+right*(ndc.x/focal.x)+up*(ndc.y/focal.y);
 vec3 refA=cableA.xyz-eye;
 float inv=dot(perpendicular,ray.xy)/dot(perpendicular,refA.xy);
 float z=1./max(inv,.000001);
 vec3 v=ray*z;
 float along=dot(v.xy-refA.xy,axis)/dot(axis,axis);
 float drop=refA.z+(cableB.z-cableA.z)*along-v.z;
 float width=mix(cableA.z-cableA.w,cableB.z-cableB.w,along);
 xyz=v+eye;n=cableN;shares=vec4(1.);slot=31;
 uv=vec2(mix(cableU.x,cableU.y,along),drop/max(width,.025));
 runoffSignal=vec2(0.);
 gl_Position=vec4(ndc*z,.24-z,z);
}
`;

// Green's theorem. Integrate clamped y along each oriented edge clipped
// to a single pixel's x range. A shared endpoint has zero area by itself.
const integral=String.raw`
flat in vec4 cable01,cable23;
float cableEdge(vec2 a,vec2 b){
 vec2 x=clamp(vec2(a.x,b.x),0.,1.);
 if(x.y==x.x)return 0.;
 vec2 y=a.y+(x-a.x)*((b.y-a.y)/(b.x-a.x));
 float lo=min(y.x,y.y),hi=max(y.x,y.y);
 if(lo>=1.)return x.y-x.x;
 if(hi<=0.)return 0.;
 vec2 t=clamp(vec2(lo,hi),0.,1.);
 float avg=hi-lo<.00001?.5*(t.x+t.y):
  (.5*(t.y*t.y-t.x*t.x)+max(hi-1.,0.))/(hi-lo);
 return (x.y-x.x)*avg;
}
float cableArea(){
 vec2 o=floor(gl_FragCoord.xy);
 vec2 a=cable01.xy-o,b=cable01.zw-o,c=cable23.xy-o,d=cable23.zw-o;
 return clamp(abs(cableEdge(a,b)+cableEdge(b,c)+cableEdge(c,d)+cableEdge(d,a)),0.,1.);
}
`;

export function wireSources(vertex,fragment){
  const mark="void main(){";
  const index=vertex.indexOf(mark),end=fragment.lastIndexOf("}");
  check(index>0&&vertex.includes("out vec2 runoffSignal;")&&vertex.includes("vec4 project(vec3 p)")&&
    fragment.includes("out vec4 pixel;")&&fragment.includes("weatherPath(")&&
    fragment.indexOf(mark)>0&&end>fragment.indexOf(mark),"Changed terrain shader layout");
  // Reuse the complete ground fragment shader, including weather and shadows.
  const shade=fragment.slice(0,end).replace(mark,integral+mark)+
    "\n pixel.a=cableArea();\n}\n";
  return [vertex.slice(0,index)+vertexMain,shade];
}

function batch(gl,shader){
  const vao=gl.createVertexArray(),buffer=gl.createBuffer();
  const size=gl.getUniformLocation(shader.p,"cableSize");
  const dispose=()=>{gl.deleteVertexArray(vao);gl.deleteBuffer(buffer);};
  let packed=new Uint8Array(0);
  try{
    check(vao&&buffer&&size!==null,"Missing cable resources");
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    for(const [i,n,t,normal,at] of [
      [6,4,gl.FLOAT,false,0],[7,4,gl.FLOAT,false,16],
      [8,2,gl.FLOAT,false,32],[9,3,gl.BYTE,true,40]
    ]){
      gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,t,normal,stride,at);
      gl.vertexAttribDivisor(i,1);
    }
    gl.bindVertexArray(null);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Cable layout failed");
  }catch(e){dispose();throw e;}
  function upload(source,list){
    const n=list.length*stride;
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    if(n>packed.byteLength){
      packed=new Uint8Array(Math.ceil(list.length/64)*64*stride);
      gl.bufferData(gl.ARRAY_BUFFER,packed.byteLength,gl.DYNAMIC_DRAW);
    }
    list.sort((a,b)=>b.z-a.z||a.index-b.index);
    let i=0;
    for(const {index} of list){
      const start=index*stride;
      packed.set(source.subarray(start,start+stride),i);i+=stride;
    }
    gl.bufferSubData(gl.ARRAY_BUFFER,0,packed.subarray(0,n));
  }
  function colour(width,height,n){
    gl.uniform2f(size,width,height);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,n);
  }
  return {dispose,upload,colour,get bytes(){return 2*packed.byteLength;}};
}

function submit(gl,report,list){
  for(const [first,count] of list){
    gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,first*4);
    report.triangles+=count/3;report.calls++;
  }
}

export function wireStudy(gl,meta,compile){
  let plan,rows,bytes,pending,shader,stream,closed=false,decoded=0,transferred=0;
  let current=null;
  async function init(){
    const response=await fetch(root+"lab-wire.json",{cache:"no-store"});
    check(response.ok,"Generate the cable coverage study first");
    const manifest=await response.arrayBuffer();
    await matching(manifest,wireDigest,"wire");
    const doc=JSON.parse(new TextDecoder().decode(manifest));
    const next=wireIndex(meta,doc);
    const raw=await packet(doc.packet);
    const checked=wireRecords(raw,doc.count);
    check(!closed,"Cable study disposed");
    shader=compile();
    stream=batch(gl,shader);
    plan=next;rows=checked;bytes=new Uint8Array(raw);
    decoded=manifest.byteLength+raw.byteLength;
    transferred=manifest.byteLength+doc.packet.bytes;
    return 0;
  }
  function load(){
    if(closed)return Promise.reject(Error("Cable study disposed"));
    pending??=init().catch(e=>{pending=null;throw e;});
    return pending;
  }
  function begin(view,width,height){
    check(plan&&!closed&&Number.isInteger(width)&&Number.isInteger(height)&&width>0&&height>0,
      "Load the cable study before drawing");
    current={view,width,height,selected:[],depth:[]};
  }
  // The caller has flushed the preceding material, bound slot 31 and the
  // original VAO. Alternate civil meshes keep their own original draw.
  function partition(tile,part,report){
    const rec=tile.record,geo=tile.geo;
    if(!current||part.slot!==31||!geo.record||geo.record.file!==rec.file)return false;
    const row=plan.get(rec.id);
    if(!row||row.file!==rec.file)return false;
    const {view}=current;
    if(sideDistance(view.eye[0],view.eye[1],row.box)>150)return false;
    const {taken,regular,selected}=wireRanges(row,part,view,rows);
    if(!selected.length)return false;
    submit(gl,report,regular);
    current.selected.push(...selected);
    current.depth.push({vao:geo.vao,taken});
    return true;
  }
  // Called after opaque surfaces and plants, before screen-space effects.
  // Both passes respect the caller's scissor. Its standard state here is
  // GEQUAL, depth writes on, RGBA on and blending off.
  function draw(report,bind){
    if(!current)return;
    const {width,height,selected,depth}=current;
    current=null;
    report.wireQuads=selected.length;
    if(!selected.length)return;
    try{
      bind(shader);
      stream.upload(bytes,selected);
      gl.depthMask(false);
      gl.enable(gl.BLEND);
      gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
      stream.colour(width,height,selected.length);
      report.triangles+=2*selected.length;report.calls++;
      report.uploads=(report.uploads||0)+1;
      gl.disable(gl.BLEND);gl.depthMask(true);
      gl.colorMask(false,false,false,false);
      // Submit exact original depth samples, including both windings.
      bind(null);
      for(const {vao,taken} of depth){gl.bindVertexArray(vao);submit(gl,report,taken);}
    }finally{
      gl.colorMask(true,true,true,true);gl.depthMask(true);
      gl.disable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ZERO);
      gl.bindVertexArray(null);
    }
  }
  function dispose(){
    if(closed)return;
    closed=true;stream?.dispose();
    if(shader)gl.deleteProgram(shader.p);
    plan=rows=bytes=stream=current=null;decoded=0;
  }
  return {load,begin,partition,draw,dispose,
    get resident(){return decoded+(stream?.bytes||0);},get transferred(){return transferred;}};
}
