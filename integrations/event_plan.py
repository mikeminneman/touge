"""Register rally controls on the surveyed stage without changing its gameplay."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation

from integrations import event_assets as assets
from integrations import event_ground as ground
from touge.acr import _require
from touge.project import sha

SITES = ("start", "finish", "stop", "layby")
PLAN = Path("routes/skyline.events.json")
ROOT = ground.ROOT.parent / "rally-controls" / "reviewed-v2"


def _orient(yaw, slope):
    """Apply the measured ground normal in world space after the mesh heading."""
    up = np.array([-slope[0], 1.0, slope[1]])
    up /= np.linalg.norm(up)
    axis = np.cross([0.0, 1.0, 0.0], up)
    norm = np.linalg.norm(axis)
    tilt = Rotation.from_rotvec(
        axis * (math.atan2(norm, up[1]) / norm if norm else 0.0)
    )
    return tilt * Rotation.from_rotvec([0, yaw, 0])


def _position(surface, xy, key, rotation, human):
    """Seat upright people at the pivot, equipment at its support points."""
    x0, x1, y0, _, z0, z1 = assets.bounds(key)
    if human:
        x0, x1, z0, z1 = -0.13, 0.13, -0.055, 0.055
    if key == "security_car":
        # Wheel contact proxies, without assuming a suspension simulation.
        x0, x1, z0, z1 = -1.4, 1.4, -0.8, 0.8
    local = np.array([[x, y0, z] for x in (x0, x1) for z in (z0, z1)])
    rotated = rotation.apply(local)
    points = xy + rotated[:, [0, 2]] * [1, -1]
    elevation = surface.sample(points)
    _require(np.isfinite(elevation).all(), "Missing ground under " + key)
    basis = elevation - rotated[:, 1]
    y = float(basis.min() - 0.002)
    _require(
        np.ptp(basis) < (0.053 if human else 0.047),
        f"{key} ground varies by {np.ptp(basis):.3f} m",
    )
    return np.array([xy[0], y, -xy[1]]), float(np.ptp(basis))


def _entry(uid, key, position, rotation, outfit, skin):
    return {
        **assets.template(key, outfit=outfit, skin=skin),
        "id": uid,
        "transform": {
            "position": position.tolist(),
            "rotation": rotation.as_quat().tolist(),
            "scale": [1.0, 1.0, 1.0],
            "matrix": None,
        },
    }


def _site(g, window, serial, record):
    key, a, b, d, *extras = record
    if window == "layby":
        xy = np.array([a, b], dtype=float)
        bearing = d
    else:
        t = b + (0 if window == "start" else float(g.data["finish"]))
        xy, tangent, _ = g.pose(t, a, d)
        bearing = math.degrees(math.atan2(*tangent)) - extras.pop(0)
    yaw = assets.heading(key, bearing)
    human = key.partition("_")[0] in assets.PEOPLE
    uid = f"sky_{window}_{serial:02}_{key}"
    check = g.reference(key, xy, yaw, pad=0.115 if human else 0.025)
    _require(check["ok"], uid + " rejected: " + str(check["reasons"]))
    # A wider footprint can average out an abrupt rise at the pivot.
    contact = g.reference(key, xy, yaw)
    _require(contact["ok"], uid + " contact rejected: " + str(contact["reasons"]))
    check["contact_slope_deg"] = contact["ground"]["slope_deg"]
    rot = _orient(yaw, (0, 0) if human else check["ground"]["dz_denu"])
    pos, spread = _position(g.surface, xy, key, rot, human)
    rows = [_entry(uid, key, pos, rot, extras[0] if extras else "orange", serial % 4)]
    if key == "desk":
        # Both props inherit the fitted desk top, including the slope.
        top = assets.bounds("desk")[3]
        for child, x in (("radio", -0.4), ("laptop", 0.11)):
            loc = pos + rot.apply([x, top - assets.bounds(child)[2], -0.04])
            rows.append(_entry(uid + "_" + child, child, loc, rot, "orange", 0))
    length, width = check["size_m"][:2]
    footprint = ground._boxes(
        np.array([check["xy_m"]]), np.array([check["forward"]]), length, width
    )[0]
    shape = sh.Polygon(footprint)
    check.update(
        id=uid,
        window=window,
        bearing_deg=float(bearing % 360),
        person=human,
        placed_pivot=pos.tolist(),
        support_spread_m=spread,
        footprint=footprint.tolist(),
        attached=[r["id"] for r in rows[1:]],
    )
    return rows, check, shape


def _separation(occupied, shape, uid):
    for other, used in occupied.items():
        gap = shape.distance(used)
        _require(gap > 0.035, f"{uid} too close to {other} ({gap:.3f} m)")
    occupied[uid] = shape


def plan(spec):
    instances = []
    registered = []
    for window in SITES:
        g = ground.load(window)
        occupied = {}
        for serial, row in enumerate(spec[window]):
            records, check, shape = _site(g, window, serial, row)
            _separation(occupied, shape, check["id"])
            registered.append(check)
            instances.extend(records)
        _require(
            any(x["person"] and x["window"] == window for x in registered),
            "Staff missing from " + window,
        )
    return {"instances": instances, "count": len(instances)}, registered


def write():
    field, review = plan(json.loads(PLAN.read_bytes()))
    _require(
        sum(r["reference"] == "security_car" and r["window"] == "layby" for r in review)
        == 1,
        "Expected the one Lake View car",
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    print(
        len(field["instances"]),
        "stock references",
        sum(r["person"] for r in review),
        "people",
    )
    for name, doc in (
        ("events", field),
        ("survey", {"source": sha(PLAN), "placements": review}),
    ):
        p = ROOT / (name + ".json")
        data = (
            json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        ).encode()
        if p.exists():
            _require(p.read_bytes() == data, "Existing plan differs")
        else:
            with p.open("xb") as f:
                f.write(data)
        print(p.name, sha(p))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    write()
