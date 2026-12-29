"""Local Build 43 grass studies. Leave Stage IR and existing cover alone.

Run with python -m integrations.grass_field B43/paths.json OUTPUT.json.
The output combines registered preview coordinates and builder IR transforms.
"""

import argparse
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import brush
from integrations import brush_survey as survey
from integrations import verge_banks as banks
from integrations import verge_corridor as vc
from integrations import verge_sites as sites
from integrations import visual_footprint as footprint
from integrations import visual_native as native
from touge import scenery
from touge.acr import _require
from touge.project import sha

PREVIEW = Path("site/generated/projects/skyline/history/b43")
FOLDER = Path("data/processed/skyline")
ZONES = Path(".work/brush-survey/data/processed/skylines/vegetation.geojson")
CLOUD = FOLDER.parent / "minami/cloud.npz"
CLOUD_SHA = "6745d4f50700eaf57a1f1e95879aed77f284cd2091d2a8fe9f8355325f961b48"
TEMPLATE = "touge_susuki"
START, END, REACH = 11200, 11400, 32
FOOT, CANOPY, TOP, BOTTOM = 1.12, 1.45, 1.05, 0.10
SEED, STEP = 41297, 0.54


@dataclass(frozen=True)
class Pilot:
    name: str
    start: int
    end: int
    cloud: Path
    digest: str
    habitats: tuple[str, ...]
    seed: int


NAGAO = Pilot(
    "Nagao",
    0,
    200,
    FOLDER.parent / "nagao/cloud.npz",
    "51054438d42b18dc0054b7c476fd4b548e1d0da008e4c9600c6a52b09f65d106",
    (brush.SCRUB, brush.BAMBOO),
    41298,
)


def lattice(path, grid, rng, start=START, end=END):
    """Sample equal ground area even where the inner bank wraps a tight bend."""
    track = path[(path[:, 0] >= start) & (path[:, 0] <= end), 1:3]
    a, b = track.min(0) - REACH - 10, track.max(0) + REACH + 10
    xy = np.mgrid[a[0] : b[0] : STEP, a[1] : b[1] : STEP].reshape(2, -1).T
    xy = (xy + rng.uniform(-0.21, 0.21, xy.shape)).round(4)
    t = sites._station(path, xy)
    i = np.searchsorted(path[:, 0], t).clip(0, len(path) - 1)
    left, right = grid[i, -1, :2], grid[i, 0, :2]
    normal = left - right
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    side = ((xy - (left + right) / 2) * normal).sum(1) > 0
    outward = np.where(side[:, None], xy - left, right - xy)
    d = (outward * normal).sum(1)
    ok = (t >= start) & (t <= end) & (d >= 1.1) & (d <= REACH)
    return xy[ok], t[ok], side[ok], d[ok]


def supported(xy, z, origin, cloud=None):
    """Require distributed raised returns and a plane tied to local LP ground.

    Tall scrub's >50 cm height spread is inappropriate for an even grass sward.
    Retain the LP count and quadrant tests. Never infer vegetation from ground alone.
    """
    with np.load(CLOUD if cloud is None else cloud) as data:
        points = data["p"]
        absolute = xy + origin[:2]
        mask = np.all(
            (points[:, :2] >= absolute.min(0) - 1.2)
            & (points[:, :2] <= absolute.max(0) + 1.2),
            axis=1,
        )
        pts, cls = points[mask] - origin, data["cls"][mask]
    del points
    observed = []
    for part in np.array_split(np.arange(len(xy)), math.ceil(len(xy) / 6000)):
        observed.append(banks._observed(xy[part], z[part], pts, cls)[1])
    count, delta, rmse, low, spread, quadrants = np.vstack(observed).T
    ground = (count >= 8) & (delta < 0.16) & (rmse < 0.13)
    return ground & (low >= 12) & (quadrants >= 3) & (spread > 0.08), low


def tangent(gradient, yaw):
    """Columns are the scaled model axes' unit directions in Unreal ESU."""
    east, north = gradient.T
    up = np.column_stack((-east, north, np.ones(len(yaw))))
    up /= np.linalg.norm(up, axis=1)[:, None]
    c, s = np.cos(yaw), np.sin(yaw)
    x = np.column_stack((c, s, east * c - north * s))
    x /= np.linalg.norm(x, axis=1)[:, None]
    return np.stack((x, np.cross(up, x), up), axis=2)


