import {skyVertex,skyFragment} from "./art-pass-shaders.mjs";
import {visible} from "./art-pass-model.mjs";
import {compileScene} from "./stage-render.js";
import {sprigs} from "./verge-atlas.mjs";
import {groundVertex,groundFragment,plantVertex,plantFragment,control} from "./growth-shaders.mjs";
import {makeBins,plantShapes,authoringMesh} from "./growth-plants.mjs";
import {check,drive,packet,viewpoint,sideDistance,showHabitat} from "./growth-model.mjs";
import {streaming,textures,geometry} from "./growth-assets.mjs";
import {overlay} from "./growth-decisions.mjs";
import {canopyFine,canopyFineIndex,canopyAtlas} from "./sky-canopy-fine.mjs";
import {canopy,canopyIndex} from "./sky-canopy.mjs";
import {crown,foliageAtlas,speciesFirst} from "./growth-crown.mjs";
import {study} from "./growth-woods.mjs";
import {fieldMap} from "./growth-surface.mjs";
import {thresholdMap} from "./sky-threshold.mjs";
import {stationsMap} from "./growth-paving.mjs";
import {botanicalMaps} from "./growth-botany.mjs";
import {directional,solarFrame,bindSolar} from "./sky-shadow.mjs";
import {windFrame,windKey,bindWind} from "./sky-wind.mjs";
import {litterMap,litterBytes} from "./sky-litter.mjs";
import {vergeMap} from "./sky-verge.mjs";
import {atmosphere,cloudy} from "./sky-atmosphere.mjs";
import {mikuniMap} from "./sky-mikuni.mjs";
import {courseMap} from "./sky-course.mjs";
import {inkMap} from "./sky-ink.mjs";
import {rimStudy} from "./sky-rim.mjs";
import {horizonCache} from "./sky-horizon-cache.mjs";
import {horizonV4} from "./sky-horizon-v4.mjs";
import {horizon,horizonV2,horizonV3} from "./sky-horizon.mjs";
import {sectors} from "./sky-sectors.mjs";
import {bindCast} from "./sky-cast.mjs";
import {branchcutRows} from "./sky-branchcut.mjs";
import {sprayShapes} from "./sky-sprays.mjs";
import {root as growthRoot} from "./growth-model.mjs";
import {matching} from "./art-stream.mjs";
import {shoulderOverlay} from "./sky-shoulder.mjs";
import {wireStudy,wireSources} from "./sky-wire.mjs";
import {loadSeasonHabitat} from "./sky-season-habitat.mjs";
import {bindSeason} from "./sky-season.mjs";
import {runoffMap} from "./sky-runoff.mjs";
import {weatherCode} from "./sky-weather.mjs";
import {createCutfaceTexture} from "./sky-cutface.mjs";
import {createMirror} from "./sky-mirror.mjs";
import {createRain,rainExposure} from "./sky-rain.mjs";
import {bindCloudLight} from "./sky-cloudlight.mjs";
import {bindCycle,cycleFrame} from "./sky-cycle.mjs";
import {autumnVistaMap} from "./sky-season-vista.mjs";
import {landmarkMap} from "./sky-landmark.mjs";
import {mistFrame,bindMist} from "./sky-mist.mjs";
import {bindVeil,veilFrame} from "./sky-veil.mjs";
import {frontFrame} from "./sky-front.mjs";
import {returnStudy} from "./sky-return.mjs";
import {wallStudy,ridgeShapes,hakoneShapes,hollowStudy,crestStudy,reliefMap} from "./sky-trials.mjs";
import {driveTrimIndex} from "./sky-transition.mjs";
import {canopyTrim} from "./sky-canopy-trim.mjs";
import {radiance} from "./sky-radiance.mjs";
import {canopyTaper} from "./sky-canopy-taper.mjs";
import {rollStudy} from "./sky-roll.mjs";
import {tuftStudy} from "./sky-tufts.mjs";
import {hedgeOption} from "./sky-bamboo.mjs";
import {bladeTuft,nearTufts} from "./sky-blades.mjs";

const SIDE=1536;
const originalSun=[.29,-.51,.805].map(x=>x/Math.hypot(.29,-.51,.805));
function program(gl,vs,fs,units={}){
  const p=compileScene(gl,vs,fs);
  const names="eye forward right up focal depthOnly lightOrigin divider shadows aa sward clearRidge natural woodland fields paving nearRidge scatterLeaves foliageSun distanceStudy vergeStudy waterStudy fineBlades bankStudy shelfStudy weatherMode cutfaceStudy foliageStudy";
  const extras=" atlasEdges coverMode cardEdges wetAprons thresholdStudy footingStudy glassStudy gainStudy brushStudy courseStudy inkStudy soilfaceStudy lakeStudy wetGrain autumnVistaStudy secondStudy standStudy meadowStudy meadowSoft runoffStudy mikuniStudy mikuniChip finerBank warmerTips asphaltStudy flankStudy roundFlank smallLeaves aggregateStudy tuftStudy understoryStudy wetTips featherMode litterStudy reliefStudy reliefFine reliefJoin litterFine soilStudy";
  const u=Object.fromEntries((names+extras).split(" ").map(k=>[k,gl.getUniformLocation(p,k)]));
  for(const [key,no] of Object.entries(units))gl.uniform1i(gl.getUniformLocation(p,key),no);
  return {p,u};
}

