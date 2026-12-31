// Minimal compressed-texture loader for Touge's own authored DDS payloads.
// A CPU fallback supports devices without the S3TC extension.
import {packet,check,packInfo,sideDistance,roots,rootBounds} from "./growth-model.mjs";
import {uploadPoints} from "./growth-decisions.mjs";

export function decodeBlock(data,width,masked){
  const pixels=new Uint8Array(width*width*4);
  const p=new Uint32Array(pixels.buffer);
  const raw=new DataView(data.buffer,data.byteOffset,data.byteLength);
  const palette=new Uint32Array(4),alphas=new Uint8Array(8);
  const channel=(n,max)=>Math.round(n*255/max);
  let at=0;
  for(let y=0;y<width;y+=4)for(let x=0;x<width;x+=4){
    let alpha0,alpha1;
    if(masked){
      alphas[0]=data[at];alphas[1]=data[at+1];
      const n=alphas[0]>alphas[1]?7:5;
      for(let j=1;j<n;j++)alphas[j+1]=Math.round((alphas[0]*(n-j)+alphas[1]*j)/n);
      if(n===5){alphas[6]=0;alphas[7]=255;}
      alpha0=raw.getUint32(at+2,true)&0xffffff;alpha1=raw.getUint32(at+5,true)&0xffffff;
      at+=8;
    }
    const a=raw.getUint16(at,true),b=raw.getUint16(at+2,true);
    const colours=raw.getUint32(at+4,true);
    const intervals=masked||a>b?3:2;
    for(let j=0;j<4;j++){
      const k=[0,intervals,1,2][j];
      const mix=(u,v)=>Math.round((u*(intervals-k)+v*k)/intervals);
      const r=mix(channel(a>>11,31),channel(b>>11,31));
      const g=mix(channel((a>>5)&63,63),channel((b>>5)&63,63));
      const z=mix(channel(a&31,31),channel(b&31,31));
      palette[j]=r|(g<<8)|(z<<16);
    }
    for(let j=0;j<16;j++){
      const px=x+j%4,py=y+(j>>2);
      if(px>=width||py>=width)continue;
      const alpha=masked?alphas[((j<8?alpha0:alpha1) >>> (3*(j%8)))&7]:255;
      p[py*width+px]=palette[(colours>>>(2*j))&3]|(alpha<<24);
    }
    at+=8;
  }
  check(at===data.byteLength,"Unexpected texture payload");
  return pixels;
}

export function parseDDS(bytes){
  check(bytes.byteLength>128,"Truncated local DDS");
  const dv=new DataView(bytes);
  const u=k=>dv.getUint32(k,true);
  const dx10=u(84)===0x30315844;
  const kind=dx10?u(128):u(84)===0x31545844?71:u(84)===0x35545844?77:0;
  const width=u(12);
  check(u(0)===0x20534444&&[71,77].includes(kind)&&width===u(16)&&width>=4&&width<=4096&&
       u(28)===Math.log2(width)+1,"Unknown texture format");
  let offset=dx10?148:128;
  const masked=kind===77;
  const levels=[];
  for(let n=width;n;n>>=1){
    const size=Math.max(1,n>>2)**2*(masked?16:8);
    check(offset+size<=bytes.byteLength,"Missing texture mip");
    levels.push({n,bytes:new Uint8Array(bytes,offset,size)});
    offset+=size;
  }
  check(offset===bytes.byteLength,"Trailing texture data");
  return {masked,levels};
}

