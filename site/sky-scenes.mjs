// Curated local preview settings. Each field is also available in the lab.
// Keep measurement options separate from the scenes intended for driving.
import {viewState} from "./growth-model.mjs";

const core="mode=after&ref=v9&trees=1&woods=1&fields=1&paving=1&air=1&shade=1";
const detail="radiance=1&clouds=1&water=1&distance=1&leaf=1&edge=1&bank=1&shelf=1&sectors=1&"+
  "cutface=1&grain=1&small=1&foliage=1&tips=1&flank=1&round=1&hakone=1&verge=1&"+
  "soil=1&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&feather=2&crest=1&asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1";
const tour="cover=1&cardEdges=1&cloudDome=1&cloudLight=1&horizonCache=1&reliefJoin=1&stand=1&returnTrees=1&meadowSoft=1&meadow=1&mikuni=1&mikuniChip=1&trim=1&canopy=1&canopyFine=1&second=1&shoulder2=1&atlasEdges=1&landmark=1&gain=1&glass=1&lake=1&soilface=1&rim=1&brush=1&threshold=1&footing=1&ink=1&cast=1&course=1";
const presets={
  tour:["Ridge drive",tour+"&wind=0.25"],
  autumn:["Autumn",tour+"&autumnZones=1&autumnVista=1&wind=0.25"],
  july:["July · 16:30 JST",tour+"&sun=july&wind=0.35"],
  sunset:["Low east",tour+"&sun=low&wind=0.35"],
  storm:["Moving storm",tour+"&weather=shower&front=1&veil=1&cycle=1&rain=1&mirror=1&runoff=1&wetAprons=1&wetGrain=1&impacts=1&filmEdges=1&wind=0.65"],
  inversion:["Valley mist",tour+"&weather=mist&valley=1&wind=0.35"],
  daylight:["Daylight","wind=0.25"],
  evening:["Low sun","sun=low&wind=0.35"],
  shower:["Passing shower","weather=shower&cycle=1&rain=1&mirror=1&wind=0.65"],
  clearing:["After rain","weather=damp&mirror=1&sun=low&wind=0.15"],
  mist:["Low cloud","weather=mist&wind=0.2"],
  v9:["V9",""]
};
export const scenes=Object.entries(presets).map(([key,[title]])=>({key,title}));
const camera=["m","yaw","pitch","height","lateral","fov","speed","damped","resolution","split"];

export function sceneOptions(key){
  if(!Object.hasOwn(presets,key))throw Error("Unknown scene");
  const base=presets[key][1].startsWith(tour)?detail.replace("edge=1&","sprays=1&"):detail;
  return [core,key==="v9"?"":base,presets[key][1]].filter(Boolean).join("&");
}
export function initialView(query,study,habitat){
  const input=new URLSearchParams(query),name=input.get("scene");
  if(!study||!Object.hasOwn(presets,name))return viewState(query,study,habitat);
  const options=new URLSearchParams(sceneOptions(name));
  for(const [k,v] of input)options.set(k,v);
  const result=viewState(options,true,habitat);
  if(result.cycle&&!input.has("phase"))result.phase=14;
  return result;
}
export function recallView(key,current,reduced=false){
  const state=initialView("scene="+key,true,false);
  for(const k of camera)state[k]=current[k];
  if(current.mode==="split"&&key!=="v9")state.mode="split";
  if(reduced)state.animate=false;
  return state;
}
const ignored=new Set([...camera,"mode","ref","phase","animate"]);
const versions=scenes.map(({key})=>[key,Object.entries(initialView("scene="+key,true,false))
  .filter(([k])=>!ignored.has(k))]);
export function activeScene(state){
  if(state.mode!=="split"&&state.mode!=="after")return "";
  return versions.find(([,flags])=>flags.every(([k,v])=>state[k]===v))?.[0]||"";
}
