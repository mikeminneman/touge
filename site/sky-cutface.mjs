// Original pressed grasses and lance leaves for supported slope surfaces.
// A single periodic relief tile, independent of exposure, cameras and route.
// The caller owns unit 10 and binds its existing foliage specular map again
// before drawing plants. This module never touches a canvas or starts a draw.
const size=512, mask=size-1, tau=2*Math.PI;
const sat=x=>Math.max(0,Math.min(1,x));
const at=(x,y)=>((y&mask)*size+(x&mask));
const byte=x=>Math.round(255*sat(x));

function blur(src,tmp,out,r){
  const n=2*r+1;
  for(let j=0;j<size;j++){
    let row=0;
    for(let k=-r;k<=r;k++)row+=src[at(k,j)];
    for(let i=0;i<size;i++){
      tmp[at(i,j)]=row/n;
      row+=src[at(i+r+1,j)]-src[at(i-r,j)];
    }
  }
  for(let i=0;i<size;i++){
    let col=0;
    for(let k=-r;k<=r;k++)col+=tmp[at(i,k)];
    for(let j=0;j<size;j++){
      out[at(i,j)]=col/n;
      col+=tmp[at(i,j+r+1)]-tmp[at(i,j-r)];
    }
  }
}

export function buildCutfaceTile(){
  // Compute once at lab startup. The full mip chain is 1.33 MiB in RGBA8.
  let seed=0x52ab1e;
  const rand=()=>{
    seed=(Math.imul(1664525,seed)+1013904223)>>>0;
    return seed/4294967296;
  };
  const n=size*size;
  const lift=new Float32Array(n), leaf=new Float32Array(n), bed=new Float32Array(n);
  const tmp=new Float32Array(n), soft=new Float32Array(n), scatter=new Float32Array(n);

  // Sample an arch along its centreline. A rolled edge, asymmetric bend,
  // tapered tip and raised midrib create gradients that survive mipmapping.
  function bow(x,y,angle,length,radius,bend,high,tone,arc){
    const dx=Math.sin(angle)*length,dy=Math.cos(angle)*length;
    const curl=length*(arc ?? (.10+rand()*.29));
    const tilt=(rand()-.5)*.54;
    const count=Math.ceil(length*1.63);
    for(let k=0;k<=count;k++){
      const t=k/count, arch=4*t*(1-t);
      const a=x+t*dx+bend*dy*arch,b=y+t*dy-bend*dx*arch+curl*arch;
      const w=radius*(.18*(1-t)+arch*(.61+.33*t))+.24;
      const h=high*(.17+.83*Math.sqrt(arch)+.20*t);
      const reach=w+.48;
      for(let v=Math.ceil(b-reach);v<=b+reach;v++)for(let u=Math.ceil(a-reach);u<=a+reach;u++){
        const ex=u-a,ey=v-b;
        const dist=Math.sqrt(ex*ex+ey*ey);
        if(dist>=reach)continue;
        const f=sat(reach-dist);
        const fold=1.-.39*dist/reach+tilt*(ey*dx-ex*dy)/(length*reach);
        const index=at(u,v);
        const z=h*f*fold;
        if(z<=lift[index])continue;
        lift[index]=z;
        leaf[index]=f*tone*(.59+.31*t+.10*fold);
      }
    }
  }

  // Groups walk away from a common rhizome. Loose bent thatch between
  // them prevents a chain of identical upright fans at the bottom of a cut.
  for(let group=0;group<136;group++){
    const px=size*rand(),py=size*rand(),lean=(rand()-.5)*1.25;
    const spread=8+rand()*27, amount=2+Math.floor(rand()*6);
    const fine=rand()<.48, scale=.56+.68*rand();
    for(let j=0;j<amount;j++){
      const angle=tau*rand(),reach=rand()*spread;
      const x=px+Math.cos(angle)*reach,y=py+Math.sin(angle)*reach*.66;
      const roll=lean+(rand()-.5)*.86;
      const length=(9+16*rand())*scale;
      const leaves=4+Math.floor(rand()*7);
      for(let k=0;k<leaves;k++){
        const fan=2*(k+rand())/leaves-1;
        const phase=roll+fan*(fine?1.08:1.71);
        const wide=(fine ? .48 : 1.04)+rand()*(fine ? .73 : 1.96);
        bow(x,y,phase,length*(1.19-.42*Math.abs(fan)+.44*rand()),
            wide*scale,(rand()-.5)*.28,.38+rand()*.56,.59+.41*rand());
      }
    }
  }
  for(let j=0;j<1120;j++){
    bow(rand()*size,rand()*size,tau*rand(),4+rand()*13,.48+rand()*.69,
        (rand()-.5)*.47,.17+.26*rand(),.36+rand()*.44);
  }
  // A few articulated shoots and narrow runners hang across the incline.
  // Vary the node spacing and alternate the leaves along one curved axis.
  for(let j=0;j<232;j++){
    const x=rand()*size,y=rand()*size;
    const dir=tau*rand(),s=Math.sin(dir),c=Math.cos(dir);
    const length=12+rand()*24,bend=(rand()-.5)*.23;
    const count=4+Math.floor(rand()*5);
    bow(x,y,dir,length,.48,bend,.24,.57,.1425);
    for(let k=0;k<count;k++){
      const t=(.55+k+.4*rand())/(count+.48);
      const a=x+length*(s*t+c*bend*4*t*(1-t));
      const b=y+length*(c*t-s*bend*4*t*(1-t)+.57*t*(1-t));
      bow(a,b,dir+(k%2 ? 1 : -1)*(.52+rand()*.74),(.49-.24*t)*length,
          .62+rand()*.84,.15*rand()-.075,.33+.26*rand(),.67+.31*rand());
    }
  }
  // Repeat at every stage, including the shadow kernels. Never clamp a seam.
  blur(lift,tmp,soft,2);
  blur(leaf,tmp,scatter,9);
  for(let i=0;i<n;i++)bed[i]=lift[i]+soft[i]*.72+scatter[i]*.56;
  const data=new Uint8Array(n*4);
  for(let y=0;y<size;y++)for(let x=0;x<size;x++){
    const i=at(x,y);
    const dx=bed[at(x+1,y)]-bed[at(x-1,y)];
    const dy=bed[at(x,y+1)]-bed[at(x,y-1)];
    // RG tangent perturbation. B raised tissue. A local contact shadow.
    data[4*i]=byte(.5-.55*dx);
    data[4*i+1]=byte(.5-.55*dy);
    data[4*i+2]=byte(leaf[i]*.78+lift[i]*.28);
    data[4*i+3]=byte(.89*scatter[i]+1.14*soft[i]-.68*lift[i]);
  }
  return {width:size,height:size,data};
}

