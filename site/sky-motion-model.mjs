// Shared, deterministic review math. Metres are timed drive distances, not guide stations.
import {length,viewState,visibleRoot} from "./growth-model.mjs";
import {sceneOptions} from "./sky-scenes.mjs";
import {query,timing} from "./sky-compare-model.mjs";

export const sections={
  A:[330,483,950],B:[2580,3430],C:[4800,5700,6410],D:[6840,7999.63,8340],
  E:[10710,11250],F:[11742,11940,12670,13540]
};
const quick=[4800,5700,11250,3430];
const check=(ok,msg)=>{if(!ok)throw Error(msg);};

// One route-ordered camera per twelfth of a sector. Retain the exact reviewed
// station when present, otherwise use the interval centre. Distances are timed.
export function distributed(section){
  const edges=[0,2200,4500,6800,9050,11300,length];
  return Object.entries(sections).flatMap(([name,anchors],i)=>{
    if(section&&name!==section)return [];
    const start=edges[i],span=(edges[i+1]-start)/12;
    return Array.from({length:12},(_,j)=>{
      const inBin=anchors.filter(m=>m>=start+j*span&&m<start+(j+1)*span);
      check(inBin.length<=1,"Review anchors overlap");
      return inBin[0]??start+(j+.5)*span;
    });
  });
}

export function clips({preset="quick",at,section,frames=9,speed=72,fps=30,phase=0,advance=false,yaw=0,pitch=-4}={}){
  check(["quick","survey","route"].includes(preset)&&!(section&&at)&&!(at&&preset!=="quick"),"Select one camera list");
  if(section)check(Object.hasOwn(sections,section),"Unknown section");
  const stations=at??(preset==="route"?distributed(section):section?sections[section]:preset==="quick"?quick:Object.values(sections).flat());
  check(Array.isArray(stations)&&stations.length>0&&stations.length<=80&&new Set(stations).size===stations.length,"Choose 1–80 distinct timed clip centres");
  check(Number.isInteger(frames)&&frames>=5&&frames<=41&&frames%2===1&&stations.length*frames<=(frames<=9?720:360),"Use 5–41 odd frames and at most 360 pairs, or 720 for clips up to 9 frames");
  check([speed,fps,phase,yaw,pitch].every(Number.isFinite)&&speed>=15&&speed<=150&&fps>=5&&fps<=120&&
    phase>=0&&phase<=64&&Math.abs(yaw)<=180&&pitch>=-48&&pitch<=38,"Invalid driver settings");
  const half=(frames-1)/2;
  return stations.map(centre=>{
    const poses=Array.from({length:frames},(_,i)=>{
      const t=(i-half)/fps,m=centre+t*speed/3.6;
      check(Number.isFinite(centre)&&m>=0&&m<=length,"Clip outside timed stage");
      return {m,yaw,pitch,height:1.4,lateral:-1.45,fov:81,speed,phase:(phase+64+(advance?t:0))%64};
    });
    return {centre,poses};
  });
}

