// Original V9 road-water study. The two channels are accumulated downhill
// transport and signed distance below a capped spill head. No physics edits.
import {root,check,packet} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";

export const runoffDigest="1b2712d75bbe461e1d606a5cd709807c0bb9de3154aaa15c2e587dc2c2dac138";
const parent="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03";
const binary="55767b4c3d5c7fcf4f04e9c79c03d755717283cb4a7e36579fa3495c58a3493c.bin";
const selected=slot=>slot===2||slot===6||slot===11;
// Registered after the immutable water field. Both wall revisions move
// non-road data in the VAO. The three road parts and indices remain identical.
const wallBase="72d3ede49d1c276cdcc94c31305c0d9ae96884b924bfdedd5e28484223e229b6.bin";
const wallFiles=[
  "da661491f5ec674c0806288bf3460b23d47c0177e10773f2b030fa10cc6e1c88.bin",
  "7f3b19575ca6247a42ba5587a4e94b07c4eb1845528d082b56023f85901d8d93.bin"
];

export function checkRunoff(meta,doc){
  check(doc.schema===1&&doc.id==="bceeb93f22d4a11d"&&doc.id===meta.id&&doc.frame===meta.frame&&
    doc.mesh===meta.mesh&&doc.parent===parent&&doc.packet.compressed===true&&
    doc.packet.file===binary&&doc.packet.bytes===884659&&doc.packet.size===1853042,
    "Unregistered runoff field");
  const rows=new Map();
  const terrain=meta.terrain.filter(t=>t.parts.some(([slot])=>selected(slot)));
  check(terrain.length===145&&doc.cells.length===terrain.length,"Missing runoff cells");
  let next=0;
  for(const [i,[id,versions,groups]] of doc.cells.entries()){
    const cell=terrain[i];
    const parts=cell.parts.filter(([slot])=>selected(slot));
    check(!rows.has(id)&&cell.id===id&&versions[0]===cell.file&&groups.length===parts.length,
      "Pavement source changed");
    for(const [j,[slot,n,start]] of groups.entries()){
      check(parts[j][0]===slot&&parts[j][1]===n&&next===start,"Road vertex order changed");
      next+=2*n;
    }
    const extra=id==="25_-66"&&cell.file===wallBase?wallFiles:[];
    rows.set(id,{versions:[...versions,...extra],groups});
  }
  check(next===doc.packet.size,"Truncated road layout");
  return rows;
}

// A replacement wall can change the number of terrain vertices before a
// road slot. Use the actual VAO source. Each allowed file was checked for
// identical vertex and index bytes inside every road and shelter section.
export function runoffBytes(source,row,record){
  check(row.versions.includes(record.file),"Unknown runoff tile revision");
  const n=record.parts.reduce((sum,part)=>sum+part[1],0);
  const data=new Uint8Array(2*n);
  let i=0,offset=0;
  for(const [slot,count] of record.parts){
    if(selected(slot)){
      const group=row.groups[i++];
      check(group&&group[0]===slot&&group[1]===count&&group[2]+count*2<=source.length,
        "Unexpected road vertex count");
      data.set(source.subarray(group[2],group[2]+count*2),offset);
    }
    offset+=2*count;
  }
  check(i===row.groups.length,"Missing paved section");
  return data;
}

export function attachRunoff(gl,geo,data,release){
  const previous=gl.getParameter(gl.VERTEX_ARRAY_BINDING);
  const old=gl.getParameter(gl.ARRAY_BUFFER_BINDING);
  const handle=gl.createBuffer();
  check(handle,"Runoff allocation failed");
  try{
    gl.bindVertexArray(geo.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,handle);
    gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
    gl.vertexAttribPointer(5,2,gl.UNSIGNED_BYTE,true,2,0);
    gl.enableVertexAttribArray(5);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Runoff upload failed");
  }catch(error){
    gl.disableVertexAttribArray(5);
    gl.deleteBuffer(handle);
    throw error;
  }finally{
    gl.bindVertexArray(previous);
    gl.bindBuffer(gl.ARRAY_BUFFER,old);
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

export function runoffMap(gl,meta){
  const seen=new WeakSet();
  let rows,source,waiting,resident=0;
  async function prepare(){
    const reply=await fetch(root+"lab-runoff.json",{cache:"no-store"});
    check(reply.ok,"Missing runoff study");
    const bytes=await reply.arrayBuffer();
    await matching(bytes,runoffDigest,"runoff");
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    rows=checkRunoff(meta,doc);
    source=new Uint8Array(await packet(doc.packet));
    resident=source.byteLength;
    return doc.packet.bytes+bytes.byteLength;
  }
  async function load(){
    if(source)return 0;
    if(waiting){await waiting;return 0;}
    waiting=prepare();
    try{return await waiting;}finally{waiting=null;}
  }
  function attach(tiles){
    check(source,"Load the road field before drawing");
    for(const {record,geo,dist,sky} of tiles){
      // 510 m film range plus streaming and cell-edge margin.
      if(sky||dist>580||seen.has(geo))continue;
      const row=rows.get(record.id);
      if(row){
        check(geo.record?.id===record.id,"Ambiguous VAO source");
        const data=runoffBytes(source,row,geo.record);
        const size=data.byteLength;
        attachRunoff(gl,geo,data,()=>{resident-=size;});
        resident+=size;
      }
      seen.add(geo);
    }
  }
  return {load,attach,get resident(){return resident;}};
}

export function runoffVertex(source){
  const declaration="layout(location=4) in float source;";
  const output="gl_Position=project(position);";
  check(source.includes(declaration)&&source.includes(output)&&!source.includes("runoffAttr"),
    "Unexpected road vertex shader");
  return source.replace(declaration,declaration+"\nlayout(location=5) in vec2 runoffAttr;\nout vec2 runoffSignal;")
    .replace(output,"runoffSignal=runoffAttr;\n "+output);
}

// Both the coloured road and the resolved reflection use the same head
// and film values. At zero film a damp porous surface can persist. It has
// no continuous puddle or sharp reflected image.
export const runoffGLSL=`
uniform bool runoffStudy;
in vec2 runoffSignal;
vec2 runoffWater(float pools,float film,float aggregate){
  float transport=runoffSignal.x-128./255.;
  float depth=runoffSignal.y*64.-56.;
  float filmWeight=smoothstep(.0,.72,film);
  float edge=depth+.24*aggregate-3.4*(1.-filmWeight);
  float pocket=filmWeight*smoothstep(-.20,.90,edge);
  float shoulder=clamp(pools+transport*(1.18-.26*filmWeight),.0,1.);
  return vec2(mix(shoulder,1.,pocket),pocket);
}
`;
