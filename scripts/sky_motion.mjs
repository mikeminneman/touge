// Private, local-only moving-driver comparison. No browser starts on import or --plan.
import {createRequire} from "node:module";
import {createHash} from "node:crypto";
import {existsSync,mkdirSync,readFileSync,readdirSync,realpathSync,writeFileSync} from "node:fs";
import {homedir} from "node:os";
import {dirname,join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {deflateRawSync,inflateRawSync} from "node:zlib";
import {localFiles} from "./sky_compare.mjs";
import {clips,scenes,scoreClip,matchingPlants} from "../site/sky-motion-model.mjs";
import {timing} from "../site/sky-compare-model.mjs";

const project=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const site=join(project,"site"),output=join(project,".work","skyline","lab","motion");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const check=(ok,msg)=>{if(!ok)throw Error(msg);};
const fields="name base variant candidate preset section at frames speed fps phase yaw pitch".split(" ");
export function plan(args){
  const {values:v}=parseArgs({args,options:{
    ...Object.fromEntries(fields.map(k=>[k,{type:"string"}])),
    advance:{type:"boolean"},debug:{type:"boolean"},settled:{type:"boolean"},plan:{type:"boolean"}
  }});
  check(!(v.settled&&v.debug),"--settled requires repeat draws. Remove --debug");
  check(/^[a-z][a-z0-9-]{0,31}$/.test(v.name??"")&&!/^(con|prn|aux|nul|com\d|lpt\d)$/.test(v.name),"Choose a short unique --name");
  const cfg={preset:v.preset??"quick",section:v.section,advance:!!v.advance};
  if(v.at!==undefined)cfg.at=v.at.split(",").map(Number);
  for(const k of ["frames","fps","speed","phase","yaw","pitch"])if(k in v){
    check(v[k].trim()!=="","Empty "+k);cfg[k]=Number(v[k]);
  }
  const list=clips(cfg),settings=scenes(v,list[0].poses[0]);
  return {name:v.name,plan:!!v.plan,debug:!!v.debug,settled:!!v.settled,advance:cfg.advance,fps:cfg.fps??30,clips:list,...settings};
}

// Both sides get a fresh page. The renderer, packet hashes and camera plan stay fixed.
// Import in the page so no code or data is fetched from a second origin.
async function initialise(expected){
  const a=window.motionReview=await (await import("./growth.mjs")).ready;
  if(!a||a.meta.id!=="bceeb93f22d4a11d")throw Error("Unregistered V9 scene");
  for(const [key,value] of Object.entries(expected)){
    if(a.state[key]!==value)throw Error("Setting unavailable or changed: "+key);
  }
  if(a.state.animate||a.state.filter||a.state.shadows&&!a.app.available)throw Error("Unexpected renderer fallback");
  if(a.state.woods&&a.state.ridge&&document.querySelector("#woods-detail").textContent.includes("Showing the original hillside"))
    throw Error("Missing ridge layer");
  const {gl}=a.app;
  return {id:a.meta.id,mesh:a.meta.mesh,ticket:a.meta.ticket,aa:a.app.aa,
    renderer:gl.getParameter(gl.RENDERER),api:gl.getParameter(gl.VERSION),
    samples:gl.getParameter(gl.SAMPLES),stencil:gl.getParameter(gl.STENCIL_BITS)};
}

async function recordClip({poses,debug,settled}){
  const {splitMismatch,repeatMismatch,luminance,extendedCrowns}=await import("./sky-motion-model.mjs");
  const {viewpoint}=await import("./growth-model.mjs");
  const a=window.motionReview,{gl,stream,path}=a.app;
  if(a.state.returnTrees&&!a.returnAudit){
    const {returnStudy}=await import("./sky-return.mjs");
    const table=returnStudy(a.meta,63);
    await table.load();
    a.returnAudit=table;
  }
  const next=()=>new Promise(requestAnimationFrame);
  const thumbnail=document.createElement("canvas");
  thumbnail.width=360;thumbnail.height=203;
  const ctx=thumbnail.getContext("2d",{alpha:false});
  const results=[],timer=gl.getExtension("EXT_disjoint_timer_query_webgl2"),queries=[];
  const disjoint=()=>!!timer&&gl.getParameter(timer.GPU_DISJOINT_EXT);
  const valid=()=>{
    if(gl.isContextLost()||gl.getError()!==gl.NO_ERROR||gl.getParameter(gl.FRAMEBUFFER_BINDING))
      throw Error("WebGL or framebuffer fault");
  };
  const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),v=>v.toString(16).padStart(2,"0")).join("");
  const encode=data=>{
    let s="";
    for(let k=0;k<data.length;k+=16384)s+=String.fromCharCode(...data.subarray(k,k+16384));
    return btoa(s);
  };
  Object.assign(a.state,poses[0]);
  a.invalidate();
  const started=performance.now();
  for(let i=0;i<900;i++){
    await next();
    if(i>=2&&!a.report.pending&&!stream.pending&&!a.report.blocked)break;
  }
  const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
  if(w!==982||h<480||h>630||a.report.pending||stream.pending||a.report.blocked)throw Error("Unsettled initial camera or wrong dimensions");
  // Keep every read in one WebGL context. The JPEG always represents the first
  // read, even if one of the repeat draws differs or this is the split pose.
  const source=document.createElement("canvas");
  source.width=w;source.height=h;
  const photo=source.getContext("2d",{alpha:false}),frame=photo.createImageData(w,h);
  function picture(raw){
    for(let y=0;y<h;y++)frame.data.set(raw.subarray(y*w*4,(y+1)*w*4),(h-1-y)*w*4);
    photo.putImageData(frame,0,0);
    ctx.drawImage(source,0,0,thumbnail.width,thumbnail.height);
    return thumbnail.toDataURL("image/jpeg",.81).split(",")[1];
  }
  const trace=({calls,maps,uploads,guide,triangles,plants,lods,tufts,pending,blocked})=>({
    version:stream.stats.version,origin:stream.origin.slice(),calls,maps,uploads,guide,triangles,plants,lods,tufts,pending,blocked});
  function pixels(){
    valid();
    const raw=new Uint8Array(w*h*4);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,raw);
    valid();
    return raw;
  }
  function draw(overrides={}){
    const report=a.app.draw({...a.state,driving:true,...overrides});
    if(report.pending||report.blocked||stream.pending||stream.blocked)throw Error("Unfinished verification frame");
    return report;
  }
  draw();await next();draw();valid();
  const settle=performance.now()-started;
  let bad=disjoint();
  for(let i=0;i<poses.length;i++){
    Object.assign(a.state,poses[i]);
    const state={...a.state,driving:true};
    let info,cpu,retries=0;
    for(;;){
      const q=timer&&gl.createQuery();
      if(q)gl.beginQuery(timer.TIME_ELAPSED_EXT,q);
      const start=performance.now();
      info=a.app.draw(state);
      cpu=performance.now()-start;
      if(q)gl.endQuery(timer.TIME_ELAPSED_EXT);
      valid();
      if(!info.pending&&!info.blocked&&!stream.pending&&!stream.blocked){
        if(q)queries.push(q);
        break;
      }
      if(q)gl.deleteQuery(q);
      if(++retries>=900)throw Error("Streaming did not finish");
      await next();
    }
    const raw=pixels(),initial=trace(info);
    let instability=null,split=null,copy=null,third=null,forensics=null;
    let settledInstability=null,settledSplit=null;
    // No yielding, thumbnails or cross-context resolves between these draws.
    if(!debug){
      const repeated=trace(draw());
      copy=pixels();
      const mismatch=repeatMismatch(raw,copy,w,h);
      instability=mismatch.count;
      // A is the instrumented draw. B and C are identical untimed draws.
      // Compare both pairs independently. A remains the source for the QA images.
      if(instability||settled){
        const extra=trace(draw());
        third=pixels();
        const thirdVsRepeat=repeatMismatch(copy,third,w,h);
        if(settled)settledInstability=thirdVsRepeat.count;
        if(instability||thirdVsRepeat.count){
          const {x,glY}=mismatch.first??thirdVsRepeat.first,k=(glY*w+x)*4;
          forensics={mismatch,thirdAtFirst:Array.from(third.subarray(k,k+4)),
            thirdVsInitial:repeatMismatch(raw,third,w,h),thirdVsRepeat,draws:[initial,repeated,extra]};
        }
      }
    }
    const v=viewpoint(path,state,w/h);
    if(info.guide!==v.guide||w!==gl.drawingBufferWidth||h!==gl.drawingBufferHeight||a.state.animate)
      throw Error("Driver camera changed");
    const files=stream.active.slice(0,3).map(c=>c.map(row=>row.record.file));
    if(!files[0].length||!files.flat().every(s=>/^[a-f0-9]{64}\.bin$/.test(s)))throw Error("Missing active packet IDs");
    if(i===(poses.length-1)/2){
      draw({mode:"split",ref:"v9",split:100});const left=pixels();
      draw({mode:"split",ref:"v9",split:50});const wipe=pixels();
      split=splitMismatch(left,raw,wipe,w,h);
      if(settled)settledSplit=splitMismatch(left,copy,wipe,w,h);
      draw();
    }
    bad=disjoint()||bad;
    const jpeg=picture(raw),luma=encode(luminance(raw,w,h));
    const projection=[...v.eye,...v.forward,...v.right,...v.up,v.tx,v.ty];
    const [cells,rawSha,repeatSha,thirdSha]=await Promise.all([digest(new TextEncoder().encode(JSON.stringify(files))),
      digest(raw),copy&&digest(copy),third&&digest(third)]);
    if(forensics)forensics.thirdSha=thirdSha;
    const extraCrowns=state.returnTrees?extendedCrowns(v,a.returnAudit.tiles(v.eye,[])):0;
    results.push({...info,extraCrowns,m:state.m,phase:state.phase,projection,w,h,rawSha,repeatSha,cpu,gpu:null,retries,
      settledSha:settled?thirdSha:null,settledInstability,settledSplit,
      luma,jpeg,instability,forensics,split,cells,packets:files.map(f=>f.length),origin:initial.origin,version:initial.version,glError:false});
  }
  if(queries.length){
    for(let i=0;i<120;i++){
      await next();
      bad=disjoint()||bad;
      if(bad||gl.getQueryParameter(queries.at(-1),gl.QUERY_RESULT_AVAILABLE))break;
    }
    if(!bad&&queries.length===results.length&&queries.every(q=>gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE))){
      const samples=queries.map(q=>gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6);
      if(!disjoint()&&samples.every(x=>Number.isFinite(x)&&x>0))samples.forEach((x,i)=>results[i].gpu=x);
    }
    for(const q of queries)gl.deleteQuery(q);
  }
  valid();
  return {settle,results};
}

