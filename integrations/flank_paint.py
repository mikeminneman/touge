"""Study paired centreline flanks on a compact road without modifying the stage."""

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, paint_ir, project, road, terrain_ir, width
from touge.acr import _require
from touge.preview import _rotation

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, drainage_lining, fork_paint

LAYER = "touge_flank_paint"
WARNING = (
    "Experimental material selection only. Warm hue, strip widths and endpoints "
    "are estimates. Retain all source warnings. No simulation or stage changes."
)


def _digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def footprints(fit, origin, config, trial):
    """Use the original guide stations and full-route normals, positive left."""
    start, end = trial["guide_m"]
    s = fit["s"]
    use = (s >= start) & (s <= end)
    _require(
        0 < end - start <= 330
        and np.array_equal(s[use], np.arange(start, end + 0.25, 0.5))
        and all(end < a or b < start for a, b in fit["single_lane"]),
        "Missing station or single lane in flank study",
    )
    xy = fit["xy"]
    left = road.frame(xy)[1][use]
    loc = xy[use] - origin
    right_m, left_m = config["offsets_m"]
    w = config["width_m"] / 2
    _require(
        -0.32 <= right_m <= -0.24 and 0.24 <= left_m <= 0.32 and 0.05 <= w <= 0.08,
        "Unsupported flank dimensions",
    )
    expected = []
    for d in (right_m, left_m):
        loop = np.vstack([loc + (d - w) * left, (loc + (d + w) * left)[::-1]])
        expected.append(sh.Polygon(loop * [1, -1]))
    _require(
        all(m.is_valid and m.area > 0 for m in expected)
        and expected[0].disjoint(expected[1]),
        "Crossed flank masks",
    )
    # Discard sub-millimetre deviations on the mask boundary only. Extra
    # near-collinear corners can invert after conversion to UE float32 cm.
    masks = [m.simplify(0.0005) for m in expected]
    corners = np.vstack([np.asarray(m.exterior.coords) for m in masks])
    _require(
        _digest(np.rint(corners * 1e6).astype("<i8")) == trial["mask_sha256"],
        "Flank mask changed since survey review",
    )
    flags = fit["flags"]
    return (
        expected,
        masks,
        {
            "samples": int(use.sum()),
            "flagged_samples": int(np.count_nonzero(flags[use])),
            "route_flags_sha256": _digest(flags),
        },
    )


def check_placement(points, faces, placement):
    """Check the affected tarmac and both flanks after the builder's cm rounding."""
    indices, inverse = np.unique(faces.ravel(), return_inverse=True)
    xz = points[indices][:, [0, 2]].astype(float)
    xy = (xz - [placement["cx"], placement["cz"]]) @ _rotation(-placement["theta_deg"])
    xy += [placement["tx"], placement["tz"]]
    if "world" in placement:
        world = placement["world"]
        _require(
            np.all(xy >= [world["min_x"], world["min_z"]])
            and np.all(xy <= [world["max_x"], world["max_z"]]),
            "Flank outside the placement bounds",
        )
    z = points[indices, 1].astype(float) + placement["dy"]
    ue = (np.column_stack((xy, z)) * 100).astype("<f4")
    _require(
        np.isfinite(ue).all() and len(np.unique(ue[:, :2], axis=0)) == len(indices),
        "Collapsed flank vertex in UE placement",
    )
    # Mirror the builder's float32 cross product, not a double precision proxy.
    # AddTri keeps the negative Z winding. TopSurface and its height lookup
    # require a sufficient up component and a plan determinant in cm².
    a, b, c = ue[inverse.reshape(faces.shape)].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    det = -normal[:, 2]
    _require(np.all(det >= 1e-6), "Inverted or flat flank triangle in UE placement")
    up = det / np.linalg.norm(normal, axis=1)
    _require(np.all(up >= 0.3), "Flank triangle is too steep for the height lookup")
    return {
        "minimum_placed_area_mm2": float(det.min()) * 50,
        "minimum_up_component": float(up.min()),
    }


def coverage(points, faces, ids, paint, masks, expected):
    """Prove both masks are complete, separate, and clear of existing white."""
    plan = points[:, [0, 2]]
    polygons = sh.polygons(plan[faces[ids]])
    _require(sh.coverage_is_valid(polygons), "Overlapping flank triangles")
    merged = sh.coverage_union_all(polygons)
    _require(
        merged.is_valid
        and merged.geom_type == "MultiPolygon"
        and len(merged.geoms) == 2
        and all(not g.interiors for g in merged.geoms),
        "Missing, branched or interrupted flank",
    )
    white = sh.polygons(plan[paint])
    tree = sh.STRtree(white)
    details = []
    for m, raw in zip(masks, expected, strict=True):
        region = min(merged.geoms, key=m.distance)
        clearance = region.distance(white[tree.nearest(region)])
        delta = region.symmetric_difference(m).area
        deviation = region.boundary.hausdorff_distance(raw.boundary)
        _require(
            clearance >= 0.09 and delta < 0.004 and deviation <= 0.00055,
            "Flank left its reviewed footprint or approached white paint",
        )
        details.append(
            {
                "clearance_m": clearance,
                "area_m2": region.area,
                "mask_difference_m2": delta,
                "boundary_error_m": deviation,
            }
        )
    return details


