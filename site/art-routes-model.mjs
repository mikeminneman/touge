// Meter-addressed observation profiles. No season, material or colour rule
// transfers with a guide name. Each station belongs to its own survey frame.
export const offsets=[.75,1.5,2.5,4,6,9,12,16];
export const directions=["right","left"];
const signature=s=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s);
const finite=Number.isFinite;
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));

export function catalogue(register){
  const names=new Set();
  if(register?.version!==1||!Array.isArray(register.routes)||!register.routes.length)
    throw Error("Missing route list");
  for(const r of register.routes){
    if(!/^[a-z0-9_-]+$/.test(r.project)||typeof r.name!=="string"||!r.name||
       !["section","terrain","linked"].includes(r.type)||!signature(r.sha256)||
       !/^[a-f0-9]{16}$/.test(r.id)||names.has(r.project)||!finite(r.start)||!finite(r.end)||
       r.end<=r.start||!Number.isInteger(r.profiles)||r.profiles<2)
      throw Error("Broken or duplicate survey entry");
    names.add(r.project);
  }
  return register.routes;
}
export function validateIndex(index,entry){
  if(index?.version!==1||["project","id","start","end","type","profiles"].some(k=>index[k]!==entry[k])||
    !signature(index.mesh)||!signature(index.profile_sha256)||!signature(index.audit)||
    !Array.isArray(index.windows)||!index.windows.length||
    index.columns?.join("|")!=="guide_m|centre_z|right_width|left_width|right_z|left_z"||
    index.bands?.join("|")!=="relative_z|outward_slope|flags|living|understory|valid_plane"||
    index.offsets?.join("|")!==offsets.join("|")||index.stride!==(index.type==="terrain"?6:102))
    throw Error("Inconsistent profile registration");
  let end=index.start;
  for(const w of index.windows){
    if(w.from!==end||!finite(w.to)||w.to<=end)throw Error("Gap in registered windows");
    for(const side of directions){
      if(index.type==="terrain"){
        if(w[side]!==null)throw Error("Unexpected terrain-only cover");
      }else if(!(w[side]?.samples>0&&w[side]?.unknown>=0&&w[side].unknown<=w[side].samples))
        throw Error("Invalid evidence total");
    }
    end=w.to;
  }
  if(end!==index.end)throw Error("Truncated route review");
  return index;
}
export function profiles(bytes,index){
  const {stride,profiles:rows}=index,buf=new Float32Array(bytes);
  if(buf.length!==stride*rows)throw Error("Incomplete survey samples");
  const min=buf[0],max=buf[buf.length-stride];
  if(Math.abs(min-index.start)>.002||Math.abs(max-index.end)>.002)throw Error("Different sample origin or length");
  let lo=Infinity,hi=-Infinity;
  for(let i=0;i<rows;i++){
    const start=i*stride;
    if((i&&buf[start]<=buf[start-stride])||!(buf[start+2]>0)||!(buf[start+3]>0))
      throw Error("Unordered or inverted cross section");
    for(let j=0;j<stride;j++)if(!finite(buf[start+j]))throw Error("Invalid measurement");
    for(let q=start+6;q<start+stride;q+=6){
      const f=buf[q+2],a=buf[q+3],b=buf[q+4],ok=buf[q+5];
      if(!(f===0||f===16||Number.isInteger(f)&&f>=8&&f<16)||ok!==Number(!!(f&8))||
        a<0||a>1||b<0||b>1||(!ok&&(a||b||buf[q]||buf[q+1])))throw Error("Ground evidence does not match the mask");
    }
    lo=Math.min(lo,buf[start+1]);hi=Math.max(hi,buf[start+1]);
  }
  function station(x){
    let a=0,b=rows-1;
    while(b-a>1){
      const i=(a+b)>>1;
      if(buf[i*stride]<=x)a=i;else b=i;
    }
    return Math.abs(buf[b*stride]-x)<Math.abs(buf[a*stride]-x)?b:a;
  }
  function row(i){
    const j=clamp(i,0,rows-1)*stride;
    return buf.subarray(j,j+stride);
  }
  return {min,max,lo,hi,station,row,rows};
}

export function slice(row){
  const sites=[];
  if(row.length===6)return sites;
  for(const [j,side] of directions.entries())for(const [k,distance] of offsets.entries()){
    const first=6+(j*8+k)*6;
    const [z,slope,f,living,shade,ok]=row.subarray(first,first+6);
    // Driver looking forward. Left bank on the left of the plot.
    sites.push({x:(distance+row[j+2])*(j===1?-1:1),side,distance,z,slope,
      low:!!(f&1),mid:!!(f&2),high:!!(f&4),known:!!ok,ambiguous:f===16,living,shade});
  }
  return sites.sort((a,b)=>a.x-b.x);
}

export function shortlist(index){
  if(index.type==="terrain")return [];
  const result=[];
  for(const [metric,name] of [["upper","Overhead"],["steep","Steep bank"],["unknown","Coverage gap"]]){
    let best=0,hit;
    for(const w of index.windows)for(const side of directions){
      const k=w[side],rate=k[metric]/Math.max(k.samples,400);
      if(rate>best){
        best=rate;
        hit={name,side,from:w.from,to:w.to,metric,count:k[metric],total:k.samples};
      }
    }
    if(hit)result.push(hit);
  }
  return result;
}
