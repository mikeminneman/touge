// Compare an explicit, private build with its derivative. Never redirect the
// regular ride or attribute the study's geometry to archived build counts.
import {digest} from "./divider-model.mjs";
import {tollPavingSha256} from "./toll-paving.mjs";
import {loadNeighbours} from "./toll-neighbours.mjs";

const required = ["road", "paint", "touge_side_blocks", "touge_side_cap", "touge_side_curb"];
const additions = {civil_k4:"fixture",civil_k5:"fixture",civil_40:"paint",civil_yellow:"paint"};

function check(ok) {
  if (!ok) throw Error("The civil study needs the matching Build 43 data. Regenerate the local comparison.");
}

export function validateStudy(scene, hash, study) {
  check(scene.archive === 43 && scene.project === "skyline" && study.version === 1 &&
    study.archive === scene.archive && study.project===scene.project && study.axes==="ENU" &&
    study.collision_changed===false &&
    study.archive_sha256 === hash && study.frame === scene.frame &&
    JSON.stringify(study.origin) === JSON.stringify(scene.origin) &&
    study.asphalt.tile_m === 2 && study.asphalt.texture === "civil-asphalt.png");
  const base = new Map(scene.meshes.map(m => [m.name,m]));
  const names = new Set();
  for (const spec of study.meshes) {
    check(!names.has(spec.name) && spec.file===spec.name+".bin");
    names.add(spec.name);
    const original = base.get(spec.name);
    if (original) {
      check(required.includes(spec.name) && original.kind === spec.kind &&
        original.texture_sha256 === spec.texture_sha256 && original.texture === spec.texture);
    } else {
      check(Object.hasOwn(additions,spec.name) && additions[spec.name]===spec.kind &&
        (spec.kind==="fixture" ? spec.texture===spec.name+".png" &&
          !scene.meshes.some(m=>m.texture === spec.texture) : !spec.texture));
    }
  }
  check([...required,...Object.keys(additions)].every(k => names.has(k)));
  return new Set([...names].filter(name=>base.has(name)));
}

// Approach cameras face the side that was actually read. Lateral is right-positive.
export const signCameras = {
  parking:{name:"Nagao parking",guide:649,height:1.6,lateral:7.9,yaw:194.8,pitch:-5.4,fov:40,
    note:"Reverse · Parking and facilities by the median opening. Six laser returns support this face."},
  hakoneSign:{name:"Hakone gate",guide:716,height:1.5,lateral:0,yaw:12.4,pitch:8,fov:60,
    note:"Forward · HAKONE SKYLINE follows the two roof slopes. The model uses the existing raised roof."},
  hakoneBack:{name:"Hakone reverse",guide:782,height:1.6,lateral:7.8,yaw:185.3,pitch:3.9,fov:60,
    note:"Reverse · The letters read left to right from both approaches."},
  lakeBranch:{name:"Kojiri island",guide:4971,height:1.84,lateral:-20,yaw:55,pitch:-0.4,fov:35,
    note:"From the branch · The blue board points left. The small secondary legend remains unreadable."},
  mikuni:{name:"Mikuni bend",guide:7080,height:1.6,lateral:1.55,yaw:173.5,pitch:-1,fov:44,
    note:"Reverse · Estimated sharp-curve warning beside the gap in the rail. The two farther yellow signs remain under review."},
  southSign:{name:"Hakone Pass",guide:12969,height:1.6,lateral:6.5,yaw:188,pitch:1.9,fov:56,
    note:"Reverse · Nine blue characters face traffic arriving from Hakone Pass."},
  distances:{name:"Distances",guide:12954,height:2.5,lateral:5.1,yaw:190.4,pitch:10.8,fov:26,
    note:"Reverse · The hanging board gives distances to Kawaguchiko, the Tomei expressway at Gotemba and Kojiri."}
};

