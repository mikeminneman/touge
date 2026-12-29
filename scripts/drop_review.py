"""Read-only comparison of a registered Skyline edge with two local LP strips."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from scripts import wheel_contact
from touge import project
from touge.acr import _require

GUIDE = 9947.6
SHEET = "08MF9150"
COLLISION = "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56"
ARC = "c9f3f6450f1ad05195b9c0f675eee6d708cc4975d5921754c342bdead7b4477e"
SOURCE = "9350474f36ce33aea88bf00edb7ce3051719eaf6239480a1fa8cac6677ffaa2e"
KNOTS = np.array([0, 0.12, 0.25, 0.45, 0.75, 1.05, 1.45])


def _read_zip(path, center):
    _require(project.sha(path) == SOURCE, "Different airborne source")
    samples = []
    with (
        zipfile.ZipFile(path) as archive,
        archive.open(SHEET + ".las") as stream,
        laspy.open(stream) as las,
    ):
        for p in las.chunk_iterator(400_000):
            x, y = np.asarray(p.x), np.asarray(p.y)
            take = (abs(x - center[0]) < 38) & (abs(y - center[1]) < 38)
            if take.any():
                samples.append(
                    np.column_stack(
                        [
                            a[take]
                            for a in (
                                x,
                                y,
                                np.asarray(p.z),
                                p.classification,
                                p.point_source_id,
                            )
                        ]
                    )
                )
    _require(bool(samples), "Survey misses this rim")
    return np.vstack(samples)


def _frame(grid, road):
    coords = np.array([road["s"], road["arc"]], dtype="<f8")
    _require(
        hashlib.sha256(coords.tobytes()).hexdigest() == ARC,
        "Changed guide to arc registration",
    )
    guide = np.interp(np.linspace(0, coords[1, -1], len(grid)), coords[1], coords[0])
    rows = abs(guide - GUIDE) < 63
    station = guide[rows]
    edge = grid[rows, 0]
    direction = edge[:, :2] - grid[rows, -1, :2]
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    tree = cKDTree(edge[:, :2])

    def at(s):
        return np.stack(
            [
                np.interp(s, station, col)
                for col in np.column_stack([edge, direction]).T
            ],
            axis=-1,
        )

    def local(xyz):
        # Forward, outward from the right pavement rim, and height above it.
        s = station[tree.query(xyz[:, :2])[1]]
        for _ in range(4):
            a = at(s)
            delta = xyz[:, :2] - a[:, :2]
            forward = (delta * a[:, 3:5][:, ::-1] * [-1, 1]).sum(1)
            s = np.interp(np.interp(s, *coords) + forward, *coords[::-1])
        a = at(s)
        d = ((xyz[:, :2] - a[:, :2]) * a[:, 3:5]).sum(1)
        return np.column_stack([s, d, xyz[:, 2] - a[:, 2]])

    return at(GUIDE), local


def _controls(coords, classification):
    s, d = coords[:, :2].T
    return (classification == 2) & (abs(s - GUIDE) < 15) & (d < -0.9) & (d > -18)


def _translation(a, b):
    """Fit a translation to the other flight's small planar neighborhoods."""
    _require(min(len(a), len(b)) >= 100, "Insufficient alignment controls")
    tree = cKDTree(b)
    shift = np.zeros(3)
    for _ in range(5):
        dist, ix = tree.query(a + shift, k=12)
        mean = b[ix].mean(1)
        dx = b[ix] - mean[:, None, :]
        eigen, vectors = np.linalg.eigh(dx.transpose(0, 2, 1) @ dx / 12)
        ok = (dist[:, -1] < 0.8) & (eigen[:, 0] < 0.025**2) & (eigen[:, 1] > 0.005)
        n = vectors[ok, :, 0]
        _require(len(n) >= 100 and np.linalg.cond(n) < 40, "Unconstrained alignment")
        delta = a[ok] - mean[ok]

        def residual(t, delta=delta, n=n):
            return ((delta + t) * n).sum(1)

        fit = least_squares(
            residual, shift, jac=lambda _, n=n: n.copy(), loss="soft_l1", f_scale=0.015
        )
        _require(
            fit.success and np.linalg.norm(fit.x) < 0.20, "Unstable strip registration"
        )
        shift = fit.x
    return shift


