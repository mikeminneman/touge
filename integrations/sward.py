"""Gap accounting and low, flowerless foliage in the two B43 grass pilots.

All distances in metres. Per-sample XY local east/north. Placement heights
absolute on the original survey datum, mesh coordinates east/south/up in cm.
"""

import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import grass_field as gf
from integrations import grass_unreal as ue
from integrations import nagao_studio as nagao
from integrations import susuki_height as height
from touge.acr import _require
from touge.project import sha

ROOT = height.ROOT.parent / "sward"
BANDS = {"Minami": (11200, 11400), "Nagao": (0, 200)}
LABELS = {
    "field": "Original grass footprint",
    "returns": "Low cover with distributed raised returns",
    "inferred": "Low cover inferred from terrain and vegetation zone",
    "hollow": "Nagao hollow hold through 55 m",
    "pavement": "Road and setback",
    "rock": "Steep rock finish (55° or more)",
    "drain": "Drainage clearance",
    "cable": "Cable, end post or opening clearance",
    "hold": "Reserved view or authoring hold",
    "apron": "Paved apron or boundary hold",
    "fixture": "Sign or other roadside fixture",
    "trunk": "Existing trunk clearance",
    "existing": "Existing planted centre",
    "fuji": "Protected Fuji ray",
    "lake": "Protected lake ray",
    "surface": "Unresolved ground or survey boundary",
    "zone": "Unresolved habitat",
    "fit": "Unresolved terrain fit",
    "spacing": "Unresolved gap between footprints",
}
COVERED = ("field", "returns", "inferred")
UNKNOWN = ("surface", "zone", "fit", "spacing")
STEP = 0.60


def mesh(lod):
    """Low fans keep the roots of the same eight sprays. No tall seed heads."""
    old = height.shape("Cut", 0)
    # Distribute planes across the patch instead of repeating one steep tuft.
    groups = ([0, 1, 2, 3, 4, 5, 6, 10], [0, 1, 2, 3, 4, 5, 6, 10], [0, 2, 3, 5, 6])[
        lod
    ]
    result = {"pos": [], "uv": [], "indices": []}
    for i in groups:
        start = len(result["pos"])
        strips = [0, 2, 4] if lod == 0 else [0, 4]
        for j, strip in enumerate(strips):
            k = 6 * i + strip
            for key in ("pos", "uv"):
                result[key].extend(old[key][k : k + 2])
            if j:
                s = start + 2 * (j - 1)
                result["indices"].extend([s, s + 2, s + 1, s + 1, s + 2, s + 3])
    return result


def lattice(path, grid, start, end):
    track = path[(path[:, 0] >= start) & (path[:, 0] <= end), 1:3]
    lo, hi = track.min(0) - 45, track.max(0) + 45
    xy = np.mgrid[lo[0] : hi[0] : STEP, lo[1] : hi[1] : STEP].reshape(2, -1).T
    rng = np.random.default_rng(42034 + start)
    xy = (xy + rng.uniform(-0.19, 0.19, xy.shape)).round(5)
    t = gf.sites._station(path, xy)
    i = np.searchsorted(path[:, 0], t).clip(0, len(path) - 1)
    a, b = grid[i, -1, :2], grid[i, 0, :2]
    n = a - b
    n /= np.linalg.norm(n, axis=1)[:, None]
    left = ((xy - (a + b) / 2) * n).sum(1) > 0
    d = (np.where(left[:, None], xy - a, b - xy) * n).sum(1)
    keep = (t >= start) & (t <= end) & (d >= 0) & (d <= 32)
    return xy[keep], t[keep], left[keep], d[keep], rng


def footprints(xy, rows, radius=1.12):
    """Return nearest covering index or -1, tested in each local slope plane."""
    match = np.full(len(xy), -1, dtype=int)
    if not len(rows):
        return match
    r = rows[:, 7:9].min(1) * radius
    hits = cKDTree(rows[:, :2]).query_ball_point(xy, r.max())
    i = np.repeat(np.arange(len(xy)), list(map(len, hits)))
    if not len(i):
        return match
    j = np.concatenate(hits).astype(int)
    up = Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, :, 2]
    grad = np.c_[-up[:, 0], up[:, 1]] / up[:, 2:3]
    delta = xy[i] - rows[j, :2]
    distance = np.hypot(np.linalg.norm(delta, axis=1), (delta * grad[j]).sum(1))
    good = np.flatnonzero(distance <= r[j])
    order = good[np.argsort(-distance[good], kind="stable")]
    match[i[order]] = j[order]
    return match