async function side(browser,srv,scene,run,errors,label){
  const page=await browser.newPage({viewport:{width:1050,height:780},extraHTTPHeaders:{"x-sky-preview":srv.key},serviceWorkers:"block"});
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,240));});
  page.on("response",r=>{if(r.status()>=400)errors.push("HTTP "+r.status()+" "+r.url().slice(0,180));});
  const samples=[];
  try{
    await page.goto(srv.local+"/growth.html?"+scene.query);
    const registration=await page.evaluate(initialise,scene.state);
    for(const {poses} of run.clips){
      const sample=await page.evaluate(recordClip,{poses,debug:run.debug,settled:run.settled});
      check(!errors.length,errors.join(" / "));
      for(const row of sample.results){
        row.packed=deflateRawSync(Buffer.from(row.luma,"base64"),{level:1});
        delete row.luma;
      }
      samples.push(sample);
      if(samples.length%12===0)console.error(label+" "+samples.length+" / "+run.clips.length+" clips");
    }
    return {registration,samples};
  }finally{await page.close();}
}

export function combine(run,control,trial){
  check(JSON.stringify(control.registration)===JSON.stringify(trial.registration),"Different renderer or packet registration");
  check([control,trial].every(side=>side.samples.length===run.clips.length),"Missing clips");
  const faults=[],captures=[],sheets=[];
  const verification={};
  function audit(key,label,passed){
    const row=verification[key]??={checked:0,failed:0};
    row.checked++;
    if(!passed){row.failed++;faults.push(label);}
  }
  const cleanSplit=value=>value?.left===0&&value.right===0;
  const placementChanges=run.changes.some(key=>["habitat","sectors","crest","trees","canopy","bamboo","broad","edge","hakone","hollow","matGap"].includes(key));
  for(const [id,{poses,centre}] of run.clips.entries()){
    const a=control.samples[id],b=trial.samples[id];
    for(const side of [a,b])for(const row of side.results)if(row.packed){
      row.luma=inflateRawSync(row.packed);
      delete row.packed;
    }
    const rows=scoreClip(a.results,b.results),mid=(poses.length-1)/2;
    check(rows.length===poses.length,"Unexpected frame count");
    const strongest=rows.slice(1).reduce((best,r)=>r.peak.excess>best.peak.excess?r:best,rows[mid]);
    const keep=new Set([mid,strongest.i-1,strongest.i]);
    for(const r of rows){
      const i=r.i;
      check(r.m===poses[i].m&&r.phase===poses[i].phase,"Different pose from plan");
      if(!run.changes.length&&a.results[i].rawSha!==b.results[i].rawSha)faults.push(centre+" #"+i+" unequal identical scenes");
      if(!run.changes.length&&run.settled)
        audit("identicalSettled",centre+" #"+i+" unequal settled scenes",
          a.results[i].repeatSha===b.results[i].repeatSha&&a.results[i].settledSha===b.results[i].settledSha);
      if(!placementChanges&&!matchingPlants(a.results[i],b.results[i]))
        faults.push(centre+" #"+i+" unrelated planting change");
      for(const [side,record] of [["control",a.results[i]],["trial",b.results[i]]]){
        const label=centre+" #"+i+" "+side;
        if(!run.debug)audit("cold",label+" repeat mismatch",record.instability===0&&!!record.repeatSha&&record.rawSha===record.repeatSha);
        if(run.settled)audit("settled",label+" settled mismatch",
          record.settledInstability===0&&!!record.settledSha&&record.repeatSha===record.settledSha);
        if(i===mid){
          audit("split",label+" split mismatch",cleanSplit(record.split));
          if(run.settled)audit("settledSplit",label+" settled split mismatch",cleanSplit(record.settledSplit));
        }
        if(keep.has(i)){
          check(record.jpeg,"Missing contact sheet");
          sheets.push({id,i,side,jpeg:record.jpeg});
        }
        delete record.luma;
        delete record.jpeg;
      }
    }
    captures.push({centre,id,rows,strongest:strongest.i,selected:[...keep].sort((x,y)=>x-y),control:a,trial:b});
  }
  const summary={};
  for(const side of ["control","trial"]){
    const frames=captures.flatMap(c=>c[side].results).filter((r,i)=>i%run.clips[0].poses.length&&!r.retries);
    const gpu=frames.map(r=>r.gpu);
    summary[side]={n:frames.length,cpu:timing(frames.map(r=>r.cpu)),gpu:gpu.every(Number.isFinite)?timing(gpu):null};
  }
  return {faults,captures,sheets,summary,verification};
}