export function createCutfaceTexture(gl,unit=10,fine=false){
  const tex=gl.createTexture();
  if(!tex)throw new Error("Unable to allocate cut face relief");
  const {width,height,data}=buildCutfaceTile();
  const t=gl.TEXTURE_2D;
  const last=gl.getParameter(gl.ACTIVE_TEXTURE);
  gl.activeTexture(gl.TEXTURE0+unit);
  const bound=gl.getParameter(gl.TEXTURE_BINDING_2D);
  try{
    gl.bindTexture(t,tex);
    gl.texStorage2D(t,10,gl.RGBA8,width,height);
    gl.texSubImage2D(t,0,0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,data);
    gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.REPEAT);
    gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.REPEAT);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    if(fine){
      const ext=gl.getExtension("EXT_texture_filter_anisotropic");
      if(ext){
        const maximum=gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
        if(maximum>1)gl.texParameterf(t,ext.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(4,maximum));
      }
    }
    gl.generateMipmap(t);
  }catch(error){
    gl.deleteTexture(tex);
    throw error;
  }finally{
    gl.bindTexture(t,bound);
    gl.activeTexture(last);
  }
  return tex;
}

// Called inside the existing field branch after floorTint and bankTint.
// shares.a is the existing interpolated rock weight. Mixed soil can have
// low cover despite very dense observed vegetation and little exposed rock.
// Derivatives arrive from outside all divergent terrain branches. Project
// onto two fixed vertical planes. Rotating UVs with the triangle normal
// would cause islands at face boundaries. All distances are local metres.
const faceMask=name=>`vec3 ${name}(vec3 rgb,vec3 pos,vec3 norm,vec3 sun,vec3 ray,float reach,float cover,mat2 pixelStep){
  if(reach>=82.||abs(norm.z)>=.945||shares.a>=.60)return rgb;
  vec3 face=norm.z<0.?-norm:norm;
  float incline=1.-smoothstep(.76,.945,face.z);
  float free=bankClear(pos.xy);
  if(free<=.001)return rgb;
  vec3 field=readField(pos.xy);
  float live=smoothstep(.035,.46,field.r);
  float fade=1.-smoothstep(30.,82.,reach);
  float soil=(1.-smoothstep(.24,.60,shares.a))*(.84+.16*cover);
  float power=free*live*incline*fade*soil;
  if(power<.002)return rgb;

  vec2 dz=-vec2(dot(face.xy,pixelStep[0]),dot(face.xy,pixelStep[1]))/max(.33,face.z);
  float grain=max(length(vec3(pixelStep[0],dz.x)),length(vec3(pixelStep[1],dz.y)));
  power*=1.-smoothstep(.063,.26,grain);
  if(power<.002)return rgb;
  const vec2 ax=vec2(.8,.6),ay=vec2(-.6,.8);
  vec2 q=vec2(dot(pos.xy,ax),dot(pos.xy,ay));
  vec2 da=ax*pixelStep, db=ay*pixelStep;
  vec2 drift=vec2(noise(q*.63),noise(q*.39+vec2(4.73,7.91)))-.5;
  float h=pos.z*1.24;
`;

