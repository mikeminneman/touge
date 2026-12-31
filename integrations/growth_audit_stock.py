"""Unknown leaf shapes. Intersect each transformed 3D stock model box instead.

A radial crown is an intentionally liberal proxy for reach. This second test
checks vertical separation and the orientation of the measured box. Preserve
both tests and the station addresses of every unknown or unreachable point.
"""

import csv
import itertools
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_source as src
from integrations.growth_audit_evidence import COVER, SURFACE
from touge.acr import _require
from touge.project import sha

LOW = tuple("acrmg_decor_" + k + "_01" for k in ("highgrass", "grasstall", "willow"))
OUTER = (32, 60, 100, 180, 320)
STEP = 5


def slabs(frame, model, tree):
    """Output ENU box centre, inverse axes, horizontal limits and tree flag."""
    centre = np.asarray(model["origin_m"])[[0, 2, 1]]
    radii = np.asarray(model["extent_m"])[[0, 2, 1]]
    basis = frame[:, 3:].reshape(-1, 3, 3)
    pivot = frame[:, :3] + np.einsum("i,bij->bj", centre, basis)
    spans = basis * radii[None, :, None]
    inv = np.linalg.inv(spans).transpose(0, 2, 1)
    halfwidth = np.abs(spans[:, :, :2]).sum(1)
    return np.column_stack(
        [pivot, inv.reshape(-1, 9), halfwidth, np.full(len(frame), int(tree))]
    )


def project(names, frame, assets, out):
    for key in sorted(set(names)):
        if key.startswith("acrmg_decor_"):
            slab = slabs(frame[names == key], assets[key], key not in LOW)
            slab.astype("<f4").tofile(out)


