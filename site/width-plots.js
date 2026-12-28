import { clamp, elevation, nearest, sign, total } from "./width-model.js";

const colours = {
  edge: "#67f2da", auto: "#67f2da", line: "#ffe473", raw: "#f3f8f6",
  pavement: "#b7bcff", drain: "#b7bcff", barrier: "#b7bcff", draft: "#ff9ebe",
};
const strokes = { raw: [2,4], line: [7,5], pavement: [11,5,2,5], draft: [6,3] };
const guide = "#9fbcbd";
const label = "#e9f6f2";

function setup(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(w * ratio);
  canvas.height = Math.round(h * ratio);
  const c = canvas.getContext("2d");
  c.scale(ratio, ratio);
  c.font = "12px Consolas, monospace";
  return { c, w, h };
}

function path(c, points, colour, weight = 1, dash = []) {
  c.beginPath();
  let pen = false;
  for (const p of points) {
    if (!p) { pen = false; continue; }
    if (pen) c.lineTo(...p);
    else c.moveTo(...p);
    pen = true;
  }
  c.lineWidth = weight;
  c.strokeStyle = colour;
  c.setLineDash(dash);
  c.stroke();
  c.setLineDash([]);
}

function drawText(c, x, y, value, align = "left", colour = guide) {
  c.textAlign = align;
  c.fillStyle = colour;
  c.fillText(value, x, y);
}

function surveyRaster({ rows, offsets }, source) {
  const surface = document.createElement("canvas");
  surface.width = rows.length;
  surface.height = offsets.length;
  const context = surface.getContext("2d");
  const image = context.createImageData(surface.width, surface.height);
  rows.forEach((r, i) => {
    for (let j = 0; j < offsets.length; j++) {
      let rgb;
      if (source === "rgb") {
        const value = parseInt(r.rgb.slice(j * 6, j * 6 + 6), 16);
        rgb = [value >> 16, (value >> 8) & 255, value & 255];
      } else {
        const v = r[source][j];
        if (!Number.isFinite(v)) continue;
        if (source === "intensity") {
          const t = clamp((v - 400) / 1850, 0, 1);
          rgb = [24 + 220 * t, 42 + 207 * t, 55 + 177 * t];
        } else {
          const t = Math.min(1, Math.abs(v) / 15);
          rgb = v < 0 ? [47, 67 + 98*t, 80 + 174*t] : [47 + 206*t, 67 + 72*t, 80 - 29*t];
        }
      }
      const pixel = ((offsets.length - 1 - j) * surface.width + i) * 4;
      image.data.set([...rgb, 255], pixel);
    }
  });
  context.putImageData(image, 0, 0);
  return surface;
}

function overview(canvas, rows, preview, anchors, runs) {
  const { c, w, h } = setup(canvas);
  const x = i => w * i / (rows.length - 1);
  const y = width => h - 1 - clamp((width - 3) / 8, 0, 1) * (h - 1);
  c.fillStyle = "#d4825188";
  for (const run of runs) {
    const left = x(nearest(rows, run.start)), right = x(nearest(rows, run.end));
    c.fillRect(left, 4, Math.max(1, right - left), h - 4);
  }
  path(c, rows.map((r, i) => [x(i), y(total(r.edge))]), colours.edge, 1.45);
  if (preview) path(c, preview.map((edge, i) => [x(i), y(total(edge))]), colours.draft, 1.5, [4,3]);
  c.fillStyle = colours.draft;
  for (const a of anchors) c.fillRect(x(nearest(rows, a.s)) - 2, 0, 4, 5);
}

function sideMark(c, key, x, y) {
  const points = key === "drain" ? [[-4,-3],[0,4],[4,-3],[-4,-3]]
    : [[-3,-3],[3,3],null,[-3,3],[3,-3]];
  const shape = points.map(p => p && [p[0]+x, p[1]+y]);
  path(c, shape, "#071619", 3.5);
  path(c, shape, colours[key], 1.7);
}

