// Local, read-only V9 browser QA. Every page request is fulfilled from the checkout or refused.
import {createHash,randomBytes} from "node:crypto";
import {createServer} from "node:http";
import {appendFileSync,existsSync,mkdirSync,readFileSync,readdirSync,realpathSync,writeFileSync} from "node:fs";
import {createRequire} from "node:module";
import {homedir} from "node:os";
import {dirname,join,resolve,relative,isAbsolute,sep,extname} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {crc32,deflateSync} from "node:zlib";
import {poses,query,timing,difference,visibility,lanes,compareProbes,tallyProbes} from "../site/sky-compare-model.mjs";
import {viewState} from "../site/growth-model.mjs";

const root=resolve(dirname(fileURLToPath(import.meta.url)),".."),site=join(root,"site");
const lab=join(root,".work","skyline","lab"),base=join(lab,"compare");
const data="/generated/projects/skyline/growth/";
const pins={
  "index.json":"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
  "botany.json":"a375502ddd24afbb181cc99e7618f28e691b19d39038e74a2e739a48846ef1d9",
  "hardstanding.json":"ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521",
  "ridge.json":"126d1ded56f89251639deb9a5ed9beaa8f5512d051e769bdb0113c49e42d88be",
  "surface.json":"816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87",
  "woods.json":"9b0fd3972577cd19ee0ff38c547345e932381856d0ff17b9b071e92477763c77"
};
const studies=new Set(["lab-verge.json","lab-bamboo.json","lab-broad.json","lab-edge.json","lab-cloud.json","lab-july-cloud.json","lab-horizon.json","lab-horizon-v2.json","lab-horizon-v3.json","lab-horizon-v4.json","lab-mikuni.json","lab-runoff.json","lab-stand.json","lab-second.json","lab-autumn.json","lab-autumn-vista.json","lab-landmark.json","lab-threshold.json","lab-rim.json","lab-ink.json","lab-course.json","lab-branchcut.json","lab-shoulder.json","lab-shoulder2.json","lab-wire.json","lab-hollow.json","lab-ridge-hedge.json","lab-sectors.json","lab-crest.json","lab-stone.json","lab-rubble.json","lab-bench.json","lab-terrace.json","lab-return.json","lab-toe.json","lab-relief.json","lab-relief-edge.json","lab-litter.json","lab-plinth.json","lab-hakone.json"]);
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const check=(ok,what)=>{if(!ok)throw Error(what);};
const types={".mjs":"text/javascript",".js":"text/javascript",".html":"text/html",".css":"text/css",".json":"application/json"};
const names=/^[a-zA-Z][a-zA-Z0-9_-]*\.m?js$/;
const frozenSha="75725677571535501c905758998b54e57be4fcf36133bbaece270f461aa5ab38";
const viewerFiles=("art-pass-model.mjs art-pass-shaders.mjs art-stream.mjs cover-proxy.mjs fuji-shadow.js "+
  "growth-assets.mjs growth-botany.mjs growth-crown.mjs growth-decisions.mjs growth-model.mjs growth-paving.mjs "+
  "growth-plants.mjs growth-render.mjs growth-shaders.mjs growth-surface.mjs growth-woods.mjs growth.css growth.html "+
  "growth.mjs stage-model.mjs stage-render.js verge-atlas.mjs verge-model.mjs").split(" ");
