"""Re-cut Skyline's visible road in the existing cross sections. Never edit physics."""

import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
from scipy.linalg import solveh_banded
from scipy.sparse import diags

from integrations import civil_amber, civil_dashes
from integrations.stage_preview import local, packed, sha
from touge import paint_ir, visual_grid, width
from touge.acr import _require

FRAME = "a4d5ebe7fbf8424ccc68"
# Manual channels (including transition aprons), Nagao triple line, red panels
# and the toll legend retain the exact Build 43 triangles. Guide metres.
HOLD = (
    (0, 450),
    (505, 950),
    (4850, 5130),
    (9937, 10084),
    (11438, 11582),
    (12770, 13150),
    (13940, 14007),
)


def fair(points, normal, step, low, high, length=4.2):
    """Fit a lateral displacement by minimising plan curvature plus distance.

    The normal is fixed per station. Only movement along that cross section is
    allowed. A banded solve penalises excursions before the final hard bound.
    A straight line and the interior of a parabola have zero fourth difference.
    """
    n = len(points)
    _require(
        n >= 5
        and step > 0
        and np.all(low <= high)
        and np.isfinite(points).all()
        and np.isfinite(normal).all()
        and np.allclose(np.linalg.norm(normal, axis=1), 1),
        "Bad stripe frame",
    )
    # Adjacent sections fan apart outside a bend. Measure curvature per
    # metre along the stripe so a change in row spacing isn't a steering input.
    h = np.linalg.norm(np.diff(points, axis=0), axis=1)
    _require(np.all(h > 0), "Repeated stripe station")
    a, b = 1 / h[:-1], 1 / h[1:]
    scale = 2 * length**2 / (h[:-1] + h[1:])
    d = diags(
        [a * scale, -(a + b) * scale, b * scale],
        [0, 1, 2],
        shape=(n - 2, n),
        format="csr",
    )
    q = d.T @ d
    # The offset shares both plan components. Q_ij is weighted by n_i · n_j.
    ab = np.zeros((3, n))
    for j in range(3):
        ab[j, : n - j] = q.diagonal(j) * (normal[: n - j] * normal[j:]).sum(axis=1)
    ab[0] += 1
    rhs = -((q @ (points - points[0])) * normal).sum(axis=1)
    x = solveh_banded(ab, rhs, lower=True)
    for weight in (8, 64, 512, 4096):
        target = np.clip(x, low, high)
        active = x != target
        if not active.any():
            break
        system = ab.copy()
        system[0, active] += weight
        x = solveh_banded(system, rhs + weight * active * target, lower=True)
    return np.clip(x, low, high)


def falloff(stations, holds):
    """Ease into unchanged end rows with zero slope at both ends of the fade."""
    gain = np.ones_like(stations, dtype=float)
    for lo, hi in holds:
        gap = np.maximum(lo - stations, stations - hi)
        gain = np.minimum(gain, np.clip(gap / 16, 0, 1))
    return gain * gain * (3 - 2 * gain)


def contours(grid, cuts, guide, step, broken, holds=HOLD):
    """Fit in world XY, independent of the varying asphalt midpoint."""
    first, last = grid[:, 0], grid[:, -1]
    spans = last - first
    widths = np.linalg.norm(spans, axis=1)
    normals = spans / widths[:, None]
    pitch = widths / (grid.shape[1] - 1)
    gain = falloff(guide, holds)
    original = cuts * pitch[:, None]
    before = original.reshape(-1, 3, 2).mean(axis=2)
    fitted = []
    for i, lateral in enumerate(before.T):
        # Treat the old clipped stripe as an observation, not a new road edge.
        # Keep the entire new stripe on asphalt even near a tight shoulder.
        points = first + lateral[:, None] * normals
        lo = np.maximum(-0.35, 0.090 - lateral)
        hi = np.minimum(0.35, widths - 0.090 - lateral)
        fitted.append(lateral + fair(points, normals, step, lo, hi))
    centres = np.column_stack(fitted)
    half = np.tile([0.075, 0.10, 0.075], (len(grid), 1))
    half[broken, 1] = 0.075
    proposed = np.stack((centres - half, centres + half), axis=2).reshape(-1, 6)
    result = cuts + gain[:, None] * (proposed / pitch[:, None] - cuts)
    nearest = np.rint(result)
    snap = (abs(result - nearest) * pitch[:, None] < 0.005) & (gain[:, None] > 0)
    result[snap] = nearest[snap]
    _require(
        np.isfinite(result).all()
        and np.all(np.diff(result, axis=1) >= 0)
        and np.all((result >= 0) & (result <= grid.shape[1] - 1))
        and np.array_equal(cuts[gain == 0], result[gain == 0]),
        "Overlapping stripes or changed protected road",
    )
    after = result.reshape(-1, 3, 2).mean(axis=2) * pitch[:, None]
    stats = {}
    active = gain == 1
    for i, name in enumerate(("right", "centre", "left")):
        # Departure from the local quadratic trend. Exact for a straight,
        # constant acceleration or cubic. Samples are in the same road frame.
        def ripple(positions, column=i):
            p = first + positions[:, column, None] * normals
            stride = round(3 / step)
            a, b, c, d, e = (
                p[j * stride : len(p) - (4 - j) * stride] for j in range(5)
            )
            delta = (a - 4 * b + 6 * c - 4 * d + e) / 6
            mask = active[: -4 * stride] & active[4 * stride :]
            return abs((delta * normals[2 * stride : -2 * stride]).sum(axis=1)[mask])

        old, new = ripple(before), ripple(after)
        stats[name] = {
            "p95_before_mm": float(1000 * np.percentile(old, 95)),
            "p95_after_mm": float(1000 * np.percentile(new, 95)),
            "max_before_mm": float(1000 * old.max()),
            "max_after_mm": float(1000 * new.max()),
            "max_move_m": float(abs(after[:, i] - before[:, i]).max()),
            "p95_move_m": float(
                np.percentile(abs(after[active, i] - before[active, i]), 95)
            ),
        }
    return result, stats


