// Immutable packet and view contracts for the local Skyline Detailed review.
import {dampHeading} from "./sky-damping.mjs";
import {camera,clamp} from "./stage-model.mjs";
import {matching} from "./art-stream.mjs";
import {weatherModes} from "./sky-weather.mjs";
import {conversion,planes} from "./art-pass-model.mjs";

export const root="generated/projects/skyline/growth/";
export const length=13596.883177445034;
export const stations=[
  ["Start lights",0,0,-4],["Nagao rise",105,-22,-6],["Upper bank",330,24,-6],
  ["Toll approach",483,0,-4],["Rock cut",950,10,-5],["Forest wall",2580,-25,-5],
  ["Fuji opening",3430,33,2],["Shaded bank",5700,-16,-6],["Second cut",6410,-22,-6],
  ["Mikuni",6840,20,-4],["S bends",8340,0,-3],["Pull-off",10710,-60,-4],
  ["Minami",11250,-39,-10],["Lake opening",11940,-66,0],
  ["Toll station",12670,0,-3],["Final ridge",13540,-50,-2],["Finish",length,0,-3],
  ["Minami verge",11222,-39,-10]
];
export const treatments=["before","after","split","bare"];
export function check(ok,message){if(!ok)throw Error(message);}
export function verify(meta){
  check(meta?.version===1&&meta.release==="4.201"&&meta.frame==="a4d5ebe7fbf8424ccc68"&&
    meta.mesh==="6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"&&
    meta.length===length&&meta.cell===128&&meta.stride===36&&meta.vertices===28&&
    meta.parent?.total===26632&&meta.models?.length===(meta.mats?29:meta.hedges?26:24)&&meta.models[0]==="touge_susuki_cover"&&
    meta.models[23]==="acrmg_decor_silverbirch14","Rebuild the local Detailed review. Registration differs.");
  if(meta.hedges)check(meta.hedges.sha256==="359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"&&
    meta.models[24]==="touge_hedge_bamboo"&&meta.models[25]==="touge_hedge_coppice","Changed shrub models");
  if(meta.mats)check(meta.mats.sha256==="37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"&&meta.models.slice(26).join("/")===
    "touge_mat_skirt/touge_mat_leaf/touge_mat_straw","Changed verge models");
  if(meta.habitat){
    check(meta.proposal&&meta.habitat.type==="summit-review"&&meta.habitat.default===false&&
      (meta.proposal.ranges?.length||0)+meta.habitat.ranges.length<=64&&
      Object.keys(meta.habitat.models).every(name=>meta.models.indexOf(name)>=24),"Wrong habitat study");
  }
  for(const layer of [meta.parent,meta.proposal,meta.habitat].filter(Boolean)){
    const ranges=layer.ranges||[];
    check(ranges.length<=64&&ranges.every(([a,b])=>Number.isFinite(a)&&Number.isFinite(b)&&
      a>=0&&b>a&&b<=20000),"Invalid fade ranges");
    let total=0;
    for(const p of layer.cells){
      if(ranges.length)check(ranges.some(([a,b])=>b===p.reach),"Missing streaming radius");
      check(p.xy.length===2&&p.xy.every(Number.isInteger)&&p.n>0&&p.n*36===p.size,"Invalid vegetation packet");
      total+=p.n;
    }
    check(total===layer.total&&total===Object.values(layer.counts).reduce((a,b)=>a+b,0),"Incomplete vegetation");
  }
  let faces=0;
  for(const p of meta.terrain){
    let bytes=0;
    for(const [slot,n,k,...box] of p.parts){
      check(slot>=1&&slot<=38&&slot!==4&&n>0&&k>0&&k%3===0&&box.length===6&&box.every(Number.isFinite),"Bad terrain section");
      bytes+=n*28+k*4;faces+=k/3;
    }
    check(bytes===p.size,"Truncated terrain");
  }
  check(faces===2985777&&meta.terrain.filter(p=>p.id==="sky").length===1,"Missing terrain");
  return meta;
}
export function viewState(query,hasStudy,hasHabitat=false){
  const q=new URLSearchParams(query);
  const num=(key,b,lo,hi)=>q.has(key)&&Number.isFinite(Number(q.get(key)))?clamp(Number(q.get(key)),lo,hi):b;
  const wanted=q.get("mode");
  return {m:num("m",105,0,length),yaw:num("yaw",0,-180,180),pitch:num("pitch",-4,-48,38),
    height:num("height",1.4,.55,14),lateral:num("side",-1.45,-4,4),fov:num("fov",81,42,108),
    speed:num("speed",60,15,150),damped:q.get("damped")==="1",split:num("split",50,0,100),
    mode:treatments.includes(wanted)&&(hasStudy||["before","bare"].includes(wanted))?wanted:hasStudy?"split":"before",
    trees:q.get("trees")!=="0",air:q.get("air")!=="0",woods:q.get("woods")==="1",
    fields:hasStudy&&q.get("fields")==="1",
    ridge:q.get("ridge")!=="0",
    paving:hasStudy&&q.get("paving")==="1",
    threshold:hasStudy&&q.get("paving")==="1"&&q.get("threshold")==="1",
    mikuni:hasStudy&&(q.get("mikuni")==="1"||q.get("mikuniChip")==="1"),
    mikuniChip:hasStudy&&q.get("mikuniChip")==="1",
    botany:hasStudy&&q.get("botany")==="1",
    ref:hasStudy&&q.get("ref")==="v9"?"v9":"base",
    leaf:hasStudy&&q.get("leaf")==="1",
    matGap:hasStudy&&q.get("matGap")==="1",
    cast:hasStudy&&q.get("cast")==="1"&&q.get("distance")==="1"&&q.get("cloudDome")==="1",
    distance:hasStudy&&q.get("distance")==="1",
    water:hasStudy&&q.get("water")==="1",
    lake:hasStudy&&q.get("water")==="1"&&q.get("lake")==="1",
    wetGrain:hasStudy&&q.get("wetGrain")==="1",
    blades:hasStudy&&q.get("blades")==="1"&&q.get("tufts")!=="1"&&q.get("fineTufts")!=="1"&&q.get("roll")!=="1",
    canopy:hasStudy&&q.get("trees")!=="0"&&(q.get("canopy")==="1"||q.get("canopyFine")==="1"||q.get("taper")==="1"||q.get("trim")==="1"),
    canopyFine:hasStudy&&q.get("trees")!=="0"&&(q.get("canopyFine")==="1"||q.get("taper")==="1"||q.get("trim")==="1"),
    trim:hasStudy&&q.get("trees")!=="0"&&q.get("trim")==="1",
    taper:hasStudy&&q.get("trees")!=="0"&&q.get("taper")==="1"&&q.get("trim")!=="1",
    cover:hasStudy&&["1","2"].includes(q.get("cover"))?+q.get("cover"):0,
    feather:hasStudy&&["1","2"].includes(q.get("feather"))?+q.get("feather"):0,
    understory:hasStudy&&(q.get("understory")==="1"||q.get("wetTips")==="1"),
    wetTips:hasStudy&&q.get("wetTips")==="1",
    tufts:hasStudy&&(q.get("tufts")==="1"||q.get("fineTufts")==="1"||q.get("roll")==="1"),
    fineTufts:hasStudy&&(q.get("fineTufts")==="1"||q.get("roll")==="1"),
    roll:hasStudy&&q.get("roll")==="1",
    verge:hasStudy&&q.get("verge")==="1",
    soil:hasStudy&&q.get("soil")==="1",
    radiance:hasStudy&&q.get("radiance")==="1",
    clouds:hasStudy&&(q.get("clouds")==="1"||q.get("cloudLight")==="1"||q.get("cloudDome")==="1"),
    cloudLight:hasStudy&&(q.get("cloudLight")==="1"||q.get("cloudDome")==="1"),
    cloudDome:hasStudy&&q.get("cloudDome")==="1",
    horizon:hasStudy&&q.get("horizonCache")!=="1"&&q.get("horizon4")!=="1"&&q.get("horizon")==="1"&&q.get("horizon2")!=="1"&&q.get("horizon3")!=="1",
    horizon2:hasStudy&&q.get("horizonCache")!=="1"&&q.get("horizon4")!=="1"&&q.get("horizon2")==="1"&&q.get("horizon3")!=="1",
    horizon3:hasStudy&&q.get("horizonCache")!=="1"&&q.get("horizon4")!=="1"&&q.get("horizon3")==="1",
    horizonCache:hasStudy&&q.get("horizonCache")==="1",
    horizon4:hasStudy&&q.get("horizonCache")!=="1"&&q.get("horizon4")==="1",
    sectors:hasStudy&&(q.get("sectors")==="1"||q.get("hakone")==="1"),
    hakone:hasStudy&&q.get("hakone")==="1",
    crest:hasStudy&&q.get("crest")==="1",
    course:hasStudy&&q.get("asphalt")==="1"&&q.get("course")==="1",
    ink:hasStudy&&q.get("ink")==="1",
    rim:hasStudy&&q.get("rim")==="1",
    returnTrees:hasStudy&&q.get("returnTrees")==="1",
    terrace:hasStudy&&q.get("terrace")==="1",
    ledge:hasStudy&&q.get("ledge")==="1"&&q.get("terrace")!=="1",
    rubble:hasStudy&&q.get("rubble")==="1"&&q.get("ledge")!=="1"&&q.get("terrace")!=="1",
    stone:hasStudy&&q.get("stone")==="1"&&q.get("rubble")!=="1"&&q.get("ledge")!=="1"&&q.get("terrace")!=="1",
    toe:hasStudy&&q.get("toe")==="1",
    relief:hasStudy&&["relief","reliefFine","reliefJoin","reliefEdge"].some(k=>q.get(k)==="1"),
    reliefFine:hasStudy&&["reliefFine","reliefJoin","reliefEdge"].some(k=>q.get(k)==="1"),
    reliefJoin:hasStudy&&(q.get("reliefJoin")==="1"||q.get("reliefEdge")==="1"),
    reliefEdge:hasStudy&&q.get("reliefEdge")==="1",
    litter:hasStudy&&(q.get("litter")==="1"||q.get("litterFine")==="1"),
    litterFine:hasStudy&&q.get("litterFine")==="1",
    plinth:hasStudy&&q.get("plinth")==="1"&&q.get("toe")!=="1",
    bank:hasStudy&&q.get("bank")==="1",
    shelf:hasStudy&&q.get("shelf")==="1",
    weather:hasStudy&&weatherModes.includes(q.get("weather"))?q.get("weather"):"",
    meadow:hasStudy&&(q.get("meadow")==="1"||q.get("meadowSoft")==="1"),
    meadowSoft:hasStudy&&q.get("meadowSoft")==="1",
    second:hasStudy&&q.get("second")==="1",
    stand:hasStudy&&q.get("stand")==="1",
    brush:hasStudy&&q.get("brush")==="1",
    soilface:hasStudy&&q.get("soilface")==="1",
    footing:hasStudy&&q.get("landmark")==="1"&&q.get("footing")==="1",
    glass:hasStudy&&q.get("landmark")==="1"&&q.get("glass")==="1",
    gain:hasStudy&&q.get("landmark")==="1"&&q.get("gain")==="1",
    landmark:hasStudy&&q.get("landmark")==="1",
    autumnVista:hasStudy&&q.get("autumnVista")==="1"&&q.get("autumnZones")==="1",
    hollow:hasStudy&&q.get("hollow")==="1",
    shoulder2:hasStudy&&q.get("shoulder2")==="1",
    shoulder:hasStudy&&q.get("shoulder2")!=="1"&&q.get("shoulder")==="1",
    wire:hasStudy&&q.get("wire")==="1",
    autumnZones:hasStudy&&q.get("autumnZones")==="1",
    autumn:hasStudy&&q.get("autumn")==="1"&&q.get("autumnZones")!=="1",
    atlasEdges:hasStudy&&q.get("atlasEdges")==="1",
    cardEdges:hasStudy&&q.get("cardEdges")==="1",
    wetAprons:hasStudy&&q.get("wetAprons")==="1",
    runoff:hasStudy&&q.get("runoff")==="1",
    impacts:hasStudy&&q.get("impacts")==="1"&&q.get("mirror")==="1"&&q.get("rain")==="1"&&q.get("weather")==="shower",
    filmEdges:hasStudy&&q.get("mirror")==="1"&&q.get("filmEdges")==="1",
    mirror:hasStudy&&q.get("mirror")==="1",
    rain:hasStudy&&q.get("rain")==="1"&&q.get("weather")==="shower",
    cycle:hasStudy&&q.get("cycle")==="1"&&q.get("weather")==="shower",
    valley:hasStudy&&q.get("valley")==="1"&&q.get("weather")==="mist",
    veil:hasStudy&&q.get("veil")==="1"&&q.get("front")==="1"&&q.get("cycle")==="1"&&q.get("weather")==="shower",
    front:hasStudy&&q.get("front")==="1"&&q.get("cycle")==="1"&&q.get("weather")==="shower",
    cutface:hasStudy&&q.get("cutface")==="1",
    foliage:hasStudy&&q.get("foliage")==="1",
    bamboo:hasStudy&&q.get("sprays")!=="1"&&q.get("bamboo")==="1"&&q.get("broad")!=="1"&&q.get("edge")!=="1"&&q.get("ridgeHedge")!=="1",
    broad:hasStudy&&q.get("sprays")!=="1"&&q.get("broad")==="1"&&q.get("edge")!=="1"&&q.get("ridgeHedge")!=="1",
    branchcut:hasStudy&&q.get("sprays")==="1"&&q.get("branchcut")==="1",
    sprays:hasStudy&&q.get("sprays")==="1",
    ridgeHedge:hasStudy&&q.get("sprays")!=="1"&&q.get("ridgeHedge")==="1",
    edge:hasStudy&&q.get("sprays")!=="1"&&q.get("edge")==="1"&&q.get("ridgeHedge")!=="1",
    sun:hasStudy&&["overhead","low","july"].includes(q.get("sun"))?q.get("sun"):"",
    wind:hasStudy?num("wind",0,0,1):0,phase:num("phase",0,0,64),
    animate:hasStudy&&!q.has("phase")&&(num("wind",0,0,1)>0||((q.get("rain")==="1"||q.get("cycle")==="1")&&q.get("weather")==="shower")),
    habitat:hasHabitat&&q.get("habitat")==="thickets"&&!["before","bare"].includes(wanted),
    tips:hasStudy&&q.get("tips")==="1",
    grain:hasStudy&&q.get("grain")==="1",
    asphalt:hasStudy&&q.get("asphalt")==="1",
    flank:hasStudy&&q.get("flank")==="1",
    round:hasStudy&&q.get("round")==="1",
    small:hasStudy&&q.get("small")==="1",
    aggregate:hasStudy&&q.get("aggregate")==="1",
    shadows:q.get("shade")!=="0",resolution:num("width",1440,720,2560)};
}
// Clock time is omitted from live navigation. A shared snapshot needs
// an explicit phase, even if the weather loop happens to be at zero.
export function snapshotURL(state){
  return viewURL({...state,animate:false});
}
export function viewURL(state){
  const q=new URLSearchParams();
  for(const [name,key] of Object.entries({m:"m",yaw:"yaw",pitch:"pitch",height:"height",side:"lateral",
    fov:"fov",speed:"speed",split:"split",width:"resolution"}))q.set(name,+state[key].toFixed(3));
  q.set("mode",state.mode);if(!state.shadows)q.set("shade","0");
  q.set("trees",state.trees?"1":"0");
  q.set("air",state.air?"1":"0");
  if(state.woods)q.set("woods","1");
  if(state.ridge===false)q.set("ridge","0");
  if(state.fields)q.set("fields","1");
  if(state.paving)q.set("paving","1");
  if(state.paving&&state.threshold)q.set("threshold","1");
  if(state.mikuni)q.set("mikuni","1");
  if(state.mikuni&&state.mikuniChip)q.set("mikuniChip","1");
  if(state.botany)q.set("botany","1");
  if(state.ref==="v9")q.set("ref","v9");
  if(state.leaf)q.set("leaf","1");
  if(state.matGap)q.set("matGap","1");
  if(state.cast&&state.distance&&state.cloudDome&&state.clouds&&state.cloudLight)q.set("cast","1");
  if(state.distance)q.set("distance","1");
  if(state.water)q.set("water","1");
  if(state.water&&state.lake)q.set("lake","1");
  if(state.wetGrain)q.set("wetGrain","1");
  if(state.damped)q.set("damped","1");
  if(state.trim&&state.canopy&&state.canopyFine&&state.trees)q.set("trim","1");
  if(state.taper&&state.canopy&&state.canopyFine&&state.trees)q.set("taper","1");
  if(state.roll&&state.tufts&&state.fineTufts)q.set("roll","1");
  if(state.canopy&&state.trees)q.set("canopy","1");
  if(state.canopyFine&&state.canopy&&state.trees)q.set("canopyFine","1");
  if(state.cover)q.set("cover",state.cover);
  if(state.feather)q.set("feather",state.feather);
  if(state.understory)q.set("understory","1");
  if(state.wetTips&&state.understory)q.set("wetTips","1");
  if(state.tufts)q.set("tufts","1");
  if(state.fineTufts&&state.tufts)q.set("fineTufts","1");
  else if(state.blades)q.set("blades","1");
  if(state.verge)q.set("verge","1");
  if(state.clouds)q.set("clouds","1");
  if(state.clouds&&state.cloudLight)q.set("cloudLight","1");
  if(state.clouds&&state.cloudLight&&state.cloudDome)q.set("cloudDome","1");
  if(state.soil)q.set("soil","1");
  if(state.radiance)q.set("radiance","1");
  if(state.horizon2)q.set("horizon2","1");
  if(state.horizon3)q.set("horizon3","1");
  if(state.horizonCache)q.set("horizonCache","1");
  else if(state.horizon4)q.set("horizon4","1");
  else if(state.horizon)q.set("horizon","1");
  if(state.sectors)q.set("sectors","1");
  if(state.hakone)q.set("hakone","1");
  if(state.crest)q.set("crest","1");
  if(state.course&&state.asphalt)q.set("course","1");
  if(state.ink)q.set("ink","1");
  if(state.rim)q.set("rim","1");
  if(state.returnTrees)q.set("returnTrees","1");
  if(state.terrace)q.set("terrace","1");
  else if(state.ledge)q.set("ledge","1");
  else if(state.rubble)q.set("rubble","1");
  else if(state.stone)q.set("stone","1");
  if(state.toe)q.set("toe","1");
  if(state.relief)q.set("relief","1");
  if(state.relief&&state.reliefFine){
    q.set("reliefFine","1");
    if(state.reliefJoin)q.set("reliefJoin","1");
    if(state.reliefJoin&&state.reliefEdge)q.set("reliefEdge","1");
  }
  if(state.litter)q.set("litter","1");
  if(state.litter&&state.litterFine)q.set("litterFine","1");
  if(state.plinth)q.set("plinth","1");
  if(state.bank)q.set("bank","1");
  if(state.shelf)q.set("shelf","1");
  if(state.weather)q.set("weather",state.weather);
  if(state.second)q.set("second","1");
  if(state.stand)q.set("stand","1");
  if(state.landmark)q.set("landmark","1");
  if(state.landmark&&state.footing)q.set("footing","1");
  if(state.landmark&&state.glass)q.set("glass","1");
  if(state.landmark&&state.gain)q.set("gain","1");
  if(state.brush)q.set("brush","1");
  if(state.soilface)q.set("soilface","1");
  if(state.autumnZones&&state.autumnVista)q.set("autumnVista","1");
  if(state.hollow)q.set("hollow","1");
  if(state.shoulder2)q.set("shoulder2","1");
  if(state.shoulder)q.set("shoulder","1");
  if(state.wire)q.set("wire","1");
  if(state.autumnZones)q.set("autumnZones","1");
  if(state.autumn)q.set("autumn","1");
  if(state.atlasEdges)q.set("atlasEdges","1");
  if(state.cardEdges)q.set("cardEdges","1");
  if(state.wetAprons)q.set("wetAprons","1");
  if(state.runoff)q.set("runoff","1");
  if(state.meadow)q.set("meadow","1");
  if(state.meadow&&state.meadowSoft)q.set("meadowSoft","1");
  if(state.valley&&state.weather==="mist")q.set("valley","1");
  if(state.mirror&&state.filmEdges)q.set("filmEdges","1");
  if(state.mirror)q.set("mirror","1");
  if(state.mirror&&state.impacts&&state.rain&&state.weather==="shower")q.set("impacts","1");
  if(state.rain&&state.weather==="shower")q.set("rain","1");
  if(state.cycle&&state.weather==="shower"){
    q.set("cycle","1");
    if(state.front)q.set("front","1");
    if(state.front&&state.veil)q.set("veil","1");
  }
  if(state.cutface)q.set("cutface","1");
  if(state.foliage)q.set("foliage","1");
  if(state.tips)q.set("tips","1");
  if(state.grain)q.set("grain","1");
  if(state.asphalt)q.set("asphalt","1");
  if(state.flank)q.set("flank","1");
  if(state.round)q.set("round","1");
  if(state.small)q.set("small","1");
  if(state.aggregate)q.set("aggregate","1");
  if(state.bamboo)q.set("bamboo","1");
  if(state.broad)q.set("broad","1");
  if(state.sprays&&state.branchcut)q.set("branchcut","1");
  if(state.sprays)q.set("sprays","1");
  if(state.ridgeHedge)q.set("ridgeHedge","1");
  else if(state.edge)q.set("edge","1");
  if(state.sun)q.set("sun",state.sun);
  if(state.wind)q.set("wind",state.wind);
  if(!state.animate&&(state.wind||state.phase||state.rain||state.cycle))q.set("phase",+state.phase.toFixed(3));
  if(showHabitat(state))q.set("habitat","thickets");
  if(state.filter){
    q.set("decisions",state.filter);
    if(state.constraint)q.set("limit",state.constraint);
  }
  return "?"+q;
}
export function showHabitat(state){
  return !!(state.habitat&&["split","after"].includes(state.mode));
}
export function drive(buffer){
  const data=new Float64Array(buffer),path=[];
  check(data.length===6*17491,"Wrong drive length");
  for(let i=0;i<data.length;i+=6){
    const row=Array.from(data.subarray(i,i+6));
    check(row.every(Number.isFinite)&&(!i||(row[0]>data[i-6]&&row[4]>data[i-2])),"Non-monotonic guide");
    path.push(row);
  }
  check(path[0][4]<0&&path.at(-1)[4]>length,"Missing start or finish");
  return path;
}
export function viewpoint(path,state,aspect){
  const guide=conversion(path,state.m,4,0);
  const raw=camera(path,guide,state);
  const pose=state.damped?dampHeading(path,state.m,raw,length):raw;
  const tx=Math.tan(state.fov*Math.PI/360),ty=tx/aspect;
  return {...pose,guide,tx,ty,rx:Math.hypot(tx,1),ry:Math.hypot(ty,1),clip:planes(pose,tx,ty)};
}
export function sideDistance(x,y,[x0,y0,,x1,y1]){
  return Math.hypot(Math.max(0,x0-x,x-x1),Math.max(0,y0-y,y-y1));
}
export function stationRow(meta,guide){
  return meta.windows.find(r=>guide>=r.from&&guide<r.to)??meta.windows.at(-1);
}
export function packInfo(record){
  if(record.xy){
    const [x,y]=record.xy.map(i=>i*128);
    return [x,y,-10000,x+128,y+128,10000];
  }
  return record.box;
}
// Loopback sockets can briefly exhaust while several reviews stream at once.
// Only retry transport errors. Integrity and HTTP failures are never ignored.
async function readBytes(url){
  for(let i=0;;i++){
    try{
      const response=await fetch(url);
      check(response.ok,"Missing local data · "+url.split("/").at(-1).slice(0,8));
      return await response.arrayBuffer();
    }catch(err){
      if(!(err instanceof TypeError)||i>=3)throw err;
      await new Promise(ok=>setTimeout(ok,125*3**i));
    }
  }
}
export async function packet(record){
  const {file,bytes,size,compressed}=record;
  check(/^[0-9a-f]{64}\.(bin|dds)$/.test(file)&&bytes>0&&size>0&&size<80*1024*1024,"Unregistered local packet");
  const raw=await readBytes(root+file);
  check(raw.byteLength===bytes,"Incomplete local packet");
  await matching(raw,file.slice(0,64),file.slice(0,8));
  if(!compressed)return raw;
  const target=new Uint8Array(size);
  const body=new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"));
  let i=0;
  for await(const part of body){target.set(part,i);i+=part.byteLength;}
  check(i===size,"Wrong decompressed length");
  return target.buffer;
}
function half(bits){
  const e=(bits>>>10)&31,f=bits&1023;
  return (bits&32768)||e===31?NaN:e?(1+f/1024)*2**(e-15):f/16777216;
}
// 16 float GPU row: local east north up + seed, ESU orientation, scale and
// envelope radius, height, model index, stratum, fade index (-1 for control).
export function roots(buffer,record,source,allowHedges=false,ranges=[],allowMats=false,offset=0){
  check(buffer.byteLength===record.n*36,"Incomplete roots");
  const data=new DataView(buffer),out=new Float32Array(record.n*16);
  for(let i=0,j=0;i<buffer.byteLength;i+=36,j+=16){
    for(let k=0;k<3;k++)out[j+k]=data.getFloat32(i+4*k,true);
    out[j+3]=data.getUint32(i+32,true)/4294967296;
    for(let k=0;k<4;k++)out[j+4+k]=data.getInt16(i+12+2*k,true)/32767;
    for(let k=0;k<5;k++)out[j+8+k]=half(data.getUint16(i+20+2*k,true));
    const packed=data.getUint8(i+31);
    out[j+13]=data.getUint8(i+30);out[j+14]=packed&3;
    out[j+15]=ranges.length?(packed>>>2)+offset:-1;
    check(ranges.length?ranges[packed>>>2]?.[1]<=record.reach:packed<3,"Unbound fade range");
    const model=out[j+13],kind=out[j+14];
    const permitted=model<24||(source===1&&(model<26?allowHedges&&kind===1:allowMats&&model<29&&kind!==2));
    check(Number.isFinite(out[j]+out[j+1]+out[j+2])&&permitted&&kind<3&&
      Math.floor(out[j]/128)===record.xy[0]&&Math.floor(out[j+1]/128)===record.xy[1]&&
      (out[j+14]===2)===record.trees&&out[j+8]>0&&out[j+9]>0&&out[j+10]>0&&out[j+11]>0&&out[j+12]>0&&
      Math.abs(Math.hypot(out[j+4],out[j+5],out[j+6],out[j+7])-1)<.0001,"Unregistered root");
  }
  return out;
}
export function visibleRoot(view,x,y,z,r){
  const a=view.forward,b=view.right,c=view.up;
  const d=x*a[0]+y*a[1]+z*a[2];
  return d+r>.12&&Math.abs(x*b[0]+y*b[1]+z*b[2])<=view.tx*d+r*(view.rx??Math.hypot(view.tx,1))
    &&Math.abs(x*c[0]+y*c[1]+z*c[2])<=view.ty*d+r*(view.ry??Math.hypot(view.ty,1));
}

// Use a conservative box around every root sphere, including crowns that lean
// across the edge of a spatial packet. Never cull by the cell centre alone.
export function rootBounds(data){
  const radii=new Float64Array(data.length/16);
  const box=[0,0,Infinity,Infinity,Infinity,-Infinity,-Infinity,-Infinity];
  for(let i=0;i<data.length;i+=16){
    const r=radii[i/16]=Math.hypot(data[i+11],data[i+12]);
    for(let j=0;j<3;j++){
      box[2+j]=Math.min(box[2+j],data[i+j]-r);
      box[5+j]=Math.max(box[5+j],data[i+j]+r);
    }
  }
  return {box,radii};
}
