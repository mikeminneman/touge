"""Build or replay a private V9 shoulder material sidecar. Never edit a stage."""

import argparse
import hashlib
import json
import zlib

import numpy as np
import shapely as sh

from integrations import sky_shoulder_blend as blend
from integrations import sky_shoulder_survey as survey
from touge.acr import _require
from touge.project import sha

src = survey.src
HOME = survey.HOME
SUPPORT = "1d24a7d061f571b26dabda836c551c897113f07177c7b00eaeae20de21ffba2d"
LAYOUT = np.dtype([("xyz", "<f4", 3), ("shares", "u1", 4)])


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(doc):
    return (json.dumps(doc, allow_nan=False, separators=(",", ":")) + "\n").encode()


def data(remeasure=False):
    file = HOME / "support.npz"
    if remeasure:
        measured = survey.measure()
        if not file.exists():
            HOME.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as out:
                np.savez_compressed(out, **measured)
    _require(sha(file) == SUPPORT, "Changed shoulder observations")
    with np.load(file) as f:
        d = dict(f)
    if remeasure:
        _require(
            measured.keys() == d.keys()
            and all(np.array_equal(d[k], measured[k]) for k in d),
            "Survey replay mismatch",
        )
    return d


def records(xyz, codes):
    used = codes.any(1)
    out = np.empty(int(used.sum()), LAYOUT)
    out["xyz"] = xyz[used]
    out["shares"] = codes[used]
    _require(
        np.isfinite(out["xyz"]).all()
        and (out["shares"][:, 2] >= 5).all()
        and len(np.unique(out["xyz"], axis=0)) == len(out),
        "Conflicting sidecar owners",
    )
    return out.tobytes()


def check_edge(verge, edge):
    """A shared edge is expected. A positive-area incursion is a different case."""
    a, b = sh.polygons(verge), sh.polygons(edge)
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    _require(
        not (sh.area(sh.intersection(a[i], b[j])) > 0).any(),
        "Shoulder crosses displayed asphalt",
    )


def receipts(index, d, result):
    """Bind the per-cell original and alternate slot bytes, including duplicate owners."""
    current, owners = survey.register(index)
    _require(
        all(np.array_equal(d[k], current[k]) for k in current), "Stale survey mesh"
    )
    sources = {c["id"]: c["file"] for c in index["terrain"]}
    counts = np.zeros(len(d["xyz"]), int)
    cells = []
    asphalt = []
    codes = result["codes"]
    for slot, key, v, triangles in survey.meshes(index):
        if slot == 11:
            asphalt.append(v["xyz"][triangles, :2])
        if slot != 12:
            continue
        rows = owners[key]
        mask = result["used"][rows]
        if not mask.any():
            continue
        _require(
            key not in survey.HELD and not v["bgra"].any(), "Held or populated slot"
        )
        np.add.at(counts, rows[mask], 1)
        copy = v.copy()
        copy["bgra"] = codes[rows]
        _require(
            np.array_equal(
                v.view("u1").reshape(-1, 28)[:, :24],
                copy.view("u1").reshape(-1, 28)[:, :24],
            )
            and np.array_equal(v[~mask], copy[~mask]),
            "Changed non-material byte",
        )
        cells.append(
            {
                "id": key,
                "source": sources[key],
                "count": int(mask.sum()),
                "original": zlib.crc32(v.tobytes()),
                "updated": zlib.crc32(copy.tobytes()),
            }
        )
    _require(np.array_equal(counts > 0, result["used"]), "Missing sidecar row")
    check_edge(d["xyz"][d["faces"][result["touched"]], :2], np.vstack(asphalt))
    return cells


