// Use the archive's registered package control. A neighbouring build number
// or an unversioned scene cannot establish which colour was replaced.
import {digest} from "./divider-model.mjs";

function check(ok){
  if(!ok)throw Error("Forest comparison unavailable. Verify the archived pair and refresh build history.");
}
const sha=value=>typeof value==="string" && /^[a-f0-9]{64}$/.test(value);
const valid=n=>Number.isInteger(n) && n>=1 && n<=9999;

export function forestPair(history,number){
  const one=n=>{
    check(valid(n) && Array.isArray(history?.builds));
    const rows=history.builds.filter(r=>r?.number===n);
    check(rows.length===1 && Array.isArray(rows[0].features));
    return rows[0];
  };
  const right=one(number);
  check(right.control?.check==="ridge");
  const left=one(right.control.number), label="Grove colour trial";
  check(left.number<number && right.features.includes(label) && !left.features.includes(label) &&
    right.features.length===left.features.length+1 && left.features.every(f=>right.features.includes(f)) &&
    sha(right.stage) && sha(right.collision) && sha(left.manifest) && sha(right.manifest) &&
    left.manifest!==right.manifest && sha(left.preview) && sha(right.preview) &&
    right.preview!==left.preview && history.builds.filter(r=>r.manifest===left.manifest).length===1 &&
    ["stage","collision","triangles","size","trees","plants"].every(k=>right[k]===left[k]));
  return [left,right];
}

export function matchForest(pair,before,after){
  const proof=after?.grove_finish;
  check(proof?.outside_identical===true && !before?.grove_finish && before?.frame &&
    proof.reference_sha256===pair[0].manifest && before.frame===after.frame && sha(proof.png_sha256) && sha(proof.source_sha256) &&
    sha(proof.texture_sha256) && proof.source_sha256!==proof.texture_sha256 &&
    sha(proof.glb_sha256) && sha(proof.sha256) &&
    after.hashes?.["render/touge_grove_finish.dds"]===proof.texture_sha256 &&
    after.hashes["render/touge_grove_finish.json"]===proof.sha256);
  const layers=[before,after].map((scene,i)=>{
    const row=pair[i], pins=scene.hashes;
    check(scene.project==="skyline" && scene.archive===row.number &&
      pins?.["stage.json"]===row.stage && row.stage===proof.stage_sha256 &&
      pins["collision.glb"]===row.collision && pins["render/touge_grove.glb"]===proof.glb_sha256 &&
      pins["render/touge_grove.dds"]===proof.source_sha256 && Array.isArray(scene.meshes));
    const found=scene.meshes.filter(m=>m.name==="touge_grove"), m=found[0];
    check(found.length===1 && m.kind==="vista" && m.texture==="touge_grove.png" &&
      m.file==="touge_grove.bin" && sha(m.sha256) && sha(m.texture_sha256));
    return m;
  });
  const [l,r]=layers;
  check(l.sha256===r.sha256 && l.indices===r.indices && l.vertices===r.vertices &&
    l.texture_sha256!==r.texture_sha256 && r.texture_sha256===proof.png_sha256);
  return layers;
}

export async function loadForest(folder,scene,rawIndex){
  async function read(file){
    const r=await fetch(folder+file,{cache:"no-store"});
    check(r.ok);
    return r;
  }
  const pair=forestPair(await (await read("builds.json")).json(),scene.archive);
  const path=i=>"history/b"+pair[i].number+"/";
  const oldBytes=await (await read(path(0)+"index.json")).arrayBuffer();
  check(await digest(rawIndex)===pair[1].preview && await digest(oldBytes)===pair[0].preview);
  const before=JSON.parse(new TextDecoder().decode(oldBytes));
  const layers=matchForest(pair,before,scene);
  const images=await Promise.all(layers.map(async (m,i)=>{
    const bytes=await (await read(path(i)+m.texture)).arrayBuffer();
    check(await digest(bytes)===m.texture_sha256);
    const img=new Image(), url=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
    try{
      img.src=url;
      await img.decode();
      check(img.naturalWidth===512 && img.naturalHeight===512);
      return img;
    }finally{URL.revokeObjectURL(url);}
  }));
  return {numbers:pair.map(r=>r.number),images,
    async verify(bytes){check(await digest(bytes)===layers[1].sha256);}};
}