const projectFace=name=>`${faceMask(name)}  vec2 a=(vec2(q.x,h+.19*q.x)+drift*.25)*.274;
  vec2 b=(vec2(q.y,h-.16*q.y)+drift.yx*.32)*.217;
  vec4 m=textureGrad(cutfaceTex,a,vec2(da.x,1.24*dz.x+.19*da.x)*.274,
                   vec2(da.y,1.24*dz.y+.19*da.y)*.274);
  vec4 n=textureGrad(cutfaceTex,b,vec2(db.x,1.24*dz.x-.16*db.x)*.217,
                   vec2(db.y,1.24*dz.y-.16*db.y)*.217);
${mixPlanes}`;

const mixPlanes=`  vec2 f=vec2(dot(face.xy,ax),dot(face.xy,ay));
  float weight=smoothstep(.14,.86,f.x*f.x/max(.001,dot(f,f)));
  vec4 leaf=mix(m,n,weight);
  vec3 ridge=mix(vec3(ax*(m.r*2.-1.),m.g*2.-1.),vec3(ay*(n.r*2.-1.),n.g*2.-1.),weight);
`;

export const cutfaceShader=`
uniform highp sampler2D cutfaceTex;
${projectFace("cutFace")}  vec3 lifted=normalize(face+1.23*(ridge-face*dot(face,ridge)));
  vec3 view=-ray/max(.001,length(ray));
  float light=.59*dot(sun,lifted-face)+.18*dot(view,lifted-face);
  float wetShade=smoothstep(.18,.73,field.b);
  float straw=smoothstep(.25,.78,field.g+.22*drift.x-.08*wetShade);
  float tuft=smoothstep(.07,.75,leaf.b);
  float tuftGain=clamp(.83+.65*drift.y+.25*drift.x,.34,1.);
  float shadow=leaf.a*(.39-.19*tuft);
  vec3 tissue=mix(vec3(.276,.361,.144),vec3(.48,.416,.229),straw);
  tissue*=.72+.80*dot(rgb,vec3(.21,.72,.07))-.17*wetShade+.21*leaf.b;
  vec3 mat=mix(rgb,tissue,.82*tuft);
  mat*=1.-shadow+light*(.66+.34*tuft);
  return mix(rgb,max(mat,vec3(0.)),power*tuftGain);
}
`;