// Accept only options recognised by the running viewer. Refuse silent fallback, including
// misspellings that the extensible static comparator intentionally accepts for prototypes.
const boolean=new Set(Object.entries(viewState("",true,true)).filter(([,v])=>typeof v==="boolean").map(([k])=>k));
const inputs=(raw,overlay=false)=>{
  const q=new URLSearchParams(raw),seen=new Set();
  const options=q.has("scene")?new URLSearchParams(sceneOptions(q.get("scene"))):new URLSearchParams();
  for(const [key,val] of q){
    check(!seen.has(key),"Duplicate switch "+key);
    seen.add(key);
    if(key==="scene"){
      check(!overlay,"Use --candidate for independent scenes");
      continue;
    }
    const flag=boolean.has(key)&&!["animate","habitat","shadows"].includes(key);
    check((flag||key==="shade")?["0","1"].includes(val):
      ["sun","weather","wind","habitat"].includes(key)||["feather","cover"].includes(key)&&["0","1","2"].includes(val)||
      key==="mode"&&val==="after"||key==="ref"&&val==="v9",
      "Unregistered or reserved switch "+key);
    options.set(key,val);
  }
  return options;
};
function scene(params,first){
  const q=new URLSearchParams(query(params.toString()));
  const dependencies={meadowSoft:"meadow",mikuniChip:"mikuni",cloudDome:"cloudLight",cloudLight:"clouds",reliefEdge:"reliefJoin",reliefJoin:"reliefFine",reliefFine:"relief",litterFine:"litter",litter:"fields",trim:"canopyFine",taper:"canopyFine",canopyFine:"canopy",canopy:"trees",roll:"fineTufts",small:"grain",grain:"cutface",cutface:"fields",bank:"fields",round:"flank",flank:"woods",
    shelf:"woods",tips:"foliage",aggregate:"asphalt",fineTufts:"tufts",wetTips:"understory",hakone:"sectors"};
  for(const [child,parent] of Object.entries(dependencies))if(q.get(child)==="1"){
    check(q.get(parent)!=="0",child+" requires "+parent);q.set(parent,"1");
  }
  check(q.get("shelf")!=="1"||q.get("ridge")!=="0","Shelf requires ridge");
  check(q.get("mirror")!=="1"||["damp","shower"].includes(q.get("weather")),"Mirror requires a wet road");
  for(const [k,v] of Object.entries({...first,ref:"v9",width:982}))q.set(k==="lateral"?"side":k,v);
  q.sort();
  const state=viewState(q,true,true);
  for(const [k,v] of q)if(boolean.has(k)&&k!=="habitat")check(state[k]===(v==="1"),"Inactive switch "+k);
  return {query:q.toString(),state};
}
export function scenes({base="",variant,candidate},first){
  check((variant==null)!==(candidate==null),"Use exactly one of --variant or --candidate");
  const a=inputs(base),b=candidate!=null?inputs(candidate):new URLSearchParams(a);
  if(variant!=null)for(const [k,v] of inputs(variant,true))b.set(k,v);
  const control=scene(a,first),trial=scene(b,first);
  const changes=Object.keys(control.state).filter(k=>control.state[k]!==trial.state[k]);
  return {control,trial,changes};
}

// Replay the 192 registered crowns independently of stream residency and
// draw bins. Only the distance between the two far limits can add a draw.
export function extendedCrowns(view,templates){
  let count=0;
  for(const {data,bounds} of templates)for(let i=0;i<data.length;i+=16){
    const x=data[i]-view.eye[0],y=data[i+1]-view.eye[1],z=data[i+2]-view.eye[2];
    const r2=x*x+y*y+z*z;
    if(r2<=1100*1100||r2>2140*2140)continue;
    check(data[i+14]===2,"Non-tree in the extended range");
    if(visibleRoot(view,x,y,z,bounds.radii[i/16]))count++;
  }
  check(count<=192,"Extended count exceeds the registered set");
  return count;
}

// Remove only the independently predicted far tree count. Every other
// stratum, near and middle level, and non-proposal count must still agree.
export function matchingPlants(a,b){
  function ordinary({plants,lods,strata,extraCrowns=0}){
    check(Number.isInteger(extraCrowns)&&extraCrowns>=0&&extraCrowns<=192,"Invalid extended count");
    if(!extraCrowns)return [plants,lods,strata];
    check([plants[1],lods[1][2],strata[1][2]].every(n=>n>=extraCrowns),"Missing crown draws");
    const p=plants.slice(),l=lods.map(r=>r.slice()),s=strata.map(r=>r.slice());
    p[1]-=extraCrowns;l[1][2]-=extraCrowns;s[1][2]-=extraCrowns;
    return [p,l,s];
  }
  return JSON.stringify(ordinary(a))===JSON.stringify(ordinary(b));
}

