import {skyVertex,skyFragment} from "./art-pass-shaders.mjs";
import {visible} from "./art-pass-model.mjs";
import {compileScene} from "./stage-render.js";
import {sprigs} from "./verge-atlas.mjs";
import {groundVertex,groundFragment,plantVertex,plantFragment} from "./growth-shaders.mjs";
import {makeBins,plantShapes,authoringMesh} from "./growth-plants.mjs";
import {check,drive,packet,viewpoint,sideDistance,showHabitat} from "./growth-model.mjs";
import {streaming,textures} from "./growth-assets.mjs";
import {overlay} from "./growth-decisions.mjs";
import {crown,foliageAtlas,speciesFirst} from "./growth-crown.mjs";
import {study} from "./growth-woods.mjs";
import {fieldMap} from "./growth-surface.mjs";
import {stationsMap} from "./growth-paving.mjs";
import {botanicalMaps} from "./growth-botany.mjs";

const SIDE=1536;
function program(gl,vs,fs,units={}){
  const p=compileScene(gl,vs,fs);
  const names="eye forward right up focal depthOnly lightOrigin divider shadows aa sward clearRidge natural woodland fields paving nearRidge";
  const u=Object.fromEntries(names.split(" ").map(k=>[k,gl.getUniformLocation(p,k)]));
  for(const [key,no] of Object.entries(units))gl.uniform1i(gl.getUniformLocation(p,key),no);
  return {p,u};
}

function set(gl,program,view,lighting,depthOnly){
  gl.useProgram(program.p);
  const u=program.u;
  for(const k of ["eye","forward","right","up"])gl.uniform3fv(u[k],view[k]);
  gl.uniform2f(u.focal,1/view.tx,1/view.ty);
  gl.uniform3fv(u.lightOrigin,lighting.center);
  gl.uniform1i(u.depthOnly,+depthOnly);
  gl.uniform1i(u.shadows,+lighting.enabled);
  gl.uniform1i(u.clearRidge,+lighting.air);
  gl.uniform1i(u.woodland,+lighting.woodland);
  gl.uniform1i(u.fields,+lighting.fields);
  gl.uniform1i(u.paving,+lighting.paving);
  gl.uniform1i(u.nearRidge,+lighting.nearRidge);
  gl.uniform1f(u.divider,lighting.wipe);
}

function bind(gl,no,texture){
  gl.activeTexture(gl.TEXTURE0+no);gl.bindTexture(gl.TEXTURE_2D,texture);
}
function makeDepth(gl,size){
  const tex=gl.createTexture();
  bind(gl,0,tex);
  const t=gl.TEXTURE_2D;
  gl.texStorage2D(t,1,gl.DEPTH_COMPONENT24,size,size);
  for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],
    [gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE],[gl.TEXTURE_COMPARE_FUNC,gl.GEQUAL]])gl.texParameteri(t,k,v);
  const fb=gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER,fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,t,tex,0);
  gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
  const ok=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  return {tex,fb,ok};
}

function upload(gl,{vertices,indices}){
  // Vertex and element data are immutable. Each layer/pass owns its small
  // instance buffer so dragging a divider reuses a stopped camera exactly.
  const geometry=gl.createBuffer(),elements=gl.createBuffer(),registry=new WeakMap();
  gl.bindBuffer(gl.ARRAY_BUFFER,geometry);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,elements);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(indices),gl.STATIC_DRAW);
  function input(i,n,stride,offset){
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,stride,offset);
  }
  function provision(bin){
    const vao=gl.createVertexArray(),buffer=gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,geometry);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,elements);
    input(0,3,24,0);input(1,2,24,12);input(2,1,24,20);
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    for(let i=0;i<4;i++){input(i+3,4,64,i*16);gl.vertexAttribDivisor(i+3,1);}
    const stream={vao,buffer,capacity:0,version:-1};
    registry.set(bin,stream);
    return stream;
  }
  return function draw(bin,report){
    const stream=registry.get(bin)??provision(bin);
    const {data,count,version}=bin;
    gl.bindVertexArray(stream.vao);
    if(version!==stream.version){
      gl.bindBuffer(gl.ARRAY_BUFFER,stream.buffer);
      if(stream.capacity<data.byteLength){
        gl.bufferData(gl.ARRAY_BUFFER,data.byteLength,gl.DYNAMIC_DRAW);
        stream.capacity=data.byteLength;
      }
      gl.bufferSubData(gl.ARRAY_BUFFER,0,data,0,count*16);
      stream.version=version;report.uploads++;
    }
    gl.drawElementsInstanced(gl.TRIANGLES,indices.length,gl.UNSIGNED_SHORT,0,count);
    return indices.length*count/3;
  };
}