// Append to the first fragment. Both variants share cutfaceTex, the scene
// mask and the same projected leaf pattern. Bind one texture per draw.
const fineLight=`  vec3 lifted=normalize(face+1.36*(ridge-face*dot(face,ridge)));
  vec3 view=-ray/max(.001,length(ray));
  // Only the tangent component casts opposing highlights and shade.
  // Normalization alone would darken both edges of a fine blade.
  vec3 tilt=lifted-face*dot(face,lifted);
  float light=clamp(dot(.68*sun+.13*view,tilt),-.32,.38);
  float wetShade=smoothstep(.18,.73,field.b);
  float straw=smoothstep(.25,.78,field.g+.22*drift.x-.08*wetShade);
  float tuft=smoothstep(.10,.76,leaf.b);
  float tuftGain=clamp(.83+.65*drift.y+.25*drift.x,.34,1.);
  // Keep dark contacts under the leaves. A coarse mip averages contacts
  // into one band, so taper only that shadow with the projected footprint.
  float coarse=smoothstep(.013,.071,grain);
  float shadow=max(0.,leaf.a-.12*coarse)*mix(.35,.23,coarse)*(1.-.53*tuft);
  vec3 tissue=mix(vec3(.276,.361,.144),vec3(.48,.416,.229),straw);
  tissue*=.72+.80*dot(rgb,vec3(.21,.72,.07))-.17*wetShade+.21*leaf.b;
  vec3 mat=mix(rgb,tissue,.77*tuft);
  mat*=1.-shadow+light*(.66+.34*tuft)+.045*tuft;
  return mix(rgb,max(mat,vec3(0.)),power*tuftGain);
}
`;

export const cutfaceShaderFine=`
${projectFace("cutFaceFine")}${fineLight}`;

// Small reuses the Fine handle. The original controls stay selectable.
export const cutfaceShaderSmall=`
${faceMask("cutFaceSmall")}  // Two independent warps per plane in local metres. No floor, random
  // switching or derivative at a tile boundary. Cross a new phase at each
  // repeat. The same Jacobians steer mip filtering and the relief lighting.
  vec4 phase=vec4(.71,.63,-.79,.94)*q.xyxy+vec4(.89,-.81,.61,.59)*h;
  vec4 amp=vec4(.24,.21,.20,.18);
  vec4 wave=amp*sin(phase), rate=amp*cos(phase);
  vec2 u=q+wave.xy;
  vec2 v=h+vec2(.17,-.14)*q+wave.zw;
  vec2 ux=1.+rate.xy*vec2(.71,.63);
  vec2 uh=rate.xy*vec2(.89,-.81);
  vec2 vx=vec2(.17,-.14)+rate.zw*vec2(-.79,.94);
  vec2 vh=1.+rate.zw*vec2(.61,.59);
  mat2 ja=mat2(ux.x,vx.x,uh.x,vh.x);
  mat2 jb=mat2(ux.y,vx.y,uh.y,vh.y);
  vec2 dh=1.24*dz;
  vec4 m=textureGrad(cutfaceTex,vec2(u.x,v.x)*.364,
      ja*vec2(da.x,dh.x)*.364,ja*vec2(da.y,dh.y)*.364);
  vec4 n=textureGrad(cutfaceTex,vec2(u.y,v.y)*.297,
      jb*vec2(db.x,dh.x)*.297,jb*vec2(db.y,dh.y)*.297);
  m.rg=.5+(m.rg-.5)*ja;
  n.rg=.5+(n.rg-.5)*jb;
${mixPlanes}${fineLight}`;
