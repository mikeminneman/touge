// Pure measurements for private matched WebGL reviews. All image coordinates use a top-left origin.
import {stations} from "./growth-model.mjs";

export const baseline="mode=after&air=1&trees=1&woods=1&fields=1&paving=1&ridge=1";
const settings={
  mode:["after","before","bare"],habitat:["off","thickets"],shade:["1","0"],
  trees:["1","0"],air:["1","0"],woods:["1","0"],fields:["1","0"],paving:["1","0"],
  ridge:["1","0"],botany:["1","0"],sun:["overhead","low","july"],ref:["v9","base"],
  leaf:["1","0"],distance:["1","0"],bamboo:["1","0"],broad:["1","0"],edge:["1","0"],
  verge:["1","0"],blades:["1","0"],water:["1","0"],lake:["1","0"],wetGrain:["1","0"],impacts:["1","0"],clouds:["1","0"],horizon:["1","0"],
  bank:["1","0"],shelf:["1","0"],weather:["damp","mist","shower"],sectors:["1","0"],
  cutface:["1","0"],mirror:["1","0"],foliage:["1","0"],tips:["1","0"],grain:["1","0"],
  flank:["1","0"],asphalt:["1","0"],rain:["1","0"],horizon2:["1","0"],horizon3:["1","0"],horizon4:["1","0"],horizonCache:["1","0"],filmEdges:["1","0"],matGap:["1","0"],cast:["1","0"],course:["1","0"],branchcut:["1","0"],ink:["1","0"],rim:["1","0"],sprays:["1","0"],ridgeHedge:["1","0"],meadow:["1","0"],meadowSoft:["1","0"],hollow:["1","0"],wire:["1","0"],shoulder2:["1","0"],shoulder:["1","0"],landmark:["1","0"],footing:["1","0"],threshold:["1","0"],glass:["1","0"],gain:["1","0"],brush:["1","0"],soilface:["1","0"],autumnVista:["1","0"],autumnZones:["1","0"],autumn:["1","0"],atlasEdges:["1","0"],cardEdges:["1","0"],wetAprons:["1","0"],second:["1","0"],stand:["1","0"],runoff:["1","0"],mikuni:["1","0"],mikuniChip:["1","0"],
  hakone:["1","0"],plinth:["1","0"],toe:["1","0"],relief:["1","0"],litter:["1","0"],stone:["1","0"],rubble:["1","0"],ledge:["1","0"],terrace:["1","0"],returnTrees:["1","0"],crest:["1","0"],round:["1","0"],aggregate:["1","0"],small:["1","0"],
  cloudDome:["0","1"],cloudLight:["0","1"],soil:["0","1"],radiance:["0","1"],trim:["0","1"],damped:["0","1"],roll:["0","1"],taper:["0","1"],canopy:["0","1"],canopyFine:["0","1"],reliefFine:["0","1"],reliefJoin:["0","1"],reliefEdge:["0","1"],litterFine:["0","1"],feather:["0","1","2"],cover:["0","1","2"],tufts:["1","0"],fineTufts:["1","0"],understory:["1","0"],wetTips:["1","0"],cycle:["1","0"],front:["1","0"],veil:["1","0"],valley:["1","0"]
};