def _triangles(root, spec):
    raw = (root / spec["file"]).read_bytes()
    n = spec["vertices"]
    _require(
        hashlib.sha256(raw).hexdigest() == spec["sha256"]
        and len(raw) == 32 * n + 4 * spec["indices"],
        "Stale archived triangles",
    )
    xyz = np.frombuffer(raw, "<f4", n * 8).reshape(n, 8)[:, :3]
    ids = np.frombuffer(raw, "<u4", offset=n * 32).reshape(-1, 3)
    return xyz[ids]


def keys(a):
    """Exact float32 keys, including the order of each triangle's corners."""
    a = np.ascontiguousarray(a, dtype="<f4")
    return a.reshape(len(a), -1).view(np.dtype((np.void, a.strides[0]))).ravel()


def match(source, query):
    unique, inverse = np.unique(np.concatenate((source, query)), return_inverse=True)
    slots = np.full(len(unique), -1, dtype=int)
    slots[inverse[: len(source)]] = np.arange(len(source))
    ids = slots[inverse[len(source) :]]
    return ids, ids >= 0


def _replacement(archived, old, new):
    ids, ok = match(keys(archived), keys(old))
    _require(
        ok.all() and len(np.unique(ids)) == len(old),
        "Missing or duplicate old triangles in the registered material",
    )
    return np.concatenate((np.delete(archived, ids, axis=0), new))


def welded(triangles):
    points = triangles.reshape(-1, 3)
    _, idx, faces = np.unique(keys(points), return_index=True, return_inverse=True)
    return points[idx], faces.reshape(-1, 3)


def verify_partition(layers, grid):
    """Weld every shared corner including untouched panels and triple lines."""
    points, faces = welded(np.concatenate(layers))
    ids, ok = match(keys(points), keys(grid.reshape(-1, 3)))
    _require(
        ok.all() and len(np.unique(ids)) == grid.size // 3,
        "Missing original station or stale lattice",
    )
    # Restore lattice-first numbering for the existing directed-edge check.
    free = np.ones(len(points), bool)
    free[ids] = False
    order = np.argsort(np.r_[ids, np.flatnonzero(free)])
    return paint_ir.verify_edges(order[faces], grid.shape[:2])


def _replay(display, cuts, z):
    result = paint_ir.divide(
        display, visual_grid._faces(*display.shape[:2]), cuts, track_stripes=True
    )
    v, road, lines, rows, stripes = result
    return local(v, z).astype("<f4"), road, lines, rows, stripes


def _gap_mask(archive_road, original, row_count):
    pts, _, lines, rows, stripes = original
    middle = stripes == 1
    _, dark = match(keys(archive_road), keys(pts[lines[middle]]))
    spans = rows[middle]
    gap = np.zeros(row_count - 1, bool)
    gap[spans[dark]] = True
    _require(np.array_equal(dark, gap[spans]), "Partial centre-line gap")
    return gap


def _pieces(dataset, gap, amber):
    v, road, lines, rows, stripes = dataset
    # Road IDs have no interval tags. Each altered material will be matched
    # against its pre-cut counterpart by complete triangles below.
    dark = gap[rows] & (stripes == 1)
    warm = amber[rows] & (stripes == 1)
    _require(not np.any(warm & dark), "Competing gap and yellow paint")
    return v[np.vstack((road, lines[dark]))], v[lines[~(dark | warm)]], v[lines[warm]]


def intervals(stations, limits):
    """Snap inward to whole display segments without filling unseen gaps."""
    ranges = []
    mask = np.zeros(len(stations) - 1, bool)
    for lo, hi in limits:
        ids = np.flatnonzero((stations >= lo + 0.005) & (stations <= hi - 0.005))
        _require(
            len(ids) >= 2 and np.all(np.diff(ids) == 1) and not mask[ids[:-1]].any(),
            "Unusable or conflicting marking interval",
        )
        mask[ids[:-1]] = True
        ranges.append(stations[ids[[0, -1]]].tolist())
    return mask, ranges