def audit(d, result):
    used, codes = result["used"], result["codes"]
    seam, length = result["seam"], result["length"]
    exact = (codes[seam] == survey.RIM).all((1, 2))
    some = used[seam].any(1)
    xy = d["xyz"][d["faces"], :2].astype(float)
    area = abs(np.linalg.det(xy[:, 1:] - xy[:, :1])) / 2
    touched = result["touched"]
    timed, left = d["timed"], d["left"]
    # Use a single owner per edge or triangle, even through 50 m bin splits.
    bins = np.where(left, 1, -1) * (1 + np.floor((timed + 300) / 50).astype(int))
    bin_rows = []
    for b in np.unique(bins):
        take = bins == b
        on = take & used
        edges = take[seam[:, 0]]
        bin_rows.append(
            {
                "m": (int(abs(b)) - 1) * 50 - 300,
                "side": "L" if b > 0 else "R",
                "vertices": int(take.sum()),
                "changed": int(on.sum()),
                "shared_m": round(float(length[edges].sum()), 3),
                "exact_m": round(float(length[edges & exact].sum()), 3),
                "feather_m": round(float(length[edges & some & ~exact].sum()), 3),
                "held": {k: int((take & ~f).sum()) for k, f in result["flags"].items()},
            }
        )
    # Byte distance is not an estimate of the displayed colour change.
    delta = abs(codes[seam].astype(float) - survey.RIM)[:, :, [0, 1, 3]].mean((1, 2))
    near = (timed >= 8968) & (timed < 8980) & ~left
    return {
        "observations": SUPPORT,
        "class2": survey.sites.EVIDENCE,
        "image_set": survey.ORTHO,
        "civil": src.gl.MANIFEST,
        "reserves": survey.route.RESERVES,
        "held_cells": survey.HELD,
        "flags": "All existing holds, warnings, planting limits, roots and collision unchanged.",
        "interpretation": "Shared material mix is procedural. Aerial and class 2 cannot identify shoulder composition.",
        "before": [0] * 4,
        "adjoining": survey.RIM.tolist(),
        "vertices": len(used),
        "changed": int(used.sum()),
        "triangles": len(area),
        "touched": int(touched.sum()),
        "affected_plan_m2": float(area[touched].sum()),
        "degenerate_held": int((area < 1e-8).sum()),
        "overlap_protected": int((result["blocked"] & touched).sum()),
        "face_contacts": json.loads(d["contacts"].item()),
        "reserve_faces": int(d["reserve"].sum()),
        "measured_joins": len(seam),
        "shared_m": float(length.sum()),
        "matched_m": float(length[exact].sum()),
        "feathered_m": float(length[some & ~exact].sum()),
        "held_m": float(length[~some].sum()),
        "edge_mean_rga_gap": [89, float(np.average(delta, weights=length))],
        "gap_affected_only": [89, float(np.average(delta[some], weights=length[some]))],
        "right_8968_8980": {
            "vertices": int(near.sum()),
            "changed": int(used[near].sum()),
            "min_blend": float(result["fade"][near].min()),
        },
        "bins": bin_rows,
    }


def generate(d, index):
    r = blend.solve(d)
    raw = records(d["xyz"], r["codes"])
    packed = zlib.compress(raw, level=9)
    name = digest(packed) + ".bin"
    cells = receipts(index, d, r)
    report = encode(audit(d, r))
    manifest = {
        "version": 1,
        "control": index["id"],
        "mesh": index["mesh"],
        "frame": index["frame"],
        "parent": src.FILES["index.json"],
        "origin": index["origin"],
        "cell": index["cell"],
        "vertexStride": 28,
        "stride": LAYOUT.itemsize,
        "slot": 12,
        "count": len(raw) // LAYOUT.itemsize,
        "rows": sum(c["count"] for c in cells),
        "packet": {
            "file": name,
            "size": len(raw),
            "bytes": len(packed),
            "compressed": True,
        },
        "crc32": zlib.crc32(raw),
        "audit_sha256": digest(report),
        "cells": cells,
    }
    return {name: packed, "audit.json": report, "index.json": encode(manifest)}


def run(verify=False, remeasure=False):
    out = generate(data(remeasure), src.registered()[0])
    for file, raw in out.items():
        path = HOME / file
        if verify or path.exists():
            _require(path.read_bytes() == raw, "Shoulder replay differs at " + file)
        else:
            with path.open("xb") as f:
                f.write(raw)
        print(file, digest(raw), len(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--remeasure", action="store_true")
    args = cli.parse_args()
    run(args.verify, args.remeasure)