export function query(input=""){
  const result=new URLSearchParams(baseline),seen=new Set();
  for(const [key,value] of new URLSearchParams(input)){
    if(!/^[a-z][A-Za-z0-9_-]{0,31}$/.test(key)||!/^[A-Za-z0-9_.-]{1,48}$/.test(value)||
       ["m","yaw","pitch","fov","height","side","lateral","width","resolution","speed","split",
         "filter","constraint","decisions","limit","constructor","prototype"].includes(key)||seen.has(key)||
       (Object.hasOwn(settings,key)&&!settings[key].includes(value)))throw Error("Invalid or repeated setting "+key);
    if(["wind","phase"].includes(key)&&(!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(value)||+value>(key==="wind"?1:64)))
      throw Error("Wind strength must be 0–1 and phase 0–64");
    seen.add(key);result.set(key,value);
  }
  if(["stone","rubble","ledge","terrace"].filter(k=>result.get(k)==="1").length>1)throw Error("Choose one southern wall");
  if(result.get("plinth")==="1"&&result.get("toe")==="1")throw Error("Choose one wall study");
  if(result.get("habitat")==="thickets"&&result.get("mode")!=="after")throw Error("Habitat requires candidate mode");
  if(result.get("shoulder")==="1"&&result.get("shoulder2")==="1")throw Error("Choose one verge blend");
  if(result.get("autumnVista")==="1"&&result.get("autumnZones")!=="1")throw Error("Autumn hills require autumn woodland");
  if(result.get("autumn")==="1"&&result.get("autumnZones")==="1")throw Error("Choose one autumn treatment");
  if(["bamboo","broad","edge","ridgeHedge","sprays"].filter(k=>result.get(k)==="1").length>1)throw Error("Choose one shrub profile");
  if(result.get("rain")==="1"&&result.get("weather")!=="shower")throw Error("Falling rain requires a shower");
  if((result.get("glass")==="1"||result.get("gain")==="1")&&result.get("landmark")!=="1")throw Error("Load the facade study first");
  if(result.get("impacts")==="1"&&(result.get("weather")!=="shower"||result.get("rain")!=="1"||result.get("mirror")!=="1"))throw Error("Impacts require falling rain and reflections");
  if(result.get("lake")==="1"&&result.get("water")!=="1")throw Error("Shore reflections require lake ripples");
  if(result.get("valley")==="1"&&result.get("weather")!=="mist")throw Error("Valley mist requires low cloud");
  if(result.get("veil")==="1"&&result.get("front")!=="1")throw Error("Rain haze requires a moving shower");
  if(result.get("front")==="1"&&result.get("cycle")!=="1")throw Error("Moving shower requires a cycle");
  if(result.get("cycle")==="1"&&result.get("weather")!=="shower")throw Error("Cycle requires a shower");
  if(result.get("blades")==="1"&&(result.get("tufts")==="1"||result.get("fineTufts")==="1"||result.get("roll")==="1"))throw Error("Choose a single grass detail");
  if(["horizon","horizon2","horizon3","horizon4","horizonCache"].filter(k=>result.get(k)==="1").length>1)throw Error("Choose a single horizon");
  if((+result.get("wind")>0||result.get("rain")==="1"||result.get("cycle")==="1")&&!result.has("phase"))result.set("phase","0");
  result.sort();
  return result.toString();
}

export function poses(input="7,10,12"){
  const all=[...stations,["Inside bend",7999.63,0,-4],["Left turn",11742,0,-4],
    ["Minami approach",11708,0,-4],["Minami forward",11310,0,-4],["Summit bend",11730.69,0,-4],
    ["Minami straight",11250,0,-4]];
  const groups={all:all.map((_,i)=>i),stations:stations.map((_,i)=>i),bends:[18,19,20,21,22,23]};
  const ids=Object.hasOwn(groups,input)?groups[input]:input.split(",");
  if(ids.some(i=>!/^(0|[1-9]\d?)$/.test(i)||!all[i])||new Set(ids).size!==ids.length)throw Error("Choose distinct pose IDs from 0 to 23");
  return ids.map(i=>{
    const [name,m,yaw,pitch]=all[i];return {id:+i,name,m,yaw,pitch,height:1.4,lateral:-1.45,fov:81};
  });
}

export function timing(values){
  if(!values.length)return null;
  if(!values.every(x=>Number.isFinite(x)&&x>=0))throw Error("Invalid timing sample");
  const sorted=values.slice().sort((a,b)=>a-b),n=sorted.length;
  return {n,median:(sorted[(n-1)>>1]+sorted[n>>1])/2,p95:sorted[Math.ceil(.95*n)-1]};
}