const ms=t=>t?t.median.toFixed(2)+" / "+t.p95.toFixed(2)+" ms":"unavailable";
const esc=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
export function csv(captures){
  const lines=["centre_m,step,m,phase_s,side,mean_step,changed_fraction,reversal,extra_mean_step,extra_changed_fraction,extra_reversal,excess_tile_mean,col0,row0,heading_step_change_deg,plants,lod0,lod1,lod2,lod_churn,tufts,triangles,calls,cells_changed,cpu_ms,gpu_ms,warmup_retries,unstable_pixels,split_left,split_right,flags,stream_version,repeat_x,repeat_y,repeat_max_delta,third_vs_original,third_vs_repeat,settled_pixels,settled_left,settled_right,settled_x,settled_y,settled_max_delta"];
  for(const c of captures)for(const r of c.rows)for(const side of ["control","trial"]){
    const note=c[side].results[r.i],s=r[side],x=side==="control"?r.base:r.candidate;
    lines.push([c.centre,r.i,r.m,r.phase,side,x?.mean,x?.changed,x?.reversal,r.effect?.mean,r.effect?.changed,r.effect?.reversal,
      r.peak?.excess,r.peak?.col,r.peak?.row,r.jerk,s.plants,...s.lods,s.churn,s.tufts,s.triangles,s.calls,+s.tilesChanged,
      s.cpu,s.gpu,note.retries,note.instability,note.split?.left,note.split?.right,r.flags.join(" | "),note.version,
      note.forensics?.mismatch.first?.x,note.forensics?.mismatch.first?.y,note.forensics?.mismatch.max,
      note.forensics?.thirdVsInitial.count,note.forensics?.thirdVsRepeat.count,note.settledInstability,
      note.settledSplit?.left,note.settledSplit?.right,note.forensics?.thirdVsRepeat.first?.x,
      note.forensics?.thirdVsRepeat.first?.y,note.forensics?.thirdVsRepeat.max].join(","));
  }
  return lines.join("\r\n")+"\r\n";
}

