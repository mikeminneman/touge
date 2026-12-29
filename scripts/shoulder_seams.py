"""Audit a shoulder on a reviewed local stage. Print JSON without writing any files."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import apron, render_builder, skyline_preview
from scripts import edge_review
from scripts.check_delineators import _placement
from scripts.compare_stages import _local
from touge import acr, paint_ir, project, terrain_ir
from touge.acr import _require


def _read(path):
    return json.loads(path.read_bytes())


def _display(folder, stage, visuals, source):
    """Bind the terminal ground carrier, including its compact road and paint."""
    render = folder / "render"
    info = render_builder.surface_info(folder)
    path = render / "touge_surface.glb"
    digest = info["visual_sha256"]
    _require(
        digest == visuals.get("touge_surface_sha256")
        and info["collision_sha256"] == source["collision_sha256"]
        and info["road"]["source_rows"] == source["total_rows"],
        "Wrong compact road or collision",
    )
    # In order of application. Later in-plane paint transfers and native
    # material cuts do not live in this GLB and are outside this audit.
    for layer, carrier in (
        ("apron", "apron"),
        ("gutter", "gutter"),
        ("approach_paint", "approach"),
        ("tapered_median", "tapered"),
        ("gutter_extension", "extended"),
    ):
        key = "touge_" + layer
        receipt = render / (key + ".json")
        pins = visuals.get(key, {})
        expected = pins.get("sha256", visuals.get(key + "_sha256"))
        _require(receipt.is_file() == bool(expected), "Missing or extra " + key)
        if not expected:
            continue
        record = _read(receipt)
        before, after = (
            ("surface_sha256", "refined_sha256")
            if layer == "apron"
            else ("input_sha256", "surface_sha256")
        )
        path = render / ("touge_" + carrier + "_surface.glb")
        _require(
            project.sha(receipt) == expected
            and record["stage"] == stage["id"]
            and record["stage_sha256"] == source["stage_sha256"]
            and record["collision_sha256"] == source["collision_sha256"]
            and record["collision_changed"] is False
            and record[before] == digest
            and project.sha(path)
            == record[after]
            == pins.get("surface_sha256", visuals.get(key + "_surface_sha256")),
            "Unregistered display layer " + key,
        )
        digest = record[after]
    raw = apron.glb(path)
    _require(len(raw[0]["meshes"][0]["primitives"]) == 3, "Unexpected surface layers")
    v, road = terrain_ir._arrays(*raw, 0, acr.CODE)
    terrain, grass = terrain_ir._arrays(*raw, 1, terrain_ir.GRASS)
    paint, lines = terrain_ir._arrays(*raw, 2, paint_ir.PAINT)
    _require(np.array_equal(v, paint), "Paint and road registration differ")
    n = info["road"]["retained_rows"]
    cols = stage["validation"]["columns"]
    _require(2 <= n <= source["total_rows"] and cols >= 2, "Invalid compact grid")
    rim = v[: n * cols].reshape(n, cols, 3)[:, [0, -1]]
    origin = stage["coordinates"]["origin"]

    def enu(a):
        return a[..., [0, 2, 1]].astype(float) * [1, -1, 1] + [
            origin["easting"],
            origin["northing"],
            0,
        ]

    return (
        digest,
        enu(rim),
        (enu(terrain), grass),
        (enu(v), np.vstack((road, lines))),
    )


def _match(full, compact):
    """Recover station numbers only from exact ordered pairs of serialized edges."""
    dist, rows = cKDTree(full.reshape(len(full), 6)).query(
        compact.reshape(len(compact), 6)
    )
    _require(
        np.all(dist == 0)
        and rows[0] == 0
        and rows[-1] == len(full) - 1
        and np.all(np.diff(rows) > 0),
        "Unregistered compact rim",
    )
    return rows


def _band(stations, rim, guide, side, inboard, outboard):
    """Use the same physical strip on both meshes, independent of row reduction."""
    lo, hi = guide
    _require(
        np.isfinite([lo, hi, inboard, outboard]).all()
        and stations[0] < lo < hi < stations[-1]
        and side in edge_review.SIDES
        and min(inboard, outboard) > 0,
        "Expected an interior guide interval and positive shoulder widths",
    )
    # Interpolate all physical rows and both endpoints, including sharp bends.
    s = np.r_[lo, stations[(stations > lo) & (stations < hi)], hi]
    edges = np.stack(
        [np.interp(s, stations, col) for col in rim.reshape(len(rim), 6).T], axis=1
    ).reshape(-1, 2, 3)
    edge, other = edges.transpose(1, 0, 2)
    if side == "left":
        edge, other = other, edge
    delta = edge - other
    delta[:, 2] = 0
    width = np.linalg.norm(delta, axis=1)
    _require(np.all(width > inboard), "Band crosses opposite rim")
    unit = delta / width[:, None]
    polygon = np.vstack((edge - unit * inboard, (edge + unit * outboard)[::-1]))
    _require(sh.Polygon(polygon[:, :2]).is_valid, "Folded shoulder band")
    return polygon


def _crop(mesh, lo, hi):
    """Reject only triangles wholly outside the same side of the search box."""
    v, f = mesh
    ids = np.arange(len(f))
    for k in (0, 1):
        x = v[f[ids], k]
        ids = ids[(x.min(axis=1) <= hi[k]) & (x.max(axis=1) >= lo[k])]
    return v[f[ids]]


def _key(a, b):
    return tuple(sorted((tuple(a), tuple(b))))


def inspect(ground, pavement, band, rim_edges, *, placed=False):
    """Check covered area in plan and opposite directed edges in exact XYZ.

    Ground and pavement include a halo of neighbouring triangles. Only faces
    touching the band trigger checks, but their mates may lie just outside it.
    """
    boundary = sh.Polygon(band[:, :2])
    tri = np.vstack((ground, pavement))
    _require(
        boundary.is_valid and boundary.area > 0 and np.isfinite(tri).all(),
        "Invalid geometry",
    )
    polygons = sh.polygons(tri[:, :, :2])
    active = sh.intersects(polygons, boundary)
    _require(active.any(), "No surface in band")
    faces = polygons[active]
    cover = sh.union_all(faces)
    missing = float(boundary.difference(cover).area)
    overlap = max(0.0, float(sh.area(faces).sum() - cover.area))
    mates = defaultdict(list)
    for i, (a, b, c) in enumerate(tri):
        for u, v in ((a, b), (b, c), (c, a)):
            mates[_key(u, v)].append((i, tuple(u) < tuple(v)))
    checked = unpaired = misdirected = 0
    shared = set()
    for key, entries in mates.items():
        if not any(active[i] for i, _ in entries):
            continue
        checked += 1
        if len(entries) != 2:
            unpaired += 1
            continue
        (i, d), (j, e) = entries
        if d == e:
            misdirected += 1
        elif (i < len(ground)) != (j < len(ground)):
            shared.add(key)
    expected = {_key(a, b) for a, b in rim_edges}
    _require(len(expected) == len(rim_edges) > 0, "Missing or repeated rim segment")
    pairs = len(shared & expected)
    a, b, c = tri[active].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    # East/north/up changes handedness when mapped to the placed engine axes.
    winding = int(np.sum(normals[:, 2] * (-1 if placed else 1) <= 0))
    lengths = np.linalg.norm(normals, axis=1)
    up = np.divide(
        abs(normals[:, 2]), lengths, out=np.zeros_like(lengths), where=lengths > 0
    )
    longest = np.maximum.reduce(
        [np.linalg.norm(x - y, axis=1) for x, y in ((a, b), (b, c), (c, a))]
    )
    altitude = np.divide(
        lengths, longest, out=np.zeros_like(lengths), where=longest > 0
    )
    is_ground = np.flatnonzero(active) < len(ground)
    # Do not discard steep faces. A height-query cutoff is not a hole.
    return {
        "ok": unpaired == misdirected == winding == 0
        and pairs == len(expected)
        and max(missing, overlap) <= 1e-8,
        "edges_checked": checked,
        "unpaired_edges": unpaired,
        "same_direction_edges": misdirected,
        "bad_winding_or_vertical": winding,
        "rim_edges": len(expected),
        "paired_rim_edges": pairs,
        "uncovered_m2": missing,
        "overlap_m2": overlap,
        "ground_faces": int(is_ground.sum()),
        "steep_ground_faces_up_below_0_3": int(np.sum(is_ground & (up < 0.3))),
        "max_slope_deg": float(np.degrees(np.arccos(np.clip(up.min(), 0, 1)))),
        "min_ground_triangle_altitude_m": float(altitude[is_ground].min())
        if is_ground.any()
        else None,
    }


def _audit(meshes, band, rim, station, guide, side, transform):
    # Retain a full ring around the test. Extend the crop for any long face
    # which intersects the band but could have a neighbour outside the halo.
    lo, hi = np.asarray(sh.Polygon(band[:, :2]).bounds).reshape(2, 2)
    low, high = lo - 1, hi + 1
    local = [_crop(mesh, low, high) for mesh in meshes]
    box = sh.box(*(lo - 0.01), *(hi + 0.01))
    touching = np.vstack(local)
    xy = touching[sh.intersects(sh.polygons(touching[:, :, :2]), box), :, :2]
    _require(len(xy) > 0, "No local surface")
    if np.any(xy < low) or np.any(xy > high):
        local = [
            _crop(mesh, xy.min((0, 1)) - 0.01, xy.max((0, 1)) + 0.01) for mesh in meshes
        ]
    boundary = rim[:, edge_review.SIDES.index(side)]
    use = (station[:-1] < guide[1]) & (station[1:] > guide[0])
    seam = np.stack([boundary[:-1][use], boundary[1:][use]], 1)
    args = (*local, band, seam)
    return {
        "source": inspect(*args),
        "placed": inspect(*map(transform, args), placed=True),
    }


def review(manifest, guide, side, inboard=0.55, outboard=1.25, data=Path("data")):
    paths = _read(manifest)
    folder = _local(manifest.parent, paths["prepared"])
    report_path = _local(manifest.parent, paths["report"])
    report = _read(report_path)
    skyline_preview.review_checks(report, reference=True)
    stage = _read(folder / "stage.json")
    _require(
        stage["id"] == report["stage"] and paths.get("compact") is True,
        "Expected matching compact stage and report",
    )
    source, station, rim, ground, pavement = edge_review._control(folder, data)
    band = _band(station, rim, guide, side, inboard, outboard)
    origin = stage["coordinates"]["origin"]
    move = np.array([origin["easting"], origin["northing"], 0])
    place = _placement(report["placement"])

    def transform(points):
        xyz = ((points - move) * [1, -1, 1])[..., [0, 2, 1]]
        return place(xyz).astype(float) / 100

    physics = _audit((ground, pavement), band, rim, station, guide, side, transform)
    del ground, pavement
    digest, display, ground, pavement = _display(
        folder, stage, report["cell"]["visuals"], source
    )
    selected = _match(rim, display)
    visual = _audit(
        (ground, pavement), band, display, station[selected], guide, side, transform
    )
    return {
        "schema": 1,
        "stage": source["stage"],
        "frame": source["frame"],
        "collision_sha256": source["collision_sha256"],
        "surface_sha256": digest,
        "stage_sha256": source["stage_sha256"],
        "report_sha256": project.sha(report_path),
        "guide_m": list(guide),
        "side": side,
        "inboard_m": inboard,
        "outboard_m": outboard,
        "collision": physics,
        "display": visual,
        "ok": all(r["ok"] for layer in (physics, visual) for r in layer.values()),
        "credit": source["credit"],
        "limits": "Prepared GLB surfaces before late material cuts. No runtime, road-width or height accuracy claim. Slopes and thickness are diagnostics only.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Reviewed local paths.json")
    parser.add_argument(
        "--guide", nargs=2, type=float, required=True, metavar=("START", "END")
    )
    parser.add_argument("--side", choices=edge_review.SIDES, required=True)
    parser.add_argument("--inboard", type=float, default=0.55)
    parser.add_argument("--outboard", type=float, default=1.25)
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    result = review(
        args.manifest, args.guide, args.side, args.inboard, args.outboard, args.data
    )
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
