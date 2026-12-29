import {catalogue,prototype,thicket} from "./brush-model.mjs";

const $=id=>document.getElementById(id);
const notes={
  bamboo:"Fine side shoots and folded leaves grow from a group of leaning canes. The Minami trial repeats form A at 64 surveyed positions.",
  susuki:"Arching grass blades rise from a dense base. Pale seed heads and straw tips break up the green of the exposed banks.",
  skimmia:"Creeping stems carry sprays of broad leaves close to the forest floor. Intended for sheltered pockets under the canopy.",
  holly:"Small, rounded leaves form a tighter shrub with a broken outline. A young plant for the woodland margin.",
  sugi:"Long drooping branches make a narrow crown above a red-brown trunk. Intended for plantation slopes set back from the road.",
  hinoki:"Flat sprays give this crown a broader profile. A second plantation form for the southern approach."
};
async function viewer(){
  const library=await catalogue(), keys=Object.keys(library);
  const canvas=document.querySelector("canvas"),gl=canvas.getContext("webgl2",{alpha:true,antialias:true});
  if(!gl)throw Error("This view needs WebGL 2.");
  let key=keys.includes(location.hash.slice(1))?location.hash.slice(1):keys[0];
  const dense=await thicket();
  for(const k of ["mesh","reduced"])
    library.bamboo.files.push({file:dense[k],sha256:dense[k+"_sha256"],height:dense.bounds[5],
      radius:1.328,triangles:k==="mesh"?dense.triangles:900});
  const extra=new Option("Thicket · 36 canes","2");
  $("variant").add(extra);
  if(key==="bamboo"&&new URLSearchParams(location.search).get("form")==="thick")$("variant").value="2";
  let draw,version=0,spin=false,last,grab;
  function frame(){
    if(!draw)return;
    const ratio=Math.min(devicePixelRatio,2);
    const width=Math.round(canvas.clientWidth*ratio),height=Math.round(canvas.clientHeight*ratio);
    if(width!==canvas.width||height!==canvas.height){canvas.width=width;canvas.height=height;}
    gl.viewport(0,0,width,height);
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.GEQUAL);gl.clearDepth(0);gl.clearColor(0,0,0,0);
    gl.clear(gl.DEPTH_BUFFER_BIT|gl.COLOR_BUFFER_BIT);
    const files=library[key].files,near=files[2*+$("variant").value],far=files[2*+$("variant").value+1];
    const h=Math.max(near.height,far.height),r=Math.max(near.radius,far.radius);
    const fov=32,tilt=.20,s=Math.sin(tilt),c=Math.cos(tilt);
    const distance=(Math.max((h*.52+r*.19)*width/height,r)*1.17/Math.tan(fov*Math.PI/360)+.45*r)*100/+$("zoom").value;
    const pose={eye:[0,-distance*c,h*.49+distance*s],forward:[0,c,-s],right:[1,0,0],up:[0,s,c]};
    const rows=[[0,0,0,+$("turn").value*Math.PI/180,1]];
    draw(pose,fov,rows,0,true,.02);
    draw(pose,fov,rows,0,false,.02);
    if(gl.getError()!==gl.NO_ERROR)throw Error("Plant preview failed.");
  }
  async function load(){
    const current=++version;
    extra.hidden=key!=="bamboo";
    if(extra.hidden&&$("variant").value==="2")$("variant").value="0";
    const thick=$("variant").value==="2";
    const item=library[key],record=item.files[2*+$("variant").value + +$("detail").value];
    const model=await prototype(gl,record);
    if(version!==current){model.dispose();return;}
    draw?.dispose();draw=model;
    $("name").textContent=item.title+"  ·  "+item.local;
    $("info").textContent=thick?"Short shoots spread around the taller canes. Select Form A to compare the first 14-cane model.":notes[key];
    $("number").textContent="0"+(keys.indexOf(key)+1)+"  /  06";
    $("count").textContent=record.height.toFixed(2)+" m tall  ·  "+record.triangles.toLocaleString("en-US")+" triangles";
    $("save").href="generated/projects/skyline/brush/plants/"+record.file;
    for(const [i,b] of [...$("stops").children].entries())b.setAttribute("aria-pressed",keys[i]===key);
    frame();$("loading").hidden=true;$("controls").disabled=false;
    history.replaceState(null,"",location.pathname+(thick?"?form=thick":"")+"#"+key);
  }
  const update=()=>load().catch(failed);
  for(const k of keys){
    const b=document.createElement("button");b.textContent=library[k].title;
    b.onclick=()=>{key=k;$("zoom").value=100;update();};
    $("stops").appendChild(b);
  }
  $("variant").onchange=$("detail").onchange=update;
  $("turn").oninput=$("zoom").oninput=frame;
  function step(now) {
    if(!spin)return;
    const amount=Math.max(1,Math.round((now-last)*.042));
    $("turn").value=(+$("turn").value+amount)%360;last=now;
    frame();requestAnimationFrame(step);
  }
  $("spin").onclick=()=>{
    spin=!spin;$("spin").textContent=spin?"Pause":"Rotate";
    if(spin){last=performance.now();requestAnimationFrame(step);}
  };
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    if(spin)$("spin").click();
    grab=[e.clientX,+$("turn").value];
  };
  canvas.onlostpointercapture=()=>{grab=null;};
  canvas.onpointermove=e=>{
    if(grab){$("turn").value=((grab[1]+(e.clientX-grab[0])*.7)%360+360)%360;frame();}
  };
  new ResizeObserver(frame).observe(canvas);
  await load();
}
function failed(e){$("loading").textContent=e.message;$("loading").hidden=false;console.error(e);}
viewer().catch(failed);