function snapshot(dir){
  const files=new Map(viewerFiles.map(k=>[k,readFileSync(inside(dir,join(dir,k)))]));
  const digest=sha([...files].map(([key,b])=>key+" "+sha(b.toString("utf8").replaceAll("\r\n","\n"))).join("\n"));
  for(const key of readdirSync(dir)){
    if(/^(sky|growth)-/.test(key)&&names.test(key)&&!files.has(key))files.set(key,readFileSync(inside(dir,join(dir,key))));
  }
  return {files,digest};
}
function inside(parent,path){
  const real=realpathSync(path),rel=relative(realpathSync(parent),real);
  check(rel&&rel!==".."&&!rel.startsWith(".."+sep)&&!isAbsolute(rel),"File outside allowed directory");
  return real;
}
function overrides(path){
  if(!path)return new Map();
  const manifest=inside(lab,resolve(path)),files=JSON.parse(readFileSync(manifest,"utf8"));
  check(files&&typeof files==="object"&&!Array.isArray(files)&&Object.keys(files).length,"Expected a nonempty override map");
  return new Map(Object.entries(files).map(([name,file])=>{
    check(names.test(name)&&typeof file==="string"&&/^[a-zA-Z0-9_./-]+\.m?js$/.test(file)&&!isAbsolute(file),
      "Expected module basename and relative JavaScript file");
    return [name,readFileSync(inside(lab,resolve(dirname(manifest),file)))];
  }));
}
export async function localFiles(source,replacements,cache,record,errors){
  // One ephemeral loopback server per side. Binaries travel directly to Chrome, bypassing
  // Playwright's base64 transport and trace buffers. No request ever falls back to disk broadly.
  const key=randomBytes(24).toString("hex");
  let host;
  const server=createServer((req,res)=>{
    if(req.headers.host!==host||req.method!=="GET"||req.headers["x-sky-preview"]!==key){
      res.writeHead(403).end();return;
    }
    try{
      const url=new URL(req.url,"http://"+host),path=url.pathname;
      check(url.host===host&&url.protocol==="http:"&&!url.username&&!url.password,"Blocked non-local request");
      let bytes,key;
      if(path.startsWith(data)){
        key=path.slice(data.length);
        check(Object.hasOwn(pins,key)||studies.has(key)||/^[a-f0-9]{64}\.(bin|dds)$/.test(key),"Unregistered resource");
        bytes=readFileSync(inside(join(site,data),join(site,path)));
      }else{
        key=path.slice(1);
        check(key==="growth.html"||key==="growth.css"||names.test(key),"Unregistered code resource");
        if(replacements.has(key))bytes=replacements.get(key);
        else{
          if(!cache.has(key))cache.set(key,readFileSync(inside(source,join(source,key))));
          bytes=cache.get(key);
        }
      }
      const digest=sha(bytes);
      if(path.startsWith(data)&&!studies.has(key))check(digest===(pins[key]||key.slice(0,64)),"V9 packet or manifest hash mismatch: "+key);
      check(!record[key]||record[key]===digest,"Input changed during capture");
      record[key]=digest;
      res.writeHead(200,{"Content-Type":types[extname(key)]||"application/octet-stream","Content-Length":bytes.length,
        "Cache-Control":"no-store","Content-Security-Policy":
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-src 'none'; form-action 'none'; base-uri 'none'"});
      res.end(bytes);
    }catch(error){
      errors.push(error.code||error.message);
      res.writeHead(404).end();
    }
  });
  await new Promise((ok,reject)=>server.once("error",reject).listen(0,"127.0.0.1",ok));
  host="127.0.0.1:"+server.address().port;
  return {server,local:"http://"+host,key};
}
async function initialise({expected}){
  const a=window.review=await (await import("./growth.mjs")).ready;
  if(!a)throw Error(document.querySelector("#wait").textContent);
  if(a.meta.id!=="bceeb93f22d4a11d")throw Error("Unregistered V9 pack");
  const nativeKeys=["m","yaw","pitch","height","lateral","fov","mode","trees","air","woods","fields","ridge","paving","botany","habitat","shadows","resolution"];
  const params=new URLSearchParams(location.search);
  for(const [key,value] of Object.entries(expected)){
    if(!nativeKeys.includes(key)&&(!params.has(key)||!(key in a.state)))continue;
    if(a.state[key]!==value)throw Error("V9 setting inactive: "+key);
  }
  if(expected.woods&&expected.ridge&&document.querySelector("#woods-detail").textContent.includes("Showing the original hillside"))throw Error("Ridge layer did not load");
  const {gl}=a.app;
  if(a.state.animate)throw Error("Register a fixed phase for wind");
  if(a.state.shadows&&!a.app.available)throw Error("Requested shadows are unavailable");
  const textures=[...new Set([a.meta.textures,a.meta.hedges.maps,a.meta.mats.maps].flatMap(g=>Object.values(g).map(t=>t.file)))];
  return {id:a.meta.id,mesh:a.meta.mesh,ticket:a.meta.ticket,aa:a.app.aa,textures,
    webgl:gl.getParameter(gl.VERSION),renderer:gl.getParameter(gl.RENDERER),
    unknown:[...params.keys()].filter(k=>!(k in a.state)&&!["shade","width"].includes(k))};
}

// Runs in the renderer process. Screen reads, queries and image encoding are outside the timed draws.
async function capture({pose,count,probes,size}){
  const a=window.review,{gl,path}=a.app;
  const {conversion}=await import("./art-pass-model.mjs"),{camera}=await import("./stage-model.mjs");
  const {viewpoint,length}=await import("./growth-model.mjs"),{compileScene}=await import("./stage-render.js");
  const next=()=>new Promise(requestAnimationFrame);
  const valid=()=>{
    if(gl.isContextLost()||gl.getError()!==gl.NO_ERROR||a.report.pending||a.report.blocked)throw Error("GL or streaming fault");
  };
  const {id,name,...cameraState}=pose;
  Object.assign(a.state,cameraState);
  if(size){
    a.state.resolution=size;
    if((size===2150)!==document.body.classList.contains("expanded"))document.querySelector("#wide").click();
  }
  a.invalidate();
  const start=performance.now();
  for(let i=0;i<800;i++){await next();if(!a.report.pending&&i>=3)break;}
  valid();
  const settle=performance.now()-start;
  const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
  const view=viewpoint(path,a.state,w/h);
  const targets=[];
  for(const {lateral,height} of probes)for(let d=10;d<=55&&pose.m+d<=length;d++){
    const {eye}=camera(path,conversion(path,pose.m+d,4,0),{lateral,height,yaw:0,pitch:0});
    const dot=axis=>axis.reduce((n,i,k)=>n+i*(eye[k]-view.eye[k]),0);
    const depth=dot(view.forward),x=dot(view.right)/(depth*view.tx),y=dot(view.up)/(depth*view.ty);
    targets.push(depth>.12&&Math.abs(x)<.999&&Math.abs(y)<.999?{x,y,depth}:null);
  }
  const vs="#version 300 es\nprecision highp float;uniform vec3 ndc;void main(){gl_Position=vec4(ndc,1.);gl_PointSize=1.;}";
  const fs="#version 300 es\nprecision highp float;out vec4 col;void main(){col=vec4(1.);}";
  const program=compileScene(gl,vs,fs),loc=gl.getUniformLocation(program,"ndc");
  const timer=gl.getExtension("EXT_disjoint_timer_query_webgl2"),queries=[],cpu=[],frames=[],gpu=[];
  function draw(){
    const result=a.app.draw(a.state);
    if(result.pending||result.blocked)throw Error("Packets pending during comparison");
    return result;
  }
  const disjoint=()=>!!timer&&gl.getParameter(timer.GPU_DISJOINT_EXT);
  for(let i=0;i<3;i++){draw();await next();}
  let invalid=disjoint(),last=await next();
  for(let i=0;i<count;i++){
    if(timer){
      queries.push(gl.createQuery());gl.beginQuery(timer.TIME_ELAPSED_EXT,queries.at(-1));
    }
    const t=performance.now();
    draw();
    cpu.push(performance.now()-t);
    if(timer)gl.endQuery(timer.TIME_ELAPSED_EXT);
    const now=await next();
    frames.push(now-last);last=now;invalid=invalid||disjoint();
  }
  let raw,unstable=0,report;
  if(count){
    raw=new Uint8Array(w*h*4);
    const repeat=new Uint8Array(raw.length);
    draw();gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,repeat);
    report=draw();gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,raw);
    const first=new Uint32Array(repeat.buffer),lastImage=new Uint32Array(raw.buffer);
    for(let i=0;i<first.length;i++)if(first[i]!==lastImage[i])unstable++;
  }else report=draw();
  const active=a.app.stream.active.map(layer=>layer.map(p=>p.record.file).sort());
  if(gl.getParameter(gl.DEPTH_FUNC)!==gl.GEQUAL||!gl.isEnabled(gl.DEPTH_TEST)||
     gl.getParameter(gl.FRAMEBUFFER_BINDING)!==null||!gl.getParameter(gl.DEPTH_BITS))throw Error("Missing V9 reversed depth");
  gl.bindVertexArray(null);gl.useProgram(program);gl.colorMask(false,false,false,false);gl.depthMask(false);
  for(const t of targets)if(t){
    t.q=gl.createQuery();gl.uniform3f(loc,t.x,t.y,.24/t.depth-1);
    gl.beginQuery(gl.ANY_SAMPLES_PASSED,t.q);gl.drawArrays(gl.POINTS,0,1);gl.endQuery(gl.ANY_SAMPLES_PASSED);
  }
  gl.colorMask(true,true,true,true);gl.depthMask(true);
  const available=q=>gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE);
  for(let i=0;i<120;i++){
    await next();invalid=invalid||disjoint();
    if(targets.every(t=>!t||available(t.q))&&(invalid||queries.every(available)))break;
  }
  const sight=targets.map(t=>{
    if(!t)return null;
    if(!available(t.q))throw Error("Depth query did not settle");
    const visible=!!gl.getQueryParameter(t.q,gl.QUERY_RESULT);gl.deleteQuery(t.q);return visible;
  });
  for(const q of queries){
    if(!invalid&&available(q))gpu.push(gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6);
    gl.deleteQuery(q);
  }
  gl.useProgram(null);gl.deleteProgram(program);valid();
  if(gl.drawingBufferWidth!==w||gl.drawingBufferHeight!==h)throw Error("Canvas changed during capture");
  if(!count)return {w,h,view,sight,report,active,projection:targets.map(t=>t?[t.x,t.y,t.depth]:null)};
  let chars="";
  for(let i=0;i<raw.length;i+=32768)chars+=String.fromCharCode(...raw.subarray(i,i+32768));
  return {w,h,view,report,settle,cpu,frames,gpu:gpu.length===count?gpu:[],sight,unstable,active,raw:btoa(chars)};
}

