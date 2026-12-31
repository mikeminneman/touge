// Use the original branch locations and both original distant models. Every
// moved point is a convex combination of vertices of its own near spray.
import {crown} from "./growth-crown.mjs";
export {canopyAtlas,canopyFineIndex as canopyTaperIndex} from "./sky-canopy-fine.mjs";

export function canopyTaper(shape){
  if(!Number.isInteger(shape)||shape<17||shape>22)throw RangeError("Natural tree required");
  const width=.27,bend=.50;
  const m=crown(shape,0),v=m.vertices,ids=m.indices;
  const foot=50+6*((shape===19||shape===20)?0:3+(shape-17)%2)+4*(shape>=21?7:9);
  let n=shape*907;
  function noise(){return ((n=Math.imul(n,1664525)+1013904223>>>0)/4294967296);}
  for(let i=0;i<ids.length;){
      const first=ids[i];let last=first;
      do{
          last=Math.max(last,ids[i],ids[i+1],ids[i+2]);
          i+=3;
      }while(i<ids.length&&ids[i]<=last);
      if(first<foot||v[first*6+4]>=.75)continue;
      if(last-first!==5)throw Error("Changed strip");
      const leading=v.slice(first*6,(last+1)*6),swap=noise()>.5;
      const spread=width*(.45+noise()*1.10);
      const curl=bend*(.4+.75*noise());
      const drift=(noise()-.5)*.22;
      for(let col=0;col<=2;col++){
        const t=col===1?curl:spread*(col===0?1+drift:1-drift);
        for(let row=0;row<=1;row++){
            const j=(first+col*2+row)*6;
            for(let k=0;k<=2;k++){
              const goal=col===1?.5*(leading[6*row+k]+leading[24+6*row+k]):leading[12+6*row+k];
              v[j+k]=v[j+k]*(1-t)+goal*t;
            }
            v[j+3]=leading[6*((swap?2-col:col)*2+row)+3];
            v[j+5]*=.97;
        }
      }
  }
  return m;
}
