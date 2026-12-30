import {matching,inflate} from "./art-stream.mjs";
import {forest,lightParameters} from "./art-pass-canopy.mjs";
import {compileScene} from "./stage-render.js";
import {unpack} from "./stage-model.mjs";
import {brushArt} from "./brush-art.mjs";
import {bc1levels,verifyHills,hillsId,partition,toeData,readTags,attachTags,bounds,driveRows,modes,planes,poseAt,terrainData,visible} from "./art-pass-model.mjs";
import {fragment,skyFragment,skyVertex,vertex} from "./art-pass-shaders.mjs";

const root="generated/projects/skyline/";
const archive=root+"history/b43/";
const kinds={mixed:1,rock:2,road:3,edge:3,paint:4,grass:5,dirt:6,red:7,apron:3,gutter:11,flank:4,rock_verge:13,
  vista:8,touge_grove:15,inset:16,canopy:9,trunks:10,lining:11,water:14};
const vec=(s="#928d83")=>[1,3,5].map(i=>Number.parseInt(s.slice(i,i+2),16)/255);

export async function checked(file,sha,fetcher=fetch){
  if(!/^[0-9a-f]{64}$/.test(sha))throw Error("Missing local file signature");
  const r=await fetcher(file);
  if(!r.ok)throw Error("Missing local data · "+file.split("/").at(-1));
  return matching(await r.arrayBuffer(),sha,file.split("/").at(-1));
}

function shade(gl,rows){
  // Cloud shadows are common to both controls. Fixed, map-space and metre-scaled.
  const width=1536,height=3072,data=new Uint8Array(width*height);
  const xs=rows.map(a=>a[0]),ys=rows.map(a=>a[1]);
  const x0=Math.min(...xs)-30,y0=Math.min(...ys)-30;
  const wx=Math.max(...xs)+30-x0,wy=Math.max(...ys)+30-y0;
  const sx=width/wx,sy=height/wy;
  for(const [x,y,,h,rad] of rows){
    const cx=(x-x0+.145*h)*sx,cy=(y-y0+.2*h)*sy;
    const rx=rad*1.6*sx,ry=rad*1.6*sy;
    for(let j=Math.max(0,Math.floor(cy-ry));j<Math.min(height,cy+ry+1);j++)
      for(let i=Math.max(0,Math.floor(cx-rx));i<Math.min(width,cx+rx+1);i++){
        const a=1-((i+.5-cx)/rx)**2-((j+.5-cy)/ry)**2;
        if(a>0)data[j*width+i]=Math.max(data[j*width+i],Math.round(a*255));
      }
  }
  const texture=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,width,height,0,gl.RED,gl.UNSIGNED_BYTE,data);
  gl.generateMipmap(gl.TEXTURE_2D);
  return {texture,extents:[x0,y0,wx,wy],bytes:Math.round(data.length*4/3)};
}

function brushRows(archive,buffer,n){
  if(buffer.byteLength!==n*20)throw Error("Wrong grass field length");
  const p=new Float32Array(buffer);
  const rows=archive.cover.map(a=>[...a,a[5]===1?"scrub":"grass"]);
  for(let i=0;i<n;i++){
    const [x,y,z,r,h]=p.subarray(5*i,5*i+5);
    rows.push([x,y,z,r,h,h<.55?0:2,Math.imul(i+312,2654435761)>>>0,"grass"]);
  }
  return rows;
}

