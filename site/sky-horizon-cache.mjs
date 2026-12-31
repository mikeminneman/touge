// Optional all-direction horizon cache. Reuse the exact V4 masks and original
// packet bytes. An inactive band may keep data warm but can never draw it.
import {matching} from "./art-stream.mjs";
import {visible} from "./art-pass-model.mjs";
import {check,packet,root,sideDistance} from "./growth-model.mjs";
import {horizonCells,horizonSections,horizonSelection,maskedHorizon} from "./sky-horizon.mjs";
import {horizonV4Digest,registerHorizonV4} from "./sky-horizon-v4.mjs";

const warmDistance=1200,bridgeBands=20;
const attributes=[[0,3,"FLOAT",false,0],[1,3,"BYTE",true,12],[4,1,"UNSIGNED_BYTE",false,15],
  [2,2,"FLOAT",false,16],[3,4,"UNSIGNED_BYTE",true,24]];

// A span is one lifetime of a source tile. Bridge short gaps without requesting
// absent cells. Every mask for that lifetime is a subset of its union.
export function cachePlan(reg,bridge=bridgeBands){
  check(Number.isInteger(bridge)&&bridge>=2&&bridge<=reg.windows.length,"Invalid horizon retention");
  const latest=new Map(),bands=[];
  for(const [k,window] of reg.windows.entries()){
    const table=new Map();
    for(const [id,mask] of window){
      let span=latest.get(id);
      if(!span||k-span.last>bridge+1){
        span={id,first:k,last:k,bits:new Uint16Array(16)};
        latest.set(id,span);
      }
      span.last=k;
      for(let y=0;y<16;y++)span.bits[y]|=mask[y];
      table.set(id,span);
    }
    bands.push(table);
  }
  return bands;
}

// The current band owns precisely the V4 draw list. The next 50 m on each
// side are fetched without relying on heading, speed, or which way we travel.
export function cacheWindow(reg,bands,origin,guide,borrow){
  const {draw,shared}=horizonSelection(reg,origin,guide,borrow);
  const key=Math.max(0,Math.min(bands.length-1,Math.round(guide/reg.step)));
  const need=new Map(),masks=new Map();
  for(const id of draw){
    need.set(id,bands[key].get(id));
    masks.set(id,reg.windows[key].get(id));
  }
  for(const k of [key,key-1,key+1]){
    if(!bands[k])continue;
    for(const [id,span] of bands[k]){
      if(!need.has(id)&&sideDistance(origin[0],origin[1],reg.rows[id].source.box)>warmDistance)
        need.set(id,span);
    }
  }
  return {key,need,masks,draw,shared};
}

// Preserve every original vertex attribute and triangle corner order. Copy
// whole 28-byte records. Do not coalesce coincident material/UV boundaries.
export function foldHorizon(raw,row,span){
  const source=horizonSections(raw,row);
  const cells=horizonCells(source,row.source.id);
  const take=maskedHorizon(source,cells,span.bits);
  const remap=new Int32Array(source.vertices.length/28).fill(-1);
  let count=0;
  for(const id of take.indices)if(remap[id]===-1)remap[id]=count++;
  check(count>0&&count<=65535,"Horizon vertex count exceeds 16-bit element range");
  const vertices=new Uint8Array(count*28),indices=new Uint16Array(take.indices.length);
  const lines=new Uint32Array(vertices.buffer);
  const from=new Uint32Array(source.vertices.buffer,source.vertices.byteOffset,source.vertices.length/4);
  for(let i=0;i<remap.length;i++)if(remap[i]>=0){
    const j=remap[i]*7;
    for(let k=0;k<7;k++)lines[j+k]=from[7*i+k];
  }
  for(let i=0;i<indices.length;i++)indices[i]=remap[take.indices[i]];
  const labels=horizonCells({vertices,indices},row.source.id);
  return {vertices,indices,parts:take.parts,labels};
}

export function foldWindow(fold,span,mask){
  check(mask?.length===16&&mask.every((q,y)=>(q&~span.bits[y])===0),"Missing horizon span");
  const batch=maskedHorizon(fold,fold.labels,mask);
  return {parts:batch.parts,indices:new Uint16Array(batch.indices)};
}

// Only the compact element references and labels remain CPU-resident.
// The shared vertex buffer is never regenerated on a pan or a band change.
function upload(gl,fold,span){
  const vao=gl.createVertexArray(),vbo=gl.createBuffer(),ibo=gl.createBuffer();
  function dispose(){gl.deleteVertexArray(vao);gl.deleteBuffer(vbo);gl.deleteBuffer(ibo);}
  function checkUpload(){
    gl.bindVertexArray(null);
    check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR,"Horizon cache upload failed");
  }
  try{
    check(vao&&vbo&&ibo,"No memory for horizon cache");
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,vbo);
    gl.bufferData(gl.ARRAY_BUFFER,fold.vertices,gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);
    for(const [i,k,type,normal,offset] of attributes){
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,k,gl[type],normal,28,offset);
    }
    checkUpload();
    const bytes=fold.vertices.byteLength+fold.indices.byteLength+fold.labels.byteLength;
    fold.vertices=null;
    const geo={vao,span,dispose,bytes,parts:[],mask:null};
    geo.refresh=mask=>{
      if(geo.mask===mask)return;
      const batch=mask?foldWindow(fold,span,mask):null;
      gl.bindVertexArray(vao);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,batch?.indices??0,gl.DYNAMIC_DRAW);
      checkUpload();
      geo.mask=mask;
      geo.parts=batch?.parts??[];
      geo.bytes=bytes+(batch?.indices.byteLength??0);
    };
    return geo;
  }catch(e){dispose();throw e;}
}