// Pixel coordinates exported in reading order. Exact checks always use the full framebuffer.
export function repeatMismatch(first,repeat,w,h){
  check(Number.isInteger(w)&&w>0&&Number.isInteger(h)&&h>0&&[first,repeat].every(a=>a.length===4*w*h),"Invalid repeat frames");
  const result={count:0,max:0,first:null,worst:null};
  for(let y=0;y<h;y++)for(let x=0,k=(h-y-1)*w*4;x<w;x++,k+=4){
    const delta=Math.max(Math.abs(first[k]-repeat[k]),Math.abs(first[k+1]-repeat[k+1]),
      Math.abs(first[k+2]-repeat[k+2]),Math.abs(first[k+3]-repeat[k+3]));
    if(!delta)continue;
    result.count++;
    if(delta>result.max){
      result.max=delta;
      result.worst={x,y,glY:h-y-1,from:Array.from(first.subarray(k,k+4)),to:Array.from(repeat.subarray(k,k+4))};
      result.first??=result.worst;
    }
  }
  return result;
}

export function splitMismatch(left,right,wipe,w,h){
  check(Number.isInteger(w)&&w>0&&Number.isInteger(h)&&h>0&&[left,right,wipe].every(a=>a.length===4*w*h),"Invalid split frames");
  const cut=Math.round(w*.5),out={left:0,right:0,max:0};
  for(let y=0,i=0;y<h;y++)for(let x=0;x<w;x++,i+=4){
    const a=x<cut?left:right;
    const diff=Math.max(Math.abs(wipe[i]-a[i]),Math.abs(wipe[i+1]-a[i+1]),Math.abs(wipe[i+2]-a[i+2]),Math.abs(wipe[i+3]-a[i+3]));
    if(diff)out[x<cut?"left":"right"]++;
    out.max=Math.max(diff,out.max);
  }
  return out;
}
export function luminance(rgba,w,h){
  check(w>0&&h>0&&rgba.length===4*w*h,"Wrong frame dimensions");
  // Average each 2×2 footprint before temporal analysis. Use integer display luma.
  const width=Math.ceil(w/2),height=Math.ceil(h/2),out=new Uint8Array(width*height);
  const y8=i=>54*rgba[i]+183*rgba[i+1]+19*rgba[i+2];
  let min=255,max=0;
  for(let y=0,p=0;y<h;y+=2)for(let x=0;x<w;x+=2,p++){
    const i=((h-1-y)*w+x)*4,j=y+1<h?i-w*4:i,dx=x+1<w?4:0;
    const level=(y8(i)+y8(i+dx)+y8(j)+y8(j+dx)+512)>>10;
    out[p]=level;min=Math.min(min,level);max=Math.max(max,level);
  }
  check(max-min>=4,"Blank motion capture");
  return out;
}

const cols=16,rows=9;
export function temporal(a,b,w,h,prior=null){
  check(w>=cols&&h>=rows&&a.length===b.length&&a.length===w*h&&(!prior||prior.length===a.length),"Wrong temporal pair");
  const step=new Int16Array(a.length),tiles=new Float64Array(cols*rows),n=new Uint32Array(tiles.length);
  let mean=0,hit=0,reversal=0;
  for(let y=0,i=0;y<h;y++)for(let x=0;x<w;x++,i++){
    const j=Math.floor(y*rows/h)*cols+Math.floor(x*cols/w),s=b[i]-a[i],d=Math.abs(s);
    step[i]=s;tiles[j]+=d;n[j]++;mean+=d;
    if(d>=16)hit++;
    if(prior&&s*prior[i]<0)reversal+=Math.min(d,Math.abs(prior[i]));
  }
  for(let j=0;j<tiles.length;j++)tiles[j]/=n[j];
  return {step,tiles,mean:mean/a.length,changed:hit/a.length,reversal:reversal/a.length};
}
const median=values=>timing(values).median;
const total=a=>a.reduce((x,y)=>x+y,0);
const sum=(a,b)=>a.map((v,i)=>v+b[i]);
function summary(s,idx){
  const r=s[idx],p=s[idx-1];
  const lods=r.lods.reduce(sum,[0,0,0]),plants=total(r.plants),prev=p?.lods.reduce(sum,[0,0,0]);
  return {plants,lods,calls:r.calls,triangles:r.triangles,tufts:r.tufts||0,gpu:r.gpu,cpu:r.cpu,
    churn:p?total(lods.map((v,i)=>Math.abs(v-prev[i]))):0,tilesChanged:!!p&&r.cells!==p.cells};
}
function anomaly(samples,value,floor){
  const mid=median(samples),mad=median(samples.map(x=>Math.abs(x-mid)));
  return value>mid+Math.max(floor,6*mad,.35*mid);
}
export function verifyPair(a,b){
  for(const r of [a,b]){
    check(r.pending===0&&!r.blocked&&!r.glError,"Incomplete moving frame");
    check(Number.isFinite(r.guide)&&r.projection?.length===14&&r.projection.every(Number.isFinite)&&r.cells,"Missing registration");
    check(Number.isFinite(r.cpu)&&r.cpu>=0&&(r.gpu===null||Number.isFinite(r.gpu)&&r.gpu>=0),"Bad draw time");
  }
  for(const key of ["w","h","m","phase","guide","cells"])check(a[key]===b[key],"Changed "+key);
  check(a.projection.every((v,i)=>v===b.projection[i]),"Changed camera projection");
}