def registered():
    receipt = src.checked(*src.art_control.RECORDS[src.art_control.RELEASE][:2])
    stage = src.checked(
        Path(receipt["stage"]) / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    items = [
        r
        for r in stage["objects"]["instances"]
        if r["template"].startswith("acrmg_decor_")
    ]
    _require(len(items) == 4850, "Incomplete stock plants")
    poses = [i["transform"] for i in items]
    names = np.array([i["template"] for i in items])
    frame = src.transforms(
        [[*t["position"], *t["rotation"], *t["scale"]] for t in poses]
    )
    for key, match in (("trees", False), ("cover", True)):
        stamp = np.fromfile(src.SOURCE / (key + ".bin"), "<f4").reshape(-1, 5)
        centres = frame[np.isin(names, LOW) == match, :2]
        distance, ids = cKDTree(stamp[:, :2]).query(centres)
        _require(
            len(np.unique(ids)) == len(stamp) == len(centres)
            and distance.max() < 0.001,
            "Wrong legacy stock position",
        )
    assets = src.checked(src.WORK / "foliage-native/probe/bounds.json", src.BOUNDS)
    with (src.SOURCE / "stock.bin").open("wb") as out:
        project(names, frame, assets, out)
    # True edge normals, unchanged 5 m longitudinal samples. Transects can
    # overlap around tight bends. Keep these as addresses, never square metres.
    axis = np.load(src.SOURCE / "axis.npy")[::STEP]
    left, right = axis[:, 6:8], axis[:, 8:10]
    n = left - right
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    offsets = np.arange(OUTER[0] + 1, OUTER[-1], 2)
    p = n[:, None] * offsets[None, :, None]
    xy = np.stack([left[:, None] + p, right[:, None] - p], axis=1)
    xy.astype("<f4").tofile(src.SOURCE / "outer.bin")


def samples(cover, surface):
    """Permissive radius proxies, conservative box and actual low mask."""
    f = cover["flags"]
    active = (f & 512 != 0) | (f & 2 != 0)
    canopy = f & 1024 != 0
    known = surface["slot"] != 0
    return {
        "samples": np.ones_like(f),
        "no_ground": ~known,
        "high_ground": surface["grade"] >= np.tan(np.deg2rad(55)),
        "stock_low_box": f & 512 != 0,
        "stock_tree_box": canopy,
        "authored_mask": f & 2 != 0,
        "no_low_mask_or_box": ~active,
        "bare": ~(active | canopy),
        "bare_with_ground": known & ~(active | canopy),
        "canopy_only": canopy & ~active,
    }


def report(folder):
    axis = np.load(src.SOURCE / "axis.npy")[::STEP]
    shape = (len(axis), 2, (OUTER[-1] - OUTER[0]) // 2)
    ground = np.memmap(src.SOURCE / "outer-surface.bin", SURFACE, mode="r", shape=shape)
    file = folder / "outer-coverage.bin"
    _require(
        file.stat().st_size == np.prod(shape) * COVER.itemsize, "Missing hill samples"
    )
    cover = np.memmap(file, COVER, mode="r", shape=shape)
    if folder.name != "before":
        old = np.memmap(
            src.ROOT / "before/outer-coverage.bin", COVER, mode="r", shape=shape
        )
        _require(
            ((old["flags"] & ~cover["flags"]) == 0).all(),
            "Lost prior hillside coverage",
        )
    metrics = samples(cover, ground)
    output = {"register": sha(file), "counts": {}}
    with (folder / "outer.csv").open("w", encoding="utf8", newline="") as fd:
        writer = csv.writer(fd)
        writer.writerow(
            ("guide_m", "timed_m", "side", "edge_min_m", "edge_max_m", *metrics)
        )
        for side, label in enumerate(("left", "right")):
            result = output["counts"][label] = {}
            for a, b in itertools.pairwise(OUTER):
                key = np.s_[:, side, (a - OUTER[0]) // 2 : (b - OUTER[0]) // 2]
                values = {name: mask[key].sum(1) for name, mask in metrics.items()}
                result[f"{a}-{b}"] = {k: int(v.sum()) for k, v in values.items()}
                for i, row in enumerate(axis):
                    writer.writerow(
                        (
                            round(row[0], 3),
                            round(row[2], 3),
                            label,
                            a,
                            b,
                            *(v[i] for v in values.values()),
                        )
                    )
    return output


STOCK = r"""
record struct StockBox(P Centre,P Axis0,P Axis1,P Axis2,Q HalfWidth,float Tree);
static partial class Probe {
    static bool Slab(ref double lo,ref double hi,Q p,P axis) {
        double offset=axis.X*p.X+axis.Y*p.Y;
        if(Math.Abs(axis.Z)<1e-10)return Math.Abs(offset)<=1;
        double a=(-1-offset)/axis.Z,b=(1-offset)/axis.Z;
        lo=Math.Max(lo,Math.Min(a,b));hi=Math.Min(hi,Math.Max(a,b));
        return lo<=hi;
    }
    static void Boxes(string file){
        foreach(var t in Read<StockBox>(file)){
            Q c=Horiz(t.Centre),w=t.HalfWidth;
            for(int ix=Bin(c.X-w.X);ix<=Bin(c.X+w.X);ix++)
            for(int iy=Bin(c.Y-w.Y);iy<=Bin(c.Y+w.Y);iy++){
                if(!cells.TryGetValue((ix,iy),out var list))continue;
                foreach(int i in list){
                    if(ground[i].Surface==0)continue;
                    Q p=probe[i]-c;
                    if(Math.Abs(p.X)>w.X||Math.Abs(p.Y)>w.Y)continue;
                    double lo=ground[i].Z+.005-t.Centre.Z,hi=double.MaxValue;
                    if(!Slab(ref lo,ref hi,p,t.Axis0)||!Slab(ref lo,ref hi,p,t.Axis1)||
                       !Slab(ref lo,ref hi,p,t.Axis2))continue;
                    cover[i].Flags|=t.Tree>0?1024:512;
                }
            }
        }
    }
    static partial void Stock(){
        Boxes(Input+"/stock.bin");
        if(File.Exists(Work+"/stock.bin"))Boxes(Work+"/stock.bin");
    }
}
"""