export const boothCameras = {
  nagaoYard:{name:"Nagao buildings",guide:698,height:5.7,lateral:13,yaw:-46.38,pitch:-7.4,fov:69,
    note:"From the parking side · The two roofs use 2019 laser returns. Door openings and wall colours are estimates."},
  nagaoDoor:{name:"Cross-gable",guide:697,height:2.35,lateral:1,yaw:-44.88,pitch:-3.55,fov:59,
    note:"Nagao · A short transverse ridge covers the side entrance. Its shape is clearer in the laser data than the door beneath it."},
  nagaoOffice:{name:"Hakone office",guide:721,height:3.45,lateral:7,yaw:-68.87,pitch:-4.14,fov:78,
    note:"Nagao · The stepped roof covers a bank of shutters. Their exact widths are inferred from the approach photo."},
  hakoneSign:{...signCameras.hakoneSign,name:"Hakone approach",pitch:6.6,fov:66,
    note:"Forward · Follow the HAKONE SKYLINE lettering along the two roof slopes."},
  hakoneClose:{name:"Hakone cabin",guide:743,height:1.5,lateral:0,yaw:49.7,pitch:1.1,fov:72,
    note:"Forward · The island ends and the outer supports have survey returns. The cabin is an estimate."},
  hakoneWing:{name:"Hakone wing",guide:749,height:4.25,lateral:8.65,yaw:79,pitch:-48.3,fov:92,
    note:"Above the booth · Switch Paved toll islands to inspect the strip along the right wall."},
  exitKerb:{name:"Exit kerb",guide:754,height:1.4,lateral:0,yaw:0,pitch:-6,fov:81,
    note:"Forward · Check the left kerb as the lane leaves the roof. Ground originally showed through the cap."},
  hakoneBack:{...signCameras.hakoneBack,pitch:3,fov:66,
    note:"Reverse · Look along the island noses and compare both sides of the canopy."},
  southBay:{name:"Minami gable",guide:12905,height:2.4,lateral:-5,yaw:-55.29,pitch:-2.13,fov:47,
    note:"Minami · The dark opening is visible in a winter photograph. Its depth is estimated."},
  southForward:{name:"Minami approach",guide:12910,height:1.5,lateral:0,yaw:8,pitch:3,fov:58,
    note:"Forward · The shallow roof crosses the guide at an angle. The lane under it is interpolated."},
  southClose:{name:"Minami cabin",guide:12932,height:1.5,lateral:0,yaw:22.4,pitch:2.3,fov:71,
    note:"Forward · The roof hid the cabin and columns from the airborne survey. Their positions are estimates."},
  southYard:{name:"Minami buildings",guide:12950,height:5,lateral:-3,yaw:-70.8,pitch:-9.22,fov:78,
    note:"Hakone Pass · Both roofs are nearly flat. Trees obscured the wall lines and ends of the buildings."},
  southSign:{...signCameras.southSign,name:"Minami reverse",pitch:-1,fov:58,
    note:"Reverse · Check the canopy lettering and the hanging distance board from Hakone Pass."}
};

export function gateSelection(hakone,minami) {
  return hakone ? (minami ? "both" : "hakone") : (minami ? "minami" : "none");
}

// The renderer shares a texture cache between the original and revised halves.
// A residual using a Build 43 texture must therefore refer to the same image.
export function validateBooths(scene,hash,record,gate) {
  check(scene.archive===43 && scene.project==="skyline" &&
    record.version===1 && record.archive===scene.archive && record.project===scene.project &&
    record.frame===scene.frame && record.archive_sha256===hash && record.axes==="ENU" &&
    JSON.stringify(record.origin)===JSON.stringify(scene.origin) && record.collision_changed===false);
  check(["both","hakone","minami"].includes(gate));
  const variant=record.variants?.[gate];
  check(Array.isArray(variant?.replace) && variant.replace.length &&
    new Set(variant.replace).size===variant.replace.length && Array.isArray(variant.meshes));
  const archive=new Map(scene.meshes.map(m=>[m.name,m]));
  for (const name of variant.replace) {
    check(archive.get(name)?.kind==="plaza" &&
      /^touge_plaza_(glazing|hazard|mist|roof|sand|steel)$/.test(name));
  }
  const names=new Set(), textures=new Map(scene.meshes.filter(m=>m.texture).map(m=>[m.texture,m.texture_sha256]));
  for (const spec of variant.meshes) {
    check(/^toll_[a-z0-9_-]+$/i.test(spec.name) && spec.kind==="fixture" &&
      !names.has(spec.name) && !archive.has(spec.name) && spec.file===spec.name+".bin");
    names.add(spec.name);
    if (spec.texture) {
      check(/^[a-z0-9_-]+\.png$/i.test(spec.texture) &&
        (!textures.has(spec.texture) || textures.get(spec.texture)===spec.texture_sha256) &&
        (textures.has(spec.texture) || /^(toll_|route_signs\.png$)/i.test(spec.texture)));
      textures.set(spec.texture,spec.texture_sha256);
    }
  }
  check(variant.meshes.filter(m=>m.texture==="route_signs.png").length===1 &&
    variant.meshes.some(m=>m.texture!=="route_signs.png"));
  return variant;
}

