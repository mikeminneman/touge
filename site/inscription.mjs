const el=id=>document.getElementById(id);
const cm=delta=>Math.abs(delta)<.001 ? "<0.1 cm" : (Math.abs(delta)*100).toFixed(1)+" cm";

export function check(data) {
  const {passes,evidence,label,windows,outlines,hits,photo}=data;
  const validNumberList=(numbers,n)=>Array.isArray(numbers) && numbers.length===n && numbers.every(Number.isFinite);
  if(data.schema!==1 || data.id!=="south-toll" || data.confidence!=="estimated" ||
      evidence.frame!=="a4d5ebe7fbf8424ccc68" || evidence.station_m!==12870 ||
      label!=="料金所有リ" || String(passes)!=="91,92" || !Array.isArray(passes) ||
      evidence.measurements.length!==5 || windows.length!==5 || outlines.length!==5 ||
      !hits.length || !photo.length || !hits.every(h=>validNumberList(h,4) && passes.includes(h[3])) ||
      !photo.every(p=>validNumberList(p,3))) throw Error("Wrong or incomplete toll survey");
  for (const [i,item] of evidence.measurements.entries()) {
    if (item.character!==label[i] || !validNumberList(windows[i],2) || windows[i][1]<=windows[i][0] ||
        !validNumberList(item.count,2) || item.checks.length!==2 || item.fits.length!==2 ||
        !item.fits.every(t=>validNumberList(t,5)) ||
        !item.checks.every(r=>validNumberList(r,2) && r[0]>r[1] && r[0]<=1) ||
        !polygons(outlines[i]).length) {
      throw Error("Character and measurement order differ");
    }
  }
  return data;
}

export function polygons(geometry) {
  const areas=geometry?.type==="Polygon" ? [geometry.coordinates] :
    geometry?.type==="MultiPolygon" ? geometry.coordinates : [];
  if(!Array.isArray(areas) || !areas.length || areas.some(area=>!Array.isArray(area) ||
      !area.length || area.some(ring=>!Array.isArray(ring) || ring.length<4 ||
      ring.some(p=>p.length!==2 || !p.every(Number.isFinite)) ||
      ring[0][0]!==ring.at(-1)[0] || ring[0][1]!==ring.at(-1)[1]))) {
    throw Error("Missing or open painted strokes");
  }
  return areas;
}

export function projection(window,width,height,shiftCm=0) {
  const [a,b]=window;
  const scale=Math.min(width/3.1,height/(b-a+.22));
  // u increases down the route, v increases to the driver's left.
  const xy=(u,v)=>[width/2+(2.5-v)*scale,height/2+((a+b)/2-u)*scale];
  return {scale,xy,stroke:(u,v)=>xy(u,v+shiftCm/100)};
}

export function readings(data,index) {
  const {fits,checks,count,tone_delta}=data.evidence.measurements[index];
  return {
    count, along:cm(fits[0][0]-fits[1][0]), across:cm(fits[0][1]-fits[1][1]),
    tone:"+"+tone_delta+" / 255",
    scores:checks.map(([fit,offset],i)=>({
      test:data.passes[1-i],train:data.passes[i],fit,offset
    }))
  };
}

