"""Spend the preview canopy budget on crowns with an open projection.

The dense and pruned passes are mutually exclusive. No visibility estimate
here can override a civil, contact, summit or lake veto.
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
from integrations import growth_hills_focus as focus
from integrations import growth_hills_gaps as gaps
from integrations import growth_hills_views as views
from scripts.ground_survey import require
from touge.project import sha

CLOSE = "1eb7d7649359fe1570c1b3d2068edc5cd2d35fe8b7ceb6a9b6b104f06a1d9e2b"
V4 = Path(".work/skyline/growth-audit/v4")
CONTROL = "bc5f8d01febf2eeaec73cd36943a3d5f7f306342e2004fe8f18379d6399b6f99"
BOUNDS = "6ea799e651b6d03024597dc7b25a69cfffacc4b3f71fa5c879299deb8ce68b14"
PRUNED = "6e35519fbc12ac066b8025fad54a4be080dce78cd688f69d18cde5f35914c659"
SOUTH = "c14922142935c4859daeabea94bc48810996c9e0248c8f9904d09b82e1202ec3"
FAR = "125286df8e702c9a4fd01a13985582f04aa454e8286a130392e47c17436fb63f"

PROJECT = (
    gaps.SCENE
    + r"""
const result=points.map(()=>[0,0,0,0,0,0,0]);
const sample=[...stations];
for(let m=0;m<=13596;m+=24)sample.push(["forward",m,0,-3]);
const testing=blocks.filter(([name])=>name!=="touge_lake");
const lake=blocks.find(([name])=>name==="touge_lake")[1];
testing.sort(([a],[b])=> +(b==="ground"||b==="touge_vista") - +(a==="ground"||a==="touge_vista"));
for(const [i,[label,m,yaw,pitch]] of sample.entries()){
 const {eye,forward,right,up,tx,ty}=viewpoint(drive,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
 const fixed=i<stations.length;
 for(let j=0;j<points.length;j++){
  const [x,y,z,height,radius,reach]=points[j],r=result[j];
  const dx=x-eye[0],dy=y-eye[1],dz=z+.83*height-eye[2];
  const d2=dx*dx+dy*dy+dz*dz;
  if(d2>reach*reach)continue;
  const dot=t=>dx*t[0]+dy*t[1]+dz*t[2];
  const f=dot(forward);
  if(f<=0||Math.abs(dot(right))>tx*f+radius||Math.abs(dot(up))>ty*f+height)continue;
  const depth=Math.sqrt(d2),dir=[dx/depth,dy/depth,dz/depth];
  if(!fixed&&r[0]>=4&&r[2]===1&&points[j][6]!==1)continue;
  if(testing.some(([,hit])=>hit(eye,dir,depth)<depth))continue;
  if(fixed)r[1]|=1<<i;
  else r[0]++;
  if(depth<360)r[2]=1;
  r[3]=Math.max(r[3],height*374/depth);
  if(points[j][6]!==1)continue;
  let far=45000;
  for(const [,hit] of testing)far=hit(eye,dir,far);
  if(lake(eye,dir,far)<far)r[4]=1;
  if(far===45000)r[5]++;
  if(far>depth+80)r[6]++;
 }
}
process.stdout.write(Buffer.from(new Float64Array(result.flat()).buffer));
"""
)


def project(rows, far=False):
    points = [
        [
            r[2],
            -r[4],
            r[3] - g.ORIGIN[2],
            r[13],
            r[12],
            920 if r[14] == "tree" else 190,
            int(far),
        ]
        for r in rows
    ]
    _, _, _, drive, _, _ = g.ar.bind()
    doc = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "control": gaps.review.POSES,
        "points": points,
    }
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", PROJECT],
        input=json.dumps(doc, allow_nan=False).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    a = np.frombuffer(raw, "<f8").reshape(len(rows), 7)
    require(np.isfinite(a).all(), "Invalid projection")
    return a


def pruned(rows, counts):
    """Preserve all fixed sighted stems, moving groups and their nearest companions."""
    freq, named, close, pixels = counts[:, :4].T
    primary = (named > 0) | ((freq >= 2) & ((pixels >= 7) | (close > 0)))
    xy = np.asarray([[r[2], r[4]] for r in rows])
    require(primary.any(), "No visible crowns")
    near = cKDTree(xy[primary]).query(xy, distance_upper_bound=7.0)[0]
    keep = primary | ((freq > 0) & np.isfinite(near))
    return keep


def parent():
    file = g.ROOT / "close/balanced.jsonl"
    require(sha(file) == CLOSE, "Changed parent density")
    with file.open(encoding="utf8") as src:
        return list(map(json.loads, src))


def save(dest, rows, data):
    require(rows, "No eligible crowns")
    raw = b"".join(
        (json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n").encode()
        for r in rows
    )
    assets = h.f.inventory()
    result = {
        "instances": len(rows),
        "trees": sum(r[14] == "tree" for r in rows),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "all_lod0": sum(assets[r[1]]["lods"][0]["triangles"] for r in rows),
        "all_last_lod": sum(assets[r[1]]["lods"][-1]["triangles"] for r in rows),
        **data,
    }
    with (dest / "balanced.jsonl").open("xb") as stream:
        stream.write(raw)
    with (dest / "report.json").open("x", encoding="utf8") as stream:
        json.dump(result, stream, allow_nan=False, indent=2)
    print(result, flush=True)


def run(dest):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "New private folder required",
    )
    rows = parent()
    counts = project(rows)
    keep = pruned(rows, counts)
    require(keep.sum() < len(rows), "No projection savings")
    dest.mkdir(parents=True)
    with (dest / "projection.npy").open("xb") as stream:
        np.save(stream, counts, allow_pickle=False)
    save(
        dest,
        [row for row, ok in zip(rows, keep, strict=True) if ok],
        {
            "subset_of": CLOSE,
            "poses": 17,
            "step_m": 24,
            "measured": int((counts[:, 1] > 0).sum()),
        },
    )


def fringe(counts):
    freq, named, _, pixels, lake, sky, relief = counts.T
    return (
        (lake == 0)
        & (pixels >= 6)
        & ((named > 0) | ((freq >= 3) & (relief >= 2) & (sky > 0)))
    )


def edge(dest, d):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "New private folder required",
    )
    # Ensure the two optional additions can coexist without overlap.
    d = h.subset(d, extra.parent_gap(d, parent()))
    counts = project(h.records(d), far=True)
    eligible = fringe(counts)
    print("edge projection", int(eligible.sum()), flush=True)
    counts = counts[eligible]
    d = h.subset(d, eligible)
    denied, _ = views.cylinders(
        views.water(g.ROOT), d["xy"], d["base"], d["cap"], d["radius"] + 0.25
    )
    counts = counts[~denied]
    d = h.subset(d, ~denied)
    priority = (
        h.priority(d)
        + 0.32 * (counts[:, 5] > 0)
        + 0.42 * (counts[:, 1] > 0)
        + 0.15 * np.clip(counts[:, 3] / 15, 0, 1)
    )
    ids = h.thin(
        d["xy"],
        d["radius"],
        np.argsort(-priority, kind="stable"),
        d["tree"],
        d["guide"],
    )
    xy = d["xy"][ids]
    patch = cKDTree(xy).query_ball_point(xy, 16.0, return_length=True) >= 2
    chosen = ids[patch]
    require(0 < len(chosen) <= 500, "Review far visibility budget")
    rows = h.records(h.subset(d, chosen))
    views_ok = extra.check(rows, g.ROOT)
    dest.mkdir(parents=True)
    with (dest / "projection.npy").open("xb") as stream:
        np.save(stream, counts[chosen], allow_pickle=False)
    save(
        dest,
        rows,
        {
            "close": CLOSE,
            "views": views_ok,
            "eligible": int(eligible.sum()),
            "water_holds": int(denied.sum()),
            "sky": int((counts[chosen, 5] > 0).sum()),
        },
    )


def distant(dest):
    data, _ = h.prepare(g.ROOT / "strata", focus="sky")
    edge(dest, h.subset(data, focus.available(data, focus.read_v3())))


def previous(file, pin):
    path = g.ROOT / file / "balanced.jsonl"
    require(sha(path) == pin, "Changed preview")
    with path.open(encoding="utf8") as src:
        return list(map(json.loads, src))


def clearance(rows, other):
    xy, radius, *_ = extra.positions(rows)
    shortest = cKDTree(xy).query(
        other[:, :2], distance_upper_bound=radius.max() + other[:, 4].max() + 0.5
    )[0]
    nearby = other[np.isfinite(shortest)]
    return h.clear_old(xy, radius - 0.25, nearby[:, :2], nearby[:, 4])


def compact(dest):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Fresh private folder required",
    )
    manifest = g.ar.pinned(V4 / "plants.json", CONTROL)
    require(sha(V4 / "bounds.bin") == BOUNDS, "Changed V4 discs")
    discs = np.memmap(
        V4 / "bounds.bin", dtype="<f8", mode="r", shape=(manifest["roots"], 5)
    )
    sources = manifest["files"]
    require(
        [p["sha256"] for p in sources[4:7]]
        == [extra.BASE_PIN, extra.EXTRA_PIN, focus.WING_PIN],
        "Different hill partition",
    )
    start = sum(p["count"] for p in sources[:4])
    # The first four groups are unchanged from V3. Recheck them too.
    rest = np.vstack((discs[:start], discs[start + 34940 :]))
    far = previous("far", FAR)
    south = previous("south", SOUTH)
    rows = previous("pruned", PRUNED)
    require(clearance(far + south, rest).all(), "End patch too near the new carpet")
    xy, r, b, t = extra.positions(far + south)
    keep = clearance(rows, rest) & clearance(rows, np.c_[xy, b, t, r])
    retained = [x for x, k in zip(rows, keep, strict=True) if k]
    combined = focus.parents() + retained + far + south
    require(len({row[0] for row in combined}) == len(combined), "Repeated compact ID")
    dest.mkdir(parents=True)
    save(
        dest,
        retained,
        {
            "control": CONTROL,
            "bounds": BOUNDS,
            "subset_of": PRUNED,
            "removed": int((~keep).sum()),
            "combined": len(combined),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--far", action="store_true")
    variants.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    (distant if args.far else compact if args.compact else run)(args.out)
