// The data and the CLI store pairs in [right, left] order. The survey
// coordinate y increases to the driver's left. Edge distances are unsigned.
export const sides = ["right", "left"];
export const sign = side => side === 0 ? -1 : 1;
export const total = pair => pair[0] + pair[1];
export const clamp = (x, min, max) => Math.min(max, Math.max(min, x));

export function nearest(rows, s) {
  let lo = 0, hi = rows.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (rows[mid].s < s) lo = mid + 1;
    else hi = mid;
  }
  return lo && s - rows[lo - 1].s <= rows[lo].s - s ? lo - 1 : lo;
}

export function patch(data, anchors) {
  return { version: 1, project: data.project, frame: data.frame, anchors };
}

function inRange(value, min, max, name) {
  if (!Number.isFinite(value) || value < min || value > max) {
    throw Error(name + " must be between " + min + " and " + max + " m.");
  }
}

// Recheck all anchors together on every edit. Never silently discard entries
// from a file for a different route, survey frame or version.
export function anchorsFrom(data, file) {
  if (file?.version !== 1 || file.project !== data.project ||
      file.frame !== data.frame || !Array.isArray(file.anchors)) {
    throw Error("Use a version 1 correction file for this route and survey frame.");
  }
  const { rows } = data;
  const result = file.anchors.map(a => {
    if (!sides.includes(a?.side)) throw Error("Choose the left or right edge.");
    inRange(a.s, rows[0].s, rows.at(-1).s, "Station");
    inRange(a.distance, 1.8, 5.8, "Edge distance");
    inRange(a.radius, 2, 50, "Radius");
    if (a.note !== undefined && typeof a.note !== "string") throw Error("Use a text note.");
    return { s: a.s, side: a.side, distance: a.distance, radius: a.radius, note: a.note ?? "" };
  }).sort((a, b) => a.s - b.s || sides.indexOf(a.side) - sides.indexOf(b.side));
  for (const side of sides) {
    let previous;
    for (const a of result.filter(item => item.side === side)) {
      const s = rows[nearest(rows, a.s)].s;
      if (previous && s - previous.s < Math.max(previous.radius, a.radius)) {
        throw Error("The " + side + " anchors at " + previous.s.toFixed(2) + " and " +
          s.toFixed(2) + " m must be at least the larger radius apart.");
      }
      previous = { s, radius: a.radius };
    }
  }
  const preview = previewEdges(rows, result);
  if (preview.some(pair => pair.some(v => !Number.isFinite(v) || v < 1.8-1e-9 || v > 5.8+1e-9))) {
    throw Error("The taper would move an edge outside the 1.8–5.8 m corridor.");
  }
  return result;
}

export function findAnchor(rows, anchors, row, side) {
  return anchors.find(a => a.side === side && nearest(rows, a.s) === row);
}

// Start with the uncorrected edge even when reopening an already rebuilt
// survey. Cosine tapers can overlap between neighbouring anchor centres.
export function previewEdges(rows, anchors) {
  const preview = rows.map(row => row.auto.slice());
  for (const anchor of anchors) {
    const index = nearest(rows, anchor.s);
    const side = sides.indexOf(anchor.side);
    const delta = anchor.distance - rows[index].auto[side];
    const centre = rows[index].s;
    const first = nearest(rows, centre - anchor.radius);
    for (let i = first; i < rows.length && rows[i].s < centre + anchor.radius; i++) {
      const ratio = Math.abs(rows[i].s - centre) / anchor.radius;
      if (ratio < 1) preview[i][side] += delta * (1 + Math.cos(Math.PI * ratio)) / 2;
    }
  }
  return preview;
}

export const elevation = (row, y) => row.bank * y + row.crown * y * y;
export const shoulder = (row, side) => {
  const edge = row.pavement[side], stripe = row.line[side];
  return Number.isFinite(edge) && Number.isFinite(stripe) && edge >= stripe
    ? edge - stripe : null;
};

export function reviewAt(runs, s, preferred = -1) {
  const contains = r => r && r.start <= s && s <= r.end;
  return contains(runs[preferred]) ? preferred : runs.findIndex(contains);
}

export function filterRuns(data, reason = "") {
  return data.runs.filter(r => !reason || r.reason === reason)
    .sort((a, b) => a.start - b.start || a.end - b.end);
}

export function nextReview(runs, s, direction, current) {
  if (!runs.length) return -1;
  if (current >= 0) return (current + direction + runs.length) % runs.length;
  if (direction === 1) return Math.max(0, runs.findIndex(r => r.start > s));
  const i = runs.findLastIndex(r => r.end < s);
  return i < 0 ? runs.length - 1 : i;
}