function png(w,h,rgba){
  const word=n=>{const data=Buffer.alloc(4);data.writeUInt32BE(n);return data;};
  const chunk=(key,data)=>{
    const bytes=Buffer.concat([Buffer.from(key),data]);return Buffer.concat([word(data.length),bytes,word(crc32(bytes))]);
  };
  const stride=w*4,scan=Buffer.alloc((stride+1)*h);
  // Lossless PNG Sub filter. Keep alpha independent from the display-page background.
  for(let y=0;y<h;y++){
    const at=y*stride,off=y*(stride+1);
    scan[off]=1;
    for(let k=0;k<stride;k++)scan[off+1+k]=rgba[at+k]-(k<4?0:rgba[at+k-4]);
  }
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),
    chunk("IHDR",Buffer.concat([word(w),word(h),Buffer.from([8,6,0,0,0])])),
    chunk("IDAT",deflateSync(scan,{level:2})),chunk("IEND",Buffer.alloc(0))]);
}

async function shoot(browser,run,side,dest,source,replace,cache){
  const entry=run[side],record=entry.resources={},errors=[];
  const context=await browser.newContext({viewport:{width:run.width,height:run.width>1400?1490:780},
    deviceScaleFactor:1,serviceWorkers:"block",acceptDownloads:false});
  const {server,local,key}=await localFiles(source,replace,cache,record,errors);
  try{
    await context.setExtraHTTPHeaders({"X-Sky-Preview":key});
    await context.route(url=>url.origin!==local,route=>{errors.push("Blocked non-local request");return route.abort("blockedbyclient");});
    await context.routeWebSocket("**/*",socket=>socket.close());
    const page=await context.newPage();
    page.on("pageerror",error=>errors.push(error.message.slice(0,240)));
    page.on("console",message=>{if(message.type()==="error")errors.push(message.text().slice(0,240));});
    page.on("requestfailed",request=>errors.push("Request failed: "+request.failure()?.errorText));
    const safe=()=>check(!errors.length,errors.slice(0,3).join(" / "));
    const params=new URLSearchParams(entry.query);
    for(const k of ["m","pitch","yaw"])params.set(k,run.poses[0][k]);
    if(run.width>1400)params.set("width",run.sights?982:2150);
    await page.goto(local+"/growth.html?"+params);
    safe();
    entry.engine=await page.evaluate(initialise,{expected:viewState(params,true,true)});
    safe();
    for(const pose of run.poses){
      const {id,name,m,yaw,pitch,height,lateral,fov}=pose;
      // Send only the camera, never the raw reference buffer through Playwright.
      const camera={id,name,m,yaw,pitch,height,lateral,fov};
      if(run.sights){
        pose[side]={};
        for(const size of [982,2150]){
          const result=await page.evaluate(capture,{pose:camera,count:0,probes:lanes,size});
          safe();
          const {active,w,h,...meta}=result;
          check(w===size&&h===(size===982?552:1209),"Unregistered sight size "+w+"×"+h);
          const layers=active.map(layer=>sha(layer.join("\n")));
          pose[side][size]={w,h,...meta,layers};
        }
        console.log(side,pose.m,"m / both resolutions checked");
        continue;
      }
      const result=await page.evaluate(capture,{pose:camera,count:run.samples,probes:[lanes[0]],size:run.width>1400?2150:undefined});
      safe();
      const {raw,w,h,active,...meta}=result;
      meta.layers=active.map(layer=>({count:layer.length,sha256:sha(layer.join("\n"))}));
      check(w>=300&&h>=160&&w<=2560&&h<=1600,"Unexpected capture dimensions");
      const bytes=Buffer.from(raw,"base64"),rgba=Buffer.alloc(w*h*4);
      check(rgba.length===bytes.length,"Truncated screenshot");
      for(let y=0;y<h;y++)bytes.copy(rgba,y*w*4,(h-1-y)*w*4,(h-y)*w*4);
      const file=side+"-"+pose.id+".png";
      writeFileSync(join(dest,file),png(w,h,rgba));
      pose[side]={...meta,w,h,file,hash:sha(rgba),timing:{raf:timing(meta.frames),cpu:timing(meta.cpu),gpu:timing(meta.gpu)}};
      if(side==="reference")pose.raw=rgba;
      else{
        const ref=pose.reference,r=ref.report,b=meta.report;
        check(ref.w===w&&ref.h===h&&JSON.stringify(ref.view)===JSON.stringify(meta.view),"Camera or buffer mismatch");
        const {mask,metrics}=difference(pose.raw,rgba,w,h,run.threshold);
        delete pose.raw;
        pose.mask="change-"+pose.id+".png";
        writeFileSync(join(dest,pose.mask),png(w,h,mask));
        const changed=["triangles","plants","lods","strata"].filter(k=>JSON.stringify(r[k])!==JSON.stringify(b[k]));
        const probes=visibility(ref.sight,meta.sight),flags=[],faults=[];
        if(ref.unstable||meta.unstable)faults.push("Unstable repeated draw");
        if(ref.layers[0].sha256!==meta.layers[0].sha256)faults.push("Terrain packet set changed");
        if(ref.layers[1].sha256!==meta.layers[1].sha256)faults.push("4.201 plant packet set changed");
        if(ref.layers[2].sha256!==meta.layers[2].sha256)faults.push("V9 plant packet set changed");
        if(ref.layers[4].sha256!==meta.layers[4].sha256)changed.push("habitat packets");
        if(changed.length&&!run.allowGeometry)faults.push("Submitted geometry changed");
        if(metrics.stats.some(s=>s.blank))faults.push("Blank or clipped frame");
        if(metrics.stats.some(s=>s.magenta>10))flags.push("Check magenta pixels");
        if(probes.lost.length)flags.push("Low target lost at "+probes.lost[0]+" m");
        if(!probes.eligible)flags.push("No visible probe positions in view");
        if(run.identical&&metrics.exact)faults.push("Unexpected RGB difference");
        Object.assign(pose,{changed,probes,flags,faults,metrics});
      }
      console.log(side,pose.id,pose.name,w+"x"+h,"p95",pose[side].timing.raf.p95.toFixed(2),"ms",
        ...(side==="variant"?[pose.metrics.changed+" changed",...pose.flags,...pose.faults]:[]));
    }
    safe();
    for(const key of replace.keys())check(record[key],"Override not requested: "+key);
    check(entry.engine.textures.length===40&&entry.engine.textures.every(key=>Object.hasOwn(record,key)),"Missing registered texture");
    entry.overrides=Object.fromEntries([...replace].map(([key,bytes])=>[key,sha(bytes)]));
    entry.source_sha256=sha(Object.keys(record).filter(k=>names.test(k)||/\.(html|css)$/.test(k))
      .sort().map(k=>k+" "+record[k]).join("\n"));
  }catch(error){throw Error(side+" failed: "+[...errors.slice(0,2),error.message].join(" / "));}
  finally{
    server.close();server.closeAllConnections();
    await context.close();
  }
}

