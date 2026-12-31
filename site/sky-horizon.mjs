// Optional distant corridor. Reuse the V9 surface packets and material layout.
// The near pass owns the 1,220 m boundary and the entire shadow pass.
import {matching} from "./art-stream.mjs";
import {visible} from "./art-pass-model.mjs";
import {unpack} from "./growth-assets.mjs";
import {check,packet,root,sideDistance} from "./growth-model.mjs";

export const horizonDigest="cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da";
const parent="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03";
const slots=[1,2,5,7,12,13,14];
const end=1220,nearLoad=1260;
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

export function registerHorizon(meta,doc){
  check(doc.schema===1&&doc.index===parent&&doc.id==="bceeb93f22d4a11d"&&
    doc.id===meta.id&&doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    doc.drive===meta.drive.file&&doc.step===50&&doc.near_end===end&&doc.lookahead===5600&&
    same(doc.slots,slots),"Changed V9 horizon registration");
  const original=new Map(meta.terrain.map(row=>[row.id,row]));
  check(original.size===meta.terrain.length&&original.get("sky")?.file===doc.sky,"Wrong regional terrain");
  const used=new Set();
  const rows=doc.tiles.map(row=>{
    const source=original.get(row.id);
    check(row.id!=="sky"&&!used.has(row.id)&&source?.file===row.source&&
      same(row.box,source.box),"Horizon tile changed");
    used.add(row.id);
    let offset=0,size=0;
    const spans=[],parts=[];
    for(const part of source.parts){
      const [slot,n,k]=part,bytes=n*28+k*4;
      if(slots.includes(slot)){
        check(n>0&&k>0&&k%3===0,"Invalid horizon section");
        spans.push([offset,bytes]);parts.push(part);size+=bytes;
      }
      offset+=bytes;
    }
    check(offset===source.size&&size===row.size&&parts.length&&
      same(parts.map(p=>p.slice(0,3)),row.parts),"Horizon section mismatch");
    return {source,size,parts,spans};
  });
  const selected=new Set();
  check(doc.adjacent.length===282,"Wrong horizon band count");
  for(const band of doc.adjacent){
    let last=-1;
    for(const i of band){
      check(Number.isInteger(i)&&i>last&&i<rows.length,"Invalid horizon index");
      selected.add(i);last=i;
    }
  }
  check(selected.size===rows.length,"Unaddressed horizon cell");
  return {rows,adjacent:doc.adjacent,step:doc.step};
}

export function horizonSelection(reg,eye,guide,borrow){
  check(eye.length===3&&eye.every(Number.isFinite)&&Number.isFinite(guide),"Unknown horizon pose");
  const key=Math.max(0,Math.min(reg.adjacent.length-1,Math.round(guide/reg.step)));
  const draw=[],shared=[];
  for(const id of reg.adjacent[key]){
    const row=reg.rows[id],d=sideDistance(eye[0],eye[1],row.source.box);
    if(d<=end)continue;
    if(borrow&&d<=nearLoad)shared.push(row.source.id);
    else draw.push(id);
  }
  return {draw,shared};
}

export function horizonSections(raw,row){
  check(raw.byteLength===row.source.size,"Truncated horizon packet");
  if(row.size===raw.byteLength)return unpack(raw,row);
  const sub=new Uint8Array(row.size);
  let at=0;
  for(const [offset,n] of row.spans){
    sub.set(new Uint8Array(raw,offset,n),at);at+=n;
  }
  check(at===sub.byteLength,"Missing horizon section");
  return unpack(sub.buffer,row);
}

export const horizonV2Digest="85a17de602d417d8ffa16cb1f7fa6cdf2e7ffad7384cba64f87f27ea0ff57337";

export function registerHorizonV2(meta,doc){
  check(doc.schema===2&&doc.predecessor===horizonDigest&&doc.cell===8&&doc.lookahead===10000,
    "Unregistered horizon depth study");
  const plan=registerHorizon(meta,{...doc,schema:1,lookahead:5600});
  check(doc.masks.length>0&&doc.windows.length===plan.adjacent.length&&doc.masks.every(row=>
    row.length===16&&row.some(v=>v)&&row.every(v=>Number.isInteger(v)&&v>=0&&v<=65535)),
    "Bad horizon visibility masks");
  for(const row of plan.rows)check(/^-?\d+_-?\d+$/.test(row.source.id),"Wrong horizon lattice");
  const seen=new Set();
  plan.windows=plan.adjacent.map((ids,k)=>{
    const list=doc.windows[k];
    check(ids.length===list.length,"Missing horizon visibility keys");
    return new Map(ids.map((id,j)=>{
      const n=list[j];
      check(Number.isInteger(n)&&n>=0&&n<doc.masks.length,"Unknown horizon mask");
      seen.add(n);
      return [id,doc.masks[n]];
    }));
  });
  check(seen.size===doc.masks.length,"Unused horizon masks");
  return plan;
}

