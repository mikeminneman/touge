// Private V9 dry mix, applied only in the candidate asphalt pass.
// Attribute 5 stays with runoff and 6–9 stay available to the cable program.
import {check,packet,root} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";

export const courseDigest="23473f48128b7ab991ad3079306a7087104c5ee18e229ae1b23738a504b802ef";
const parent="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03";
const binary="46da090e631e80820497fa86b94c3f6d98b0983d3b9eeb5d5cf7395d3392f2a3.bin";
const selected=slot=>slot===2||slot===11;

// The receipt lists only replacement cells whose pavement vertex and index
// bytes matched the original. Other slots in those cells can have new offsets.
export function courseIndex(meta,doc){
  check(doc.schema===1&&doc.parent===parent&&doc.id===meta.id&&meta.id==="bceeb93f22d4a11d"&&
    doc.mesh===meta.mesh&&doc.frame===meta.frame&&doc.packet.file===binary&&
    doc.packet.compressed===true&&doc.packet.bytes===315250&&doc.packet.size===692360,
    "Unregistered road grain");
  const cells=meta.terrain.filter(t=>t.parts.some(p=>selected(p[0])));
  check(doc.cells.length===144&&cells.length===144,"Missing road grain cells");
  const index=new Map();
  let offset=0,alternates=0;
  for(const [i,[id,versions,groups]] of doc.cells.entries()){
    const record=cells[i],parts=record.parts.filter(p=>selected(p[0]));
    check(!index.has(id)&&id===record.id&&versions[0]===record.file&&
      versions.length===new Set(versions).size&&parts.length===groups.length,"Changed road grain binding");
    for(const [j,[slot,n,k,at]] of groups.entries()){
      const orig=parts[j];
      check(slot===orig[0]&&n===orig[1]&&k===orig[2]&&offset===at,"Changed road section");
      offset+=n;
    }
    index.set(id,{id,versions,groups});
    alternates+=versions.length-1;
  }
  check(offset===doc.packet.size&&alternates===8,"Incomplete road grain");
  return index;
}

export function courseBytes(source,row,record){
  check(row.id===record.id&&row.versions.includes(record.file),"Unregistered road geometry");
  const data=new Uint8Array(record.parts.reduce((sum,p)=>sum+p[1],0));
  let i=0,start=0;
  for(const [slot,n,k] of record.parts){
    if(selected(slot)){
      const group=row.groups[i++];
      check(group&&group[0]===slot&&group[1]===n&&group[2]===k&&group[3]>=0&&
        group[3]+n<=source.length,"Changed road geometry layout");
      data.set(source.subarray(group[3],group[3]+n),start);
    }
    start+=n;
  }
  check(i===row.groups.length,"Missing asphalt section");
  return data;
}

export function bindCourse(gl,geo,bytes,release){
  const vao=gl.getParameter(gl.VERTEX_ARRAY_BINDING);
  const vbo=gl.getParameter(gl.ARRAY_BUFFER_BINDING);
  const handle=gl.createBuffer();
  check(handle,"Road coordinate allocation failed");
  try{
    gl.bindVertexArray(geo.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,handle);
    gl.bufferData(gl.ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
    gl.vertexAttribPointer(10,1,gl.UNSIGNED_BYTE,true,1,0);
    gl.enableVertexAttribArray(10);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Road coordinate upload failed");
  }catch(error){
    gl.disableVertexAttribArray(10);
    gl.deleteBuffer(handle);
    throw error;
  }finally{
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,vbo);
  }
  const dispose=geo.dispose;
  let freed=false;
  geo.dispose=function(){
    if(freed)return;
    freed=true;
    gl.deleteBuffer(handle);
    release();
    dispose.call(this);
  };
}

export function courseMap(gl,meta){
  const seen=new WeakSet();
  let rows,data,pending,resident=0;
  async function prepare(){
    const response=await fetch(root+"lab-course.json",{cache:"no-store"});
    check(response.ok,"Missing road grain map");
    const raw=await response.arrayBuffer();
    await matching(raw,courseDigest,"road coordinates");
    const doc=JSON.parse(new TextDecoder().decode(raw));
    rows=courseIndex(meta,doc);
    const field=new Uint8Array(await packet(doc.packet));
    check(!field.includes(0),"Empty road coordinate");
    data=field;
    resident=data.byteLength;
    return doc.packet.bytes+raw.byteLength;
  }
  async function load(){
    if(data)return 0;
    if(pending){await pending;return 0;}
    pending=prepare();
    try{return await pending;}finally{pending=null;}
  }
  function attach(tiles){
    check(data,"Load the road field first");
    for(const {record,geo,dist,sky} of tiles){
      if(sky||dist>225||seen.has(geo))continue;
      const row=rows.get(record.id);
      if(row){
        const bytes=courseBytes(data,row,geo.record);
        const size=bytes.byteLength;
        bindCourse(gl,geo,bytes,()=>{resident-=size;});
        resident+=size;
      }
      seen.add(geo);
    }
  }
  return {load,attach,get resident(){return resident;}};
}

// The original mask remains live on every other material. All 692,360 road
// entries have zero BGRA. Use a temporary copy of one varying component only
// in the enabled trial. Neither the VAO's original VBO nor its layout changes.
export function courseVertex(source){
  const decl="layout(location=5) in vec2 runoffAttr;";
  const at="runoffSignal=runoffAttr;";
  check(source.includes(decl)&&source.includes(at)&&!source.includes("courseAttr"),"Changed runoff shader");
  return source.replace(decl,decl+"\nlayout(location=10) in float courseAttr;\nuniform bool courseStudy;")
   .replace(at,at+"\n if(courseStudy&&(slot==2||slot==11)&&all(equal(mask,vec4(0.))))shares.r=courseAttr;");
}

// The road coordinate carries alignment, never width or a lane assignment.
// Aperiodic ENU fields interrupt the low-frequency cross-road variation.
// Do not follow texture-chart wraps, paint lines or guessed wheel tracks.
export const courseShader=`
uniform bool courseStudy;
vec3 courseSurface(vec3 rgb,vec3 pos,vec3 norm,int face,vec2 chart,float signal,float d,mat2 stepM){
  if((face!=2&&face!=11)||signal<=0.||d>=104.)return rgb;
  float footprint=max(length(stepM[0]),length(stepM[1]))/max(.5,abs(norm.z));
  float weight=(1.-smoothstep(42.,104.,d))*(1.-smoothstep(.24,.92,footprint));
  if(weight<=0.)return rgb;
  float across=(signal*255.-128.)*.04;
  vec2 p=mat2(.8,.6,-.6,.8)*pos.xy;
  float swale=noise(p*.072)-.5;
  float drift=noise(p*.208)-.5;
  float band=noise(vec2(.94*across+.50*drift+.017*p.y,.078*p.x+.029*p.y))-.5;
  float finer=1.-smoothstep(.064,.29,footprint);
  float grain=noise(vec2(2.08*across-.38*drift+.029*p.x,.184*p.y-.061*p.x))-.5;
  float edge=smoothstep(2.55,3.83,abs(across)+.36*drift);
  float matrix=.025*swale+.052*band+.038*grain*finer;
  float dust=edge*(.014+.025*drift+.018*grain*finer);
  return rgb+weight*(vec3(clamp(matrix,-.043,.043))+vec3(1.,.71,.28)*dust);
}
`;