const help="node scripts/sky_compare.mjs --name NAME [--reference 'air=1'] [--variant 'air=0']\n"+
  "  [--poses 7,10,12 | stations | bends | all] [--samples 12] [--threshold 8] [--wide]\n"+
  "  [--overrides FILE] [--reference-overrides FILE] [--base-variant] [--current-reference]\n"+
  "  [--allow-geometry] [--identical] [--preflight] [--sights [--archive-check]]";
function options(){
  const strings=["name","reference","variant","poses","samples","threshold","overrides","reference-overrides"];
  const bools=["help","base-variant","current-reference","wide","allow-geometry","identical","preflight","sights","archive-check"];
  const {values:v}=parseArgs({options:Object.fromEntries([...strings,...bools].map(k=>[k,{type:strings.includes(k)?"string":"boolean"}]))});
  if(v.help){console.log(help);return;}
  check((v.preflight&&!v.name)||(/^[a-z0-9][a-z0-9_-]{0,52}$/.test(v.name||"")&&!/^(con|prn|aux|nul|com\d|lpt\d)$/.test(v.name)),"Choose a fresh lowercase --name\n"+help);
  const count=+(v.samples??12),threshold=+(v.threshold??8);
  check(Number.isInteger(count)&&count>=2&&count<=240&&Number.isInteger(threshold)&&threshold>=1&&threshold<=255,"Samples 2–240, threshold 1–255");
  const side=(q,base)=>({query:query(q),source:base?"V9":"current"});
  check(v.sights||!v["archive-check"],"--archive-check requires --sights");
  check(!v.sights||[v.poses,v.samples,v.threshold,v.wide].every(x=>x===undefined),"--sights fixes cameras and resolutions and excludes draw benchmarking");
  const selected=poses(v.sights?"18,20,19,23,21,22":v.poses);
  return {v,run:{schema:1,name:v.name,time:new Date().toISOString(),poses:selected,samples:v.sights?0:count,threshold,
    width:(v.wide||v.sights)?2200:1050,sights:!!v.sights,allowGeometry:!!v["allow-geometry"],identical:!!v.identical,
    reference:side(v.reference,!v["current-reference"]),variant:side(v.variant,v["base-variant"])}};
}