def fit_surface(terrain, xy, z, width, height):
    """Fit a least-squares tangent, then bound contact over each complete foot.

    A circumscribed polygon includes tilted stems and their underground ends.
    The difference of the tangent and each TIN face is affine so its extrema
    occur at vertices of the clipped faces. Reject holes or sharp folds.
    """
    angle = np.arange(8) * math.tau / 8
    rays = np.c_[np.cos(angle), np.sin(angle)]
    radius = width * FOOT + height * BOTTOM + 0.01
    samples = xy[:, None, :] + rays[None, :, :] * radius[:, None, None] * 0.73
    ground, _ = sites._surface(*terrain, samples.reshape(-1, 2))
    ring_z = ground.reshape(-1, 8)
    valid = np.isfinite(ring_z).all(1)
    ring_z[~valid] = z[~valid, None]
    grad = ((ring_z - z[:, None]) @ rays) / (4 * 0.73 * radius[:, None])
    grade = np.linalg.norm(grad, axis=1)
    angle = np.arange(16) * math.tau / 16
    hull = np.c_[np.cos(angle), np.sin(angle)] / np.cos(math.pi / 16)
    rings = sh.polygons(xy[:, None, :] + radius[:, None, None] * hull[None, :, :])
    v, f = terrain
    tri = v[f]
    polygons = sh.polygons(tri[:, :, :2])
    i, j = sh.STRtree(polygons).query(rings, predicate="intersects")
    common = sh.intersection(rings[i], polygons[j])
    area = np.bincount(i, sh.area(common), minlength=len(xy))
    p, ids = sh.get_coordinates(common, return_index=True)
    a, b, c = tri.transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    _require((np.abs(n[:, 2]) > 1e-12).all(), "Vertical ground")
    g = -n[:, :2] / n[:, 2, None]
    k, q = i[ids], j[ids]
    floor = a[q, 2] + ((p - a[q, :2]) * g[q]).sum(1)
    offset = floor - ((p - xy[k]) * grad[k]).sum(1)
    lo, hi = z.copy(), z.copy()
    np.minimum.at(lo, k, offset)
    np.maximum.at(hi, k, offset)
    # Keep even the shallowest stem buried. Do not hide short cuts in banks.
    pivot = np.minimum(z, lo + 0.065 * height)
    burial = hi - pivot + height * BOTTOM * np.hypot(grade, 1)
    ok = (
        valid
        & (np.abs(area - sh.area(rings)) < 1e-6)
        & (grade <= 0.87)
        & (z - pivot <= 0.068)
        & (burial <= 0.29 * height)
    )
    return ok, grad, pivot, burial, lo - pivot + height * BOTTOM * np.hypot(grade, 1)


def envelope(z, gradient, size):
    """Bound the full tilted canopy and all roots in an upright ENU cylinder."""
    radial = CANOPY * size[:, :2].max(1)
    grade = np.linalg.norm(gradient, axis=1)
    c = 1 / np.hypot(grade, 1)
    s = grade * c
    r = radial + TOP * size[:, 2] * s + 0.015
    bottom = z - radial * s - BOTTOM * size[:, 2] * c - 0.015
    top = z + radial * s + TOP * size[:, 2] * c + 0.015
    return r, bottom, top


def arrange(xy, width, order):
    """Maximal variable-distance packing. No count cap or random deletion."""
    tree = cKDTree(xy)
    busy = np.zeros(len(xy), bool)
    keep = []
    reach = width.max()
    for i in order:
        if busy[i]:
            continue
        keep.append(i)
        near = np.array(tree.query_ball_point(xy[i], 0.55 * (width[i] + reach)))
        d = np.linalg.norm(xy[near] - xy[i], axis=1)
        busy[near[d < 0.55 * (width[near] + width[i])]] = True
    return np.sort(keep)