export async function engine(canvas,meta,notify,fail,status){
  const gl=canvas.getContext("webgl2",{alpha:false,antialias:true,preserveDrawingBuffer:false});
  check(gl,"The drive comparison requires WebGL 2.");
  const scene=program(gl,groundVertex,groundFragment,{tile:0,baseShade:1,trialShade:2,forest:3,soil:4,straw:5,rock:6,
    maskAshi:11,contactOld:12,contactNew:13,fieldPage:14,fieldRGB:15,plaza0:8,plaza1:9});
  const foliage=program(gl,plantVertex,plantFragment,{leaves:7,blades:8,detail:9,spec:10,baseShade:1,trialShade:2});
  const sky=program(gl,skyVertex,skyFragment);
  const aa=gl.getParameter(gl.SAMPLES)>1;
  const shadow=[makeDepth(gl,SIDE),makeDepth(gl,SIDE)],dummy=makeDepth(gl,1);
  const available=shadow.every(s=>s.ok)&&dummy.ok;
  const ranges=[...meta.proposal?.ranges||[],...meta.habitat?.ranges||[]];
  if(ranges.length){
    gl.useProgram(foliage.p);
    gl.uniform2fv(gl.getUniformLocation(foliage.p,"fades[0]"),ranges.flat());
  }
  const layers=new Map();
  const stream=streaming(gl,meta,notify,fail);
  const optional=study(gl,meta);
  const field=fieldMap(gl,meta);
  const stations=stationsMap(gl,meta,scene.p);
  let staticBytes=0;
  const load=async record=>{const data=await packet(record);staticBytes+=record.bytes;return data;};
  const path=drive(await load(meta.drive));
  status("Loading 3D plant models");
  const lod=JSON.parse(new TextDecoder().decode(await load(meta.lod)));
  check(lod.length===8&&lod.every(g=>g.length===3),"Missing grass models");
  const shapes=plantShapes(lod).flat().map(m=>upload(gl,m));
  status("Checking the terrain atlas");
  const maps=await textures(gl,meta.textures,load);
  const materials=shapes.map(()=>maps);
  // Three consecutive detail levels per binding. Reserving family addresses
  // allows an independent test of the verge kit without loading the shrubs.
  for(const [family,start,count] of [[meta.hedges,36,2],[meta.mats,42,3]]){
    if(!family)continue;
    const groups=JSON.parse(new TextDecoder().decode(await load(family.lod)));
    check(groups.length===count&&groups.every(g=>g.length===3),"Missing plant LODs");
    const material=await textures(gl,family.maps,load);
    for(const [i,mesh] of groups.flat().entries()){
      shapes[start+i]=upload(gl,authoringMesh(mesh));materials[start+i]=material;
    }
  }
  const leaves=gl.createTexture();bind(gl,7,leaves);
  const botany=botanicalMaps(gl,meta,materials);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,sprigs());
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
  gl.generateMipmap(gl.TEXTURE_2D);
  let woodland=null;
  function prepareWoodland(){
    woodland=gl.createTexture();bind(gl,7,woodland);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,foliageAtlas());
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
    gl.generateMipmap(gl.TEXTURE_2D);
    for(let i=speciesFirst*3;i<(speciesFirst+8)*3;i++){
      shapes[i]=upload(gl,crown(Math.floor(i/3),i%3));materials[i]=maps;
    }
  }
  for(const [name,unit] of Object.entries({forest:3,soil:4,straw:5,rock:6,color:8,normal:9,spec:10}))bind(gl,unit,maps[name]);
  gl.activeTexture(gl.TEXTURE0);
  gl.clearDepth(0);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.GEQUAL);
  let report,light,marks;
  function paint(view,cast){
    stations.bind();
    set(gl,scene,view,light,cast);
    let last=-1;
    const [x,y]=view.eye;
    for(const tile of stream.active[0]){
      if(cast&&tile.sky)continue;
      if(!tile.sky&&tile.dist>(cast?136:1220))continue;
      gl.bindVertexArray(tile.geo.vao);
      let start=0,n=0;
      const flush=()=>{
        if(n>0){
          gl.drawElements(gl.TRIANGLES,n,gl.UNSIGNED_INT,start*4);
          report.triangles+=n/3;report.calls++;
        }
        n=0;
      };
      for(const part of tile.geo.parts){
        if(cast){
          const b=part.box;
          if(sideDistance(x,y,[b[2],b[3],0,b[5],b[6],0])>116)continue;
        }else if(!visible(part.box,view.clip))continue;
        if(part.slot!==last||start+n!==part.first){
          flush();start=part.first;
          if(part.slot!==last){bind(gl,0,maps[part.slot]||maps.rock);last=part.slot;}
        }
        n+=part.count;
      }
      flush();
    }
  }
  function grow(view,layer,cast){
    const name=cast?-layer:layer;
    if(!layers.has(name))layers.set(name,makeBins(ranges));
    const plants=layers.get(name);
    const count=plants.gather(view,stream.active[layer],cast,light.trees,light.pose);
    if(!count)return;
    set(gl,foliage,view,light,cast);
    gl.uniform1i(foliage.u.aa,+aa);
    if(aa&&!cast)gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    let material=null;
    for(const [i,b] of plants.bins.entries()){
      if(!b.count)continue;
      const source=materials[i];
      if(source!==material){
        bind(gl,8,light.botany?botany.colour(source):source.color);
        bind(gl,9,source.normal);bind(gl,10,source.spec);
        material=source;
      }
      const detailed=i>=speciesFirst*3;
      bind(gl,7,detailed?woodland:leaves);
      gl.uniform1i(foliage.u.sward,+(i<24||i>=36&&!detailed));
      gl.uniform1i(foliage.u.natural,+detailed);
      report.triangles+=shapes[i](b,report);report.calls++;
      if(!cast){
        const k=layer===4?2:layer-1;
        report.lods[k][i%3]+=b.count;
        report.plants[k]+=b.count;
        report.strata[k][detailed?(i>=69?1:2):i>=42?0:i>=36?1:i>=30?2:i>=27?1:0]+=b.count;
      }
    }
    if(aa&&!cast)gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
  }
  function castSun(view,mode){
    if(!light.enabled)return;
    // Identical world-space shadow origin for all treatments. No candidate
    // shadows on the control, including during a split or camera jump.
    gl.viewport(0,0,SIDE,SIDE);
    bind(gl,1,dummy.tex);bind(gl,2,dummy.tex);
    const key=light.center.join("/")+"/"+stream.stats.version+"/"+light.trees;
    const kinds=mode==="split"?[0,1]:mode==="after"?[1]:[0];
    for(const index of kinds){
      const target=shadow[index];
      const id=key+"/"+(mode==="bare"?"bare":index===1&&light.habitat?"study":"full");
      if(target.key===id)continue;
      gl.bindFramebuffer(gl.FRAMEBUFFER,target.fb);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      paint(view,true);
      if(mode!=="bare"){
        grow(view,1,true);
        if(index===1){
          grow(view,2,true);
          if(light.habitat)grow(view,4,true);
        }
      }
      target.key=id;
      report.maps++;
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    bind(gl,1,shadow[0].tex);bind(gl,2,shadow[1].tex);
  }
  function draw(state){
    const width=canvas.width,height=canvas.height;
    const view=viewpoint(path,state,width/height);
    const evidence=!!state.filter;
    const habitat=showHabitat(state)&&!!meta.habitat;
    stream.update(view.eye,evidence,habitat);
    const wipe=Math.round(width*(state.mode==="after"?0:state.mode==="split"?state.split*.01:1));
    if(state.trees&&!woodland)prepareWoodland();
    const pose=[...view.eye,...view.forward,view.tx,view.ty,state.trees,stream.stats.version].join("/");
    light={enabled:available&&state.shadows,center:view.eye.map(x=>Math.round(x/6)*6),wipe,air:!!state.air,trees:!!state.trees,habitat,pose,woodland:!!state.woods};
    const proposed=!!meta.proposal&&["split","after"].includes(state.mode);
    light.fields=proposed&&!!state.fields;
    light.paving=proposed&&!!state.paving;
    light.botany=!!state.botany;
    light.nearRidge=proposed&&!!state.ridge&&optional.ridge==="on";
    if(state.woods)optional.project(light,stream,state.mode);
    report={calls:0,maps:0,uploads:0,blocked:stream.blocked,triangles:0,plants:[0,0],lods:[[0,0,0],[0,0,0]],strata:[[0,0,0],[0,0,0]],
      guide:view.guide,lighting:light.enabled,resident:stream.stats.resident+staticBytes,
      transferred:stream.stats.transferred+staticBytes,pending:stream.pending};
    if(habitat){report.plants.push(0);report.lods.push([0,0,0]);report.strata.push([0,0,0]);}
    if(!light.enabled){bind(gl,1,dummy.tex);bind(gl,2,dummy.tex);}
    castSun(view,state.mode);
    gl.viewport(0,0,width,height);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.bindVertexArray(null);
    set(gl,sky,view,light,false);gl.disable(gl.DEPTH_TEST);
    gl.drawArrays(gl.TRIANGLES,0,3);gl.enable(gl.DEPTH_TEST);
    report.calls++;
    paint(view,false);
    if(state.mode!=="bare"){
      grow(view,1,false);
      if(wipe<width){
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(wipe,0,width-wipe,height);
        grow(view,2,false);
        if(habitat)grow(view,4,false);
        gl.disable(gl.SCISSOR_TEST);
      }
    }
    if(evidence){
      marks??=overlay(gl);
      marks(view,stream.active[3],state,report);
    }
    gl.bindVertexArray(null);
    return report;
  }
  const loads={woods:optional.load,fields:field,paving:stations.load,botany:botany.load};
  async function loadStudy(key,state){
    const bytes=await loads[key](state.ridge);
    staticBytes+=bytes;
    return optional.ridge;
  }
  return {draw,path,stream,gl,aa,available,loadStudy};
}
