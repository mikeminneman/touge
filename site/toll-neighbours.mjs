// Optional roadside buildings and lettering. The ride and orbit both keep
// their frozen parent geometry when no neighbour export is installed.
import {digest} from "./divider-model.mjs";

const roof="toll_hakone_roof", inscription="toll_hakone_inscription";
const north=["toll_n1","toll_n2"], south=["toll_s1","toll_s2","toll_s3"];
// Original triangle counts by station in each shared Build 43 material.
const counts={clay:[108,0],siding:[128,164],slate:[324,328]};
const archive={
  project:"skyline",archive:43,frame:"a4d5ebe7fbf8424ccc68",
  origin:[43072.8238889594,-82134.17447920142,907.9273217012517]
};
const archiveHash="33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58";
const hex=s=>/^[0-9a-f]{64}$/.test(s);

function check(ok) {
  if (!ok) throw Error("The roadside buildings need the matching Build 43 toll models.");
}

async function read(folder,models,scene=archive,hash=archiveHash) {
  const response=await fetch(folder+"toll-neighbours/index.json",{cache:"no-store"});
  if (response.status===404) return null;
  check(response.ok);
  const record=await response.json();
  check(record.version===1 && record.axes==="ENU" && record.collision_changed===false &&
    scene.project==="skyline" && scene.archive===43 && record.project===scene.project &&
    record.archive===scene.archive && record.frame===scene.frame &&
    JSON.stringify(record.origin)===JSON.stringify(scene.origin) &&
    hex(hash) && record.archive_sha256===hash && hex(models) && record.model_manifest_sha256===models &&
    record.variants?.hakone && record.variants.minami && record.variants.both);
  return record.variants;
}

function checkMesh(m) {
  check(m.kind==="fixture" && m.file===m.name+".bin" && hex(m.sha256) && hex(m.texture_sha256) &&
    Number.isSafeInteger(m.vertices) && m.vertices>0 && Number.isSafeInteger(m.triangles) &&
    m.triangles>0 && m.indices===3*m.triangles);
}

function lettering(variants,original) {
  check(original?.name===roof && original.group==="roof" && original.texture==="toll_finish.png");
  const parts=["hakone","both"].map(key=>{
    const rows=variants[key]?.meshes?.filter(m=>m.name===inscription);
    check(rows?.length===1);
    const m=rows[0];
    checkMesh(m);
    check((m.group??"roof")==="roof" && m.texture===original.texture &&
      m.texture_sha256===original.texture_sha256);
    return m;
  });
  check(parts[0].sha256===parts[1].sha256 && parts[0].indices===parts[1].indices &&
    parts[0].vertices===parts[1].vertices);
  return parts[0];
}

export async function loadNeighbours({folder,scene,hash,models,gate,replace,study,files}) {
  if (!gate || gate==="none") return false;
  check(["hakone","minami","both"].includes(gate));
  const variants=await read(folder,models,scene,hash);
  if (variants===null) return false;
  const part=variants[gate];
  check(Array.isArray(part?.replace) && Array.isArray(part.meshes) &&
    new Set(part.replace).size===part.replace.length);
  const useN=gate!=="minami",useS=gate!=="hakone";
  const needed=new Set([...(useN?north:[]),...(useS?south:[])]);
  const residuals=new Map(),allowed=new Set();
  for (const [role,[n,s]] of Object.entries(counts)) {
    const name="touge_landmark_"+role;
    if (!useN && !s && !part.replace.includes(name)) continue;
    const old=scene.meshes.filter(m=>m.name===name);
    check(old.length===1 && old[0].kind==="plaza" && old[0].indices===3*(n+s) &&
      old[0].texture===name+".png" && part.replace.includes(name) && !replace.has(name));
    allowed.add(name);
    const kept=(useN?0:n)+(useS?0:s);
    if (kept) residuals.set("toll_"+gate+"_"+name,{old:old[0],kept});
  }
  check(part.replace.every(name=>allowed.has(name)));
  if (useN) {
    const originals=study.meshes.filter(m=>m.name===roof);
    check(originals.length===1);
    lettering(variants,originals[0]);
    needed.add(inscription);
  }
  const names=new Set([...scene.meshes,...study.meshes].map(m=>m.name));
  let yard;
  for (const m of part.meshes) {
    checkMesh(m);
    check(!names.has(m.name));
    names.add(m.name);
    if (residuals.has(m.name)) {
      const {old,kept}=residuals.get(m.name);
      check(m.triangles===kept && m.texture===old.texture && m.texture_sha256===old.texture_sha256);
      residuals.delete(m.name);
    } else {
      check(needed.delete(m.name));
      if (m.name===inscription) continue;
      yard??=m.texture_sha256;
      check(m.texture==="toll_yard.png" && m.texture_sha256===yard);
    }
  }
  check(!needed.size && !residuals.size);

  // Publish only a complete selection, leaving the adjacent station, detail
  // patch and remaining sign geometry in their existing file roots.
  if (useN) {
    study.meshes=study.meshes.filter(m=>m.name!==roof);
    files.delete(roof+".bin");
  }
  for (const name of part.replace) replace.add(name);
  for (const m of part.meshes) {
    study.meshes.push(m);
    files.set(m.file,folder+"toll-neighbours/");
    files.set(m.texture,folder+"toll-neighbours/");
  }
  return true;
}

// The orbit uses the existing booth atlas. Supply only the verified roof
// buffer from the sibling directory and keep the parent station immutable.
export async function loadInscription(folder,models,station) {
  const previous=station.meshes.find(m=>m.name===roof);
  if (!previous) return station;
  const variants=await read(folder,models);
  if (variants===null) return station;
  const m=lettering(variants,previous);
  const response=await fetch(folder+"toll-neighbours/"+m.file,{cache:"no-cache"});
  check(response.ok);
  const bytes=await response.arrayBuffer();
  check(bytes.byteLength===32*m.vertices+4*m.indices && await digest(bytes)===m.sha256);
  const meshes=station.meshes.map(row=>row===previous ? {...m,group:"roof",bytes} : row);
  return {...station,meshes,count:station.count-previous.triangles+m.triangles};
}
