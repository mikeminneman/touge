// Loopback plant preview. Coordinates are local east, north and up, in metres.
// Repeatable 64 second loop, no simulation history, camera position or texture.
export const windPeriod=64;
const rate=10;
const still=Object.freeze([0,0,.8,.6]);
const locations=new WeakMap();
const clip=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
const tau=2*Math.PI;

export function windFrame(seconds=0,strength=1){
  if(!Number.isFinite(seconds)||!Number.isFinite(strength))throw new RangeError("Invalid wind input");
  if(strength<=0)return still;
  const t=seconds%windPeriod;
  return [t<0?t+windPeriod:t||0,clip(strength),.8,.6];
}
function tick(frame){
  return Math.round(frame[0]*rate)%(rate*windPeriod);
}
export function windKey(frame){
  return frame&&frame[1]>0?[tick(frame),...frame.slice(1)].join("/"):"still";
}
export function bindWind(gl,program,frame,cast=false){
  if(!locations.has(program))locations.set(program,gl.getUniformLocation(program,"skyWindClock"));
  const loc=locations.get(program);
  if(loc==null)return;
  const f=frame||still;
  gl.uniform4f(loc,cast?tick(f)/rate:f[0],f[1],f[2],f[3]);
}

// A conservative interior of the measured radius for each V7/V9 plant family.
// A card corner already outside this interior may turn but cannot move outward.
export function windRadius(model,sz){
  const r=sz[3];
  let result;
  if(model<8)result=Math.max(.67*r,(model===0?1.18:1.29)*Math.min(sz[0],sz[1]));
  else if(model<11)result=.85*r;
  else if(model<26)result=.95*r;
  else result=.82*r;
  return Math.max(0,Math.min(r,result)-.003);
}

// The fractional phase is spatially continuous at its wrap after the sine.
// The first three modes are a shared gust travelling at 3 m/s. The final
// ripple also depends on the plant seed and the local offset from its pivot.
export function windModes(frame,root,dx=0,dy=0,lag=0){
  const [, ,ex,ey]=frame;
  const drift=(root[0]*ex+root[1]*ey)/192-(frame[0]-lag)/windPeriod;
  const lateral=root[1]*ex-root[0]*ey;
  const ripple=root[3]+.17*dx-.23*dy;
  return [8*drift+.006*lateral,17*drift-.024*lateral+.19,
    41*drift+.071*lateral+.36,77*drift-.12*lateral+ripple].map(x=>Math.sin(tau*(x-Math.floor(x))));
}

// CPU reference for the exact same branch and envelope tests in the shader.
// Pass xyz after transforming the original vertex. Point is the local mesh
// coordinate (normalised for the fallback volumes), tile is the original UV.
export function windAt(xyz,root,point,tile,sz,type,frame){
  if(!frame||frame[1]<=0)return xyz;
  const id=Math.round(type[1]),h=type[0],r=sz[3];
  const tree=type[2]>1.5,hedge=!tree&&(type[2]>.5||id===24||id===25);
  const authored=id<8||id>=24,mat=id>=26;
  const dx=xyz[0]-root[0],dy=xyz[1]-root[1],dz=xyz[2]-root[2];
  const radius=Math.hypot(dx,dy);
  const local=point[2]*(authored?sz[2]:h);
  const free=Math.min(local,dz)-.035;
  if(free<=0||radius>r||dz>h)return xyz;
  // Existing stock proxies can extend beyond measured native model bounds.
  // Keep those vertices fixed. The taper avoids a hard hinge at the margin.
  const interior=windRadius(id,sz);
  const guard=authored?1:clip(Math.min(interior-radius,(tree?.97:.84)*h-dz)/(.06*r));
  // Tufts and litter follow a tilted root plane. Broad proxies and hedge
  // cards need a conservative upslope clearance as they fan out sideways.
  const clearance=id<8||mat?local-.105:dz-.035-radius*(id<11?.80:1.36);
  if(!guard||clearance<=0)return xyz;
  const head=id<8&&tile[0]<.5&&tile[1]>.5;
  const t=clip(local/h);
  const rise=1-(2*tile[1]-Math.floor(2*tile[1]));
  const u=authored?clip(.56*t+.44*rise):t;
  const bend=.5*u*u*(3-u);
  const twig=tree?clip((radius/r-.16)*2):1;
  const leaf=(head?.11:tree?.62:hedge?.57:1)*twig*u;
  const lag=(tree?.55:hedge?.26:head?.20:.05)+.10*u;
  const [a,b,c,d]=windModes(frame,root,dx,dy,lag);
  const gust=.5+.34*a+.16*b;
  const load=bend*(.16+.84*gust*gust);
  const along=load+leaf*(.16*c+.10*d);
  const across=load*(.18*b+.06*c)+leaf*.12*d;
  const yieldRate=tree?.010:hedge?.056:head?.045:mat?.128:.112;
  const scale=guard*frame[1]*Math.min(h*yieldRate,tree?.13:hedge?.092:mat?.038:.12);
  let sx=scale*(along*frame[2]-across*frame[3]);
  let sy=scale*(along*frame[3]+across*frame[2]);
  const limiter=Math.min(1,Math.min(.16*free,.19*r,.35*clearance)/Math.max(1e-7,Math.hypot(sx,sy)));
  sx*=limiter;sy*=limiter;
  const cap=Math.max(radius,interior);
  const end=Math.hypot(dx+sx,dy+sy);
  if(end>cap){
    sx=(dx+sx)*(cap/end)-dx;
    sy=(dy+sy)*(cap/end)-dy;
  }
  const drop=.6*(sx*sx+sy*sy)/Math.min(local,dz);
  return [xyz[0]+sx,xyz[1]+sy,xyz[2]-drop];
}