def ground(rows, terrain):
    """Vertical clearance at the 16 unique base endpoints retained by all LODs."""
    base = np.asarray(mesh(0)["pos"]).reshape(-1, 6, 3)[:, :2].reshape(-1, 3) / 100
    frame = Rotation.from_quat(rows[:, 3:7]).as_matrix()
    xyz = (rows[:, None, 7:] * base) @ frame.transpose(0, 2, 1)
    tips = rows[:, None, :2] + xyz[:, :, :2] * [1, -1]
    z, _ = gf.sites._surface(*terrain, tips.reshape(-1, 2))
    return z.reshape(len(rows), -1) - xyz[:, :, 2] - rows[:, 2, None]


def fit(terrain, xy, z, grade, sz, width, yaw):
    # Bind every actual stem end to the displayed TIN, including across folds.
    rays = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
    radius = 0.65 * width
    survey = xy[:, None, :] + rays[None, :, :] * radius[:, None, None]
    floor, _ = gf.sites._surface(*terrain, survey.reshape(-1, 2))
    grad = (np.nan_to_num(floor.reshape(-1, 4) - z[:, None]) @ rays) / (
        2 * radius[:, None]
    )
    ok = np.isfinite(floor.reshape(-1, 4)).all(1) & (
        np.linalg.norm(grad, axis=1) < np.tan(np.deg2rad(55))
    )
    grad[~ok] = 0
    size = np.c_[width, width, sz]
    rows = np.c_[xy, z, Rotation.from_matrix(gf.tangent(grad, yaw)).as_quat(), size]
    embed = ground(rows, terrain)
    valid = np.isfinite(embed).all(1)
    embed[~valid] = 0
    shift = np.clip(embed.min(1) - 0.012, -0.07, 0)
    rows[:, 2] += shift
    embed -= shift[:, None]
    ok &= valid & (embed.min(1) > 0.006) & (embed.max(1) < np.minimum(0.14, 0.40 * sz))
    return ok, rows, grad


def select_first(xy, width, support, seed):
    """Give measured understory first choice, then cover the remaining cells."""
    order = seed.permutation(len(xy))
    return gf.arrange(xy, width, order[np.argsort(~support[order], kind="stable")])


