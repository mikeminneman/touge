// Isolated alternative for the near-tree bins. A 3 by 3 region of a
// 4 by 4 atlas carries original branchlets. Leave the bark row intact.
import {foliageAtlas} from "./growth-crown.mjs";
import {canopy,canopyIndex} from "./sky-canopy.mjs";

const tile=384, edge=3*tile;
function random(n){
  return ()=> (n=Math.imul(n,1664525)+1013904223>>>0)/4294967296;
}
function step([x,y],a,l){return [x+l*Math.sin(a),y-l*Math.cos(a)];}
function mix(p,q,t){return p.map((a,i)=>a+(q[i]-a)*t);}
const sat=k=>Math.max(0,Math.min(k,1));

// Scaffold tips in texture coordinates. Different lengths, orientations,
// gaps and offsets on each spray. The last few twigs hang below the fork.
// Splitting the stem high up avoids a shared radiating wheel at its base.
const sprays=[
  [[154,63],[202,106],[84,138],[267,91],[136,177],[314,184],[234,206],[56,240],[127,277],[270,269],[185,319]],
  [[222,52],[129,91],[91,178],[245,150],[308,115],[169,205],[298,231],[68,261],[183,271],[250,323]],
  [[105,88],[187,69],[280,140],[148,145],[39,170],[206,213],[105,259],[311,215],[263,268],[169,296]]
];
function branch(data,kind,col){
  const rand=random(90211+kind*4597+col*7919);
  const pine=kind===1, birch=kind===2;
  const low=[[42,60,41],[35,53,45],[48,66,48]][kind];
  const high=[[117,132,74],[93,111,74],[124,140,82]][kind];
  const leafColour=f=>mix(low,high,sat(f)).map(v=>v*(.91+rand()*.17));
  // Anti-aliased, tapered blade or twig, with a bent midrib. Write straight
  // alpha. The texture upload applies premultiplication only once.
  function mark(p,angle,len,w,bend,colour,wood=false){
    const dx=Math.sin(angle),dy=-Math.cos(angle);
    const q=[p[0]+dx*len,p[1]+dy*len];
    const pad=w+Math.abs(bend)+1;
    const l=Math.max(5,Math.floor(Math.min(p[0],q[0])-pad)),r=Math.min(tile-6,Math.ceil(Math.max(p[0],q[0])+pad));
    const a=Math.max(5,Math.floor(Math.min(p[1],q[1])-pad)),b=Math.min(tile-6,Math.ceil(Math.max(p[1],q[1])+pad));
    for(let y=a;y<=b;y++)for(let x=l;x<=r;x++){
      const px=x+.5-p[0],py=y+.5-p[1],t=(px*dx+py*dy)/len;
      if(t<0||t>1)continue;
      const f=4*t*(1-t);
      const side=-dy*px+dx*py-bend*f;
      const half=w*(wood?1.-.4*t:(pine?.28+.72*f:Math.sqrt(f)*(.76+.49*(1-t))));
      const cover=sat(half+.5-Math.abs(side));
      if(!cover)continue;
      const j=((y+kind*tile)*edge+x+col*tile)*4;
      const old=data[j+3]/255*(1-cover);
      const alpha=old+cover;
      const shade=wood?1.:(side<0?.89:1.05)+.12*t;
      for(let k=0;k<3;k++)data[j+k]=(colour[k]*cover*shade+data[j+k]*old)/alpha;
      data[j+3]=255*alpha;
    }
    return q;
  }
  function twig(p,q,w){
    const l=Math.hypot(q[0]-p[0],q[1]-p[1]);
    if(l>0)mark(p,Math.atan2(q[0]-p[0],p[1]-q[1]),l,w,0,[63,68,47],true);
  }
  const trunk=[[192,374],[183+rand()*18,307],[165+rand()*42,228],[171+rand()*44,157],[156+rand()*52,80]];
  for(let j=1;j<trunk.length;j++)twig(trunk[j-1],trunk[j],2.05-.29*j);
  const shoots=[];
  for(const [a,b] of sprays[(col+kind)%3]){
    const center=[a+rand()*16-8,b+rand()*17-8];
    const i=b<129?3:b<201?2:b<270?1:0;
    const root=mix(trunk[i],trunk[i+1],.19+.67*rand());
    const angle=Math.atan2(center[0]-root[0],root[1]-center[1]);
    const joint=mix(root,center,.55);
    joint[1]+=11+15*rand();
    twig(root,joint,1.54);
    twig(joint,center,1.04);
    const count=pine?9:7;
    const scale=.82+.31*rand(),light=.18+.49*(1-b/tile)+.28*rand()-.12;
    for(let k=0;k<count;k++){
      const turn=(2*(k+.2+.6*rand())/count-1)*1.36;
      const from=mix(joint,center,.22+.74*rand());
      const theta=angle*.64+turn;
      const length=(30+rand()*35)*scale;
      const to=step(from,theta,length);
      twig(from,to,.79);
      shoots.push({from,theta,length,light:light+.22*rand(),scale});
    }
  }
  shoots.sort((a,b)=>b.from[1]-a.from[1]);
  for(const {from,theta,length,light,scale} of shoots){
    const n=pine?41:birch?17:16;
    for(let k=0;k<n;k++){
      const t=(k+rand())/n;
      const side=k%2?1:-1;
      const a=theta+side*(.48+rand()*1.15)*(1-.33*t);
      const p=step(from,theta,length*t);
      const reach=rand()*(pine?4:11);
      const start=step(p,a,reach);
      const len=(pine?23:birch?17:19)*scale*(.62+.62*rand());
      const width=len*(pine?.073:birch?.236:.262);
      if(start[0]<10||start[0]>374||start[1]<10||start[1]>370)continue;
      if(reach>4)twig(p,start,.51);
      const orient=a+(rand()-.5)*(pine?.32:1.06);
      const end=step(start,orient,len);
      if(end[0]<10||end[0]>374||end[1]<10||end[1]>374)continue;
      mark(start,orient,len,width,(rand()-.5)*len*.27,
          leafColour(light+(rand()-.53)*.47+.17*t));
    }
  }
}

