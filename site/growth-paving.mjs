// Two local, surveyed plaza masks. One sample covers 10 cm on a side.
// UV filtering, mipmaps and colour mixing across civil limits are disabled.
import {root,packet,check} from "./growth-model.mjs";

export function pavingPlan(doc,meta,limit){
  check(meta.frame===doc.frame&&meta.mesh===doc.mesh&&doc.cell===.1&&doc.areas?.length===2,
    "Rebuild the plaza study for this terrain.");
  const boxes=doc.areas.map(({origin,size,packet})=>{
    check(origin?.length===2&&origin.every(v=>Number.isFinite(v)&&Math.abs(v)<16384)&&
      size?.length===2&&size.every(v=>Number.isInteger(v)&&v>0&&v<=limit)&&
      packet?.size===size[0]*size[1],"Invalid hardstanding grid");
    return [...origin,...size];
  });
  const [a,b]=boxes;
  check([0,1].some(k=>a[k]+a[k+2]*.1<=b[k]||b[k]+b[k+2]*.1<=a[k]),
    "Overlapping station masks");
  return boxes;
}

export function validatePaving(bytes){
  let filled=0,surface=0;
  for(const sample of bytes){
    if(!sample)continue;
    check(sample===128||sample===255,"Unknown paving class");
    if(sample===128)surface++;
    filled++;
  }
  check(surface>0&&filled<bytes.length,"Unbounded plaza study");
}

// The two analytic paint cores must reproduce every white sample at its
// centre. This also rejects an accidentally mirrored or shifted projection.
export function checkLines(doc,bytes){
  if(doc.lines===undefined&&doc.halfWidth===undefined)return null;
  const {lines,halfWidth}=doc;
  check(halfWidth===.065&&lines?.length===2,"Invalid parking paint");
  const [x0,y0,w,h]=[...doc.areas[1].origin,...doc.areas[1].size];
  const white=new Uint8Array(w*h);
  for(const segment of lines){
    check(segment.length===4&&segment.every(Number.isFinite),"Invalid parking line");
    const [a,b,c,d]=segment,length=Math.hypot(c-a,d-b);
    check(length>0&&[a,c].every(x=>x>=x0&&x<x0+.1*w)&&[b,d].every(y=>y>=y0&&y<y0+.1*h),
      "Line outside Minami");
    const ex=(c-a)/length,ey=(d-b)/length;
    let count=0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const dx=x0+.1*(x+.5)-a,dy=y0+.1*(y+.5)-b;
      const t=dx*ex+dy*ey;
      if(t<0||t>length||Math.abs(dy*ex-dx*ey)>halfWidth)continue;
      check(bytes[y*w+x]===255&&!white[y*w+x],"Paint leaves the surveyed core");
      white[y*w+x]=1;count++;
    }
    check(count>0,"Empty parking line");
  }
  check(bytes.every((v,i)=>v!==255||white[i]),"Incomplete parking paint");
  return lines;
}

export function stationsMap(gl,meta,...programs){
  const t=gl.TEXTURE_2D;
  function upload(unit,w,h,bytes){
    gl.activeTexture(gl.TEXTURE0+unit);
    const handle=gl.createTexture();
    gl.bindTexture(t,handle);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
    gl.texImage2D(t,0,gl.R8,w,h,0,gl.RED,gl.UNSIGNED_BYTE,bytes);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT,4);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    return handle;
  }
  const handles=[upload(8,1,1,null),upload(9,1,1,null)];
  let loaded=false;
  async function load(){
    if(loaded)return 0;
    const response=await fetch(root+"hardstanding.json",{cache:"no-store"});
    check(response.ok,"No local plaza study.");
    const doc=await response.json();
    const boxes=pavingPlan(doc,meta,gl.getParameter(gl.MAX_TEXTURE_SIZE));
    const maps=await Promise.all(doc.areas.map(async area=>{
      const data=new Uint8Array(await packet(area.packet));
      validatePaving(data);
      return data;
    }));
    const lines=checkLines(doc,maps[1]);
    for(const program of programs){
      gl.useProgram(program);
      if(lines){
        gl.uniform4fv(gl.getUniformLocation(program,"paint0"),lines[0]);
        gl.uniform4fv(gl.getUniformLocation(program,"paint1"),lines[1]);
        gl.uniform1f(gl.getUniformLocation(program,"paintWidth"),doc.halfWidth);
      }
      for(let i=0;i<2;i++)gl.uniform4fv(gl.getUniformLocation(program,"plazaBox"+i),boxes[i]);
    }
    for(let i=0;i<2;i++){
      gl.deleteTexture(handles[i]);
      handles[i]=upload(8+i,...doc.areas[i].size,maps[i]);
    }
    loaded=true;
    return doc.areas.reduce((a,row)=>a+row.packet.bytes,0);
  }
  // Only the plant pass needs blade colour and normals. Reuse those units
  // while drawing terrain so the whole renderer stays within units 0–15.
  function bind(){
    for(let i=0;i<2;i++){
      gl.activeTexture(gl.TEXTURE0+8+i);
      gl.bindTexture(t,handles[i]);
    }
  }
  return {bind,load};
}

export const plazaShader=`
uniform sampler2D plaza0,plaza1;
uniform vec4 plazaBox0,plazaBox1,paint0,paint1;
uniform float paintWidth;
uniform bool paving;
float roadSample(sampler2D tex,ivec2 cell,ivec2 size){
 if(any(lessThan(cell,ivec2(0)))||any(greaterThanEqual(cell,size)))return 0.;
 return step(.25,texelFetch(tex,cell,0).r);
}
float stripe(vec4 segment,vec2 pos,mat2 pixelStep){
 vec2 axis=segment.zw-segment.xy;
 float len=length(axis);
 axis/=len;
 vec2 p=pos-segment.xy;
 float along=dot(axis,p);
 if(along<0.||along>len)return 0.;
 vec2 normal=vec2(-axis.y,axis.x);
 // fwidth of signed distance, with derivatives taken before the mask branch.
 vec2 slope=abs(normal*pixelStep);
 float aa=max(.0001,slope.x+slope.y);
 float between=clamp((paintWidth-abs(dot(normal,p)))/aa+.5,0.,1.);
 return min(between,2.*paintWidth/aa);
}
vec3 forecourt(sampler2D mask,vec4 box,vec3 base,vec2 pos,bool south,mat2 pixelStep){
 ivec2 cell=ivec2(floor((pos-box.xy)*10.)),size=ivec2(box.zw);
 if(roadSample(mask,cell,size)<.5)return base;
 float ink=south&&paintWidth>0.?max(stripe(paint0,pos,pixelStep),stripe(paint1,pos,pixelStep)):
                                 step(.75,texelFetch(mask,cell,0).r);
 float beyond=roadSample(mask,cell+ivec2(2,0),size)+roadSample(mask,cell-ivec2(2,0),size)+
              roadSample(mask,cell+ivec2(0,2),size)+roadSample(mask,cell-ivec2(0,2),size);
 float wash=.6*noise(pos*1.68)+.4*noise(pos*.45);
 float sand=(1.-beyond*.25)*(.59+.37*wash);
 float grit=.04*(noise(pos*21.)-.5)+.028*(noise(pos*64.)-.5)+.062*(wash-.5);
 return mix(vec3(.341,.343,.337)+grit+vec3(.106,.068,.023)*sand,vec3(.84,.83,.78),ink);
}
`;
