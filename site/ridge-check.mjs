// Measured on an uncropped 1920 x 1080 Nagao bonnet control. The sample windows
// never follow the most attractive part of another capture.
export const patches=Object.freeze([
  Object.freeze({name:"Ridge",x:1504,y:288}),
  Object.freeze({name:"Road",x:1104,y:576}),
]);
const w=256, h=48, radius=6, sigma=1.5;
const weights=Array.from({length:2*radius+1},(_,i)=>Math.exp(-.5*((i-radius)/sigma)**2));
const mass=weights.reduce((s,x)=>s+x);
const kernel=weights.map(a=>a/mass);
const stride=w+radius*2;
const height=h+radius*2;

// Standard deviation of Y' minus its 1.5-pixel Gaussian average. Filter the
// buffered area first so the sample does not inherit the edges of the crop.
export function ridgeSample(width,rows,patch,pixel) {
  if(width!==1920 || rows!==1080 || !patches.includes(patch))
    throw Error("Use the fixed regions in a 1920 × 1080 start view.");
  const luma=new Float64Array(stride*height), blur=new Float64Array(stride*height);
  let brightness=0, green=0, total=0, squares=0;
  for(let j=0;j<height;j++){
    for(let i=0;i<stride;i++){
      const [r,g,b]=pixel(patch.x+i-radius,patch.y+j-radius);
      if(![r,g,b].every(v=>Number.isInteger(v)&&v>=0&&v<=255))
        throw Error("Invalid capture pixel.");
      const y=.2126*r+.7152*g+.0722*b;
      luma[j*stride+i]=y;
      if(j>=radius && j<radius+h && i>=radius && i<radius+w) {
        brightness+=y;
        green+=g-(r+b)/2;
      }
    }
    for(let i=radius;i<radius+w;i++) {
      const k=j*stride+i;
      for(let a=0;a<kernel.length;a++)blur[k]+=kernel[a]*luma[k+a-radius];
    }
  }
  for(let j=radius;j<radius+h;j++)for(let i=radius;i<radius+w;i++) {
    const k=j*stride+i;
    let v=luma[k];
    for(let a=0;a<kernel.length;a++)v-=kernel[a]*blur[k+(a-radius)*stride];
    total+=v;
    squares+=v*v;
  }
  const n=w*h;
  return {n,brightness:brightness/n,green:green/n,detail:Math.sqrt(Math.max(0,squares/n-(total/n)**2))};
}

export function readCapture(image,patch) {
  if(!image.complete || !image.naturalWidth)throw Error("Waiting for a capture.");
  const canvas=document.createElement("canvas");
  const dx=40,dy=34;
  canvas.width=w+2*dx;
  canvas.height=h+2*dy;
  const ctx=canvas.getContext("2d",{colorSpace:"srgb"});
  const left=patch.x-dx, top=patch.y-dy;
  ctx.drawImage(image,-left,-top);
  const {data}=ctx.getImageData(0,0,canvas.width,canvas.height);
  const stats=ridgeSample(image.naturalWidth,image.naturalHeight,patch,(x,y)=>{
    const k=((y-top)*canvas.width+x-left)*4;
    return data.subarray(k,k+3);
  });
  // Keep the actual measured rectangle unobscured.
  ctx.strokeStyle="#83eac8";
  ctx.lineWidth=1;
  ctx.strokeRect(dx-1.5,dy-1.5,w+3,h+3);
  return {canvas,stats};
}

export function ridgeCheck(byId) {
  const box=byId("ridge-check"), crops=byId("ridge-crops"), body=byId("ridge-table"),
    status=byId("ridge-status");
  let pair=null;
  function show() {
    crops.replaceChildren();
    body.replaceChildren();
    status.textContent="";
    if(!pair || !box.open)return;
    try {
      const rows=patches.map(p=>[readCapture(byId("control"),p),readCapture(byId("shot"),p)]);
      const k=byId("ridge-road").checked?1:0;
      for(const [j,{canvas}] of rows[k].entries()){
        const tile=document.createElement("div"), label=document.createElement("span");
        label.textContent=patches[k].name+" · Build "+pair[j];
        canvas.setAttribute("aria-label",label.textContent+" at the start");
        tile.append(label,canvas);
        crops.append(tile);
      }
      byId("ridge-title").textContent=patches[k].name;
      byId("ridge-other").textContent=patches[1-k].name+" change";
      byId("ridge-left").textContent="B"+pair[0];
      byId("ridge-right").textContent="B"+pair[1];
      for(const [key,label] of [["brightness","Brightness"],["green","Green excess"],["detail","Fine detail"]]){
        const tr=document.createElement("tr");
        const [a,b]=rows[k].map(d=>d.stats[key]);
        const [c,d]=rows[1-k].map(d=>d.stats[key]);
        const signed=x=>Math.abs(x)<.005?"0.00":(x>0?"+":"")+x.toFixed(2);
        for(const value of [label,a.toFixed(2),b.toFixed(2),signed(b-a),signed(d-c)]){
          const td=document.createElement("td");
          td.textContent=value;
          tr.append(td);
        }
        body.append(tr);
      }
      status.textContent="Each box samples "+rows[0][0].stats.n.toLocaleString("en-US")+" pixels. Check both frames for sky, foreground trees or camera shifts.";
    } catch(error) {
      status.textContent="Comparison unavailable. "+error.message;
    }
  }
  box.ontoggle=byId("ridge-road").onchange=show;
  return (left,right)=>{
    pair=left && right ? [left,right] : null;
    box.hidden=!pair;
    show();
  };
}
