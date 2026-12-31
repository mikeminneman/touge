"""Optional camera-tested patches on top of the three hillside deltas.

The named angles are a shortlist for spending the budget. The sightline and
registration tests remain independent of that shortlist.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills as h
from integrations import growth_hills_data as g
from integrations import growth_hills_extra as extra
from integrations import growth_hills_field as f
from integrations import growth_hills_gaps as gaps
from integrations import growth_hills_views as views
from scripts.ground_survey import require
from touge.project import sha

WING_PIN = "b9deda3993a490d32b4ba41e0d3e2a7eee17c14a112eff66bbaca400560b48ca"
V3 = Path(".work/skyline/growth-audit/v3/bounds.bin")
V3_PIN = "4adfba965529d8cfcaFB2A8B6EFACF50211F60F5C49AE5216AD400E13556F802".lower()

# Test two more poses on either side. The fixed view must see the stem
# at 80% of its height. The moving probes can veto a water background.
TRACE = (
    gaps.SCENE
    + r"""
const rows=[];
for(const [i,[label,m,yaw,pitch]] of stations.entries()){
 for(const delta of [0,-16,16]){
  if(m+delta<0||m+delta>13596.883177446)continue;
  const {eye,forward,right,up,tx,ty}=viewpoint(drive,{m:m+delta,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
  for(const [id,[x,y,z,h,reach]] of points.entries()){
   const q=[x-eye[0],y-eye[1],z+h*.80-eye[2]];
   const along=q[0]*forward[0]+q[1]*forward[1]+q[2]*forward[2];
   if(along<=0||along>reach)continue;
   const dot=t=>q[0]*t[0]+q[1]*t[1]+q[2]*t[2];
   const u=dot(right)/(tx*along),v=dot(up)/(ty*along);
   if(Math.max(Math.abs(u),Math.abs(v))>=.996)continue;
   const d=Math.hypot(...q);
   if(d>reach)continue;
   let depth=45000,layer="";
   const ray=q.map(a=>a/d);
   for(const [name,hit] of blocks){
    const t=hit(eye,ray,depth);
    if(t<depth){depth=t;layer=name;}
    if(depth<=d)break;
   }
   if(depth>d)rows.push(id,i,delta,d,depth,u,v,layer==="touge_lake"?-1:layer===""?1:0,...eye);
  }
 }
}
process.stdout.write(Buffer.from(new Float64Array(rows).buffer));
"""
)


def read_v3():
    require(sha(V3) == V3_PIN, "Different aggregate planting control")
    return np.memmap(V3, dtype="<f8", mode="r", shape=(688310, 5))


def parents():
    rows = extra.read_parent()
    for folder, pin in (("extra", extra.EXTRA_PIN), ("wings", WING_PIN)):
        file = g.ROOT / folder / "balanced.jsonl"
        require(sha(file) == pin, "Changed lower hillside tier")
        with file.open(encoding="utf8") as stream:
            rows.extend(json.loads(row) for row in stream)
    return rows


def trace(d):
    _, _, _, drive, _, _ = g.ar.bind()
    reach = np.where(d["tree"], 650.0, 140.0)
    points = np.c_[d["xy"], d["z"] - d["sink"], d["above"], reach]
    doc = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "control": gaps.review.POSES,
        "points": points.tolist(),
    }
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", TRACE],
        input=json.dumps(doc, allow_nan=False).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    return np.frombuffer(raw, "<f8").reshape(-1, 11)


def available(d, other):
    # All 688,310 audited additions, including earlier hill layers and the
    # lead's latest skirts. Still check the three pinned parents independently.
    keep = h.clear_old(d["xy"], d["radius"], other[:, :2], other[:, 4])
    return keep & extra.parent_gap(d, parents())


def survey(focus):
    d, counts = h.prepare(g.ROOT / "strata", focus=focus)
    return eligible(d, counts)


def eligible(d, counts):
    d = h.subset(d, available(d, read_v3()))
    counts["prior_clear"] = len(d["xy"])
    hits = trace(d)
    print("visible points", len(hits), flush=True)
    return d, counts, hits


def projected(d, hits, screen):
    """Count a crown centre through the old scene. Keep all water vetoes."""
    visible = hits[:, 2] == 0
    veto = np.isin(hits[:, 0], hits[hits[:, 7] == -1, 0])
    p = hits[visible & ~veto]
    ids = p[:, 0].astype(int)
    if not len(ids):
        return p
    crowns = np.c_[d["xy"][ids], d["z"][ids] - d["sink"][ids] + 0.8 * d["above"][ids]]
    rays = np.stack((p[:, 8:], crowns), axis=1)
    blocked = views.cylinders(
        rays, screen[:, :2], screen[:, 2], screen[:, 3], screen[:, 4]
    )[1]
    return p[~blocked]


def screens():
    # Earlier crowns plus a conservative visibility estimate through the V3
    # vegetation taller than 70 cm. The exact water test uses separate rays.
    full = read_v3()
    old = np.asarray(g.ar.pinned(g.ar.B43 / "index.json", g.PREVIEW)["trees"])
    require(old.shape == (3433, 5), "Incomplete earlier canopy")
    trees = np.c_[old[:, :3], old[:, 2] + old[:, 3], old[:, 4]]
    tall = full[full[:, 3] - full[:, 2] > 0.7]
    tall[:, 2:4] -= g.ORIGIN[2]
    return np.vstack((trees, tall))


def choose(d, hits, counts):
    p = projected(d, hits, screens())
    ids = np.unique(p[:, 0].astype(int))
    counts["visible"] = len(ids)
    eligible = np.zeros(len(d["xy"]), bool)
    eligible[ids] = True
    denied, _ = views.cylinders(
        views.water(g.ROOT),
        d["xy"][ids],
        d["base"][ids],
        d["cap"][ids],
        d["radius"][ids] + 0.25,
    )
    eligible[ids[denied]] = False
    counts["water_holds"] = int(denied.sum())
    require(eligible.any(), "No qualified sites at the review poses")
    # Preference for a useful break in the outline, a repeat on the approach
    # or a clear gap to the background. Keep the supported natural clusters.
    priority = h.priority(d)
    nearby = np.bincount(hits[hits[:, 2] != 0, 0].astype(int), minlength=len(priority))
    contrast = np.zeros(len(priority))
    np.maximum.at(
        contrast, p[:, 0].astype(int), np.clip((p[:, 4] - p[:, 3]) / 90, 0.0, 1.0)
    )
    priority += 0.18 * contrast + 0.12 * np.minimum(nearby, 2)
    order = np.argsort(-priority, kind="stable")
    chosen = h.thin(d["xy"], d["radius"], order[eligible[order]], d["tree"], d["guide"])
    require(len(chosen) > 0, "Empty stand")
    # No isolated ornamental dots on the skyline. Count actual retained neighbours.
    spacing = 14.0 if d["tree"][chosen].all() else 5.5
    points = d["xy"][chosen]
    lengths = cKDTree(points).query_ball_point(points, spacing, return_length=True)
    chosen = chosen[lengths >= 2]
    require(len(chosen) > 0, "All sites isolated")
    report = []
    for i in np.unique(p[:, 1]):
        src = p[(p[:, 1] == i) & np.isin(p[:, 0], chosen)]
        if not len(src):
            continue
        which = hits[(hits[:, 1] == i) & np.isin(hits[:, 0], src[:, 0])]
        report.append(
            {
                "pose": int(i),
                "visible": len(src),
                "open_sky": int((src[:, 7] == 1).sum()),
                "at_minus16": int((which[:, 2] < 0).sum()),
                "at_plus16": int((which[:, 2] > 0).sum()),
                "pixel_extent_1920": [
                    round(x)
                    for x in 960 * (1 + np.array([src[:, 5].min(), src[:, 5].max()]))
                ],
                "distance": np.percentile(src[:, 3], [0, 50, 100]).round(2).tolist(),
            }
        )
    return h.subset(d, chosen), report


def save(dest, focus, d, counts, hits):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Fresh private output required",
    )
    data, poses = choose(d, hits, counts)
    rows = h.records(data)
    parent = parents()
    require(
        len({p[0] for p in parent + rows}) == len(parent) + len(rows),
        "Duplicated observed bin",
    )
    proof = extra.check(rows, g.ROOT)
    raw = b"".join(
        (json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n").encode()
        for row in rows
    )
    result = dict(
        h.detail(data, rows, f.inventory()),
        focus=focus,
        aggregate=V3_PIN,
        counts=counts,
        views=proof,
        cameras=poses,
        sha256=hashlib.sha256(raw).hexdigest(),
        bytes=len(raw),
    )
    require(len(rows) <= 200, "Revisit far cluster costs")
    dest.mkdir(parents=True)
    with (dest / "balanced.jsonl").open("xb") as stream:
        stream.write(raw)
    with (dest / "report.json").open("x", encoding="utf8") as stream:
        json.dump(result, stream, allow_nan=False, indent=2)
    print(focus, len(rows), result["sha256"], poses, flush=True)


def generate(focus, folder):
    dest = Path(folder).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Fresh private output required",
    )
    save(dest, focus, *survey(focus))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("focus", choices=("sky", "south"))
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.focus, args.out)
