// Lightweight silhouettes for pass.html. ENU local metres. No texture or game data.
// A split fan of leaves for grass, a wider scalloped crown for the low woody tier.
export function groundCover(rows) {
  const groups=["#787944","#526137","#827b44"].map((color,kind)=>({
    spec:{kind:"tree",color,name:["short-grass","low-scrub","tall-grass"][kind]},
    points:[], faces:[]
  }));
  for(const row of rows){
    if(!Array.isArray(row)||row.length!==7||!row.every(Number.isFinite))
      throw Error("Invalid ground cover");
    const [x,y,z,r,h,kind,seed]=row;
    if(!Number.isInteger(seed)||seed<0||seed>=16777216||!Number.isInteger(kind)||kind<0||kind>2||r<=0||h<=0)
      throw Error("Invalid ground cover dimensions");
    const {points,faces}=groups[kind];
    let state=seed;
    const rand=()=>((state=Math.imul(state,1664525)+1013904223>>>0)/4294967296);
    const phase=rand()*2*Math.PI;
    const woody=kind===1, blades=[7,10,12][kind];
    for(let j=0;j<blades;j++){
      const a=phase+j*2.39996, dx=Math.cos(a),dy=Math.sin(a);
      const reach=j===0?.04:.35+.55*rand();
      const top=j===0?1:.95-.32*reach+.15*(rand()-.5);
      const width=(woody?.37:.17)*(.69+.31*rand());
      const base=points.length/8;
      const vertex=(out,cross,up,n)=>{
        const nx=dx+cross*.85,ny=dy+cross*.85;
        const f=1/Math.hypot(nx,ny,n);
        points.push(x+r*(dx*out+dy*cross),y+r*(dy*out-dx*cross),z+h*up,nx*f,ny*f,n*f,0,0);
      };
      vertex(.15*reach,-width*.55,0,.14);
      vertex(.15*reach,width*.55,0,.14);
      vertex(.72*reach,-width,.67*top,.52);
      vertex(.72*reach,width,.67*top,.52);
      vertex(reach,0,top,1.8);
      faces.push(base,base+2,base+1,base+1,base+2,base+3,base+2,base+4,base+3);
    }
  }
  return groups.filter(g=>g.faces.length).map(({spec,points,faces})=>({
    spec,points:new Float32Array(points),faces:new Uint32Array(faces)
  }));
}
