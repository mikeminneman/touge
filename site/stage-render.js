import {camera, unpack} from "./stage-model.mjs";
import {groundCover} from "./cover-proxy.mjs";

const vertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 tex;
uniform vec3 eye, forward, right, up;
uniform vec2 focal;
uniform float markerScale;
uniform highp int material;
out vec2 uv;
out vec3 n, point;
void main() {
  vec3 local = pos;
  if (material==6) local.xy-=tex*(1.-markerScale);
  vec3 p = local - eye;
  float z = dot(p,forward);
  // Reversed depth, near plane 12 cm and no far clip.
  gl_Position = vec4(vec2(dot(p,right),dot(p,up))*focal,0.24-z,z);
  point=local; uv=tex; n=normal;
}`;

const fragment = `#version 300 es
precision highp float;
in vec2 uv;
in vec3 n, point;
uniform vec3 eye, tint;
uniform sampler2D image;
uniform sampler2D asphalt;
uniform float asphaltFrom;
uniform bool mapped, amber, shaded;
uniform sampler2D shadows;
uniform vec3 footprint;
uniform highp int material;
uniform vec4 grade;
uniform float earlierPaint;
#ifdef VERGE
uniform sampler2D roots;
uniform vec3 rootBounds;
uniform int study;
uniform int planting;
uniform float wipe;
#endif
out vec4 pixel;

