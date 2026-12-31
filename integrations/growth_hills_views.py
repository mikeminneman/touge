"""Finite sightline tests in local ENU metres. No game or browser process."""

import hashlib
import itertools
import subprocess
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills_data as g
from scripts.ground_survey import require

# Reuse the existing CPU-only Build 43 ray generator. Export only clear
# segments, never copies of the meshes or vegetation.
_RAYS = """
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {camera,unpack} from "./site/stage-model.mjs";
import {sameScene,stripeAt} from "./site/pass.js";
import {trees} from "./site/stage-render.js";
import {groundCover} from "./site/cover-proxy.mjs";
import {occluder,samples} from "./scripts/lake_views.mjs";
const root="site/generated/projects/skyline/";
function checked(f,pin){
  const b=readFileSync(root+f);
  if(createHash("sha256").update(b).digest("hex")!==pin) throw Error(f);
  return b;
}
const scene=JSON.parse(checked("history/b43/index.json","33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"));
const ride=JSON.parse(checked("ride/index.json","2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51"));
if(!sameScene(ride,scene)) throw Error("Lake registration");
let lake, last=-Infinity, n=0;
const blockers=[], rays=[];
for(const spec of scene.meshes){
  const b=checked("history/b43/"+spec.file,spec.sha256);
  const mesh=unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),spec);
  if(spec.kind==="water") lake=samples(mesh,100);
  else blockers.push(occluder(mesh));
}
for(const m of [...trees(scene.trees),...groundCover(scene.cover)])
  if(m.faces.length)blockers.push(occluder(m));
function sample(s,yaw) {
  const {eye,forward,right,up}=camera(ride.path,s,{height:1.4,lateral:-1.45,yaw,pitch:-6});
  for(const t of lake) {
    const ray=t.map((v,i)=>v-eye[i]);
    if(yaw){
      const dot=b=>ray.reduce((sum,x,i)=>sum+x*b[i],0);
      const w=dot(forward)*Math.tan(81*Math.PI/360);
      if(Math.abs(dot(right))>w||Math.abs(dot(up))>w*9/16)continue;
    }
    if(!blockers.some(f=>f(eye,ray))) rays.push(...eye,...t);
  }
}
for(const [s] of ride.path) if(s>=last+9.9){last=s;n++;sample(s,0);}
if(n!==1346||lake.length!==718||rays.length!==30116*6)throw Error("Lake sweep changed");
for(const [guide,count] of [[11691,29],[13793,504]]){
  const before=rays.length;
  sample(stripeAt(ride.path,guide),-101);
  if(rays.length-before!==count*6) throw Error("Lake opening changed");
}
process.stdout.write(Buffer.from(new Float64Array(rays).buffer));
"""


