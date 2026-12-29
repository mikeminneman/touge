"""Native planting checks on the registered terrain and scene. ENU metres."""

import numpy as np
import shapely as sh
import trimesh

from integrations import stage_preview, verge_sites
from touge.acr import _require
from touge.project import sha

# Reported full bounding-box spans in metres, plus half a centimetre for
# readback rounding. Axes are X, Z, Y in native template order. These are
# conservative box corners, not observations of individual blades or roots.
BOUNDS = np.array([[0.60, 0.60, 0.35], [0.89, 0.84, 0.54], [1.51, 1.65, 1.60]]) + 0.005


def corners(sites, scales, yaw):
    a = np.asarray(sites, dtype=float)
    dimensions = BOUNDS[a[:, 5].astype(int)] * np.asarray(scales)[:, None]
    # Use the six-decimal quaternion the IR would store, then rotate from
    # X east, Z south into local E,N. A zero yaw must invert local Z.
    half = np.asarray(yaw) * 0.5
    angle = 2 * np.arctan2(np.round(np.sin(half), 6), np.round(np.cos(half), 6))
    c, s = np.cos(angle), np.sin(angle)
    matrix = np.stack([c, s, s, -c], axis=1).reshape(-1, 2, 2)
    signs = np.array([[1, 1], [1, -1], [-1, 1], [-1, -1]])
    local = 0.5 * dimensions[:, None, :2] * signs
    return a[:, None, :2] + local @ matrix, dimensions[:, 2]


def seated(terrain, sites, scales, yaw, sink):
    """Reject gross clipping or suspension without trying to move the bank."""
    samples, heights = corners(sites, scales, yaw)
    root = np.asarray(sites)[:, 2]
    surface, _ = verge_sites._surface(*terrain, samples.reshape(-1, 2))
    delta = np.abs(surface.reshape(-1, 4) - root[:, None])
    return np.all(np.isfinite(delta) & (delta <= (heights - sink)[:, None]), axis=1)


def _clearance(mesh, xy, radius):
    """Distance after each plant's circular envelope, including vertical faces."""
    points, faces = mesh
    triangles = sh.convex_hull(sh.multipoints(points[faces, :2]))
    (i, _), d = sh.STRtree(triangles).query_nearest(
        sh.points(xy), all_matches=False, return_distance=True
    )
    _require(len(i) == len(xy), "Missing placement obstacle geometry")
    result = np.empty(len(xy))
    result[i] = d - radius[i]
    return result


def _horizontal(parts, xy):
    """Project complete IR quads, preserving thin and vertical members."""
    from integrations import utility_spans

    quads = np.vstack(list(utility_spans._quads(parts)))
    _require(np.isfinite(quads).all(), "Invalid projected strip bounds")
    polygons = sh.convex_hull(sh.multipoints(quads[:, :, [0, 2]] * [1, -1]))
    points = sh.points(xy)
    (i, _), dist = sh.STRtree(polygons).query_nearest(
        points, all_matches=False, return_distance=True
    )
    _require(len(i) == len(points), "Incomplete projected strip clearance")
    result = np.empty(len(points))
    result[i] = dist
    return result


def _utility(stage, xy, radius):
    """Reserve complete projected spans, including the undersides of arms.

    Source strip transforms use IR X east, Y up, Z south. A pole may
    be hollow in plan, so reserve the area inside each pole as well.
    """
    from integrations import utility_spans as lines

    obj = stage.get("objects", {})
    summary = stage["validation"].get("utility")
    present = {k for k in obj.get("templates", {}) if k.startswith(lines.PREFIX)}
    if summary is None:
        _require(
            not present
            and not any(
                item["template"].startswith(lines.PREFIX)
                for item in obj.get("instances", ())
            ),
            "Unregistered utility strip",
        )
        return None
    parts = lines._selection(obj)
    _require(
        summary.get("enabled")
        and present == parts.keys()
        and len(parts) == summary["strips"] > 0
        and lines._digest(parts) == summary["strip_sha256"],
        "Stale utility placement",
    )
    roots = np.asarray(summary["roots"], dtype=float)
    shaft = summary.get("camera", {}).get("terminal", {}).get("radius_m", lines.RADIUS)
    _require(
        roots.ndim == 2
        and roots.shape[1] == 3
        and len(roots)
        and np.isfinite(roots).all()
        and np.isfinite(shaft)
        and shaft > 0,
        "Invalid utility bounds",
    )
    result = _horizontal(parts, xy)
    for centre in roots[:, [0, 2]] * [1, -1]:
        result = np.minimum(result, np.linalg.norm(xy - centre, axis=1) - shaft)
    return result - radius


def exclusion(stage, prepared, preview, index, xy, radius):
    """Check added layers in plan view, including their interiors and overhangs."""
    from integrations import path_fence

    keep = np.ones(len(xy), bool)
    checks = {}
    fence = path_fence._registered(stage)
    if fence is not None:
        gap = _horizontal(fence[0], xy) - radius
        keep &= gap > 0.35
        checks["path_fence"] = gap
    utility = _utility(stage, xy, radius)
    if utility is not None:
        keep &= utility > 0.35
        checks["utility"] = utility
    for name, margin in (("gutter", 0.35), ("grove", 1.5)):
        layer = "touge_" + name
        active = (
            (prepared / "render/touge_gutter.json").is_file()
            if name == "gutter"
            else "grove" in stage["validation"]
        )
        _require(
            sum(m["name"] == layer for m in index["meshes"]) == int(active),
            f"Unexpected or missing {name} preview",
        )
        if not active:
            continue
        mesh = verge_sites._mesh(preview, index, layer)
        if name == "grove":
            from integrations.verge_banks import _same_mesh

            meta = stage["validation"]["grove"]
            for ext in ("glb", "dds"):
                key = f"render/{layer}.{ext}"
                _require(
                    meta[ext + "_sha256"]
                    == index["hashes"].get(key)
                    == sha(prepared / key),
                    "Grove assets differ from the registered preview",
                )
            src = trimesh.load_scene(
                prepared / "render/touge_grove.glb", process=False
            ).geometry["grove"]
            _same_mesh(
                mesh, stage_preview.local(src.vertices, index["origin"][2]), src.faces
            )
        d = _clearance(mesh, xy, radius)
        keep &= d > margin
        checks[name] = d
    return keep, checks
