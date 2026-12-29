const names={
  N6200:["Ashinoko bend","Look straight ahead. The bend brings the peak close to the centre of the windscreen. Follow the tree line as it crosses the lower flanks."],
  N620:["Nagao ridge","An extended view just left of centre. Compare the lower eyes to see how the verge changes the foreground."],
  N2080:["Over the crest","Watch the cut in the ridge ahead. In the wider view the shoulders of the cone appear before the road turns."],
  N9335:["Shakushi","Look to the left of the road. The gap is wide enough to check the shape of the upper slope."],
  N10630:["South ridge","A lower ridge clips the foot of the upper cone. The mountain still appears close to the direction of travel."],
  S3675:["Right-hand glimpse","Look close to the right edge of the windscreen. Nearby survey returns make the following opening at 3,705 m less certain."],
  S3721:["Behind the bank","Watch the upper slope disappear behind the bank. At 3,721 m the centre and lower eyes catch different amounts of the flank."],
  N12939:["Toll plaza","The centre view meets a building. Try the two lower eyes. Sightlines change across the approach, particularly beside the glazing."],
};
export const eyes=[["Centre",1.32,0],["Low left",.965,-1.1],["Low right",.965,1.1]];
// Same tile sizes as skyline_study.batches. Group the checked archive indices
// in memory, preserving complete faces and their order within each cell.
export function partition(points,indices,kind){
  const side=kind==="vista"?2048:192, small=indices.length<27000;
  const buckets=new Map(), ids=new Uint32Array(indices.length/3);
  for(let i=0;i<indices.length;i+=3){
    const a=indices[i]*8,b=indices[i+1]*8,c=indices[i+2]*8;
    const x=Math.floor((points[a]+points[b]+points[c])/(3*side));
    const y=Math.floor((points[a+1]+points[b+1]+points[c+1])/(3*side));
    const key=small?0:x*100000+y;
    let cell=buckets.get(key);
    if(!cell){cell={index:buckets.size,size:0};buckets.set(key,cell);}
    ids[i/3]=cell.index;cell.size+=3;
  }
  const cells=[...buckets.values()],ordered=new Uint32Array(indices.length);
  let next=0;
  for(const cell of cells){cell.start=cell.write=next;next+=cell.size;}
  for(let i=0;i<indices.length;i+=3){
    const cell=cells[ids[i/3]];
    ordered[cell.write++]=indices[i];
    ordered[cell.write++]=indices[i+1];
    ordered[cell.write++]=indices[i+2];
  }
  indices.set(ordered);
  return cells.map(({start,size})=>{
    const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
    for(let j=start;j<start+size;j++)for(let k=0;k<3;k++){
      const v=points[8*indices[j]+k];
      lo[k]=Math.min(lo[k],v);hi[k]=Math.max(hi[k],v);
    }
    return [start,size,...lo.map((v,k)=>(v+hi[k])/2),.01+Math.hypot(...lo.map((v,k)=>hi[k]-v))*.5];
  });
}
export function label(id){return names[id];}
export function check(data,archive,hash){
  const ok=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
  const sample=a=>a===null||(Array.isArray(a)&&a.length===5&&[0,1].includes(a[4])&&a[0]>0&&a.slice(0,4).every((n,i)=>
    Number.isInteger(n)&&n>=0&&(!i||n<=a[i-1])));
  if(data.type!=="touge/fuji-drive/2"||data.archive!=="b"+archive.archive||data.index!==hash||
    data.frame!==archive.frame||archive.axes!=="ENU"||!ok(data.peak)||!ok(data.origin)||
    !data.origin.every((v,i)=>v===archive.origin[i])||!Number.isFinite(data.total)||data.total<=0||
    !Array.isArray(data.clips)||!data.clips.length||new Set(data.clips.map(c=>c.id)).size!==data.clips.length||
    !data.clips.every(c=>Object.hasOwn(names,c.id)&&Number(c.id.slice(1))>=120&&Number(c.id.slice(1))+120<=data.total&&
      c.series.length===3&&c.series.every(line=>line.length===241&&line[120]&&line.every(sample))))
    throw Error("The visibility measurements and driving archive do not match.");
  return {...archive,type:"trackside",pathSha256:data.pathSha256,total:data.total,pathRows:data.pathRows};
}
export function choose(clips,query){
  const q=new URLSearchParams(query);
  const pick=(name,defaultValue,min,max)=>{
    const n=Number(q.get(name)??defaultValue);
    return Number.isFinite(n)?Math.min(max,Math.max(min,n)):defaultValue;
  };
  return {clip:clips.find(c=>c.id===q.get("view"))??clips[0],eye:Math.round(pick("eye",0,0,2)),
    offset:pick("t",120,0,240),air:pick("air",.45,.25,1.3),pin:q.get("pin")!=="0"};
}
export function view(state){
  const {clip,offset,eye,air}=state,back=clip.id.startsWith("N");
  const d=Number(clip.id.slice(1))+(offset-120)*(back?-1:1);
  const [,height,lateral]=eyes[eye];
  return {d,back,height,lateral,air,trees:true,plants:0,shadows:true,compare:"cover",
    split:0,yaw:0,pitch:-3,fov:80};
}
export function fraction(row){
  return row===null?null:row[2]/row[0];
}
export function bearing(state){
  const {clip,eye,offset}=state;
  const row=clip.series[eye][Math.round(offset)];
  const pick=clip.id==="S3721"&&Math.abs(offset-120)<.005;
  let story=label(clip.id)[1];
  if(pick&&eye===0){
    story="The official summit point clears the bank. The lower modelled peak is hidden, but a sliver of flank remains. One of 65 rays catches it. A finer 1080p check sees 10 of 2,061 pixels.";
  }else if(pick){
    story="This lower eye changes the sightline. Select Centre to check the small piece of flank visible at 3,721 m.";
  }
  return {
    marker:row?.[4]?"FUJI":"PEAK HIDDEN",
    readout:row?row[2]+"/"+row[0]+" base  ·  "+row[3]+"/"+row[0]+" proposed":"Outside the scan",
    story,
  };
}
export function pathShape(series){
  let curves=[],open=false;
  for(let i=0;i<series.length;i++){
    const f=fraction(series[i]);
    if(f===null){open=false;continue;}
    curves.push((open?"L":"M")+i+" "+(31-30*f).toFixed(2));
    open=true;
  }
  return curves.join(" ");
}
export function projection(pose,target){
  const delta=target.map((x,i)=>x-pose.eye[i]);
  const dot=v=>v.reduce((a,n,i)=>a+n*delta[i],0);
  const depth=dot(pose.forward),factor=.5/(depth*Math.tan(40*Math.PI/180));
  if(depth<=0)return null;
  const x=.5+dot(pose.right)*factor,y=.5-dot(pose.up)*factor*16/9;
  return x<0||x>1||y<0||y>1?null:{x,y,km:Math.hypot(...delta)/1000};
}
