// Standalone, row-addressed sample of the generated deck and two IDW banks.
// A route never supplies parameters for another route.
// terrain.strips section contract, measured from each fitted deck edge.
export const columns=[0,.18,.4,.75,1.25,2,3,4.5,6.5,9,12];
const hex=s=>typeof s==="string"&&/^[0-9a-f]{64}$/.test(s);
const clamp=(x,low,high)=>Math.min(high,Math.max(low,x));

export function stripRegister(index) {
  const p=index.probe,q=p?.display;
  if(index.type!=="section"||p?.state!=="tested"||p.road_contact_change!==0||q?.version!==1||
     ![q.width,q.cols,q.rows,q.held,q.bytes].every(Number.isSafeInteger)||
     q.rows<2||q.width<2||q.cols!==q.width+20||p.rows!==q.rows||q.bytes<=0||
     q.held<0||q.held>20*(q.rows-1)||q.size!==16*q.rows*(1+q.cols)||q.size>256*1024*1024||
     q.deck_faces!==2*(q.rows-1)*(q.width-1)||!hex(q.tile)||!hex(q.unpacked)||!hex(q.digest))
    throw Error("No verified 3D strip on this route. Choose a surveyed section.");
  return q;
}

export function decodeStrip(buffer,index) {
  const {cols,rows,held,width,size}=stripRegister(index);
  if(buffer.byteLength!==size)throw Error("Wrong strip length");
  const path=new Float32Array(buffer,0,rows*4);
  const vertices=new Uint8Array(buffer,rows*16);
  const coords=new Float32Array(buffer,rows*16);
  if(Math.abs(path[0]-index.start)>.002||Math.abs(path[path.length-4]-index.end)>.002)
    throw Error("Guide and strip origins differ");
  const ends=new Uint32Array(rows);
  const indices=new Uint32Array(6*((rows-1)*(cols-1)-held));
  let cursor=0;
  const heldRows=new Map();
  for(let r=0;r<rows;r++){
    if(r>0&&!(path[r*4]>path[r*4-4]))throw Error("Unordered strip");
    for(let j=0;j<4;j++)if(!Number.isFinite(path[r*4+j]))throw Error("Missing route position");
    ends[r]=cursor;
    for(let c=0;c<cols;c++){
      const i=r*cols+c,k=16*i;
      if(!Number.isFinite(coords[4*i]+coords[4*i+1]+coords[4*i+2])||
         vertices[k+15]||vertices[k+14]>1||
         (c>=10&&c<10+width&&(vertices[k+12]||vertices[k+13]))||
         (vertices[k+14]&&(c>=10&&c<9+width||c===cols-1||r===rows-1)))
        throw Error("Bad corner, deck contact or missing ground");
      if(vertices[k+14]){
        const side=c<10?"right":"left";
        const key=side+"-"+r;
        const limit=columns[side==="right"?9-c:c-(cols-11)];
        const skip=heldRows.get(key)||{m:path[r*4],side,cells:0,limit};
        skip.limit=Math.min(skip.limit,limit);
        skip.cells++;heldRows.set(key,skip);
        continue;
      }
      if(r===rows-1||c===cols-1)continue;
      indices[cursor++]=i;indices[cursor++]=i+cols;indices[cursor++]=i+cols+1;
      indices[cursor++]=i;indices[cursor++]=i+cols+1;indices[cursor++]=i+1;
    }
  }
  if(cursor!==indices.length)throw Error("Missing display triangle");
  function station(s){
    let a=0,b=rows-1;
    while(b-a>1){
      const c=(a+b)>>>1;
      if(path[4*c]<=s)a=c;else b=c;
    }
    return a;
  }
  function at(s){
    const k=station(s)*4;
    const t=clamp((s-path[k])/(path[k+4]-path[k]),0,1);
    return [1,2,3].map(j=>path[k+j]+(path[k+j+4]-path[k+j])*t);
  }
  function extent(s){
    const first=ends[station(s-170)],end=ends[station(s+170)+1];
    return {first,count:end-first};
  }
  const groups=[];
  const tails={};
  for(const rec of heldRows.values()){
    const group=tails[rec.side];
    if(group&&rec.m-group.end<=5){
      group.end=rec.m;group.cells+=rec.cells;group.limit=Math.min(group.limit,rec.limit);
    }else{
      tails[rec.side]={...rec,end:rec.m};groups.push(tails[rec.side]);
    }
  }
  const limit=groups.reduce((width,g)=>Math.min(width,g.limit),12);
  return {vertices,indices,at,extent,cols,groups,limit};
}

export function camera(data,state){
  const m=state.m,rad=Math.PI/180;
  const start=data.at(m-1.8),end=data.at(m+1.8);
  const bearing=Math.atan2(end[1]-start[1],end[0]-start[0]);
  const angle=bearing-state.turn*rad,tilt=state.tilt*rad;
  const x=Math.cos(angle),y=Math.sin(angle),c=Math.cos(tilt),s=Math.sin(tilt);
  const forward=[x*c,y*c,-s],right=[y,-x,0],up=[x*s,y*s,c];
  const position=data.at(m),side=state.side;
  const target=[position[0]+Math.sin(bearing)*side,position[1]-Math.cos(bearing)*side,position[2]];
  const eye=target.map((v,j)=>v-forward[j]*state.range);
  return {eye,forward,right,up};
}

export function parameters(params,index){
  const field=(key,d,a,b)=>{
    const val=params.get(key);
    return val?.trim()&&Number.isFinite(+val)?clamp(+val,a,b):d;
  };
  return {m:field("m",(index.start+index.end)*.5,index.start,index.end),split:field("split",50,0,100),
    turn:field("turn",18,-180,180),tilt:field("tilt",32,9,87),range:field("range",29,6,75),
    side:field("side",0,-12,12),mask:params.get("mask")==="1"};
}
