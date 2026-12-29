// Local ENU in metres. The timed origin is independent of the survey origin.
export const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
export function position(path, distance) {
  let a = 0, b = path.length - 1;
  while (b - a > 1) {
    const i = (a + b) >> 1;
    if (path[i][0] <= distance) a = i;
    else b = i;
  }
  const t = clamp((distance - path[a][0]) / (path[b][0] - path[a][0]), 0, 1);
  return path[a].slice(1, 4).map((x, i) => x + t * (path[b][i+1] - x));
}

export function camera(path, d, {height, yaw, pitch, lateral}) {
  const p = position(path, d);
  const a = position(path,d-2), b = position(path,d+5);
  const direction = Math.atan2(b[1]-a[1], b[0]-a[0]);
  const heading = direction - yaw * Math.PI / 180;
  const tilt = Math.atan2(b[2]-a[2], Math.hypot(b[0]-a[0], b[1]-a[1])) + pitch * Math.PI / 180;
  const c = Math.cos(heading), s = Math.sin(heading);
  const t = Math.sin(tilt), u = Math.cos(tilt);
  return {
    eye:[p[0]+lateral*Math.sin(direction),p[1]-lateral*Math.cos(direction),p[2]+height],
    forward:[u*c,u*s,t], right:[s,-c,0], up:[-t*c,-t*s,u],
  };
}

export function trackMatch(drive, stage) {
  return Boolean(drive?.frame && stage?.frame === drive.frame &&
    Math.abs(drive.coverage.length - (stage.coverage?.length ?? stage.length)) < .01);
}

export function closest(shots, d, tolerance=20) {
  if (!Number.isFinite(d)) return -1;
  let best = -1, limit = tolerance;
  shots.forEach((s, i) => {
    if (!Number.isFinite(s.timed_m)) return;
    const delta = Math.abs(d - s.timed_m);
    if (delta <= limit) {best = i; limit = delta;}
  });
  return best;
}

export function railAt(coverage, d) {
  if (d < 0 || d > coverage.length) return "Outside timed section";
  const hit = coverage.spans.find(s => s.from <= d && d <= s.to);
  if (hit) return (hit.method === "raised_return_continuation" ? "Inferred rail" : "Raised returns")
    + (hit.offset > 0 ? " · shifted run" : "");
  const gap = coverage.gaps.find(([a,b]) => a <= d && d <= b);
  return gap ? "Opening · " + (gap[1]-gap[0]).toFixed(1) + " m" : "No registered span";
}

// The stage writer packs eight floats per vertex, then triangle indices.
export function unpack(buffer, {vertices, indices}) {
  if (![vertices,indices].every(n => Number.isSafeInteger(n) && n > 0) ||
      indices % 3 !== 0 || 32*vertices + 4*indices !== buffer.byteLength)
    throw Error("Invalid stage mesh size");
  const faces = new Uint32Array(buffer,vertices*32);
  for (const i of faces) if (i >= vertices) throw Error("Invalid stage mesh index");
  return {points:new Float32Array(buffer,0,8*vertices),faces};
}