export const horizonV3Digest="01624c1fd46af3a6e4cf398df6fad6a9ace64ba8bb9e37e73582733fad85c50c";
export const horizonCertificate="039f0d6f7e5e2263f22de046642280fed3ca2e719a0a95e78dca24794df18037";

export function registerHorizonV3(meta,doc){
  check(doc.schema===3&&doc.predecessor===horizonV2Digest&&doc.original===horizonDigest&&
    doc.certificate===horizonCertificate&&same(doc.eye_bounds,[-4,4,0.55,14]),
    "Unregistered horizon relief study");
  return registerHorizonV2(meta,{...doc,schema:2,predecessor:doc.original});
}

export function horizonCells({vertices,indices},id){
  const [x,y]=id.split("_").map(v=>16*Number(v));
  const v=new Float32Array(vertices.buffer,vertices.byteOffset,vertices.byteLength/4);
  const labels=new Uint8Array(indices.length/3);
  for(let j=0,i=0;i<indices.length;i+=3,j++){
    const a=indices[i]*7,b=indices[i+1]*7,c=indices[i+2]*7;
    const u=Math.floor((v[a]+v[b]+v[c])/24)-x;
    const w=Math.floor((v[a+1]+v[b+1]+v[c+1])/24)-y;
    labels[j]=Math.min(15,Math.max(0,u))+16*Math.min(15,Math.max(0,w));
  }
  return labels;
}

// Retain the parent vertex buffer, corner order and material. The CPU never
// edits a packed face. Only this optional renderer owns the returned indices.
export function maskedHorizon(source,labels,mask){
  const out=new Uint32Array(source.indices.length),parts=[];
  let n=0;
  for(const part of source.parts){
    const first=n;
    for(let i=part.first,end=i+part.count;i<end;i+=3){
      const k=labels[i/3];
      if(!(mask[k>>>4]&(1<<(k&15))))continue;
      out[n++]=source.indices[i];out[n++]=source.indices[i+1];out[n++]=source.indices[i+2];
    }
    if(n>first)parts.push({slot:part.slot,box:[first,n-first,...part.box.slice(2)],first,count:n-first});
  }
  check(n>0,"Empty horizon visibility mask");
  return {indices:out.subarray(0,n),parts};
}

function visibilityUpload(gl,geo,ibo,source,labels){
  let last=null;
  geo.bytes+=source.indices.byteLength+labels.byteLength;
  geo.refresh=mask=>{
    if(mask===last)return 0;
    const batch=maskedHorizon(source,labels,mask);
    gl.bindVertexArray(geo.vao);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,batch.indices,gl.DYNAMIC_DRAW);
    gl.bindVertexArray(null);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Horizon index upload failed");
    const delta=batch.indices.byteLength-(last?geo.indexBytes:0);
    last=mask;geo.indexBytes=batch.indices.byteLength;
    geo.parts=batch.parts;geo.bytes+=delta;
    return delta;
  };
}

function upload(gl,raw,row,mask){
  const {vertices,indices,parts}=horizonSections(raw,row);
  const vao=gl.createVertexArray(),vbo=gl.createBuffer(),ibo=gl.createBuffer();
  function dispose(){gl.deleteVertexArray(vao);gl.deleteBuffer(vbo);gl.deleteBuffer(ibo);}
  try{
    check(vao&&vbo&&ibo,"No memory for distant terrain");
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,vbo);
    gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);
    if(!mask)gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
    for(const [i,k,kind,norm,start] of [[0,3,gl.FLOAT,false,0],[1,3,gl.BYTE,true,12],
      [4,1,gl.UNSIGNED_BYTE,false,15],[2,2,gl.FLOAT,false,16],[3,4,gl.UNSIGNED_BYTE,true,24]]){
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,k,kind,norm,28,start);
    }
    gl.bindVertexArray(null);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Horizon upload failed");
    const geo={vao,parts,dispose,bytes:vertices.byteLength};
    if(mask){
      visibilityUpload(gl,geo,ibo,{parts,indices},horizonCells({vertices,indices},row.source.id));
      geo.refresh(mask);
    }else geo.bytes+=indices.byteLength;
    return geo;
  }catch(e){dispose();throw e;}
}

export function horizon(gl,meta,notify,fail){
  return createHorizon(gl,notify,fail,meta,"lab-horizon.json",horizonDigest,registerHorizon);
}

