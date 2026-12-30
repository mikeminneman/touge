"""Road-only Stage IR v2 for the ACRMapGenerator builder. All distances are metres."""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import trimesh
from pyproj import Transformer

CODE = "TSD+"
MATERIAL = "PM_SurfaceTarmacSmooth"
ASSET = "/Game/Data/Gameplay/PhysicalMaterials/" + MATERIAL
HAKONE_CREDITS = (
    "© OpenStreetMap contributors (ODbL, https://www.openstreetmap.org/copyright)",
    (
        "Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground and Ortho via AIGID "
        "(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/), processed by Touge"
    ),
)


def _ir(xyz, elevation):
    # ENU -> east, absolute elevation, south. A rotation preserves triangle winding.
    return xyz[..., [0, 2, 1]] * [1, 1, -1] + [0, elevation, 0]


def _check_faces(v, f):
    if not np.isfinite(v).all():
        raise ValueError("Collision vertices must be finite")
    if (
        f.ndim != 2
        or f.shape[1] != 3
        or not len(f)
        or f.dtype.kind not in "iu"
        or f.min() < 0
        or f.max() >= len(v)
    ):
        raise ValueError("Expected a nonempty array of valid triangle indices")
    for chunk in range(0, len(f), 65536):
        a, b, c = v[f[chunk : chunk + 65536].T]
        if np.any(np.cross(b - a, c - a)[:, 1] <= 0):
            raise ValueError("Collision faces must be nondegenerate and wound upward")


def _position_digest(vertices):
    """Compare the actual float32 glTF coordinates, including rows between gates."""
    return hashlib.sha256(np.ascontiguousarray(vertices, dtype="<f4")).hexdigest()


def _check_grid(grid, faces):
    """Pair directed edges from the GLB, with one slot per grid side or cell diagonal."""
    rows, cols = grid.shape[:2]
    vertices = grid.reshape(-1, 3)
    _require(
        len(np.unique(vertices, axis=0)) == len(vertices),
        "Duplicate collision vertices",
    )
    across = rows * (cols - 1)
    along = (rows - 1) * cols
    cells = (rows - 1) * (cols - 1)
    _require(len(faces) == 2 * cells, "Expected two collision triangles per grid cell")
    # Each edge has exactly one incident triangle in each direction, except on
    # the outer boundary. Store its sorted vertex indices as one integer per side.
    count = len(vertices)
    sides = np.zeros((across + along + cells, 2), dtype=np.int64)
    for start in range(0, len(faces), 65536):
        chunk = np.asarray(faces[start : start + 65536], dtype=np.int64)
        for k in range(3):
            a, b = chunk[:, k], chunk[:, (k + 1) % 3]
            ra, ca = np.divmod(a, cols)
            rb, cb = np.divmod(b, cols)
            _require(
                np.all((abs(ra - rb) <= 1) & (abs(ca - cb) <= 1)),
                "Collision edge skips a grid cell",
            )
            lo, hi = np.minimum(a, b), np.maximum(a, b)
            cell = np.minimum(ra, rb) * (cols - 1) + np.minimum(ca, cb)
            slot = np.where(
                ra == rb, cell, np.where(ca == cb, across + lo, across + along + cell)
            )
            sides[slot, (a < b).astype(int)] = lo * count + hi

    # A repeated edge in the same direction overwrites a slot. Check that the
    # occupied slot count equals the full number of triangle sides supplied.
    incidence = np.count_nonzero(sides, axis=1)
    _require(incidence.sum() == 3 * len(faces), "Duplicate directed collision edge")
    outer = np.zeros(len(sides), dtype=bool)
    outer[:across].reshape(rows, cols - 1)[[0, -1]] = True
    outer[across : across + along].reshape(rows - 1, cols)[:, [0, -1]] = True
    _require(np.all(incidence[outer] == 1), "Broken outer boundary of collision grid")
    opened = int(np.count_nonzero(incidence[~outer] != 2))
    _require(not opened, f"{opened} open interior collision edges")

    # Compare both endpoints of every pair in 3D. Two halves that use opposite
    # diagonals can occupy the same cell slot but have different endpoint IDs.
    shared = np.flatnonzero(~outer)
    gap = 0.0
    for start in range(0, len(shared), 65536):
        pair = sides[shared[start : start + 65536]]
        for endpoint in np.divmod(pair, count):
            delta = vertices[endpoint[:, 0]] - vertices[endpoint[:, 1]]
            gap = max(gap, float(np.linalg.norm(delta, axis=1).max()))
        _require(
            np.array_equal(pair[:, 0], pair[:, 1]),
            f"Shared collision edge endpoint mismatch, gap {gap:.6g} m",
        )
    return {
        "shared_edges": len(shared),
        "open_interior_edges": opened,
        "max_shared_gap_m": gap,
    }


