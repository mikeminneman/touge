// Private overlay generated from the matching display surface. Historical
// builds keep their original material unless the visitor enables this study.
export const tollPavingSha256 = "ec112231656fa19faadbd6cd6d3f079abfd51e194f44f2647a5b44e19547564e";
const ground = "4aacbbcc8928047a94174da7c64c8e4242b85fc868cb228adaf99c469c76e03f";

function check(ok) {
  if (!ok) throw Error("Toll pavement does not match this surface. Recheck the plaza review.");
}
async function digest(bytes) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), n=>n.toString(16).padStart(2,"0")).join("");
}

// Share one index buffer between the plain ground, the optional original
// Hakone wing and the baseline paving, preserving order inside each range.
export function pavementIndices(faces, ranges, count, wing=[]) {
  check(faces instanceof Uint32Array && faces.length % 3 === 0 &&
    Number.isSafeInteger(count) && count > 0 && count*3 < faces.length);
  const indices = new Uint32Array(faces.length);
  let start=0, road=faces.length-3*count, dst=0, next=0;
  const split=road-3*wing.length;
  check(split>=0);
  function copyGround(lo,hi) {
    while (next<wing.length && wing[next]<hi) {
      const id=wing[next];
      check(Number.isSafeInteger(id) && id>=lo);
      indices.set(faces.subarray(3*lo,3*id),dst);
      dst+=3*(id-lo);
      indices.set(faces.subarray(3*id,3*id+3),split+3*next++);
      lo=id+1;
    }
    indices.set(faces.subarray(3*lo,3*hi),dst);
    dst+=3*(hi-lo);
  }
  for (const [a,b] of ranges) {
    check(Number.isSafeInteger(a) && Number.isSafeInteger(b) &&
      start<=a && a<b && 3*b<=faces.length && road+3*(b-a)<=indices.length);
    copyGround(start,a);
    indices.set(faces.subarray(3*a,3*b),road);
    road+=3*(b-a);
    start=b;
  }
  copyGround(start,faces.length/3);
  check(road===indices.length && next===wing.length && dst===split);
  return indices;
}

export function matchesReview(scene,data) {
  return data.version===1 && data.project===scene.project && data.frame===scene.frame &&
    JSON.stringify(data.origin)===JSON.stringify(scene.origin) &&
    Object.entries(data.inputs).every(([name,hash])=>scene.hashes?.[name]===hash) &&
    Object.entries(data.layers).every(([name,hash])=>{
      const rows=scene.meshes.filter(m=>m.name===name);
      return rows.length===1 && rows[0].sha256===hash;
    });
}

export async function tollPaving(folder,scene,requested) {
  const matches=scene.meshes.find(m=>m.name==="ground")?.sha256===ground;
  if (!matches) {
    check(!requested);
    return null;
  }
  const response=await fetch(folder+"toll-paving.json",{cache:"no-cache"});
  if (response.status===404 && !requested) return null;
  check(response.ok);
  const bytes=await response.arrayBuffer();
  check(await digest(bytes)===tollPavingSha256);
  const data=JSON.parse(new TextDecoder().decode(bytes));
  // Later builds may share terrain but have moved a booth or a kerb.
  if (!matchesReview(scene,data)) {
    check(!requested);
    return null;
  }
  const count=data.gates.reduce((sum,g)=>sum+g.count,0);
  return {count,async apply(buffer,faces,wing) {
    check(await digest(buffer)===ground);
    return pavementIndices(faces,data.ground,count,wing);
  }};
}