export function horizonCache(gl,meta,notify,fail){
  let loadPromise,reg,bands,closed=false,current=null,queue=[];
  let transferred=0,staticBytes=0,requests=0;
  const owned=new Map(),running=new Set();
  let borrowed=[];
  async function loadIndex(){
    const response=await fetch(root+"lab-horizon-v4.json",{cache:"no-store"});
    check(response.ok,"Generate the local V4 comparison first");
    const bytes=await response.arrayBuffer();
    await matching(bytes,horizonV4Digest,"horizon-cache");
    check(!closed,"Horizon cache disposed");
    const data=JSON.parse(new TextDecoder().decode(bytes));
    reg=registerHorizonV4(meta,data);
    reg.slots=data.slots;
    bands=cachePlan(reg);
    const spans=new Set(bands.flatMap(t=>[...t.values()]));
    staticBytes=bytes.byteLength+spans.size*32;
    transferred+=bytes.byteLength;
    return 0;
  }
  function load(){
    loadPromise??=loadIndex().catch(e=>{loadPromise=null;throw e;});
    return loadPromise;
  }
  function pump(){
    while(!closed&&queue.length&&running.size<3){
      const id=queue.shift();
      if(!current?.need.has(id)||running.has(id)||owned.has(id))continue;
      running.add(id);requests++;
      const row=reg.rows[id];
      packet(row.source).then(raw=>{
        transferred+=row.source.bytes;
        const span=current?.need.get(id);
        if(!closed&&span){
          const geo=upload(gl,foldHorizon(raw,row,span),span);
          owned.set(id,geo);
          geo.refresh(current.masks.get(id)??null);
        }
      }).catch(e=>{if(!closed){dispose();fail(e);}}).finally(()=>{
        running.delete(id);
        if(!closed){pump();notify();}
      });
    }
  }
  function release(){
    for(const geo of owned.values())geo.dispose();
    owned.clear();current=null;queue=[];borrowed=[];
  }
  function update(origin,guide,near,view){
    if(closed)return;
    if(!origin||!reg){release();return;}
    const state=cacheWindow(reg,bands,origin,guide,!!near);
    current=state;
    const shared=new Set(state.shared);
    borrowed=shared.size?near.filter(t=>shared.has(t.record.id)).map(t=>t.geo):[];
    for(const [id,geo] of owned){
      const span=state.need.get(id);
      if(span?geo.span!==span:state.key<geo.span.first||state.key>geo.span.last){
        geo.dispose();owned.delete(id);
      }else geo.refresh(state.masks.get(id)??null);
    }
    const now=[],hidden=[],next=[];
    for(const id of state.need.keys()){
      if(owned.has(id)||running.has(id))continue;
      if(!state.masks.has(id))next.push(id);
      else if(!view||visible(reg.rows[id].extent,view.clip))now.push(id);
      else hidden.push(id);
    }
    queue=now.concat(hidden,next);
    pump();
  }
  function missing(all){
    let n=0;
    if(current)for(const id of (all?current.need:current.masks).keys())if(!owned.has(id))n++;
    return n;
  }
  function draw(view,report,bindSlot){
    if(!current)return;
    let slot;
    const paint=(geo,type,stride)=>{
      let bound=false;
      for(const part of geo.parts){
        if(!reg.slots.includes(part.slot)||!visible(part.box,view.clip))continue;
        if(!bound){gl.bindVertexArray(geo.vao);bound=true;}
        if(slot!==part.slot){slot=part.slot;bindSlot(slot);}
        gl.drawElements(gl.TRIANGLES,part.count,type,part.first*stride);
        report.triangles+=part.count/3;report.calls++;
        report.horizonTriangles=(report.horizonTriangles||0)+part.count/3;
      }
    };
    let visiblePending=0;
    for(const geo of borrowed)paint(geo,gl.UNSIGNED_INT,4);
    for(const id of current.draw){
      const geo=owned.get(id);
      if(geo)paint(geo,gl.UNSIGNED_SHORT,2);
      else if(visible(reg.rows[id].extent,view.clip))visiblePending++;
    }
    gl.bindVertexArray(null);
    report.horizonVisiblePending=visiblePending;
    report.horizonDeferred=0;
    report.horizonCacheRequests=requests;
    report.horizonCachePrefetch=missing(true)-missing(false);
    report.horizonCacheHeld=owned.size;
  }
  function dispose(){closed=true;release();staticBytes=0;}
  return {load,update,draw,dispose,
    get pending(){return missing(true);},get blocked(){return missing(false)!==0;},
    get transferred(){return transferred;},get requests(){return requests;},
    get resident(){
      let total=staticBytes;
      for(const geo of owned.values())total+=geo.bytes;
      return total;
    }};
}