float random2(vec2 p) {
  vec3 a = fract(vec3(p.xyx)*vec3(.1031,.11369,.13787));
  a += dot(a,a.yzx+19.19);
  return fract((a.x+a.y)*a.z);
}
float noise(vec2 p) {
  vec2 i=floor(p), f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(random2(i),random2(i+vec2(1,0)),f.x),
             mix(random2(i+vec2(0,1)),random2(i+vec2(1)),f.x),f.y);
}
void main(){
  vec3 normal=normalize(n);
  if (material==5 && !gl_FrontFacing) normal=-normal;
  float dist = length(point-eye);
  float sun = max(dot(normal,normalize(vec3(-.41,-.54,.73))),0.);
  float light=.68+.43*sun;
  vec3 rgb=mapped ? texture(image,uv).rgb : tint;
  vec2 p=point.xy+point.z*vec2(.19,.28);
  if (material==0) { // Prepared vista. The experimental grade is isolated to this layer.
    float w=smoothstep(90.,450.,dist);
    float y=dot(rgb,vec3(.2126,.7152,.0722));
    // Preserve detail in shadowed hollows and reserve the coolest tint for distant slopes.
    w*=smoothstep(.08,.25,y);
    vec3 neutral=vec3(y)*mix(vec3(.97,1.,1.02),vec3(.84,.97,1.13),smoothstep(450.,2300.,dist));
    // Shift distant sky-lit slopes toward muted violet at nearly constant display luma.
    float veil=grade.w*smoothstep(250.,1900.,dist);
    vec3 violet=vec3(.235,-.093,.23)*veil*y;
    rgb=mix(rgb,(mix(neutral,rgb,grade.y)+violet)*grade.x,w);
    light=.79+.34*sun;
#ifdef VERGE
    if (study==1) { pixel=vec4(rgb,1.); return; }
    if (study==2) { pixel=vec4(vec3(.75*light),1.); return; }
#endif
  } else if(material==1){ // Tarmac and the survey ground use preview finishes.
    float grit=.5*noise(p*41.)+.35*noise(p*4.)+.15*noise(p*.5);
    rgb=vec3(.249,.241,.257)+.105*(grit-.5);
    vec2 xy=point.xy*.5, dx=dFdx(xy), dy=dFdy(xy);
    if (gl_FragCoord.x >= asphaltFrom) {
      rgb=textureGrad(asphalt,xy,dx,dy).rgb
        +.035*(noise(point.xy*.33)-.5)+.018*(noise(point.xy*2.1)-.5);
    }
  } else if(material==2) {
    float rough=noise(p*.14)*.47+noise(p*1.75)*.28+noise(p*18.)*.25;
    float bank=1.-smoothstep(.54,.86,abs(normal.z)+.18*(rough-.5));
    rgb=mix(vec3(.34,.35,.197),vec3(.31,.26,.235),bank);
    rgb+=.23*(rough-.52)+.065*(noise(p*34.)-.5);
#ifdef VERGE
    // Contact darkening on the surveyed bank only, independent of tree shade.
    vec2 tc=(point.xy-rootBounds.xy)/rootBounds.z;
    vec2 occlusion=texture(roots,tc).rg;
    if (planting>0 && gl_FragCoord.x>=wipe && all(greaterThan(tc,vec2(0.))) && all(lessThan(tc,vec2(1.))))
      light*=1.-.51*(planting==1 ? occlusion.r : occlusion.g);
#endif
  } else if(material==3) {
    if (amber && uv.x>.5) rgb=vec3(.94,.63,.19);
    rgb*=.92+.12*noise(p*32.);
  } else if(material==9) {
    if (gl_FragCoord.x < earlierPaint) {
      rgb=vec3(246.,244.,222.)/255.;
      rgb*=.92+.12*noise(p*32.);
    }
  } else if(material==4 || material==7) {
#ifdef VERGE
    if(material==7 && planting==2 && gl_FragCoord.x>=wipe) discard;
#endif
    float density=noise(p*5.)*.48+noise(p*14.)*.52;
    float facing=abs(dot(normal,normalize(eye-point)));
    if (density < .45-.34*facing) discard;
    rgb*=.64+.66*density+.23*noise(p*.7);
  }
  if (shaded && (material==1 || material==2 || material==3 || material==8 || material==9)) {
    vec2 tc=(point.xy-footprint.xy)/footprint.z;
    if (all(greaterThan(tc,vec2(0.))) && all(lessThan(tc,vec2(1.))))
      light*=1.-.38*texture(shadows,tc).r;
  }
  rgb*=light;
  // Mild aerial perspective, with a shadow floor and lower contrast in the distance.
  float fog=1.-exp(-.000095*dist);
  if (material==0) fog=1.-exp(-.000095*dist*grade.z);
  vec3 air=vec3(.58,.674,.765);
  if(material==0) air+=grade.w*vec3(.105,-.038,.065);
  rgb=mix(rgb,air,min(.865,fog));
  pixel=vec4(rgb,1.);
}`;

export function compileScene(gl, vertex, fragment) {
  const program=gl.createProgram();
  for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
    const s=gl.createShader(type);
    gl.shaderSource(s,source); gl.compileShader(s);
    if (!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program,s);
    gl.deleteShader(s);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  return program;
}

// A deterministic canopy proxy only. No host tree geometry or assets.
export function trees(rows) {
  const wood=[], leaf=[], woodFaces=[], leafFaces=[];
  let seed=819;
  const rnd=()=> (seed = Math.imul(seed,1664525)+1013904223 >>> 0)/4294967296;
  function lobe(points,faces,x,y,z,r,h,steps,levels) {
    const start=points.length/8;
    for (let j=0;j<=levels;j++) {
      const v=Math.PI*(j/levels-.5), w=Math.cos(v), nz=Math.sin(v);
      for(let i=0;i<steps;i++) {
        const angle=2*Math.PI*i/steps;
        const nx=w*Math.cos(angle), ny=w*Math.sin(angle);
        const scale=levels>2 ? .79+.39*rnd() : 1;
        points.push(x+r*nx*scale,y+r*ny*scale,z+h*nz,nx,ny,nz,0,0);
        const a=start+j*steps+i,b=start+j*steps+(i+1)%steps;
        if(j<levels) faces.push(a,b,a+steps,b,b+steps,a+steps);
      }
    }
  }
  for(const [x,y,z,h,r] of rows) {
    lobe(wood,woodFaces,x,y,z+h*.28,.055*r,h*.5,6,2);
    lobe(leaf,leafFaces,x,y,z+h*.73,.73*r,h*.27,8,5);
    for(let j=0;j<5;j++) {
      const a=j*1.257+rnd()*.7;
      lobe(leaf,leafFaces,x+.48*r*Math.cos(a),y+.48*r*Math.sin(a),z+h*(.47+.33*rnd()),r*(.4+.19*rnd()),h*.19,7,4);
    }
  }
  return [[wood,woodFaces,"#534840"],[leaf,leafFaces,"#364c32"]].map(([p,f,color])=>({
    spec:{kind:"tree",color,name:p===leaf?"canopy":"trunks"}, points:new Float32Array(p),faces:new Uint32Array(f)
  }));
}

// This registered group is appended at export. Toggle its draw range without
// reseeding, reuploading or changing any of the earlier stand-ins.
export function minamiCount(index) {
  const count=index.build?.minami_trees;
  if (count===undefined && index.minami===undefined) return 0;
  if (count!==16 || index.minami?.count!==count || !Array.isArray(index.trees) ||
      index.trees.length<=count || index.trees.length!==index.build.trees)
    throw Error("The hillside tree count does not match this preview.");
  return count;
}

export function beforeStand(indices,total,stand) {
  if (!Number.isSafeInteger(indices) || indices<=0 || !Number.isSafeInteger(total) ||
      !Number.isSafeInteger(stand) || stand<0 || total<=stand || indices%(total*3)!==0)
    throw Error("Expected a fixed triangle count per tree.");
  return indices/total*(total-stand);
}

// Plan-view ambient shadow under tree estimates. Preview lighting only.
function canopyShade(gl,rows,uniforms,texture){
  const size=1024, data=new Uint8Array(size*size);
  const xs=rows.map(r=>r[0]),ys=rows.map(r=>r[1]);
  const x0=rows.length?Math.min(...xs)-30:0, y0=rows.length?Math.min(...ys)-30:0;
  const span=Math.max(60,Math.max(...xs)-x0+30,Math.max(...ys)-y0+30);
  const scale=size/span;
  for(const [x,y,,h,r] of rows){
    const cx=(x+.1*h-x0)*scale, cy=(y+.13*h-y0)*scale, radius=1.5*r*scale;
    for(let i=Math.max(0,Math.floor(cx-radius));i<=Math.min(size-1,cx+radius);i++)
      for(let j=Math.max(0,Math.floor(cy-radius));j<=Math.min(size-1,cy+radius);j++){
        const w=1-((i-cx)**2+(j-cy)**2)/(radius*radius);
        if (w>0) data[j*size+i]=Math.max(data[j*size+i],Math.round(255*w));
      }
  }
  gl.activeTexture(gl.TEXTURE1);
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,size,size,0,gl.RED,gl.UNSIGNED_BYTE,data);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.uniform1i(uniforms.shadows,1);
  gl.uniform3f(uniforms.footprint,x0,y0,span);
  gl.activeTexture(gl.TEXTURE0);
}

// The immutable mesh on disk is shared with the white-colour control. Only
// the two white layers receive plan coordinates in the local upload buffer.
export function liningLayer(index,spec,points) {
  const review=index.lining_review;
  if (!review || !review.layers.includes(spec.name)) return spec;
  if (review.schema!==1 || !["paint","touge_approach_paint"].includes(spec.name) ||
      spec.kind!=="paint" || spec.texture || review.texture!=="touge_white.png" ||
      !review.source_sha256 || review.source_sha256!==index.white_finish?.texture_sha256 ||
      review.planes.length!==3 || !review.planes.every(p=>p.length===2 && p.every(Number.isFinite)))
    throw Error("Invalid white paint review");
  const [[a,b],[c,d],[u,v]]=review.planes;
  for(let i=0;i<points.length;i+=8) {
    const x=points[i], y=points[i+1];
    points[i+6]=a*x+c*y+u;
    points[i+7]=b*x+d*y+v;
  }
  return {...spec,texture:review.texture,pigment:true};
}

// The baseline apron stays on both sides. Only the new Hakone floor
// needs its original grass limited to the archive side of the comparison.
export function drawPavedGround(gl,material,road,{count,paved,wing=0},division,w,h) {
  const end=count-paved;
  gl.drawElements(gl.TRIANGLES,division<w ? end-wing : end,gl.UNSIGNED_INT,0);
  if (wing && division>0 && division<w) {
    gl.enable(gl.SCISSOR_TEST);
    gl.scissor(0,0,division,h);
    gl.drawElements(gl.TRIANGLES,wing,gl.UNSIGNED_INT,4*(end-wing));
    gl.disable(gl.SCISSOR_TEST);
  }
  gl.uniform1i(material,road);
  gl.drawElements(gl.TRIANGLES,paved,gl.UNSIGNED_INT,4*end);
}

export async function stageRenderer(canvas, index, dir, update, {treeTrials=[],surfaceStudy=null,forest=null,tolls=null,civil=null}={}) {
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true,premultipliedAlpha:true});
  if(!gl) throw Error("WebGL 2 unavailable. Open this page in a browser with hardware acceleration.");
  const program=compileScene(gl,vertex,index.verge ?
    fragment.replace("#version 300 es","#version 300 es\n#define VERGE") : fragment);
  const loc=key=>gl.getUniformLocation(program,key), batches=[], images=new Map();
  const paintBoundary=loc("earlierPaint");
  const asphaltBoundary=loc("asphaltFrom");
  const study=index.verge && {mode:loc("study"),plants:loc("planting"),split:loc("wipe")};
  if (study) {
    gl.uniform1i(loc("roots"),2);
    gl.uniform3fv(loc("rootBounds"),index.verge.extent);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D,index.verge.contact);
    gl.activeTexture(gl.TEXTURE0);
  }
  const anisotropic=gl.getExtension("EXT_texture_filter_anisotropic");
  const uniforms=Object.fromEntries(["eye","forward","up","right","focal","grade","tint","mapped","material","markerScale","amber","shaded","shadows","footprint"].map(k=>[k,loc(k)]));
  function asset(name,folder=dir) {
    if (!/^[a-z\d_-]+\.(bin|png)$/i.test(name)) throw Error("Unexpected preview filename");
    return folder+name;
  }
  async function texture(file, folder=dir) {
    if (images.has(file)) return images.get(file);
    const img=new Image();
    img.src=asset(file,folder); await img.decode();
    const t=uploadImage(img);
    images.set(file,t);
    return t;
  }
  function uploadImage(img) {
    const t=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
    gl.generateMipmap(gl.TEXTURE_2D);
    if (anisotropic) gl.texParameterf(gl.TEXTURE_2D,anisotropic.TEXTURE_MAX_ANISOTROPY_EXT,
      Math.min(4,gl.getParameter(anisotropic.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    return t;
  }
  async function upload({spec,points,faces}, trial=null) {
    const vao=gl.createVertexArray();
    gl.bindVertexArray(vao);
    function send(type,data) {
      gl.bindBuffer(type,gl.createBuffer());
      gl.bufferData(type,data,gl.STATIC_DRAW);
    }
    send(gl.ARRAY_BUFFER,points);
    send(gl.ELEMENT_ARRAY_BUFFER,faces);
    for (const [i,n,offset] of [[0,3,0],[1,3,12],[2,2,24]]) {
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i,n,gl.FLOAT,false,32,offset);
    }
    const color=spec.color||"#f2f2ee";
    batches.push({white:spec.pigment===true,kind:spec.kind,name:spec.name,vao,count:faces.length,trial,
      rgb:[1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255),
      texture:spec.texture?await texture(spec.texture):null});
  }
  const placeholder=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,placeholder);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
  // The registered pair shares a basename. Never look the earlier image up
  // through the normal texture map or it would alias the current one.
  let oldGrove;
  for(const spec of index.meshes) {
    update("Loading "+spec.kind+" · "+(batches.length+1)+" / "+index.meshes.length);
    const r=await fetch(asset(spec.file));
    if (!r.ok) throw Error("Missing local mesh · "+spec.kind);
    const bytes=await r.arrayBuffer();
    if (civil) await civil.verify(spec,bytes);
    if (forest && spec.name==="touge_grove") {
      await forest.verify(bytes);
      oldGrove=uploadImage(forest.images[0]);
      images.set(spec.texture,uploadImage(forest.images[1]));
    }
    const mesh=unpack(bytes,spec);
    const plaza=tolls && spec.name==="ground";
    if (plaza) mesh.faces=await tolls.apply(bytes,mesh.faces,civil?.wing);
    // The white lining review writes UVs into the local vertex buffer.
    // Match the archive before that in-memory adjustment.
    const faces=surfaceStudy && await surfaceStudy.substitute(spec,bytes,mesh.faces);
    const layer=liningLayer(index,spec,mesh.points);
    await upload({spec:layer,...mesh});
    if (civil?.replace.has(spec.name)) batches.at(-1).civil=false;
    if (plaza) {
      batches.at(-1).paved=3*tolls.count;
      batches.at(-1).wing=3*(civil?.wing?.length??0);
    }
    if (faces) {
      batches.at(-1).proposal=false;
      await upload({spec:layer,points:mesh.points,faces});
      batches.at(-1).proposal=true;
    }
    if (surfaceStudy?.paving) {
      for (const patch of surfaceStudy.paving(spec,mesh)) {
        await upload(patch);
        Object.assign(batches.at(-1),{proposal:true,flush:true,paving:patch.variant});
      }
    }
  }
  if (surfaceStudy) {
    await upload(surfaceStudy.added);
    batches.at(-1).proposal=true;
    batches.at(-1).flush=true;
  }
  if (civil) {
    update("Loading road study");
    const {asphalt,meshes}=civil.study;
    const surf=await civil.image(asphalt.texture,asphalt.sha256);
    gl.activeTexture(gl.TEXTURE3);
    uploadImage(surf);
    gl.uniform1i(loc("asphalt"),3);
    gl.activeTexture(gl.TEXTURE0);
    surf.close();
    for (const spec of meshes) {
      const mesh=unpack(await civil.bytes(spec.file,spec.sha256),spec);
      if (spec.texture && !images.has(spec.texture)) {
        const img=await civil.image(spec.texture,spec.texture_sha256);
        images.set(spec.texture,uploadImage(img));
        img.close();
      }
      await upload({spec:liningLayer(index,spec,mesh.points),...mesh});
      batches.at(-1).civil=true;
      if (civil.wing && spec.name.startsWith("hakone_wing_")) batches.at(-1).wingPatch=true;
    }
  }
  const stand=minamiCount(index);
  if (index.trees?.length) for (const group of trees(index.trees)) {
    await upload(group);
    if (stand) batches.at(-1).beforeStand=beforeStand(group.faces.length,index.trees.length,stand);
  }
  if (index.cover?.length) for (const group of groundCover(index.cover)) await upload(group);
  // Independent seeds keep the existing stand and its preview shadows fixed.
  for (const [id,rows] of treeTrials.entries()) {
    for (const group of trees(rows)) await upload(group,id);
  }
  const shadowTexture=gl.createTexture();
  let hidden=false;
  canopyShade(gl,index.trees||[],uniforms,shadowTexture);
  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.GEQUAL); gl.clearDepth(0);
  const types={vista:0,road:1,ground:2,paint:3,tree:4,vermilion:8};
  function draw(settings) {
    const rect=canvas.getBoundingClientRect();
    if(!rect.width || !rect.height) return;
    const ratio=Math.min(devicePixelRatio, 1800/rect.width, 1060/rect.height);
    const [w,h]=settings.outputSize ?? [Math.round(rect.width*ratio),Math.round(rect.height*ratio)];
    if(w!==canvas.width||h!==canvas.height) {canvas.width=w;canvas.height=h;}
    gl.viewport(0,0,w,h); gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    if (study) {
      gl.useProgram(program);
      gl.uniform1i(study.mode,settings.study??0);
      gl.uniform1i(study.plants,settings.planting??0);
      gl.uniform1f(study.split,(settings.split??0)*w);
    }
    const pose=camera(index.path,settings.distance,settings);
    for(const [key,axis] of Object.entries(pose)) gl.uniform3fv(uniforms[key],axis);
    const f=1/Math.tan(settings.fov*Math.PI/360);
    gl.uniform2f(uniforms.focal,f,f*w/h);
    gl.uniform4fv(uniforms.grade,settings.grade);
    gl.uniform1f(uniforms.markerScale,settings.markerScale ?? (settings.slim ? .36 : 1));
    gl.uniform1f(paintBoundary,w*(settings.paintSplit??0));
    const division=civil ? Math.round(w*(settings.civilSplit??0)) : w;
    gl.uniform1f(asphaltBoundary,division);
    gl.uniform1i(uniforms.amber,+settings.amber);
    gl.uniform1i(uniforms.shaded,+settings.trees);
    if (stand && hidden!==!!settings.hideMinami) {
      hidden=!!settings.hideMinami;
      const rows=hidden ? index.trees.slice(0,-stand) : index.trees;
      canopyShade(gl,rows,uniforms,shadowTexture);
    }
    for (const b of batches) {
      if (b.civil===true && division===w || b.civil===false && division===0) continue;
      if (b.wingPatch && !(tolls && settings.pavedTolls)) continue;
      if (b.paving && (b.paving==="base" ? !["material","strict","clip"].includes(settings.paving) : b.paving!==settings.paving)) continue;
      if (b.proposal!==undefined && b.proposal!==!!settings.proposal) continue;
      if (b.trial!==null && (settings.trial!==b.trial || settings.split>=1)) continue;
      if (!settings.trees && (b.kind==="tree" || b.name==="touge_grove") || !settings.rail && (b.kind==="rail" || b.name==="touge_side_post")) continue;
      if (study && settings.planting===2 && !settings.split && b.name==="canopy") continue;
      gl.uniform3fv(uniforms.tint,b.rgb);
      gl.uniform1i(uniforms.mapped,+!!b.texture);
      gl.uniform1i(uniforms.material,b.white?9:b.name==="markers"?6:b.name==="canopy"?7:types[b.kind]??5);
      const file=settings.overrides?.[b.name];
      if (file && !images.has(file)) throw Error("Missing comparison texture");
      gl.bindTexture(gl.TEXTURE_2D,file ? images.get(file) : b.texture||placeholder);
      if (b.kind==="paint" || b.flush) {
        gl.enable(gl.POLYGON_OFFSET_FILL);
        gl.polygonOffset(1,2);
      } else gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindVertexArray(b.vao);
      if (b.trial!==null) {
        const x=Math.round((settings.split??0)*w);
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(x,0,w-x,h);
      }
      const count=hidden ? b.beforeStand??b.count : b.count;
      if (b.civil!==undefined) {
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(b.civil ? division : 0,0,b.civil ? w-division : division,h);
      }
      const swipe=oldGrove && b.name==="touge_grove";
      if (swipe) {
        const x=Math.round(settings.forestSplit*w);
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(0,0,x,h);
        gl.bindTexture(gl.TEXTURE_2D,oldGrove);
        gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,0);
        gl.scissor(x,0,w-x,h);
        gl.bindTexture(gl.TEXTURE_2D,b.texture);
      }
      if (settings.pavedTolls && b.paved) drawPavedGround(gl,uniforms.material,types.road,b,division,w,h);
      else gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,0);
      if (swipe || b.trial!==null || b.civil!==undefined) gl.disable(gl.SCISSOR_TEST);
    }
  }
  // Optional A/B review. The normal stage never requests alternate assets.
  draw.preload = async (files,folder=dir) => {
    for (const file of new Set(files)) await texture(file,folder);
  };
  if(study) draw.replaceRegion=(file,[x,y,w,h],rgba)=>{
    if(!images.has(file)||rgba.length!==4*w*h) throw Error("Invalid comparison texture region");
    gl.bindTexture(gl.TEXTURE_2D,images.get(file));
    gl.texSubImage2D(gl.TEXTURE_2D,0,x,y,w,h,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
    gl.generateMipmap(gl.TEXTURE_2D);
  };
  draw.fullScene = {
    calls: batches.length,
    canopyTriangles: (batches.find(b=>b.name==="canopy")?.count??0)/3,
    triangles: batches.reduce((n,b)=>n+b.count/3,0),
    antialias: gl.getContextAttributes().antialias,
    anisotropy: anisotropic ? Math.min(4,gl.getParameter(anisotropic.MAX_TEXTURE_MAX_ANISOTROPY_EXT)) : 1,
  };
  return draw;
}
