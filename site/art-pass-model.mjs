import {camera,clamp} from "./stage-model.mjs";

export const axes=["right","left"];

export const hillsId="7237e176e634e104";
export function verifyHills(d,index){
  if(d?.id!==hillsId||d.frame!==index.frame||d.release!==index.release||
    d.parent!=="8207ff1651890735b4a098195f175b9df887105ca64ddce01b1d86fa798ebff8"||
    d.texture!=="7237e176e634e104760029d7a358ef63537492536a5fc91cd864bafd86e3a326"||
    d.display!=="b902d90a345657dfe9e5f1cad6fc5595c1189e7396a66deaae6e3a04826f7420"||
    d.mesh!=="dde4c33730d04ae4fa275372564fa1e2e080f9cb75aa0b2b786bdb97bf2488e3"||
    d.bytes_added!==0||d.size!==2796344)
    throw Error("The regional texture does not match this study");
  return d;
}
export function bc1levels(buffer,expected=2048){
  const header=new DataView(buffer);
  const get=i=>header.getUint32(i,true);
  if(buffer.byteLength<128||get(0)!==0x20534444||get(84)!==0x31545844||
    get(12)!==expected||get(16)!==expected||get(28)!==1+Math.log2(expected))
    throw Error("Wrong BC1 atlas or incomplete mip chain");
  let start=128;
  const levels=[];
  for(let n=expected;n>=1;n>>=1){
    const size=8*Math.max(1,n>>2)**2;
    if(start+size>buffer.byteLength)throw Error("Truncated BC1 block");
    levels.push({n,bytes:new Uint8Array(buffer,start,size)});
    start+=size;
  }
  if(start!==buffer.byteLength)throw Error("Unexpected trailing texture data");
  return levels;
}
export const defaultView={guide:0,yaw:0,pitch:-5,split:50,mode:"detail",plants:true,fov:81,pace:60};
export const modes=["lean","detail","rim","forest","mat","weights","hills","ground","upland","compact","nearLean","transition","bamboo","air","verge","roadside","balanced","toe","toeLight","toeTint","route"];

export function validateIndex(d){
  if(d?.version!==1||d.project!=="skyline"||d.release!=="4.196"||
    d.frame!=="a4d5ebe7fbf8424ccc68"||!/^[a-f0-9]{16}$/.test(d.id)||
    d.registration!=="461bc7a0866b921010fe23a4e088e31b407975083d35134f9d19cd7ad485d75b"||
    d.summary?.seam?.same_direction!==0||d.summary?.protected?.events!==31||
    d.summary?.protected?.contacts!==27||d.sward?.count!==21782||
    !Array.isArray(d.views)||!d.views.length||!Array.isArray(d.windows)||!d.windows.length)
    throw Error("The review registration changed. Rebuild the offline comparison.");
  let end=0;
  for(const row of d.windows){
    if(row.from!==end||!Number.isFinite(row.to)||row.to<=row.from||
      axes.some(k=>!(row[k]?.samples>0&&row[k].unknown>=0&&row[k].unknown<=row[k].samples)))
      throw Error("Missing or overlapping guide interval");
    end=row.to;
  }
  if(d.windows.length!==141||Math.abs(end-14006.401)>.001||
    d.views.some(v=>![v.guide,v.yaw,v.pitch].every(Number.isFinite)||v.guide<0||v.guide>end))
    throw Error("Wrong review extent");
  return d;
}

export function driveRows(buffer,model){
  const data=new Float64Array(buffer);
  if(data.length!==model.drive.count*6||data.length<12) throw Error("Invalid camera path");
  const path=[];
  for(let i=0;i<data.length;i+=6){
    const row=Array.from(data.subarray(i,i+6));
    if(!row.every(Number.isFinite)||i>0&&[0,4,5].some(k=>row[k]<=data[i-6+k]))
      throw Error("Camera stations are incomplete or out of order");
    path.push(row);
  }
  if(path[0][0]!==0||Math.abs(path.at(-1)[0]-model.windows.at(-1).to)>.001)
    throw Error("Route extent mismatch");
  return path;
}
export function conversion(path,x,from=0,to=4){
  let lo=0,hi=path.length-1;
  while(hi-lo>1){
    const mid=(hi+lo)>>1;
    if(path[mid][from]<=x)lo=mid;else hi=mid;
  }
  const a=path[lo],b=path[hi];
  const alpha=clamp((x-a[from])/(b[from]-a[from]),0,1);
  return a[to]+alpha*(b[to]-a[to]);
}

export function poseAt(path,state){
  return camera(path,state.guide,{height:1.4,lateral:-1.45,yaw:state.yaw,pitch:state.pitch});
}
export function advance(path,state,seconds){
  const d=conversion(path,state.guide,0,5)+state.pace*seconds/3.6;
  return conversion(path,d,5,0);
}
export function sectionIndex(windows,s){
  const i=windows.findIndex(w=>s<w.to);
  return i<0?windows.length-1:i;
}

