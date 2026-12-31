// Original branchlets and bark for a local, independent stand-in for each
// referenced species. Atlas and mesh generators only consume fixed seeds.
const tau=2*Math.PI;
function random(seed){
  let n=seed>>>0;
  return ()=> (n=Math.imul(1664525,n)+1013904223>>>0)/4294967296;
}
const clamp=(n,a,b)=>Math.max(a,Math.min(n,b));
function shade(rgb,k){
  return "rgb("+rgb.map(n=>Math.round(clamp(n*k,0,255))).join(",")+")";
}
function branchlets(c,kind,column,r){
  const pine=kind===1,shrub=kind===3;
  const pale=[[126,139,75],[94,117,77],[134,147,85],[115,137,69]][kind];
  const deep=[[55,74,47],[48,68,55],[59,80,55],[55,79,52]][kind];
  const colour=(light,drift)=>{
    const m=clamp(light*.75+r()*.44-.19,0,1);
    return shade(deep.map((n,i)=>n+(pale[i]-n)*m),(1+drift)*(.8+.37*r()));
  };
  function tip(x,y,angle,len,w,light){
    c.save();c.translate(x,y);c.rotate(angle);
    c.fillStyle=colour(light,0);
    c.beginPath();c.moveTo(0,0);
    c.bezierCurveTo(-w*.32,-len*.29,-w*.65,-len*.56,0,-len);
    c.quadraticCurveTo(w*.80,-len*.48,0,0);c.fill();
    c.fillStyle=colour(light+.17,.07);
    c.beginPath();c.moveTo(0,0);c.lineTo(0,-len);
    c.quadraticCurveTo(w*.48,-len*.49,0,0);c.fill();
    c.restore();
  }
  function trace(a,b,w,colour){
    c.strokeStyle=colour;c.lineWidth=w;
    c.beginPath();c.moveTo(...a);c.lineTo(...b);c.stroke();
  }
  const drift=(column-1)*.08;
  const density=[1.05,.93,.87][column%3];
  const n=shrub?8:pine?14:11;
  const shoots=[];
  for(let i=0;i<n;i++){
    const u=(i+.35+r()*.33)/n;
    const top=Math.sin(Math.PI*u)**.68;
    const x=43+u*298;
    const y=326-(.77+.23*r())*(91+top*169);
    const mid=[192+(x-192)*(.45+.18*r()),351+(y-351)*.43];
    trace([192,374],mid,shrub?2.3:3.3,"#655443");
    trace(mid,[x,y],1.7,"#584936");
    for(let j=0;j<10;j++){
      const f=.15+j*.085;
      const ax=mid[0]+(x-mid[0])*f,ay=mid[1]+(y-mid[1])*f;
      const step=j%2?1:-1;
      const sx=ax+step*(pine?28:32)*(.5+r()*.62);
      const sy=ay-(pine?14:25)*(.4+r()*.73);
      trace([ax,ay],[sx,sy],1.2,"#5a5e3b");
      shoots.push([sx,sy,Math.atan2(sx-ax,ay-sy),step]);
    }
  }
  shoots.sort((a,b)=>b[1]-a[1]);
  for(const [x,y,angle,step] of shoots){
    const l=.92-y/490+drift;
    const leaves=(pine?20:shrub?6:10)*density;
    for(let i=0;i<leaves;i++){
      const t=Math.sqrt(r())*(pine?18:22),a=tau*r();
      const px=x+t*Math.cos(a),py=y+t*Math.sin(a);
      const blade=(pine?19:shrub?39:24)*(.62+.8*r());
      const pointing=pine?angle+1.9*(r()-.5):angle+step*(r()*2.95-1.22);
      const length=Math.min(blade,px-6,378-px,py-6,378-py);
      if(length>3)tip(px,py,pointing,length,length*(pine?.17:shrub?.39:.65),l);
    }
  }
}
function bark(c,kind,r){
  const base=[[115,100,81],[114,89,65],[148,139,119],[130,124,98]][kind];
  c.fillStyle=shade(base,.99);c.fillRect(0,0,384,384);
  for(let i=0;i<780;i++){
    let x=384*r(),y=444*r()-60;
    const width=1+Math.pow(r(),3)*11;
    c.strokeStyle=shade(base,.66+.62*r());c.lineWidth=width;
    c.beginPath();c.moveTo(x,y);
    for(let j=0;j<6;j++){
      x+=6*r()-3;y+=5+r()*15;c.lineTo(x,y);
    }
    c.stroke();
  }
  for(let i=0;i<3900;i++){
    c.fillStyle=shade(base,.49+r()*.94);
    const x=r()*384,y=r()*384;
    c.fillRect(x,y,kind===2?.9+r()*13:.3+r()*3,.65+r()*4);
  }
}
export function foliageAtlas(){
  const canvas=document.createElement("canvas");
  canvas.width=canvas.height=1536;
  const c=canvas.getContext("2d",{alpha:true});
  for(let row=0;row<4;row++)for(let col=0;col<4;col++){
    const r=random(0x1716f8+(4*row+col)*779);
    c.save();c.translate(col*384,row*384);c.beginPath();c.rect(0,0,384,384);c.clip();
    if(row===3)bark(c,col,r);else branchlets(c,col===3?3:row,col,r);
    c.restore();
  }
  return canvas;
}