def generate(archive: Path, output: Path, folder=Path("data/processed/skyline")):
    _require(
        not output.resolve().is_relative_to(archive.resolve()),
        "Separate preview output required",
    )
    index = json.loads((archive / "index.json").read_bytes())
    _require(
        index["project"] == "skyline"
        and index["archive"] == 43
        and index["frame"] == FRAME
        and index["axes"] == "ENU"
        and all(
            sha(folder / name) == index["hashes"][name]
            for name in ("road.npz", "mesh.npz")
        ),
        "Wrong Skyline survey",
    )
    specs = {q["name"]: q for q in index["meshes"]}
    original = {
        k: _triangles(archive, specs[k])
        for k in ("road", "paint", "touge_flank", "touge_vermilion")
    }
    output.mkdir(parents=True, exist_ok=True)
    with np.load(folder / "mesh.npz") as mesh, np.load(folder / "road.npz") as road:
        z = mesh["origin"][2]
        _require(
            np.array_equal(mesh["origin"], index["origin"])
            and width.frame_id(road) == FRAME,
            "Changed surface origin",
        )
        arc = mesh["station"]
        step = arc[-1] / (len(arc) - 1)
        guide = np.interp(arc, road["arc"], road["s"])
        grid = mesh["vertices"].reshape(len(arc), -1, 3)
        ir = (grid[:, :, [0, 2, 1]] * [1, 1, -1] + [0, z, 0]).astype("<f4")
        cuts = paint_ir.stripe_edges(ir, road)
        retained, _ = visual_grid._select_rows(ir, cuts, step)
        display = ir[retained]
    baseline = _replay(display, cuts[retained], z)
    gap = _gap_mask(original["road"], baseline, len(display))
    starts = np.flatnonzero(gap & ~np.r_[False, gap[:-1]])
    ends = np.flatnonzero(gap & ~np.r_[gap[1:], False]) + 1
    caps = np.column_stack((guide[retained[starts]], guide[retained[ends]]))
    register = sorted(
        w["caps_m"]
        for k in ("south_dashes", "center_dashes")
        for w in index[k]["windows"]
    )
    _require(
        len(caps) == len(register) == 233
        and np.allclose(caps, register, rtol=0, atol=0.02),
        "Unregistered gap",
    )
    # Only between consecutive measured gaps. Both width transitions lie
    # under unpainted asphalt. Do not extrapolate by phase or road width.
    new_gaps, added = intervals(guide[retained], civil_dashes.extra_gaps())
    amber, warm = intervals(guide[retained], civil_amber.RUNS)
    _require(not (gap & new_gaps).any(), "Repeated gap")
    broken = np.zeros(len(arc), bool)
    for a, b in itertools.pairwise(np.vstack((added, caps))):
        if 8.75 <= b[0] - a[0] <= 11.25:
            broken |= (guide >= a.mean()) & (guide <= b.mean())
    adjusted, stats = contours(grid[:, :, :2], cuts, guide, step, broken)
    revised = _replay(display, adjusted[retained], z)
    old = _pieces(baseline, gap, np.zeros_like(gap))
    new = _pieces(revised, gap | new_gaps, amber)
    entries = []
    for name, before, after in zip(
        ("road", "paint", "civil_yellow"), old, new, strict=True
    ):
        # Subtract the common triangles first. This preserves all earlier
        # local subdivisions, even if their parent faces no longer exist.
        if name == "civil_yellow":
            specs[name] = {
                "name": name,
                "file": name + ".bin",
                "kind": "paint",
                "color": "#df9c35",
            }
            result = after
        else:
            ia, ib = keys(before), keys(after)
            _, same = match(ia, ib)
            _, prior = match(ib, ia)
            result = _replacement(original[name], before[~prior], after[~same])
        original[name] = result
        vertices, faces = welded(result)
        points, ids = packed(vertices.astype(float), faces)
        target = output / (name + ".bin")
        target.write_bytes(points.tobytes() + ids.tobytes())
        entries.append(
            {
                **specs[name],
                "sha256": sha(target),
                "vertices": len(points),
                "indices": ids.size,
            }
        )
    paired = verify_partition(list(original.values()), local(display, z).astype("<f4"))
    return {
        "meshes": entries,
        "report": {
            "statistics": stats,
            "paired_edges": paired,
            "gaps": len(caps),
            "new_gaps_m": added,
            "yellow_runs_m": warm,
            "rows": len(retained),
            "source_rows": len(arc),
            "adjusted_m": float(step * (falloff(guide, HOLD) > 0).sum()),
            "dash_width_m": 0.15,
            "solid_width_m": 0.20,
            "edge_width_m": 0.15,
        },
    }