export function restore(query,model){
  const params=new URLSearchParams(query);
  const key=params.get("view")||"0";
  const preset=model.views[Number(key)]||model.views[0];
  const state={...defaultView,guide:preset.guide,pitch:preset.pitch,yaw:preset.yaw};
  const bounds={guide:[0,model.windows.at(-1).to],pitch:[-48,38],yaw:[-180,180],
    split:[0,100],fov:[32,90],pace:[10,120]};
  for(const [k,range] of Object.entries(bounds)){
    const raw=params.get(k==="guide"?"m":k);
    if(raw?.trim()&&Number.isFinite(Number(raw))) state[k]=clamp(Number(raw),...range);
  }
  if(![30,60,90].includes(state.pace))state.pace=defaultView.pace;
  if(modes.includes(params.get("mode"))) state.mode=params.get("mode");
  state.transport=params.get("transport")==="deflate"?"deflate":"raw";
  state.layout=params.get("layout")==="fixed"?"fixed":"balanced";
  state.plants=params.get("plants")!=="0";
  return state;
}

export function link(state){
  const p=new URLSearchParams({m:state.guide.toFixed(3),yaw:state.yaw.toFixed(1),
    pitch:state.pitch.toFixed(1),split:String(state.split),mode:state.mode,
    fov:String(state.fov),pace:String(state.pace)});
  if(state.transport==="deflate") p.set("transport","deflate");
  if(state.layout==="fixed") p.set("layout","fixed");
  if(!state.plants) p.set("plants","0");
  return "?"+p.toString();
}

export function terrainData(buffer,spec){
  const {vertices,faces,chunks}=spec;
  if(!Number.isInteger(vertices)||!Number.isInteger(faces)||vertices<=0||faces<=0||
     20*vertices+12*faces!==buffer.byteLength) throw Error("Invalid appearance mesh");
  const indices=new Uint32Array(buffer,20*vertices);
  for(const id of indices) if(id>=vertices) throw Error("Broken appearance mesh index");
  let end=0;
  for(const a of chunks){
    if(a.length!==8||!a.every(Number.isFinite)||a[0]!==end||!Number.isInteger(a[1])||
       a[1]<=0||a[1]%3||[2,3,4].some(k=>a[k]>a[k+3])) throw Error("Invalid culling bounds");
    end+=a[1];
  }
  if(end!==indices.length) throw Error("Incomplete culling ranges");
  return {points:new Uint8Array(buffer,0,20*vertices),indices};
}

export function planes({eye,forward,right,up},tanX,tanY){
  const p=[forward];
  for(const [v,t] of [[right,tanX],[up,tanY]]){
    for(const sign of [-1,1])p.push(v.map((a,i)=>a*sign+forward[i]*t));
  }
  return p.map(n=>[...n,-n.reduce((a,x,i)=>a+x*eye[i],0),n[0]<0?2:5,n[1]<0?3:6,n[2]<0?4:7]);
}
export function visible(box,p){
  for(const [a,b,c,d,i,j,k] of p)
    if(a*box[i]+b*box[j]+c*box[k]+d<-.05)return false;
  return true;
}

// Validate the packed preview against the untouched positions of every face.
// Original UVs come along for the control, leaving only the local lookup free.
export function partition(buffer,spec,source){
  const {vertices:n,triangles:k}=spec;
  const {points,faces}=source;
  if(!Number.isSafeInteger(n)||n<=0||!Number.isSafeInteger(k)||k<=0||
    buffer.byteLength!==16*k+40*n||k*3>=faces.length||faces.length%3)
    throw Error("Invalid hillside partition");
  const ids=new Uint32Array(buffer,0,k);
  const packed=new Float32Array(buffer,4*k,n*10);
  const indices=new Uint32Array(buffer,4*k+n*40);
  const used=new Uint8Array(faces.length/3);
  for(let i=0;i<ids.length;i++){
    const id=ids[i];
    if(id>=used.length||used[id])throw Error("Duplicate or missing terrain face");
    used[id]=1;
    for(let j=0;j<3;j++){
      const prev=faces[id*3+j]*8,next=indices[i*3+j]*10;
      if(next>=packed.length||prev>=points.length)throw Error("Unregistered vertex");
      for(let c=0;c<8;c++){
        if(points[prev+c]!==packed[next+(c<6?c:c+2)])throw Error("Moved terrain or flipped corner");
      }
      for(const z of [6,7]){
        if(!(packed[next+z]>0&&packed[next+z]<1))throw Error("Atlas address outside bounds");
      }
    }
  }
  const rest=new Uint32Array(faces.length-3*k);
  let offset=0;
  for(let i=0;i<used.length;i++){
    if(used[i])continue;
    for(let j=0;j<3;j++)rest[offset++]=faces[3*i+j];
  }
  if(offset!==rest.length)throw Error("Incomplete landscape");
  return {rest,packed,indices};
}

