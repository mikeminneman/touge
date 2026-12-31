// Counterbalanced GPU costs for a single colour/material option in the V9 viewer.
// Never renders on import or --plan. A block is four draws in one WebGL context.
import {createRequire} from "node:module";
import {createHash} from "node:crypto";
import {existsSync,mkdirSync,readFileSync,readdirSync,realpathSync,writeFileSync} from "node:fs";
import {homedir} from "node:os";
import {dirname,join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {localFiles} from "./sky_compare.mjs";
import {length} from "../site/growth-model.mjs";
import {scenes} from "../site/sky-motion-model.mjs";
import {timing} from "../site/sky-compare-model.mjs";

const script=fileURLToPath(import.meta.url),project=resolve(dirname(script),"..");
const site=join(project,"site"),output=join(project,".work","skyline","lab","cost");
const check=(v,s)=>{if(!v)throw Error(s);};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const sha=b=>createHash("sha256").update(b).digest("hex");
// No placement, terrain replacement, LOD, streaming, projection or animation switches.
// The wire study alone submits extra coverage triangles. Its original depth pass stays.
const materials=new Set(("wire shoulder shoulder2 landmark cast filmEdges ink course glass footing threshold gain brush soilface valley autumnVista wetGrain impacts lake air woods fields ridge paving botany leaf distance water "+
  "cover feather verge soil radiance clouds cloudLight cloudDome mikuni mikuniChip relief reliefFine reliefJoin reliefEdge "+
  "litter litterFine bank shelf meadow meadowSoft second stand autumn autumnZones atlasEdges cardEdges wetAprons runoff "+
  "mirror rain veil cutface foliage tips grain small asphalt flank round aggregate wetTips").split(" "));

export function orders(rounds,index=0){
  check(Number.isInteger(rounds)&&rounds>=2&&rounds<=32&&rounds%2===0,"Use 2–32 even --rounds");
  return Array.from({length:rounds},(_,i)=>(i+index)%2?"BAAB":"ABBA");
}
export function plan(args){
  const names="name base variant at yaw pitch phase speed rounds".split(" ");
  const {values:v}=parseArgs({args,options:{
    ...Object.fromEntries(names.map(k=>[k,{type:"string"}])),plan:{type:"boolean"}
  }});
  check(/^[a-z][a-z0-9-]{0,31}$/.test(v.name??"")&&!/^(con|prn|aux|nul|com\d|lpt\d)$/.test(v.name),"Choose a short unique --name");
  const at=(v.at??"").split(",").map(s=>/^\d+(?:\.\d+)?$/.test(s.trim())?Number(s):NaN);
  check(at.length<=48&&at.every(m=>Number.isFinite(m)&&m>=0&&m<=length)&&new Set(at).size===at.length,
    "Supply --at with 1–48 unique timed metres");
  const first={m:at[0],yaw:31,pitch:-7,phase:7,speed:100,fov:81,height:1.4,lateral:-1.45};
  for(const key of ["yaw","pitch","phase","speed"])if(key in v){
    check(v[key].trim().length&&Number.isFinite(Number(v[key])),"Invalid "+key);
    first[key]=Number(v[key]);
  }
  const rounds=Number(v.rounds??8);
  orders(rounds);
  check(at.length*rounds<=384,"Reduce stations or rounds");
  const keys=[...new URLSearchParams(v.variant).keys()];
  check(keys.length===1&&materials.has(keys[0]),"Specify one material flag in --variant");
  const key=keys[0],{control,trial,changes}=scenes({base:v.base??"",variant:v.variant},first);
  check(changes.length===1&&changes[0]===key,"Require a single active state change with dependencies already enabled");
  for(const {state} of [control,trial]){
    check(Object.entries(first).every(([k,val])=>state[k]===val),"Camera, phase or speed out of range");
    check(state.mode==="after"&&state.ref==="v9"&&!state.animate&&state.resolution===982,"Expected static V9 candidate");
    if(state[key]&&["wetAprons","runoff"].includes(key))check(["damp","shower"].includes(state.weather),"Wet material requires wet weather");
    if(state[key]&&key==="ridge")check(state.woods,"Ridge requires woodland");
    if(state[key]&&key==="verge")check(!state.litter,"Litter masks the verge binding");
  }
  // Load the active side. Other material inputs are identical in the two states.
  const initial=trial.state[key]?"B":"A";
  return {name:v.name,plan:!!v.plan,key,rounds,at,control,trial,initial};
}

function signed(values){
  check(values.length>0&&values.every(Number.isFinite),"Invalid paired deltas");
  const a=values.slice().sort((x,y)=>x-y),n=a.length;
  return {n,median:(a[(n-1)>>1]+a[n>>1])/2,p05:a[Math.ceil(.05*n)-1],p95:a[Math.ceil(.95*n)-1],
    mean:a.reduce((x,y)=>x+y,0)/n,positive:a.filter(x=>x>0).length};
}
export function summarize(blocks,field="gpu"){
  const a=[],b=[],abba=[],baab=[];
  for(const {order,draws} of blocks){
    check(["ABBA","BAAB"].includes(order)&&draws.length===4&&draws.every((d,i)=>d.side===order[i]),"Invalid paired block");
    let diff=0;
    for(const row of draws){
      const x=row[field];
      check(Number.isFinite(x)&&(field==="cpu"?x>=0:x>0),"Invalid timer sample");
      const isA=row.side==="A";
      (isA?a:b).push(x);diff+=isA?-x:x;
    }
    (order==="ABBA"?abba:baab).push(diff/2);
  }
  check(abba.length===baab.length&&abba.length,"Unbalanced timing order");
  return {control:timing(a),trial:timing(b),paired:signed([...abba,...baab]),
    ABBA:signed(abba),BAAB:signed(baab)};
}
export function verifyDraws(a,b,key){
  for(const k of ["plants","lods","strata","branches","tufts","tuftTriangles","guide","lighting","cells",
    "origin","version","horizonTriangles","additions","rolled","projection","width","height"]){
    check(same(a[k],b[k]),"Unexpected placement, pose or loading change: "+k);
  }
  const geometry=r=>r.triangles-2*(r.wireQuads??0)-(r.rainTriangles??0)-(r.mirrorTriangles??0);
  check(geometry(a)>0&&geometry(a)===geometry(b),"Changed underlying triangle count");
  for(const flag of ["rain","mirror"])if(flag!==key){
    check(a[flag]===b[flag]&&a[flag+"Triangles"]===b[flag+"Triangles"],"Unexpected wet pass change");
  }
  if(key!=="wire")check(a.wireQuads===b.wireQuads,"Unrelated wire activation");
}

// Runs in Playwright's page, with no captures, GL queries for errors, or waits
// inside a timed block. GPU results are read only after every draw has been queued.
async function station({m,key,initial,states,sequence}){
  const {viewpoint}=await import("./growth-model.mjs");
  const {luminance}=await import("./sky-motion-model.mjs");
  const a=await (await import("./growth.mjs")).ready;
  const check=(v,msg)=>{if(!v)throw Error(m+" m: "+msg);};
  check(a?.meta?.id==="bceeb93f22d4a11d"&&a.meta.proposal,"Wrong V9 scene");
  for(const [k,v] of Object.entries(states[initial])){
    if(k!=="m")check(a.state[k]===v,"Setting unavailable: "+k);
  }
  check(!a.state.animate&&!a.state.filter&&(!a.state.shadows||a.app.available),"Unexpected renderer fallback");
  if(a.state.woods&&a.state.ridge)check(!document.querySelector("#woods-detail").textContent.includes("Showing the original hillside"),"Missing ridge");
  const {gl,stream,path}=a.app;
  const timer=gl.getExtension("EXT_disjoint_timer_query_webgl2");
  check(timer,"GPU timer queries unavailable");
  const valid=()=>check(!gl.isContextLost()&&gl.getError()===gl.NO_ERROR&&!gl.getParameter(gl.FRAMEBUFFER_BINDING),"WebGL fault");
  const next=()=>new Promise(requestAnimationFrame);
  const stable=r=>r&&!r.pending&&!r.blocked&&!r.horizonVisiblePending&&!r.horizonDeferred&&!stream.pending&&!stream.blocked;
  a.state.m=m;a.invalidate();
  const start=performance.now();
  let count=0;
  for(let i=0;i<900&&count<4;i++){
    await next();
    count=stable(a.report)?count+1:0;
  }
  const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
  check(count===4&&w===982&&h===552,"Unsettled load or changed viewport");
  const settledMs=performance.now()-start;
  const registration={id:a.meta.id,mesh:a.meta.mesh,ticket:a.meta.ticket,aa:a.app.aa,
    renderer:gl.getParameter(gl.RENDERER),api:gl.getParameter(gl.VERSION),
    samples:gl.getParameter(gl.SAMPLES),width:w,height:h};
  const packets=()=>stream.active.slice(0,3).map(group=>group.map(tile=>tile.record.file));
  const files=packets(),cells=JSON.stringify(files);
  check(files[0].length&&files.flat().every(f=>/^[a-f0-9]{64}\.bin$/.test(f)),"Missing registered packets");
  const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),b=>b.toString(16).padStart(2,"0")).join("");
  const cellsSha=await digest(new TextEncoder().encode(cells));
  const settings={},views={},stats={},snapshot={},guard={};
  for(const side of ["A","B"]){
    const state=settings[side]=Object.freeze({...a.state,...states[side],m,driving:true});
    views[side]=viewpoint(path,state,w/h);
  }
  const baseline=JSON.stringify([stream.stats.version,...stream.origin]);
  function validate(side,info){
    const view=views[side],state=settings[side];
    check(stable(info)&&info.guide===view.guide&&info.lighting===state.shadows,"Unsettled draw or fallback");
    check(info.calls>0&&info.triangles>0&&info.plants?.length&&info.lods&&info.strata,"Incomplete telemetry");
    if(state.wire)check(Number.isInteger(info.wireQuads)&&info.wireQuads>=0,"Missing active wire pass");
    else check(info.wireQuads===undefined,"Unexpected cable pass");
    const data={};
    for(const k of ["calls","triangles","wireQuads","plants","lods","strata","branches","tufts","tuftTriangles",
      "guide","lighting","horizonTriangles","additions","rolled","mirror","rain","rainTriangles","mirrorTriangles"])if(k in info)data[k]=info[k];
    const proof=JSON.stringify(data);
    if(side in guard)check(guard[side]===proof,"Unstable same-state draw "+side);
    else{
      guard[side]=proof;
      stats[side]={...data,cells:cellsSha,origin:stream.origin.slice(),version:stream.stats.version,width:w,height:h,
        projection:[...view.eye,...view.forward,...view.right,...view.up,view.tx,view.ty]};
    }
  }
  function invariant(){
    valid();
    check(gl.drawingBufferWidth===w&&gl.drawingBufferHeight===h&&a.state.m===m&&a.state[key]===states[initial][key],
      "Viewport, camera or flag drift");
    check(JSON.stringify(packets())===cells&&JSON.stringify([stream.stats.version,...stream.origin])===baseline,"Stream changed");
  }
  function warm(){
    for(const side of "ABBABAAB")validate(side,a.app.draw(settings[side]));
    invariant();
  }
  function pixels(side){
    validate(side,a.app.draw(settings[side]));
    const raw=new Uint8Array(w*h*4);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,raw);
    luminance(raw,w,h);valid();
    return raw;
  }
  function delta(x,y){
    let changed=0,peak=0,above1=0,total=0;
    for(let i=0;i<x.length;i+=4){
      const d=Math.max(Math.abs(x[i]-y[i]),Math.abs(x[i+1]-y[i+1]),Math.abs(x[i+2]-y[i+2]),Math.abs(x[i+3]-y[i+3]));
      if(d){changed++;if(d>1)above1++;peak=Math.max(peak,d);total+=d;}
    }
    return {changed,above1,peak,mean:total/(w*h)};
  }
  warm();
  const before={A:pixels("A"),B:pixels("B")};
  const qs=sequence.map(order=>({order,draws:Array.from(order,side=>({side,q:gl.createQuery()}))}));
  try{
    const validTimer=()=>check(!gl.getParameter(timer.GPU_DISJOINT_EXT),"GPU clock invalidated. Repeat the complete run");
    check(qs.every(row=>row.draws.every(d=>d.q)),"GPU query allocation failed");
    validTimer();
    warm();
    for(const block of qs)for(const d of block.draws){
      const state=settings[d.side];
      gl.beginQuery(timer.TIME_ELAPSED_EXT,d.q);
      const t=performance.now();
      const info=a.app.draw(state);
      const cpu=performance.now()-t;
      gl.endQuery(timer.TIME_ELAPSED_EXT);
      d.info=info;d.cpu=cpu;
    }
    gl.flush();
    for(const b of qs)for(const d of b.draws)validate(d.side,d.info);
    invariant();
    for(let i=0;i<300&&!gl.getQueryParameter(qs.at(-1).draws[3].q,gl.QUERY_RESULT_AVAILABLE);i++){
      await next();validTimer();
    }
    validTimer();
    const blocks=qs.map(({order,draws})=>({order,draws:draws.map(({side,cpu,q})=>{
      check(gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE),"GPU timer not ready");
      const gpu=gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6;
      check(Number.isFinite(gpu)&&gpu>0,"Invalid GPU measurement");
      return {side,cpu,gpu};
    })}));
    validTimer();invariant();
    const after={B:pixels("B"),A:pixels("A")};
    invariant();
    for(const side of ["A","B"]){
      snapshot[side]={before:await digest(before[side]),after:await digest(after[side]),drift:delta(before[side],after[side])};
    }
    return {m,settledMs,registration,stats,blocks,snapshot,
      before:delta(before.A,before.B),after:delta(after.A,after.B),packetCounts:files.map(f=>f.length)};
  }finally{for(const b of qs)for(const d of b.draws)if(d.q)gl.deleteQuery(d.q);}
}

