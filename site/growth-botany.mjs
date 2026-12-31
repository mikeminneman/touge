// An opt-in RGB comparison. The two colour maps may change palette only.
// Every alpha endpoint and selector must survive, including the 1 px mip.
import {check,packet,root} from "./growth-model.mjs";
import {parseDDS,textures} from "./growth-assets.mjs";

export function checkPalette(parent,trial){
  const a=parseDDS(parent),b=parseDDS(trial);
  check(a.masked&&b.masked&&a.levels.length===b.levels.length,"Expected matching BC3 colour maps");
  let changed=false;
  for(const [i,{n,bytes}] of a.levels.entries()){
    const row=b.levels[i];
    check(row.n===n&&row.bytes.length===bytes.length,"Changed botanical resolution");
    for(let j=0;j<bytes.length;j++){
      if(bytes[j]===row.bytes[j])continue;
      check((j&15)>=8,"Botanical colour map changes coverage");
      changed=true;
    }
  }
  check(changed,"No botanical colour difference");
}

export function paletteInputs(doc,meta){
  const original=[meta.textures.color,meta.hedges?.maps.color];
  const next=[doc.textures?.color,doc.hedges?.maps?.color];
  check(doc.mesh===meta.mesh&&doc.frame===meta.frame&&doc.source?.length===2&&
    original.every((row,k)=>row&&row.file===doc.source[k]&&row.size===next[k]?.size)&&
    next[0].file==="2f00480411bd3380a8d1c7a2696338e37b58a275b77168f3f7088487b1fc7770.dds"&&
    next[1].file==="795eccccb186579eacd6f6c961bb1336d151481fc7d0cdcf47588f8b8699f9e4.dds",
    "Different grass or hedge textures in this study");
  return {original,next};
}

export function botanicalMaps(gl,meta,materials){
  const alternatives=new Map();
  async function load(){
    if(alternatives.size)return 0;
    const response=await fetch(root+"botany.json",{cache:"no-store"});
    check(response.ok,"No optional botanical palette.");
    const {original,next}=paletteInputs(await response.json(),meta);
    const updated=new Map();
    for(let i=0;i<2;i++){
      const [control,trial]=await Promise.all([packet(original[i]),packet(next[i])]);
      checkPalette(control,trial);
      updated.set(next[i],trial);
    }
    const colours=await textures(gl,{grass:next[0],hedge:next[1]},entry=>updated.get(entry));
    alternatives.set(materials[0],colours.grass);
    alternatives.set(materials[36],colours.hedge);
    return next[0].bytes+next[1].bytes;
  }
  return {load,colour:source=>alternatives.get(source)??source.color};
}