export function budget(state,model,chart,bank){
  const enabled=state.split<100;
  const lite=["compact","lean","nearLean","balanced"].includes(state.mode);
  const floor=enabled&&!["toe","toeLight","toeTint","hills","upland","compact","transition","bamboo","air","verge"].includes(state.mode);
  const patches=enabled&&chart&&["lean","compact","detail","upland","balanced"].includes(state.mode);
  const tiles=floor?(state.mode==="weights"?0:lite?model.tiles.soil.bc1+(state.mode==="balanced"?model.tiles.straw.bc1:0):
    model.tiles.forest.bc1+(["rim","forest"].includes(state.mode)?0:model.tiles.straw.bc1)):0;
  const near=floor?model.summary.mixed.bytes+model.summary.rock.bytes:0;
  const crowns=patches?chart.textures[lite?"512":"1024"].bytes:0;
  const extra=bank&&enabled&&["transition","bamboo","lean","detail","verge","roadside","balanced","route"].includes(state.mode)?bank.bytes:0;
  const leaves=extra&&["bamboo","lean","detail"].includes(state.mode)?bank.leaf.bytes:0;
  const toe=enabled&&(state.mode.startsWith("toe")||state.mode==="route")?10072:0;
  return {tiles,near,crowns,extra:extra+toe,leaves,total:tiles+near+crowns+extra+leaves+toe,materials:patches?1:0};
}

// Keep original index order and opaque draws. Missing multi-draw uses the same
// visible runs, contiguous ranges are merged again for each camera.
export function bounds(points,faces,stride=8,group=128){
  if(!Number.isInteger(group)||group<1||faces.length%3||stride<3||points.length%stride)
    throw Error("Invalid context chunk size");
  const out=[];
  for(let i=0;i<faces.length;i+=group*3){
    let x=Infinity,y=Infinity,z=Infinity,X=-Infinity,Y=-Infinity,Z=-Infinity;
    const stop=Math.min(i+group*3,faces.length);
    for(let j=i;j<stop;j++){
      const k=faces[j]*stride;
      x=Math.min(x,points[k]);X=Math.max(X,points[k]);
      y=Math.min(y,points[k+1]);Y=Math.max(Y,points[k+1]);
      z=Math.min(z,points[k+2]);Z=Math.max(Z,points[k+2]);
    }
    if(!Number.isFinite(x+y+z+X+Y+Z))throw Error("Invalid context bounds");
    out.push([i,stop-i,x,y,z,X,Y,Z]);
  }
  return out;
}

export function readTags(payload,register){
  if(payload.byteLength!==register.counts*4||register.slots.length!==2||
     register.slots.some(n=>n<=0||!Number.isInteger(n)))throw Error("Invalid bank register");
  const [mixed,rock]=register.slots;
  const data=new Uint8Array(mixed+rock);
  let last=-1;
  for(const word of new Uint32Array(payload)){
    const id=word>>>8,tag=word&255;
    if(id<=last||id>=data.length||!tag||tag===128)throw Error("Duplicate or misplaced material tag");
    data[id]=tag;last=id;
  }
  return {mixed:data.subarray(0,mixed),rock:data.subarray(mixed)};
}

export function attachTags(points,tags){
  if(points.byteLength!==tags.byteLength*20)throw Error("Different ground version");
  for(let i=0;i<tags.length;i++){
    if(points[i*20+15])throw Error("Terrain padding is in use");
  }
  for(let i=0;i<tags.length;i++)points[i*20+15]=tags[i];
}

export function toeData(bytes,manifest,index){
  const expected=["mixed","grass"].map(k=>index.terrain.find(q=>q.key===k)?.vertices);
  if(manifest.version!==1||manifest.ground!==index.id||manifest.frame!==index.frame||
     manifest.slots.length!==2||expected.some((v,i)=>v!==manifest.slots[i]||!Number.isInteger(v))||
     bytes.byteLength!==manifest.entries*8||manifest.entries!==1259||
     manifest.proof?.min_setback<.05||manifest.proof?.nonzero!==735)
    throw Error("Changed bank light registration");
  const ids=new Uint32Array(bytes),data=new Int8Array(bytes);
  const [a,b]=expected;
  const values=new Int8Array((a+b)*4);
  let last=-1;
  for(let i=0;i<ids.length;i+=2){
    const j=ids[i],k=i*4+4;
    const length=Math.hypot(data[k],data[k+1],data[k+2]);
    if(j<=last||j>=a+b||data[k+2]<=0||data[k+3]<=0||Math.abs(length-127)>1)
      throw Error("Incorrect bank light corner");
    values.set(data.subarray(k,k+4),j*4);
    last=j;
  }
  return {mixed:values.subarray(0,a*4),grass:values.subarray(a*4)};
}

// Bookmarks never move the camera without an explicit click.
export function focusMode(mode){
  if(["toe","toeTint","toeLight","route"].includes(mode))return 15;
  if(mode==="bamboo")return 10;
  if(mode==="rim")return 1;
  if(mode==="forest")return 3;
  if(["hills","upland","compact"].includes(mode))return 6;
  if(mode==="transition")return 12;
  return 0;
}