def transforms(xy, absolute, gradient, yaw, size):
    _require(
        np.isfinite(np.c_[xy, absolute, gradient, yaw, size]).all()
        and (size > 0).all(),
        "Invalid patch",
    )
    q = Rotation.from_matrix(tangent(gradient, yaw)).as_quat()
    patches = np.c_[xy, absolute, q, size].round(8).tolist()
    instances = []
    for x, north, h, a, b, c, w, sx, sy, sz in patches:
        instances.append(
            {
                "id": "susuki_" + native.digest([x, north])[:16],
                "template": TEMPLATE,
                "kind": "basic",
                "tag": None,
                "transform": {
                    "position": [x, h, -north],
                    "rotation": [-a, -c, -b, w],
                    "scale": [sx, sz, sy],
                    "matrix": None,
                },
            }
        )
    _require(len({r["id"] for r in instances}) == len(patches), "Duplicate patch")
    return patches, instances


def lake(xy, r, low, high, control):
    with TemporaryDirectory() as work:
        files = [Path(work) / name for name in ("envelopes.json", "hold.json")]
        rows = [
            [*p, b, w, t - b, 0, i, "grass"]
            for i, (p, w, b, t) in enumerate(zip(xy, r, low, high, strict=True))
        ]
        brush.write(files[0], {**control, "rows": rows})
        subprocess.run(["node", "scripts/brush_lake.mjs", *map(str, files)], check=True)
        hold = set(map(tuple, vc._read(files[1])))
        _require(hold <= set(map(tuple, xy)), "Unknown lake hold")
        return np.array([tuple(p) not in hold for p in xy])


def density(xy, gradient, size, chosen):
    """Jittered area samples inside the accepted ground mask, not pixel opacity."""
    tree = cKDTree(xy[chosen])
    hits = tree.query_ball_point(xy, FOOT * size[chosen, :2].max())
    i = np.repeat(np.arange(len(xy)), list(map(len, hits)))
    j = chosen[np.concatenate(hits).astype(int)]
    d = xy[i] - xy[j]
    dist = np.hypot(np.linalg.norm(d, axis=1), (d * gradient[j]).sum(1))
    covered = np.zeros(len(xy), bool)
    covered[i[dist <= FOOT * size[j, :2].min(1)]] = True
    return covered


