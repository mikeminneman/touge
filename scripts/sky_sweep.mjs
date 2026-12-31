// Matched local review for both sides of every timed Skyline interval.
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import {dirname,join,resolve} from "node:path";
import {homedir} from "node:os";
import {createHash} from "node:crypto";
import {mkdirSync,existsSync,writeFileSync,renameSync,readFileSync,readdirSync,realpathSync} from "node:fs";
import {localFiles} from "./sky_compare.mjs";
import {initialView} from "../site/sky-scenes.mjs";
import {snapshots,latestSettings} from "../site/sky-review.mjs";
import {length} from "../site/growth-model.mjs";

const project=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const first=[0,2200,4500,6800,9050,11300];
export function positions(){
  const all=Array.from({length:Math.ceil(length/50)},(_,i)=>i*50);
  return [...new Set([...first,...all])];
}
export function camera(m,side){
  if(!Number.isInteger(m)||m%50||m<0||m>=length||!["L","R"].includes(side))throw Error("Invalid bin");
  return {m,yaw:side==="L"?-31:31,pitch:-7,lateral:-1.45,height:1.4,fov:94};
}
function store(path,body){
  const temp=path+".tmp";
  writeFileSync(temp,body);
  renameSync(temp,path);
}
export function sweepQuery(run){
  if(Object.hasOwn(latestSettings,run))return latestSettings[run];
  if(run==="daylight")return snapshots.drive;
  if(Object.hasOwn(snapshots,run))return snapshots[run];
  if(!["light","horizon","horizon2","horizon3","sectors"].includes(run))throw Error("Unknown sweep");
  return "mode=after&width=982&woods=1&fields=1&paving=1&"+(run==="light"?"broad":run)+"=1";
}
function frozenSources(site){
  const source=new Map();
  for(const name of readdirSync(site)){
    if(!/^(?:[a-zA-Z][a-zA-Z0-9_-]*\.m?js|growth\.(html|css))$/.test(name))continue;
    const path=join(site,name);
    if(dirname(realpathSync(path))!==realpathSync(site))throw Error("Non-local viewer source");
    source.set(name,readFileSync(path));
  }
  return source;
}
async function capture({at,flags}){
  const a=window.sweep,gl=a.app.gl;
  Object.assign(a.state,at);
  a.invalidate();
  for(let i=0;i<900;i++){
    await new Promise(requestAnimationFrame);
    if(i>0&&!a.app.stream.pending&&!a.report?.pending)break;
  }
  if(a.report.pending||a.app.stream.pending||gl.isContextLost())throw Error("Unfinished view");
  const result=[];
  for(const options of flags){
    const state={...a.state,...options};
    const info=a.app.draw(state);
    if(info.pending||gl.getError()!==gl.NO_ERROR)throw Error("Incomplete camera render");
    const jpeg=gl.canvas.toDataURL("image/jpeg",.93).split(",")[1];
    if(!jpeg)throw Error("Empty driver view");
    let extended=0;
    if(a.returnAudit&&state.mode==="after"){
      const view=a.cameraFor(a.app.path,state,gl.canvas.width/gl.canvas.height);
      if(view.guide!==info.guide)throw Error("Eye moved during extended-tree audit");
      extended=a.countReturn(view,a.returnAudit.tiles(view.eye,[]));
    }
    result.push({jpeg,extended,plants:info.plants,strata:info.strata,guide:info.guide,triangles:info.triangles,added:info.additions||0,
      calls:info.calls,resident:info.resident,transferred:info.transferred,horizon:info.horizonTriangles||0,crests:info.crests||0,rolled:info.rolled||0,branches:info.branches||0,
      w:gl.canvas.width,h:gl.canvas.height,tufts:info.tufts||0});
  }
  return result;
}

