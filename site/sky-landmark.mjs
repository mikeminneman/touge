// The original Detailed building packet references an atlas shared by three
// facades. Keep V9's old tiles as the exact left-side and offline fallback.
import {matching} from "./art-stream.mjs";
import {check,root,packet} from "./growth-model.mjs";
import {textures} from "./growth-assets.mjs";

const registration="efb994a55fd7d3b33806246d489274b72384863ec208d670f5b1c482d3a6b223";
const file="2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7.dds";
export function checkLandmark(meta,doc){
  check(meta?.id==="bceeb93f22d4a11d"&&doc?.version===1&&doc.id===meta.id&&
    doc.frame===meta.frame&&doc.mesh===meta.mesh&&
    doc.control==="fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"&&
    doc.slots?.length===3&&doc.original?.length===3&&[22,23,24].every((s,i)=>
      doc.slots[i]===s&&typeof doc.original[i]==="string"&&doc.original[i]===meta.textures?.[s]?.file)&&
    doc.packet?.file===file&&doc.packet.bytes===699192&&doc.packet.size===699192&&doc.packet.compressed===false,
    "Wrong landmark registration");
}
export function landmarkMap(meta,gl){
  let texture=null,resident=0,pending=null;
  async function read(){
    const r=await fetch(root+"lab-landmark.json",{cache:"no-store"});
    check(r.ok,"Missing local buildings study");
    const bytes=await r.arrayBuffer();
    await matching(bytes,registration,"local buildings");
    const doc=JSON.parse(new TextDecoder().decode(bytes));
    checkLandmark(meta,doc);
    const data=await packet(doc.packet);
    const active=gl.getParameter(gl.ACTIVE_TEXTURE);
    gl.activeTexture(gl.TEXTURE0);
    const prior=gl.getParameter(gl.TEXTURE_BINDING_2D);
    try{
      const atlas=await textures(gl,{facade:doc.packet},async()=>data);
      resident=gl.getExtension("WEBGL_compressed_texture_s3tc")?data.byteLength-128:5592404;
      texture=atlas.facade;
    }finally{
      gl.bindTexture(gl.TEXTURE_2D,prior);
      gl.activeTexture(active);
    }
    return bytes.byteLength+data.byteLength;
  }
  return {
    get texture(){return texture;},
    get resident(){return resident;},
    async load(){
      if(texture)return 0;
      if(pending){await pending;return 0;}
      pending=read();
      try{return await pending;}finally{pending=null;}
    }
  };
}