def water(folder):
    cache = Path(folder) / "rays.bin"
    if cache.is_file():
        raw = cache.read_bytes()
    else:
        raw = subprocess.run(
            ["node", "--input-type=module", "-e", _RAYS],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
    rays = np.frombuffer(raw, "<f8").reshape(-1, 2, 3)
    require(
        len(rays) == 30649
        and np.isfinite(rays).all()
        and hashlib.sha256(raw).hexdigest()
        == "11f6708ef509509f8a73c6b316a312cff20a3e8452c0bfe7769192a9e9818abf",
        "Incomplete lake rays",
    )
    if not cache.is_file():
        with cache.open("xb") as f:
            f.write(raw)
    return rays


def cylinders(ends, xy, bottom, top, radius):
    """Every segment that can touch a vertical cylinder, including near-tangencies.

    Broad phase uses 3D spheres and a regular set of samples on each ray.
    Exact test clips the ray against the vertical slab before horizontal projection.
    """
    require(
        ends.ndim == 3
        and ends.shape[1:] == (2, 3)
        and np.isfinite(ends).all()
        and np.all(top > bottom)
        and np.all(radius > 0),
        "Invalid sightline extent",
    )
    blocked = np.zeros(len(ends), bool)
    hit = np.zeros(len(xy), bool)
    if not len(xy):
        return hit, blocked
    spheres = np.hypot(radius, (top - bottom) * 0.5)
    midpoint = np.c_[xy, (top + bottom) * 0.5]
    tree = cKDTree(midpoint)
    step = 18.0
    bound = spheres.max() + step * 0.5 + 1e-5
    d = ends[:, 1] - ends[:, 0]
    length = np.linalg.norm(d, axis=1)
    require((length > 0).all(), "Empty sightline")
    # Many ray samples lie far from anything plantable. Coarse clusters
    # exclude them before querying the complete set of roots.
    cells = np.unique(np.floor(midpoint / 40.0), axis=0) * 40 + 20
    rough = cKDTree(cells)
    for begin in range(0, len(d), 256):
        idx = np.arange(begin, min(begin + 256, len(d)))
        counts = np.ceil(length[idx] / step).astype(int)
        j = np.repeat(idx, counts)
        offset = np.arange(len(j)) - np.repeat(np.cumsum(counts) - counts, counts)
        q = ends[j, 0] + d[j] * ((offset + 0.5) / counts[j - begin])[:, None]
        keep = np.isfinite(rough.query(q, distance_upper_bound=bound + 35)[0])
        if not keep.any():
            continue
        q, j = q[keep], j[keep]
        rows = tree.query_ball_point(q, bound)
        i = np.concatenate(rows).astype(int)
        if not len(i):
            continue
        j = np.repeat(j, list(map(len, rows)))
        start = ends[j, 0]
        v = d[j]
        z = v[:, 2]
        flat = abs(z) < 1e-10
        safe = np.where(flat, 1.0, z)
        a = (bottom[i] - start[:, 2]) / safe
        b = (top[i] - start[:, 2]) / safe
        lower = np.maximum(0, np.where(flat, 0, np.minimum(a, b)))
        upper = np.minimum(1, np.where(flat, 1, np.maximum(a, b)))
        vertical = (lower <= upper) & (~flat | ((a <= 1e-9) & (b >= -1e-9)))
        delta = xy[i] - start[:, :2]
        t = (delta * v[:, :2]).sum(axis=1) / np.maximum(
            (v[:, :2] ** 2).sum(axis=1), 1e-18
        )
        offset = delta - v[:, :2] * np.clip(t, lower, upper)[:, None]
        valid = vertical & ((offset**2).sum(axis=1) <= (radius[i] + 1e-7) ** 2)
        hit[i[valid]] = True
        blocked[j[valid]] = True
    return hit, blocked


def summit(path, target, xy, bottom, top, radius, angle=5.0):
    """Protect the summit cone from every guide segment, not just selected frames.

    Each group of path segments is enclosed by one sphere of eye positions.
    Enlarge the half-angle by the maximum change of heading towards the summit.
    Each tree is bounded by its own sphere. Include both a straight ray and
    the angular drop to a curvature-adjusted target over the full distance.
    """
    require(
        0 < angle <= 10
        and len(path) >= 2
        and np.isfinite(path).all()
        and np.isfinite(target).all()
        and np.isfinite(xy).all()
        and (radius > 0).all()
        and np.all(top > bottom),
        "Invalid summit screen",
    )
    pts = path[:, 1:4] + [0, 0, 1.32]
    # Quantify the Earth curvature depression used in the original summit screen.
    # Overbound it as an extra angle at each eye.
    first = np.arange(0, len(pts) - 1, 36)
    groups = pts[(first[:, None] + np.arange(37)).clip(max=len(pts) - 1)]
    eye = groups.mean(axis=1)
    shift = np.max(np.linalg.norm(groups - eye[:, None], axis=2), axis=1) + np.hypot(
        2.6, 1.15
    )
    direction = target - eye
    d = np.linalg.norm(direction, axis=1)
    require(np.all(d > 2 * shift), "Target inside eye sweep")
    direction /= d[:, None]
    alpha = np.deg2rad(angle) + np.arcsin(shift / d) + np.arctan((d + shift) / 12742000)
    slope = np.tan(alpha)
    sec = 1 / np.cos(alpha)
    centres = np.c_[xy, (top + bottom) * 0.5]
    sphere = np.hypot(radius, (top - bottom) * 0.5)
    result = np.ones(len(xy), bool)
    # A whole 3D bin skips the expensive check only if its enclosing sphere
    # clears the expanded eye cones. This also bounds temporary memory.
    cells, refs = np.unique(np.floor(centres / 48), axis=0, return_inverse=True)
    refs = refs.reshape(-1)
    order = refs.argsort()
    limits = np.r_[0, np.cumsum(np.bincount(refs))]
    for i, cell in enumerate(cells):
        ids = order[limits[i] : limits[i + 1]]
        delta = cell * 48 + 24 - eye
        along = np.einsum("ij,ij->i", delta, direction)
        bound = shift + 42 + sphere[ids].max()
        side2 = np.einsum("ij,ij->i", delta, delta) - along**2
        close = (along >= -bound) & (side2 <= (along * slope + bound * sec) ** 2)
        if not close.any():
            continue
        a = direction[close]
        base = eye[close]
        for start in range(0, len(ids), 128):
            j = ids[start : start + 128]
            delta = centres[j, None, :] - base
            along = np.einsum("ijk,jk->ij", delta, a)
            bound = shift[close] + sphere[j, None]
            side2 = np.einsum("ijk,ijk->ij", delta, delta) - along**2
            hit = (along >= -bound) & (
                side2 <= (along * slope[close] + bound * sec[close]) ** 2
            )
            result[j] = ~hit.any(axis=1)
    return result


def eyes(path, replay, step=24):
    """Boxes around every continuous path segment and the 93 static replay eyes."""
    require(
        len(path) > 1
        and np.isfinite(path).all()
        and (np.diff(path[:, 0]) > 0).all()
        and replay.shape == (93, 3)
        and np.isfinite(replay).all(),
        "Incomplete guide/replay controls",
    )
    ids = np.arange(0, len(path) - 1, step)[:, None] + np.arange(step + 1)
    centres = path[ids.clip(max=len(path) - 1), 1:4] + [0, 0, 1.32]
    jitter = np.array([2.6, 2.6, 1.15])
    return (
        np.vstack((centres.min(1) - jitter, replay - 0.15)),
        np.vstack((centres.max(1) + jitter, replay + 0.15)),
    )


def frustum(xyz, radius, bottom, top, source, aim):
    """Reject boxes reachable by ANY ray joining ANY source to the upper target.

    Fuji is strictly west of these eyes. Clipping by east first gives an
    interval of all possible ray parameters at the cylinder's east limits.
    If any remaining coordinate separates, no ray can touch the plant.
    """
    lo, hi = source
    low, high = aim
    require(
        lo.shape == hi.shape
        and lo.shape[1] == 3
        and len(lo)
        and np.isfinite(lo).all()
        and np.isfinite(hi).all()
        and np.all(hi >= lo)
        and np.all(high >= low)
        and high[0] < lo[:, 0].min()
        and np.all(radius > 0)
        and np.all(top > bottom)
        and np.isfinite(xyz).all(),
        "Invalid or reversed projection",
    )

    def overlap(a, b, l, h):
        # Both min and max east decrease monotonically.
        first = np.maximum(0.0, (l[..., 0] - b[..., 0]) / (l[..., 0] - low[0]))
        last = np.minimum(1.0, (h[..., 0] - a[..., 0]) / (h[..., 0] - high[0]))
        keep = first <= last + 1e-9
        for k in (1, 2):
            u = low[k] - l[..., k]
            v = high[k] - h[..., k]
            keep &= l[..., k] + np.minimum(u * first, u * last) <= b[..., k] + 1e-7
            keep &= h[..., k] + np.maximum(v * first, v * last) >= a[..., k] - 1e-7
        return keep

    small = np.c_[xyz[:, :2] - radius[:, None], bottom]
    large = np.c_[xyz[:, :2] + radius[:, None], top]
    _, labels = np.unique(np.floor(small / 60), axis=0, return_inverse=True)
    labels = labels.ravel()
    order = labels.argsort()
    ends = np.r_[0, np.cumsum(np.bincount(labels))]
    result = np.ones(len(order), bool)
    for start, stop in itertools.pairwise(ends):
        j = order[start:stop]
        group = overlap(small[j].min(0), large[j].max(0), lo, hi)
        if not group.any():
            continue
        for at in range(0, len(j), 160):
            i = j[at : at + 160]
            result[i] = ~overlap(
                small[i, None], large[i, None], lo[group], hi[group]
            ).any(1)
    return result


def upper_guard(path, target, ir, vista):
    """Use the complete 4.201 high-relief triangle set and the official summit."""
    record = g.ar.pinned(
        ir / "replay/cameras.json",
        "25b0c7e9f0487bdff3bfe51fea92e6976c719ec819013fe0f81e1ad72c43bdf3",
    )
    cameras = np.array([r["position"] for r in record["cameras"]])
    replay = cameras[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, g.ORIGIN[2]]
    p, t = vista
    vertices = p[np.unique(t[(p[t, 2].max(1) + g.ORIGIN[2]) >= 3200])]
    require(
        len(vertices) > 5 and np.linalg.norm(p[p[:, 2].argmax()] - target) < 100,
        "Missing summit geometry",
    )
    protected = np.vstack((vertices, target))
    # Enclose whole faces, including their below-threshold corners. Extend
    # down by the largest Earth-curvature displacement across the drive.
    max_range = np.max(np.linalg.norm(path[:, 1:3] - target[:2], axis=1))
    radius = np.max(np.linalg.norm(protected[:, :2] - target[:2], axis=1))
    dz = (max_range + radius + 10) ** 2 / 12742000
    return eyes(path, replay), (protected.min(0) - [1, 1, dz + 1], protected.max(0) + 1)
