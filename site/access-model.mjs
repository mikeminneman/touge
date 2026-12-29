export const visible = new Set(["survey","grade","raised","amber"]);
export const roles = {
  survey: ["Airborne and aerial support","#55c5ae"],
  grade: ["Steep · mobile check passed","#d2bf7e"],
  raised: ["Raised returns · mobile check passed","#d2bf7e"],
  amber: ["Yellow marking · aerial review","#d2bf7e"],
  disagree: ["Vehicle scan disagrees","#ff7057"],
  rim: ["Touches the road edge","#ac799c"],
  detached: ["Disconnected patch","#ac799c"],
  hold: ["Insufficient evidence","#ac799c"]
};
export function unpack(data) {
  if (data.frame !== "a4d5ebe7fbf8424ccc68" || data.station !== 4973 ||
      data.sections?.map(r=>r.name).join() !== "spur,continuation" ||
      !/^[0-9a-f]{64}$/.test(data.digest)) throw Error("Unknown survey");
  return data.sections.flatMap(s=>s.faces.map(([role,code,reach,error,...xy],id)=>{
    if (typeof role!=="string" || !Object.hasOwn(roles,role) || ![0,1,2].includes(code) || !Number.isFinite(reach) ||
        reach<0 || (code===0 ? error!==null || reach<70 : !Number.isFinite(error) || error<0 || reach>70) ||
        (code===2)!==(role==="disagree") || code===1 && error>100 || code===2 && error<100 ||
        (["grade","raised"].includes(role) && code!==1) || xy.length!==6 || !xy.every(Number.isFinite)) {
      throw Error("Inconsistent face evidence");
    }
    return {role,code,reach,error,xy,id,section:s.name,added:visible.has(role),
      x:(xy[0]+xy[2]+xy[4])/3,y:(xy[1]+xy[3]+xy[5])/3};
  }));
}
export function inside([x,y], {xy:[a,b,c,d,e,f]}) {
  const signs=[(c-a)*(y-b)-(d-b)*(x-a),(e-c)*(y-d)-(f-d)*(x-c),(a-e)*(y-f)-(b-f)*(x-e)];
  return signs.some(t=>t!==0) && (signs.every(t=>t>=0)||signs.every(t=>t<=0));
}
export function coordinates({origin:[e,n],axes:[[ux,uy],[vx,vy]]},{x,y}) {
  return [e+x*ux+y*vx,n+x*uy+y*vy];
}
export function shade(face, mode) {
  if (mode==="before") return null;
  if (mode==="mobile") return ["#404e55","#78ccef","#ff7057"][face.code];
  return roles[face.role][1];
}
