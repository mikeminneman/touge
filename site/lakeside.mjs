import {stageRenderer} from "./stage-render.js";
import {camera,unpack} from "./stage-model.mjs";

const root="generated/projects/skyline/", base=root+"history/b43/", folder=root+"lakeside/";
const manifest="f4474a803dce06683f3be7c764ea63a0dd842a3a40e4e9d6358727f30c3d8898";
const blue="a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42";
const crest="399a73bbba373f2de5a3da00e738b9c2e061699451c5236da74b3d33f30dbce3";
const stations={detail:12202,wide:12202,approach:12166,exit:12240,shore:11691};
function check(ok){
  if(!ok)throw Error("Lake Ashi needs the matching Build 43 stage, survey patch and Deep Blue tile.");
}
async function verify(buffer,pin){
  const hash=await crypto.subtle.digest("SHA-256",buffer);
  check(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,"0")).join("")===pin);
  return buffer;
}
async function asset(url,pin){
  const reply=await fetch(url);
  check(reply.ok);
  return verify(await reply.arrayBuffer(),pin);
}
const read=async(url,pin)=>JSON.parse(new TextDecoder().decode(await asset(url,pin)));

export function partition({points,faces},keys){
  // Build the second set of indices from complete triangles in their original winding.
  check(keys.length>0 && keys.length*3<faces.length);
  const patch=[],local=new Uint32Array(keys.length*3),keep=new Uint32Array(faces.length-local.length);
  const map=new Map();
  let head=0;
  for(const [j,face] of keys.entries()){
    const start=face*3;
    check(start>=head && start+3<=faces.length);
    keep.set(faces.subarray(head,start),head-3*j);
    for(let k=0;k<3;k++){
      const id=faces[start+k],a=id*8;
      if(!map.has(id)){
        const u=(2048*points[a+6]-1642)/32, v=(2048*points[a+7]-1787)/24;
        check(u>.053 && v>.053 && u<.947 && v<.947);
        map.set(id,map.size);
        patch.push(...points.subarray(a,a+6),u,v);
      }
      local[j*3+k]=map.get(id);
    }
    head=start+3;
  }
  keep.set(faces.subarray(head),head-3*keys.length);
  // Keep the vista sampler active. The selected local tile is bound per frame.
  return {keep,added:{points:new Float32Array(patch),faces:local,
    spec:{kind:"vista",name:"ashi_hill",texture:"touge_vista.png"}}};
}

export async function register(){
  const meta=await read(folder+"index.json",manifest);
  const [scene,ride,buffer,shade]=await Promise.all([
    read(base+"index.json",meta.archive),read(root+"ride/index.json",meta.ride),
    asset(folder+"faces.bin",meta.faces),asset(folder+"crest.bin",crest),
    asset(root+"lake-finish/deep.png",blue),
    ...Object.entries(meta.tiles).map(([size,tile])=>asset(folder+"ashi-"+size+".png",tile.png))
  ]);
  check(scene.frame===ride.frame && scene.frame===meta.frame && scene.archive===43 && scene.axes==="ENU");
  const keys=new Uint32Array(buffer);
  check(keys.length===meta.triangles);
  const study={
    async substitute(spec,bytes){
      if(spec.name!=="touge_vista")return null;
      check(!study.added && spec.sha256===meta.mesh);
      await Promise.all([verify(bytes,meta.mesh),asset(base+spec.texture,spec.texture_sha256)]);
      const {keep,added}=partition(unpack(bytes,spec),keys);
      check(added.points.length===meta.vertices*8);
      study.added=added;
      return keep;
    }
  };
  return {scene:{...scene,path:ride.path},study,meta,shade};
}

export function pose(stage,view,offset=0,size=512){
  check(Object.hasOwn(stations,view)&&Number.isFinite(offset)&&Math.abs(offset)<=40&&[256,512,1024].includes(size));
  const guide=stations[view]+offset,path=stage.path;
  const i=path.findIndex(p=>p[7]>=guide);
  check(i>0);
  const a=path[i-1],b=path[i];
  const distance=a[0]+(b[0]-a[0])*(guide-a[7])/(b[7]-a[7]);
  const settings={distance,height:1.4,lateral:-1.45,yaw:-66,pitch:0,fov:81,trees:true,rail:true,
    grade:[1,1,1,0],overrides:{touge_lake:"deep.png",ashi_hill:"ashi-"+size+".png"}};
  if(view==="shore")return {...settings,yaw:-101,pitch:-6};
  if(view==="wide")return settings;
  // Track a fixed world point from the same seat as the wide shot.
  const {eye,forward}=camera(path,distance,{...settings,yaw:0});
  const [x,y,z]=[45826,-89642,884.9].map((n,j)=>n-stage.origin[j]-eye[j]);
  const yaw=Math.atan2(y*forward[0]-x*forward[1],x*forward[0]+y*forward[1]);
  const pitch=Math.atan2(z,Math.hypot(x,y))-Math.asin(forward[2]);
  return {...settings,yaw:-yaw*180/Math.PI,pitch:pitch*180/Math.PI,fov:view==="detail"?32:57};
}