def build(manifest, pilot=None, *, approach_guard=None):
    start = perf_counter()
    if pilot is None:
        pilot = Pilot("Minami", START, END, CLOUD, CLOUD_SHA, (brush.BAMBOO,), SEED)

    def report(name, value):
        print(round(perf_counter() - start, 1), name, value, flush=True)

    _require(
        sha(pilot.cloud) == pilot.digest and sha(ZONES) == survey.MOE,
        f"Changed {pilot.name} survey",
    )
    prepared, index, info = survey.inputs(manifest, FOLDER, PREVIEW)
    stage, hashes, road, features, path, axis, origin, grid, terrain = info
    control = {"archive": 43, "frame": index["frame"], "preview": hashes["index.json"]}
    config = vc._read(manifest)
    plan = Path(config["plant_plan"])
    _require(sha(plan) == config["plant_sha256"], "Changed parent")
    parent = brush.registered_parent(vc._read(plan), stage, index)
    routes = Path("routes")
    region, windows = vc._register_routes(stage, routes, hashes)
    mapped = scenery.mapped(
        vc._read(FOLDER.parent / region / "osm.geojson")["features"], []
    )
    windows.extend(vc._registration_windows(mapped, road))
    _, lines, terminals, _, openings = vc._cables(
        stage, vc._read(prepared / "roadside-review.json"), features, origin, axis
    )
    boundary = brush.final_ground(
        prepared, PREVIEW, index, terrain, origin, routes / "skyline.aprons.toml"
    )
    rng = np.random.default_rng(pilot.seed)
    xy, t, left, d = lattice(path, grid, rng, pilot.start, pilot.end)
    trials = len(xy)
    report("sampled", trials)
    v, f = terrain
    lo, hi = xy.min(0) - 4, xy.max(0) + 4
    overlap = (v[f, :2].max(1) >= lo).all(1) & (v[f, :2].min(1) <= hi).all(1)
    local = v, f[overlap]
    z, grade = sites._surface(*local, xy)
    habitat = survey.labels(vc._read(ZONES), xy + origin[:2])
    keep = np.isin(habitat, pilot.habitats) & (grade <= 0.87) & np.isfinite(z)
    keep &= cKDTree(np.array(index["cover"])[:, :2]).query(xy)[0] > 0.4
    xy, t, left, d, z, grade = [a[keep] for a in (xy, t, left, d, z, grade)]
    _require(len(xy) > 0, "No suitable vegetation zones over surveyed terrain")
    keep, low = supported(xy, z, origin, pilot.cloud)
    xy, t, left, d, z, grade, low = [a[keep] for a in (xy, t, left, d, z, grade, low)]
    supported_count = len(xy)
    _require(supported_count > 0, "No supported grass returns")
    report("supported", supported_count)
    # Correlated height changes over several metres, with finer variation on top.
    x, y = xy.T
    swell = 0.11 * np.sin(0.38 * x + 0.17 * y) + 0.075 * np.cos(0.13 * x - 0.61 * y)
    scale = rng.uniform(0.94, 1.08, (len(x), 2))
    scale *= np.clip(1.15 - 0.71 * grade, 0.52, 1.04)[:, None]
    scale *= np.interp(d, [1.1, 2, 4, 6], [0.33, 0.48, 0.77, 1])[:, None]
    h = (
        0.80
        + swell
        + 0.13 * np.clip((low - 18) / 36, 0, 1)
        + rng.uniform(-0.08, 0.08, len(x))
    )
    h *= np.interp(d, [1.1, 2.5, 4.6, 6.8], [0.14, 0.23, 0.53, 1])
    shoulder = d < 3.2 + CANOPY * scale.max(1) + 0.5 * grade
    h[shoulder] = np.minimum(h[shoulder], 0.30)
    report("fitting", len(x))
    grad = np.zeros_like(xy)
    depth = np.zeros(len(x))
    shallow = depth.copy()
    piv = z.copy()
    fit = np.zeros(len(x), bool)
    for factor in [1, 0.74, 0.51]:
        ids = np.flatnonzero(~fit)
        if not len(ids):
            break
        good, g, p, b, m = fit_surface(
            local, xy[ids], z[ids], scale[ids].max(1) * factor, h[ids]
        )
        used = ids[good]
        grad[used], piv[used], depth[used], shallow[used] = (
            g[good],
            p[good],
            b[good],
            m[good],
        )
        scale[used] *= factor
        fit[used] = True
        report("seated", int(fit.sum()))
    xy, t, left, d, grad, piv, depth, shallow, size = [
        a[fit] for a in (xy, t, left, d, grad, piv, depth, shallow, np.c_[scale, h])
    ]
    radius, bottom, top = envelope(piv, grad, size)
    guide = np.interp(np.interp(t, axis[0], axis[1]), road["arc"], road["s"])
    if approach_guard is None:
        keep = brush.guard(guide, t, radius, left, windows)
    else:
        # An isolated review may refine coarse station-wide holds. All geometry,
        # clearance and protected-view checks below still apply.
        keep = approach_guard(guide, t, radius, left, windows, xy, d, mapped, origin)
    keep &= cKDTree(np.array(index["trees"])[:, :2]).query(xy)[0] > radius + 0.33
    kind = np.zeros(len(xy), int)
    clear, pavement, cable = vc._clearance(
        grid, lines, features, origin, xy, radius, kind, kind.astype(bool)
    )
    keep &= clear & (pavement > 0.78) & (cable > 0.36)
    slopes = np.linalg.norm(grad, axis=1)
    relative = TOP * size[:, 2] * np.hypot(slopes, 1)
    fringe = brush.short_fringe(guide, kind, relative, slopes, pavement, cable)
    for side in vc.SIDES:
        gaps = sites._clear_of_gaps(t, radius, openings[side])
        keep &= (left != (side == "left")) | gaps | (pavement > 3) | fringe
    keep &= vc._furniture(stage, origin, xy, radius)
    keep &= sh.distance(sh.points(xy + origin[:2]), boundary) > radius + 4
    keep[banks._apron_hits(prepared, PREVIEW, index, xy, radius)] = False
    terminal = np.vstack(terminals)
    floor, _ = sites._surface(*terrain, terminal[:, :2])
    _, dist = sites._terminal_clearance(xy, radius, terminal, floor)
    keep &= dist > 5
    ids = np.flatnonzero(keep)
    keep[ids] &= footprint.exclusion(
        stage, prepared, PREVIEW, index, xy[ids], radius[ids]
    )[0]
    report("clear", int(keep.sum()))
    eye = path[:, 1:4] + [0, 0, 1.32]
    for target in parent["targets"]:
        ids = np.flatnonzero(keep)
        for b in np.array_split(ids, max(1, math.ceil(len(ids) / 1200))):
            keep[b] &= brush.summit_clear(
                eye, np.array(target) - origin, xy[b], bottom[b], top[b], radius[b]
            )
    report("summit", int(keep.sum()))
    ids = np.flatnonzero(keep)
    keep[ids] &= lake(xy[ids], radius[ids], bottom[ids], top[ids], control)
    held = int(len(ids) - keep.sum())
    xy, t, left, d, grad, piv, depth, shallow, size, pavement, relative = [
        a[keep]
        for a in (xy, t, left, d, grad, piv, depth, shallow, size, pavement, relative)
    ]
    report("suitable", len(xy))
    _require(len(xy) > 0, "No grass patches cleared the safety checks")
    width = size[:, :2].min(1) / np.hypot(1, np.linalg.norm(grad, axis=1))
    selected = arrange(xy, width, rng.permutation(len(xy)))
    covered = density(xy, grad, size, selected)
    selected = selected[np.argsort(t[selected], kind="stable")]
    yaw = rng.uniform(-math.pi, math.pi, len(selected))
    s = selected
    patches, instances = transforms(xy[s], piv[s] + origin[2], grad[s], yaw, size[s])
    _require(
        not {r["id"] for r in instances}
        & {r["id"] for r in stage["objects"]["instances"]},
        "Inherited instance conflict",
    )

    def summary(a):
        return np.percentile(a, [0, 50, 100]).round(5).tolist()

    def gap(mask):
        return round(float((1 - covered[mask].mean()) * 100), 3) if mask.any() else None

    stats = {
        "survey_candidates": trials,
        "supported": supported_count,
        "suitable": len(xy),
        "suitable_area_m2": round(len(xy) * STEP**2, 1),
        "footprint_gap_pct": gap(np.ones(len(xy), bool)),
        "shoulder_gap_pct": gap(d <= 4),
        "outer_gap_pct": gap(d > 20),
        "left": int(left[s].sum()),
        "right": int((~left[s]).sum()),
        "beyond_20_m": int(sum(d[s] > 20)),
        "pavement_margin_m": round(float(pavement[s].min()), 4),
        "held_lake": held,
        "summit_eyes": len(eye),
        "min_median_max": {
            "timed_m": summary(t[s]),
            "reach_m": summary(d[s]),
            "cover_height_m": summary(relative[s]),
            "grade": summary(np.linalg.norm(grad[s], axis=1)),
            "deepest_root_m": summary(depth[s]),
            "shallowest_root_m": summary(shallow[s]),
            "spacing_m": summary(cKDTree(xy[s]).query(xy[s], k=2)[0][:, 1]),
        },
    }
    report("planted", stats)
    return {
        **control,
        "origin": origin.tolist(),
        "timed_m": [pilot.start, pilot.end],
        "template": TEMPLATE,
        "seed": pilot.seed,
        "count": len(patches),
        "patches": patches,
        "instances": instances,
        "stats": stats,
        "stage_sha256": survey.STAGE,
        "base_plan_sha256": stage["validation"]["native_cover"]["plan_sha256"],
        "instances_sha256": native.digest(instances),
        "cloud_sha256": pilot.digest,
        "zones_sha256": survey.MOE,
        "credits": list(
            dict.fromkeys(
                [*parent["sources"], scenery.MOE_CREDIT, scenery.LIDAR_CREDIT]
            )
        ),
        "coordinates": "Local east and north, absolute survey height in m. Quaternion xyzw and scales in east, south, up.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pilot", choices=("minami", "nagao"), default="minami")
    args = parser.parse_args()
    _require(not args.out.exists(), "Choose a new file")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    brush.write(
        args.out, build(args.manifest, NAGAO if args.pilot == "nagao" else None)
    )
    print(sha(args.out))