def split(points, faces, paint, shape, expected, masks, trial, placement):
    """Produce a sparse replacement for TSD+ only. Paint indices stay intact."""
    pairs = paint_ir.verify_edges(np.vstack([faces, paint]), shape)
    out, road_faces, ids, metrics = drainage_lining.partition(points, faces, masks)
    replace = np.flatnonzero((road_faces[: len(faces)] != faces).any(1))
    _require(
        len(replace) == trial["source_triangles"]
        and _digest(points[faces[replace]]) == trial["positions_sha256"]
        and np.array_equal(out[: len(points)], points)
        and metrics["max_plane_error_m"] <= 0.0001
        and metrics["added_triangles"] <= 16_000,
        "Unregistered flank triangles or altered road plane",
    )
    paired = paint_ir.verify_edges(np.vstack([road_faces, paint]), shape)
    affected = np.r_[replace, np.arange(len(faces), len(road_faces))]
    _require(np.isin(ids, affected).all(), "Flank outside replaced tarmac")
    placed = check_placement(out, road_faces[affected], placement)
    masks_report = coverage(out, road_faces, ids, paint, masks, expected)
    patch = {
        "replace": replace.astype("<u4"),
        "replacement_faces": road_faces[replace],
        "append_faces": road_faces[len(faces) :],
        "append_points": out[len(points) :],
        "flank_ids": np.asarray(ids, dtype="<u4"),
    }
    return patch, {
        **metrics,
        "source_triangles": len(replace),
        "flank_triangles": len(ids),
        "paint_triangles": len(paint),
        "input_paired_edges": pairs,
        "output_paired_edges": paired,
        "open_interior_edges": 0,
        **placed,
        "bands_right_left": masks_report,
    }


def compute(prepared, folder, trial_name, report):
    stage_path = prepared / "stage.json"
    stage = json.loads(stage_path.read_bytes())
    name = stage["id"]
    _require(re.fullmatch("[a-zA-Z0-9_-]+", name), "Invalid flank stage")
    settings = apron.ROOT / "routes" / (name + ".flank-paint.toml")
    config = tomllib.loads(settings.read_text(encoding="utf8"))
    trial = config["trial"][trial_name]
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    _require(
        name == folder.name == config["stage"]
        and stage["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and {s["code"] for s in stage["surface_segments"]} == {acr.CODE},
        "Unregistered stage or direction",
    )
    with np.load(folder / "road.npz") as fit, np.load(folder / "mesh.npz") as mesh:
        _require(
            width.frame_id(fit) == config["frame"]
            and np.array_equal(mesh["origin"][:2], origin),
            "Unregistered survey frame",
        )
        expected, masks, flags = footprints(fit, origin, config, trial)
    render = prepared / "render"
    compact = json.loads((render / "touge_surface.json").read_bytes())
    approach = json.loads((render / (apron.LAYER + ".json")).read_bytes())
    path, layer = fork_paint._surface(prepared)
    _require(
        compact["visual_sha256"]
        == project.sha(render / "touge_surface.glb")
        == approach["surface_sha256"]
        and approach["refined_sha256"] == project.sha(render / apron.SURFACE)
        and approach["stage_sha256"] == project.sha(stage_path)
        and approach["collision_sha256"]
        == compact["collision_sha256"]
        == project.sha(prepared / "collision.glb")
        and compact["open_interior_edges"] == compact["max_shared_gap_m"] == 0,
        "Stale or cracked compact surface",
    )
    doc, data = apron.glb(path)
    v, f = terrain_ir._arrays(doc, data, 0, acr.CODE)
    pv, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(v, pv)
        and len(f) == compact["road_triangles"]
        and len(paint) == compact["paint_triangles"],
        "Unregistered paint or tarmac",
    )
    shape = compact["road"]["retained_rows"], stage["validation"]["columns"]
    data = json.loads(report.read_bytes())
    surface_sha = project.sha(path)
    _require(
        data["stage"] == name
        and "world" in data["placement"]
        and data["cell"]["visuals"].get(layer + "_surface_sha256") == surface_sha,
        "Placement report does not match the prepared surface",
    )
    patch, metrics = split(
        v, f, paint, shape, expected, masks, trial, data["placement"]
    )
    return patch, {
        "stage": name,
        "frame": config["frame"],
        "trial": trial_name,
        "guide_m": trial["guide_m"],
        "confidence": trial["confidence"],
        "layer": layer,
        "settings_sha256": project.sha(settings),
        "stage_sha256": approach["stage_sha256"],
        "collision_sha256": compact["collision_sha256"],
        "surface_sha256": surface_sha,
        "report_sha256": project.sha(report),
        "collision_changed": False,
        "credit": config["credit"],
        "warning": WARNING,
        **flags,
        **metrics,
    }


def run(prepared, folder, output, trial_name, report, check=False):
    """Write or independently recompute and compare the entire sparse patch."""
    _require(
        all(
            not output.resolve().is_relative_to(p.resolve()) for p in (prepared, folder)
        ),
        "Choose a separate trial folder",
    )
    patch, details = compute(prepared, folder, trial_name, report)
    file = output / f"{LAYER}_{trial_name}.npz"
    manifest = file.with_suffix(".json")
    if check:
        details["patch_sha256"] = project.sha(file)
        _require(json.loads(manifest.read_bytes()) == details, "Stale flank study")
        with np.load(file, allow_pickle=False) as stored:
            _require(
                set(stored.files) == set(patch)
                and all(
                    stored[k].dtype == a.dtype and np.array_equal(a, stored[k])
                    for k, a in patch.items()
                ),
                "Flank patch failed replay",
            )
    else:
        output.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(file, **patch)
        details["patch_sha256"] = project.sha(file)
        manifest.write_text(
            json.dumps(details, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
    return details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("prepared", "folder", "output"):
        parser.add_argument(label, type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--trial", choices=("core", "extended"), default="core")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.prepared,
                args.folder,
                args.output,
                args.trial,
                args.report,
                args.check,
            ),
            indent=2,
            allow_nan=False,
        )
    )