export async function textures(gl,manifest,load){
  const s3tc=gl.getExtension("WEBGL_compressed_texture_s3tc");
  const aniso=gl.getExtension("EXT_texture_filter_anisotropic");
  const result={},cache=new Map();
  const target=gl.TEXTURE_2D;
  for(const [id,info] of Object.entries(manifest)){
    if(!cache.has(info.file)){
      const dds=parseDDS(await load(info));
      gl.activeTexture(gl.TEXTURE0);
      const texture=gl.createTexture();
      gl.bindTexture(target,texture);
      dds.levels.forEach(({n,bytes},level)=>{
        if(s3tc)gl.compressedTexImage2D(target,level,dds.masked?s3tc.COMPRESSED_RGBA_S3TC_DXT5_EXT:
          s3tc.COMPRESSED_RGB_S3TC_DXT1_EXT,n,n,0,bytes);
        else gl.texImage2D(target,level,gl.RGBA8,n,n,0,gl.RGBA,gl.UNSIGNED_BYTE,decodeBlock(bytes,n,dds.masked));
      });
      if(aniso)gl.texParameterf(target,aniso.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(4,gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
      gl.texParameteri(target,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(target,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      cache.set(info.file,texture);
    }
    result[id]=cache.get(info.file);
  }
  check(gl.getError()===gl.NO_ERROR,"Texture upload failed");
  return result;
}

export function unpack(buffer,record){
  const nv=record.parts.reduce((a,t)=>a+t[1],0),ni=record.parts.reduce((a,t)=>a+t[2],0);
  check(nv*28+ni*4===buffer.byteLength,"Changed terrain length");
  const vertices=new Uint8Array(nv*28),indices=new Uint32Array(ni),parts=[];
  let off=0,v=0,t=0;
  for(const [slot,n,count,...box] of record.parts){
    const rows=new Uint8Array(buffer,off,n*28);
    for(let i=15;i<rows.length;i+=28)if(rows[i]!==slot)throw Error("Changed material index");
    vertices.set(rows,v*28);off+=n*28;
    const ids=new Uint32Array(buffer,off,count);
    for(let i=0;i<count;i++){
      if(ids[i]>=n)throw Error("Bad terrain corner");
      indices[t+i]=ids[i]+v;
    }
    parts.push({slot,box:[t,count,...box],first:t,count});
    off+=count*4;t+=count;v+=n;
  }
  return {vertices,indices,parts};
}

export function geometry(gl,raw,record,cacheShoulder=false){
  const {vertices,indices,parts}=unpack(raw,record);
  const vao=gl.createVertexArray(),vbo=gl.createBuffer(),ibo=gl.createBuffer();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,vbo);
  gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
  for(const [i,k,type,norm,at] of [[0,3,gl.FLOAT,false,0],[1,3,gl.BYTE,true,12],
    [4,1,gl.UNSIGNED_BYTE,false,15],[2,2,gl.FLOAT,false,16],[3,4,gl.UNSIGNED_BYTE,true,24]]){
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,k,type,norm,28,at);
  }
  gl.bindVertexArray(null);
  let shoulder=null;
  if(cacheShoulder){
    let offset=0;
    for(const [slot,count] of record.parts){
      if(slot===12){shoulder=vertices.slice(offset,offset+count*28);break;}
      offset+=count*28;
    }
  }
  return {vao,record,parts,vertexBuffer:vbo,shoulder,dispose(){gl.deleteVertexArray(vao);gl.deleteBuffer(vbo);gl.deleteBuffer(ibo);}};
}

// The page never waits for all 13.6 km. Read a ring ahead, retain a wider
// ring behind. Discard obsolete pending work after a jump in station.
export function streaming(gl,meta,notify,fail){
  const rows=[],stats={transferred:0,resident:0,requests:0,version:0};
  for(const [layer,group] of [[0,meta.terrain],[1,meta.parent.cells],[2,meta.proposal?.cells||[]],[4,meta.habitat?.cells||[]]]){
    for(const record of group){
      const sky=record.id==="sky";
      const range=sky?Infinity:layer===0?1260:record.reach?record.reach+50:record.trees?750:285;
      rows.push({layer,record,box:packInfo(record),range,sky,dist:Infinity,ready:false});
    }
  }
  let waiting=[],running=0,last=[],dead=false;
  const active=[[],[],[],[],[]];
  let diagnostics=null,filtered=false,habitat=false;
  function attach(doc){
    if(diagnostics)return;
    diagnostics=doc;
    for(const record of doc.cells)
      rows.push({layer:3,record,box:packInfo(record),range:118,dist:Infinity,ready:false});
    last=[];notify();
  }
  function publish(){
    active.forEach(a=>a.length=0);
    for(const row of rows)if(row.ready&&row.dist<=row.range)active[row.layer].push(row);
  }
  function run(){
    while(!dead&&waiting.length&&running<5){
      const row=waiting.shift();
      if(row.ready||row.busy||row.dist>row.range)continue;
      running++;row.busy=true;
      packet(row.record).then(raw=>{
        stats.transferred+=row.record.bytes;stats.requests++;
        if(row.dist>row.range+70||dead)return;
        if(row.layer===0)row.geo=geometry(gl,raw,row.record,!!meta.ticket);
        else if(row.layer===3)row.geo=uploadPoints(gl,raw,row.record,diagnostics);
        else{
          const ranges=row.layer===4?meta.habitat.ranges:row.layer===2?meta.proposal.ranges:[];
          const offset=row.layer===4?meta.proposal.ranges?.length||0:0;
          row.data=roots(raw,row.record,row.layer===1?0:1,!!meta.hedges,ranges,!!meta.mats,offset);
          row.bounds=rootBounds(row.data);
        }
        row.ready=true;
        row.bytes=row.data?row.data.byteLength+row.bounds.radii.byteLength:raw.byteLength+(row.geo?.shoulder?.byteLength||0);
        stats.resident+=row.bytes;
        stats.version++;
      }).catch(err=>{dead=true;fail(err);}).finally(()=>{
        running--;row.busy=false;
        publish();notify();run();
      });
    }
  }
  function update(eye,evidence=false,study=false){
    if(habitat===study&&filtered===evidence&&last.length&&Math.hypot(last[0]-eye[0],last[1]-eye[1])<12)return;
    filtered=evidence;habitat=study;
    last=eye.slice();
    waiting=[];
    for(const row of rows){
      const skip=row.layer===3&&!filtered||row.layer===4&&!habitat;
      row.dist=row.sky?0:skip?Infinity:sideDistance(eye[0],eye[1],row.box);
      if(row.ready&&row.dist>row.range+85){
        row.geo?.dispose();row.geo=undefined;row.data=undefined;row.bounds=undefined;row.ready=false;
        stats.resident-=row.bytes;stats.version++;
      }
      if(row.dist<=row.range&&!row.ready&&!row.busy)waiting.push(row);
    }
    waiting.sort((a,b)=>a.dist-b.dist||a.layer-b.layer);
    publish();run();
  }
  return {update,attach,active,stats,
    // Keep near and far ownership on the same 12 m refresh cadence.
    get origin(){return last;},
    get pending(){return running+waiting.length;},
    get blocked(){
      return !!(running+waiting.length)&&rows.some(r=>!r.ready&&r.dist<=Math.min(r.range,r.layer===0?205:98));
    }};
}