function set(gl,program,view,lighting,depthOnly){
  gl.useProgram(program.p);
  bindSolar(gl,program.p,lighting.solar);
  bindCycle(gl,program.p,lighting.cycle);
  bindVeil(gl,program.p,lighting.veil);
  bindMist(gl,program.p,lighting.mist);
  bindCloudLight(gl,program.p,lighting.cloudLight);
  bindCast(gl,program.p,lighting.cloudLight);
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
  gl.uniform1i(u.mikuniStudy,+!!lighting.mikuniActive);
  gl.uniform1i(u.mikuniChip,+!!lighting.mikuniChip);
  gl.uniform1i(u.nearRidge,+lighting.nearRidge);
  gl.uniform1i(u.scatterLeaves,+lighting.leaf);
  gl.uniform1i(u.distanceStudy,+lighting.distance);
  gl.uniform1i(u.reliefStudy,+lighting.relief);
  gl.uniform1i(u.litterStudy,+lighting.litter);
  gl.uniform1i(u.litterFine,+lighting.litterFine);
  gl.uniform1i(u.soilStudy,+lighting.soil);
  gl.uniform1i(u.reliefFine,+lighting.reliefFine);
  gl.uniform1i(u.reliefJoin,+lighting.reliefJoin);
  gl.uniform1i(u.vergeStudy,+lighting.verge);
  gl.uniform1i(u.waterStudy,+lighting.water);
  gl.uniform1i(u.glassStudy,+!!lighting.glass);
  gl.uniform1i(u.gainStudy,+!!lighting.gain);
  gl.uniform1i(u.courseStudy,+!!lighting.course);
  gl.uniform1i(u.inkStudy,+!!lighting.ink);
  gl.uniform1i(u.brushStudy,+!!lighting.brush);
  gl.uniform1i(u.soilfaceStudy,+!!lighting.soilface);
  gl.uniform1i(u.lakeStudy,+!!lighting.lake);
  gl.uniform1i(u.wetGrain,+!!lighting.wetGrain);
  gl.uniform1i(u.bankStudy,+lighting.bank);
  gl.uniform1i(u.shelfStudy,+lighting.shelf);
  gl.uniform1i(u.weatherMode,lighting.weather);
  gl.uniform1i(u.footingStudy,+!!lighting.footing);
  gl.uniform1i(u.thresholdStudy,+!!lighting.threshold);
  gl.uniform1i(u.wetAprons,+!!lighting.wetAprons);
  gl.uniform1i(u.autumnVistaStudy,+!!lighting.autumnVista);
  gl.uniform1i(u.secondStudy,+!!lighting.second);
  gl.uniform1i(u.standStudy,+!!lighting.stand);
  gl.uniform1i(u.runoffStudy,+!!lighting.runoff);
  gl.uniform1i(u.cutfaceStudy,+lighting.cutface);
  gl.uniform1i(u.foliageStudy,+lighting.foliage);
  gl.uniform1i(u.finerBank,+lighting.grain);
  gl.uniform1i(u.warmerTips,+lighting.tips);
  gl.uniform1i(u.asphaltStudy,+lighting.asphalt);
  gl.uniform1i(u.flankStudy,+lighting.flank);
  gl.uniform1i(u.roundFlank,+lighting.round);
  gl.uniform1i(u.smallLeaves,+lighting.small);
  gl.uniform1i(u.aggregateStudy,+lighting.aggregate);
  gl.uniform1i(u.understoryStudy,+lighting.understory);
  gl.uniform1i(u.wetTips,+lighting.wetTips);
  gl.uniform3fv(u.foliageSun,lighting.sunAxis);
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

function upload(gl,{vertices,indices,roll}){
  // Vertex and element data are immutable. Each layer/pass owns its small
  // instance buffer so dragging a divider reuses a stopped camera exactly.
  const geometry=gl.createBuffer(),elements=gl.createBuffer(),registry=new WeakMap();
  // Upload can run between two draws on first use. The index binding is
  // VAO state, so never replace the preceding plant's element buffer.
  gl.bindVertexArray(null);
  gl.bindBuffer(gl.ARRAY_BUFFER,geometry);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,elements);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(indices),gl.STATIC_DRAW);
  let offsets;
  if(roll){
    check(roll.length*2===vertices.length,"Mismatched blade offsets");
    offsets=gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER,offsets);
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(roll),gl.STATIC_DRAW);
  }
  function input(i,n,stride,offset){
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,stride,offset);
  }
  function provision(bin){
    const vao=gl.createVertexArray(),buffer=gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER,geometry);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,elements);
    input(0,3,24,0);input(1,2,24,12);input(2,1,24,20);
    if(offsets){gl.bindBuffer(gl.ARRAY_BUFFER,offsets);input(7,3,12,0);}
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
  const gl=canvas.getContext("webgl2",{alpha:false,antialias:true,stencil:true,preserveDrawingBuffer:false});
  check(gl,"The drive comparison requires WebGL 2.");
  const groundUnits={tile:0,baseShade:1,trialShade:2,forest:3,soil:4,straw:5,rock:6,
    maskAshi:11,contactOld:12,contactNew:13,fieldPage:14,fieldRGB:15,plaza0:8,plaza1:9,vergeMap:7,cutfaceTex:10};
  const cutface=[];
  let mirror,rain;
  const plantUnits={leaves:7,blades:8,detail:9,spec:10,baseShade:1,trialShade:2};
  const lab={
    scene:program(gl,...directional(groundVertex,groundFragment,"ground"),groundUnits),
    foliage:program(gl,...directional(plantVertex,plantFragment,"plant"),plantUnits),
    sky:program(gl,...directional(skyVertex,cloudy(skyFragment),"sky"),{cloudMap:0,radianceTable:8})};
  const wire=wireStudy(gl,meta,()=>program(gl,...wireSources(...directional(groundVertex,groundFragment,"ground")),groundUnits));
  const vergeColours=(name,digest)=>shoulderOverlay(gl,meta,async()=>{
    const response=await fetch(growthRoot+"lab-"+name+".json",{cache:"no-store"});
    check(response.ok,"Missing private shoulder mapping");
    const data=await response.arrayBuffer();
    await matching(data,digest,"shoulder registration");
    const index=JSON.parse(new TextDecoder().decode(data));
    return {index,body:await packet(index.packet)};
  });
  const shoulder=vergeColours("shoulder","6de2e16175a618a2b813a2eb8948c87e123a1fbad41af3ee650c1380a8f53c58");
  const shoulder2=vergeColours("shoulder2","77838e2bcf6c2aa720d9bac00c02a61c6019502e7c5ef98ee449e3b2e57ff1ab");
  const autumnVista=autumnVistaMap(meta,gl),landmark=landmarkMap(meta,gl);
  let autumnMap=null;
  async function loadAutumn(){
    if(autumnMap)return 0;
    autumnMap=await loadSeasonHabitat(meta);
    return 6618;
  }
  const drainage=runoffMap(gl,meta);
  const clouds=atmosphere(gl,meta,lab.sky.p),daylight=radiance(gl,lab.sky.p);
  const whole=horizon(gl,meta,notify,fail),masked=horizonV2(gl,meta,notify,fail);
  const guarded=horizonV3(gl,meta,notify,fail),curtain=horizonV4(gl,meta,notify,fail);
  const surround=horizonCache(gl,meta,notify,fail);
  let far=whole;
  const additions=sectors(meta);
  const course=courseMap(gl,meta);
  const ink=inkMap(gl,meta);
  const rim=rimStudy(meta,(raw,cell)=>geometry(gl,raw,cell));
  const wall=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell));
  const toe=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell),"toe");
  const terrace=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell),"terrace");
  const ledge=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell),"bench");
  const rubble=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell),"rubble");
  const stone=wallStudy(meta,(raw,cell)=>geometry(gl,raw,cell),"stone");
  const original={
    scene:program(gl,control.groundVertex,control.groundFragment,groundUnits),
    foliage:program(gl,control.plantVertex,control.plantFragment,plantUnits),
    sky:program(gl,skyVertex,skyFragment)};
  let {scene,foliage,sky}=original;
  const aa=gl.getParameter(gl.SAMPLES)>1;
  const shadow=[makeDepth(gl,SIDE),makeDepth(gl,SIDE)],dummy=makeDepth(gl,1);
  const available=shadow.every(s=>s.ok)&&dummy.ok;
  const ranges=[...meta.proposal?.ranges||[],...meta.habitat?.ranges||[]];
  const hollow=hollowStudy(meta);
  const crest=crestStudy(meta,ranges.length);
  if(ranges.length<64)ranges.push(crest.fade);
  const distant=ranges.length<64?returnStudy(meta,ranges.length):null;
  if(distant)ranges.push(distant.fade);
  if(ranges.length)for(const {foliage} of [original,lab]){
    gl.useProgram(foliage.p);
    gl.uniform2fv(gl.getUniformLocation(foliage.p,"fades[0]"),ranges.flat());
  }
  const layers=new Map();
  const shrubs=new Map();
  async function loadHakone(){
    if(shrubs.has("hakone"))return 0;
    const variant=await hakoneShapes(meta,mesh=>upload(gl,mesh));
    shrubs.set("hakone",variant);
    return variant.bytes;
  }
  let cuts=null;
  async function loadCuts(){
    if(cuts)return 0;
    const base=await shrubLoad("sprays");
    cuts=await branchcutRows(meta,shrubs.get("sprays"));
    return base+cuts.bytes;
  }
  async function shrubLoad(id){
    if(shrubs.has(id))return 0;
    if(id==="sprays"){
      const bytes=await shrubLoad("ridgeHedge");
      const extra=await sprayShapes(meta,shrubs.get("ridgeHedge"));
      shrubs.set(id,extra);
      return bytes+extra.bytes;
    }
    if(id==="ridgeHedge"){
      const bytes=await shrubLoad("edge");
      const ridge=await ridgeShapes(meta,shrubs.get("edge"),mesh=>upload(gl,mesh));
      shrubs.set(id,ridge);
      return bytes+ridge.bytes;
    }
    const variant=await hedgeOption(meta,id,mesh=>upload(gl,mesh));
    shrubs.set(id,variant);
    return variant.bytes;
  }
  const stream=streaming(gl,meta,notify,fail);
  const optional=study(gl,meta);
  const field=fieldMap(gl,meta);
  const threshold=thresholdMap(gl,meta);
  const stations=stationsMap(gl,meta,scene.p,lab.scene.p),mikuni=mikuniMap(gl,meta);
  const verge=vergeMap(gl,meta);
  const second=reliefMap(gl,meta,"second");
  const stand=reliefMap(gl,meta,"stand");
  const relief=reliefMap(gl,meta),reliefEdge=reliefMap(gl,meta,"relief-edge");
  const litter=litterMap(gl,meta);
  let litterResident=0,mikuniResident=0;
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
  let skirtModel,tuft,matShapes;
  const pairedTufts=[];
  // Three consecutive detail levels per binding. Reserving family addresses
  // allows an independent test of the verge kit without loading the shrubs.
  for(const [family,start,count] of [[meta.hedges,36,2],[meta.mats,42,3]]){
    if(!family)continue;
    const groups=JSON.parse(new TextDecoder().decode(await load(family.lod)));
    check(groups.length===count&&groups.every(g=>g.length===3),"Missing plant LODs");
    const material=await textures(gl,family.maps,load);
    if(start===42){skirtModel=groups[0][0];matShapes=groups.map(group=>group[0]);}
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
  let woodland=null,fineWoodland=null;
  const crownSets=[[],[],[],[]];
  function treeAtlas(make){
    const atlas=gl.createTexture();bind(gl,7,atlas);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,make());
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
    gl.generateMipmap(gl.TEXTURE_2D);
    return atlas;
  }
  function prepareWoodland(){
    woodland=treeAtlas(foliageAtlas);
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
    if(light.threshold&&!cast)threshold.bind();
    light.mikuniActive=mikuni.bind(view,light.mikuni&&!cast);
    if(light.cutface&&!cast){
      const index=+light.grain;
      cutface[index]??=createCutfaceTexture(gl,10,light.grain);
      bind(gl,10,cutface[index]);
    }
    if(light.litter)litter.bind();
    else if(light.verge)verge.bind();
    set(gl,scene,view,light,cast);
    let last=-1,soilRebound=false,forestRebound=false,strawRebound=false,ashiRebound=false;
    function bindSlot(slot){
      // The soil branch skips the atlas. Vista skips the close forest texture.
      // Shadow passes and all other materials use the original bindings.
      // The second stand uses two other idle bindings in the same draws.
      if(light.second&&!cast){
        const vista=slot===38,near=slot===1||slot===12;
        if(strawRebound!==vista)bind(gl,5,vista?second.texture:maps.straw);
        if(ashiRebound!==near)bind(gl,11,near?second.texture:optional.ashi);
        strawRebound=vista;ashiRebound=near;
      }
      if(light.autumnVista&&!cast&&soilRebound!==(slot===38)){
        soilRebound=slot===38;
        bind(gl,4,soilRebound?autumnVista.texture:maps.soil);
      }
      const study=light.stand&&!cast;
      const replace=study&&slot===38;
      if(forestRebound!==replace){
        bind(gl,3,replace?stand.texture:maps.forest);
        forestRebound=replace;
      }
      const facade=light.landmark&&!cast&&slot>=22&&slot<=24;
      const stripe=light.ink&&!cast&&(slot===2||slot===6||slot===11);
      bind(gl,0,stripe?ink.texture:facade?landmark.texture:study&&(slot===1||slot===12)?stand.texture:maps[slot]||maps.rock);
    }
    const [x,y]=view.eye;
    const terrain=light.rim&&!cast?light.terrain.concat(rim.near(view)):light.terrain;
    for(const tile of terrain){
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
          if(part.slot!==last){
            // Near cut faces and the distant terrain never share a draw.
            // Restore the detail sampler before returning to near soil.
            if(!cast&&light.relief){
              if(part.slot===38)bind(gl,10,light.reliefMap.texture);
              else if(last===38&&light.cutface)bind(gl,10,cutface[+light.grain]);
            }
            bindSlot(part.slot);last=part.slot;
          }
        }
        if(!cast&&light.wire&&part.slot===31){
          flush();
          start=part.first;
          if(wire.partition(tile,part,report))continue;
        }
        if(!cast&&light.shoulder&&part.slot===12&&light.shoulder.begin(tile.geo)){
          try{n+=part.count;flush();}
          finally{light.shoulder.end(tile.geo);}
          continue;
        }
        n+=part.count;
      }
      flush();
    }
    if(light.horizon&&!cast)far.draw(view,report,slot=>{
      if(light.relief&&slot===38)bind(gl,10,light.reliefMap.texture);
      bindSlot(slot);
    });
    if(soilRebound)bind(gl,4,maps.soil);
    if(ashiRebound)bind(gl,11,optional.ashi);
    if(strawRebound)bind(gl,5,maps.straw);
    if(forestRebound)bind(gl,3,maps.forest);
  }
  function grow(view,layer,cast){
    const option=layer===5&&light.hakone?"hakone":(layer===2||layer===4)&&light.bamboo;
    const hedge=option?shrubs.get(option):null;
    const freeze=foliage===lab.foliage&&layer!==1;
    const branching=!cast&&light.canopy&&(layer===1||layer===2);
    const fine=branching&&light.canopyFine,taper=fine&&light.taper,trim=fine&&light.trim;
    const crowns=crownSets[trim?3:taper?2:+fine];
    const cut=layer===2&&option==="sprays"&&light.branchcut?cuts:null;
    const name=(cast?-layer:layer)+(cut?"cut":"")+(hedge?option:"")+(freeze?"trial":"")+(trim?"trim":taper?"taper":fine?"canopyFine":branching?"canopy":"");
    if(!layers.has(name))layers.set(name,makeBins(ranges,hedge?.holds,freeze,trim?driveTrimIndex:fine?canopyFineIndex:branching?canopyIndex:null,trim,hedge?.ridgeRows,cut));
    const plants=layers.get(name);
    let tiles=layer===7?light.hollow:layer===6?light.crest:layer===5?light.sections:layer===2&&light.benchPlants?light.benchPlants:stream.active[layer];
    if(layer===2&&!cast&&light.returnTrees)tiles=distant.tiles(view.eye,tiles);
    const count=plants.gather(view,tiles,cast,light.trees,light.pose,light.seasonRows,layer===2&&light.matGap);
    if(!count)return;
    set(gl,foliage,view,light,cast);
    gl.uniform1i(foliage.u.featherMode,layer===2?light.feather:0);
    gl.uniform1i(foliage.u.coverMode,layer===2&&!cast?light.cover:0);
    bindSeason(gl,foliage.p,light.autumn&&!cast);
    gl.uniform1i(foliage.u.atlasEdges,+(light.atlasEdges&&!cast));
    gl.uniform1i(foliage.u.cardEdges,+(light.cardEdges&&!cast));
    gl.uniform1i(foliage.u.meadowSoft,+light.meadowSoft);
    gl.uniform1i(foliage.u.meadowStudy,+(light.meadow&&!cast&&(layer===2||layer===4||layer===5)));
    bindWind(gl,foliage.p,layer===1||layer>=5?null:light.wind,cast);
    gl.uniform1i(foliage.u.aa,+aa);
    if(aa&&!cast)gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    let material=null;
    for(const [i,b] of plants.bins.entries()){
      if(!b.count)continue;
      const extraHedge=i>=99,treeOverride=i>=81&&!extraHedge;
      const binding=extraHedge?i-63:treeOverride?51+(i-81)%6*3+Math.floor((i-81)/6):i>=75?i-39:i;
      const source=materials[binding];
      if(source!==material){
        bind(gl,8,light.botany?botany.colour(source):source.color);
        bind(gl,9,source.normal);bind(gl,10,source.spec);
        material=source;
      }
      const detailed=binding>=speciesFirst*3;
      bind(gl,7,treeOverride&&fine?fineWoodland:detailed?woodland:leaves);
      gl.uniform1i(foliage.u.sward,+(i<24||i>=36&&!detailed));
      gl.uniform1i(foliage.u.natural,+detailed);
      if(treeOverride){
        crowns[i-81]??=upload(gl,trim?canopyTrim(Math.floor(binding/3),binding%3):(taper?canopyTaper:fine?canopyFine:canopy)(binding/3));
        report.branches=(report.branches||0)+b.count;
      }
      const draw=extraHedge?hedge.alternate[i-99]:treeOverride?crowns[i-81]:i>=75?hedge.shapes[i-75]:shapes[i];
      report.triangles+=draw(b,report);report.calls++;
      if(!cast){
        const k=layer===4?2:layer>=5?1:layer-1;
        if(layer===7)report.hollow=(report.hollow||0)+b.count;
        if(layer===6)report.crests=(report.crests||0)+b.count;
        if(layer===5)report.additions=(report.additions||0)+b.count;
        report.lods[k][binding%3]+=b.count;
        report.plants[k]+=b.count;
        report.strata[k][detailed?(binding>=69?1:2):binding>=42?0:i>=36?1:i>=30?2:i>=27?1:0]+=b.count;
      }
    }
    if(!cast&&layer===2&&light.tufts&&matShapes){
      const tuftDraw=pairedTufts[light.roll?2:+light.fineTufts]??=(light.roll?rollStudy:tuftStudy)(matShapes,lod.map(group=>group[0]),
        mesh=>upload(gl,mesh),light.fineTufts);
      gl.uniform1i(foliage.u.sward,1);
      gl.uniform1i(foliage.u.natural,0);
      gl.uniform1i(foliage.u.fineBlades,1);
      gl.uniform1i(foliage.u.tuftStudy,1);
      tuftDraw(view,plants,report,light.pose);
      gl.uniform1i(foliage.u.tuftStudy,0);
      gl.uniform1i(foliage.u.fineBlades,0);
    }else if(!cast&&layer===2&&light.blades&&skirtModel){
      tuft??=upload(gl,bladeTuft(skirtModel));
      const strands=plants.strands??={count:0,data:new Float32Array(0),version:0};
      if(strands.key!==light.pose){
        nearTufts(view,plants.bins,strands);
        strands.key=light.pose;
      }
      if(strands.count){
        gl.uniform1i(foliage.u.sward,1);gl.uniform1i(foliage.u.natural,0);
        gl.uniform1i(foliage.u.fineBlades,1);
        report.triangles+=tuft(strands,report);report.calls++;
        gl.uniform1i(foliage.u.fineBlades,0);
        report.tufts=strands.count;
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
    const key=stream.stats.version+"/"+light.trees;
    const kinds=light.reference?[0]:mode==="split"?[0,1]:mode==="after"?[1]:[0];
    const solar=light.solar;
    for(const index of kinds){
      const target=shadow[index];
      const proposed=index===1||light.reference;
      light.solar=index===1?solar:null;
      const id=[key,scene===lab.scene,mode==="bare"?"bare":proposed?light.habitat?"study":"full":"base",
        light.solar?.key??light.center.join("/"),index===1?light.bamboo:"",index===1&&light.branchcut,index===1&&light.matGap,
          index===1?windKey(light.wind):"",!!light.sections,light.hakone,light.plinth,light.toe,light.stone,light.rubble,light.ledge,light.terrace,light.feather===2].join("/");
      if(target.key===id)continue;
      gl.bindFramebuffer(gl.FRAMEBUFFER,target.fb);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      paint(view,true);
      if(mode!=="bare"){
        grow(view,1,true);
        if(proposed){
          grow(view,2,true);
          if(light.habitat)grow(view,4,true);
          if(light.sections)grow(view,5,true);
        }
      }
      target.key=id;
      report.maps++;
    }
    light.solar=solar;
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    bind(gl,1,shadow[0].tex);bind(gl,2,shadow[light.reference?0:1].tex);
  }
  function experiment(s){
    return !!(s.ink||s.threshold||s.landmark||s.brush||s.soilface||s.wetGrain||s.autumnVista||s.hollow||s.wire||s.shoulder2||s.shoulder||s.autumn||s.autumnZones||s.atlasEdges||s.cover||s.cardEdges||s.second||s.stand||s.meadow||s.mikuni||s.soil||s.radiance||s.wind||s.leaf||s.sun||s.relief||s.litter||s.verge||s.water||s.distance||s.blades||s.tufts||s.feather||s.understory||s.bamboo||s.broad||s.edge||s.sprays||s.ridgeHedge||s.clouds||s.bank||s.shelf||s.weather||s.cutface||s.foliage||s.asphalt||s.flank);
  }
  function reflection(state,cycle){
    if(!state.mirror)return 0;
    if(state.weather==="shower"&&state.cycle)return cycle?.mirror??0;
    return state.weather==="damp"?.55:state.weather==="shower"?.82:0;
  }
  function pass(state,clip=null,reference=false){
    const width=canvas.width,height=canvas.height;
    const view=viewpoint(path,state,width/height);
    const evidence=!!state.filter;
    const habitat=showHabitat(state)&&!!meta.habitat;
    stream.update(view.eye,evidence,habitat||!!clip&&!!state.habitat);
    const wipe=Math.round(width*(state.mode==="after"?0:state.mode==="split"?state.split*.01:1));
    if(state.trees&&!woodland)prepareWoodland();
    const pose=[...view.eye,...view.forward,view.tx,view.ty,state.trees,stream.stats.version].join("/");
    light={enabled:available&&state.shadows,center:view.eye.map(x=>Math.round(x/6)*6),wipe,air:!!state.air,trees:!!state.trees,habitat,pose,woodland:!!state.woods};
    const proposed=!!meta.proposal&&["split","after"].includes(state.mode);
    ({scene,foliage,sky}=proposed&&!reference&&experiment(state)?lab:original);
    light.reference=reference;
    light.sections=proposed&&!reference&&state.sectors?additions.at(view.eye):null;
    light.hollow=proposed&&!reference&&state.hollow?hollow.at(view.eye):null;
    light.crest=proposed&&!reference&&state.crest?crest.at(view.eye):null;
    light.hakone=!!light.sections&&!!state.hakone;
    light.plinth=proposed&&!reference&&!!state.plinth;
    light.returnTrees=proposed&&!reference&&!!state.returnTrees;
    light.terrace=proposed&&!reference&&!!state.terrace;
    light.ledge=proposed&&!reference&&!!state.ledge&&!light.terrace;
    // Plant bins and tuft/strand buffers can outlive a stationary comparison.
    if(light.ledge)light.pose+="/ledge";
    if(light.terrace)light.pose+="/terrace";
    if(light.returnTrees)light.pose+="/return";
    const shelf=light.terrace?terrace:light.ledge?ledge:null;
    light.benchPlants=shelf?shelf.plants(stream.active[2]):null;
    light.rubble=proposed&&!reference&&!!state.rubble&&!shelf;
    light.stone=proposed&&!reference&&!!state.stone&&!light.rubble&&!shelf;
    light.toe=proposed&&!reference&&!!state.toe;
    light.terrain=light.toe?toe.replace(stream.active[0]):light.plinth?wall.replace(stream.active[0]):stream.active[0];
    if(light.stone)light.terrain=stone.replace(light.terrain);
    if(light.rubble)light.terrain=rubble.replace(light.terrain);
    if(shelf)light.terrain=shelf.replace(light.terrain);
    const selected=state.horizonCache?surround:state.horizon4?curtain:state.horizon3?guarded:state.horizon2?masked:whole;
    if(far!==selected){far.update(null);far=selected;}
    const horizonEnabled=!!(state.horizon||state.horizon2||state.horizon3||state.horizon4||state.horizonCache);
    light.horizon=proposed&&!reference&&horizonEnabled;
    light.ink=proposed&&!reference&&!!(state.ink&&ink.texture);
    light.rim=proposed&&!reference&&!!state.rim;
    if(horizonEnabled)far.update(stream.origin,view.guide,stream.active[0],view);
    else far.update(null);
    light.wind=proposed&&!reference?windFrame(state.phase??0,state.wind??0):null;
    light.leaf=proposed&&!reference&&!!state.leaf;
    light.distance=proposed&&!reference&&!!state.distance;
    light.soil=proposed&&!reference&&!!state.soil;
    light.reliefFine=!!state.reliefFine;
    light.reliefJoin=!!state.reliefJoin;
    light.reliefMap=state.reliefEdge?reliefEdge:relief;
    light.litterFine=!!state.litterFine;
    light.relief=proposed&&!reference&&!!state.relief;
    light.litter=proposed&&!reference&&state.fields&&!!state.litter;
    light.verge=proposed&&!reference&&!!state.verge;
    light.water=proposed&&!reference&&!!state.water;
    light.lake=light.water&&!!state.lake;
    light.bank=proposed&&!reference&&!!state.bank;
    light.shelf=proposed&&!reference&&!!state.shelf;
    light.weather=proposed&&!reference?weatherCode(state.weather):0;
    const wetRoad=proposed&&!reference&&["shower","damp"].includes(state.weather);
    light.wetGrain=!!state.wetGrain&&wetRoad;
    light.wetAprons=!!state.wetAprons&&wetRoad;
    light.runoff=!!state.runoff&&wetRoad;
    if(light.runoff)drainage.attach(light.terrain);
    light.cycle=light.weather===3&&state.cycle?
      (state.front?frontFrame(state.phase??0,state.wind??0,view.eye):cycleFrame(state.phase??0,state.wind??0)):null;
    light.cutface=proposed&&!reference&&!!state.cutface&&!!state.fields;
    light.foliage=proposed&&!reference&&!!state.foliage;
    light.small=light.cutface&&!!state.small;
    light.grain=light.cutface&&!!(state.grain||light.small);
    light.tips=light.foliage&&!!state.tips;
    light.asphalt=proposed&&!reference&&!!state.asphalt;
    light.flank=proposed&&!reference&&!!state.flank;
    light.round=light.flank&&!!state.round;
    light.course=light.asphalt&&!!state.course;
    if(light.course)course.attach(light.terrain);
    light.aggregate=light.asphalt&&!!state.aggregate;
    light.canopy=proposed&&!reference&&state.trees&&!!state.canopy;
    light.canopyFine=light.canopy&&!!state.canopyFine;
    light.taper=light.canopyFine&&!!state.taper;
    light.trim=light.canopyFine&&!!state.trim;
    if(light.canopyFine&&!fineWoodland)fineWoodland=treeAtlas(canopyAtlas);
    light.feather=proposed&&!reference?(state.feather||0):0;
    light.understory=proposed&&!reference&&!!state.understory;
    light.wetTips=light.understory&&!!state.wetTips;
    light.matGap=proposed&&!reference&&!!state.matGap;
    if(light.matGap)light.pose+="/mat-gap";
    light.tufts=proposed&&!reference&&!!state.tufts;
    light.fineTufts=light.tufts&&!!state.fineTufts;
    light.roll=light.fineTufts&&!!state.roll;
    light.blades=proposed&&!reference&&!!state.blades;
    light.branchcut=proposed&&!reference&&state.sprays&&!!state.branchcut&&!!cuts;
    light.bamboo=proposed&&!reference?(state.sprays?"sprays":state.ridgeHedge?"ridgeHedge":state.edge?"edge":state.broad?"broad":state.bamboo?"bamboo":""):"";
    light.solar=proposed&&!reference?solarFrame(view.eye,state.sun,SIDE):null;
    light.sunAxis=light.solar?.basis.slice(6)??originalSun;
    light.mist=state.valley&&light.weather===2?mistFrame(view.eye,light.sunAxis,state.phase??0,state.wind??0):null;
    light.veil=state.veil&&state.front?veilFrame(light.cycle,view.eye,light.sunAxis):null;
    light.cloudLight=proposed&&!reference&&state.cloudLight&&state.clouds
      ?clouds.frame(view.eye,light.sunAxis,state,light.cycle):null;
    light.fields=proposed&&!!state.fields;
    light.paving=proposed&&!!state.paving;
    light.threshold=light.paving&&!reference&&!!state.threshold;
    light.mikuni=proposed&&!reference&&!!state.mikuni;
    light.wire=proposed&&!reference&&!!state.wire;
    light.shoulder=proposed&&!reference&&(state.shoulder2?shoulder2:state.shoulder?shoulder:null);
    light.second=proposed&&!reference&&!!state.second;
    light.stand=proposed&&!reference&&!!state.stand;
    light.meadow=proposed&&!reference&&!!state.meadow;
    light.cover=proposed&&!reference?state.cover||0:0;
    light.seasonRows=proposed&&!reference&&state.autumnZones?autumnMap:null;
    light.landmark=proposed&&!reference&&!!(state.landmark&&landmark.texture);
    light.footing=light.landmark&&!!state.footing;
    light.glass=light.landmark&&!!state.glass;
    light.gain=light.landmark&&!!state.gain;
    light.brush=proposed&&!reference&&!!state.brush;
    light.soilface=proposed&&!reference&&!!state.soilface;
    light.autumnVista=!!(light.seasonRows&&state.autumnVista&&autumnVista.texture);
    light.autumn=proposed&&!reference&&!!(state.autumn||light.seasonRows);
    light.atlasEdges=proposed&&!reference&&!!state.atlasEdges;
    light.cardEdges=proposed&&!reference&&!!state.cardEdges;
    light.meadowSoft=light.meadow&&!!state.meadowSoft;
    light.mikuniChip=!!state.mikuniChip;
    light.botany=!!state.botany;
    light.nearRidge=proposed&&!!state.ridge&&optional.ridge==="on";
    if(state.woods)optional.project(light,stream,state.mode);
    report={calls:0,maps:0,uploads:0,blocked:stream.blocked||far.blocked,triangles:0,plants:[0,0],lods:[[0,0,0],[0,0,0]],strata:[[0,0,0],[0,0,0]],
      guide:view.guide,lighting:light.enabled,resident:stream.stats.resident+staticBytes+whole.resident+masked.resident+guarded.resident+curtain.resident+surround.resident+additions.resident+hollow.resident+crest.resident+(distant?.resident||0),
      transferred:stream.stats.transferred+staticBytes+whole.transferred+masked.transferred+guarded.transferred+curtain.transferred+surround.transferred,pending:stream.pending+far.pending};
    if(habitat){report.plants.push(0);report.lods.push([0,0,0]);report.strata.push([0,0,0]);}
    if(!light.enabled){bind(gl,1,dummy.tex);bind(gl,2,dummy.tex);}
    castSun(view,state.mode);
    gl.viewport(0,0,width,height);
    if(clip){
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(clip[0],0,clip[1],height);
    }
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.bindVertexArray(null);
    set(gl,sky,view,light,false);gl.disable(gl.DEPTH_TEST);
    if(sky===lab.sky){clouds.apply(state,maps.rock);daylight.apply(state);}
    gl.drawArrays(gl.TRIANGLES,0,3);gl.enable(gl.DEPTH_TEST);
    report.calls++;
    if(light.wire)wire.begin(view,width,height);
    paint(view,false);
    report.resident+=clouds.resident+course.resident+ink.resident+rim.bytes+threshold.resident+landmark.resident+autumnVista.resident+(autumnMap?52761:0)+daylight.resident+drainage.resident+litterResident+mikuniResident+relief.resident+reliefEdge.resident+stand.resident+second.resident;
    report.resident+=1398100*cutface.filter(Boolean).length;
    if(state.mode!=="bare"){
      grow(view,1,false);
      if(wipe<width){
        if(!clip){
          gl.enable(gl.SCISSOR_TEST);
          gl.scissor(wipe,0,width-wipe,height);
        }
        grow(view,2,false);
        if(habitat)grow(view,4,false);
        if(light.sections)grow(view,5,false);
        if(light.crest)grow(view,6,false);
        if(light.hollow)grow(view,7,false);
        if(!clip)gl.disable(gl.SCISSOR_TEST);
      }
    }
    if(light.wire)wire.draw(report,shader=>{
      set(gl,shader??scene,view,light,false);
      bind(gl,0,maps[31]);
    });
    report.resident+=wire.resident+shoulder.resident+shoulder2.resident;
    report.transferred+=wire.transferred;
    const strength=reflection(state,light.cycle);
    const falling=proposed&&!reference&&state.rain&&state.weather==="shower";
    const reflectable=proposed&&!reference&&!!strength;
    let reflected=false;
    const reflectOnce=impact=>{
      reflected=true;
      mirror??=createMirror(gl);
      mirror.draw(view,light.terrain,report,{strength,runoff:light.runoff,wetGrain:light.wetGrain,edges:!!state.filmEdges,impact});
    };
    const drops=falling&&reflectable&&state.impacts;
    if(reflectable&&!drops)reflectOnce(null);
    if(falling){
      const previous=state.driving?viewpoint(path,{...state,m:Math.max(0,state.m-state.speed/3.6*rainExposure)},width/height):view;
      rain??=createRain(gl);
      rain.draw(view,light.terrain,report,{phase:state.phase??0,wind:state.wind??0,
        strength:light.cycle?.rain??1,previous,onShelter:drops?reflectOnce:null,version:stream.stats.version+"/"+light.plinth+"/"+light.toe+"/"+light.stone+"/"+light.rubble+"/"+light.ledge+"/"+light.terrace});
    }
    // A dry phase or unavailable shelter still keeps any residual film.
    if(reflectable&&!reflected)reflectOnce(null);
    report.resident+=mirror?.resident||0;
    report.resident+=rain?.resident||0;
    if(evidence){
      marks??=overlay(gl);
      marks(view,stream.active[3],state,report);
    }
    if(clip)gl.disable(gl.SCISSOR_TEST);
    gl.bindVertexArray(null);
    return report;
  }
  function draw(state){
    if(state.mode!=="split"||(state.ref!=="v9"&&!experiment(state)&&!state.horizon&&!state.horizon2&&!state.horizon3&&!state.horizon4&&!state.horizonCache&&!state.rim&&!state.sectors&&!state.crest&&!state.stone&&!state.rubble&&!state.ledge&&!state.terrace&&!state.returnTrees&&!state.canopy&&!state.toe&&!state.plinth))return pass(state);
    // Both halves share one selection of cells, camera and plant bins.
    // Each side needs its own complete shadow map before screen clipping.
    const cut=Math.round(canvas.width*state.split*.01);
    const variant={...state,mode:"after"};
    if(cut===0)return pass(variant);
    const same=state.ref==="v9",left=same?variant:{...state,mode:"before"};
    if(cut===canvas.width)return pass(left,null,same);
    // Reflections must sample the entire wet frame. Clip the dry draw last.
    const wet=state.weather==="shower"&&(state.mirror||state.rain)||state.weather==="damp"&&state.mirror;
    const first=wet?pass(variant):pass(left,[0,cut],same);
    const second=wet?pass(left,[0,cut],same):pass(variant,[cut,canvas.width-cut]);
    const [result,old]=wet?[first,second]:[second,first];
    for(const key of ["triangles","calls","uploads","maps"])result[key]+=old[key];
    return result;
  }
  const loads={landmark:landmark.load,autumnVista:autumnVista.load,wire:wire.load,shoulder:shoulder.load,shoulder2:shoulder2.load,autumn:()=>0,autumnZones:loadAutumn,stand:stand.load,second:second.load,runoff:drainage.load,woods:optional.load,fields:field,paving:stations.load,threshold:threshold.load,mikuni:mikuni.load,botany:botany.load,verge:verge.load,clouds:clouds.load,
    hakone:loadHakone,plinth:wall.load,toe:toe.load,relief:relief.load,reliefEdge:reliefEdge.load,litter:litter.load,stone:stone.load,rubble:rubble.load,ledge:ledge.load,terrace:terrace.load,returnTrees:distant?.load,hollow:hollow.load,crest:crest.load,
    bamboo:()=>shrubLoad("bamboo"),broad:()=>shrubLoad("broad"),edge:()=>shrubLoad("edge"),ridgeHedge:()=>shrubLoad("ridgeHedge"),sprays:()=>shrubLoad("sprays"),horizon:whole.load,horizon2:masked.load,horizon3:guarded.load,horizon4:curtain.load,horizonCache:surround.load,rim:rim.load,ink:ink.load,course:course.load,branchcut:loadCuts,sectors:additions.load};
  async function loadStudy(key,state){
    const bytes=await loads[key](key==="clouds"?state.sun:state.ridge);
    if(key==="clouds"||key==="course"||key==="ink"||key==="rim"||key==="threshold"||key==="landmark"||key==="autumnVista"||key==="hollow"||key==="shoulder"||key==="shoulder2"||key==="autumnZones"||key==="relief"||key==="reliefEdge"||key==="runoff"||key==="second"||key==="stand")stream.stats.transferred+=bytes;
    else if(key==="mikuni"){stream.stats.transferred+=bytes;mikuniResident=896*1280;}
    else if(key==="litter"){stream.stats.transferred+=bytes;litterResident=litterBytes;}
    else if(key!=="sectors")staticBytes+=bytes;
    else stream.stats.transferred+=bytes;
    return optional.ridge;
  }
  return {draw,path,stream,gl,aa,available,loadStudy,dispose(){try{clouds.dispose();ink.dispose();rim.dispose();}finally{wire.dispose();}}};
}