async function main(){
  const settings=options();if(!settings)return;
  const {run,v}=settings;
  inside(root,site);
  if(existsSync(lab))inside(root,lab);
  inside(site,join(site,data));
  const frozen=existsSync(join(lab,"base","growth.html"))?inside(lab,join(lab,"base")):site;
  const sourceA=v["current-reference"]?site:frozen,sourceB=v["base-variant"]?frozen:site;
  const a=snapshot(sourceA),b=sourceA===sourceB?a:snapshot(sourceB);
  if(!v["current-reference"])check(a.digest===frozenSha,"Restore the recorded V9 viewer under lab/base or opt into --current-reference");
  if(v["base-variant"])check(b.digest===frozenSha,"Restore the recorded V9 viewer under lab/base");
  run.reference.snapshot=a.digest;run.variant.snapshot=b.digest;
  const ref=overrides(v["reference-overrides"]),trial=overrides(v.overrides);
  if(v["archive-check"])for(const size of [982,2150]){
    const rows=archiveRows(size);
    check(rows.length===6&&rows.every((p,i)=>p.m===run.poses[i].m&&p.targets.length===276),"Incomplete V9 sight archive");
    if(v.preflight){
      const measurements=rows.flatMap(p=>{
        const values=mode=>p.targets.map(t=>t.status?null:!!t[mode]);
        return compareProbes(values("strict"),values("study")).each;
      });
      console.log(size,"archive losses by range",tallyProbes(measurements).map(t=>t.lost));
    }
  }
  if(v.preflight){
    const folder=inside(site,join(site,data));
    for(const [name,expected] of Object.entries(pins)){
      const bytes=readFileSync(inside(folder,join(folder,name)));
      check(sha(bytes)===expected,"Stale V9 manifest: "+name);
    }
    const meta=JSON.parse(readFileSync(join(folder,"index.json")));
    const dds=new Set([meta.textures,meta.hedges.maps,meta.mats.maps].flatMap(g=>Object.values(g).map(t=>t.file)));
    for(const name of dds)check(sha(readFileSync(inside(folder,join(folder,name))))===name.slice(0,64),"Stale DDS");
    console.log(run.reference.source,a.digest,"vs",run.variant.source,b.digest);
    console.log("Checked",Object.keys(pins).length,"manifests,",dds.size,"textures,",ref.size+trial.size,"overrides");
    console.log(run.poses.map(p=>p.name).join(" / "));
    return;
  }
  const require=createRequire(import.meta.url);
  let playwright;
  try{playwright=require("playwright");}
  catch{playwright=require(join(homedir(),".cache","codex-runtimes","codex-primary-runtime","dependencies","node","node_modules","playwright"));}
  const dest=join(base,run.name);
  for(const part of [join(root,".work"),join(root,".work","skyline"),lab,base]){
    if(!existsSync(part))mkdirSync(part);
    inside(root,part);
  }
  check(!existsSync(dest),"Choose a new label. Old reviews are immutable.");
  mkdirSync(dest);
  const browser=await playwright.chromium.launch({channel:"chrome",headless:true,
    args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist","--disable-background-networking",
      "--disable-background-timer-throttling","--disable-renderer-backgrounding"]});
  try{
    run.version=browser.version();
    await shoot(browser,run,"reference",dest,sourceA,ref,a.files);
    await shoot(browser,run,"variant",dest,sourceB,trial,b.files);
  }finally{await browser.close();}
  run.warnings=[];
  for(const side of ["reference","variant"]){
    const unknown=run[side].engine.unknown;
    if(unknown.length)run.warnings.push(side+" URL parameters need effect review: "+unknown.join(", "));
  }
  if(run.sights){writeSights(dest,run,v["archive-check"]);return;}
  if(!run.poses.some(p=>p.metrics.changed)&&!run.identical)run.warnings.push("No changes above threshold at these cameras");

  for(const side of ["reference","variant"]){
    const entry=run[side];
    entry.summary=Object.fromEntries(["frames","cpu","gpu"].map(k=>[k,timing(run.poses.flatMap(p=>p[side][k]))]));
  }
  const faults=run.poses.flatMap(p=>p.faults);
  run.status=faults.length?"failed":run.warnings.length||run.poses.some(p=>p.flags.length)?"review":"captured";
  writeFileSync(join(dest,"report.json"),JSON.stringify(run,null,2));
  writeGallery(run,dest);
  console.log(run.status,relative(root,join(dest,"index.html")),...run.warnings);
  if(faults.length)process.exitCode=2;
}