export const windGLSL=`
uniform vec4 skyWindClock;
float skyWindRadius(int id,vec4 size){
 float r=size.w,limit;
 if(id<8)limit=max(.67*r,(id==0?1.18:1.29)*min(size.x,size.y));
 else limit=(id<11?.85:id<26?.95:.82)*r;
 return max(0.,min(r,limit)-.003);
}
vec3 skyWind(vec3 world,vec4 pivot,vec3 rest,vec2 st,vec4 size,vec4 info){
 if(skyWindClock.y<=0.)return world;
 int id=int(info.y+.5);
 float h=info.x,r=size.w;
 bool tree=info.z>1.5,hedge=!tree&&(info.z>.5||id==24||id==25);
 bool authored=id<8||id>=24,mat=id>=26;
 vec3 p=world-pivot.xyz;
 float local=rest.z*(authored?size.z:h);
 float space=min(local,p.z)-.035;
 if(r<=0.||space<=0.||dot(p.xy,p.xy)>r*r||p.z>h)return world;
 float radius=length(p.xy),interior=skyWindRadius(id,size);
 float guard=authored?1.:clamp(min(interior-radius,(tree?.97:.84)*h-p.z)/(.06*r),0.,1.);
 float clearance=id<8||mat?local-.105:p.z-.035-radius*(id<11?.80:1.36);
 if(guard<=0.||clearance<=0.)return world;
 bool head=id<8&&st.x<.5&&st.y>.5;
 float t=clamp(local/h,0.,1.);
 float u=authored?clamp(.56*t+.44*(1.-fract(2.*st.y)),0.,1.):t;
 float bend=.5*u*u*(3.-u);
 float twig=tree?clamp((radius/r-.16)*2.,0.,1.):1.;
 float leaf=(head?.11:tree?.62:hedge?.57:1.)*twig*u;
 float lag=(tree?.55:hedge?.26:head?.20:.05)+.10*u;
 vec2 dir=skyWindClock.zw,crosswind=vec2(-dir.y,dir.x);
 float drift=dot(pivot.xy,dir)/192.-(skyWindClock.x-lag)/64.;
 float lateral=dot(pivot.xy,crosswind);
 float ripple=pivot.w+dot(p.xy,vec2(.17,-.23));
 vec4 wave=sin(6.28318530718*fract(
   vec4(8.,17.,41.,77.)*drift+vec4(.006,-.024,.071,-.12)*lateral+
   vec4(0.,.19,.36,ripple)));
 float gust=.5+dot(wave.xy,vec2(.34,.16));
 float load=bend*(.16+.84*gust*gust);
 float along=load+leaf*dot(wave.zw,vec2(.16,.10));
 float across=load*dot(wave.yz,vec2(.18,.06))+leaf*.12*wave.w;
 float yieldRate=tree?.010:hedge?.056:head?.045:mat?.128:.112;
 float power=guard*skyWindClock.y*min(h*yieldRate,tree?.13:hedge?.092:mat?.038:.12);
 vec2 shift=power*(dir*along+crosswind*across);
 shift*=min(1.,min(min(.16*space,.19*r),.35*clearance)/max(1e-7,length(shift)));
 float cap=max(radius,interior);
 vec2 tip=p.xy+shift;
 if(dot(tip,tip)>cap*cap)shift=tip*(cap/length(tip))-p.xy;
 float drop=.6*dot(shift,shift)/min(local,p.z);
 return world+vec3(shift,-drop);
}
`;