export function html(report){
  const {name,control,trial,faults,captures,summary,debug,changes,advance,fps}=report;
  let text='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<title>Skyline · Motion study</title><style>'+
    'body{background:#102120;color:#edece1;font:15px/1.5 system-ui;margin:40px auto;padding:0 4%;max-width:1180px}h1,h2,p{margin:6px 0}h1{font-size:clamp(2rem,5vw,4rem);letter-spacing:-.05em}h2{font-size:1.8rem;letter-spacing:-.04em}'+
    'a,small,b,summary{color:#addcca}a{margin-right:14px}strong{color:#ffb388}section,details{margin:2em 0;padding-top:1em;border-top:1px solid #435954}summary{cursor:pointer}'+
    '.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,294px),1fr));gap:12px;margin-top:16px}article{background:#1d3330;padding:12px;border-radius:12px}figure{margin:14px 0 0}img{display:block;width:100%;border-radius:6px}div{position:relative}i{position:absolute;box-shadow:0 0 0 2px #ffbd6c;width:6.25%;height:11.1111%}code{overflow-wrap:anywhere}em{font-style:normal;color:#b1beb9;font-size:.9em}</style>'+
    '<body><small>TOUGE　/　MOTION STUDY　·　'+esc(name)+'</small><h1>Through the bend</h1><p>'+
    (faults.length?'<strong>Invalid comparison · '+esc(faults.join(" · "))+'</strong>':debug?'<strong>Debug run · no repeat checks</strong>':'Matched poses, repeat frames and live splits checked')+'</p>'+
    '<p><a href="frames.csv">Frame measurements</a><a href="report.json">Run receipt</a></p>'+
    '<p>'+captures.length+' clips · '+captures[0].rows.length+' poses each · '+control.state.speed+' km/h at '+fps+' samples/s · '+(advance?"advancing weather":"fixed phase")+
    ' · '+(changes.length?esc(changes.join(", ")):"identical settings")+'</p>'+
    '<p><em>Median / p95 draw costs exclude initial poses and packet retries. These separate CPU and GPU timers do not predict gameplay FPS.</em></p>';
  if(report.settled){
    const count=key=>report.verification[key].failed+" / "+report.verification[key].checked;
    text+='<p><b>Mismatches</b>　First draw A→B '+count("cold")+'　Settled B→C '+count("settled")+
      '<br>First split '+count("split")+'　Settled split '+count("settledSplit")+'</p>';
  }
  for(const [key,label] of [["control","Control"],["trial","Candidate"]]){
    const s=summary[key];
    text+='<p><b>'+label+'</b>　CPU '+ms(s.cpu)+'　GPU '+ms(s.gpu)+'　·　'+s.n+' draws</p>';
  }
  text+='<details><summary>Scene settings</summary><p>Control <code>'+esc(control.query)+'</code></p><p>Candidate <code>'+esc(trial.query)+'</code></p></details>'+
    '<p>Each strip includes the centre pose and the adjacent pair with the largest local change in the candidate contribution. Amber marks the most affected tile. View these frames as leads for review. Parallax, moving leaves or spray can trigger the same warning as a visible pop.</p>';
  for(const c of captures){
    const flags=c.rows.filter(r=>r.flags.length),best=c.rows[c.strongest];
    text+='<section><h2>'+c.centre.toLocaleString("en-US")+' m</h2><p>Peak tile +'+best.peak.excess.toFixed(2)+' luma levels · '+
      (flags.length?'<strong>'+flags.map(r=>r.m.toFixed(2)+' m '+r.flags.join(", ")).join(" · ")+'</strong>':'No outlier flagged')+'</p><div class="cards">';
    for(const i of c.selected){
      const r=c.rows[i];
      text+='<article><b>'+r.m.toFixed(2)+' m</b> · frame '+(i+1)+'　<em>'+r.phase.toFixed(3)+' s</em>';
      for(const key of ["control","trial"]){
        const mark=best.peak.excess>.01&&(i===c.strongest||i===c.strongest-1)?
          '<i style="left:'+best.peak.col*6.25+'%;top:'+best.peak.row*100/9+'%"></i>':"";
        text+='<figure><div><img loading="lazy" alt="Frame '+(i+1)+' '+key+'" src="'+c.id+'-'+i+'-'+key+'.jpg">'+mark+'</div>'+
          '<figcaption>'+(key==="control"?"Control":"Candidate")+' <em>· '+r[key].plants.toLocaleString("en-US")+' plant draws · Δ LOD counts '+r[key].churn+'</em></figcaption></figure>';
      }
      text+='</article>';
    }
    text+='</div></section>';
  }
  return text+'</body></html>';
}