export const speciesFirst=17;
export function species(model,seed){
  // Two independent scaffold seeds per family. The viewer keeps every root.
  const type=model===10?3:model<15?0:model<17?1:2;
  return speciesFirst+2*type+(seed<.5?0:1);
}

const move=(p,angle,rise,reach)=>[p[0]+reach*Math.cos(angle),p[1]+reach*Math.sin(angle),p[2]+rise];
export function crown(shape,lod){
  const kind=(shape-speciesFirst)>>1,variant=(shape-speciesFirst)&1;
  const pine=kind===1,birch=kind===2,bush=kind===3,near=lod===0;
  const vertices=[],indices=[];
  function pin(point,u,v,ink){
    const [x,y,z]=point;
    const radius=Math.hypot(x,y),scale=1/Math.max(1,radius);
    // Compress upper boughs progressively toward their tips. Avoid broad,
    // clipped fans whenever branch reach approaches the registered upper cap.
    const t=clamp((z-.56)/.45,0,1);
    const height=bush?z:z-t*t*(.137*radius+.039*variant*x+.035*y);
    vertices.push(x*scale,y*scale,clamp(height,-.007,1),u,v,ink);
    return vertices.length/6-1;
  }
  function stem(a,b,width,next,n){
    // Orthonormal ring around a non-vertical segment. End-rings extend into
    // the fork to keep the trunk intact from reverse and overhead views.
    const dx=b[0]-a[0],dy=b[1]-a[1],dz=(b[2]-a[2])*2.7;
    const l=Math.hypot(dx,dy,dz),u=Math.hypot(dx,dy);
    const normal=u>.00001?[-dy/u,dx/u]:[1,0];
    const ortho=[normal[1]*dz/l,-normal[0]*dz/l,u/l/2.7];
    function ring(i,p,w,z){
      const q=tau*i/n,c=Math.cos(q),s=Math.sin(q);
      return pin([p[0]+w*(normal[0]*c+ortho[0]*s),p[1]+w*(normal[1]*c+ortho[1]*s),
        p[2]+w*ortho[2]*s],kind*.25+.004+.242*i/n,.758+.234*z,.87+.16*c);
    }
    for(let i=0;i<=n;i++){
      const j=ring(i,a,width,1);ring(i,b,next,0);
      if(i)indices.push(j-2,j-1,j,j,j-1,j+1);
    }
  }
  function spray(p,angle,halfWidth,reach,rise,twist,tone,variant,fold){
    const sn=Math.sin(angle),cs=Math.cos(angle);
    const u=bush?3:variant%3,v=bush?variant%3:kind;
    const segments=fold?2:1;
    for(let i=0;i<=segments;i++){
      const f=i/segments*2-1;
      const at=t=>{
        const x=f*halfWidth*(.85+.15*t);
        const y=t*reach+halfWidth*(1-Math.abs(f))*.28;
        const z=p[2]+t*rise+x*twist+t*(1-Math.abs(f))*(bush?.078:.027);
        return pin([p[0]-sn*x+cs*y,p[1]+cs*x+sn*y,z],
           .25*u+.002+.246*i/segments,.25*v+.248-.246*t,tone*(.79+.26*t));
      };
      const j=at(0);at(1);
      if(i)indices.push(j-2,j-1,j,j,j-1,j+1);
    }
  }

  const randomSeed=0x578331+shape*883;
  if(bush){
    // Small, wide willow groups are strongest at the lower branches. Offset
    // individual shoots around the measured root and break up the upper edge.
    const r=random(randomSeed);
    for(let j=0;j<[23,11,5][lod];j++){
      const angle=j*2.39996+.71*r(),k=j%5;
      const radial=k===0?.05+.08*r():k===1?.24+.1*r():.35+.19*r();
      const base=move([0,0,0],angle,r()*.066-.02,radial);
      const lift=k===0?.82+.12*r():k===1?.54+.30*r():.21+.43*r();
      const reach=k===0?.035+.12*r():.11+.16*r();
      const w=(k===0?.21:.26)*(.76+.32*r())*[1,1.32,1.6][lod];
      const a=angle+1.54*(r()-.5);
      spray(base,a,w,reach,lift,.76*(r()-.5),.82+.31*r(),j,near);
      if(near&&k>=2){
        spray(base,a+1.67,.14,.14,lift*.71,.22,.8,j+2,false);
      }
    }
    return {vertices,indices};
  }

  const lean=variant?.11:-.087;
  const trunk=z=>[lean*z+.056*Math.sin(z*9),.066*Math.sin(z*6),z];
  const rings=[[-.007,.084],[.028,.057],[.097,.044],[.242,.04],[.445,.031],[.693,.021],[.855,.013]];
  if(near){
    for(let j=0;j<5;j++){
      const a=j*2.39996;
      if(!pine&&(j+variant)%3!==0){
        const foot=move(trunk(.002),a,0,.164+.104*Math.sin(a*9));
        spray(foot,a,.192,.085,.018+.021*Math.cos(a)**2,.019,.82,j,true);
      }
      stem(trunk(.048),move(trunk(0),a,-.007,.17+.06*Math.sin(a*7)),.039,.012,4);
    }
    for(let i=1;i<rings.length;i++){
      const [z,w]=rings[i-1],[high,w2]=rings[i];
      stem(trunk(z),trunk(high),w,w2,birch?6:8);
    }
  }else stem([0,0,-.007],trunk(.75),.052,.019,lod===2?3:5);

  // All LODs share the same primary branch directions and lower silhouette.
  // At distance, each fan covers more of its host bough with fewer folds.
  const layers=pine?11:9;
  for(let i=0;i<layers;i++){
    const r=random(randomSeed+i*3571);
    const t=i/(layers-1),angle=2.39996*i+variant*1.17+r()*.5;
    const rootHeight=(pine?.11:birch?.143:.125)+.51*t+r()*.048;
    const root=trunk(rootHeight);
    const radius=(pine?1.-t*.68:.81+.22*Math.sin(t*4.4))*(.78+r()*.19)*(1.-t*t*(pine?.12:.23));
    const start=move(root,angle,.064+.03*r(),radius*.29);
    const tip=move(start,angle+.39*(r()-.5),pine?.002+.05*r():birch?.046+.058*r():.067+.05*r(),radius*.28);
    const brightness=.81+.14*t+.13*r();
    const span=radius*(near?.429:lod===1?.605:.81);
    const lift=(birch?.094:pine?.122:.139)+r()*.082;
    if(near&&i<3&&!pine){
      const sag=move(tip,angle,-.062-.033*i,.13);
      stem(tip,sag,.010,.006,3);
      spray(sag,angle,span*.71,.14,.087+.043*i,.27,.82,i,true);
      spray(sag,angle-1.31,span*.68,.08,.162,-.21,.76,i+1,true);
    }
    if(near){
      if(!pine){
        const high=move(start,angle+.25,.073+.084*r(),radius*.18);
        stem(start,high,.012,.006,3);
        spray(high,angle-.69,span*.85,.18,.056+.031*r(),.25*(r()-.5),brightness+.09,i,true);
        spray(high,angle+.92,span*.91,.22,.063+.051*r(),.22*(r()-.5),brightness,i+1,true);
      }
      if(birch&&i>1){
        const edge=move(tip,angle,.049,.074);
        stem(tip,edge,.009,.004,3);
        spray(edge,angle+.15,span,.11,.065,.071,.91,i+1,true);
        spray(edge,angle-.42,span*.65,.074,-.067,.047,.84,i+2,true);
      }
      stem(root,start,.024,.017,4);stem(start,tip,.018,.009,3);
      for(let side of [-1,1]){
        const a=angle+side*(.64+.4*r());
        const fork=move(start,a,.032+.084*r(),radius*(.22+.14*r()));
        stem(start,fork,.011,.004,3);
        spray(fork,a,span,.29*radius,lift*(.54+.52*r()),.21*(r()-.5),brightness,jitter(i,side),true);
        if(!pine){
          const tuft=move(fork,a,-.037,.044);
          spray(tuft,a+side*.87,span*.8,.25*radius,lift*.95,.14*side,brightness*.95,i+2,true);
        }
      }
    }else if(lod===1)stem(root,tip,.021,.006,3);
    if(lod===2){
      spray(root,angle,span,.35*radius,lift*1.7,.14*(r()-.5),brightness,i,false);
      continue;
    }
    spray(near?tip:start,angle,span,.30*radius,lift,.21*(r()-.5),brightness,i,true);
    spray(start,angle+1.48,span*1.04,.17*radius,lift*1.22,.23*(r()-.5),brightness*.92,i+1,near);
    if(near&&!pine)spray(start,angle-1.32,span,.32*radius,lift*.96,.26*(r()-.5),brightness*.94,i+2,true);
  }
  function jitter(i,side){return (i+3+side)%3;}
  // A broken crown rather than a round horizontal cap.
  const r=random(randomSeed+7853);
  for(let j=0;j<[10,6,3][lod];j++){
    const angle=j*2.039;
    const base=j<3?.759:.64+.076*r();
    const bundled=move(trunk(base),angle,0,j<3?.041:r()*(pine?.08:.18));
    const spread=(pine?.29:.47)*(.7+.38*r())*(j<3?.56:1);
    const rise=j<3?.157+.066*r():.13+.098*r();
    spray(bundled,angle,spread,j<3?.054:.2,rise,.28*(r()-.5),.94,j,near);
    if(near&&j<6){
      const high=move(bundled,angle,rise*.69,.11+.13*r());
      stem(bundled,high,.011,.005,3);
      spray(high,angle+.38,spread*.83,.14,.064+.026*r(),.19*(r()-.5),1.01,j+1,true);
      spray(high,angle+1.24,spread*.63,.08,.068,.16,1.04,j+2,true);
    }
  }
  return {vertices,indices};
}
