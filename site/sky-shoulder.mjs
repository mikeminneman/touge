// Optional V9 material overlay, registered in local ENU metres. Use packet()
// for SHA verification. CRCs here check decompression, row order and replay.
import {check} from "./growth-model.mjs";

const parent="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03";
const held=new Set(["-1_-10","0_-10","25_-66"]);
const table=Uint32Array.from({length:256},(_,i)=>{
  for(let k=0;k<8;k++)i=(i>>>1)^((i&1)?0xedb88320:0);
  return i;
});
function crc(bytes){
  let v=0xffffffff;
  for(let i=0;i<bytes.length;i++)v=(v>>>8)^table[(v^bytes[i])&255];
  return (v^0xffffffff)>>>0;
}
function range(record){
  let start=-1,length=0,total=0;
  for(const [slot,n] of record.parts){
    check(Number.isInteger(n)&&n>0,"Invalid terrain layout");
    if(slot===12){
      check(start===-1,"Duplicate shoulder slot");
      start=total;length=n*28;
    }
    total+=n*28;
  }
  return {start,length,total};
}
// Keep all three float32 bit patterns. Index collisions probe adjacent slots,
// never another point in a rounded world-space cell.
function lookup(buffer,n){
  const points=new DataView(buffer.slice(0));
  let size=1;
  while(size<n*2)size*=2;
  const mask=size-1,rows=new Int32Array(size);
  function find(view,j,add){
    const x=view.getUint32(j,true),y=view.getUint32(j+4,true),z=view.getUint32(j+8,true);
    let h=(Math.imul(x,73856093)^Math.imul(y,19349663)^Math.imul(z,83492791))>>>0;
    h=(h^(h>>>16))&mask;
    while(rows[h]){
      const k=rows[h]-1;
      if(points.getUint32(k,true)===x&&points.getUint32(k+4,true)===y&&points.getUint32(k+8,true)===z){
        check(!add,"Repeated shoulder vertex");
        return points.getUint32(k+12,true);
      }
      h=(h+1)&mask;
    }
    if(add)rows[h]=j+1;
    return 0;
  }
  for(let j=0;j<buffer.byteLength;j+=16){
    check([0,4,8].every(k=>Number.isFinite(points.getFloat32(j+k,true)))&&
      points.getUint8(j+14)>=5,"Invalid shoulder row");
    find(points,j,true);
  }
  const get=(view,j)=>find(view,j,false);
  get.bytes=points.byteLength+rows.byteLength;
  return get;
}

export function shoulderMap(index,buffer,control){
  const doc=index;
  check(doc?.version===1&&doc.parent===parent&&doc.control==="bceeb93f22d4a11d"&&
    doc.control===control.id&&doc.mesh===control.mesh&&doc.frame===control.frame&&
    doc.cell===128&&control.cell===128&&doc.vertexStride===28&&control.vertices===28&&
    doc.slot===12&&doc.stride===16&&doc.origin.length===3&&
    doc.origin.every((x,i)=>Number.isFinite(x)&&x===control.origin[i]),"Wrong shoulder control");
  check(Number.isInteger(doc.count)&&doc.count>0&&doc.count<=150718&&
    doc.packet.compressed===true&&doc.packet.size===doc.count*16&&
    buffer instanceof ArrayBuffer&&buffer.byteLength===doc.packet.size&&
    crc(new Uint8Array(buffer))===doc.crc32,"Invalid shoulder packet");
  const find=lookup(buffer,doc.count),cells=new Map();
  const source=new Map(control.terrain.map(r=>[r.id,r]));
  let sum=0;
  for(const {id,source:file,count,original,updated} of doc.cells){
    const record=source.get(id);
    check(record&&record.file===file&&!cells.has(id)&&!held.has(id)&&/^-?\d+_-?\d+$/.test(id),
      "Invalid shoulder cell");
    const layout=range(record);
    check(Number.isInteger(count)&&count>0&&count*28<=layout.length&&
      original===(original>>>0)&&updated===(updated>>>0)&&original!==updated,"Invalid shoulder receipt");
    cells.set(id,{...layout,file,count,original,updated});
    sum+=count;
  }
  check(sum===doc.rows&&sum>=doc.count&&sum<=182758,"Missing shoulder cells");
  function patch(vertices,record,copy,partOnly=false){
    const row=cells.get(record.id);
    if(!row||row.file!==record.file)return copy?null:0;
    const {start,length,total}=range(record);
    check(start===row.start&&length===row.length&&total===row.total&&
      vertices instanceof Uint8Array&&vertices.byteLength===(partOnly?length:total),"Shoulder offset changed");
    const part=partOnly?vertices:vertices.subarray(start,start+length);
    check(crc(part)===row.original,"Wrong shoulder input");
    const next=new Uint8Array(part),view=new DataView(next.buffer);
    let count=0;
    for(let j=0;j<length;j+=28){
      check(next[j+15]===12&&view.getUint32(j+24,true)===0,"Shoulder material changed");
      const shares=find(view,j);
      if(shares){view.setUint32(j+24,shares,true);count++;}
    }
    check(count===row.count&&crc(next)===row.updated,"Shoulder replay mismatch");
    // No writes until the complete slot has passed.
    if(partOnly){
      const out=new Uint8Array((start+length)/7);
      for(let j=0;j<length;j+=28)out.set(next.subarray(j+24,j+28),(start+j)/7);
      return out;
    }
    const out=copy?new Uint8Array(vertices):vertices;
    out.set(next,start);
    return copy?out:count;
  }
  const apply=(privateVertices,record)=>patch(privateVertices,record,false);
  apply.ids=new Set(cells.keys());
  apply.bytes=find.bytes;
  apply.slot=(part,record)=>patch(part,record,true,true);
  apply.copy=(vertices,record)=>patch(vertices,record,true);
  return apply;
}

// A cell retains only its unmodified slot 12 for late toggles. The replacement
// VBO is four bytes per vertex through that slot. Its leading padding lets the
// original, cell-relative triangle indices address the new colours directly.
export function shoulderOverlay(gl,meta,fetchStudy){
  let apply,pending,bytes=0;
  const attached=new WeakMap();
  async function load(){
    if(apply)return 0;
    if(!pending)pending=fetchStudy().then(({index,body})=>{
      apply=shoulderMap(index,body,meta);
      bytes=apply.bytes;
      return index.packet.bytes;
    }).catch(err=>{pending=null;throw err;});
    return pending;
  }
  function begin(geo){
    if(!apply||!geo.shoulder||!apply.ids.has(geo.record.id))return false;
    let buffer=attached.get(geo);
    if(!buffer){
      const changes=apply.slot(geo.shoulder,geo.record);
      if(!changes)return false;
      buffer=gl.createBuffer();
      check(buffer,"Cannot allocate shoulder material");
      gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
      gl.bufferData(gl.ARRAY_BUFFER,changes,gl.STATIC_DRAW);
      attached.set(geo,buffer);
      const size=changes.byteLength,dispose=geo.dispose;
      bytes+=size;
      geo.dispose=()=>{
        if(attached.delete(geo)){gl.deleteBuffer(buffer);bytes-=size;}
        dispose();
      };
    }
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.vertexAttribPointer(3,4,gl.UNSIGNED_BYTE,true,4,0);
    return true;
  }
  function end(geo){
    gl.bindBuffer(gl.ARRAY_BUFFER,geo.vertexBuffer);
    gl.vertexAttribPointer(3,4,gl.UNSIGNED_BYTE,true,28,24);
  }
  return {load,begin,end,get resident(){return bytes;}};
}
