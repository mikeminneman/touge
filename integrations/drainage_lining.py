"""Offline proposal for flush, concrete-coloured visual faces on surveyed troughs.

No cover, channel material or new physical surface is inferred. This writes a
separate prototype folder. It does not alter the prepared stage or its builder.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from PIL import Image
from scipy.spatial import cKDTree

from touge import acr, aprons, drainage_review, project, road, survey, terrain_ir, width
from touge.acr import _require
from touge.terrain import perimeter

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, marker_builder
from scripts.check_gutters import heights

LAYER = "touge_drainage"
SURFACE = LAYER + "_surface.glb"


def eligible(record):
    """Review exposes counts rather than bin locations. Never bridge an unknown bin."""
    span = record["half_depth_width_m"]
    inner = record["half_depth_inner_m"]
    return (
        record["evidence"] == "trough_only"
        and record["bins"] == record["tested_bins"] == record["confirmed_bins"] >= 2
        and record["mixed_bins"] == 0
        and record["fit_dip_m"] is not None
        and record["held_dip_m"] is not None
        and min(record["fit_dip_m"], record["held_dip_m"]) >= 0.04
        and span is not None
        and 0.18 <= span <= 0.55
        and inner is not None
        and inner < -0.02
        and inner + span > 0.02
        and record["lip_clearance_m"] is not None
        and record["lip_clearance_m"] >= 0.05
        and not record["stripe_overhang_samples"]
        and not record["stripe_beyond_trough_samples"]
    )


def footprint(record, frame, origin):
    """Inset the repeated half-depth band by 2 cm per side. Keep run ends apart."""
    inner = record["half_depth_inner_m"] + 0.02
    outer = inner + record["half_depth_width_m"] - 0.04
    xy = frame["xy"] - origin
    if (
        np.any(np.diff(frame["s"]) > 0.65)
        or np.any(abs(np.diff(frame["distance"])) > 0.15)
        or np.any(frame["edge"] > inner - 0.05)
        or np.any(frame["stripe"] + 0.075 > frame["edge"])
    ):
        return None
    curves = [xy + frame["out"] * x for x in [inner, outer]]
    shape = sh.Polygon(np.vstack([curves[0], curves[1][::-1]]) * [1, -1])
    return shape if shape.is_valid and shape.area > 0 else None


def proposals(stage, folder, review, points, faces, grid, apron_ids, markers=None):
    raw = folder / "scenery.geojson"
    _require(
        stage["id"] == folder.name == review["project"]
        and stage["direction"] == "forwards"
        and project.sha(raw) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale drainage scenery",
    )
    features = {
        f["id"]: f["properties"] for f in json.loads(raw.read_bytes())["features"]
    }
    with np.load(folder / "road.npz") as data:
        fit = {
            k: data[k]
            for k in ("arc", "s", "xy", "z", "bank", "crown", "edges", "line", "flags")
        }
    fit["frame"] = width.frame_id(fit)
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    with np.load(folder / "mesh.npz") as mesh:
        _require(
            fit["frame"] == review["frame"]
            and ref["crs"] == "EPSG:6676"
            and np.array_equal(origin, mesh["origin"][:2]),
            "Unregistered drainage review",
        )
    # Keep the entire side-paving review envelope and its openings untouched.
    blocks = list(marker_builder.obstacles(stage, {"features": []}))
    regions = apron.ROOT / "routes" / (folder.name + ".aprons.toml")
    if regions.exists():
        for area in aprons.outlines(regions)[2]:
            blocks.append(
                sh.transform(area["bounds"], lambda xy: (xy - origin) * [1, -1])
            )
    for instance in stage["objects"]["instances"]:
        if instance["id"].startswith("tree_"):
            x, _, z = instance["transform"]["position"]
            blocks.append(sh.Point(x, z).buffer(0.35))
    if markers:
        for post in markers["posts"]:
            x, _, z = post["position"]
            blocks.append(sh.Point(x, z).buffer(markers["width_m"] / np.sqrt(2)))
    blocks.extend(sh.polygons(points[faces[apron_ids]][:, :, [0, 2]]))
    obstacles = sh.STRtree(blocks)
    road_edge = sh.Polygon(perimeter(grid)[:, [0, 2]])
    _require(road_edge.is_valid, "Invalid pavement footprint")
    sh.prepare(road_edge)
    index = cKDTree(points[:, [0, 2]])
    chosen = []
    audit = []
    seen = set()
    for item in review["traces"]:
        uid = item["id"]
        _require(uid not in seen, "Duplicate drainage trace")
        seen.add(uid)
        if not eligible(item):
            continue
        props = features.get(uid)
        row = {
            "id": uid,
            "status": "excluded",
            "confirmed_bins": item["confirmed_bins"],
            "start_m": item["start_m"],
            "end_m": item["end_m"],
            "side": item["side"],
            "width_m": item["half_depth_width_m"],
            "flagged_samples": item["edge_review_samples"],
        }
        audit.append(row)
        if (
            not props
            or props.get("skip")
            or props.get("override")
            or not props.get("samples")
        ):
            continue
        frame = drainage_review._frame(fit, props)
        _require(
            props["side"] == item["side"]
            and props["category"] == "drainage_channel"
            and len(frame["s"]) == item["samples"]
            and np.allclose(
                frame["s"][[0, -1]], [item["start_m"], item["end_m"]], rtol=0, atol=1e-4
            ),
            "Stale drainage trace",
        )
        shape = footprint(item, frame, origin)
        if shape is None or sh.dwithin(road_edge, shape, 0.05):
            row["status"] = "pavement_or_gap"
            continue
        if len(obstacles.query(shape, predicate="dwithin", distance=0.025)) or any(
            sh.dwithin(shape, previous, 0.025) for previous in chosen
        ):
            row["status"] = "obstacle"
            continue
        loc = (frame["xy"] - origin) * [1, -1]
        local = np.zeros(len(points), bool)
        local[index.query_ball_point(loc.mean(0), np.ptp(loc, 0).sum() + 5)] = True
        near = faces[local[faces].any(1)]
        height = heights(loc, points, near)
        delta = height - np.array(props["samples"])[:, 3]
        if not np.isfinite(delta).all():
            row["status"] = "missing_ground"
            continue
        row.update(
            median_floor_offset_m=float(np.median(delta)),
            maximum_floor_error_m=float(abs(delta).max()),
        )
        # A flush marker can only approximate a measured trough on this TIN.
        # Reject conspicuous misses rather than cutting a new floor.
        if np.median(abs(delta)) > 0.10 or abs(delta).max() > 0.15:
            row["status"] = "floor_mismatch"
            continue
        row.update(
            status="visual_proposal",
            area_m2=shape.area,
            cover="unknown",
            outline_ir_xz=sh.get_coordinates(shape).tolist(),
        )
        chosen.append(shape)
    return chosen, audit


def partition(points, faces, areas, protected=()):
    """Split intersected triangles on their planes. Other face IDs stay stable."""
    _require(
        points.dtype == np.dtype("<f4") and len(areas) > 0,
        "Expected compact terrain and a footprint",
    )
    selected = []
    added = []
    extra = []
    result = faces.copy()
    untouched = set(protected)
    seen = set()
    edge_index = {}
    nearby = cKDTree(points[:, [0, 2]])
    error = 0.0
    area = 0.0
    for outline in areas:
        _require(outline.is_valid and outline.area > 0, "Invalid drainage footprint")
        box = np.array(outline.bounds).reshape(2, 2)
        loc = np.zeros(len(points), bool)
        loc[
            nearby.query_ball_point(box.mean(0), np.linalg.norm(box[1] - box[0]) + 10)
        ] = True
        ids = np.flatnonzero(loc[faces].any(1))
        polygons = sh.polygons(points[faces[ids]][:, :, [0, 2]])
        cut = sh.intersection(polygons, outline)
        touched = np.flatnonzero(sh.area(cut) > 0)
        _require(
            abs(sh.area(cut).sum() - outline.area) < 1e-6,
            "Footprint leaves compact terrain",
        )
        for idx in np.unique(faces[ids[touched]]):
            edge_index[tuple(points[idx, [0, 2]])] = int(idx)
        for j in touched:
            parent = int(ids[j])
            _require(
                parent not in untouched and parent not in seen,
                "Overlapping drainage or apron face",
            )
            seen.add(parent)
            a, b, c = points[faces[parent]].astype(float)
            n = np.cross(b - a, c - a)
            _require(n[1] > 0, "Invalid source triangle")
            replaced = False
            for material, part in [
                (False, polygons[j].difference(outline)),
                (True, cut[j]),
            ]:
                for tri in sh.get_parts(sh.constrained_delaunay_triangles(part)):
                    ids3 = []
                    xyz = []
                    for x, z in sh.get_coordinates(tri)[:3]:
                        y = a[1] - ((x - a[0]) * n[0] + (z - a[2]) * n[2]) / n[1]
                        p = np.array([x, y, z], dtype="<f4")
                        key = (p[0], p[2])
                        if key not in edge_index:
                            edge_index[key] = len(points) + len(added)
                            added.append(p)
                        k = edge_index[key]
                        ids3.append(k)
                        xyz.append(
                            points[k] if k < len(points) else added[k - len(points)]
                        )
                    if len(set(ids3)) < 3:
                        continue
                    xyz = np.asarray(xyz, float)
                    error = max(error, float(abs((xyz - a) @ n / n[1]).max()))
                    normal = np.cross(xyz[1] - xyz[0], xyz[2] - xyz[0])[1]
                    _require(abs(normal) > 0, "Degenerate drainage face")
                    if normal < 0:
                        ids3.reverse()
                    if not replaced:
                        face = parent
                        result[parent] = ids3
                        replaced = True
                    else:
                        face = len(faces) + len(extra)
                        extra.append(ids3)
                    if material:
                        selected.append(face)
                        area += abs(normal) / 2
            _require(replaced, "Lost terrain face")
    _require(
        len(extra) == 2 * len(added) and len(extra) < 20_000,
        "Unpaired or excessive drainage geometry",
    )
    _require(
        error <= 0.002 and selected and abs(area - sum(g.area for g in areas)) < 0.01,
        "Drainage left the original terrain",
    )
    if added:
        points = np.vstack((points, added))
        result = np.vstack((result, np.asarray(extra, dtype=faces.dtype)))
    acr._check_faces(points, result)
    return (
        points,
        result,
        sorted(selected),
        {
            "added_triangles": len(extra),
            "added_vertices": len(added),
            "max_plane_error_m": error,
            "area_m2": float(area),
        },
    )


def texture():
    """Original neutral concrete study with subtle aggregate and no cover pattern."""
    grain = np.random.default_rng(761).normal(0, 6, (128, 128, 1))
    return np.clip(grain + [141, 140, 132], 0, 255).astype("u1")


def prepare(prepared, folder, review_file, output, markers=None):
    """Write an independent prototype material selection and display GLB."""
    render = prepared / "render"
    _require(
        not output.resolve().is_relative_to(prepared.resolve()),
        "Choose a separate prototype folder",
    )
    stage = json.loads((prepared / "stage.json").read_bytes())
    review = json.loads(review_file.read_bytes())
    points, faces, grid, base = apron.surface(prepared, stage)
    _require(base["surface"] == "touge_surface.glb", "Compact visual terrain required")
    source = render / base["surface"]
    apron_ids = np.empty(0, dtype=int)
    if (render / (apron.LAYER + ".json")).exists():
        points, faces, apron_ids = apron.read_surface(prepared)
        source = render / apron.SURFACE
    plan = json.loads(markers.read_bytes()) if markers else None
    if plan:
        _require(
            plan["stage_sha256"] == project.sha(prepared / "stage.json"),
            "Stale marker plan",
        )
    areas, audit = proposals(
        stage, folder, review, points, faces, grid, apron_ids, plan
    )
    info = {
        **base,
        "enabled": bool(areas),
        "collision_changed": False,
        "stage": stage["id"],
        "frame": review["frame"],
        "review_sha256": project.sha(review_file),
        "stage_sha256": project.sha(prepared / "stage.json"),
        "input_surface": source.name,
        "input_sha256": project.sha(source),
        "input_faces": len(faces),
        "markers_sha256": project.sha(markers) if markers else None,
        "credit": review["attribution"],
        "counts": dict(Counter(r["status"] for r in audit)),
        "traces": audit,
        "scope": "Flush visual material proposal. Cover and construction unknown. Heights remain on the compact terrain.",
    }
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as tmp:
        temp = Path(tmp)
        if areas:
            v, f, ids, stats = partition(points, faces, areas, apron_ids)
            _require(
                np.array_equal(f[apron_ids], faces[apron_ids]), "Apron faces moved"
            )
            outer = stage["validation"]["terrain"]["outer_count"]
            shared, attached = terrain_ir._check_tin(grid, v, f, outer)
            path = temp / SURFACE
            apron.write_surface(source, path, v, f)
            verify, indices = terrain_ir._arrays(*apron.glb(path), 1, terrain_ir.GRASS)
            _require(
                np.array_equal(v, verify) and np.array_equal(f, indices),
                "Drainage write mismatch",
            )
            tex = temp / (LAYER + ".dds")
            Image.fromarray(texture()).save(tex, pixel_format="DXT1")
            info.update(
                stats,
                output_faces=len(f),
                faces=ids,
                triangles=len(ids),
                shared_edges=shared,
                attachment_edges=attached,
                open_interior_edges=0,
                max_shared_gap_m=0,
                refined_sha256=project.sha(path),
                texture_sha256=project.sha(tex),
            )
        survey.write_json(temp / (LAYER + ".json"), info)
        for path in sorted(temp.iterdir(), key=lambda p: p.suffix == ".json"):
            path.replace(output / path.name)
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("prepared", "folder", "review_file", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--markers", type=Path)
    result = prepare(**vars(parser.parse_args()))
    print(
        {
            k: v
            for k, v in result.items()
            if k
            in (
                "counts",
                "area_m2",
                "triangles",
                "added_triangles",
                "max_plane_error_m",
            )
        }
    )