def _gate_rows(s, line, widths, timing_window=None):
    """Snap every gate to a mesh row. Prefer a wide, straight, level launch."""
    total = s[-1]
    if total < 100:
        raise ValueError("At least 100 m of road required for this timing layout")
    approach = min(80, 0.12 * total)
    runoff = min(150, 0.14 * total)
    radius = min(30, 0.055 * total)

    def near(m):
        return int(np.argmin(abs(s - m)))

    def check(i):
        a, b = near(s[i] - radius), near(s[i] + radius)
        chord = line[b, :2] - line[a, :2]
        normal = np.array([-chord[1], chord[0]]) / max(np.linalg.norm(chord), 1e-9)
        sag = np.max(abs((line[a : b + 1, :2] - line[a, :2]) @ normal))
        grade = abs(line[b, 2] - line[a, 2]) / (s[b] - s[a])
        width = widths[a : b + 1].min()
        return {"sag_m": float(sag), "grade": float(grade), "width_m": float(width)}

    def penalty(i):
        c = check(i)
        return (
            max(c["sag_m"] / 0.75 - 1, 0)
            + max(c["grade"] / 0.05 - 1, 0)
            + max(4.5 - c["width_m"], 0),
            abs(s[i] - approach),
        )

    finish = near(total - runoff)
    # Inspect the available launch area of a short pilot. Bound the full-stage
    # search and preserve at least 500 timed metres after snapping to grid rows.
    last = int(np.searchsorted(s, s[finish] - 500, side="right")) - 1
    limit = min(near(250), max(near(radius), last)) if total >= 600 else near(approach)
    start = min(range(near(radius), limit + 1), key=penalty)
    if timing_window is not None:
        first, last = timing_window
        if not 0 < first < last < total:
            raise ValueError("Timing window must lie inside the road")
        start, finish = near(first), near(last)
        approach, runoff = s[start], total - s[finish]
        if min(approach, runoff) < 15 or s[finish] - s[start] < 50:
            raise ValueError("Leave at least 15 m at each end and 50 timed metres")
    timing = [near(x) for x in np.linspace(s[start], s[finish], 4)]
    stop = near(total - min(25.0, 0.35 * runoff))
    anchors = [0, *timing, stop, len(s) - 1]
    rows = [0]
    for a, b in itertools.pairwise(anchors):
        count = max(1, round((s[b] - s[a]) / 10))
        rows.extend(near(x) for x in np.linspace(s[a], s[b], count + 1)[1:])
    return np.unique(rows), timing, stop, check(start)