// A rectified strip uses one column per observed station. Use indices
// consistently for hit testing, overlays and the cursor (stationing varies).
function strip(canvas, data, raster, index, layers, preview) {
  const { rows, offsets } = data;
  const { c, w, h } = setup(canvas);
  const n = Math.min(rows.length, clamp(Math.round(24*w/h), 48, 182));
  const first = clamp(index - Math.floor(n/2), 0, rows.length-n);
  const x = k => (k + .5) * w / n;
  const y = offset => h/2 - offset * h / (offsets.at(-1) - offsets[0] + .1);
  c.drawImage(raster, first, 0, n, offsets.length, 0, 0, w, h);
  path(c, [[0,h/2],[w,h/2]], "#fff9", 1, [2,7]);
  const windowRows = rows.slice(first, first+n);
  for (const key of layers) {
    for (const side of [0,1]) {
      const points = windowRows.map((r, i) => {
        const distance = (key === "draft" ? preview[first+i] : r[key])[side];
        return Number.isFinite(distance) ? [x(i), y(distance * sign(side))] : null;
      });
      if (key === "drain" || key === "barrier") {
        points.forEach((p, k) => {
          if (p && (!(k % 4) || !points[k-1])) sideMark(c, key, ...p);
        });
      } else {
        path(c, points, "#0716199e", 3.5, strokes[key]);
        path(c, points, colours[key], key === "edge" ? 2 : 1.6, strokes[key]);
      }
    }
  }
  const here = x(index-first);
  path(c, [[here,0],[here,h]], "#071619aa", 4);
  path(c, [[here,0],[here,h]], "#ff946b", 2);
  c.fillStyle = "#081b21db";
  c.fillRect(0, 0, 75, 20);
  c.fillRect(0, h-20, 75, 20);
  c.fillRect(w-74, h-20, 74, 20);
  drawText(c, 7, 14, "Left    →", "left", label);
  drawText(c, 7, h-6, windowRows[0].s.toFixed(1)+" m", "left", label);
  drawText(c, w-7, h-6, windowRows.at(-1).s.toFixed(1)+" m", "right", label);
  return xPixel => first + clamp(Math.floor(xPixel * n / w), 0, n-1);
}

function profile(canvas, { offsets }, row, layers, draft, probe) {
  const { c, w, h } = setup(canvas);
  const centre = w/2;
  const scale = (w-62)/(offsets.at(-1)-offsets[0]);
  const x = v => centre - v * scale;
  const points = offsets.map((v, j) => Number.isFinite(row.residual[j])
    ? elevation(row,v)*100 + row.residual[j] : null);
  const height = Math.max(30, ...points.map(Math.abs),
    ...offsets.map(v => Math.abs(elevation(row, v)*100)));
  const step = Math.ceil(height / 10) * 10;
  const y = cm => 10 + (1 - cm/step) * (h-36)/2;
  for (const cm of [-step,0,step]) {
    path(c, [[20,y(cm)],[w-15,y(cm)]], cm ? "#29434a" : "#506469", 1, cm ? [] : [4,5]);
    drawText(c, 4, y(cm)+4, (cm > 0 ? "+" : "") + cm);
  }
  drawText(c, w-6, 14, "cm", "right");
  for (let v=-6; v<=6; v+=w<420 ? 3 : 2) {
    path(c, [[x(v),10],[x(v),h-26]], v ? "#253b41" : "#587075");
    drawText(c, x(v), h-7, !v ? "0 m" : Math.abs(v) + " m " + (v>0?"L":"R"), "center");
  }
  for (const key of layers) {
    const pair = key === "draft" ? draft : row[key];
    for (const side of [0,1]) {
      if (!Number.isFinite(pair[side])) continue;
      const value = sign(side)*pair[side];
      if (key === "drain" || key === "barrier") sideMark(c,key,x(value),y(elevation(row,value)*100));
      else path(c, [[x(value),6],[x(value),h-22]], colours[key], 1.6, strokes[key]);
    }
  }
  const curve = pair => Array.from({ length: 81 }, (_, k) => {
    const v = -pair[0] + total(pair)*k/80;
    return [x(v), y(100*elevation(row,v))];
  });
  if (layers.includes("edge")) path(c, curve(row.edge), colours.edge, 3);
  if (layers.includes("draft")) path(c, curve(draft), colours.draft, 2, [5,3]);
  c.fillStyle = "#f8fdff";
  points.forEach((cm, j) => {
    if (cm === null) return;
    c.beginPath();
    c.arc(x(offsets[j]),y(cm),w<480 ? 1.1 : 1.65,0,2*Math.PI);
    c.fill();
  });
  if (probe !== null) path(c, [[x(offsets[probe]),0],[x(offsets[probe]),h-24]], "#ff946b",1.4);
  return xPixel => (centre-xPixel)/scale;
}

export function plots(data, canvases) {
  const rasters = new Map();
  return {
    overview: (draft, anchors, runs) => overview(canvases.overview, data.rows, draft, anchors, runs),
    strip(index, layers, source, draft) {
      if (!rasters.has(source)) rasters.set(source, surveyRaster(data, source));
      return strip(canvases.plan, data, rasters.get(source), index, layers, draft);
    },
    profile: (index, layers, draft, probe) =>
      profile(canvases.profile, data, data.rows[index], layers, draft?.[index], probe),
  };
}
