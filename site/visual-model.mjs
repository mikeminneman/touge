import {clamp} from "./stage-model.mjs";

export const versions = {source:"Pilot 04", lean:"Lean", balanced:"Balanced"};
export const layers = ["both","ridge","walls"];
export const stops = [[0,"Grid"], [118,"Left bend"], [153,"Summit"], [311,"Wall"], [350,"Cable"],
  [411,"Valley"], [440,"Wall exit"], [500,"Last turn"], [607,"Runoff"]];

export function selection(params) {
  const version=params.get("v"), layer=params.get("layer");
  const m=Number(params.get("m") ?? 153);
  const cm=Number(params.get("cm"));
  return {
    version:Object.hasOwn(versions,version) ? version : "lean",
    layer:layers.includes(layer) ? layer : "both",
    distance:Number.isFinite(m) ? clamp(m,0,620) : 153,
    cm:[30,15,10.8].includes(cm) ? cm : 30,
  };
}

export function bindings(order, layer) {
  const names=["touge_vista","touge_side_blocks","touge_side_cap"];
  return Object.fromEntries(names.map(name=>{
    const use=layer==="both" || (layer==="ridge") === (name==="touge_vista");
    const file=use ? order[name] : null;
    return [name, file || name+".png"];
  }));
}

// Each version runs first, second and last once.
export function sequence() {
  const keys=Object.keys(versions);
  return keys.flatMap((_,i)=>keys.slice(i).concat(keys.slice(0,i)));
}

export function summary(samples) {
  if (!samples.length || samples.some(ms=>!Number.isFinite(ms)||ms<=0)) throw Error("Invalid frame intervals");
  const sorted=[...samples].sort((a,b)=>a-b);
  const n=sorted.length;
  const worst=sorted[n-1];
  return {median:(sorted[(n-1)>>1]+sorted[n>>1])/2, p95:sorted[Math.ceil(n*.95)-1],
    hitches:sorted.filter(ms=>ms>50).length, worst, station:2*samples.indexOf(worst)};
}