def export_stage(
    output_dir: Path,
    vertices: np.ndarray,
    faces: np.ndarray,
    centerline: np.ndarray,
    widths: np.ndarray,
    *,
    stage_id="hakone",
    name="Hakone Skyline",
    origin=None,
    crs="EPSG:6676",
    location="Hakone",
    country="JP",
    attribution=None,
    vertical=None,
    collision_source="Touge fitted pavement",
    timing_window=None,
) -> Path:
    """Export local ENU pavement, one right-to-left row per centerline point.

    origin is the projected easting, northing, height subtracted from the inputs.
    Pass None for local fixtures. Set location, country, crs and attribution for
    other routes. This function never reads or writes game files.
    """
    v, line = np.asarray(vertices, float), np.asarray(centerline, float)
    f = np.asarray(faces)
    w = np.broadcast_to(np.asarray(widths, float), (len(line),))
    if (
        line.ndim != 2
        or line.shape[1] != 3
        or len(line) < 3
        or v.ndim != 2
        or v.shape[1] != 3
        or len(v) % len(line)
        or len(v) < 2 * len(line)
        or not all(np.isfinite(a).all() for a in (v, line, w))
        or np.any(w <= 0)
    ):
        raise ValueError("Expected a finite road grid and positive widths")
    grid = v.reshape(len(line), -1, 3)
    span = np.linalg.norm(grid[:, 0, :2] - grid[:, -1, :2], axis=1)
    if not np.allclose(span, w, atol=0.05):
        raise ValueError("Paved mesh row spans must match total widths")
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line[:, :2], axis=0), axis=1))]
    if np.any(np.diff(s) < 1e-4) or np.max(np.diff(s)) > 5:
        raise ValueError("Expected distinct centerline stations no more than 5 m apart")
    rows, clocks, stop, start_check = _gate_rows(s, line, w, timing_window)
    z0 = float(origin[2]) if origin is not None else 0.0
    if not np.isfinite(z0):
        raise ValueError("Expected a finite elevation origin")
    xyz = _ir(line, z0)
    mesh_xyz = _ir(v, z0).astype(np.float32)
    _check_faces(mesh_xyz, f)
    mesh = trimesh.Trimesh(vertices=mesh_xyz, faces=f, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(
        material=trimesh.visual.material.PBRMaterial(name=CODE)
    )
    scene = trimesh.Scene()
    scene.add_geometry(mesh, node_name="collision", geom_name="collision")
    gate_ids = {row: i for i, row in enumerate(rows)}
    gates = []
    for row in rows:
        right, left = _ir(grid[row, [0, -1]], z0)
        gates.append(
            {
                "id": len(gates),
                "distance": float(s[row]),
                "crossing": xyz[row].tolist(),
                "left": left.tolist(),
                "right": right.tolist(),
                "width": float(w[row]),
            }
        )
    forward = np.gradient(xyz, axis=0)
    forward[:, 1] = 0
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    start, finish = clocks[0], clocks[-1]
    timed = float(s[finish] - s[start])
    timing = []
    for kind, row in zip(("start", "time", "time", "finish"), clocks, strict=True):
        gate = gates[gate_ids[row]]
        timing.append(
            {
                "type": kind,
                "split_id": len(timing),
                "gate": gate["id"],
                "distance": gate["distance"],
                "distance_from_start": float(s[row] - s[start]),
                "position": gate["crossing"],
                "forward": forward[row].tolist(),
                "left": gate["left"],
                "right": gate["right"],
            }
        )
    coords = {"axes": "x east, y up, z south (metres)"}
    if origin is not None:
        east, north, _ = map(float, origin)
        coords["origin"] = {"crs": crs, "easting": east, "northing": north}
        coords["frame"] = "Projected offsets, absolute survey elevation"
        if vertical is not None:
            coords["vertical_reference"] = vertical
        lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(
            east + line[start, 0], north + line[start, 1], errcheck=True
        )
        coords["start_geo"] = {"lat": lat, "lon": lon}
    if attribution is None:
        attribution = (
            HAKONE_CREDITS if origin is not None and location == "Hakone" else ()
        )
    uv_rows = np.unique(np.r_[np.searchsorted(s, np.arange(0, s[-1], 1)), len(s) - 1])
    stage = {
        "schema": "acrxs/stage-ir",
        "version": 2,
        "id": stage_id,
        "name": name,
        "location": {"name": location, "country": country, "surface": "Tarmac"},
        "track_type": "point_to_point",
        "direction": "forwards",
        "coordinates": coords,
        "length_m": timed,
        "total_distance_m": float(s[-1]),
        "centreline": xyz[rows].tolist(),
        "gates": gates,
        "timing": timing,
        "road_line": np.column_stack((xyz[uv_rows], w[uv_rows])).tolist(),
        "difficulty": {"width_m": float(np.median(w[start : finish + 1]))},
        "triggers": [
            {
                "type": "VehicleBox",
                "name": "EndSequenceTriggerBox",
                "position": xyz[stop].tolist(),
                "forward": forward[stop].tolist(),
                "size_whl": [float(w[stop] + 2), 4.0, 10.0],
                "distance": float(s[stop]),
                "distance_from_finish": float(s[stop] - s[finish]),
            }
        ],
        "respawn": {
            "method": "gates",
            "median_gate_spacing_m": float(np.median(np.diff(s[rows]))),
        },
        "collision": {
            "file": "collision.glb",
            "source": collision_source,
            "triangles": len(f),
            "bounds": {"min": mesh.bounds[0].tolist(), "max": mesh.bounds[1].tolist()},
            "meshes": [
                {
                    "mesh": "collision",
                    "gltf_material": CODE,
                    "acr_asset_path": ASSET,
                    "acr_physical_material": MATERIAL,
                    "triangles": len(f),
                }
            ],
        },
        "surfaces": [
            {"code": CODE, "acr_physical_material": MATERIAL, "triangles": len(f)}
        ],
        "surface_segments": [
            {"from": 0.0, "to": float(s[-1]), "surface": "TarmacSmooth", "code": CODE}
        ],
        "pacenotes": {"tokens": []},
        "objects": None,
        "render": [],
        "sources": {"producer": "Touge", "attribution": list(attribution)},
        "validation": {
            "start_line": start_check,
            "gate_rows": rows.tolist(),
            "columns": grid.shape[1],
            "position_sha256": _position_digest(mesh_xyz),
        },
    }
    dest = Path(output_dir)
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "stage.json"
    (dest / "collision.glb").write_bytes(
        scene.export(file_type="glb", include_normals=False)
    )
    path.write_text(
        json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
        encoding="utf-8",
    )
    validate(dest)
    return path


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(output: Path) -> dict:
    """Reopen Touge's single-surface IR and check the values used by the builder."""
    root = Path(output)
    if root.is_file():
        root = root.parent
    j = json.loads((root / "stage.json").read_text(encoding="utf-8"))
    try:
        return _check_stage(root, j)
    except (AttributeError, KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Missing or malformed Stage IR field ({exc})") from exc


def _check_stage(root: Path, j: dict) -> dict:
    _require(
        j.get("schema") == "acrxs/stage-ir"
        and j.get("version") == 2
        and all(isinstance(j.get(k), str) and j[k].strip() for k in ("id", "name")),
        "Invalid Stage IR v2 header",
    )
    col = j["collision"]
    _require(col["file"] == "collision.glb", "Unexpected collision file")
    scene = trimesh.load_scene(root / col["file"], process=False)
    _require(list(scene.geometry) == ["collision"], "Expected one collision mesh")
    mesh = scene.geometry["collision"]
    _check_faces(mesh.vertices, mesh.faces)
    (mat,) = col["meshes"]
    _require(
        mat["gltf_material"]
        == mesh.visual.material.name
        == j["surfaces"][0]["code"]
        == CODE
        and mat["acr_asset_path"] == ASSET
        and mat["acr_physical_material"]
        == j["surfaces"][0]["acr_physical_material"]
        == MATERIAL,
        "Collision material mismatch",
    )
    _require(
        type(col["triangles"]) is int
        and col["triangles"]
        == mat["triangles"]
        == j["surfaces"][0]["triangles"]
        == len(mesh.faces)
        and np.allclose(
            mesh.bounds,
            [col["bounds"]["min"], col["bounds"]["max"]],
            rtol=0,
            atol=0.001,
        ),
        "Collision counts or bounds mismatch",
    )
    meta, gates = j["validation"], j["gates"]
    idx = np.array(meta["gate_rows"])
    cols = meta["columns"]
    _require(
        type(cols) is int
        and cols >= 2
        and idx.ndim == 1
        and idx.dtype.kind in "iu"
        and len(idx) >= 6
        and len(mesh.vertices) == (int(idx[-1]) + 1) * cols,
        "Gate rows and columns do not span the collision vertex grid",
    )
    grid = mesh.vertices.view(np.ndarray).reshape(-1, cols, 3)
    seams = _check_grid(grid, mesh.faces)
    if "position_sha256" in meta:
        _require(
            _position_digest(mesh.vertices) == meta["position_sha256"],
            "Collision positions differ from the exported road grid",
        )
    c = np.asarray(j["centreline"], dtype=float)
    _require(
        c.shape == (len(gates), 3)
        and np.isfinite(c).all()
        and len(gates) == len(idx)
        and len(idx) >= 6
        and np.array_equal(c, [g["crossing"] for g in gates]),
        "Gate/centreline mismatch",
    )
    d = np.array([g["distance"] for g in gates])
    _require(
        d[0] == 0
        and np.isfinite(d).all()
        and d[-1] == j["total_distance_m"]
        and np.all(np.diff(d) > 0)
        and idx[0] == 0
        and all(g["id"] == i for i, g in enumerate(gates))
        and np.all(np.diff(idx) > 0),
        "Invalid gate order",
    )
    left = np.array([g["left"] for g in gates], dtype=float)
    right = np.array([g["right"] for g in gates], dtype=float)
    _require(
        left.shape == right.shape == c.shape
        and np.allclose(right, grid[idx, 0], atol=0.001, rtol=0)
        and np.allclose(left, grid[idx, -1], atol=0.001, rtol=0)
        and np.allclose(
            np.linalg.norm((left - right)[:, [0, 2]], axis=1),
            [g["width"] for g in gates],
            atol=0.001,
            rtol=0,
        ),
        "Gate edges do not match collision rows",
    )
    rightward = np.cross(np.gradient(c, axis=0), [0, 1, 0])
    _require(
        np.all(np.sum((right - left) * rightward, axis=1) > 0),
        "Gate handedness must match forward cross up",
    )
    # Interpolate the exact row's pavement height at the crossing. This also works
    # with an even number of columns where no vertex lies on the centreline.
    delta = grid[idx] - c[:, None]
    across = left - right
    across[:, 1] = 0
    across /= np.linalg.norm(across, axis=1)[:, None]
    offset = np.sum(delta * across[:, None, :], axis=2)
    err = max(abs(np.interp(0.0, x, z)) for x, z in zip(offset, delta[:, :, 1]))
    _require(
        err <= 0.001
        and np.all(np.linalg.norm(delta[:, :, [0, 2]].mean(axis=1), axis=1) <= 0.001),
        "Crossings miss the pavement centre by over 1 mm",
    )
    t = j["timing"]
    _require(
        [m["type"] for m in t] == ["start", "time", "time", "finish"]
        and all(
            type(m["gate"]) is int
            and 0 <= m["gate"] < len(d)
            and d[m["gate"]] == m["distance"]
            for m in t
        )
        and np.all(np.diff([m["distance"] for m in t]) > 0)
        and np.isclose(t[-1]["distance"] - t[0]["distance"], j["length_m"]),
        "Invalid timing or split references",
    )
    stop = j["triggers"][0]
    _require(
        stop["type"] == "VehicleBox"
        and stop["name"] == "EndSequenceTriggerBox"
        and t[-1]["distance"] < stop["distance"] < d[-1]
        and any(
            g["distance"] == stop["distance"] and g["crossing"] == stop["position"]
            for g in gates
        ),
        "Stop must be on a gate beyond finish",
    )
    for note in j["pacenotes"]["tokens"]:
        _require(
            type(note["call"]) is int
            and type(note["subcall"]) is int
            and 0 <= note["gate_distance"] <= d[-1]
            and isinstance(note["kind"], str),
            "Invalid pace note token",
        )
    warnings = []
    check = meta["start_line"]
    if check["sag_m"] > 0.75 or check["grade"] > 0.05 or check["width_m"] < 4.5:
        warnings.append(
            "Review start alignment, grade and width before testing the countdown"
        )
    if j["length_m"] > 9000:
        warnings.append("Above the stock stage-fit length threshold of 9 km")
    return {
        **seams,
        "triangles": len(mesh.faces),
        "gates": len(gates),
        "length_m": j["length_m"],
        "total_distance_m": j["total_distance_m"],
        "approach_m": t[0]["distance"],
        "runoff_m": float(d[-1] - t[-1]["distance"]),
        "max_gate_error_m": float(err),
        "surface": MATERIAL,
        "warnings": warnings,
    }