async function main(args){
  const run=plan(args);
  if(run.plan){
    console.log(JSON.stringify({name:run.name,frames:run.clips.length*run.clips[0].poses.length,centres:run.clips.map(c=>c.centre),
      control:run.control.query,trial:run.trial.query,changes:run.changes,advance:run.advance,settled:run.settled},null,2));
    return;
  }
  const dest=join(output,run.name);
  check(!existsSync(dest),"Motion review already exists");
  mkdirSync(output,{recursive:true});
  check(realpathSync(output)===join(realpathSync(project),".work","skyline","lab","motion"),"Review path is redirected");
  const require=createRequire(import.meta.url);
  let pw;
  try{pw=require("playwright");}
  catch{pw=require(join(homedir(),".cache","codex-runtimes","codex-primary-runtime","dependencies","node","node_modules","playwright"));}
  const source=new Map(),record={},errors=[];
  for(const name of readdirSync(site))if(/^[a-zA-Z][a-zA-Z0-9_-]*\.m?js$|^growth\.(html|css)$/.test(name)){
    const path=join(site,name);
    check(dirname(realpathSync(path))===realpathSync(site),"Non-local viewer source");
    source.set(name,readFileSync(path));
  }
  const server=await localFiles(site,new Map(),source,record,errors);
  let browser;
  try{
    browser=await pw.chromium.launch({channel:"chrome",headless:true,args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist",
      "--disable-background-networking","--disable-background-timer-throttling","--disable-renderer-backgrounding"]});
    const control=await side(browser,server,run.control,run,errors,"Control");
    const trial=await side(browser,server,run.trial,run,errors,"Candidate");
    check(!errors.length,errors.join(" / "));
    const {sheets,...measurements}=combine(run,control,trial);
    const report={...run,...measurements,version:browser.version(),registration:control.registration,sources:record,
      scriptSha:sha(readFileSync(fileURLToPath(import.meta.url))),images:{}};
    mkdirSync(dest);
    for(const {id,i,side,jpeg} of sheets){
      const file=id+"-"+i+"-"+side+".jpg",bytes=Buffer.from(jpeg,"base64");
      report.images[file]=sha(bytes);writeFileSync(join(dest,file),bytes);
    }
    writeFileSync(join(dest,"report.json"),JSON.stringify(report));
    writeFileSync(join(dest,"frames.csv"),csv(report.captures));
    writeFileSync(join(dest,"index.html"),html(report));
    console.log(JSON.stringify({dest,changes:run.changes,faults:report.faults,verification:report.verification,summary:report.summary,
      clips:report.captures.map(c=>({m:c.centre,peak:c.rows[c.strongest].peak.excess,flags:c.rows.filter(r=>r.flags.length).length}))},null,2));
    if(report.faults.length)process.exitCode=1;
  }finally{
    await browser?.close();
    server.server.close();
  }
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main(process.argv.slice(2)).catch(e=>{console.error(e.stack);process.exitCode=1;});
}
