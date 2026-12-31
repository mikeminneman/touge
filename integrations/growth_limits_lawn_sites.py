"""Measured turf opportunities on the banks near five Detailed v4 views."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import art_control as ac
from integrations import growth_hills_data as hills
from integrations import growth_limits as gl
from integrations import growth_limits_source as civil
from integrations import growth_limits_turf as tuft
from integrations import growth_sites as sites
from integrations import growth_start as start
from touge import art_boundary, survey
from touge.acr import _require
from touge.project import sha

ROOT = gl.ROOT.parent / "lawn"
V4 = tuft.HOME / "v4/ticket.json"
V4_PIN = "46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc"
TURF = tuft.turf.ROOT / "turf.jsonl"
TURF_PIN = "0d6265c693b4c78cbccc83f14ec62d92dd31af7aae4e501d78c964ef0f12f294"
# Forward and left of each anchor, in metres. The full oriented crown stays
# within its window. Avoid the service path, actual parking, roofs and rock.
WINDOWS = {
    "nagao": (250, 0.34, [[(-12, 4.3), (54, 4.3), (54, 19), (-12, 19)]]),
    "hakone": (
        715,
        0.31,
        [
            [
                (16, 15),
                (31, 14.3),
                (43, 12.6),
                (60, 10.8),
                (68, 8.8),
                (68, 25),
                (17, 29),
            ],
            [(37, 4.4), (50, 1.95), (63, 1.65), (63, 6.2), (46, 9.2), (37, 10.1)],
        ],
    ),
    "lake": (
        10960,
        0.32,
        [
            [
                (2, 27.65),
                (13, 23.2),
                (24, 18.6),
                (29.6, 9.7),
                (30.9, 9.7),
                (20, 34),
                (11, 40),
                (6, 39),
            ],
            [(43.6, 22), (47.2, 11.6), (55.5, 14.4), (51, 23), (47.7, 26.3)],
            [(-5, 5), (0.2, 5), (0.2, 9.3), (-3.6, 10.2), (-5, 8.25)],
            [
                (39.8, 0.9),
                (43.3, 1.1),
                (44.1, 5),
                (42.9, 8.7),
                (40.6, 8.7),
                (39.6, 5.3),
            ],
        ],
    ),
    "south": (
        12939,
        0.39,
        [
            [
                (25.6, 26.8),
                (28, 24.3),
                (31, 26.7),
                (40.5, 26.6),
                (43, 17.6),
                (54, 15.1),
                (62, 10.5),
                (81, 18.2),
                (85, 29.4),
                (70, 32.7),
                (52, 36.1),
                (44, 40.2),
                (30, 36.8),
            ],
            [(23, 45.7), (42, 46.1), (57, 41.9), (78, 34.6), (83, 50), (30, 56)],
        ],
    ),
    "finish": (
        13880,
        0.295,
        [
            [
                (-24, -5.2),
                (5, -5.4),
                (18, -6.3),
                (35, -5.4),
                (54, -4.5),
                (54, -21.5),
                (16, -29.8),
                (-20, -22.1),
            ]
        ],
    ),
}
VERSION = hashlib.sha256(
    json.dumps(WINDOWS, separators=(",", ":")).encode()
).hexdigest()


def polygons(path):
    for name, (anchor, pitch, rings) in WINDOWS.items():
        centre = civil._xy(path, anchor)
        t = civil._xy(path, anchor + 2) - civil._xy(path, anchor - 2)
        t /= np.linalg.norm(t)
        basis = np.stack([t, [-t[1], t[0]]])
        area = sh.union_all([sh.Polygon(np.array(p) @ basis + centre) for p in rings])
        _require(area.is_valid and area.area > 100, "Invalid lawn window")
        yield name, area, pitch


def lattice(poly, pitch, seed):
    x, y, a, b = poly.bounds
    # Absolute lattice with staggered rows and bounded jitter. Keep the
    # sample stable across the measured tile boundaries.
    i, j = np.meshgrid(
        np.arange(np.floor(x / pitch) - 1, np.ceil(a / pitch) + 1),
        np.arange(np.floor(y / pitch) - 1, np.ceil(b / pitch) + 1),
    )
    rng = np.random.default_rng(seed)
    xy = np.stack((i + 0.5 * (j % 2), j), axis=-1).reshape(-1, 2)
    xy = np.round(pitch * (xy + rng.uniform(-0.24, 0.24, xy.shape)), 5)
    return xy[sh.contains_xy(poly, *xy.T)]


def materials(poly):
    # Read already catalogued FY2019 returns, with real neighbouring tiles.
    registry = hills.ar.pinned(hills.av.HOME / "sheets.json", hills.av.SHEETS)
    x, y, a, b = np.array(poly.bounds) + np.tile(ac.ORIGIN[:2], 2) + [-2, -2, 2, 2]
    out = []
    used = []
    for code in sorted(survey.tiles(sh.box(x, y, a, b))):
        folder = Path("data/raw/2019/LP/Ground/08") / code[2:4] / code[4:6]
        file = folder / (code + ".zip")
        _require(
            code in registry and sha(file) == registry[code]["raw"],
            "Unregistered LP sheet " + code,
        )
        used.append(code)
        with (
            zipfile.ZipFile(file) as z,
            z.open(code + ".las") as raw,
            laspy.open(raw) as reader,
        ):
            for r in reader.chunk_iterator(160000):
                keep = (r.x > x) & (r.x < a) & (r.y > y) & (r.y < b)
                if keep.any():
                    out.append(
                        np.column_stack(
                            [
                                np.asarray(q)[keep]
                                for q in (r.x, r.y, r.z, r.classification)
                            ]
                        )
                    )
    hits = np.vstack(out)
    hits[:, :3] -= ac.ORIGIN
    return hits[:, :3], hits[:, 3], used


def measure(xy, z, points, labels):
    """Direct class 2 support and irregular raised returns in multiple sectors."""
    ground = points[labels == 2]
    high = points[labels == 1]
    _require(len(ground) > 36 and len(high) > 72, "Missing LP survey")
    p = np.c_[xy, z]
    d, j = cKDTree(ground[:, :2]).query(xy, k=36, distance_upper_bound=1.12)
    valid = np.isfinite(d)
    a = (ground[np.where(valid, j, 0)] - p[:, None]) * valid[:, :, None]
    m = np.concatenate([a[:, :, :2], valid[:, :, None]], axis=2)
    mt = m.transpose(0, 2, 1)
    cov = mt @ m
    plane = np.linalg.solve(cov + np.eye(3) * 1.0e-7, mt @ a[:, :, 2:3])[:, :, 0]
    n = valid.sum(1)
    residual = a[:, :, 2] - (m @ plane[:, :, None])[:, :, 0]
    rms = np.sqrt(np.square(residual).sum(1) / np.maximum(1, n))
    g = (n >= 8) & (d[:, 0] <= 0.48) & (np.abs(plane[:, 2]) <= 0.24) & (rms <= 0.13)
    g &= (np.linalg.det(cov) > 0.002) & (np.linalg.norm(plane[:, :2], axis=1) < 1.43)
    g &= (np.abs(m[:, :, :2].sum(1) / np.maximum(1, n[:, None])) <= 0.22).all(1)
    dist, k = cKDTree(high[:, :2]).query(xy, k=72, distance_upper_bound=1.05)
    vec = high[np.where(np.isfinite(dist), k, 0)] - p[:, None]
    delta = vec[:, :, 2] - plane[:, 2:3] - (vec[:, :, :2] * plane[:, None, :2]).sum(2)
    signal = np.isfinite(dist) & (delta >= 0.14) & (delta <= 8)
    q = (vec[:, :, 0] > 0).astype(int) + 2 * (vec[:, :, 1] > 0)
    sectors = sum(((q == i) & signal).sum(1) >= 2 for i in range(4))
    count = signal.sum(1)
    span = np.zeros(len(xy))
    idx = np.flatnonzero(g & (sectors >= 3) & (count >= 10))
    if len(idx):
        masked = np.where(signal[idx], delta[idx], np.nan)
        lo, hi = np.nanpercentile(masked, [10, 90], axis=1)
        span[idx] = hi - lo
    ok = g & (span >= 0.12)
    return ok, np.c_[n, plane[:, 2], rms, count, sectors, span]


def survey_window(name, poly, pitch, seed, query, model):
    xy = lattice(poly, pitch, seed)
    terrain = query(xy, full=True)
    keep = np.isfinite(terrain).all(1) & np.isin(terrain[:, 3], [1, 2])
    keep &= np.linalg.norm(terrain[:, 1:3], axis=1) < np.tan(np.deg2rad(55))
    xy = xy[keep]
    t = terrain[keep]
    q = model.query(xy)
    reach = np.minimum.reduce(
        [
            q.hard_m - 0.029,
            q.pavement_m - 0.82,
            sh.distance(sh.points(xy), poly.boundary) - 0.003,
        ]
    )
    marks = art_boundary.station(np.c_[xy, t[:, 0]], ac.path())
    timefile = ac.WEB / "timing.json"
    _require(sha(timefile) == sites.TIMING, "Timing changed")
    t0 = np.interp(
        marks.guide, *np.asarray(json.loads(timefile.read_bytes())["samples"]).T
    )
    mask = reach > 0.105
    if name == "nagao":
        _require(
            sha(start.BENCH) == start.PINS[start.BENCH], "Hollow registration changed"
        )
        gap, sight, _ = start.hollow(xy)
        reach = np.minimum.reduce(
            [
                reach,
                t0 + 14.94,
                54.94 - t0,
                abs(t0 - 21) - 6.06,
                gap - 4.06,
                sight - 0.06,
            ]
        )
        mask &= reach > 0.105
    else:
        mask &= tuft.field.brush.guard(
            marks.guide, t0, np.full(len(xy), 0.94), marks.left > 0, []
        )
    p = xy[mask]
    floor = t[mask, 0]
    if name == "nagao":
        _require(
            sha(start.gf.NAGAO.cloud) == start.PINS[start.gf.NAGAO.cloud],
            "Changed Nagao observations",
        )
        keep, info = start.survey(p, floor)
        info = info[:, [0, 1, 2, 3, 4, 7]].copy()
        used = ["Nagao"]
    else:
        pts, labels, used = materials(poly)
        keep, info = measure(p, floor, pts, labels)
    print(name, used, len(xy), len(p), int(keep.sum()), flush=True)
    return {
        "xy": p[keep],
        "terrain": t[mask][keep],
        "guide": marks.guide[mask][keep],
        "timed": t0[mask][keep],
        "left": marks.left[mask][keep] > 0,
        "cap": reach[mask][keep],
        "signal": info[keep],
        "zone": np.full(int(keep.sum()), name, dtype="U8"),
    }


def prior():
    ticket = tuft.checked(V4, V4_PIN)
    layers = [(Path(a["file"]), a["sha256"]) for a in ticket["layers"]]
    batches = []
    for path, pin in [*layers, (TURF, TURF_PIN)]:
        _require(sha(path) == pin, "New v4 layer " + path.name)
        batches.append(tuft.growth_mix.positions(path))
    return np.vstack(batches)


def survey_sites(folder=ROOT):
    path = ac.path()
    model = gl.load()
    dest = folder / "sites.npz"
    _require(not dest.exists(), "Refusing to replace lawn inputs")
    with tuft.growth_surface.open_surface(directory=folder / "ground") as query:
        parts = [
            survey_window(name, poly, pitch, 11811 + idx, query, model)
            for idx, (name, poly, pitch) in enumerate(polygons(path))
        ]
    data = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    xy = data["xy"]
    state = np.zeros(len(xy), np.uint8)
    tuft.field.screen_existing(data, state, *tuft.field.existing())
    gap = cKDTree(prior()).query(xy)[0]
    keep = (state == 0) & (gap > 0.24)
    print("Existing and v4", len(xy), int(keep.sum()), flush=True)
    with dest.open("xb") as file:
        np.savez_compressed(
            file,
            **{k: v[keep] for k, v in data.items()},
            gap=gap[keep],
            version=VERSION,
        )
    print(sha(dest), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="lawn")
    name = parser.parse_args().name
    _require(name.isascii() and name.replace("-", "").isalnum(), "Invalid review name")
    survey_sites(ROOT.parent / name)
