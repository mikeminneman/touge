"""Augment a verge_corridor pair on surveyed banks outside reviewed toll aprons.

Local visual proposals only, in ENU metres from the EPSG:6676 survey origin.
Keep the original survey Z. No changes to stage inputs or road geometry.
"""

import argparse
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import aprons, scenery
from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron
from integrations import verge_corridor as vc

# Browser cards cost 6 and 10 triangles per grass and leaf clump respectively.
TRIANGLES_PER_TOLL = 1680


def _registered_pair(pair, preview):
    """A multi-material preview can retain identical stage and collision digests."""
    low, high = (vc._read(pair / name) for name in ("lean.json", "mixed.json"))
    index = vc._read(preview / "index.json")
    common = (
        "project",
        "frame",
        "axes",
        "origin",
        "length",
        "total",
        "seed",
        "hashes",
        "windows_guide_m",
        "runs",
        "targets",
    )
    _require(
        low["profile"] == "lean"
        and high["profile"] == "mixed"
        and all("bank_trial" not in p for p in (low, high))
        and all(low[k] == high[k] for k in common)
        and all(index[k] == low[k] for k in common[:5])
        and low["hashes"].get("index.json") == sha(preview / "index.json")
        and low["targets"],
        "Expected an original nested pair from this preview with surveyed targets",
    )
    vc._targets(None, low["targets"], low["frame"], {})
    _require(
        index.get("surface") == "visual"
        and "render/touge_apron.json" in index["hashes"]
        and sum(m["name"] == "touge_apron" for m in index["meshes"]) == 1,
        "A compact preview with registered apron faces is required",
    )
    members = []
    for p in (low, high):
        rows = np.asarray(p["sites"], float)
        _require(
            rows.ndim == 2
            and rows.shape[1] == 9
            and rows.shape[0] > 0
            and np.isfinite(rows).all()
            and np.isin(rows[:, 5], [0, 1, 2]).all()
            and (rows[:, 3:5] > 0).all()
            and (np.diff(rows[:, 7]) >= 0).all()
            and np.isin(rows[:, 8], np.arange(len(p["runs"]))).all(),
            "Invalid baseline plant records",
        )
        keys = set(map(tuple, p["sites"]))
        _require(
            len(keys) == len(rows) == sum(p["stats"]["counts"]),
            "Duplicate or missing sites",
        )
        members.append(keys)
    _require(members[0] <= members[1], "Lean must be a subset of Mixed")
    return low, high, index


def _same_mesh(mesh, xyz, faces):
    """Packed preview streams trim unreferenced vertices in ascending order."""
    ids, positions = np.unique(faces.ravel(), return_inverse=True)
    _require(
        np.array_equal(xyz[ids].astype("<f4"), mesh[0])
        and np.array_equal(positions, mesh[1].ravel()),
        "Preview partition differs from the registered display surface",
    )


def _painted(prepared, index):
    """A painted approach must be present in both the prepared and packed TIN."""
    from integrations import approach_paint as paint

    record = f"render/{paint.LAYER}.json"
    surface = "render/" + paint.SURFACE
    active = (prepared / record).is_file()
    pins = index.get("hashes", {})
    _require(
        active
        == (prepared / surface).is_file()
        == (record in pins)
        == (surface in pins)
        == ("approach_paint" in index)
        and sum(m["name"] == paint.LAYER for m in index.get("meshes", ()))
        == int(active),
        "Missing or unexpected approach partition",
    )
    if active:
        _require(
            pins[record] == index["approach_paint"]["sha256"] == sha(prepared / record)
            and pins[surface] == sha(prepared / surface),
            "Stale approach preview",
        )
    return active