async function main(){
  const label=process.argv[2]||"sweep";
  if(!/^[a-z][a-z0-9-]{0,31}$/.test(label))throw Error("Use a new short local review name");
  const dest=join(project,".work","skyline","lab",label);
  if(existsSync(dest))throw Error("Review folder already exists");
  const run=process.argv[3]||"light";
  const query=sweepQuery(run),driver=["drive","tour","storm","ridge","rainy"].includes(run);
  const smoke=process.argv[4]==="--smoke";
  if(process.argv.length>(smoke?5:4))throw Error("Unknown sweep option");
  const flags=run!=="light"?[{mode:"split",ref:"v9",split:100},{mode:"after"}]:
    [{leaf:false,distance:false,water:false,broad:false,sun:""},
    {leaf:true,distance:true,water:true,broad:true,sun:"overhead"}];
  const folders=["v9","lab"];
  for(const folder of folders)mkdirSync(join(dest,folder),{recursive:true});
  const require=createRequire(import.meta.url);
  let pw;
  try{pw=require("playwright");}
  catch{pw=require(join(homedir(),".cache","codex-runtimes","codex-primary-runtime","dependencies","node","node_modules","playwright"));}
  const browser=await pw.chromium.launch({channel:"chrome",headless:true,
    args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist","--disable-background-networking",
      "--disable-background-timer-throttling","--disable-renderer-backgrounding"]});
  const errors=[],sources={},frames=[];
  const site=join(project,"site");
  const srv=await localFiles(site,new Map(),frozenSources(site),sources,errors);
  try{
    const page=await browser.newPage({viewport:{width:1050,height:780},extraHTTPHeaders:{"x-sky-preview":srv.key}});
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,240));});
    await page.goto(srv.local+"/growth.html?"+query);
    const settings=driver?initialView(query,true,true):null;
    const id=await page.evaluate(async ({run,settings})=>{
      const a=window.sweep=await (await import("./growth.mjs")).ready;
      if(settings)for(const [key,value] of Object.entries(settings)){
        if(a?.state[key]!==value)throw Error("Inactive study "+key);
      }
      if(!a||!a.state[run==="light"?"broad":settings?"sectors":run]||!a.state.woods||!a.state.paving||!a.state.fields||a.state.habitat)
        throw Error("Study input unavailable");
      if(a.state.returnTrees){
        const {returnStudy}=await import("./sky-return.mjs");
        const {viewpoint}=await import("./growth-model.mjs");
        const {extendedCrowns}=await import("./sky-motion-model.mjs");
        a.returnAudit=returnStudy(a.meta,63);
        await a.returnAudit.load();
        a.cameraFor=viewpoint;
        a.countReturn=extendedCrowns;
      }
      return a.meta.id;
    },{run,settings});
    if(id!=="bceeb93f22d4a11d")throw Error("Different base registration");
    const report={id,query,flags,length,version:browser.version(),frames,sources};
    for(const m of smoke?[0,4400,8950,13150]:positions()){
      for(const side of ["L","R"]){
        const at=camera(m,side),file=m+"-"+side+".jpg";
        const pair=await page.evaluate(capture,{at,flags});
        if(errors.length)throw Error(errors.join("\n"));
        const expected=pair[0].plants.slice();
        if(run==="sectors"||driver)expected[1]+=pair[1].added+pair[1].crests+pair[1].extended;
        if(driver&&(pair[0].extended||pair[0].added||pair[0].crests||pair[0].tufts||pair[0].branches||pair[0].rolled))
          throw Error("Contaminated reference");
        if(JSON.stringify(expected)!==JSON.stringify(pair[1].plants))throw Error("Changed roots at "+m);
        const views=pair.map(({jpeg,...info},i)=>{
          const bytes=Buffer.from(jpeg,"base64");
          if(bytes.length<2000||bytes[0]!==255||bytes[1]!==216)throw Error("Unexpected camera format");
          store(join(dest,folders[i],file),bytes);
          return {...info,sha256:createHash("sha256").update(bytes).digest("hex")};
        });
        frames.push({...at,side,file,views});
      }
      if(frames.length%16===0||frames.length<=12) {
        store(join(dest,"progress.json"),JSON.stringify(report));
        console.log(frames.length,m,new Date().toISOString());
      }
    }
    if(smoke){
      if(frames.length!==8||driver&&run!=="drive"&&!frames.some(f=>f.views[1].extended>0))throw Error("Insufficient test coverage");
      store(join(dest,"sample.json"),JSON.stringify(report));
      console.log("Sample complete",frames.length);
      return;
    }
    if(frames.length!==544)throw Error("Incomplete sweep");
    store(join(dest,"report.json"),JSON.stringify(report));
    console.log("Review complete",frames.length,frames.length*2);
  }finally{
    srv.server.close();
    await browser.close();
  }
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main().catch(e=>{console.error(e);process.exitCode=1;});
}
