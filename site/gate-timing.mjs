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
  function interpolate(m,key) {
    if(!Number.isFinite(m)||m<a[0][key]||m>a.at(-1)[key])return null;
    let lo=0,hi=a.length-1;
    while(hi-lo>1){
      const mid=Math.floor((lo+hi)/2);
      if(a[mid][key]<=m)lo=mid;
      else hi=mid;
    }
    const t=(m-a[lo][key])/(a[hi][key]-a[lo][key]), value=1-key;
    return a[lo][value]+(a[hi][value]-a[lo][value])*t;
  }
  const timed=m=>interpolate(m,0);
  if(!Array.isArray(clocks)||clocks.length<2||clocks[0]?.type!=="start"||
    clocks.at(-1)?.type!=="finish"||clocks.some((c,i)=>{
      const t=timed(c?.guide_m);
      return t===null || !Number.isFinite(c.timed_m) || Math.abs(t-c.timed_m)>.011 ||
        (i>0 && c.timed_m<=clocks[i-1].timed_m) || !Number.isFinite(c.gate_m) ||
        Math.abs(c.gate_m+a[0][1]-t)>.011;
    }) || Math.abs(clocks[0].timed_m)>.01 || Math.abs(clocks.at(-1).timed_m-length)>.01)return null;
  // The menu rounds the finish to the nearest metre. Map that exact input
  // to the finish gate rather than dropping a pin on the runoff.
  timed.finishKm=Math.round(length)/1000;
  timed.guideAtKm=km=>{
    if(!Number.isFinite(km) || km<0 || km>timed.finishKm)return null;
    if(km===0)return clocks[0].guide_m;
    if(km===timed.finishKm)return clocks.at(-1).guide_m;
    return interpolate(Math.min(km*1000,length),1);
  };
  timed.label=m=>{
    const v=timed(m);
    if(v===null)return "";
    if(Math.abs(v)<.5)return "Timing line";
    if(Math.abs(v-length)<.5)return "Finish";
    if(v<0)return Math.round(-v)+" m to start";
    if(v>length)return Math.round(v-length)+" m past finish";
    return (v/1000).toFixed(3)+" km timed";
  };
  return timed;
}

export async function readTiming() {
  try {
    const r=await fetch("generated/projects/skyline/timing.json",{cache:"no-store"});
    return r.ok?await r.json():null;
  } catch {return null;}
}