def _island_finish(prepared, index):
    """Only a fully registered setback can remove faces from planting ground."""
    from integrations import island_finish

    manifest = "render/" + island_finish.MANIFEST
    binary = "render/" + island_finish.TIN
    pins = index.get("hashes", {})
    active = (prepared / manifest).is_file()
    _require(
        active
        == (prepared / binary).is_file()
        == (manifest in pins)
        == (binary in pins)
        == ("island_finish" in index)
        and sum(m["name"] == "touge_island_setback" for m in index.get("meshes", ()))
        == int(active),
        "Missing or unexpected island setback partition",
    )
    if active:
        info = index["island_finish"]
        _require(
            pins[manifest] == info.get("sha256") == sha(prepared / manifest)
            and pins[binary] == info.get("binary_sha256") == sha(prepared / binary),
            "Stale island finish preview",
        )
    return active


def _tapered(prepared, index):
    """A registered, post-island cut also changes the grass available to plants."""
    from integrations import median_review as mr

    pins = index.get("hashes", {})
    info = mr.registration(prepared)
    _require(
        (info is not None)
        == (mr.REGISTER in pins)
        == (mr.SURFACE in pins)
        == ("tapered_median" in index),
        "Missing or unexpected median partition",
    )
    if info is not None:
        _require(
            index["tapered_median"] == mr.summary(info)
            and pins[mr.REGISTER] == info["sha256"]
            and pins[mr.SURFACE] == info["surface_sha256"]
            and _painted(prepared, index)
            and _island_finish(prepared, index)
            and info["approach_sha256"] == index["approach_paint"]["sha256"]
            and info["island_sha256"] == index["island_finish"]["sha256"]
            and sum(m["name"] == mr.KERB for m in index["meshes"]) == 1,
            "Stale median preview",
        )
    return info


def _median_triangles(preview, index, median):
    """Only the appended one-sided faces are reassigned terrain."""
    from integrations import median_review as mr

    v, f = vc.verge_sites._mesh(preview, index, mr.KERB)
    count = median["concrete_triangles"]
    _, original = median["strip_ranges"][mr.KERB]
    _require(
        0 < count < len(f) == original - median["removed"][mr.KERB] + count,
        "Wrong packed median count",
    )
    return v[f[-count:]]


def _island_slots(prepared, preview, index, xyz, faces, keep, z0, *, median=None):
    """Replay on the final display TIN and verify both packed island streams."""
    from integrations import island_finish

    info, mesh, setback = island_finish.replay(prepared)
    fields = (
        "sha256",
        "binary_sha256",
        "input_grass",
        "grass",
        "setback",
        "exposed_setback_m2",
        "max_drop_m",
    )
    slots = np.asarray(info["faces"])
    _require(
        index["island_finish"] == {k: info[k] for k in fields}
        and info["collision_changed"] is False
        and slots.ndim == 1
        and slots.dtype.kind in "iu"
        and len(slots) == info["setback"] > 0
        and np.all((slots >= 0) & (slots < len(faces)))
        and len(np.unique(slots)) == len(slots)
        and keep[slots].all()
        and info["input_ground"] == info["ground"] + len(slots)
        and (
            keep.sum() == info["input_ground"]
            if median is None
            else (
                info["ground"] == median["input_ground"]
                and keep.sum() == median["output_ground"] + len(slots)
            )
        )
        and np.array_equal(
            xyz[faces[slots]].reshape(-1, 3),
            vc.stage_preview.local(setback.reshape(-1, 3), z0),
        ),
        "Invalid or overlapping island setback faces",
    )
    _same_mesh(
        vc.verge_sites._mesh(preview, index, "touge_island_setback"), xyz, faces[slots]
    )
    turf, triangles, _ = island_finish.preview_mesh(mesh, z0)
    _require(len(triangles) == info["grass"], "Wrong island grass count")
    _same_mesh(
        vc.verge_sites._mesh(preview, index, "touge_island_grass"), turf, triangles
    )
    return slots


def _apron_hits(prepared, preview, index, xy, radius):
    """Protect the entire apron under both finishes, including painted interiors."""
    layers = ["touge_apron"]
    if _painted(prepared, index):
        layers.append("touge_approach_paint")
    if _island_finish(prepared, index):
        layers.append("touge_island_setback")
    polygons = []
    median = _tapered(prepared, index)
    if median is not None:
        polygons.append(
            sh.polygons(_median_triangles(preview, index, median)[:, :, :2])
        )
    for layer in layers:
        v, f = vc.verge_sites._mesh(preview, index, layer)
        polygons.append(sh.polygons(v[f, :2]))
    return sh.STRtree(np.concatenate(polygons)).query(
        sh.points(xy), predicate="dwithin", distance=radius + 4
    )[0]