export function difference(a,b,w,h,threshold=8){
  if(![w,h,threshold].every(Number.isInteger)||Math.min(w,h,threshold)<1||threshold>255||
     a.length!==w*h*4||b.length!==a.length)throw Error("Invalid paired RGBA inputs");
  const mask=new Uint8Array(a.length),tiles=Array.from({length:9},()=>({n:0,changed:0}));
  const stats=[a,b].map(()=>({lo:255,hi:0,magenta:0,extreme:0}));
  let exact=0,changed=0,strong=0,mean=0,light=0,max=0;
  const n=w*h;
  for(let j=0;j<2;j++){
    const s=stats[j],data=j?b:a;
    for(let i=0;i<a.length;i+=4){
      const r=data[i],g=data[i+1],z=data[i+2],l=.2126*r+.7152*g+.0722*z;
      s.lo=Math.min(s.lo,l);s.hi=Math.max(s.hi,l);
      if(r>235&&z>235&&g<25)s.magenta++;
      if(l<2||l>253)s.extreme++;
    }
    s.blank=s.hi-s.lo<4||s.extreme/n>.999;
  }
  for(let y=0,i=0;y<h;y++)for(let x=0;x<w;x++,i+=4){
    const tile=tiles[Math.floor(3*y/h)*3+Math.floor(3*x/w)];tile.n++;
    const r=b[i]-a[i],g=b[i+1]-a[i+1],z=b[i+2]-a[i+2],d=Math.max(Math.abs(r),Math.abs(g),Math.abs(z));
    max=Math.max(max,d);mean+=d;
    light+=.2126*r+.7152*g+.0722*z;
    if(!d)continue;
    exact++;
    if(d<threshold)continue;
    changed++;tile.changed++;
    const high=d>=Math.max(32,threshold*2);
    if(high)strong++;
    mask[i]=high?255:31;mask[i+1]=high?140:228;mask[i+2]=high?42:236;mask[i+3]=226;
  }
  return {mask,metrics:{n,threshold,exact,changed,strong,max,mean:mean/n,light:light/n,tiles,stats}};
}

export function visibility(a,b){
  if(a.length!==b.length)throw Error("Inconsistent visibility samples");
  const lost=[],gained=[];
  let eligible=0;
  a.forEach((v,i)=>{
    if((v===null)!==(b[i]===null))throw Error("Inconsistent probe projection");
    if(v===null)return;
    eligible++;
    if(v&&!b[i])lost.push(10+i);
    if(!v&&b[i])gained.push(10+i);
  });
  return {eligible,lost,gained};
}

// A missing sample is out of frustum. It never counts as an occluded target.
export const lanes=[-1.45,0,1.45].flatMap(lateral=>[.4,1.2].map(height=>({lateral,height})));
export const bands=[[10,40],[41,55]];
export function compareProbes(reference,variant){
  if(reference.length!==lanes.length*46||reference.length!==variant.length)throw Error("Expected 276 probe pairs");
  const each=lanes.map(({lateral,height},i)=>{
    const points=[];
    for(let d=10;d<=55;d++){
      const index=i*46+d-10,a=reference[index],b=variant[index];
      if((a===null)!==(b===null))throw Error("Mismatched sight projection");
      if(a===null){points.push({d,result:"outside"});continue;}
      if(typeof a!=="boolean"||typeof b!=="boolean")throw Error("Expected visibility boolean");
      points.push({d,result:a?(b?"clear":"lost"):(b?"gained":"blocked")});
    }
    const ranges=bands.map(([from,to])=>{
      const group=points.filter(p=>p.d>=from&&p.d<=to);
      const list=key=>group.filter(p=>p.result===key).map(p=>p.d);
      const outside=list("outside"),blocked=list("blocked"),lost=list("lost"),gained=list("gained");
      return {from,to,eligible:group.length-outside.length,outside,blocked,lost,gained,
        refMisses:blocked.length+gained.length,variantMisses:blocked.length+lost.length};
    });
    return {lateral,height,ranges};
  });
  return {each,totals:tallyProbes(each)};
}
export function tallyProbes(series){
  return bands.map(([from,to],i)=>{
    const sums={from,to,eligible:0,outside:0,refMisses:0,variantMisses:0,lost:0,gained:0,blocked:0};
    for(const item of series){
      const band=item.ranges[i];
      if(band.from!==from||band.to!==to)throw Error("Wrong distance band");
      for(const key of ["eligible","refMisses","variantMisses"])sums[key]+=band[key];
      for(const key of ["outside","lost","gained","blocked"])sums[key]+=band[key].length;
    }
    return sums;
  });
}
