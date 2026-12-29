"""Generate a local, read-only survey diagnostic of an inferred cable on a bank."""

import argparse
import hashlib
import json
import re
import sys
import tomllib
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

from touge import (
    acr,
    margins,
    paint_ir,
    project,
    road,
    roadside,
    survey,
    terrain,
    terrain_ir,
    width,
)
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "routes" / "skyline.cable-depth.toml"
PAGE = Path(__file__).with_suffix(".html")
sys.path.insert(0, str(ROOT))
try:
    from integrations import apron, rail_occlusion, visual_chords
finally:
    sys.path.pop(0)


def read(path):
    return json.loads(path.read_bytes())


def _check_frame(stage, archive, ride, cfg):
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    _require(
        stage["id"] == archive["project"] == ride["project"] == cfg["project"]
        and stage["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and archive["frame"] == ride["frame"] == cfg["frame"]
        and archive["archive"] == cfg["archive"]
        and np.array_equal(origin, archive["origin"][:2])
        and np.array_equal(origin, ride["origin"][:2]),
        "Wrong cable archive, origin or ride frame",
    )
    return origin


def _prepared(path, archive):
    prepared = (path.parent / read(path)["prepared"]).resolve(strict=True)
    for name in ("stage.json", "collision.glb", "render/touge_approach_surface.glb"):
        _require(
            project.sha(prepared / name) == archive["hashes"][name],
            "Changed cable archive geometry",
        )
    return prepared


def _strands(stage, row, cfg):
    name = "touge_side_" + hashlib.sha256(cfg["candidate"].encode()).hexdigest()[:15]
    _require(
        row["status"] == "placed"
        and row["prefix"] == name
        and row["id"] == cfg["candidate"]
        and row["category"] == "guardrail"
        and row["posts"] + 4 == row["strips"]
        and len(row["segments"]) == 1
        and row["omitted_m"] == 0,
        "Unsupported or replaced cable",
    )
    objects = stage["objects"]
    transforms = {
        item["template"]: item["transform"]
        for item in objects["instances"]
        if item["template"].startswith(name + "_")
    }
    _require(
        len(transforms)
        == row["strips"]
        == sum(
            item["template"].startswith(name + "_") for item in objects["instances"]
        ),
        "Missing or duplicate cable elements",
    )
    strips = [
        rail_occlusion._strip(objects, transforms, f"{name}_{k}")
        for k in range(row["strips"])
    ]
    cables = np.stack([line for role, line, _ in strips if role == "cable"])
    posts = np.stack([line[:-1].mean(0) for role, line, _ in strips if role == "post"])
    xz = cables[0, :, ::2]
    dist, idx = cKDTree(xz).query(posts[:, ::2])
    _require(
        len(posts) == row["posts"]
        and len(cables) == 4
        and np.max(abs(cables[:, :, ::2] - xz)) < 1e-6
        and (np.diff(cables[:, :, 1], axis=0) > 0).all()
        and (dist < visual_chords.POST_TOL).all()
        and (np.diff(idx) > 0).all(),
        "Changed strand order or support locations",
    )
    return cables, posts


def _mesh(path, xz):
    """Crop only after resolving the original indexed positions of each primitive."""
    doc, raw = apron.glb(path)
    low, high = xz.min(0) - 4, xz.max(0) + 4
    points, triangles = [], []
    size = 0
    for index, material in ((1, terrain_ir.GRASS), (0, acr.CODE), (2, paint_ir.PAINT)):
        v, f = terrain_ir._arrays(doc, raw, index, material)
        near = ((v[:, ::2] > low) & (v[:, ::2] < high)).all(1)
        ids, remap = np.unique(f[near[f].any(1)].ravel(), return_inverse=True)
        points.append(v[ids].astype(float))
        triangles.append(size + remap.reshape(-1, 3))
        size += len(ids)
    return np.vstack(points), np.vstack(triangles)


def _ride_station(local, ride):
    """Ride projection in horizontal east and north offsets from the stage origin."""
    path = np.asarray(ride["path"])
    tangent = np.gradient(path[:, 1:3], axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    _, i = cKDTree(path[:, 1:3]).query(local)
    return path[i, 7] + ((local - path[i, 1:3]) * tangent[i]).sum(1)


def _profiles(cables, meshes, ride):
    """Every change of supporting triangle on the original ordered upper strand."""
    xz = cables[0, :, ::2]
    spans = np.linalg.norm(np.diff(xz, axis=0), axis=1)
    _require((spans > 0.0001).all(), "Collapsed cable segment")
    axis = np.r_[0, np.cumsum(spans)]
    boundaries = {}
    for name, mesh in meshes.items():
        cuts = visual_chords._knots(xz[:-1], xz[1:], mesh)
        distances = np.concatenate(
            [axis[k] + row[:, 0] * spans[k] for k, row in enumerate(cuts)]
        )
        boundaries[name] = distances, np.concatenate([row[:, 1] for row in cuts])
    distance = np.unique(np.concatenate([k for k, _ in boundaries.values()]))
    # Independently clipped mesh seams can differ by a few floating-point
    # units at the same endpoint. The knot routine has already checked both
    # incident planes; keep one sample within one nanometre of that vertex.
    distance = distance[np.r_[True, np.diff(distance) > 1e-9]]
    floors = {name: np.interp(distance, *value) for name, value in boundaries.items()}
    xy = np.column_stack([np.interp(distance, axis, col) for col in xz.T])
    heights = np.column_stack([np.interp(distance, axis, row[:, 1]) for row in cables])
    guide = _ride_station(xy * [1, -1], ride)
    _require(
        np.isfinite(guide).all() and (np.diff(guide) > 0).all(),
        "Nonmonotonic cable ride projection",
    )
    return distance, guide, xy, heights, floors


def _survey(folder, cfg):
    section = cfg["section"]
    _require(re.fullmatch(r"[a-z0-9_-]+", section), "Invalid section name")
    base = folder / "processed" / section
    with np.load(base / "road.npz") as f:
        fit = {
            k: f[k]
            for k in ("s", "arc", "xy", "z", "bank", "crown", "edges", "line", "flags")
        }
    features = read(base / "roadside.geojson")["features"]
    matched = [q for q in features if q["id"] == cfg["candidate"]]
    _require(len(matched) == 1, "Missing or repeated survey inference")
    feature = matched[0]
    p = feature["properties"]
    _require(
        width.frame_id(fit) == p["frame"] == cfg["section_frame"]
        and p["method"] == "raised_return_continuation"
        and p["side"] == "left"
        and p["anchor_ids"] == [],
        "Changed detector frame or inferred status",
    )
    return fit, feature


def _points(folder, cfg, xy):
    """Read the pinned airborne archive in file order. Keep the scan identity."""
    code = cfg["sheet"]
    _require(re.fullmatch("[0-9A-Z]{8}", code), "Invalid airborne sheet")
    path = (
        folder
        / "raw/2019/LP/Ground"
        / code[:2]
        / code[2:4]
        / code[4:6]
        / (code + ".zip")
    )
    _require(project.sha(path) == cfg["ground_sha256"], "Changed airborne sheet")
    pieces = []
    with (
        zipfile.ZipFile(path) as archive,
        archive.open(code + ".las") as src,
        laspy.open(src) as las,
    ):
        low, high = (
            np.array([xy.min(0) - 15, xy.max(0) + 15]) - las.header.offsets[:2]
        ) / las.header.scales[:2]
        for block in las.chunk_iterator(400_000):
            keep = (
                (block.X >= low[0])
                & (block.X <= high[0])
                & (block.Y >= low[1])
                & (block.Y <= high[1])
            )
            if keep.any():
                part = block[keep]
                pieces.append(
                    np.c_[
                        part.x,
                        part.y,
                        part.z,
                        part.classification,
                        part.point_source_id,
                        part.return_number,
                        part.number_of_returns,
                    ]
                )
    _require(pieces, "No observations at registered cable")
    return np.vstack(pieces)


def _trace(fit, feature, points, cfg):
    """Re-run the original detector before attributing its footing observations."""
    props = feature["properties"]
    arc = fit["arc"]
    rows = np.flatnonzero(
        (arc >= props["start_m"] - 0.0001) & (arc <= props["end_m"] + 0.0001)
    )
    take, j, offset, dz = margins._project(fit, points, roadside.RADIUS)
    left = offset > 0
    j, offset, dz = j[left], offset[left], dz[left]
    classes = points[take[left], 3]
    d, base, height = roadside._sparse_rail(fit, 1, j, offset, dz, classes)
    keep = rows[np.isfinite(d[rows])]
    floor = fit["z"] + fit["bank"] * d + fit["crown"] * d**2 + base
    normal = road.frame(fit["xy"])[1]
    rebuilt = roadside._feature(
        fit, cfg["section_frame"], normal, 1, keep, d, floor, height, anchors={}
    )
    _require(
        rebuilt["geometry"]["type"] == feature["geometry"]["type"]
        and np.array_equal(
            rebuilt["geometry"]["coordinates"], feature["geometry"]["coordinates"]
        )
        and rebuilt["properties"] == props,
        "Cable detector no longer matches reviewed inference",
    )
    index = np.flatnonzero(fit["s"] == cfg["base_sample_m"])
    _require(len(index) == 1 and index[0] in keep, "Missing inferred base sample")
    i = index[0]
    # Reconstruct the exact 5-bin support window used by roadside._sparse_rail.
    support = (
        (classes == 2)
        & (abs(dz) <= 0.30)
        & (abs(arc[j] - arc[i]) <= 1.75)
        & (abs((offset / margins.BIN).astype(int) - int(d[i] / margins.BIN)) <= 2)
    )
    _require(
        support.sum() >= 4 and abs(dz[support].mean() - base[i]) < 1e-6,
        "Changed footing support",
    )
    corners = np.array(feature["geometry"]["coordinates"])
    xy = np.column_stack(survey.FWD.transform(*corners[:, :2].T))
    lateral = ((xy - fit["xy"][rows]) * normal[rows]).sum(1)
    return (
        fit["s"][rows],
        lateral,
        {
            "support": int(support.sum()),
            "roadward_cm": np.round(
                np.array([d[i] - offset[support].max(), d[i] - offset[support].min()])
                * 100,
                1,
            ).tolist(),
            "score": props["confidence"],
            "echo_rows": props["echo_rows"],
            "flags": props["flagged_width_rows"],
        },
    )


def _cache(points):
    """One actual class-2 sample nearest each 50 cm cell centre, first tie wins."""
    cells = np.floor(points[:, :2] * 2).astype(int)
    error = ((points[:, :2] * 2 - cells - 0.5) ** 2).sum(1)
    order = np.lexsort((np.arange(len(points)), error, cells[:, 1], cells[:, 0]))
    first = np.r_[True, np.any(np.diff(cells[order], axis=0) != 0, axis=1)]
    return points[order[first]]


def _crossings(distance, guide, separation, posts):
    """Exact piecewise linear intervals under terrain, clipped to a single bay."""
    low, high = np.interp(posts, guide, distance)
    boundaries = np.unique(
        np.r_[low, distance[(distance > low) & (distance < high)], high]
    )
    diff = np.interp(boundaries, distance, separation)
    _require(diff[0] > 0 and diff[-1] > 0, "Top edge buried at support")
    roots = np.flatnonzero(np.diff((diff < 0).astype(int)))
    crossings = boundaries[roots] - diff[roots] * (
        boundaries[roots + 1] - boundaries[roots]
    ) / (diff[roots + 1] - diff[roots])
    return [
        {
            "viewer_m": np.interp([a, b], distance, guide).tolist(),
            "length_m": float(b - a),
        }
        for a, b in crossings.reshape(-1, 2)
    ]


def _sample(points, xy):
    return terrain.interpolate(cKDTree(points[:, :2]), points[:, 2], xy[None])[0][0]


def _diagnose(fit, feature, pts, origin, cfg, display, focus):
    station, lateral, info = _trace(fit, feature, pts, cfg)
    i, ds, d = road.project(fit["xy"], pts)
    s = fit["s"][i] + ds
    offset = d - np.interp(s, station, lateral)
    ground = pts[:, 3] == 2
    a, b = cfg["survey_range_m"]
    lo, hi = cfg["bed_offset_m"]
    use = ground & (s >= a) & (s < b) & (offset >= lo) & (offset < hi)
    bed = pts[use]
    _require(
        len(bed) and set(bed[:, 4]) == set(cfg["strips"]),
        "Trough lacks both flight strips",
    )
    predicted = rail_occlusion._floor((bed[:, :2] - origin) * [1, -1], *display)
    cache = _cache(pts[ground, :3])
    uncached = cKDTree(cache).query(bed[:, :3])[0] > 1e-7
    _require(uncached.any(), "No independent cache exclusions")
    # Identify the dominant vertex without changing the live TIN. Recover its
    # barycentric weight using a one-hot height field on the same triangles.
    v, faces = display
    vertex = int(cKDTree(v[:, ::2]).query(focus)[1])
    probe = v.copy()
    probe[:, 1] = 0
    probe[vertex, 1] = 1
    weight = rail_occlusion._floor(focus[None], probe, faces)[0]
    xy = v[vertex, ::2] * [1, -1] + origin
    base = _sample(cache, xy)
    _require(
        weight > 0.5 and abs(base - v[vertex, 1]) < 0.0001,
        "Terrain cache does not reproduce dominant vertex",
    )
    split = [
        float(_sample(pts[ground & (pts[:, 4] == key), :3], xy))
        for key in cfg["strips"]
    ]
    info.update(
        bed_points=len(bed),
        fill_m=float(np.median(predicted - bed[:, 2])),
        uncached_points=int(uncached.sum()),
        uncached_fill_m=float(np.median((predicted - bed[:, 2])[uncached])),
        vertex_weight=float(weight),
        vertex_z_m=float(v[vertex, 1]),
        by_strip_m=split,
        full_density_z_m=float(_sample(pts[ground, :3], xy)),
    )
    return info, s, offset


def _section(xz, guides, height, fit, meshes, origin, points, alternatives):
    centre = xz * [1, -1] + origin
    i, ds, d = road.project(fit["xy"], centre[None])
    i = int(i[0])
    t, n = road.frame(fit["xy"])
    fwd, normal = t[i], n[i]
    grade = np.gradient(fit["z"], fit["arc"])[i]
    local = points[:, :2] - centre
    along = local @ fwd
    across = local @ normal
    z = points[:, 2] - grade * along
    slab = abs(along) <= 0.38
    ground = slab & (points[:, 3] == 2) & (abs(across) <= 0.12)
    show = (
        slab
        & (across >= -1.75)
        & (across <= 1.51)
        & (z >= height[-1] - 1.24)
        & (z <= height[-1] + 1.34)
    )
    data = np.column_stack([across[show], z[show], points[show][:, [4, 3, 5, 6]]])
    lo, hi = -1.8, 1.5
    axis = normal * [1, -1]
    cuts = {}
    for key, mesh in meshes.items():
        trace = visual_chords._knots(
            (xz + axis * lo)[None], (xz + axis * hi)[None], mesh
        )[0]
        cuts[key] = trace * [hi - lo, 1] + [lo, 0]
    band = np.linspace(-1.66, 1.45, 102)
    samples = centre + band[:, None] * normal
    tin = np.column_stack([band, *[a(samples) for a in alternatives]])
    _require(np.isfinite(tin).all(), "Unbounded strip comparison")
    return {
        "s": round(float(guides), 5),
        "guide": round(float(fit["s"][i] + ds[0]), 5),
        "en": centre.round(3).tolist(),
        "cables": height.round(5).tolist(),
        "top": float(height[-1]),
        "display": float(np.interp(0, *cuts["display"].T)),
        "collision": float(np.interp(0, *cuts["collision"].T)),
        "points": data.round(4).tolist(),
        "edge": round(float(fit["edges"][i, 1] - d[0]), 4),
        "terrain": {k: v.round(5).tolist() for k, v in cuts.items()},
        "n0": int(ground.sum()),
        "alt": tin.round(4).tolist(),
    }


def generate(paths, *, root=ROOT, cfg=None):
    cfg = tomllib.loads(CONFIG.read_text(encoding="utf8")) if cfg is None else cfg
    folder = root / "data"
    demo = root / "site/generated/projects" / cfg["project"]
    archive = read(demo / "history" / f"b{cfg['archive']}" / "index.json")
    ride = read(demo / "ride/index.json")
    ir = _prepared(paths, archive)
    stage = read(ir / "stage.json")
    origin = _check_frame(stage, archive, ride, cfg)
    registered = [
        row
        for row in read(ir / "roadside-review.json")
        if row["id"] == cfg["candidate"]
    ]
    _require(len(registered) == 1, "Missing or repeated cable review")
    cables, posts = _strands(stage, registered[0], cfg)
    meshes = {
        k: _mesh(ir / path, cables[0, :, ::2])
        for k, path in (
            ("display", "render/touge_approach_surface.glb"),
            ("collision", "collision.glb"),
        )
    }
    distance, guide, xy, heights, floors = _profiles(cables, meshes, ride)
    _require(
        len(cfg["posts"]) == 2
        and 1 <= cfg["posts"][0] == cfg["posts"][1] - 1 < len(posts),
        "Invalid cable bay",
    )
    supports = _ride_station(posts[np.asarray(cfg["posts"]) - 1, ::2] * [1, -1], ride)
    low, high = cfg["viewer_range_m"]
    _require(
        guide[0] < low < supports[0] < supports[1] < high < guide[-1],
        "Unregistered cable window",
    )
    separation = heights[:, 3] - floors["display"]
    deepest = int(
        np.argmin(
            np.where((guide > supports[0]) & (guide < supports[1]), separation, np.inf)
        )
    )
    focus = guide[deepest]
    crossings = _crossings(distance, guide, separation, supports)
    _require(separation[deepest] < 0 and crossings, "Expected cable crossing missing")
    fit, feature = _survey(folder, cfg)
    pts = _points(folder, cfg, xy * [1, -1] + origin)
    info, s, offset = _diagnose(
        fit, feature, pts, origin, cfg, meshes["display"], xy[deepest]
    )
    _require(
        cfg["strips"] == [146, 147]
        and cfg["posts"] == [10, 11]
        and len(crossings) == 2
        and info["support"] == 4
        and info["roadward_cm"][0] > 0
        and info["fill_m"] > 0,
        "Survey no longer matches this interpretation",
    )
    a, b = cfg["survey_range_m"]
    local = (s > a - 6) & (s < b + 5) & (abs(offset) < 3.2)
    observations = pts[local]
    _require(
        set(observations[:, 4]) == set(cfg["strips"])
        and set(observations[:, 3]) <= {1, 2},
        "Unexpected point classes or flight strips",
    )
    alternatives = []
    for key in cfg["strips"]:
        sub = observations[(observations[:, 4] == key) & (observations[:, 3] == 2)]
        alternatives.append(LinearNDInterpolator(sub[:, :2], sub[:, 2]))
    positions = np.unique(np.r_[np.arange(low, high + 0.01, 0.05), focus, supports])
    rows = []
    for station in positions:
        xz = np.array([np.interp(station, guide, vec) for vec in xy.T])
        h = np.array([np.interp(station, guide, z) for z in heights.T])
        rows.append(
            _section(xz, station, h, fit, meshes, origin, observations, alternatives)
        )
    index = int(np.argmin(abs(positions - focus)))
    _require(
        all(abs(rows[index][k] - v[deepest]) < 0.0001 for k, v in floors.items()),
        "Cable cross-section does not intersect the registered mesh",
    )
    trend = (guide >= low - 0.6) & (guide <= high + 0.6)
    return {
        "schema": 1,
        "archive": archive["archive"],
        "sheet": cfg["sheet"],
        "frame": cfg["frame"],
        "source_frame": cfg["section_frame"],
        "candidate": cfg["candidate"],
        "ground_sha256": cfg["ground_sha256"],
        "crossings": crossings,
        "diagnostic": info,
        "focus": index,
        "positions": positions.tolist(),
        "posts": supports.round(5).tolist(),
        "stations": rows,
        "trend": np.c_[
            guide[trend],
            floors["display"][trend],
            floors["collision"][trend],
            heights[trend, 3],
        ]
        .round(6)
        .tolist(),
        "credit": "Shizuoka Prefecture via AIGID, Virtual Shizuoka FY2019 LP Ground, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ (processed by Touge). Guide © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright",
    }


def write(output, data):
    """Emit only generated local evidence and a static copy of the reviewed page."""
    page = PAGE.read_bytes()
    payload = json.dumps(
        data, allow_nan=False, ensure_ascii=False, separators=(",", ":")
    ).encode("utf8")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as tmp:
        for name, raw in (("evidence.json", payload), ("index.html", page)):
            path = Path(tmp) / name
            path.write_bytes(raw)
            path.replace(output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--paths", type=Path, required=True, help="Matching private build paths.json"
    )
    args = parser.parse_args()
    output = ROOT / "site/generated/projects/skyline/cable-depth"
    data = generate(args.paths)
    write(output, data)
    print(
        json.dumps(
            {"sections": len(data["stations"]), "crossings": data["crossings"]},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