const archiveSHA={
  982:"5f4b736f99c69cf69e08a117e2fd4bffab4d14b062fb0758ea4f057578a1c3e8",
  2150:"ad35154f87cbe536390b2e340a6d15a3bdafdb5c319aa7e27c8a76bc95881e88"
};
function archiveRows(size){
  const file=join(root,".work","skyline","growth-view",size===982?"sight-v9":"sight-v9-hi","sights.json");
  const bytes=readFileSync(inside(root,file));
  check(sha(bytes)===archiveSHA[size],"Archived V9 targets changed");
  return JSON.parse(bytes);
}
function archiveMatch(rows,pose,frame,queryString){
  const params=new URLSearchParams(queryString),mode=params.get("mode");
  const layer=mode==="bare"?"bare":mode==="before"?"control":params.get("habitat")==="thickets"?"study":"strict";
  const row=rows.find(r=>r.m===pose.m);
  check(row?.w===frame.w&&row.h===frame.h&&row.targets.length===frame.sight.length,"Unknown V9 archived view");
  const mismatches=[];
  row.targets.forEach((t,j)=>{
    const lane=lanes[Math.floor(j/46)],projected=frame.projection[j];
    check(t.d===10+j%46&&t.lateral===lane.lateral&&t.height===lane.height,"Archived V9 target order differs");
    const expected=t.status?null:!!t[layer];
    check(t.status?projected===null:projected&&[t.x,t.y,t.depth].every((n,k)=>Math.abs(n-projected[k])<1e-8),
      "Archived V9 target projection differs");
    if(frame.sight[j]!==expected)mismatches.push(j);
  });
  return {layer,mismatches};
}

export function writeSights(dest,run,archive){
  const faults=[],summary=[];
  for(const size of [982,2150]){
    const rows=archive?archiveRows(size):null;
    const views=run.poses.map(p=>{
      const ref=p.reference[size],cmp=p.variant[size];
      check(JSON.stringify(ref.view)===JSON.stringify(cmp.view)&&JSON.stringify(ref.projection)===JSON.stringify(cmp.projection),
        "Camera or target projection changed");
      check(ref.layers.slice(0,3).join()===cmp.layers.slice(0,3).join(),"Established geometry packets changed");
      const changed=["triangles","plants","lods","strata"].filter(k=>JSON.stringify(ref.report[k])!==JSON.stringify(cmp.report[k]));
      if(cmp.layers[4]!==ref.layers[4])changed.push("habitat packets");
      if(changed.length&&!run.allowGeometry)faults.push(p.m+" m / "+size+" px / changed geometry counts or packets");
      const result=compareProbes(ref.sight,cmp.sight);
      if(run.identical&&result.totals.some(t=>t.lost||t.gained))faults.push(p.m+" m / "+size+" px / unexpected visibility delta");
      const view={m:p.m,name:p.name,changed,...result};
      if(rows){
        view.archivedReference=archiveMatch(rows,p,ref,run.reference.query);
        view.archivedVariant=archiveMatch(rows,p,cmp,run.variant.query);
        if(view.archivedReference.mismatches.length)faults.push(p.m+" m / "+size+" px / archived reference changed");
      }
      return view;
    });
    const all=tallyProbes(views.flatMap(v=>v.each)),height=run.poses[0].reference[size].h;
    summary.push({size,height,views,all,...(archive?{archive_sha256:archiveSHA[size]}:{})});
    for(const b of all)console.log(size+"×"+height,b.from+"–"+b.to+" m",b.eligible,"in view,",b.lost,"lost,",b.gained,"gained");
  }
  run.faults=faults;
  run.status=faults.length?"failed":run.warnings?.length||summary.some(s=>s.all.some(t=>t.lost))?"review":"captured";
  writeFileSync(join(dest,"sights.json"),JSON.stringify({summary,faults},null,2));
  writeFileSync(join(dest,"report.json"),JSON.stringify({...run,summary},null,2));
  writeFileSync(join(dest,"index.html"),sightPage(run,summary));
  console.log(run.status,relative(root,join(dest,"index.html")),...faults);
  if(faults.length)process.exitCode=2;
}