export function canopyLeafPixels(){
  const data=new Uint8ClampedArray(edge*edge*4);
  for(let row=0;row<3;row++)for(let col=0;col<3;col++)branch(data,row,col);
  return data;
}

export function canopyAtlas(){
  const canvas=foliageAtlas();
  const c=canvas.getContext("2d");
  c.putImageData(new ImageData(canopyLeafPixels(),edge,edge),0,0);
  return canvas;
}

// Rebuild the leaf surfaces on the same scaffold as V4, using the physical
// twig and its outward direction. Four samples across each arc replace
// the high two-plane ridge. The canopy still occupies one draw per family.
export function canopyFine(shape){
  const source=canopy(shape),v=source.vertices,ids=source.indices;
  const vertices=[],indices=[];
  const next=random(457051+shape*4871),pine=shape===19||shape===20;
  const foot=50+6*(pine?0:3+(shape-17)%2)+4*(shape>=21?7:9);
  const point=i=>v.slice(6*i,6*i+3);
  const limit=(x,y,z)=>{
    const scale=Math.max(1,Math.hypot(x,y)/.996);
    return [x/scale,y/scale,z>.895?.895+.093*Math.tanh((z-.895)/.093):z];
  };
  function segment(first,num){
    const p=point(first+1),q=point(first+num-2);
    const tileX=Math.floor(4*v[first*6+3]),tileY=Math.floor(4*v[first*6+4]);
    const flip=v[first*6+3]>v[(first+2)*6+3];
    const left=point(first),right=point(first+2);
    const ax=right[0]-left[0],ay=right[1]-left[1],len=Math.hypot(ax,ay);
    const x=ax/len,y=ay/len;
    const spread=len*(.55+.121*next());
    const slope=(right[2]-left[2])/len*.45;
    const tip=point(first+num-1),edge=point(first+num-3);
    const lift=(q[2]-p[2])*.87+(pine?.009:.019);
    const twist=(tip[2]-edge[2])*.27;
    const stepX=q[0]-p[0],stepY=q[1]-p[1];
    const drop=spread*(.053+.048*next());
    const drift=spread*(next()-.5)*.39,depth=spread*(.15+.27*next());
    const start=vertices.length/6;
    const tone=.989*v[(first+num-2)*6+5];
    const spans=num===6?2:3;
    for(let k=0;k<=spans;k++){
      const f=2*k/spans-1;
      for(let row=0;row<2;row++){
        const t=row?1.03:-.024;
        const across=f*spread*(.84+.16*t)+drift*t*t;
        const curl=depth*(f*f-.11);
        const height=p[2]+lift*t+across*slope+twist*f*t-drop*(f*f-.11)*t;
        const sample=limit(p[0]+across*x+curl*y+stepX*t,p[1]+across*y-curl*x+stepY*t,height);
        vertices.push(...sample,(tileX+.011+.978*(flip?1-k/spans:k/spans))*.25,
          (tileY+(row?.011:.989))*.25,tone*(.855+.145*t+.052*f));
      }
      if(k){const j=start+k*2;indices.push(j-2,j-1,j,j,j-1,j+1);}
    }
  }
  for(let i=0;i<ids.length;){
    const start=i,first=ids[i];let last=first;
    do{
      last=Math.max(last,ids[i],ids[i+1],ids[i+2]);
      i+=3;
    }while(i<ids.length&&ids[i]<=last);
    const n=last-first+1;
    if(first<foot||v[first*6+4]>=.75){
      const offset=vertices.length/6-first;
      vertices.push(...v.slice(6*first,6*(last+1)));
      for(let j=start;j<i;j++)indices.push(ids[j]+offset);
    }else{
      if((n!==6&&n!==9)||ids[start+2]!==first+3)throw Error("Unknown canopy strip");
      segment(first,n);
    }
  }
  return {vertices,indices};
}

export function canopyFineIndex(index,file,row){
  // Additional grazing summit rays after curling the lateral sprays.
  if((row===33&&file==="bda5d429e5b4fd0236cdfd79cc35fd2d8946f520b26ba17bad8c5891dfc5d61b.bin")||
     (row===1&&file==="807f793b5ecdf063ba32e95c562fb52c37e96df003ab3a41afc6e02559c0c3de.bin"))return -1;
  return canopyIndex(index,file,row);
}