function choose(gl,batch,p,multi){
  if(!batch.chunks){
    gl.drawElements(gl.TRIANGLES,batch.count,gl.UNSIGNED_INT,0);
    return [batch.count,1,1];
  }
  let n=0,total=0;
  const {sizes,offsets}=batch;
  for(const a of batch.chunks){
    if(!visible(a,p))continue;
    if(n>0&&a[0]*4===offsets[n-1]+sizes[n-1]*4)sizes[n-1]+=a[1];
    else{offsets[n]=a[0]*4;sizes[n]=a[1];n++;}
    total+=a[1];
  }
  if(!n)return [0,0,0];
  if(multi) multi.multiDrawElementsWEBGL(gl.TRIANGLES,sizes,0,gl.UNSIGNED_INT,offsets,0,n);
  else for(let j=0;j<n;j++)gl.drawElements(gl.TRIANGLES,sizes[j],gl.UNSIGNED_INT,offsets[j]);
  return [total,multi?1:n,n];
}

export async function renderer(canvas,index,status){
  const gl=canvas.getContext("webgl2",{antialias:true,alpha:false,preserveDrawingBuffer:false});
  if(!gl)throw Error("WebGL 2 is unavailable. Enable hardware acceleration to see the route.");
  const multi=gl.getExtension("WEBGL_multi_draw");
  const aniso=gl.getExtension("EXT_texture_filter_anisotropic");
  const folder=root+"art-pass/"+index.id+"/";
  const sky=compileScene(gl,skyVertex,skyFragment);
  const map=compileScene(gl,vertex,fragment);
  const light=lightParameters(gl,map);
  const loc=(prog,names)=>Object.fromEntries(names.split(" ").map(k=>[k,gl.getUniformLocation(prog,k)]));
  const u=loc(map,"eye forward right up focal kind tint colour mapped floorMap reed stone shadeMap wipe finish shadowBounds audit foothills patchMap region leaves cameraChart");
  const v=loc(sky,"forward right up focal");
  const batches=[],textures=new Map(),maps={};
  const cost={texture:0,geometry:0,instances:0,loaded:0,multi:!!multi,msaa:gl.getParameter(gl.SAMPLES)};
  const transfer=root+"art-stream/"+index.id+"/";
  const portable=typeof DecompressionStream!=="undefined"&&new URLSearchParams(location.search).get("transport")==="deflate";
  let compressedFiles;
  if(portable){
    const table=await checked(transfer+"index.json","22345a971eddbadbefd57ccb26af58bc89fad9f7843c6b35edd346193a718a13");
    const register=JSON.parse(new TextDecoder().decode(table));
    if(register.version!==1||register.id!==index.id||register.frame!==index.frame||
      register.source!=="73eaa5f72107af37b117eaa989319637ce53e2bc5e4587eebd45debd16406c6d")
      throw Error("Stream does not match this review");
    compressedFiles=register.files;
    cost.loaded+=table.byteLength;
  }
  cost.transport=portable?"deflate":"raw";
  const read=async(file,sha)=>{
    const key=file.startsWith(folder)?file.slice(folder.length):null;
    if(compressedFiles&&key&&key.endsWith(".bin")){
      const record=compressedFiles[key];
      if(!record||record.source!==sha)throw Error("Unregistered stream");
      const packet=await checked(transfer+key,record.sha256);
      cost.loaded+=packet.byteLength;
      return inflate(packet,record,sha,key);
    }
    const bytes=await checked(file,sha);
    cost.loaded+=bytes.byteLength;
    return bytes;
  };
  const scene=JSON.parse(new TextDecoder().decode(await read(archive+"index.json",index.archive)));
  if(index.frame!==scene.frame||scene.trees.length!==3433||scene.cover.length!==1417)throw Error("Preview registration failed");
  const path=driveRows(await read(folder+index.drive.file,index.drive.sha256),index);
  const grass=brushRows(scene,await read(folder+index.sward.file,index.sward.sha256),index.sward.count);
  function send(type,bytes){
    gl.bindBuffer(type,gl.createBuffer());
    gl.bufferData(type,bytes,gl.STATIC_DRAW);
    cost.geometry+=bytes.byteLength;
  }
  function add(spec,points,indices,chunks,packed,image){
    const vao=gl.createVertexArray();
    gl.bindVertexArray(vao);
    send(gl.ARRAY_BUFFER,points);
    send(gl.ELEMENT_ARRAY_BUFFER,indices);
    const inset=spec.kind==="inset",stride=packed?20:inset?40:32;
    gl.enableVertexAttribArray(0);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(0,3,gl.FLOAT,false,stride,0);
    gl.vertexAttribPointer(1,3,packed?gl.BYTE:gl.FLOAT,!!packed,stride,12);
    if(packed){
      gl.enableVertexAttribArray(3);
      gl.vertexAttribPointer(3,4,gl.UNSIGNED_BYTE,true,20,16);
      gl.enableVertexAttribArray(5);
      gl.vertexAttribPointer(5,1,gl.UNSIGNED_BYTE,false,20,15);
      if(toe[spec.key]){
        send(gl.ARRAY_BUFFER,toe[spec.key]);
        gl.enableVertexAttribArray(6);
        gl.vertexAttribPointer(6,4,gl.BYTE,true,4,0);
        // Pointers before the new binding still use the original vertex buffer.
      }

    }else{
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2,2,gl.FLOAT,false,stride,inset?32:24);
      if(inset){
        const area=new Uint8Array(points.length/10);
        let start=0;
        chart.areas.forEach((entry,i)=>{
          area.fill(entry.source_id??(i+1),start,start+entry.vertices);
          start+=entry.vertices;
        });
        if(start!==area.length)throw Error("Unregistered chart range");
        gl.enableVertexAttribArray(3);
        gl.vertexAttribPointer(3,2,gl.FLOAT,false,stride,24);
        send(gl.ARRAY_BUFFER,area);
        gl.enableVertexAttribArray(4);
        gl.vertexAttribPointer(4,1,gl.UNSIGNED_BYTE,false,0,0);
      }
    }
    const key=spec.key||spec.name, kind=kinds[key]??kinds[spec.kind]??12;
    if(!packed&&indices.length>1024)chunks=bounds(points,indices,stride/4,kind===8?288:112);
    batches.push({vao,key,kind,image,context:!packed,tint:vec(spec.color),count:indices.length,chunks,
      sizes:new Int32Array(chunks?.length||0),offsets:new Int32Array(chunks?.length||0)});
  }
  async function texture(file,sha){
    if(textures.has(file))return textures.get(file);
    const image=await createImageBitmap(new Blob([await read(file,sha)],{type:"image/png"}));
    const tex=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
    gl.generateMipmap(gl.TEXTURE_2D);
    if(aniso)gl.texParameterf(gl.TEXTURE_2D,aniso.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(4,gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    cost.texture+=Math.round(image.width*image.height*4*4/3);
    image.close();
    textures.set(file,tex);
    return tex;
  }
  const compression=gl.getExtension("WEBGL_compressed_texture_s3tc");
  async function compressed(file,sha,width=2048){
    const content=await read(file,sha);
    const tex=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,tex);
    for(const [i,{n,bytes}] of bc1levels(content,width).entries()){
      gl.compressedTexImage2D(gl.TEXTURE_2D,i,compression.COMPRESSED_RGB_S3TC_DXT1_EXT,n,n,0,bytes);
      cost.texture+=bytes.byteLength;
    }
    if(aniso)gl.texParameterf(gl.TEXTURE_2D,aniso.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(4,gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    return tex;
  }
  const slopes=root+"art-hills/"+hillsId+"/";
  const res=await fetch(slopes+"index.json");
  if(!res.ok) throw Error("Missing regional materials. Generate the local hill study.");
  const hills=verifyHills(await res.json(),index);
  cost.bc1=!!compression;
  status("Checking the hillside map","71 survey sheets");
  const replacement=compression ? await compressed(slopes+"foothills.dds",hills.texture)
    : await texture(slopes+"foothills.png",hills.display);
  const fixed=new URLSearchParams(location.search).get("layout")==="fixed";
  const chartId=fixed?"1684d1141d6bab44":"b4cc2acfe16a8f24";
  const high=root+"art-patches/"+chartId+"/";
  const chart=JSON.parse(new TextDecoder().decode(await read(high+"index.json",fixed?"82d40fe70cd14d42d65ae8d6331f54a0b2caae3fbca5a408626d1ec6b53f7189":"68e5075b7654af800f7c94f0e71e25114cb92198daaef97b0cc95196f507b731")));
  const peaks={};
  if(chart){
    if(chart.id!==chartId||chart.frame!==index.frame||chart.release!==index.release||
      chart.source!==hills.parent||chart.added_triangles!==0||
      chart.mesh!==index.context.find(m=>m.name==="touge_vista")?.sha256)
      throw Error("The replacement canopy is for a different landscape.");
    for(const n of [512,1024]){
      const path=high+"upland-"+n;
      const tile=chart.textures[n];
      peaks[n]=compression ? await compressed(path+".dds",tile.dds,n) : await texture(path+".png",tile.png);
    }
  }
  const bankRoot=root+"art-bank/a06222cc0e0cf12b/";
  const bank=JSON.parse(new TextDecoder().decode(await read(bankRoot+"index.json","484f2d4545a84684e97427b1607147a1f34b75a6bc6858360c86a58c8f6daf0d")));
  if(bank.ground!==index.id||bank.registration!==index.registration||bank.frame!==index.frame||
     bank.parent!==hills.parent||bank.border.matched!==7587||bank.border.interior_points!==242)
    throw Error("Stale regional boundary");
  const foot=root+"art-toe/98dddf837207f944/";
  const normals=JSON.parse(new TextDecoder().decode(await read(foot+"index.json","98dddf837207f9447c5195ac10f1adb9142deda4ab85c46b8c5b1c6a855b8a7e")));
  const toe=toeData(await read(foot+"bank.bin",normals.sha256),normals,index);
  const tags=readTags(await read(bankRoot+"weights.bin",bank.sparse),bank);
  maps.leaves=compression?await compressed(bankRoot+"leaves.dds",bank.leaf.dds,256):
    await texture(bankRoot+"leaves.png",bank.leaf.png);
  for(const [k,s] of Object.entries(index.tiles)){
    maps[k]=compression ? await compressed(folder+k+".dds",s.hash,s.pixels)
      : await texture(folder+s.name,s.sha256);
  }
  // Bound the largest surface reads. Group small context requests while
  // retaining the original draw order and one texture upload per file.
  async function series(rows,path,group,place){
    for(let i=0;i<rows.length;i+=group){
      const slice=rows.slice(i,i+group);
      const buffers=await Promise.all(slice.map(spec=>read(path+spec.file,spec.sha256)));
      for(const [j,spec] of slice.entries())await place(spec,buffers[j]);
    }
  }
  await series(index.terrain,folder,2,async(spec,buffer)=>{
    status("Reading survey surfaces",spec.key);
    const {points,indices}=terrainData(buffer,spec);
    if(tags[spec.key])attachTags(points,tags[spec.key]);
    add(spec,points,indices,spec.chunks,true,null);
  });
  await series(index.context,archive,5,async(m,buffer)=>{
    status("Placing roadside landmarks",m.kind);
    const layer=unpack(buffer,m);
    let img=null;
    if(m.kind==="water") img=await texture(root+"lake-finish/deep.png","a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42");
    else if(m.name==="touge_vista"&&compression)img=await compressed(slopes+"source.dds",hills.parent);
    else if(m.texture)img=await texture(archive+m.texture,m.texture_sha256);
    if(chart&&m.name==="touge_vista"){
      maps.parent=img;
      const part=partition(await read(high+"partition.bin",chart.partition_sha256),chart,layer);
      add(m,layer.points,part.rest,null,false,img);
      add({name:"inset",kind:"inset"},part.packed,part.indices,null,false,img);
    }else add(m,layer.points,layer.faces,null,false,img);
  });
  status("Locating brush and trees","3,433 crowns");
  await new Promise(requestAnimationFrame);
  const crowns=forest(gl,scene.trees,batches);
  const cover=brushArt(gl,grass,grass);
  cost.instances=cover.bytes+crowns.bytes;
  const shadows=shade(gl,scene.trees);
  cost.texture+=shadows.bytes;
  gl.useProgram(map);
  gl.uniform4fv(u.shadowBounds,shadows.extents);
  gl.uniform4fv(u.cameraChart,bank.border.projection);
  for(const [k,slot] of Object.entries({colour:0,floorMap:3,reed:4,stone:5,shadeMap:6,foothills:7,patchMap:8,region:9,leaves:10}))gl.uniform1i(u[k],slot);
  gl.clearDepth(0);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.GEQUAL);
  function bind(slot,tex){
    gl.activeTexture(gl.TEXTURE0+slot);
    gl.bindTexture(gl.TEXTURE_2D,tex);
  }
  function look(pose,l,tx,ty){
    for(const k of ["right","up","forward"])gl.uniform3fv(l[k],pose[k]);
    gl.uniform2f(l.focal,1/tx,1/ty);
  }
  const draw=(state)=>{
    const w=canvas.width,h=canvas.height;
    const tx=Math.tan(state.fov*Math.PI/360),ty=tx*h/w;
    const pose=poseAt(path,state),clip=planes(pose,tx,ty);
    const cast=crowns.shadow.update(pose,{shadows:true,compare:"grove",split:0,plants:0,trees:true});
    gl.viewport(0,0,w,h);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(sky);gl.bindVertexArray(null);
    gl.disable(gl.DEPTH_TEST);
    look(pose,v,tx,ty);
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.enable(gl.DEPTH_TEST);
    gl.useProgram(map);
    look(pose,u,tx,ty);light(cast);
    gl.uniform1i(u.audit,state.toeAudit?6:state.depth?5:state.contact?4:state.charts?3:state.heat?2:+!!state.audit);
    gl.uniform3fv(u.eye,pose.eye);
    gl.uniform1f(u.wipe,state.split*w/100);
    gl.uniform1i(u.finish,state.split>=100?0:modes.indexOf(state.mode)+1);
    const lite=state.mode==="lean"||state.mode==="nearLean"||state.mode==="balanced"||state.mode==="compact";
    bind(3,lite?maps.soil:maps.forest);
    bind(8,peaks[lite?512:1024]||replacement);
    bind(9,maps.parent);bind(10,maps.leaves);
    bind(4,maps.straw);bind(5,maps.rock);bind(6,shadows.texture);bind(7,replacement);
    let calls=1,triangles=1,ranges=1;
    for(const b of batches){
      gl.bindVertexArray(b.vao);
      gl.uniform1i(u.kind,b.kind);
      gl.uniform1i(u.mapped,+!!b.image);
      gl.uniform3fv(u.tint,b.tint);
      bind(0,b.image||maps.rock);
      const [n,c,r]=choose(gl,state.fullContext&&b.context?{...b,chunks:null}:b,clip,multi);
      calls+=c;triangles+=n/3;ranges+=r;
    }
    gl.bindVertexArray(null);
    const canopy=crowns.draw(pose,clip,tx,ty,cast,!state.separate);
    calls+=canopy.calls+cast.calls;triangles+=canopy.triangles+cast.triangles;ranges+=canopy.calls+cast.calls;
    const brush=state.plants?cover(pose,state.fov):{count:0,calls:0,triangles:0};
    return {calls:calls+brush.calls,triangles:triangles+brush.triangles,ranges:ranges+brush.calls,brush:brush.count,shadow:cast.calls};
  };
  if(gl.getError()!==gl.NO_ERROR)throw Error("Could not upload the registered geometry");
  return {path,draw,gl,cost,chart,bank};
}