const el=id=>document.getElementById(id);
function contactLayer(canvas,origin,data){
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true,premultipliedAlpha:true});
  if(!gl)throw Error("This preview needs WebGL 2.");
  const contact=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,contact);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,256,256,0,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array(data));
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);
  return {contact,extent:[45656-origin[0],-89700-origin[1],64]};
}
async function main(){
  const {scene,study,meta,shade}=await register(),canvas=el("hill"),reference=el("before");
  scene.verge=contactLayer(canvas,scene.origin,shade);
  const draw=await stageRenderer(canvas,scene,base,t=>el("status").textContent=t,{surfaceStudy:study});
  await draw.preload(["deep.png"],root+"lake-finish/");
  await draw.preload(Object.keys(meta.tiles).map(k=>"ashi-"+k+".png"),folder);
  const args=new URLSearchParams(location.search);
  let shadeOn=args.get("shade")==="1";
  let view=args.get("view")||"detail", size=Number(args.get("size")||512);
  const range=el("travel"), bar=el("divider"),wrap=el("picture");
  let playing=false, frame, previous, travel=0, hold=false, cached=false;
  let split=Number(args.get("split")??50);
  check(split>=0&&split<=100);
  const pressed=(query,attr,val)=>{
    for(const btn of document.querySelectorAll(query))btn.setAttribute("aria-pressed",btn.dataset[attr]===String(val));
  };
  function wipe(){
    const value=hold?100:split;
    wrap.style.setProperty("--cut",value+"%");
    el("line").hidden=value===0||value===100;
    el("old").hidden=value<18;
    el("after").hidden=value>82;
    bar.value=value;
    bar.setAttribute("aria-valuetext",Math.round(value)+"% original");
    pressed("[data-split]","split",value>0&&value<100?50:value);
  }
  function render(){
    const config=pose(scene,view,+range.value,size);
    if(split>0||hold){
      draw({...config,proposal:false});
      if(reference.width!==canvas.width||reference.height!==canvas.height){
        reference.width=canvas.width;reference.height=canvas.height;
      }
      const ctx=reference.getContext("2d");
      ctx.clearRect(0,0,reference.width,reference.height);
      ctx.drawImage(canvas,0,0);
      cached=true;
    }else cached=false;
    if(split<100&&!hold)draw({...config,proposal:true,planting:shadeOn?1:0});
    el("shade").setAttribute("aria-pressed",String(shadeOn));
    el("after").textContent=shadeOn?"Canopy + shade":"Canopy detail";
    el("distance").textContent=Math.round(stations[view]+Number(range.value)).toLocaleString("en-US")+" m";
    el("bearing").textContent=Math.round(config.yaw)+"° yaw · "+config.fov+"° field";
    el("cost").textContent=meta.tiles[size].bytes.toLocaleString("en-US")+" bytes";
    pressed("[data-view]","view",view);
    pressed("[data-size]","size",size);
    wipe();
  }
  function compare(value,pressed=false){
    const repaint=hold||split===100||!cached;
    hold=pressed;split=value;
    if(repaint)render();else wipe();
  }
  bar.oninput=()=>compare(Number(bar.value));
  el("shade").onclick=()=>{shadeOn=!shadeOn;if(split===100)split=50;render()};
  for(const b of document.querySelectorAll("[data-split]"))b.onclick=()=>compare(+b.dataset.split);
  for(const b of document.querySelectorAll("[data-size]"))b.onclick=()=>{size=+b.dataset.size;render()};
  function stop(){cancelAnimationFrame(frame);playing=false;el("ride").textContent="Ride"}
  function reset(){stop();range.value=0;render()}
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>{view=b.dataset.view;reset()};
  function tick(t){
    const dt=Math.max(0,Math.min(.125,(t-previous)/1000));previous=t;
    travel=Math.min(40,travel+9*dt);range.value=travel;render();
    if(travel>=40)stop();else frame=requestAnimationFrame(tick);
  }
  el("ride").onclick=()=>{
    if(playing)return stop();
    travel=Number(range.value);
    if(travel===0||travel>=40)travel=-40;
    playing=true;previous=performance.now();el("ride").textContent="Pause";
    frame=requestAnimationFrame(tick);
  };
  el("reset").onclick=reset;
  range.oninput=()=>{stop();render()};
  window.addEventListener("keydown",e=>{if(e.code==="KeyO"&&!e.ctrlKey&&!e.metaKey&&!hold)compare(split,true)});
  window.addEventListener("keyup",e=>{if(e.code==="KeyO"&&hold)compare(split)});
  window.addEventListener("blur",()=>{stop();if(hold)compare(split)});
  new ResizeObserver(render).observe(canvas);
  render();
  el("status").hidden=true;
  el("tools").disabled=false;
}
if(typeof document!=="undefined")main().catch(e=>el("status").textContent=e.message);