def _partition(prepared, preview, index, terrain, origin):
    """Reconcile each disjoint display stream with the last registered TIN."""
    lining = "render/touge_gutter.json"
    enabled = (prepared / lining).is_file()
    painted = _painted(prepared, index)
    median = _tapered(prepared, index)
    _require(
        (not painted or enabled)
        and (lining in index["hashes"]) == enabled
        and sum(m["name"] == "touge_gutter" for m in index["meshes"]) == int(enabled),
        "Missing or stale gutter partition",
    )
    if enabled:
        from integrations import gutter_builder

        for key in (
            lining,
            "render/touge_gutter.dds",
            "render/" + gutter_builder.SURFACE,
        ):
            _require(
                index["hashes"].get(key) == sha(prepared / key),
                "Stale gutter preview",
            )
        if median is not None:
            from integrations import tapered_median

            vertices, faces, ids, gutter, white, concrete = tapered_median.read_surface(
                prepared
            )
            _require(
                len(ids) == median["output_apron"]
                and np.isin(median["paving_faces"], ids).all()
                and np.array_equal(concrete, median["concrete_faces"]),
                "Wrong planting median assignments",
            )
        elif painted:
            from integrations import approach_paint

            vertices, faces, ids, gutter, white = approach_paint.read_surface(prepared)
        else:
            vertices, faces, ids, gutter = gutter_builder.read_surface(prepared)
    else:
        vertices, faces, ids = apron.read_surface(prepared)
        gutter = np.empty(0, dtype=int)
    xyz = vc.stage_preview.local(vertices, origin[2])
    _same_mesh(vc.verge_sites._mesh(preview, index, "touge_apron"), xyz, faces[ids])
    if painted:
        _require(
            len(white) == index["approach_paint"]["triangles"] > 0
            and not np.intersect1d(white, ids).size,
            "Invalid or overlapping approach paint",
        )
        _same_mesh(
            vc.verge_sites._mesh(preview, index, "touge_approach_paint"),
            xyz,
            faces[white],
        )
        ids = np.r_[ids, white]
    keep = np.ones(len(faces), bool)
    keep[ids] = False
    if enabled:
        _require(keep[gutter].all(), "Gutter overlaps apron partition")
        keep[gutter] = False
        _same_mesh(
            vc.verge_sites._mesh(preview, index, "touge_gutter"), xyz, faces[gutter]
        )
    if _island_finish(prepared, index):
        _require(enabled, "Island setback requires the registered gutter surface")
        if median is not None:
            _require(
                keep[concrete].all()
                and len(np.unique(concrete)) == len(concrete)
                and np.array_equal(
                    _median_triangles(preview, index, median),
                    xyz[faces[concrete]].astype("<f4"),
                ),
                "Wrong or overlapping median concrete",
            )
            keep[concrete] = False
            ids = np.r_[ids, concrete]
        slots = _island_slots(
            prepared, preview, index, xyz, faces, keep, origin[2], median=median
        )
        keep[slots] = False
        # Protect the full footprint with the apron buffer, including tucked faces.
        ids = np.r_[ids, slots]
    _same_mesh(terrain, xyz, faces[keep])
    return xyz, faces, ids