def _profile(coords):
    s, d, h = coords.T
    m = (abs(s - GUIDE) <= 1.25) & (d >= 0.001) & (d < 1.45)
    d, h = d[m], h[m]
    _require(
        sum(d <= 0.25) >= 3
        and sum((d > 0.25) & (d <= 0.75)) >= 3
        and sum(d > 0.75) >= 4
        and np.median(h[d > 0.75]) < -0.50,
        "Unsupported ground profile",
    )

    def heights(slopes):
        return -np.r_[0, np.cumsum(slopes * np.diff(KNOTS))]

    fit = least_squares(
        lambda x: np.interp(d, KNOTS, heights(x)) - h,
        [0.3, 0.5, 1.2, 2.4, 2.6, 3],
        bounds=(0, 7),
        loss="soft_l1",
        f_scale=0.06,
    )
    z = heights(fit.x)
    _require(fit.success and z[-1] < -0.1, "Unsupported break estimate")
    return {
        "ground_points": len(d),
        "fall10_m": float(np.interp(0.10, -z, KNOTS)),
        "z_at_15cm_m": float(np.interp(0.15, KNOTS, z)),
        "heights_m": z.tolist(),
    }


def _collision(tri, frame):
    origin, n = frame[:3], frame[3:]
    # Sample every millimetre, without adding the wheel/contact offset.
    d = np.arange(1, 451) * 0.001
    xy = origin[:2] + d[:, None] * n
    polygons = sh.polygons(tri[:, :, :2])
    i, j = sh.STRtree(polygons).query(sh.points(xy), predicate="intersects")
    _require(len(np.unique(i)) == len(xy), "Missing collision support")
    a, b, c = tri[j].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    _require((abs(normals[:, 2]) > 1e-10).all(), "Vertical collision face")
    values = (
        a[:, 2]
        - (normals[:, :2] * (xy[i] - a[:, :2])).sum(1) / normals[:, 2]
        - origin[2]
    )
    z = np.empty(len(xy))
    z[i] = values
    _require(np.max(abs(z[i] - values)) < 1e-5, "Ambiguous collision support")
    fall = d[z <= -0.10]
    _require(len(fall) > 0, "No 10 cm drop here")
    return {
        "fall10_m": float(fall[0]),
        "z_at_15cm_m": float(z[149]),
        "profile_cm": [0, *np.round(100 * z[9:300:10], 3).tolist()],
    }


def review(stage_dir, data=Path("data")):
    _require(
        project.sha(stage_dir / "collision.glb") == COLLISION, "Unreviewed collision"
    )
    meta = json.loads((stage_dir / "stage.json").read_bytes())
    _require(
        meta["id"] == "skyline" and meta["coordinates"]["origin"]["crs"] == "EPSG:6676",
        "Different stage frame",
    )
    grid, cases, digest = wheel_contact._stage(
        stage_dir, 49646, 49725, "right", None, 3
    )
    _require(digest == COLLISION, "Changed collision")
    with np.load(data / "processed/skyline/road.npz") as road:
        frame, local = _frame(grid, road)
    _require(
        np.linalg.norm(frame[:3] - [44295.1619, -88642.3804, 987.13759]) < 0.001,
        "Stale rim",
    )
    cloud = _read_zip(data / "raw/2019/LP/Ground/08/MF/91/08MF9150.zip", frame)
    coords = local(cloud)
    controls = _controls(coords, cloud[:, 3])
    a, b = [cloud[controls & (cloud[:, 4] == flight), :3] for flight in (58, 59)]
    forward, reverse = _translation(a, b), _translation(b, a)
    _require(np.linalg.norm(forward + reverse) < 0.025, "Inconsistent control fits")
    delta = (forward - reverse) / 2
    n = frame[3:]
    s, d, h = coords.T
    view = (s >= 9939) & (s < 9949) & (d >= -0.35) & (d < 1.8)
    ground = (cloud[:, 3] == 2) & (abs(s - GUIDE) < 2) & (d > -0.3) & (d < 1.75)
    profiles = {}
    for name, fraction in (
        ("original", None),
        ("midpoint", 0.5),
        ("to_58", 0),
        ("to_59", 1),
    ):
        group = {}
        for flight in (58, 59):
            use = ground & (cloud[:, 4] == flight)
            u = (
                coords[use]
                if fraction is None
                else local(cloud[use, :3] + delta * (fraction - (flight - 58)))
            )
            group[str(flight)] = _profile(u)
        profiles[name] = group
    return {
        "guide_m": GUIDE,
        "collision_sha256": digest,
        "source_sha256": SOURCE,
        "rim_east_north_height_m": frame[:3].tolist(),
        "collision": _collision(cases["control"], frame),
        "relative_59_minus_58_forward_right_up_m": [
            float(delta[:2] @ (n[::-1] * [-1, 1])),
            float(delta[:2] @ n),
            float(delta[2]),
        ],
        "knots_m": KNOTS.tolist(),
        "fits": profiles,
        "return_count_9939_to_9949": int(view.sum()),
        "returns_above_30cm": int(sum(view & (h > 0.30))),
        "warning": "Relative strip alignment only. No independent field control, verified barrier or change to physics.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.stage), indent=2, allow_nan=False))
