"""Audit the forward Hakone toll departure against original LP and prepared geometry."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, aprons, project, terrain_ir, width
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import drive_clearance, median_review, plaza
    from scripts import hakone_clearance_plot as plot
    from scripts import hakone_cross_sections as hx
finally:
    sys.path.pop(0)

DEFAULT_KERB = "touge_plaza_kerb"


def _read(path):
    return json.loads(path.read_bytes())


def _hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def _stats(values):
    if not len(values):
        return None
    levels = np.percentile(values, [0, 50, 95, 100])
    return {
        k: float(v)
        for k, v in zip(("min", "median", "p95", "max"), levels, strict=True)
    }


def _subset(v, f, rect):
    inside = ((v[:, :2] >= rect[0]) & (v[:, :2] <= rect[1])).all(1)
    take = f[inside[f].any(1)]
    ids, indices = np.unique(take, return_inverse=True)
    return v[ids], indices.reshape(-1, 3)


def _archive(web, view, rect, name):
    (item,) = [m for m in view["meshes"] if m["name"] == name]
    path = (web / item["file"]).resolve()
    n = item["vertices"]
    _require(
        path.is_relative_to(web.resolve())
        and project.sha(path) == item["sha256"]
        and path.stat().st_size == n * 32 + item["indices"] * 4,
        "Stale viewer mesh",
    )
    vertices = (
        np.memmap(path, "<f4", "r", shape=(n, 8))[:, :3].astype(float) + view["origin"]
    )
    indices = np.memmap(
        path, "<u4", "r", offset=n * 32, shape=(item["indices"] // 3, 3)
    )
    return _subset(vertices, indices, rect)


def _en(v, origin):
    return v[..., [0, 2, 1]].astype(float) * [1, -1, 1] + [*origin, 0]


def _physics(stage_dir, folder, frame, origin, rect):
    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    terrain = [
        _subset(_en(v, origin), f, rect)
        for v, f in (
            terrain_ir._arrays(doc, data, i, name)
            for i, name in enumerate(drive_clearance.MATERIALS)
        )
    ]
    v, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    with np.load(folder / "mesh.npz") as mesh:
        _require(
            acr._position_digest(v[:count]) == meta["position_sha256"]
            and np.array_equal(
                v[:count], acr._ir(mesh["vertices"], mesh["origin"][2]).astype("<f4")
            )
            and np.array_equal(origin, mesh["origin"][:2]),
            "Unmatched through deck",
        )
        station = np.interp(mesh["station"], frame.fit["arc"], frame.s)
    grid = _en(v[:count], origin).reshape(-1, meta["columns"], 3)
    local = grid[(station >= 753) & (station <= 868)]
    polygon = sh.Polygon(np.vstack([local[:, 0, :2], local[::-1, -1, :2]]))
    _require(polygon.is_valid, "Folded through deck")
    return stage, terrain, polygon


def _probe(xy, surfaces, origin):
    local = [(v[:, [0, 2, 1]] - [origin[0], 0, origin[1]], f) for v, f in surfaces]
    bits, h, _ = drive_clearance.probe(xy - origin, local)
    _require((bits > 0).all() and np.isfinite(h).all(), "Uncovered terrain probes")
    return bits, h


def _bodies(path, right=0.0):
    """Test a 4.5 × 2.0 m diagnostic footprint at each sampled pose."""
    heading = np.gradient(path[:, :2], axis=0)
    norm = np.linalg.norm(heading, axis=1)
    _require((norm > 0).all(), "Repeated spline samples")
    unit = heading / norm[:, None]
    normal = unit[:, ::-1] * [-1, 1]
    corners = np.stack(
        [
            path[:, :2] + length * unit + (side - right) * normal
            for length, side in [(-2.25, -1), (-2.25, 1), (2.25, 1), (2.25, -1)]
        ],
        axis=1,
    )
    return sh.polygons(corners)


def body_check(path, polygon):
    bodies = _bodies(path)
    _require(
        sh.covers(polygon, bodies).all(), "Sampled vehicle body leaves the through deck"
    )
    return float(sh.distance(polygon.boundary, bodies).min())


def drive_paths(frame, origin, stage, terrain, polygon):
    centres = np.asarray(stage["centreline"], float)
    _require(
        np.array_equal(centres, [g["crossing"] for g in stage["gates"]]),
        "Unmatched gates",
    )
    checks, paths = {}, {}
    for name, raw in drive_clearance.paths(centres).items():
        data = _en(raw, origin)
        q, _ = frame.project(data)
        full = data[(q >= 757) & (q <= 865)]
        paths[name] = sh.LineString(full[:, :2])
        selected = data[(q >= 768) & (q <= 855.5)]
        xy = selected[:, :2]
        bits, _ = _probe(xy, terrain, origin)
        _require(
            len(bits) > 1 and np.all(bits == drive_clearance.ROAD), "Path leaves TSD+"
        )
        controls = {
            "samples": len(bits),
            "surface": "TSD+",
            "min_edge_m": float(sh.distance(polygon.boundary, sh.points(xy)).min()),
        }
        if name == "spline":
            controls["min_sample_body_margin_m"] = body_check(selected, polygon)
        checks[name] = controls
    return checks, paths


def kerb_geometry(frame, kerb, polygon):
    """Check all visual triangles near the departure, including tips between probes."""
    v, f = kerb
    _require(len(f) > 0, "Empty local kerb mesh")
    q, _ = frame.project(v)
    active = (q[f].max(1) > 764) & (q[f].min(1) < 862)
    _require(active.any(), "No archived departure kerb")
    pieces = sh.convex_hull(sh.multipoints(v[f[active], :2]))
    separation = float(sh.distance(polygon, pieces).min())
    _require(np.isfinite(separation) and separation > 0, "Visual kerb touches the deck")
    return {"display_triangles": int(active.sum()), "min_edge_m": separation}


def elevated(p, q, y, dz, polygon, paths, terrain, origin):
    """Preserve unclassified candidate features inside the nominal post-gate deck."""
    take = (q >= 761) & (q <= 861) & (dz >= 0.25) & (dz <= 3.0)
    ids = np.flatnonzero(take)
    ids = ids[sh.contains_xy(polygon, *p[ids, :2].T)]
    if not len(ids):
        return None
    xy = p[ids, :2]
    bits, _ = _probe(xy, terrain, origin)
    path = sh.get_coordinates(paths["spline"])

    def overlap(offset):
        samples = _bodies(path, offset)
        return int(np.count_nonzero(sh.covers(samples[:, None], sh.points(xy)).any(0)))

    return {
        "sampled_body_returns": overlap(0.0),
        "right_40cm_body_returns": overlap(0.4),
        "samples": len(ids),
        "station_m": _stats(q[ids]),
        "signed_offset_m": _stats(y[ids]),
        "height_over_fit_m": _stats(dz[ids]),
        "over_tsd": int((bits == drive_clearance.ROAD).sum()),
        "classes": sorted(set(map(int, p[ids, 3]))),
        "strip_counts": {
            str(int(k)): int(v)
            for k, v in zip(*np.unique(p[ids, 5], return_counts=True))
        },
        "min_axis_m": {
            key: float(sh.distance(paths[key], sh.points(xy)).min())
            for key in ("spline", "chords")
        },
        "warning": "Elevated LP returns inside the deck. Object type and persistence unknown.",
    }


def compare_sections(frame, rows, origin, terrain, kerb, viewer, paths):
    """Measure the visible kerb and the physical grade independently of the LP detector."""
    probes = []
    for row in rows:
        x = row["station_m"]
        deck = frame.local_offset(x, *terrain[0])
        _require(deck and deck[0] < 0 < deck[1], "No through road cross section")
        row["deck_right_m"], row["deck_left_m"] = deck[:2]
        part = frame.local_offset(x, *kerb)
        survey = row["survey"]
        if part:
            start, end, top = part
            _require(
                -12 < start <= end < deck[0] and end - start < 2.0,
                "Kerb inside road or multiple kerb sections",
            )
            mid = (start + end) / 2
            row["visual"] = {
                "centre_m": mid,
                "width_m": end - start,
                "deck_clearance_m": deck[0] - end,
                "top_m": top,
            }
            probes.append((row, "visual", mid))
        if survey:
            row["survey_clearance_m"] = deck[0] - survey["inner_m"]
            row["hypothetical_52cm_clearance_m"] = deck[0] - survey["centre_m"] - 0.26
            lip = sh.Point(frame.map(x, survey["inner_m"]))
            row["axis_clearance_m"] = lip.distance(paths["spline"])
            probes.append((row, "survey", survey["centre_m"]))
            if part:
                row["offset_m"] = mid - survey["centre_m"]
            else:
                row["holds"].append("no visible kerb")
        elif part:
            row["holds"].append("visual without crest support")

    q = np.repeat([row["station_m"] for row, _, _ in probes], 3)
    y = (np.array([y for _, _, y in probes])[:, None] + [-1.1, 0.0, 1.1]).ravel()
    xy = frame.map(q, y)
    bits, h = _probe(xy, terrain, origin)
    cover, _ = _probe(xy[1::3], viewer, origin)
    for i, (row, label, _) in enumerate(probes):
        item = row[label]
        a, b, c = h[3 * i : 3 * i + 3]
        item["collision_rise_m"] = float(b - (a + c) / 2)
        item["collision_bits"] = int(bits[3 * i + 1])
        item["display_bits"] = int(cover[i])
        if label == "visual":
            item["height_m"] = float(item["top_m"] - b)


def summarize(rows):
    seen = [r for r in rows if r["survey"]]
    actual = [r for r in rows if "visual" in r]
    both = [r for r in rows if "offset_m" in r]
    paired = [r for r in both if not r["holds"]]
    return {
        "support": len(seen),
        "visible": len(actual),
        "paired": len(both),
        "pairs_without_local_holds": len(paired),
        "offset_m": _stats([r["offset_m"] for r in both]),
        "abs_offset_m": _stats([abs(r["offset_m"]) for r in both]),
        "abs_offset_without_local_holds_m": _stats(
            [abs(r["offset_m"]) for r in paired]
        ),
        "median_rise_m": _stats([r["survey"]["rise_m"] for r in seen]),
        "collision_rise_m": _stats([r["survey"]["collision_rise_m"] for r in seen]),
        "survey_edge_m": _stats([r["survey_clearance_m"] for r in seen]),
        "hypothetical_52cm_m": _stats(
            [r["hypothetical_52cm_clearance_m"] for r in seen]
        ),
        "survey_to_axis_m": _stats([r["axis_clearance_m"] for r in seen]),
        "kerb_to_deck_m": _stats([r["visual"]["deck_clearance_m"] for r in actual]),
    }


def compare_reference(ref, current):
    """Check only like-for-like geometry and observations, accounting for lost coverage."""
    _require(
        ref["registration"] == current["registration"],
        "Different survey, path or collision",
    )
    before, after = ref["sections"], current["sections"]

    def observation(row):
        data = row["survey"]
        return {k: v for k, v in data.items() if k != "display_bits"} if data else None

    _require(
        len(before) == len(after) > 0
        and all(
            a["station_m"] == b["station_m"]
            and observation(a) == observation(b)
            and a["strips"] == b["strips"]
            and a["deck_right_m"] == b["deck_right_m"]
            and a["deck_left_m"] == b["deck_left_m"]
            for a, b in zip(before, after, strict=True)
        ),
        "Different coverage or deck",
    )
    matched = [
        (a, b)
        for a, b in zip(before, after, strict=True)
        if "offset_m" in a and "offset_m" in b
    ]
    _require(len(matched) > 0, "No common measured visual sections")
    return {
        "reference": ref["archive"],
        "common": len(matched),
        "before_abs_offset_m": _stats([abs(a["offset_m"]) for a, b in matched]),
        "after_abs_offset_m": _stats([abs(b["offset_m"]) for a, b in matched]),
        "lost_m": [
            a["station_m"]
            for a, b in zip(before, after, strict=True)
            if "offset_m" in a and "offset_m" not in b
        ],
        "new_m": [
            a["station_m"]
            for a, b in zip(before, after, strict=True)
            if "offset_m" not in a and "offset_m" in b
        ],
    }


def run(paths, archive, folder, viewer, routes, kerb_name=DEFAULT_KERB, chart=None):
    _require(1 <= archive <= 9999, "Invalid archive")
    inputs = _read(paths)
    directory = Path(inputs["prepared"])
    report = Path(inputs["report"])
    web = viewer / "history" / f"b{archive}"
    view = _read(web / "index.json")
    hashes = view["hashes"]
    _require(
        project.sha(directory / "stage.json") == hashes["stage.json"]
        and project.sha(directory / "collision.glb") == hashes["collision.glb"]
        and project.sha(report) == hashes["report"],
        "Mismatched archive, stage or report",
    )

    guide, _, _ = aprons.outlines(routes / "skyline.aprons.toml")
    lanes = routes / "skylines.lanes.toml"
    (lane,) = [r for r in aprons.read(lanes)["lane"] if r["id"] == "hakone-toll"]
    with np.load(folder / "road.npz") as raw:
        fit = {
            k: raw[k]
            for k in (
                "xy",
                "s",
                "arc",
                "z",
                "bank",
                "crown",
                "edges",
                "flags",
                "single_lane",
            )
        }
    frame = hx.Frame(fit)
    _require(
        width.frame_id(fit) == view["frame"]
        and any(a <= 761 and b >= 861 for a, b in fit["single_lane"]),
        "Wrong through frame or lane direction",
    )
    source = frame.check_anchors(guide, lane)
    local = (frame.s >= 740) & (frame.s <= 870)
    centre = fit["xy"][local]
    rect = centre.min(0) - 20, centre.max(0) + 20
    origin = np.asarray(view["origin"][:2])
    stage, terrain, polygon = _physics(directory, folder, frame, origin, rect)
    ref = stage["coordinates"]["origin"]
    _require(
        stage["id"] == "skyline"
        and ref["crs"] == "EPSG:6676"
        and np.array_equal(origin, [ref["easting"], ref["northing"]]),
        "Wrong stage frame",
    )
    doc = _read(report)
    result = plaza.verify_plazas(
        stage, doc, median=median_review.registration(directory, doc["cell"]["visuals"])
    )
    _require(
        result["enabled"] and result["collision"] is False, "Unexpected solid plaza"
    )
    kerb = _archive(web, view, rect, kerb_name)
    viewer_mesh = [
        _archive(web, view, rect, key)
        for key in ("road", "ground", "paint", "touge_apron")
    ]
    checks, paths_xy = drive_paths(frame, origin, stage, terrain, polygon)

    p, photos, stamps = hx.survey_inputs(
        folder, frame, _read(folder / "junctions/cloud.json")
    )
    q, y = frame.project(p)
    dz = p[:, 2] - frame.deck_height(q, y)
    holds = elevated(p, q, y, dz, polygon, paths_xy, terrain, origin)
    if chart is not None:
        inside = sh.contains_xy(polygon, *p[:, :2].T)
        chart.update(
            plot.collect(frame, photos, q, y, dz, terrain, origin, _probe, inside)
        )
    edge_trace = hx.edge_trace(frame, photos, p, q, y, dz, viewer_mesh[2])
    stations = np.arange(764.0, 862.0, 0.5)
    rows = hx.sections(stations, p, q, y, dz)
    hx.context(frame, photos, rows)
    compare_sections(frame, rows, origin, terrain, kerb, viewer_mesh, paths_xy)
    flagged = fit["flags"][(frame.s >= 764) & (frame.s < 862)]
    _require(len(flagged) == len(rows), "Unregistered half metre guide")
    for row, flag in zip(rows, flagged, strict=True):
        row["road_review"] = bool(flag)
    primary = [r for r in rows if 772 <= r["station_m"] <= 800]
    return {
        "archive": archive,
        "credit": aprons.CREDIT,
        "kerb": kerb_name,
        "kerb_geometry": kerb_geometry(frame, kerb, polygon),
        "warning": "Offline prepared inputs. Positive offset is left of the forward fitted path. LP flight strips share the same survey. Missing detections leave the obstruction question open.",
        "bits": {
            "collision": ["1 TSD+", "2 GRS+", "4 RoadLine"],
            "display": ["1 road", "2 ground", "4 paint", "8 apron"],
        },
        "registration": {
            "frame": view["frame"],
            "sheets": stamps,
            "lanes_sha256": project.sha(lanes),
            "collision_sha256": hashes["collision.glb"],
            "gate_sha256": _hash(stage["gates"]),
            "deck_sha256": stage["validation"]["position_sha256"],
            "road_flags": flagged.astype(int).tolist(),
        },
        "source": source,
        "paths": checks,
        "plaza_collision": result["collision"],
        "interior_elevated": holds,
        "right_stripe": edge_trace,
        "primary_772_800": summarize(primary),
        "summary": summarize(rows),
        "sections": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths", type=Path, help="Private paths.json matching the archived build"
    )
    parser.add_argument("--archive", type=int, default=37)
    parser.add_argument("--survey", type=Path, default=ROOT / "data/processed/skyline")
    parser.add_argument(
        "--viewer", type=Path, default=ROOT / "site/generated/projects/skyline"
    )
    parser.add_argument("--routes", type=Path, default=ROOT / "routes")
    parser.add_argument("--kerb", default=DEFAULT_KERB, help="Local archived mesh name")
    parser.add_argument(
        "--baseline", type=Path, help="Prior output to check exact unchanged inputs"
    )
    parser.add_argument(
        "--output", type=Path, help="New local JSON file, outside stage and archive"
    )
    parser.add_argument(
        "--chart",
        action="store_true",
        help="Generate an adjacent local PNG beside the result",
    )
    args = parser.parse_args()
    output = args.output or args.viewer / "hakone-clearance" / f"b{args.archive}.json"
    _require(
        output.suffix == ".json" and not output.exists(),
        "Choose a new .json result file",
    )
    inputs = _read(args.paths)
    for protected in (
        Path(inputs["prepared"]),
        args.viewer / "history",
        args.survey,
        args.routes,
    ):
        _require(
            not output.resolve().is_relative_to(protected.resolve()),
            "Keep the result outside the stage, survey, routes and archive",
        )
    chart = {} if args.chart else None
    if args.chart:
        _require(not output.with_suffix(".png").exists(), "Choose a new chart filename")
    result = run(
        args.paths,
        args.archive,
        args.survey,
        args.viewer,
        args.routes,
        args.kerb,
        chart,
    )
    if args.baseline:
        result["comparison"] = compare_reference(_read(args.baseline), result)
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    if chart is not None:
        plot.render(output.with_suffix(".png"), result, chart)
    with output.open("x", encoding="utf8", newline="\n") as out:
        out.write(payload)
    print(json.dumps(result["primary_772_800"], indent=2))
    print(output)


if __name__ == "__main__":
    main()