// Separate from the frozen booth variants. Only these archived faces can
// change material, and only the original concrete can leave the revised half.
const wingSelection="08d3d82a0fe20578704a6473fa4ca5651436028ce0c5e624046407bf6c305582";
const wingRecipe="ffbd7bf0e6ccb50a3db904acaa3eb3d0317fa29780c44a6cb4ace159eb425bf1";
export async function validateTollDetail(scene,hash,models,detail) {
  check(scene.archive===43 && scene.project==="skyline" &&
    detail.version===1 && detail.archive===scene.archive && detail.project===scene.project &&
    detail.axes==="ENU" && detail.frame===scene.frame && detail.collision_changed===false &&
    JSON.stringify(detail.origin)===JSON.stringify(scene.origin) &&
    detail.archive_sha256===hash && detail.model_manifest_sha256===models &&
    detail.prior_paving_sha256===tollPavingSha256 && detail.wing_sha256===wingRecipe);
  const archive=new Map(scene.meshes.map(spec=>[spec.name,spec]));
  const kerb=archive.get("touge_plaza_kerb");
  check(kerb?.kind==="plaza" && kerb.sha256===detail.kerb_sha256 &&
    archive.get("ground")?.kind==="ground" && archive.get("ground").sha256===detail.ground_sha256 &&
    Array.isArray(detail.ground) && detail.ground.length===756 &&
    await digest(new TextEncoder().encode(JSON.stringify(detail.ground)))===wingSelection);
  const roles=new Map([
    ["hakone_exit_kerb",kerb],
    ["hakone_wing_grass",archive.get("ground")],
    ["hakone_wing_road",archive.get("road")]
  ]);
  check(Array.isArray(detail.meshes));
  for (const spec of detail.meshes) {
    const original=roles.get(spec.name);
    check(original && !archive.has(spec.name) && spec.kind===original.kind &&
      spec.file===spec.name+".bin" && /^[0-9a-f]{64}$/.test(spec.sha256) &&
      (spec.texture??null)===(original.texture??null) &&
      (spec.texture_sha256??null)===(original.texture_sha256??null));
    check(spec.indices===(original===kerb ? 3337 : original.kind==="road" ? 850 : 206)*3);
    roles.delete(spec.name);
  }
  check(!roles.size);
  return detail;
}

export function validateSigns(scene, hash, signs) {
  const m=signs.meshes?.[0];
  check(signs.version===1 && signs.archive===43 && signs.project==="skyline" &&
    signs.frame===scene.frame && signs.archive_sha256===hash && signs.axes==="ENU" &&
    JSON.stringify(signs.origin)===JSON.stringify(scene.origin) && signs.collision_changed===false &&
    signs.meshes?.length===1 && m.name==="route_signs" && m.kind==="fixture" &&
    m.file==="route_signs.bin" && m.texture==="route_signs.png" &&
    !scene.meshes.some(old=>old.name===m.name || old.texture===m.texture));
  return m;
}

export async function loadCivil(folder,scene,rawIndex,includeSigns=false,gate=null,buildings=true) {
  const dir = folder+"civil/";
  const response = await fetch(dir+"index.json",{cache:"no-store"});
  check(response.ok);
  const study = await response.json();
  const hash=await digest(rawIndex);
  const replace = validateStudy(scene,hash,study);
  const booths=gate!==null && gate!=="none";
  const extra=folder+(booths ? "toll-models/" : "route-signs/");
  const files=new Map();
  let wing,neighbours=false;
  if (includeSigns || gate!==null) {
    const response=await fetch(extra+"index.json",{cache:"no-store"});
    check(response.ok);
    const buffer=await response.arrayBuffer();
    const record=JSON.parse(new TextDecoder().decode(buffer));
    const additions=booths ? validateBooths(scene,hash,record,gate) :
      {replace:[],meshes:[validateSigns(scene,hash,record)]};
    for (const name of additions.replace) replace.add(name);
    for (const mesh of additions.meshes) {
      files.set(mesh.file,extra);
      if (mesh.texture) files.set(mesh.texture,extra);
      study.meshes.push(mesh);
    }
    if (gate==="both" || gate==="hakone") {
      const folderDetail=folder+"toll-detail/";
      const response=await fetch(folderDetail+"index.json",{cache:"no-store"});
      // Older local previews may only have the original booth export.
      if (response.status!==404) {
        check(response.ok);
        const detail=await validateTollDetail(scene,hash,await digest(buffer),await response.json());
        wing=detail.ground;
        replace.add("touge_plaza_kerb");
        for (const spec of detail.meshes) {
          files.set(spec.file,folderDetail);
          study.meshes.push(spec);
        }
      }
    }
    if (booths && buildings) {
      neighbours=await loadNeighbours({folder,scene,hash,models:await digest(buffer),gate,replace,study,files});
    }
  }
  async function bytes(file,hash) {
    const root=files.get(file)??dir;
    const r = await fetch(root+file,{cache:"no-cache"});
    check(r.ok);
    const data = await r.arrayBuffer();
    check(await digest(data) === hash);
    return data;
  }
  async function image(file,hash) {
    const data = await bytes(file,hash);
    return createImageBitmap(new Blob([data],{type:"image/png"}));
  }
  const signs=gate!==null ? boothCameras : includeSigns ? signCameras : null;
  return {replace,study,image,bytes,nearbyFrame,signs,wing,neighbours,async verify(spec,buffer) {
    if (replace.has(spec.name)) check(await digest(buffer) === spec.sha256);
  }};
}

// Broad neighbourhoods for the HUD's rounded distances. A branch camera
// shares the through-lane guide. None of these are registered camera poses.
export function nearbyFrame(m) {
  const sites=[[2850,17],[3684,21],[4974,28],[5350,31],[6250,33],[6800,36],
    [7660,40],[7950,42],[10450,50],[10555,51],[11055,54],[11445,57],[11855,60],[12055,63]];
  const closest=sites.reduce((a,b)=>Math.abs(m-a[0])<Math.abs(m-b[0])?a:b);
  return Math.abs(m-closest[0])<=65 ? closest[1] : 0;
}