function panel(canvas,data,index,pass,show,shift) {
  const width=canvas.clientWidth,height=canvas.clientHeight;
  const pixel=Math.min(devicePixelRatio,3);
  canvas.width=Math.round(width*pixel);
  canvas.height=Math.round(height*pixel);
  const ctx=canvas.getContext("2d");
  ctx.scale(pixel,pixel);
  const window=data.windows[index];
  const {scale,xy,stroke}=projection(window,width,height,shift);
  ctx.fillStyle="#0c191f";
  ctx.fillRect(0,0,width,height);
  ctx.save();
  const [x,y]=xy(window[1]+.10,4.05);
  ctx.beginPath();
  ctx.rect(x,y,scale*3.1,(window[1]-window[0]+.20)*scale);
  ctx.clip();
  if(pass) {
    for(const [u,v,intensity,flight] of data.hits) {
      if(pass!==flight || u<window[0]-.16 || u>window[1]+.16) continue;
      const [cx,cy]=xy(u,v);
      const l=Math.max(0,Math.min(1,(intensity-6500)/13800));
      const r=l<.07 ? 1.45 : 1.5+2.65*Math.sqrt(l);
      ctx.fillStyle="rgb("+[78+166*l,105+124*l,112+76*l].map(Math.round).join(",")+")";
      ctx.beginPath();
      ctx.arc(cx,cy,r*scale/88,0,Math.PI*2);
      ctx.fill();
    }
  } else {
    // Native 20 cm pixel footprints in the local travel frame. No sharpening.
    const [forward,left]=data.evidence.axes;
    const angle=Math.atan2(-forward[0],-left[0]);
    for(const [u,v,k] of data.photo) {
      if(u<window[0]-.3 || u>window[1]+.3) continue;
      ctx.save();
      ctx.translate(...xy(u,v));
      ctx.rotate(angle);
      ctx.fillStyle="rgb("+k+","+k+","+k+")";
      const side=.2*scale+1/pixel;
      ctx.fillRect(-side/2,-side/2,side,side);
      ctx.restore();
    }
  }
  if(show) {
    for(const rings of polygons(data.outlines[index])) {
      ctx.beginPath();
      for(const ring of rings) {
        ctx.moveTo(...stroke(...ring[0]));
        for(const point of ring.slice(1))ctx.lineTo(...stroke(...point));
        ctx.closePath();
      }
      ctx.fillStyle="#52eec115";
      ctx.fill("evenodd");
      ctx.lineJoin="round";
      ctx.strokeStyle="#0b2f30";
      ctx.lineWidth=2.8;
      ctx.stroke();
      ctx.strokeStyle="#87ead5";
      ctx.lineWidth=1.35;
      ctx.stroke();
    }
  }
  ctx.restore();
  ctx.fillStyle="#0b171cbc";
  ctx.fillRect(9,height-22,.5*scale+9,12);
  ctx.fillStyle="#fffbee";
  ctx.fillRect(13,height-17,.5*scale,2.5);
}

function score(node,{train,test,fit,offset}) {
  const line=document.createElement("div"),bar=document.createElement("div");
  line.className="row";
  line.textContent=train+" → "+test;
  const value=document.createElement("span");
  value.textContent=fit.toFixed(3)+" vs "+offset.toFixed(3);
  line.append(value);
  bar.className="scale";
  const full=document.createElement("b"),mark=document.createElement("em");
  full.style.left="50%";
  full.style.width=fit*50+"%";
  mark.style.left=(1+offset)*50+"%";
  bar.append(full,mark);
  node.append(line,bar);
}

async function main() {
  const response=await fetch("generated/projects/skyline/inscription/index.json",{cache:"no-cache"});
  if (!response.ok) throw Error("Generate the local Skyline inscription evidence first");
  const data=check(await response.json());
  const {rows,flagged}=data.evidence;
  let index=0,shift=0;
  el("status").textContent="Hakone Pass · Guide 12,870 m · Southbound · FY2019";
  el("flags").textContent=flagged+" of "+rows+" road samples here still carry a survey warning.";
  const choices=[...document.querySelectorAll("[data-shift]")];
  const draw=()=>{
    const show=el("outline").checked;
    for(const [i,id] of ["a","b","c"].entries())panel(el(id),data,index,data.passes[i],show,shift);
    for(const choice of choices) choice.setAttribute("aria-pressed",String(show && +choice.dataset.shift===shift));
    el("where").textContent=!show ? "Source only" : shift===0 ? "Registered position" :
      "Test only · 36 cm "+(shift>0?"left":"right");
  };
  for(const choice of choices) choice.onclick=()=>{
    el("outline").checked=true;
    shift=Number(choice.dataset.shift);
    draw();
  };
  el("outline").onchange=draw;
  function select(i) {
    index=i;
    for(const [j,button] of [...el("glyphs").children].entries())button.setAttribute("aria-pressed",String(i===j));
    const m=readings(data,i);
    el("glyph").textContent=data.label[i]+" · "+(i+1)+" of "+data.label.length;
    el("first").textContent=m.count[0]+" hits";
    el("second").textContent=m.count[1]+" hits";
    el("u").textContent=m.along;
    el("v").textContent=m.across;
    el("tone").textContent=m.tone;
    el("scores").replaceChildren();
    for(const row of m.scores)score(el("scores"),row);
    draw();
  }
  for(const [i,letter] of [...data.label].entries()) {
    const button=document.createElement("button");
    button.textContent=letter;
    button.lang="ja";
    button.onclick=()=>select(i);
    el("glyphs").append(button);
  }
  el("layout").hidden=false;
  select(0);
  new ResizeObserver(draw).observe(el("a"));
}
if(typeof document!=="undefined")main().catch(error=>{
  el("layout").hidden=true;
  el("status").textContent="Survey unavailable. "+error.message;
});
