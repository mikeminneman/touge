// Decode the optional local transport. The original SHA-256 of the bytes
// passed to the vertex reader remains authoritative in both modes.
export async function matching(buffer,digest,where){
  if(!/^[0-9a-f]{64}$/.test(digest))throw Error("Missing local file signature");
  const d=new Uint8Array(await crypto.subtle.digest("SHA-256",buffer));
  if(Array.from(d,i=>i.toString(16).padStart(2,"0")).join("")!==digest)
    throw Error("Changed local data · "+where);
  return buffer;
}

export function unroll(raw,meta){
  const {layout,method}=meta;
  if(raw.byteLength!==meta.raw||raw.byteLength>128*1024*1024||
     !["plain","delta"].includes(method)||!Array.isArray(layout)||!layout.length||layout.length>8)
    throw Error("Invalid stream register");
  const data=new Uint8Array(raw);
  const result=method==="plain"?data:new Uint8Array(data.length);
  let offset=0;
  for(const [count,stride] of layout){
    if(!Number.isSafeInteger(count)||!Number.isSafeInteger(stride)||count<1||
       stride<1||stride>64||offset+count*stride>data.length)
      throw Error("Invalid stream block");
    if(method==="delta"){
      for(let column=0;column<stride;column++){
        let v=0,pos=offset+column;
        const start=offset+column*count,last=start+count;
        for(let j=start;j<last;j++,pos+=stride){
          v=(v+data[j])&255;
          result[pos]=v;
        }
      }
    }
    offset+=count*stride;
  }
  if(offset!==data.length)throw Error("Truncated stream layout");
  return result.buffer;
}

export async function inflate(packet,entry,expected,name){
  if(entry?.source!==expected||entry.bytes!==packet.byteLength||
     !Number.isSafeInteger(entry.raw)||entry.raw<=0||entry.raw>128*1024*1024)
    throw Error("Changed stream registration");
  const flow=new Blob([packet]).stream().pipeThrough(new DecompressionStream("deflate"));
  const bytes=new Uint8Array(entry.raw);
  let at=0;
  for await(const part of flow){
    bytes.set(part,at);at+=part.length;
  }
  if(at!==entry.raw)throw Error("Wrong stream size");
  return matching(unroll(bytes.buffer,entry),expected,name);
}