def audit(name, field, folder):
    start, end = BANDS[name]

    def log(*s):
        print(name, *s, flush=True)

    prepared, index, info = gf.survey.inputs(height.JOB, gf.FOLDER, gf.PREVIEW)
    stage, hashes, road, features, path, axis, origin, grid, terrain = info
    routes = Path("routes")
    vc = gf.vc
    cfg = vc._read(height.JOB)
    plan = gf.brush.registered_parent(vc._read(Path(cfg["plant_plan"])), stage, index)
    stamp = {k: field[k] for k in ("archive", "frame", "preview")}
    rows = np.asarray(field["patches"])
    region, windows = vc._register_routes(stage, routes, hashes)
    mapped = gf.scenery.mapped(
        vc._read(gf.FOLDER.parent / region / "osm.geojson")["features"], []
    )
    windows.extend(vc._registration_windows(mapped, road))
    _, lines, terminals, _, openings = vc._cables(
        stage, vc._read(prepared / "roadside-review.json"), features, origin, axis
    )
    boundary = gf.brush.final_ground(
        prepared, gf.PREVIEW, index, terrain, origin, routes / "skyline.aprons.toml"
    )
    xy, t, left, d, rng = lattice(path, grid, start, end)
    guide = np.interp(np.interp(t, axis[0], axis[1]), road["arc"], road["s"])
    v, f = terrain
    lo, hi = xy.min(0) - 4, xy.max(0) + 4
    local = v, f[(v[f, :2].max(1) >= lo).all(1) & (v[f, :2].min(1) <= hi).all(1)]
    z, grade = gf.sites._surface(*local, xy)
    zones = gf.survey.labels(vc._read(gf.ZONES), xy + origin[:2])
    log("samples", len(t), "habitats", Counter(zones))
    reasons = np.full(len(xy), "", dtype="<U12")

    def mark(mask, key):
        reasons[(reasons == "") & mask] = key

    mark(d <= 0.78, "pavement")
    if name == "Nagao":
        mark(t <= 55, "hollow")
    mark(~np.isfinite(z) | ~np.isfinite(grade), "surface")
    mark(grade >= np.tan(np.deg2rad(55)), "rock")
    mark(footprints(xy, rows) >= 0, "field")
    mark(~np.isin(zones, [*gf.sites.LOW_COVER, *vc.GRASS, *vc.WOOD]), "zone")
    mark(~gf.brush.guard(guide, t, np.zeros(len(t)), left, windows), "hold")
    mark(cKDTree(np.asarray(index["cover"])[:, :2]).query(xy)[0] < 0.4, "existing")
    mark(cKDTree(np.asarray(index["trees"])[:, :2]).query(xy)[0] < 0.33, "trunk")
    ids = np.flatnonzero(reasons == "")
    support = np.zeros(len(xy), bool)
    cloud = gf.CLOUD if name == "Minami" else gf.NAGAO.cloud
    _require(
        sha(cloud) == (gf.CLOUD_SHA if name == "Minami" else gf.NAGAO.digest)
        and sha(gf.ZONES) == gf.survey.MOE,
        "Unregistered survey",
    )
    support[ids] = gf.supported(xy[ids], z[ids], origin, cloud)[0]
    log("infill sites", len(ids), "distributed returns", int(support.sum()))
    width = np.clip(0.96 - 0.42 * np.nan_to_num(grade), 0.37, 0.92) * np.interp(
        d, [0.78, 2.1, 4], [0.36, 0.75, 1]
    )
    wave = (
        0.46
        + 0.22 * np.sin(xy[:, 0] * 0.86)
        + 0.18 * np.sin(xy[:, 1] * 0.91)
        + rng.uniform(-0.10, 0.10, len(xy))
    )
    sz = (0.24 + 0.15 * wave + 0.12 * support) * np.interp(
        d, [1, 3, 6], [0.52, 0.76, 1]
    )
    width = np.minimum(width, np.maximum(0.12, (d - 0.81 - sz * 0.6) / 1.45))
    yaw = rng.uniform(-np.pi, np.pi, len(xy))
    terrace = np.zeros((len(xy), 10))
    grad = np.zeros_like(xy)
    accepted = np.zeros(len(xy), bool)
    for factor in (1.0, 0.62, 0.38):
        test = ids[~accepted[ids]]
        if not len(test):
            break
        good, trial, tangent = fit(
            local,
            xy[test],
            z[test],
            grade[test],
            sz[test],
            width[test] * factor,
            yaw[test],
        )
        valid = test[good]
        terrace[valid] = trial[good]
        grad[valid] = tangent[good]
        accepted[valid] = True
    mark(~accepted, "fit")
    ids = np.flatnonzero(accepted)
    radius, bottom, top = gf.envelope(terrace[ids, 2], grad[ids], terrace[ids, 7:])

    def reason(mask, key):
        take = ids[mask]
        reasons[take[reasons[take] == ""]] = key

    p = xy[ids]
    kind = np.zeros(len(ids), int)
    clear, pave, cable = vc._clearance(
        grid, lines, features, origin, p, radius, kind, kind.astype(bool)
    )
    reason(pave <= 0.78, "pavement")
    reason(cable <= 0.36, "cable")
    reason(~clear, "drain")
    reason(~gf.brush.guard(guide[ids], t[ids], radius, left[ids], windows), "hold")
    reason(
        cKDTree(np.asarray(index["trees"])[:, :2]).query(p)[0] <= radius + 0.33, "trunk"
    )
    slope = np.linalg.norm(grad[ids], axis=1)
    fringe = gf.brush.short_fringe(
        guide[ids], kind, sz[ids] * 1.05 * np.hypot(slope, 1), slope, pave, cable
    )
    for side in vc.SIDES:
        gaps = gf.sites._clear_of_gaps(t[ids], radius, openings[side])
        reason((left[ids] == (side == "left")) & ~gaps & (pave <= 3) & ~fringe, "cable")
    reason(~vc._furniture(stage, origin, p, radius), "fixture")
    reason(sh.distance(sh.points(p + origin[:2]), boundary) <= radius + 4, "apron")
    reason(gf.banks._apron_hits(prepared, gf.PREVIEW, index, p, radius), "apron")
    ends = np.vstack(terminals)
    floor, _ = gf.sites._surface(*terrain, ends[:, :2])
    _, distance = gf.sites._terminal_clearance(p, radius, ends, floor)
    reason(distance <= 5, "cable")
    free = np.flatnonzero(reasons[ids] == "")
    rejected = ~gf.footprint.exclusion(
        stage, prepared, gf.PREVIEW, index, p[free], radius[free]
    )[0]
    reasons[ids[free[rejected]]] = "fixture"
    eye = path[:, 1:4] + [0, 0, 1.32]
    for target in plan["targets"]:
        free = np.flatnonzero(reasons[ids] == "")
        for a in np.array_split(free, max(1, int(np.ceil(len(free) / 900)))):
            if len(a):
                keep = gf.brush.summit_clear(
                    eye, np.asarray(target) - origin, p[a], bottom[a], top[a], radius[a]
                )
                reasons[ids[a[~keep]]] = "fuji"
    free = np.flatnonzero(reasons[ids] == "")
    clear = gf.lake(p[free], radius[free], bottom[free], top[free], stamp)
    reasons[ids[free[~clear]]] = "lake"
    eligible = ids[free[clear]]
    log("eligible", len(eligible))
    size = terrace[eligible, 7] / np.hypot(np.linalg.norm(grad[eligible], axis=1), 1)
    chosen = eligible[select_first(xy[eligible], size, support[eligible], rng)]
    chosen = chosen[np.argsort(t[chosen], kind="stable")]
    extra = terrace[chosen].round(8)
    match = footprints(xy, extra, radius=1.04)
    # Account for all sampled ground, including the spaces between fitted patches.
    covered = match >= 0
    active = covered & ~np.isin(
        reasons,
        [
            "field",
            "rock",
            "hollow",
            "pavement",
            "drain",
            "apron",
            "hold",
            "cable",
            "fixture",
            "trunk",
            "existing",
            "fuji",
            "lake",
            "surface",
            "zone",
        ],
    )
    reasons[active] = np.where(support[chosen[match[active]]], "returns", "inferred")
    mark(np.ones(len(t), bool), "spacing")
    embed = ground(extra, local)
    _require(
        np.isfinite(embed).all() and embed.min() > 0.005 and embed.max() < 0.141,
        "Low layer lost root contact",
    )
    _require(
        set(reasons) <= set(LABELS) and np.all(np.isin(reasons[chosen], COVERED)),
        "Unclassified or omitted root",
    )
    dist = Counter(reasons)
    summary = {
        "samples": len(t),
        "counts": dict(dist),
        "additional": len(chosen),
        "with_raised_returns": int(support[chosen].sum()),
        "unresolved": sum(dist[k] for k in UNKNOWN),
        "covered": sum(dist[k] for k in COVERED),
        "stem_endpoints": int(embed.size),
        "embed_m": [float(embed.min()), float(embed.max())],
        "timestamp_range": list(BANDS[name]),
        "frame": stamp["frame"],
        "origin": origin.tolist(),
    }
    log(summary)
    np.savez_compressed(
        folder / "samples.npz",
        xy=xy,
        timed=t,
        edge=d,
        left=left,
        evidence=support,
        zone=zones,
        reason=reasons,
        chosen=chosen,
    )
    ue._write(folder / "audit.json", summary)
    extra[:, 2] += origin[2]
    ue._write(folder / "cover.json", extra.tolist())
    return extra


def generate(name, trial):
    data = ue.STUDY / "field.json" if name == "Minami" else nagao.FIELD
    _require(
        sha(data) == (height.CONTROL if name == "Minami" else nagao.FIELD_SHA),
        "Different pilot",
    )
    source = ue._read(data)
    dest = ROOT / trial / name
    _require(not dest.exists(), "Use a fresh review")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp) / name
        folder.mkdir()
        audit(name, source, folder)
        folder.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial")
    parser.add_argument("sites", choices=BANDS, nargs="+")
    args = parser.parse_args()
    _require(args.trial.isidentifier(), "Invalid trial")
    for name in args.sites:
        generate(name, args.trial)
