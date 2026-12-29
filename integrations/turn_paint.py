"""Reviewed junction markings on the existing display-only approach layer."""

import re
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import (
    approach_paint,
    apron,
    apron_review,
    drainage_lining,
    slip_road,
)
from touge import aprons, project
from touge.acr import _require

WARNING = (
    "Side road display paint only. Mobile coverage ends partway along the centre line. "
    "Its distal width and ends are estimates. The reviewed limit is not a real line end. "
    "No change to the wheel surface, route or instructions."
)
REVIEW = "598b750bc3470064127745d98bb8adabfc01111fd9307db6cef3a27671fc1048"


def _observed(cfg):
    expected = {
        "stop-near": "stop",
        "stop-middle": "stop",
        "stop-far": "stop",
        "branch-second": "arrow",
        "branch-center": "center",
    }
    records = cfg["mark"]
    _require(
        len(records) == len(expected)
        and {m["id"]: m["kind"] for m in records} == expected,
        "Missing or repeated turn marking",
    )
    result = []
    for row in records:
        center = row["kind"] == "center"
        flights = row["flights_bright"]
        cells, white = row["mobile_cells"]
        _require(
            row["station_m"] == cfg["station_m"]
            and row["confidence"] == ("medium" if center else "high")
            and len(flights) == 3
            and min(flights) >= 2
            and 10 <= sum(flights) == row["lp_bright"] <= row["lp_ground"]
            and cells >= 500
            and 0.9 * cells <= white <= cells,
            "Uncorroborated turn mark",
        )
        if center:
            lp, mobile, photo = (
                row[k] for k in ("bright_bins", "mobile_bins", "ortho_bins")
            )
            _require(
                len(lp) == len(mobile) == len(photo) == 10
                and min(lp) >= 3
                and min(photo) >= 20
                and min(mobile[:7]) >= 300
                and 0 < mobile[7] < 100
                and mobile[8:] == [0, 0],
                "Missing centre evidence or invented mobile coverage",
            )
        parts = [sh.Polygon(p[0], p[1:]) for p in row["outline_uv"]]
        _require(
            len(parts) == 1
            and parts[0].is_valid
            and not parts[0].has_z
            and 0.5 < parts[0].area < 7
            and len(parts[0].interiors) == int(row["id"] == "stop-middle"),
            "Invalid turn outline or lost character void",
        )
        result.append(sh.MultiPolygon(parts))
    return result


def _registered(stage_dir, folder):
    stage = approach_paint._read(stage_dir / "stage.json")
    slip, digest, _, _, offset, basis, *_ = slip_road._registered(stage, folder)
    receipt = slip_road.verify(stage_dir)
    routes = apron.ROOT / "routes"
    path = routes / (stage["id"] + ".turn-paint.toml")
    cfg = aprons.read(path)
    _require(
        approach_paint._lf_hash(path) == REVIEW
        and all(cfg[k] == slip[k] for k in ("stage", "area", "frame", "station_m"))
        and receipt["settings_sha256"] == digest
        and cfg["slip_lf_sha256"]
        == slip_road._lf(routes / (stage["id"] + ".slip.toml"))
        and cfg["approach_lf_sha256"]
        == approach_paint._lf_hash(routes / (stage["id"] + ".approach-paint.toml")),
        "Unregistered turn frame or controls",
    )
    masks = [sh.transform(p, lambda xy: xy @ basis + offset) for p in _observed(cfg)]
    return {**cfg, "settings_sha256": project.sha(path), "warning": WARNING}, masks


def _control(before, masks, clearance):
    for i, mask in enumerate(masks):
        _require(
            mask.is_valid
            and mask.area > 0
            and all(mask.disjoint(other) for other in masks[:i]),
            "Invalid or overlapping turn strokes",
        )
    outline = sh.union_all(masks)
    pieces = sh.get_parts(outline)
    _require(
        len(pieces) and all(p.geom_type == "Polygon" for p in pieces),
        "Expected polygon paint",
    )
    region = sh.coverage_union_all(before)
    gap = float(region.boundary.distance(outline))
    _require(
        region.covers(outline) and gap >= clearance >= 0.05,
        "Turn paint too close to an edge, existing paint or opening",
    )
    idx = np.flatnonzero(sh.intersects(before, outline))
    return outline, region, gap, idx


def _coverage(outline, region, polygons):
    """Check curved boundaries and long narrow marks independently of their area."""
    _require(sh.coverage_is_valid(polygons), "Overlapping turn triangles")
    actual = sh.coverage_union_all(polygons)
    old = sh.get_parts(outline)
    new = sh.get_parts(actual)
    _require(
        actual.is_valid
        and region.covers(actual)
        and len(old) == len(new)
        and sorted(len(p.interiors) for p in old)
        == sorted(len(p.interiors) for p in new),
        "Lost turn break, hole or pavement",
    )
    # 0.244 mm is one float32 step at this extent. Limit every outline
    # separately. A fixed area budget alone would be length-dependent.
    deviation = 0.0
    for piece in old:
        hit = new[sh.intersects(new, piece)]
        _require(
            len(hit) == 1 and len(piece.interiors) == len(hit[0].interiors),
            "Merged or detached turn marking",
        )
        distance = piece.boundary.hausdorff_distance(hit[0].boundary)
        _require(
            distance < 0.0002
            and piece.symmetric_difference(hit[0]).area < piece.length * 0.00008,
            "Displaced or truncated turn stroke",
        )
        deviation = max(deviation, distance)
    return actual.symmetric_difference(outline).area, deviation