export function evaluate(run,rows){
  const faults=[],notes=[];
  check(rows.length===run.at.length,"Missing pose");
  for(const [i,r] of rows.entries()){
    check(r.m===run.at[i]&&same(r.registration,rows[0].registration),"Mismatched pose or renderer");
    check(same(r.blocks.map(b=>b.order),orders(run.rounds,i)),"Unexpected order");
    verifyDraws(r.stats.A,r.stats.B,run.key);
    for(const [side,state] of [["A",run.control.state],["B",run.trial.state]]){
      const q=r.stats[side].wireQuads;
      check(state.wire?Number.isInteger(q)&&q>=0:q===undefined,"Wire activation mismatch");
      const d=r.snapshot[side].drift;
      if(d.changed)(d.peak>1?faults:notes).push(r.m+" "+side+" repeats drifted in "+d.changed+" pixels, peak "+d.peak);
    }
    const empty=run.key==="wire"&&!r.stats.A.wireQuads&&!r.stats.B.wireQuads;
    const active=r.before.above1>0&&r.after.above1>0;
    if(empty&&(r.before.changed||r.after.changed)){
      (r.before.above1||r.after.above1?faults:notes).push(r.m+" change without selected wires");
    }
    if(!empty&&r.before.above1>0!==r.after.above1>0)faults.push(r.m+" changed activation");
    r.exposure=empty?"empty":active?"visible":"unresolved";
    r.gpu=summarize(r.blocks);r.cpu=summarize(r.blocks,"cpu");
  }
  if(!rows.some(r=>r.exposure==="visible"))faults.push("No reproducible visible A/B difference above one channel level");
  const summary={};
  for(const name of ["all","visible","empty","unresolved"]){
    const set=rows.filter(r=>name==="all"||name===r.exposure);
    if(!set.length)continue;
    const blocks=set.flatMap(r=>r.blocks);
    summary[name]={poses:set.map(r=>r.m),gpu:summarize(blocks),cpu:summarize(blocks,"cpu")};
  }
  return {summary,faults,notes};
}
function csv(rows){
  const out=["timed_m,exposure,round,order,position,side,quads,triangles,calls,cpu_ms,gpu_ms"];
  for(const r of rows)for(const [i,block] of r.blocks.entries())for(const [j,d] of block.draws.entries()){
    const a=r.stats[d.side];
    out.push([r.m,r.exposure,i+1,block.order,j+1,d.side,a.wireQuads??"",a.triangles,a.calls,d.cpu,d.gpu].join(","));
  }
  return out.join("\n")+"\n";
}
async function main(args){
  const run=plan(args);
  if(run.plan){
    console.log(JSON.stringify({name:run.name,at:run.at,control:run.control.query,trial:run.trial.query,
      activation:run.initial,key:run.key,sequence:orders(run.rounds),timedDraws:4*run.rounds*run.at.length},null,2));
    return;
  }
  const dest=join(output,run.name);
  check(!existsSync(dest),"Cost run already exists");
  mkdirSync(output,{recursive:true});
  check(realpathSync(output)===join(realpathSync(project),".work","skyline","lab","cost"),"Output path redirected");
  const require=createRequire(import.meta.url);
  let pw;
  try{pw=require("playwright");}
  catch{pw=require(join(homedir(),".cache","codex-runtimes","codex-primary-runtime","dependencies","node","node_modules","playwright"));}
  const source=new Map(),record={},errors=[];
  for(const name of readdirSync(site))if(/^[a-zA-Z][a-zA-Z0-9_-]*\.m?js$|^growth\.(html|css)$/.test(name)){
    const file=join(site,name);
    check(dirname(realpathSync(file))===realpathSync(site),"Non-local viewer source");
    source.set(name,readFileSync(file));
  }
  const scriptSha=sha(readFileSync(script));
  const server=await localFiles(site,new Map(),source,record,errors);
  let browser;
  try{
    browser=await pw.chromium.launch({channel:"chrome",headless:true,args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist",
      "--disable-background-networking","--disable-background-timer-throttling","--disable-renderer-backgrounding"]});
    const page=await browser.newPage({viewport:{width:1050,height:780},extraHTTPHeaders:{"x-sky-preview":server.key},serviceWorkers:"block"});
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,240));});
    page.on("response",r=>{if(r.status()>=400)errors.push("HTTP "+r.status()+" "+r.url().slice(0,180));});
    const {initial,key}=run,states={A:run.control.state,B:run.trial.state};
    await page.goto(server.local+"/growth.html?"+(initial==="A"?run.control:run.trial).query);
    const rows=[];
    for(const [i,m] of run.at.entries()){
      const sequence=orders(run.rounds,i);
      const row=await page.evaluate(station,{m,key,initial,states,sequence});
      check(!errors.length,errors.join(" / "));
      rows.push(row);
      console.error((i+1)+"/"+run.at.length+" at "+m+" m, "+row.before.changed+" changed pixels");
    }
    const result=evaluate(run,rows);
    check(sha(readFileSync(script))===scriptSha,"Timing harness changed");
    const report={...run,...result,version:browser.version(),scriptSha,sources:record,rows};
    mkdirSync(dest);
    writeFileSync(join(dest,"report.json"),JSON.stringify(report),{flag:"wx"});
    writeFileSync(join(dest,"draws.csv"),csv(rows),{flag:"wx"});
    console.log(JSON.stringify({name:run.name,key,notes:result.notes,faults:result.faults,
      all:result.summary.all.gpu,poses:rows.map(r=>({m:r.m,exposure:r.exposure,control:r.gpu.control.median,
        trial:r.gpu.trial.median,delta:r.gpu.paired.median,abba:r.gpu.ABBA.median,baab:r.gpu.BAAB.median}))},null,2));
    if(result.faults.length)process.exitCode=1;
  }finally{
    await browser?.close();
    server.server.close();
  }
}
if(process.argv[1]&&resolve(process.argv[1])===script){
  main(process.argv.slice(2)).catch(e=>{console.error(e.stack);process.exitCode=1;});
}
