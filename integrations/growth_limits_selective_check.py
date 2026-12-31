"""Compare the optional turf profile and original Detailed clearance caches."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import growth_limits as gl
from integrations import growth_limits_check as check
from integrations import growth_limits_selective as turf
from integrations import growth_limits_source as source
from touge.acr import _require
from touge.project import sha

CONTROL = turf.SITES.with_name("limits.npz")
PINS = {
    gl.VERSION: "6a2d284177f9322f9cc962c93785a33ece07f2a60e102d1b9a48daee55acc7e9",
    turf.VERSION: "8300e2e89c7b7fb5c60347fbccfabe614270a499e795d608d76d553061c9be27",
}


def read(path, version):
    _require(sha(path) == PINS[version], "Changed clearance cache")
    with np.load(path) as doc:
        _require(
            doc["version"].item() == version and doc["sites"].item() == turf.SITE_PIN,
            "Wrong site order or profile",
        )
        return gl.Clearance(**{k: doc[k] for k in gl.Clearance.__annotations__})


def compare(a, b):
    _require(np.array_equal(a.pavement_m, b.pavement_m), "Changed pavement")
    delta = b.hard_m - a.hard_m
    soft = b.soft_m - a.soft_m
    _require(
        (delta >= -1e-9).all() and (soft <= 1e-9).all(), "Unexpected clearance change"
    )
    _require(
        np.isin(a.hard_reason[delta > 1e-9], ["turnout", "lot_reserve"]).all(),
        "Released physical footprint",
    )
    _require((b.soft_reason[soft < -1e-9] == "median").all(), "Unexpected soft mask")
    return (delta > 1e-9) | (soft < -1e-9)


def verify(control=CONTROL, lawns=turf.ROOT / "limits.npz"):
    _require(sha(turf.SITES) == turf.SITE_PIN, "Wrong growth sites")
    with np.load(turf.SITES) as data:
        xy, obs, res = data["xy"], data["obs"], data["residual"]
    a, b = read(control, gl.VERSION), read(lawns, turf.VERSION)
    affected = compare(a, b)
    model, changed, windows = turf.profile()
    receipt = {
        "sites": len(xy),
        "area_m2": changed.area,
        "affected_distances": int(affected.sum()),
        "tests": [],
    }
    doc = source.registered(gl.ROOT / "manifest.json", gl.MANIFEST)
    receipt["events"] = check.events(model, gl.ROOT, doc)
    for r, h in [
        (0, 0.12),
        (0.12, 0.12),
        (0.165, 0.12),
        (0.18, 0.12),
        (0.23, 0.18),
        (0.18, 0.19),
        (0.24, 0.42),
        (0.35, 0.85),
        (0.80, 2),
    ]:
        before, after = a.allowed(r, h), b.allowed(r, h)
        gained, lost = after & ~before, before & ~after
        _require(
            not (lost if h <= gl.FLAT_M else gained).any(), "Unexpected planting change"
        )
        _require(
            np.array_equal(model.allowed(xy[affected], r, h), after[affected]),
            "Different direct and cached clearance",
        )
        receipt["tests"].append(
            {"r_m": r, "h_m": h, "gained": int(gained.sum()), "lost": int(lost.sum())}
        )
        if r == 0.165:
            # Neighbourhood evidence only. Trees and parked cars also give returns.
            supported = (obs[:, 1:3].max(1) >= 3) & (np.abs(res) <= 0.32)
            pts = sh.points(xy[gained])
            counts = {
                k: int(sh.covers(piece, pts).sum()) for k, piece in windows.items()
            }
            # A disallowed disc can touch a hold while its centre is outside.
            # The removed area must reproduce the former nearest hard distance.
            d = sh.distance(changed, pts)
            _require(
                sum(counts.values()) == gained.sum()
                and np.allclose(d, a.hard_m[gained], rtol=0, atol=1e-9),
                "Unexpected turf location",
            )
            receipt.update(
                windows=counts,
                outside_original_hold=int((d > 0).sum()),
                supported=int(supported[gained].sum()),
                minimum_pavement_m=b.pavement_m[gained].min(),
            )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", type=Path, default=CONTROL)
    parser.add_argument("--lawns", type=Path, default=turf.ROOT / "limits.npz")
    args = parser.parse_args()
    print(json.dumps(verify(args.control, args.lawns), indent=2, allow_nan=False))
