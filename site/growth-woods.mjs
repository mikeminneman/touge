// Optional local look study. Mask support is the original 2023 Sentinel-2
// pass over the east shore. The procedural crowns are visual detail only.
import {packet,check,root} from "./growth-model.mjs";

const side=384;
export function checkWoods(record,meta){
  check(record.mesh===meta.mesh&&record.frame===meta.frame&&record.cell===10&&
    record.origin.join("/")==="1600/-8000"&&record.size.join("/")==="672/608"&&
    record.sentinel==="865ae72e63acf2cf539f81a348d9d606913bd073b9a48fa7b72f752c6b8bf0c7"&&
    record.shore==="af3ea2108e20c2f9d69efc380c85c2b8d31ec39ac32af68ed2849e4a1ed8fe1d"&&
    record.packet?.size===672*608*2&&
    record.packet.file==="f862cb1f976656ffd08c15b21c00328dc3bf52c995a6b4c7d1236e0338b548ed.bin",
    "Changed east-bank support map");
}
export function checkRidge(record,meta){
  check(record.frame===meta.frame&&record.mesh===meta.mesh&&record.cell===3&&
    record.origin.join("/")==="2144/-8664"&&record.size.join("/")==="672/608"&&
    record.packet?.size===672*608*2&&record.packet.compressed===true&&
    record.packet.file==="bff426f234c8fa1030b024b6c6bc38bcfa97ee4b6e2c5430b58eb623a5286304.bin",
    "Changed ridge support map");
}
// RG keeps the 10 m east shore. BA addresses an independent 3 m near
// ridge. Both grids have the same dimensions and different world origins.
export function forestAtlas(shore,ridge,width=672,height=608){
  const count=width*height;
  check(shore.length===2*count&&(!ridge||ridge.length===shore.length),"Misaligned woodland maps");
  const data=new Uint8Array(4*count);
  for(let i=0;i<count;i++){
    data[4*i]=shore[2*i];data[4*i+1]=shore[2*i+1];
    if(ridge){
      if(i<width||i>=count-width||i%width===0||i%width===width-1)
        check(!ridge[2*i],"Ridge cannot extend past its border");
      data[4*i+2]=ridge[2*i];data[4*i+3]=ridge[2*i+1];
    }
  }
  return data;
}
function texture(gl,unit,w,h,channels,data){
  const t=gl.TEXTURE_2D;
  gl.activeTexture(gl.TEXTURE0+unit);
  const tex=gl.createTexture();
  gl.bindTexture(t,tex);
  gl.texImage2D(t,0,channels===1?gl.R8:gl.RGBA8,w,h,0,
    channels===1?gl.RED:gl.RGBA,gl.UNSIGNED_BYTE,data);
  gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
  gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
  gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  return tex;
}

// A short-range, world-aligned contact field on the actual terrain. The
// camera moves in six-metre steps, exactly 16 texels. Use maxima so dense
// overlaps cannot turn into black patches. Only woody roots contribute.
export function footprint(pixels,layer,x,y){
  for(const tile of layer){
    if(tile.dist>138)continue;
    const row=tile.data;
    for(let i=0;i<row.length;i+=16){
      const kind=row[i+14];
      if(kind===0)continue;
      const tree=kind===2;
      const rad=(tree?.86:1.07)*row[i+11]+.18;
      const dx=row[i]-x,dy=row[i+1]-y;
      if(Math.max(Math.abs(dx),Math.abs(dy))>72+rad)continue;
      const a=side*(.5+dx/144)-.5,b=side*(.5+dy/144)-.5,r=side*rad/144;
      const strength=tree?.19:.29;
      const first=Math.max(0,Math.ceil(a-r)),last=Math.min(side-1,a+r);
      for(let yy=Math.max(0,Math.ceil(b-r));yy<=Math.min(side-1,b+r);yy++){
        for(let xx=first;xx<=last;xx++){
          const d=((xx-a)**2+(yy-b)**2)/(r*r);
          if(d>1)continue;
          const shade=255*strength*(1-d)**2;
          pixels[yy*side+xx]=Math.max(pixels[yy*side+xx],shade);
        }
      }
    }
  }
}

export function study(gl,meta){
  // Complete sampler bindings even with the optional study switched off.
  let ashi=texture(gl,11,1,1,4,new Uint8Array([0,128,0,0]));
  for(const unit of [12,13])texture(gl,unit,side,side,1,null);
  let buffer,key,ridgeState="off";
  const load=async(includeRidge)=>{
    if(buffer)return 0;
    const response=await fetch(root+"woods.json",{cache:"no-store"});
    check(response.ok,"Create the optional woodland mask with --woods.");
    const record=await response.json();
    checkWoods(record,meta);
    const shore=new Uint8Array(await packet(record.packet));
    let bytes=record.packet.bytes,atlas;
    if(includeRidge){
      try{
        const data=await fetch(root+"ridge.json",{cache:"no-store"});
        if(data.status===404)ridgeState="unavailable";
        else{
          check(data.ok,"Cannot load ridge mask");
          const ridge=await data.json();
          checkRidge(ridge,meta);
          atlas=forestAtlas(shore,new Uint8Array(await packet(ridge.packet)));
          bytes+=ridge.packet.bytes;
          ridgeState="on";
        }
      }catch(err){
        console.warn("Using the original woodland layer.",err);
        ridgeState="invalid";
      }
    }
    const previous=ashi;
    ashi=texture(gl,11,...record.size,4,atlas??forestAtlas(shore));
    gl.deleteTexture(previous);
    buffer=new Uint8Array(side*side);
    return bytes;
  };
  function send(unit){
    gl.activeTexture(gl.TEXTURE0+unit);
    gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,side,side,gl.RED,gl.UNSIGNED_BYTE,buffer);
  }
  function project(light,stream,mode){
    const [x,y]=light.center;
    const id=[x,y,stream.stats.version,light.habitat,mode==="bare",!!light.sections].join("/");
    if(!buffer||key===id)return;
    key=id;
    buffer.fill(0);
    if(mode!=="bare")footprint(buffer,stream.active[1],x,y);
    send(12);
    if(mode!=="bare"){
      footprint(buffer,stream.active[2],x,y);
      if(light.habitat)footprint(buffer,stream.active[4],x,y);
      if(light.sections)footprint(buffer,light.sections,x,y);
    }
    send(13);
  }
  return {load,project,get ashi(){return ashi;},get ridge(){return ridgeState;}};
}
