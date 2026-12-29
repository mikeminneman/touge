// Guide stations remain the permanent note keys. Only labels use the ACR centreline.
export function timingFor(data,build,ride=null) {
  const hash=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
  if(data?.schema!=="touge.skyline-timing.v1" || data.project!=="skyline" ||
    data.guide!=="skylines" || !hash(data.stage_sha256) || !hash(data.collision_sha256) ||
    data.stage_sha256!==build?.stage || data.collision_sha256!==build.collision ||
    typeof data.frame!=="string" || !data.frame || (ride && ride.frame!==data.frame))return null;
  const {samples:a,clocks,length_m:length,total_distance_m:total,guide_length_m:guide}=data;
  if (![length,total,guide,data.max_error_m].every(Number.isFinite) ||
      !(length>0 && total>length && guide>0 && data.max_error_m>=0 && data.max_error_m<=0.010001) ||
      !Array.isArray(a) || a.length<3 ||
      a.some((p,i)=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||
        (i>0 && (p[0]<=a[i-1][0]||p[1]<=a[i-1][1]))) ||
      Math.abs(a[0][0])>.01 || a[0][1]>=0 || Math.abs(a.at(-1)[0]-guide)>.01 ||
      Math.abs(a.at(-1)[1]-a[0][1]-total)>.01 || a.at(-1)[1]<=length)return null;
  function timed(m) {
    if(!Number.isFinite(m)||m<a[0][0]||m>a.at(-1)[0])return null;
    let lo=0,hi=a.length-1;
    while(hi-lo>1){
      const mid=Math.floor((lo+hi)/2);
      if(a[mid][0]<=m)lo=mid;
      else hi=mid;
    }
    const t=(m-a[lo][0])/(a[hi][0]-a[lo][0]);
    return a[lo][1]+(a[hi][1]-a[lo][1])*t;
  }
  if(!Array.isArray(clocks)||clocks.length<2||clocks[0]?.type!=="start"||
    clocks.at(-1)?.type!=="finish"||clocks.some((c,i)=>{
      const t=timed(c?.guide_m);
      return t===null || !Number.isFinite(c.timed_m) || Math.abs(t-c.timed_m)>.011 ||
        (i>0 && c.timed_m<=clocks[i-1].timed_m) || !Number.isFinite(c.gate_m) ||
        Math.abs(c.gate_m+a[0][1]-t)>.011;
    }) || Math.abs(clocks[0].timed_m)>.01 || Math.abs(clocks.at(-1).timed_m-length)>.01)return null;
  return timed;
}

export async function readTiming() {
  try {
    const r=await fetch("generated/projects/skyline/timing.json",{cache:"no-store"});
    return r.ok?await r.json():null;
  } catch {return null;}
}
