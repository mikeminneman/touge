// The input is in local projected metres. One isotropic scale preserves bearings.
import {scaleStep} from "./geography.js";

export async function drawHorizon(canvas, geo) {
  const [west,south,east,north] = geo.bounds;
  const midX = (west + east) / 2, midY = (south + north) / 2;
  const relief = new Image();
  if (geo.relief?.png.startsWith("data:image/png;base64,")) {
    relief.src = geo.relief.png;
    await relief.decode();
  }
  const ctx = canvas.getContext("2d");
  canvas.setAttribute("role","img");
  canvas.setAttribute("aria-label", `North-up map showing ${geo.roadName} in orange, its survey boundary and ${geo.lakeName}. The dot marks the start of the survey and the arrow marks its end.`);
  function paint() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (w < 1 || h < 1) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 3);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    ctx.scale(ratio,ratio);
    const m = Math.max(.001, Math.min((w-40)/(east-west), (h-92)/(north-south)));
    const cx = w/2, cy = h/2+8;
    const project = ([x,y]) => [cx+(x-midX)*m, cy-(y-midY)*m];
    ctx.fillStyle = "#0f1d21";
    ctx.fillRect(0,0,w,h);
    if (relief.naturalWidth) {
      const rw = geo.relief.width_m*m, rh = rw * relief.naturalHeight/relief.naturalWidth;
      ctx.drawImage(relief,cx-rw/2,cy-rh/2,rw,rh);
    }
    ctx.lineJoin = ctx.lineCap = "round";
    function path(points,color,width,fill) {
      ctx.beginPath();
      for (const [x,y] of points) ctx.lineTo(x,y);
      if (fill) {
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
      }
      if (width) {
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.stroke();
      }
    }
    function text(value,x,y,color,size=13,align="left",maxWidth=w) {
      ctx.font = `600 ${size}px "Segoe UI",sans-serif`;
      ctx.textAlign = align;
      ctx.lineWidth = 4;
      ctx.strokeStyle = "#102028d9";
      ctx.strokeText(value,x,y,maxWidth);
      ctx.fillStyle = color;
      ctx.fillText(value,x,y,maxWidth);
    }
    const water = ctx.createLinearGradient(0,0,0,h);
    water.addColorStop(0,"#2a819b");
    water.addColorStop(1,"#125475");
    path(geo.lake.map(project),"#88deec",1.35,water);
    const [lx,ly] = project(geo.lakeLabel);
    text(geo.lakeName,lx,ly+4,"#e2faff",15,"center", Math.min(w-26,2*lx-22,2*(w-lx)-22));

    const road = geo.road.map(project);
    const [ax,ay] = road[0], [bx,by] = road.at(-1);
    const [tx,ty] = road.at(-2);
    const coral = "#ff8b60", white = "#f8fffb";
    path(geo.survey.map(project),"#ffc2a0",1,"#ea86543c");
    const left = Math.min(Math.max(ax+20,16),w-186);
    const y = Math.max(22, Math.min(ay-27,42));
    path([[ax,ay],[ax,y+6],[left+14,y+6]],"#ffd4bd",1.1);
    text(geo.roadName,left,y,"#ffcbac",14,"left",w-left-48);
    path(road,"#101d21",5.8);
    path(road,coral,3.2);
    ctx.beginPath();
    ctx.arc(ax,ay,3.2,0,Math.PI*2);
    ctx.fillStyle = "#18232a";
    ctx.fill();
    ctx.strokeStyle = white;
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.save();
    ctx.translate(bx,by);
    ctx.rotate(Math.atan2(by-ty,bx-tx));
    path([[6,0],[-4,-4.5],[-2,0],[-4,4.5]],"#172427",1,coral);
    ctx.restore();

    text("N",w-25,22,white,11,"center");
    path([[w-25,27],[w-19,45],[w-25,41],[w-31,45]],"",0,white);
    const distance = scaleStep(Math.min(100, w*0.3)/m);
    const right = 20+distance*m;
    const label = distance>=1000 ? (distance/1000)+" km" : distance+" m";
    path([[20,h-24],[20,h-19],[right,h-19],[right,h-24]],white,1.7);
    text(label,20,h-30,white,12);
  }
  const observer = new ResizeObserver(paint);
  observer.observe(canvas);
  paint();
  return () => observer.disconnect();
}
