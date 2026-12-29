// The ride array starts with road distance and ends with guide station.
// Compare guide metres throughout, including links to the driving view.
function require(ok) {
  if (!ok) throw Error("Shoulder review does not match the selected road");
}

export function checkSites(data, road, archive) {
  const path=road.path, sites=data.sites;
  require(data.schema===1 && data.stage==="skyline" && road.guide==="skylines" &&
    road.project===data.stage && road.frame===data.frame &&
    data.frame===archive.frame && archive.project===data.stage &&
    /^[a-f0-9]{64}$/.test(data.collision_sha256) &&
    data.collision_sha256===archive.hashes["collision.glb"] &&
    data.stage_sha256===archive.hashes["stage.json"]);
  require(path.length>=2 && Number.isFinite(data.guide_end_m) &&
    Math.abs(path[0][7]-data.guide_start_m)<.001 &&
    Math.abs(path.at(-1)[7]-data.guide_end_m)<.001);
  for(const [i,p] of path.entries()){
    require([p[1],p[2],p[7]].every(Number.isFinite) && (!i || p[7]>path[i-1][7]));
  }
  require(Array.isArray(sites) && sites.length>0);
  return sites.map((s,id)=>{
    const {side,start_m:a,end_m:b,observations:n,severity}=s;
    require(["left","right"].includes(side) && Number.isFinite(a) && Number.isFinite(b) &&
      a>=data.guide_start_m && b>=a && b<=data.guide_end_m &&
      Number.isInteger(n) && n>=0 && Number.isInteger(s.rows) && s.rows>0 &&
      Number.isInteger(s.covered_rows) && s.covered_rows>=0 && s.covered_rows<=s.rows &&
      s.covered_rows<=n && (n===0)===(s.covered_rows===0));
    for(const key of ["","surface_"]){
      const median=s[key+"median_m"], p90=s[key+"p90_m"];
      require(n===0 ? median===null && p90===null :
        Number.isFinite(median) && Number.isFinite(p90) && p90>=median);
    }
    require(Array.isArray(s.missing_sheets));
    const urgent=n>=20 && s.surface_median_m>=.15 && s.missing_sheets.length===0;
    require(severity===(n===0?"no_data":urgent?"high":"review"));
    const m=(a+b)/2;
    return {...s,id,m,xy:pointAt(path,m)};
  });
}

export function pointAt(path,m) {
  let a=0,b=path.length-1;
  while(b-a>1){
    const i=(a+b)>>1;
    if(path[i][7]<m)a=i;
    else b=i;
  }
  const t=(m-path[a][7])/(path[b][7]-path[a][7]);
  return [1,2].map(k=>path[a][k]+(path[b][k]-path[a][k])*t);
}

export function matchSite(rows,m) {
  const gap=s=>Math.max(0,s.start_m-m,m-s.end_m);
  return rows.reduce((best,s)=>gap(s)<gap(best)?s:best);
}

export function link(site) {
  return "pass.html?project=skyline&map=0&layer=reference&vs=27&view=high&m="+site.m.toFixed(2);
}

export function cm(value) {
  if(value===null)return "No data";
  const n=Math.round(value*1000)/10;
  return (n>0?"+":"")+n.toFixed(1)+" cm";
}