def _paving(prepared, preview, index, terrain, origin, settings, registered):
    source = prepared / "render/touge_apron.json"
    _require(
        source.is_file() and sha(source) == index["hashes"]["render/touge_apron.json"],
        "Stale apron preview",
    )
    info = vc._read(source)
    _require(
        sha(settings) == info["settings_sha256"]
        and sha(registered) == info["ground_sha256"]
        and info["refinement"]["open_interior_edges"]
        == info["refinement"]["max_shared_gap_m"]
        == 0,
        "Wrong apron settings, ground survey or topology",
    )
    _, _, areas = aprons.outlines(settings)
    _require(
        [row["id"] for row in info["areas"]] == [row["id"] for row in areas],
        "Unknown apron boundary",
    )
    xyz, faces, ids = _partition(prepared, preview, index, terrain, origin)
    footprint = sh.union_all([row["bounds"] for row in areas])
    # Reject both the full reviewed boundary and any rendered triangle outside it.
    rendered = sh.STRtree(sh.polygons(xyz[faces[ids], :2]))
    return {a["id"] for a in areas}, footprint, rendered, info


def _overlap(controls, samples, centers, cls=2):
    """Require common surveyed points for each gate at the original elevation."""
    for center in centers:

        def nearby(points, center=center):
            inside = (np.abs(points[:, 0] - center[0]) < 12) & (
                np.abs(points[:, 1] - center[1]) < 12
            )
            return points[inside]

        a, b = nearby(controls), nearby(samples)
        _require(
            min(len(a), len(b)) >= 32, f"Insufficient class {cls} returns near gate"
        )
        probe = a[:: max(1, len(a) // 256)]
        d = cKDTree(b).query(probe)[0]
        _require(
            (d < 1e-6).mean() >= 0.95,
            "Supplemental cloud does not match registered gate returns",
        )


def _returns(folder, registered, cloud, centers, origin):
    """Optionally accept a wider crop of the same surveyed sheets."""
    with np.load(cloud) as data:
        xyz, classes = data["p"], data["cls"]
    _require(
        classes.ndim == 1
        and xyz.shape == (len(classes), 3)
        and np.isfinite(xyz).all()
        and np.isin(classes, [1, 2]).all(),
        "Invalid survey returns",
    )
    if cloud.resolve() != registered.resolve():
        inventory = vc._read(folder / "cloud.json")
        extra = vc._read(cloud.with_suffix(".json"))
        _require(
            extra and all(inventory.get(k) == v for k, v in extra.items()),
            "Unregistered survey sheets",
        )
        with np.load(registered) as ref:
            p, c = ref["p"], ref["cls"]
        for label in (1, 2):
            _overlap(p[c == label], xyz[classes == label], centers, label)
    return xyz - origin, classes


def _draw(grid, guide, windows, seed):
    """Scatter into two deeper bands using the actual edges and left/right normals."""
    across = grid[:, -1, :2] - grid[:, 0, :2]
    across /= np.linalg.norm(across, axis=1)[:, None]
    chunks = []
    for area, (a, b, _) in enumerate(windows):
        for sign in (-1, 1):
            rng = np.random.default_rng((seed + area * 23 + sign) % 2**64)
            n = int((b - a) * 26)
            along = rng.uniform(a, b, n)
            depth = rng.uniform(10.44, 20.0, n)
            i = np.searchsorted(guide, along)
            key = 0 if sign < 0 else -1
            anchor = grid[i, key]
            xy = anchor[:, :2] + across[i] * (sign * depth[:, None])
            kind = (rng.random(n) < 0.58).astype(int)
            r = rng.uniform(np.where(kind, 0.59, 0.36), np.where(kind, 0.73, 0.44))
            h = rng.uniform(np.where(kind, 0.84, 0.43), np.where(kind, 1.10, 0.6))
            chunks.append(
                np.column_stack(
                    (
                        xy,
                        r,
                        h,
                        kind,
                        rng.integers(1, 2**24, n),
                        anchor[:, 2],
                        np.full(n, area),
                        np.full(n, sign),
                    )
                )
            )
    return np.vstack(chunks).T


def _observed(xy, z, points, classes):
    """Local class 2 planes anchor nearby class 1 returns without copying imagery."""
    ground = points[classes == 2]
    other = points[classes == 1]
    _require(
        len(ground) > 0 and len(other) > 0, "Missing ground or unclassified returns"
    )
    dg, jg = cKDTree(ground[:, :2]).query(xy, k=36, distance_upper_bound=1.15)
    go = np.isfinite(dg)
    jg[~go] = 0
    gdelta = ground[jg] - np.column_stack((xy, z))[:, None, :]
    A = np.concatenate([gdelta[:, :, :2], np.ones_like(gdelta[:, :, :1])], axis=2)
    A *= go[:, :, None]
    At = A.transpose(0, 2, 1)
    weights = np.linalg.solve(At @ A + np.eye(3) * 1e-7, At @ gdelta[:, :, 2:3])
    error = (gdelta[:, :, 2] - (A @ weights)[:, :, 0]) * go
    rmse = np.sqrt((error**2).sum(1) / np.maximum(go.sum(1), 1))
    plane = (go.sum(1) >= 8) & (abs(weights[:, 2, 0]) < 0.16) & (rmse < 0.13)
    # Require two-dimensional support. Returns on a single line cannot
    # determine a ground plane, even when a regularized fit looks plausible.
    centroid = A[:, :, :2].sum(1) / np.maximum(go.sum(1), 1)[:, None]
    centered = (A[:, :, :2] - centroid[:, None]) * go[:, :, None]
    plane &= np.linalg.det(centered.transpose(0, 2, 1) @ centered) > 1e-5
    plane &= (np.abs(A[:, :, :2].mean(1)) < 0.22).all(1)
    d, j = cKDTree(other[:, :2]).query(xy, k=75, distance_upper_bound=0.96)
    good = np.isfinite(d)
    j[~good] = 0
    high = other[j] - np.column_stack((xy, z))[:, None, :]
    residual = (
        high[:, :, 2]
        - weights[:, None, 2, 0]
        - (high[:, :, :2] * weights[:, None, :2, 0]).sum(2)
    )
    low = good & (residual > 0.23) & (residual < 3.4)
    elevated = good & (residual > 0.23) & (residual < 9)
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="All-NaN slice encountered", category=RuntimeWarning
        )
        p10, p90 = np.nanpercentile(
            np.where(elevated, residual, np.nan), [10, 90], axis=1
        )
    spread = p90 - p10
    counts = low.sum(1)
    # Require distributed, nonplanar raised returns at understorey height.
    quadrants = (high[:, :, 0] > 0).astype(int) + (high[:, :, 1] > 0) * 2
    occupancy = sum(((quadrants == q) & low).sum(1) >= 2 for q in range(4))
    return plane & (counts >= 12) & (spread > 0.50) & (occupancy >= 3), np.column_stack(
        [go.sum(1), abs(weights[:, 2, 0]), rmse, counts, spread, occupancy]
    )


def _select_groups(xy, radius, kind, seed, valid, cap):
    """Build close uneven groups with local spacing. Reject isolated clumps."""
    indices = np.flatnonzero(valid)
    if len(indices) == 0:
        return [], []
    rng = np.random.default_rng(seed)
    tree = cKDTree(xy[indices])
    groups, accepted = [], []
    budget = 0
    # Visit each occupied eight-metre patch once before returning to
    # dense cells. This keeps the low budget from favouring wide banks.
    shuffled = rng.permutation(indices)
    _, cell = np.unique(np.floor(xy[shuffled] / 8), axis=0, return_inverse=True)
    seen = Counter()
    rank = []
    for c in cell:
        rank.append(seen[c])
        seen[c] += 1
    for p in shuffled[np.argsort(rank, kind="stable")]:
        if accepted and np.min(np.linalg.norm(xy[accepted] - xy[p], axis=1)) < 3.0:
            continue
        proposal = []
        neighbors = indices[tree.query_ball_point(xy[p], 2.25)]
        jitter = rng.uniform(0, 0.26, len(neighbors))
        order = np.argsort(np.linalg.norm(xy[neighbors] - xy[p], axis=1) + jitter)
        for j in neighbors[order]:
            if proposal:
                rsum = radius[proposal] + radius[j]
                dist = np.linalg.norm(xy[proposal] - xy[j], axis=1)
                if (dist < rsum * 0.54).any() or (dist > rsum * 1.32).all():
                    continue
            proposal.append(int(j))
            if len(proposal) >= 8:
                break
        cost = int((kind[proposal] * 4 + 6).sum())
        if len(proposal) < 3 or budget + cost > cap:
            continue
        accepted.extend(proposal)
        budget += cost
        groups.append(proposal)
    return accepted, groups


def generate(prepared, folder, preview, pair, *, routes=Path("routes"), cloud=None):
    """Return lean, mixed and additive fill JSON documents for an independent review.

    The wider optional cloud must use the same survey tiles and unmodified LP
    returns as the compact junction data. No assumed camera or survey shifts.
    """
    prepared, folder, preview, pair, routes = map(
        Path, (prepared, folder, preview, pair, routes)
    )
    low, high, index = _registered_pair(pair, preview)
    stage, hashes, road, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, folder, preview
    )
    region, windows = vc._register_routes(stage, routes, hashes)
    zones = folder.parent / region / "vegetation.geojson"
    osm = folder.parent / region / "osm.geojson"
    hashes.update({"vegetation.geojson": sha(zones), "osm.geojson": sha(osm)})
    _require(
        all(low["hashes"].get(k) == v for k, v in hashes.items()),
        "Mismatched survey or placement inputs",
    )
    mapped = list(
        scenery.mapped(vc._read(osm)["features"], vc._read(zones)["features"])
    )
    registered = folder / "junctions/cloud.npz"
    cloud = Path(cloud) if cloud else registered
    settings = routes / (stage["id"] + ".aprons.toml")
    names, footprint, rendered, info = _paving(
        prepared, preview, index, terrain, origin, settings, registered
    )
    plazas = vc._table(routes / (stage["id"] + ".plazas.toml"))
    gates = [g["station"] for g in plazas["gate"]]
    bank_windows = [
        row
        for row in windows
        if row[2] in names and any(row[0] < m < row[1] for m in gates)
    ]
    windows.extend(vc._registration_windows(mapped, road))
    _require(
        bank_windows and windows == low["windows_guide_m"],
        "Unknown or stale access exclusions",
    )
    reserved = [row for row in windows if row not in bank_windows]
    centers = np.column_stack(
        [np.interp(gates, road["s"], coord) for coord in road["xy"].T]
    )
    rows = vc._read(prepared / "roadside-review.json")
    runs, lines, samples, gaps, openings = vc._cables(
        stage, rows, features, origin, axis
    )
    _require(
        gaps == low["stats"]["gaps"] == high["stats"]["gaps"]
        and [r["id"] for r in runs] + ["right-bank", "left-bank"]
        == [r["id"] for r in low["runs"]],
        "Stale cable or bank records",
    )
    prev = np.asarray(high["sites"])
    roots, _ = vc.verge_sites._surface(*terrain, prev[:, :2])
    _require(
        np.allclose(roots, prev[:, 2], rtol=0, atol=0.000006)
        and np.allclose(
            vc.verge_sites._station(path, prev[:, :2]), prev[:, 7], rtol=0, atol=0.00051
        ),
        "Existing roots have moved from the registered surface or timed alignment",
    )
    x, y, r, h, k, seeds, anchor, area, sign = _draw(
        grid, np.interp(axis[1], road["arc"], road["s"]), bank_windows, low["seed"]
    )
    xy = np.column_stack([x, y]).round(4)
    r, h, k = r.round(4), h.round(4), k.astype(int)
    timed = vc.verge_sites._station(path, xy)
    guide = np.interp(np.interp(timed, axis[0], axis[1]), road["arc"], road["s"])
    banks = np.ones(len(x), bool)
    mask = vc._thresholds(timed, guide, r, sign > 0, banks, openings, reserved)
    clear, pavement, cable = vc._clearance(
        grid, lines, features, origin, xy, r, k, banks
    )
    distances = sh.distance(sh.points(xy + origin[:2]), footprint) - r
    mask &= clear & (pavement > 10) & (pavement < 20) & (distances > 4)
    overlaps, _ = rendered.query(sh.points(xy), predicate="dwithin", distance=4 + r)
    mask[overlaps] = False
    mask &= vc._furniture(stage, origin, xy, r)
    _require(mask.any(), "No supported placement outside the apron")
    before = np.flatnonzero(mask)
    valid, z, buried, _, _ = vc._attach(
        terrain,
        samples,
        xy[before],
        r[before],
        h[before],
        anchor[before],
        banks[before],
    )
    terminal = np.zeros_like(r)
    terminal[before] = buried
    roots = np.full(len(x), np.nan)
    roots[before] = z.round(5)
    mask[before] = valid
    before = np.flatnonzero(mask)
    _require(len(before) > 0, "No supported uphill bank")
    evidence, stats = _observed(
        xy[before], roots[before], *_returns(folder, registered, cloud, centers, origin)
    )
    obs = np.full((len(x), stats.shape[1]), np.nan)
    obs[before] = stats
    mask[before] = evidence
    checked = np.flatnonzero(mask)
    labels = [
        row for row in mapped if row["properties"]["category"] == "vegetation_zone"
    ]
    mapped, layer = vc._vegetation(labels, origin, xy, k, np.zeros(len(x), bool))
    mask &= mapped | (layer == 0) | (layer == 3)
    prior = cKDTree(prev[:, :2])
    d, _ = prior.query(xy)
    mask &= d > r + prev[:, 3].max() + 0.5
    before_peaks = int(mask.sum())
    eyes = vc._camera(path)
    for target in low["targets"]:
        idx = np.flatnonzero(mask)
        mask[idx] = vc._sightline(
            eyes, target - origin, xy[idx], roots[idx] + h[idx], r[idx]
        )
    metadata = []
    picks = []
    for a, (lo, hi, name) in enumerate(bank_windows):
        selected = mask & (area == a) & (guide > lo + r) & (guide < hi - r)
        keep, groups = _select_groups(
            xy, r, k, low["seed"] + a, selected, TRIANGLES_PER_TOLL
        )
        picks.extend(keep)
        metadata.append(
            {
                "area": name,
                "eligible": int(selected.sum()),
                "count": len(keep),
                "groups": len(groups),
                "guide_groups_m": [round(float(guide[g[0]]), 1) for g in groups],
                "time_groups_m": [round(float(timed[g[0]]), 1) for g in groups],
                "left": int((sign[keep] > 0).sum()),
                "right": int((sign[keep] < 0).sum()),
            }
        )
    _require(picks, "No bank group passed the evidence and clearance checks")
    ids = np.array(picks)[np.argsort(timed[picks])]
    run = {
        r["side"]: j for j, r in enumerate(low["runs"]) if r["method"] == "uphill_bank"
    }
    sites = [
        [
            xj,
            yj,
            float(roots[j]),
            float(r[j]),
            float(h[j]),
            int(k[j]),
            int(seeds[j]),
            round(float(timed[j]), 3),
            run["left" if sign[j] > 0 else "right"],
        ]
        for j, (xj, yj) in zip(ids, xy[ids].tolist(), strict=True)
    ]
    evidence_keys = {
        0: "unmapped_lp",
        1: "low_lp",
        2: "grass_lp",
        3: "mapped_canopy_lp",
    }

    def count(m):
        return np.bincount(k[ids[m]], minlength=3).tolist()

    (site_index, _), apron_distance = rendered.query_nearest(
        sh.points(xy[ids]), all_matches=False, return_distance=True
    )
    actual = float((apron_distance - r[ids[site_index]]).min())
    _require(actual > 4, "Outer-bank footprint too close to paved triangles")
    fill = {
        "proposed": len(x),
        "sightline_exclusions": before_peaks - int(mask.sum()),
        "ground_pass": len(before),
        "lp_pass": len(checked),
        "areas": metadata,
        "counts": np.bincount(k[ids], minlength=3).tolist(),
        "left": count(sign[ids] > 0),
        "right": count(sign[ids] < 0),
        "triangles": int((k[ids] * 4 + 6).sum()),
        "sites": len(sites),
        "min_road_m": float(pavement[ids].min()),
        "min_apron_m": min(float(distances[ids].min()), actual),
        "min_rendered_apron_m": actual,
        "min_cable_m": float(cable[ids].min()),
        "min_buried_m": float(terminal[ids].min())
        if np.isfinite(terminal[ids]).all()
        else None,
        "min_ground_support": int(obs[ids, 0].min()),
        "max_ground_delta_m": float(obs[ids, 1].max()),
        "min_raised_support": int(obs[ids, 3].min()),
        "min_vertical_spread_m": float(obs[ids, 4].min()),
        "evidence": dict(Counter(evidence_keys[w] for w in layer[ids])),
    }
    pins = {
        "apron": index["hashes"]["render/touge_apron.json"],
        "settings": info["settings_sha256"],
        "cloud": sha(cloud),
        "refined": info["refined_sha256"],
        "registered": info["ground_sha256"],
        "lean": sha(pair / "lean.json"),
        "mixed": sha(pair / "mixed.json"),
    }
    return _augment(low, high, sites, pins, bank_windows, fill, timed[ids] - path[0, 0])


