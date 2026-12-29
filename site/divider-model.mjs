// This module is loaded only by an explicit local study link. Render a matched
// preview in memory. The archived mesh and its stored totals stay intact.
const roles={touge_plaza_kerb:800,touge_plaza_hazard:20,touge_plaza_reflector:20};
const required=[...Object.keys(roles),"ground","touge_apron","road","paint"];
function check(ok) {
  if (!ok) throw Error("The divider study does not match this archive. Repeat the local review.");
}
export async function digest(bytes) {
  const raw=await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(raw),n=>n.toString(16).padStart(2,"0")).join("");
}
export function matchReview(report,scene,hash) {
  check(report?.schema==="touge.divider-study.v1" && scene.project==="skyline" &&
    report.project===scene.project && report.archive===scene.archive && report.frame===scene.frame &&
    report.index===hash && /^[a-f\d]{64}$/.test(hash));
  const specs=new Map(scene.meshes.map(r=>[r.name,r]));
  check(specs.size===scene.meshes.length && required.every(name=>report.inputs?.[name]));
  for (const [name,id] of Object.entries(report.inputs))
    check(/^[a-f\d]{64}$/.test(id) && specs.get(name)?.sha256===id);
  check(Object.keys(report.removed).length===3);
  for (const [name,count] of Object.entries(roles)) {
    const ids=report.removed[name];
    check(Array.isArray(ids) && ids.length===count && ids.every((v,i)=>Number.isInteger(v) && v>=0 &&
      3*v<specs.get(name).indices && (!i || v>ids[i-1])));
  }
  check(Array.isArray(report.flagged) && report.flagged.every(v=>Number.isFinite(v) && v>=772 && v<=852));
  const m=report.measures;
  check(m?.removed===840 && m.min_clearance_m>=.30 && m.plane_error_m<.0001 && m.rounding_m2<.004 &&
    m.displayed_m2>0 && m.apron_preserved_m2>=0 && Math.abs(m.displayed_m2+m.apron_preserved_m2-m.footprint_m2)<1e-6 &&
    Number.isInteger(m.triangles) && m.triangles>0 && m.triangles<=50000 &&
    JSON.stringify(report.breaks)==="[[788,791]]");
  return specs.get("touge_plaza_kerb");
}

export function retain(faces,removed) {
  const out=new Uint32Array(faces.length-3*removed.length);
  let dst=0,skip=0;
  for (let i=0;i<faces.length;i+=3) {
    if (removed[skip]===i/3) { skip++; continue; }
    out.set(faces.subarray(i,i+3),dst);
    dst+=3;
  }
  check(dst===out.length && skip===removed.length);
  return out;
}


export function pavingGroups(report,scene) {
  const p=report.paving;
  if (!p) return null;
  const source=scene.meshes.find(s=>s.name==="touge_apron");
  check(report.archive===38 && source.kind==="road" && !source.texture && /^#[0-9a-f]{6}$/i.test(source.color));
  const total=scene.meshes.find(s=>s.name==="ground").indices;
  for (const [key,n] of [["strict",306],["material",319]]) {
    const ids=p[key].ids;
    check(Array.isArray(ids) && ids.length===n && ids.every((id,i)=>Number.isInteger(id) &&
      id>=0 && 3*id<total && (!i || id>ids[i-1])));
  }
  const strict=new Set(p.strict.ids);
  const additional=p.material.ids.filter(i=>!strict.has(i));
  check(additional.length===13 && Math.abs(p.overlap_m2-.00780434)<1e-7 &&
    Math.abs(p.strict.area-16.47321)<1e-5 && Math.abs(p.material.area-21.82566)<1e-5);
  const cut=p.clip;
  check(cut && cut.triangles>0 && Number.isInteger(cut.triangles) && cut.triangles<500 &&
    cut.points.length===cut.triangles*24 && cut.points.every(Number.isFinite) &&
    Math.abs(cut.source_area+p.strict.area-p.material.area)<1e-6 && cut.clearance_m>0 &&
    cut.remaining_m2>0 && cut.remaining_m2<.02 && cut.area>0 &&
    Math.abs(cut.area+cut.remaining_m2-cut.source_area)<1e-6 && cut.plane_error_m<.0001);
  return (spec,mesh)=>{
    if (spec.name!=="ground") return [];
    // Copy the matched triangles as-is. Only the preview material differs.
    const patches=[p.strict.ids,additional].map((ids,i)=>{
      const points=new Float32Array(ids.length*24);
      const faces=new Uint32Array(ids.length*3);
      ids.forEach((id,k)=>{
        for (let j=0;j<3;j++) {
          const index=3*k+j, from=8*mesh.faces[id*3+j];
          points.set(mesh.points.subarray(from,from+8),8*index);
          faces[index]=index;
        }
      });
      return {spec:{...source,name:"study_paving_"+i},points,faces,variant:i===1?"material":"base"};
    });
    patches.push({spec:{...source,name:"study_paving_cut"},points:new Float32Array(cut.points),
      faces:Uint32Array.from({length:cut.triangles*3},(_,i)=>i),variant:"clip"});
    return patches;
  };
}

export async function loadDivider(dir,scene,indexHash) {
  const root=dir+"divider/b"+scene.archive+"/";
  const get=async name=>{
    const r=await fetch(root+name,{cache:"no-store"});
    if (!r.ok) throw Error("Generate the divider study for the selected archive first.");
    return r;
  };
  const report=await (await get("trial.json")).json();
  const kerb=matchReview(report,scene,indexHash);
  const bytes=await (await get("divider.bin")).arrayBuffer();
  const size=3*report.measures.triangles;
  check(bytes.byteLength===size*32 && await digest(bytes)===report.binary);
  const points=new Float32Array(bytes);
  check(points.every(Number.isFinite));
  const added={
    spec:{...kerb,name:"survey_divider_study"},
    points,faces:Uint32Array.from({length:size},(_,i)=>i)
  };
  return {
    added,report,paving:pavingGroups(report,scene),
    async substitute(spec,bytes,faces) {
      if (Object.hasOwn(report.inputs,spec.name)) check(await digest(bytes)===spec.sha256);
      return Object.hasOwn(report.removed,spec.name)?retain(faces,report.removed[spec.name]):null;
    }
  };
}