export function horizonV2(gl,meta,notify,fail){
  return createHorizon(gl,notify,fail,meta,"lab-horizon-v2.json",horizonV2Digest,registerHorizonV2);
}

export function horizonV3(gl,meta,notify,fail){
  return createHorizon(gl,notify,fail,meta,"lab-horizon-v3.json",horizonV3Digest,registerHorizonV3);
}

export function createHorizon(gl,notify,fail,meta,name,digest,read,select=null){
  let masks;
  let urgent=null,deferred=0;
  let reg,loading,ended=false;
  let resident=0,transferred=0;
  let borrowed=[],queue=[],active=new Set();
  const owned=new Map(),running=new Set();
  async function start(){
    const reply=await fetch(root+name,{cache:"no-store"});
    check(reply.ok,"Generate the local horizon study first");
    const bytes=await reply.arrayBuffer();
    await matching(bytes,digest,"horizon");
    const data=read(meta,JSON.parse(new TextDecoder().decode(bytes)));
    check(!ended,"Horizon disposed");
    reg=data;
    resident+=bytes.byteLength;transferred+=bytes.byteLength;
    return 0; // Accounted by this loader, not by the static per-scene block.
  }
  function load(){
    loading??=start().catch(e=>{loading=null;throw e;});
    return loading;
  }
  function pump(){
    while(!ended&&queue.length&&running.size<3){
      const id=queue.shift();
      if(!active.has(id)||running.has(id)||owned.has(id))continue;
      running.add(id);
      const row=reg.rows[id];
      packet(row.source).then(raw=>{
        transferred+=row.source.bytes;
        if(!ended&&active.has(id)){
          const geo=upload(gl,raw,row,masks?.get(id));
          owned.set(id,geo);resident+=geo.bytes;
        }
      }).catch(e=>{if(!ended){dispose();fail(e);}}).finally(()=>{
        running.delete(id);
        if(!ended){pump();notify();}
      });
    }
  }
  function update(eye,guide,near,view){
    if(ended)return;
    const choices=eye&&reg?horizonSelection(reg,eye,guide,!!near):{draw:[],shared:[]};
    const {shared}=choices;
    const picked=select&&eye&&reg?select(reg,choices.draw,view,owned,running):null;
    const draw=picked?.draw??choices.draw;
    urgent=picked?.urgent;
    deferred=choices.draw.length-draw.length;
    masks=eye&&reg?.windows?reg.windows[Math.max(0,Math.min(reg.windows.length-1,Math.round(guide/reg.step)))]:null;
    const ids=new Set(shared);
    // Borrow only published VAOs. The existing near streamer owns every deletion.
    borrowed=ids.size?near.filter(tile=>ids.has(tile.record.id)).map(t=>t.geo):[];
    active=new Set(draw);
    for(const [id,geo] of owned){
      if(active.has(id)){
        if(masks)resident+=geo.refresh(masks.get(id));
        continue;
      }
      geo.dispose();owned.delete(id);resident-=geo.bytes;
    }
    queue=draw.filter(id=>!owned.has(id)&&!running.has(id));
    // Keep the original draw order, only prioritise fetches for visible cells.
    if(urgent)queue.sort((a,b)=>Number(urgent.has(b))-Number(urgent.has(a)));
    pump();
  }
  function draw(view,report,bindSlot){
    if(urgent){
      report.horizonDeferred=deferred;
      report.horizonVisiblePending=0;
      for(const id of urgent)if(!owned.has(id))report.horizonVisiblePending++;
    }
    let slot;
    function paint(geo){
      let bound=false;
      for(const part of geo.parts){
        if(!slots.includes(part.slot)||!visible(part.box,view.clip))continue;
        if(!bound){gl.bindVertexArray(geo.vao);bound=true;}
        if(slot!==part.slot){slot=part.slot;bindSlot(slot);}
        gl.drawElements(gl.TRIANGLES,part.count,gl.UNSIGNED_INT,part.first*4);
        report.triangles+=part.count/3;report.calls++;
        report.horizonTriangles=(report.horizonTriangles||0)+part.count/3;
      }
    }
    for(const geo of borrowed)paint(geo);
    for(const id of active)if(owned.has(id))paint(owned.get(id));
    gl.bindVertexArray(null);
  }
  function dispose(){
    if(ended)return;
    ended=true;
    for(const geo of owned.values())geo.dispose();
    owned.clear();active.clear();queue=[];borrowed=[];resident=0;
  }
  return {load,update,draw,dispose,
    get resident(){return resident;},get transferred(){return transferred;},
    get pending(){return active.size-owned.size;},
    get blocked(){return active.size!==owned.size;}};
}
