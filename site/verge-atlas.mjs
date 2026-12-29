// Original deterministic silhouettes. No photographs or game art are used.
import {atlasSize} from "./verge-model.mjs";

export function sprigs(openCrown=false){
  const canvas=document.createElement("canvas");
  canvas.width=4*atlasSize; canvas.height=2*atlasSize;
  const c=canvas.getContext("2d");
  let state=13171;
  const rng=()=> (state=Math.imul(state,1664525)+1013904223>>>0)/4294967296;
  const tint=(rgb,s)=>"rgb("+rgb.map(v=>Math.round(v*s)).join(",")+")";

  function blade(x,y,dx,dy,bend,width,ink){
    c.beginPath();
    c.moveTo(x-width*.35,y);
    c.quadraticCurveTo(x+dx*.4+bend-width,y+dy*.66,x+dx,y+dy);
    c.quadraticCurveTo(x+dx*.4+bend+width,y+dy*.66,x+width*.35,y);
    c.fillStyle=ink; c.fill();
  }
  function stem(x,y,u,v,w,col) {
    c.beginPath(); c.moveTo(x,y); c.lineTo(u,v);
    c.lineWidth=w; c.strokeStyle=col; c.stroke();
  }
  function leaf(x,y,angle,len,w,col) {
    c.save(); c.translate(x,y); c.rotate(angle);
    blade(0,0,0,-len,len*.16,w,col);
    c.restore();
  }
  function tussock(dry){
    for(let i=0;i<148;i++){
      const x=128+(rng()-.5)*108;
      const w=(rng()-.5)*119+(x-128)*.27;
      const h=(.3+.68*rng())*(201-Math.abs(w)*.69);
      const stalk=rng()<.086;
      const dryLeaf=stalk||rng()<(dry?.39:.14);
      const col=dryLeaf?[186,160,97]:[130,143,68];
      const s=.6+.61*rng();
      const gradient=c.createLinearGradient(x,247,x+w,246-h);
      gradient.addColorStop(0,tint([66,54,32],.71));
      gradient.addColorStop(.55,tint(col,.68*s));
      gradient.addColorStop(1,tint(col,s));
      if(stalk){
        const a=x+w*.5,y=209-h;
        stem(x,248,a,y,1.25,gradient);
        for(let j=0;j<12;j++){
          const side=(j%2?1:-1)*(3+4*rng());
          blade(a,y+j*1.75,side,-5-9*rng(),1,1.5,tint([208,181,124],s));
        }
      } else blade(x,250,w,-h,-w*.25,2+4*rng(),gradient);
    }
  }
  function branch(bamboo){
    const wood=bamboo?"#646039":"#55432c";
    const base=bamboo?[117,136,61]:[89,112,51];
    const count=bamboo?13:17;
    for(let i=0;i<count;i++){
      const u=(i+rng())/count*2-1;
      const x=128+u*85;
      const y=37+Math.abs(u)*63+rng()*83;
      const root=128+u*(bamboo?45:29);
      const knee=root+(x-root)*.38+19*(rng()-.5);
      stem(root,251,knee,184,bamboo?2.1:4,wood);
      stem(knee,184,x,y,bamboo?1.6:2.4,wood);
      const light=.67+.49*rng();
      for(let j=0;j<8;j++){
        const t=j/8;
        const a=x*(1-t)+knee*t,b=y*(1-t)+184*t;
        const s=(j%2?1:-1)*(14+16*rng());
        const d=5+rng()*19;
        stem(a,b,a+s,b-d,1.6,wood);
        for(let k=0;k<(bamboo?5:9);k++){
          const angle=Math.sign(s)*(.18+rng()*1.97);
          const length=bamboo?21+24*rng():11+14*rng();
          const f=.22+.78*rng();
          const ink=tint(rng()<.1?[149,147,66]:base,
              (.76+.55*rng())*light*(1.13-.31*t));
          leaf(a+s*f,b-d*f,angle,length,bamboo?5+5*rng():6+8*rng(),ink);
        }
      }
    }
  }
  // Rounded clusters project finer leaves in the existing tree envelopes.
  // A spray with a heavy woody base looked like a hanging pot in the crown.
  function crown(){
    // Sparse upright sprays leave gaps between the limbs in the matched
    // midday study. Keep the original silhouettes for earlier studies.
    for(let i=0;i<(openCrown?35:98);i++){
      const a=rng()*2*Math.PI,r=98*Math.sqrt(rng());
      const x=128+Math.cos(a)*r,y=128+Math.sin(a)*r*.88;
      const s=.69+.47*rng()+.18*(128-y)/128;
      stem(128,openCrown?170:140,x,y,openCrown?1:1.5,tint([64,63,39],s));
      for(let k=0;k<(openCrown?9:19);k++){
        const angle=a+1.57+(rng()-.5)*4;
        leaf(x+24*(rng()-.5),y+24*(rng()-.5),angle,9+14*rng(),(openCrown?4:5)+6*rng(),
          tint(rng()<.15?[125,139,75]:openCrown?[93,121,68]:[94,117,59],s*(.8+.46*rng())));
      }
    }
  }
  for(let i=0;i<8;i++){
    c.save();
    c.translate(i%4*atlasSize,Math.floor(i/4)*atlasSize);
    c.beginPath(); c.rect(6,6,244,244); c.clip();
    if(i<2) tussock(i===0);
    else if(i<6) branch(i<4);
    else crown();
    c.restore();
  }
  return canvas;
}