def partition(arrays, info, cfg, masks, *, label="turn_review", clearance=0.05):
    """Cut only approved, previously untouched asphalt. Preserve all prior face IDs."""
    points, faces, paving, gutter, white = arrays
    keys = [m["id"] for m in cfg["mark"]]
    _require(
        len(keys) == len(set(keys)) == len(masks) > 0
        and not set(keys).intersection(m["id"] for m in info["observations"])
        and label not in info
        and info["collision_changed"] is False
        and len(paving) == info["output_apron"]
        and len(white) == info["triangles"]
        and np.array_equal(white, info["faces"])
        and not np.intersect1d(paving, np.r_[white, gutter]).size,
        "Repeated or unregistered turn application",
    )
    before = sh.polygons(points[faces[paving]][:, :, [0, 2]])
    outline, region, gap, idx = _control(before, masks, clearance)
    parents = paving[idx]
    xyz = points[faces[parents]].astype("<f4")
    order = np.lexsort(xyz.reshape(-1, 9).T[::-1])
    _require(
        len(idx) == cfg["parents"]
        and apron_review._hash(xyz[order]) == cfg["parents_sha256"]
        and not np.intersect1d(parents, info["affected"]).size,
        "Turn parents changed or intersect a previous cut",
    )
    out, split, new_white, stats = drainage_lining.partition(
        points, faces[parents], [outline]
    )
    _require(
        len(new_white) == cfg["paint_faces"]
        and stats["added_triangles"] == cfg["added_triangles"]
        and stats["max_plane_error_m"] < 0.0001
        and np.array_equal(out[: len(points)], points),
        "Unexpected turn cuts or displacement",
    )
    result = np.vstack([faces, split[len(parents) :]])
    result[parents] = split[: len(parents)]
    tail = np.arange(len(faces), len(result))
    affected = np.r_[parents, tail]
    paint = np.sort(affected[new_white])
    all_white = np.sort(np.r_[white, paint])
    asphalt = np.setdiff1d(np.r_[paving, tail], paint)
    _require(
        len(asphalt) + len(all_white)
        == info["input_apron"] + len(result) - info["input_faces"]
        and np.array_equal(result[gutter], faces[gutter])
        and np.array_equal(
            result[np.asarray(info["affected"], int)],
            faces[np.asarray(info["affected"], int)],
        ),
        "Turn material imbalance or overwritten approach",
    )
    polys = sh.polygons(out[result[paint]][:, :, [0, 2]])
    mismatch, error = _coverage(outline, region, polys)
    review = dict(
        settings_sha256=cfg["settings_sha256"],
        parents=len(parents),
        parents_sha256=cfg["parents_sha256"],
        faces=paint.tolist(),
        clearance_m=gap,
        max_boundary_error_m=error,
        mask_error_m2=mismatch,
        warning=cfg["warning"],
        credit=cfg["credit"],
        **stats,
    )
    rows = [{k: v for k, v in m.items() if k != "outline_uv"} for m in cfg["mark"]]
    data = {
        **info,
        label: review,
        "observations": info["observations"] + rows,
        "warning": info["warning"] + " " + review["warning"],
        "credit": info["credit"] + " " + review["credit"],
        "output_apron": len(asphalt),
        "triangles": len(all_white),
        "faces": all_white.tolist(),
        "affected": info["affected"] + affected.tolist(),
        "parents": info["parents"] + len(parents),
        "clearance_m": min(info["clearance_m"], gap),
        "max_plane_error_m": max(info["max_plane_error_m"], stats["max_plane_error_m"]),
    }
    for key in ("added_triangles", "added_vertices", "area_m2", "mask_error_m2"):
        data[key] += review[key]
    return (out, result, asphalt, gutter, all_white), data


def extend(stage_dir: Path, folder, arrays, info):
    """Continue the existing approach product in memory, before its shared TIN audit."""
    cfg, masks = _registered(stage_dir, folder)
    return partition(arrays, info, cfg, masks)


def summary(info):
    """Report both additions to the existing white section without double counting."""
    branch, rim = info["turn_review"], info["triangle_review"]
    ids = [i for row in (branch, rim) for i in row["faces"]]
    _require(
        all(
            re.fullmatch("[0-9a-f]{64}", r["settings_sha256"])
            and r["faces"]
            and r["max_boundary_error_m"] < 0.0002
            and r["clearance_m"] >= 0.05
            and r["max_plane_error_m"] < 0.0001
            for r in (branch, rim)
        )
        and len(set(ids)) == len(ids)
        and set(ids) < set(info["faces"])
        and info["collision_changed"] is False,
        "Unregistered or overlapping turn paint",
    )
    return {
        "sha256": branch["settings_sha256"],
        "rim_sha256": rim["settings_sha256"],
        "triangles": len(ids),
        "added_triangles": branch["added_triangles"] + rim["added_triangles"],
        "area_m2": branch["area_m2"] + rim["area_m2"],
    }


def review(paths, info, paving):
    expected = "turn_review" in info
    _require(
        paths.get("turn_paint", False) is expected
        and expected
        == ("triangle_review" in paving)
        == ("triangle_review" in info)
        == ("turn_sha256" in paths)
        == ("turn_rim_sha256" in paths),
        "Expected matching turn paint selection",
    )
    if expected:
        data = summary(info)
        _require(
            paths.get("slip_road") is paths.get("approach_paint") is True
            and paths["turn_sha256"] == data["sha256"]
            and paths["turn_rim_sha256"]
            == data["rim_sha256"]
            == paving["triangle_review"]["settings_sha256"],
            "Different turn settings or missing slip road",
        )