def _augment(low, high, sites, pins, bank_windows, fill, distance):
    """Add the identical bank sites to both levels without modifying the pair."""
    result = {}
    for name, baseline in [("lean", low), ("mixed", high), ("fill", None)]:
        item = dict(low if not baseline else baseline)
        item["bank_trial"] = {
            "pins": pins,
            "fill": fill,
            "guide_windows": bank_windows,
            "note": "Separate LP-supported outer-bank hypothesis only. Maintain the station exclusions for ordinary growth.",
        }
        item["sources"] = list(dict.fromkeys([*item["sources"], aprons.CREDIT]))
        item["sites"] = sorted(
            (baseline["sites"] if baseline else []) + sites, key=lambda row: row[7]
        )
        if baseline:
            stats = dict(item["stats"])
            for label in ("counts", "left", "right", "banks"):
                stats[label] = (
                    np.array(stats[label])
                    + fill["counts" if label == "banks" else label]
                ).tolist()
            stats["by_km"] = (
                np.array(stats["by_km"])
                + np.bincount(
                    (distance // 1000).astype(int),
                    minlength=len(stats["by_km"]),
                )
            ).tolist()
            stats["per_km"] = round(1000 * len(item["sites"]) / item["total"], 1)
            stats["evidence"] = dict(
                Counter(stats["evidence"]) + Counter(fill["evidence"])
            )
            stats["proposed"] += fill["proposed"]
            stats["mixed"] += len(sites)
            stats["sightline_exclusions"] += fill["sightline_exclusions"]
            for label in ("min_road_m", "min_cable_m", "min_buried_m"):
                if fill[label] is not None:
                    stats[label] = (
                        round(min(stats[label], fill[label]), 4)
                        if stats[label] is not None
                        else round(fill[label], 4)
                    )
            item["stats"] = stats
        else:
            item["stats"] = fill
            item["profile"] = "bank_trial"
        result[name] = item
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prepared", "folder", "preview", "pair", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument(
        "--cloud", type=Path, help="Optional wider cloud.npz with matching cloud.json"
    )
    args = vars(parser.parse_args())
    out = args.pop("output")
    if out.exists():
        parser.error("Choose a new output directory")
    try:
        result = generate(**args)
    except (KeyError, OSError, ValueError, IndexError, TypeError) as error:
        parser.error(f"Unsupported bank input: {error}")
    raw = {
        name: json.dumps(
            item, separators=(",", ":"), allow_nan=False, ensure_ascii=False
        ).encode()
        for name, item in result.items()
    }
    out.mkdir(parents=True, exist_ok=False)
    for name, data in raw.items():
        (out / (name + ".json")).write_bytes(data)
    print(json.dumps(result["fill"]["stats"], indent=2))


if __name__ == "__main__":
    main()