function sightPage(run,summary){
  const escape=x=>String(x).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
  const row=(label,b)=>`<tr><th>${escape(label)}</th><td>${b.from}–${b.to}</td><td>${b.eligible}</td><td>${b.outside}</td>
    <td>${b.refMisses}</td><td>${b.variantMisses}</td><td class="${b.lost?"loss":""}">${b.lost}</td><td>${b.gained}</td></tr>`;
  const views=summary.map(({size,height,views,all})=>`<section><h2>${size} × ${height}</h2>
    <div><table><thead><tr><th>Camera · m</th><th>Range · m</th><th>In view</th><th>Outside</th><th>Ref missed</th><th>Variant missed</th><th>Lost</th><th>Gained</th></tr></thead>
    <tbody>${views.map(p=>p.totals.map((b,i)=>row(i?"":p.m,b)).join("")).join("")}</tbody>
    <tfoot>${all.map(b=>row("All 6",b)).join("")}</tfoot></table></div>
    ${views.map(p=>`<details><summary>${p.m} m · ${escape(p.name)}</summary>
      <p>${p.archivedReference?"Differences vs registered V9 targets, matched by mode and planting choice · reference "+p.archivedReference.mismatches.length+" / variant "+p.archivedVariant.mismatches.length+".":""}</p>
      <div><table><thead><tr><th>Lane offset · m</th><th>Height · m</th><th>Range · m</th><th>Lost · m</th><th>Gained · m</th><th>Outside · m</th></tr></thead><tbody>
      ${p.each.map(t=>t.ranges.map(b=>`<tr><th>${t.lateral}</th><td>${t.height}</td><td>${b.from}–${b.to}</td>
        <td class="${b.lost.length?"loss":""}">${b.lost.join(", ")||"—"}</td><td>${b.gained.join(", ")||"—"}</td><td>${b.outside.join(", ")||"—"}</td></tr>`).join("")).join("")}
      </tbody></table></div></details>`).join("")}</section>`).join("");
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Skyline | Driver targets</title><style>
    body{margin:auto;padding:24px;max-width:970px;background:#101713;color:#e8f1e6;font:16px/1.46 system-ui,sans-serif}
    header,summary,tfoot{color:#dcf694}div{overflow:auto;margin-bottom:12px}summary{cursor:pointer;padding:6px}
    table{width:100%;min-width:680px;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:.92rem}
    td,th{text-align:right;padding:6px}th:first-child{text-align:left}tr:nth-child(odd){background:#26382e}
    thead,tfoot{font-weight:700}code{overflow-wrap:anywhere}.loss{color:#ffbc83;font-weight:700}
    </style><header>TOUGE / SKYLINE / ${escape(run.name)} / ${run.status}</header><h1>Driver sightlines</h1>
    <p>Each metre from 10 through 55 m, one target per height at left, centre and right offsets. A missed target is behind rendered depth. Lost means visible only in the reference. Gained means visible only in the variant. Outside the view is counted separately.</p>
    <p>Reference (${run.reference.source}) <code>${escape(run.reference.query)}</code><br>Variant (${run.variant.source}) <code>${escape(run.variant.query)}</code></p>
    <p class="loss">${[...run.faults,...(run.warnings||[])].map(escape).join(" · ")}</p>
    ${views}
    <p>Both resolutions sample the same points. Keep their totals separate. This is a frozen-camera test of the browser depth buffer. Target visibility can change with vegetation movement, transparent materials and sampling near an edge. It cannot establish real-world stopping distance or in-game safety.</p></html>`;
}

export function writeGallery(run,dest){
  // Stream full-resolution PNGs into one portable page. Keep the complete inventory in report.json.
  const [head,tail]=gallery().split("__SKY_PAIR_DATA__");
  const file=join(dest,"index.html");
  const compact=JSON.stringify(run,(k,v)=>["resources","frames","cpu","gpu"].includes(k)&&
    (k==="resources"||Array.isArray(v))?undefined:v).replaceAll("<","\\u003c");
  writeFileSync(file,head+compact.slice(0,-1)+',"images":{');
  let comma="";
  for(const p of run.poses)for(const key of [p.reference.file,p.variant.file,p.mask]){
    appendFileSync(file,comma+JSON.stringify(key)+':"data:image/png;base64,'+readFileSync(join(dest,key)).toString("base64")+'"');
    comma=",";
  }
  appendFileSync(file,"}}"+tail);
}
function gallery(){
  return String.raw`<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Skyline | Visual review</title>
<style>
:root{color-scheme:dark;font:15px/1.48 system-ui,sans-serif;background:#101713;color:#f2f3ea}
body{margin:auto;padding:clamp(12px,2vw,32px);max-width:1250px}
header,.bar,nav{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
header,footer{color:#9eb6aa;letter-spacing:.035em;font-size:.85rem}
b,th{font-weight:650;text-align:left}h1{font-size:clamp(1.3rem,3vw,2rem);margin:9px 0}
button,select{font:inherit;color:inherit;background:#253930;border:1px solid #496155;border-radius:5px;padding:6px 12px;cursor:pointer}
button:hover,select:hover{background:#395744}
input[type=range]{accent-color:#dbf784;flex:1;min-width:110px;height:24px}input{accent-color:#dbf784}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(275px,29%);gap:22px;margin:8px 0 20px}
#photo{position:relative;overflow:hidden;touch-action:pan-y;cursor:ew-resize;background:#1b2421}
#photo img{display:block;width:100%;user-select:none;pointer-events:none}
#photo img+img,#line,#zones{position:absolute;inset:0}
#line{width:2px;box-shadow:0 0 4px #000;background:#fafaf5}
#zones{display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(3,1fr)}
#zones span{border:.5px solid #ffffff4d;padding:6px;line-height:1.2}
#zones small{background:#0b161ae8;padding:3px;border-radius:3px;color:#fff}
[hidden]{display:none!important}p{margin:9px 0}small,footer,.muted{color:#b2c6bb}
aside{border-top:1px solid #426050;padding-top:6px}
table{font-variant-numeric:tabular-nums;width:100%;font-size:.92rem;border-collapse:collapse}
td{text-align:right}td,th{border-bottom:1px solid #304337;padding:5px 0}
strong,summary{color:#dcf694}summary{cursor:pointer}
#flags{color:#ffbc83}#key{margin-top:12px}
code{overflow-wrap:anywhere;color:#d7e6de}
.pair{display:grid;gap:10px;grid-template-columns:repeat(2,minmax(0,1fr))}figure{margin:8px 0}figure img{width:100%}
@media(max-width:570px){.pair{grid-template-columns:1fr}nav>div{display:flex;width:100%;gap:4px}select{min-width:0;width:100%}}
@media(max-width:830px){main{grid-template-columns:1fr}body{font-size:14px}}
</style>
<header><b>TOUGE &nbsp; / &nbsp; SKYLINE &nbsp; / &nbsp; VISUAL REVIEW</b><span id="release"></span></header>
<nav><h1 id="title"></h1><div><button id="prev" aria-label="Previous view">‹</button>
<select id="station" aria-label="Camera"></select> <button id="next" aria-label="Next view">›</button></div></nav>
<main><section>
<div id="photo"><img id="trial" alt="Variant"><img id="control" alt="Reference"><img id="mask" hidden alt="Changed pixels"><div id="line"></div><div id="zones" hidden></div></div>
<div class="bar"><button id="left">Reference</button><input type="range" id="slider" aria-label="Reference width" value="50"><button id="right">Variant</button></div>
<div class="bar"><label><input id="show" type="checkbox"> Change mask</label>
<label><input id="grid" type="checkbox"> Region labels</label><button id="reset">Half split</button></div>
<p id="key" hidden></p><small id="pose"></small>
</section><aside><p id="delta"></p><table id="numbers"></table>
<p id="sight"></p><p id="flags"></p><p class="muted" id="scope"></p>
</aside></main>
<details><summary>Full frames side by side</summary><div class="pair"><figure><figcaption>Reference</figcaption><img id="pairleft" alt="Reference"></figure><figure><figcaption>Variant</figcaption><img id="pairright" alt="Variant"></figure></div></details>
<details open><summary>Matched inputs and timing</summary><div id="settings"></div></details>
<footer><p>Reference on the left. Warm, stationary browser draws only. Frame intervals include refresh pacing. GPU time is omitted when unavailable or disjoint. Small samples make p95 noisy.</p>
<p>Driver check samples one 40 cm high point each metre along the left lane from 10 to 55 m. Offscreen samples are excluded. These observations cannot establish safety or game performance.</p></footer>
<script>
const run=__SKY_PAIR_DATA__;
const by=id=>document.getElementById(id),num=n=>n.toLocaleString("en-US"),pct=n=>(100*n).toFixed(2)+"%";
const rows=run.poses,station=by("station"),slider=by("slider");
by("release").textContent=run.name+" / "+run.status+" / "+rows.length+" views";
for(const [i,p] of rows.entries())station.add(new Option(p.id+" · "+p.name+" · "+pct(p.metrics.changed/p.metrics.n),i));
for(const [label,v] of [["Reference",run.reference],["Variant",run.variant]]){
 const p=document.createElement("p"),code=document.createElement("code");
 code.textContent=v.query;
 p.append(label+" ("+v.source+")  ",code);
 const note=document.createElement("small"),t=v.summary.frames,overrides=Object.keys(v.overrides);
 note.textContent=" · "+t.n+" frame intervals across all cameras · "+t.median.toFixed(2)+" / "+t.p95.toFixed(2)+" ms · "+v.source_sha256.slice(0,8)+(overrides.length?" plus "+overrides.join(", "):"");
 p.append(note);by("settings").append(p);
}
function wipe(n){
 slider.value=n;by("control").style.clipPath="inset(0 "+(100-slider.value)+"% 0 0)";by("line").style.left=slider.value+"%";
}
slider.oninput=()=>wipe(slider.value);
by("left").onclick=()=>wipe(100);by("right").onclick=()=>wipe(0);by("reset").onclick=()=>wipe(50);
const photo=by("photo");
function drag(e){const box=photo.getBoundingClientRect();wipe(Math.round((e.clientX-box.left)/box.width*100));}
photo.onpointerdown=e=>{photo.setPointerCapture(e.pointerId);drag(e);};
photo.onpointermove=e=>{if(photo.hasPointerCapture(e.pointerId))drag(e);};
by("show").onchange=()=>{by("mask").hidden=by("key").hidden=!by("show").checked;};
by("grid").onchange=()=>by("zones").hidden=!by("grid").checked;
function draw(){
 const p=rows[station.selectedIndex],m=p.metrics,ref=p.reference,cmp=p.variant;
 by("pairleft").src=by("control").src=run.images[ref.file];
 by("pairright").src=by("trial").src=run.images[cmp.file];by("mask").src=run.images[p.mask];
 by("title").textContent=p.name+" · "+num(p.m)+" m";
 by("pose").textContent=ref.w+" × "+ref.h+"   /   yaw "+p.yaw+"°   /   pitch "+p.pitch+"°   /   horizontal FOV "+p.fov+"°";
 by("key").textContent="Cyan from "+m.threshold+" and orange from "+Math.max(32,m.threshold*2)+" levels of absolute change in any RGB channel. Labels show affected area in each region.";
 by("zones").replaceChildren();
 m.tiles.forEach((t,j)=>{
  const s=document.createElement("span"),k=document.createElement("small");
  k.textContent="ABC"[j%3]+(1+Math.floor(j/3))+" · "+pct(t.changed/t.n);s.append(k);by("zones").append(s);
 });
 by("delta").textContent=pct(m.changed/m.n)+" of the frame changed by "+m.threshold+"+ levels. "+num(m.exact)+" pixels differ at any level.";
 const table=by("numbers");table.replaceChildren();
 const row=(key,fn)=>{const r=table.insertRow(),h=document.createElement("th");h.textContent=key;r.append(h);for(const s of [ref,cmp])r.insertCell().textContent=fn(s);};
 row("Draw",s=>s===ref?"Ref":"Variant");
 row("Triangles",s=>num(s.report.triangles));
 row("Plants",s=>num(s.report.plants.reduce((n,x)=>n+x,0)));
 row("Calls",s=>num(s.report.calls));
 for(const [label,key] of [["Frame","raf"],["CPU","cpu"],["GPU","gpu"]])row(label+" ms",s=>{
   const t=s.timing[key];return t?t.median.toFixed(2)+" / "+t.p95.toFixed(2):"—";
 });
 by("scope").textContent="Median / p95 of "+run.samples+" draws. "+(p.changed.length?"Changed counts for "+p.changed.join(", ")+".":"Submitted geometry counts match.");
 by("sight").textContent=p.probes.eligible+" driver probes in view. "+p.probes.lost.length+" lost, "+p.probes.gained.length+" gained.";
 by("flags").textContent=[...p.faults,...p.flags,...run.warnings].join(" / ");
}
station.onchange=draw;
function move(direction){station.selectedIndex=(station.selectedIndex+rows.length+direction)%rows.length;draw();}
by("prev").onclick=()=>move(-1);by("next").onclick=()=>move(1);
window.onkeydown=e=>{if(e.target.matches("select,input"))return;if(e.key==="ArrowLeft")move(-1);if(e.key==="ArrowRight")move(1);};
wipe(50);draw();
</script></html>`;
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main().catch(error=>{console.error(error.message);process.exitCode=1;});
}