// Separate movement common to both captures from movement of the proposed contribution.
// Every clip starts a fresh history so a station jump cannot masquerade as a pop.
export function scoreClip(control,trial){
  check(control.length===trial.length&&trial.length>=5,"Incomplete clip");
  const history={},metrics=[],out=[];
  for(let i=0;i<trial.length;i++){
    const a=control[i],b=trial[i];
    verifyPair(a,b);
    const w=Math.ceil(a.w/2),h=Math.ceil(a.h/2);
    check(a.luma.length===w*h&&b.luma.length===w*h,"Missing frame detail");
    const delta=Int16Array.from(a.luma,(v,j)=>b.luma[j]-v);
    const row={i,m:a.m,phase:a.phase,control:summary(control,i),trial:summary(trial,i),flags:[],jerk:0};
    const local={};
    for(const [key,sample] of [["base",a.luma],["candidate",b.luma],["effect",delta]]){
      const prev=history[key],step=prev?temporal(prev.sample,sample,w,h,prev.step):null;
      if(step){
        local[key]=step.tiles;
        row[key]={mean:step.mean,changed:step.changed,reversal:step.reversal};
      }
      history[key]={sample,step:step?.step};
    }
    if(i>=2){
      const forward=s=>s.projection.slice(3,6);
      const f=forward(a),p=forward(control[i-1]),q=forward(control[i-2]);
      row.jerk=Math.hypot(...f.map((v,j)=>v-2*p[j]+q[j]))*180/Math.PI;
    }
    metrics.push(local);out.push(row);
  }
  const steps=out.slice(1);
  for(const r of steps){
    for(const k of ["base","candidate","effect"]){
      const values=steps.map(s=>s[k].mean);
      if(anomaly(values,r[k].mean,k==="effect"?.5:1))r.flags.push(k+" jump");
      if(r.i>=2&&anomaly(steps.slice(1).map(s=>s[k].reversal),r[k].reversal,k==="effect"?.3:.65))r.flags.push(k+" reversal");
    }
    if(r.i>=2&&anomaly(steps.slice(1).map(s=>s.jerk),r.jerk,.06))r.flags.push("camera curvature");
    let peak=0,cell=0;
    for(const [j,v] of metrics[r.i].effect.entries()){
      const excess=v-median(metrics.slice(1).map(s=>s.effect[j]));
      if(excess>peak){peak=excess;cell=j;}
    }
    r.peak={excess:peak,col:cell%cols,row:Math.floor(cell/cols)};
    if(peak>8)r.flags.push("local effect");
    if(anomaly(steps.map(s=>s.trial.churn),r.trial.churn,80))r.flags.push("LOD count step");
  }
  return out;
}
