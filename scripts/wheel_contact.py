"""Offline rigid-tyre contact on prepared road and adjacent terrain triangles.

Coordinates are east, north and elevation in metres. The tyre is a rigid
cylinder with a horizontal axle. This measures the minimum centre height
above a single-valued surface, without suspension or collision dynamics.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, paint_ir, project, terrain_ir
from touge.acr import _require


def _edge_max(A, B, r):
    """Max z+sqrt(r²-x²) on each already clipped 3D segment, x longitudinal."""
    x0, x1 = A[..., 0], B[..., 0]
    dx = x1 - x0
    dz = B[..., 2] - A[..., 2]
    slope = dz / np.where(abs(dx) > 1e-12, dx, 1.0)
    xm = r * slope / np.hypot(1, slope)
    t = np.where(
        abs(dx) > 1e-12,
        (xm - x0) / np.where(abs(dx) > 1e-12, dx, 1.0),
        (dz > 0).astype(float),
    )
    t = np.clip(t, 0, 1)
    return A[..., 2] + t * dz + np.sqrt(np.maximum(0, r**2 - (x0 + t * dx) ** 2))


def _polygon_max(tris, r, w):
    """For a plane the lateral derivative is constant. Test all three clipped
    triangle sides plus the two tyre shoulders. No grid sampling of contacts."""
    A = tris
    B = tris[:, [1, 2, 0]]
    ray = B - A
    L = np.array([r, w * 0.5])
    step = ray[:, :, :2]
    flat = abs(step) < 1e-12
    a = -A[:, :, :2]
    t0 = (a - L) / np.where(flat, 1.0, step)
    t1 = (a + L) / np.where(flat, 1.0, step)
    left = np.maximum(0, np.where(flat, -np.inf, np.minimum(t0, t1)).max(2))
    right = np.minimum(1, np.where(flat, np.inf, np.maximum(t0, t1)).min(2))
    active = (left <= right) & ~np.any(flat & (abs(a) > L), axis=2)
    levels = _edge_max(A + ray * left[..., None], A + ray * right[..., None], r)
    height = np.where(active, levels, -np.inf).max(1)
    # If a shoulder clips a face, find its longitudinal interval.
    normal = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
    if (np.abs(normal[:, 2]) < 1e-14).any():
        raise ValueError("vertical or collapsed triangle")
    plane = -normal[:, :2] / normal[:, 2, None]
    for y in [-w * 0.5, w * 0.5]:
        dy = ray[:, :, 1]
        t = (y - A[:, :, 1]) / np.where(abs(dy) > 1e-12, dy, 1.0)
        valid = (t >= 0) & (t <= 1) & (abs(dy) > 1e-12)
        x = A[:, :, 0] + ray[:, :, 0] * t
        lo = np.maximum(-r, np.min(np.where(valid, x, np.inf), axis=1))
        hi = np.minimum(r, np.max(np.where(valid, x, -np.inf), axis=1))
        xbest = r * plane[:, 0] / np.hypot(1, plane[:, 0])
        q = np.where(lo <= hi, np.clip(xbest, lo, hi), 0.0)
        value = (
            A[:, 0, 2]
            + plane[:, 0] * (q - A[:, 0, 0])
            + plane[:, 1] * (y - A[:, 0, 1])
            + np.sqrt(np.maximum(0, r**2 - q * q))
        )
        height = np.where(lo <= hi, np.maximum(height, value), height)
    return height


class Contact:
    def __init__(self, triangles):
        self.tris = np.asarray(triangles, float)
        _require(
            self.tris.ndim == 3
            and self.tris.shape[1:] == (3, 3)
            and np.isfinite(self.tris).all(),
            "Invalid contact triangles",
        )
        self.tree = sh.STRtree(sh.polygons(self.tris[:, :, :2]))

    def support(self, centres, forward, left, r=0.32, w=0.205):
        _require(
            np.isfinite([r, w]).all() and r > 0 and w > 0,
            "Positive tyre dimensions required",
        )
        _require(
            centres.ndim == 2
            and centres.shape[1] == 2
            and centres.shape == forward.shape == left.shape
            and np.isfinite(centres).all(),
            "Invalid wheel poses",
        )
        _require(
            np.allclose(np.linalg.norm(forward, axis=1), 1)
            and np.allclose(np.linalg.norm(left, axis=1), 1)
            and np.allclose((forward * left).sum(1), 0),
            "Invalid wheel axes",
        )
        out = np.full(len(centres), -np.inf)
        for start in range(0, len(out), 2500):
            q = centres[start : start + 2500]
            t = forward[start : start + 2500]
            n = left[start : start + 2500]
            radius = r * abs(t) + w / 2 * abs(n)
            i, j = self.tree.query(sh.box(*(q - radius).T, *(q + radius).T))
            m = self.tris[j].copy()
            delta = m[:, :, :2] - q[i, None]
            m[:, :, 0] = np.einsum("ijk,ik->ij", delta, t[i])
            m[:, :, 1] = np.einsum("ijk,ik->ij", delta, n[i])
            z = _polygon_max(m, r, w)
            np.maximum.at(out, i + start, z)
        if not np.isfinite(out).all():
            raise ValueError("empty contact footprint")
        return out


def _load_surface(path):
    with np.load(path, allow_pickle=False) as data:
        xyz = data["east_north_height_m"]
        faces = data["faces"]
    _require(
        xyz.ndim == 2
        and xyz.shape[1] == 3
        and np.isfinite(xyz).all()
        and faces.ndim == 2
        and faces.shape[1] == 3
        and len(faces) > 0
        and np.issubdtype(faces.dtype, np.integer)
        and faces.min() >= 0
        and faces.max() < len(xyz),
        "Invalid shoulder file",
    )
    return xyz[faces].astype(float)


def _outline(tris):
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    _require(np.all(normal[:, 2] > 1.0e-10), "Reversed or collapsed shoulder")
    shapes = sh.polygons(tris[:, :, :2])
    _require(sh.coverage_is_valid(shapes), "Overlapping or split shoulder faces")
    patch = sh.coverage_union_all(shapes)
    _require(
        patch.is_valid and patch.geom_type == "Polygon" and not patch.interiors,
        "Disconnected or incomplete shoulder",
    )
    border = {}
    for face in tris:
        for a, b in zip(face, face[[1, 2, 0]], strict=True):
            edge = tuple(a), tuple(b)
            if edge[::-1] in border:
                del border[edge[::-1]]
            else:
                border[edge] = True
    return border.keys()


def _replace(terrain, reference, candidate):
    """Require every original triangle and the exact 3D patch border."""
    _require(_outline(reference) == _outline(candidate), "Changed shoulder boundary")
    index = {tri.tobytes(): i for i, tri in enumerate(terrain)}
    ids = [index.get(t.tobytes(), -1) for t in reference]
    _require(
        -1 not in ids and len(set(ids)) == len(reference), "Stale shoulder triangles"
    )
    return np.vstack([np.delete(terrain, ids, axis=0), candidate])


def _stage(folder, first, last, side, trial, reach):
    """Read a prepared painted stage. Never modify either mesh on disk."""
    stage, doc, raw = terrain_ir._read(folder)
    meta = stage["validation"]
    rows, cols = meta["gate_rows"][-1] + 1, meta["columns"]
    _require(
        0 <= first <= last < rows and side in ("left", "right"),
        "Invalid full-resolution rows or side",
    )
    origin = stage["coordinates"].get("origin", {"easting": 0.0, "northing": 0.0})
    pavement, road = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    terrain, grs = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
    paint, lines = terrain_ir._arrays(doc, raw, 2, paint_ir.PAINT)
    grid = pavement[: rows * cols].reshape(rows, cols, 3)
    _require(
        np.array_equal(paint, pavement)
        and acr._position_digest(pavement) == meta["paint"]["position_sha256"]
        and acr._position_digest(grid) == meta["position_sha256"]
        and acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
        "Stale collision vertices",
    )
    terrain_ir._check_tin(grid, terrain, grs, meta["terrain"]["outer_count"])
    paint_ir.verify_edges(np.vstack([road, lines]), (rows, cols))

    def enu(vertices):
        return vertices[..., [0, 2, 1]].astype(float) * [1.0, -1.0, 1.0] + [
            origin["easting"],
            origin["northing"],
            0.0,
        ]

    grid = enu(grid)
    rim = grid[first : last + 1, -1 if side == "left" else 0, :2]
    lo, hi = rim.min(0) - reach, rim.max(0) + reach
    digest = project.sha(folder / "collision.glb")
    if trial is not None:
        audit = json.loads((trial / "audit.json").read_bytes())
        _require(
            audit["surface_digests"]["collision"] == digest, "Stale control surface"
        )
        ref = _load_surface(trial / "control_collision.npz")
        proposal = _load_surface(trial / "candidate_collision.npz")
        xy = ref[:, :, :2]
        _require(
            np.all(xy.min((0, 1)) <= hi) and np.all(xy.max((0, 1)) >= lo),
            "Study does not overlap selected rows",
        )

    def select(vertices, faces, extra=None):
        # Use projected bounding boxes to keep long triangles crossing the study.
        v = enu(vertices)
        lower, upper = lo, hi
        if extra is not None:
            lower = np.minimum(lower, extra.min((0, 1)))
            upper = np.maximum(upper, extra.max((0, 1)))
        ids = np.arange(len(faces))
        for k in [0, 1]:
            x = v[faces[ids], k]
            ids = ids[(x.min(1) <= upper[k]) & (x.max(1) >= lower[k])]
        return v[faces[ids]]

    land = select(terrain, grs, xy if trial is not None else None)
    tarmac = select(pavement, np.vstack([road, lines]))
    cases = {"control": np.vstack([land, tarmac])}
    if trial is not None:
        cases["candidate"] = np.vstack([_replace(land, ref, proposal), tarmac])
    return grid, cases, digest


OFFSETS = np.arange(-32, 71) * 0.01


def measure(grid, triangles, rows, side, radius, width, yaw):
    """Compare each wheel height to an extended local road plane.

    Positive offsets and yaw both point out from the selected pavement edge.
    Sampling is by original row, never by the compact display grid.
    """
    _require(
        side in ("left", "right") and np.isfinite(yaw) and abs(yaw) <= 90,
        "Invalid approach",
    )
    left = side == "left"
    rim = grid[:, -1 if left else 0]
    across = rim - grid[:, -2 if left else 1]
    norm = np.linalg.norm(across[:, :2], axis=1)
    _require(np.all(norm > 0), "Collapsed road edge")
    n = across[:, :2] / norm[:, None]
    t = n[:, ::-1] * ([1, -1] if left else [-1, 1])
    along = np.gradient(rim, axis=0)
    step = (along[:, :2] * t).sum(1)
    _require(np.all(step > 0), "Non-forward road rows")
    bank = across[:, 2] / norm
    grade = (along[:, 2] - bank * (along[:, :2] * n).sum(1)) / step
    c, s = np.cos(np.deg2rad(yaw)), np.sin(np.deg2rad(yaw))
    forward = (c * t + s * n)[rows]
    normal = (c * n - s * t)[rows]
    along_wheel = (c * grade + s * bank)[rows]
    across_wheel = (c * bank - s * grade)[rows]
    offsets = OFFSETS[None, :]
    centres = rim[rows, None, :2] + n[rows, None, :] * offsets[:, :, None]
    base = (
        rim[rows, 2]
        + radius * np.hypot(1, along_wheel)
        + 0.5 * width * abs(across_wheel)
    )
    extended = base[:, None] + bank[rows, None] * offsets
    # The full rectangular sweep for each row must remain on the mesh.
    # A contact maximum alone could otherwise conceal an unsupported gap.
    back = forward * radius
    reach = normal * width / 2
    corners = np.vstack(
        [
            centres[:, i] + a * back + b * reach
            for i in (0, -1)
            for a in (-1, 1)
            for b in (-1, 1)
        ]
    )
    swept = sh.convex_hull(
        sh.multipoints(corners.reshape(8, len(rows), 2).transpose(1, 0, 2))
    )
    coverage = sh.coverage_union_all(sh.polygons(triangles[:, :, :2]))
    sh.prepare(coverage)
    _require(sh.covers(coverage, swept).all(), "Tyre sweep leaves the terrain")
    actual = Contact(triangles).support(
        centres.reshape(-1, 2),
        np.repeat(forward, len(OFFSETS), axis=0),
        np.repeat(normal, len(OFFSETS), axis=0),
        radius,
        width,
    )
    return actual.reshape(extended.shape) - extended


def _range(values):
    return (
        [round(float(q), 5) for q in np.percentile(values, [0, 50, 100])]
        if len(values)
        else None
    )


def summary(loss, rows):
    def threshold(amount):
        hit = loss <= -amount
        selected = hit.any(1)
        return {
            "rows": int(selected.sum()),
            "first_offset_m": _range(OFFSETS[hit[selected].argmax(1)]),
        }

    worst = loss.min(1)
    return {
        "loss_10cm": threshold(0.10),
        "loss_20cm": threshold(0.20),
        "delta_at_offset_m": {
            str(cm / 100): _range(loss[:, cm + 32]) for cm in [-16, 0, 15, 25, 32, 45]
        },
        "lowest_delta_m": round(float(worst.min()), 5),
        "lowest_row": int(rows[worst.argmin()]),
    }


def compare(folder, first, last, side, trial=None, radius=0.32, width=0.205, yaw=0.0):
    _require(
        np.isfinite([radius, width, yaw]).all() and radius > 0 and width > 0,
        "Invalid tyre dimensions",
    )
    grid, cases, digest = _stage(
        folder, first, last, side, trial, 1.0 + radius + width / 2
    )
    rows = np.arange(first, last + 1)
    reports = {
        k: measure(grid, v, rows, side, radius, width, yaw) for k, v in cases.items()
    }
    results = {
        "collision_sha256": digest,
        "rows": [first, last],
        "side": side,
        "radius_m": radius,
        "width_m": width,
        "yaw_out_deg": yaw,
        "offsets_m": [-0.32, 0.70, 0.01],
        "range_order": ["minimum", "median", "maximum"],
        "warning": "Static rigid tyre support relative to an extended road plane. Vehicle dynamics and roadside objects are omitted.",
    }
    for key, table in reports.items():
        results[key] = summary(table, rows)
    if trial is not None:
        results["candidate_file_sha256"] = project.sha(
            trial / "candidate_collision.npz"
        )
        diff = reports["candidate"] - reports["control"]
        extent = (
            abs(np.cos(np.deg2rad(yaw))) * width / 2
            + abs(np.sin(np.deg2rad(yaw))) * radius
        )
        inboard = OFFSETS <= -extent
        results["nominally_inboard_max_abs_change_m"] = (
            round(float(abs(diff[:, inboard]).max()), 6) if inboard.any() else None
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument(
        "--rows", nargs=2, type=int, required=True, metavar=("FIRST", "LAST")
    )
    parser.add_argument("--side", choices=["left", "right"], required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--radius", type=float, default=0.32)
    parser.add_argument("--width", type=float, default=0.205)
    parser.add_argument("--yaw", type=float, default=0.0)
    args = parser.parse_args()
    result = compare(
        args.stage,
        *args.rows,
        args.side,
        args.candidate,
        args.radius,
        args.width,
        args.yaw,
    )
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
