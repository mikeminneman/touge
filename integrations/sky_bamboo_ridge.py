"""Wind-swept ridge shrubs. Private, row-addressed V9 viewer option.

Original anchors in local east, north, up with survey origin. All geometry
math uses east, south, up metres, converted back to the viewer cm on export.
"""

import json
from math import atan2, cos
from random import Random

import numpy as np
from scipy.spatial import ConvexHull, cKDTree

from integrations import sky_bamboo as kit
from integrations import sky_bamboo_guard as guard
from integrations import sky_bamboo_sector as sector
from integrations.growth_bend_review import eye
from integrations.growth_sites import require

HOME = kit.LAB / "ridge"
EDGE = "0ac0128685ec97e9e390785270443c944ae2fe6ae662b082dbfea24a8ddc77ba"
HOLDS = "fe99a6b5e446d822c110252e37380257251d91cbd6a3fea14d8ecf6621d013d1"
LEVELS = (144, 56, 16)
# In order of registered stem, not in order of azimuth. Short oblique
# branches around a pair of unequal leaders give the stand a windward face.
TIPS = {
    "Bamboo": (
        1,
        0.81,
        0.73,
        0.56,
        0.59,
        0.93,
        0.45,
        0.68,
        0.64,
        0.96,
        0.38,
        0.53,
        0.46,
        0.43,
        0.65,
        0.31,
        0.38,
        0.72,
        0.32,
        0.54,
        0.39,
        0.81,
        0.45,
        0.56,
    ),
    "Coppice": (
        1,
        0.42,
        0.63,
        0.81,
        0.58,
        0.42,
        0.90,
        0.37,
        0.64,
        0.51,
        0.33,
        0.57,
        0.69,
        0.46,
        0.46,
        0.48,
        0.35,
        0.71,
        0.38,
        0.46,
        0.34,
        0.61,
        0.41,
        0.37,
    ),
}
# Retain the actual vertices supporting the maximum transformed height at
# all three distances, including slopes. Recheck with both transform bases.
PIN = {
    "Bamboo": {(0, 0), (0, 1), (1, 1), (5, 0), (5, 1), (9, 1)},
    "Coppice": {(0, 0), (0, 1), (6, 1)},
}


def read_edge():
    folder = kit.EDGE / "kit"
    manifest = json.loads(kit.checked(folder / "hashes.json", EDGE))
    files = {s: kit.checked(folder / s, pin) for s, pin in manifest.items()}
    original = kit.source()
    require(
        files.keys() == original.keys()
        and all(v == original[k] for k, v in files.items() if k.endswith(".dds")),
        "Edge atlas mismatch",
    )
    return {n: kit.baseline(files, n) for n in kit.PLANTS}


def fork(name, i, old, planes):
    """One rooted ribbon, bowed away from the leader at the lower nodes."""
    b = name == "Bamboo"
    rng = Random((3564 if b else 7243) + 131 * i)
    u = rng.uniform
    p = old[i].copy()
    theta = atan2(*p[0].mean(0)[1::-1])
    tall = TIPS[name][i]
    elevation = old[0, 3, 0, 2] * tall
    foot = tall <= 0.47
    sweep = (0.46 if b else 0.66) * cos(theta - (1.4 if b else 0.6)) + u(-0.17, 0.17)
    spread = u(0.85, 1.22) if not foot else u(0.62, 1.02)
    reach = u(0.94, 0.995) if i < 14 else u(0.82, 0.985)
    angle = theta + u(-0.22, 0.22)
    base = u(0.085, 0.17) if i < 8 or foot else u(0.18, 0.32)
    roll = u(-0.23, 0.23)
    tile = (i + (i // 4)) % 2
    uv = np.empty((4, 2, 2))
    for j, s in enumerate((-1, 1)):
        locked = (i, j) in PIN[name]
        if not locked:
            z = elevation * (1 + min(0, s * roll))
            a = angle + sweep + s * spread * u(0.50, 0.94)
            p[3, j] = sector.station(planes, a, z, u(0.85, 0.997))
        tip = p[3, j, 2]
        low = min(tip * 0.43, base + u(-0.018, 0.034) + (s * roll + 0.23) * 0.17)
        bow = min(tip * 0.8, max(low + 0.07, tip * u(0.49, 0.70)))
        p[1, j] = sector.station(
            planes, angle + s * spread + u(-0.17, 0.14), low, reach
        )
        p[2, j] = sector.station(
            planes,
            angle + 0.43 * sweep + s * spread * u(0.83, 1.13),
            bow,
            u(0.92, 0.997),
        )
        # Use a complete spray on each outward arm. Alternate the two
        # botanical tiles, never moving a sample onto another species.
        for k, (span, v) in enumerate(
            (
                (0.32, 0.963),
                (0.34, 0.69 if not foot else 0.60),
                (0.45, 0.382),
                (0.489, 0.013),
            )
        ):
            uv[k, j] = [
                (tile + 0.5 + s * span * (-1 if i % 3 else 1)) * 0.5,
                (kit.PLANTS.index(name) + v) * 0.5,
            ]
    return p, uv


def shape(name, edge, original):
    planes = kit.hull(original)
    old = kit.arrays(edge[0])[0].reshape(24, 4, 2, 3)
    fans = [fork(name, i, old, planes) for i in range(24)]
    meshes = []
    for lod, active in enumerate((range(24), range(14), kit.FAR[name])):
        nodes = [0, 1, 3] if lod else [0, 1, 2, 3]
        pos = np.vstack([fans[i][0][nodes] for i in active]).reshape(-1, 3)
        uv = np.vstack([fans[i][1][nodes] for i in active]).reshape(-1, 2)
        if lod == 2:
            mid = (np.floor(uv[:, 0] * 2) + 0.5) * 0.5
            uv[:, 0] = mid + 0.76 * (uv[:, 0] - mid)
        meshes.append(
            {
                "pos": np.round(pos * 100, 5).tolist(),
                "uv": np.round(uv, 8).tolist(),
                "indices": edge[lod]["indices"][:],
            }
        )
    kit.validate(name, original, meshes)
    require(
        np.array_equal(sector.supports(original), sector.supports(meshes)),
        "Changed contact edge",
    )
    return meshes


def variant():
    edge, raw = read_edge(), kit.source()
    return {n: shape(n, edge[n], kit.baseline(raw, n)) for n in kit.PLANTS}


def timed(drive, xy):
    """Project to the nearest polyline segment in the horizontal plane."""
    points = drive[:, 1:3]
    v = np.diff(points, axis=0)
    v2 = (v * v).sum(1)
    require(v2.min() > 0 and np.all(np.diff(drive[:, 4]) > 0), "Bad drive")
    mid = cKDTree(points[:-1] + v * 0.5)
    near = cKDTree(points).query(xy)[0]
    # No segment farther than this midpoint bound can be closer.
    batch = mid.query_ball_point(xy, near + 0.5 * np.sqrt(v2.max()) + 1e-7)
    ids = np.concatenate(batch).astype(int)
    lens = np.array(list(map(len, batch)))
    k = np.repeat(np.arange(len(xy)), lens)
    r = xy[k] - points[ids]
    f = np.clip((r * v[ids]).sum(1) / v2[ids], 0, 1)
    error = np.square(r - f[:, None] * v[ids]).sum(1)
    best = np.lexsort((ids, error, k))[np.cumsum(lens) - lens]
    a = ids[best]
    return drive[a, 4] + f[best] * (drive[a + 1, 4] - drive[a, 4])


def raised(drive, rows, origin):
    """Hold Edge if a padded cylinder touches the raised two-way sight sweep.

    Convex envelopes contain every half-metre beam through 55 m in groups
    of 5 m of eyes and 5 m of targets. Tested continuously within each hull.
    """
    xyz = rows["xyz"].astype(float)
    xyz[:, 2] += origin
    radius = rows["radius"].astype(float) + 0.12
    low, high = xyz[:, 2] - 0.57, xyz[:, 2] + rows["height"].astype(float) + 0.12
    tree = cKDTree(xyz[:, :2])
    extra = np.zeros(len(rows), bool)
    m = np.arange(3850.0, 7150.01, 0.5)
    sides = np.array([-1.45, 0, 1.45])
    require(
        abs(
            eye(drive, 4000.0, 0.0, 0.0)[2]
            - np.interp(4000.0, drive[:, 4], drive[:, 3])
            - origin
        )
        < 1e-6,
        "Sightline datum mismatch",
    )
    stations = np.repeat(m[:, None], len(sides), axis=1)
    cap = np.stack([eye(drive, stations, sides, h) for h in (0.4, 1.2)], axis=1)
    for sign in (1, -1):
        eyes = eye(drive, m, -1.45 * sign, 1.4)
        for i in range(120, len(m) - 120, 10):
            first = eyes[i : i + 11]
            ids = np.asarray(tree.query_ball_point(first[0, :2], 70), int)
            if not len(ids):
                continue
            for d in range(20, 110, 10):
                q = ids[~extra[ids]]
                if not len(q):
                    break
                lo = i + (d if sign > 0 else -d - 10)
                tips = cap[lo : lo + 21].reshape(-1, 3)
                require(
                    np.linalg.norm(tips[:, :2] - first[0, :2], axis=1).max()
                    + radius.max()
                    < 70,
                    "Short broad phase",
                )
                eq = ConvexHull(np.vstack([first, tips])).equations
                margin = (
                    xyz[q, :2] @ eq[:, :2].T
                    + eq[:, 3]
                    + np.minimum(low[q, None] * eq[:, 2], high[q, None] * eq[:, 2])
                    - radius[q, None] * np.linalg.norm(eq[:, :2], axis=1)
                )
                extra[q[margin.max(1) <= 1e-5]] = True
    return extra


def records():
    old = json.loads(kit.checked(kit.LAB / "edge-screen/holds.json", HOLDS))
    require(
        old["kit_sha256"] == EDGE and old["v9_sha256"] == kit.V9_SHA, "Changed guard"
    )
    prev = {(f, i) for f, ids in old["packets"].items() for i in ids}
    roots, names = guard.read()
    held = np.array([key[:2] in prev for key in names])
    require(len(prev) == held.sum() == 829, "Lost an Edge warning")
    meta = json.loads(kit.checked(kit.V9 / "index.json", kit.V9_SHA))
    drive = np.frombuffer(guard.packet(meta["drive"]), "<f8").reshape(-1, 6)
    return roots, names, held, drive, meta["origin"][2]


def choose(roots, names, held, drive, origin):
    t = timed(drive, roots["xyz"][:, :2].astype(float))
    active = (t >= 4000) & (t < 7000)
    ids = np.flatnonzero(active & ~held)
    extra = raised(drive, roots[ids], origin)
    # Keep an occasional upright stand amid the lower sweeping individuals.
    # The per-root seed is immutable across all cameras, lighting and LODs.
    keep = roots["seed"][ids] % 7 == 0
    changed = np.zeros(len(roots), bool)
    changed[ids] = ~(extra | keep)
    family = np.array([k[2] for k in names])
    stats = {
        "in_range": int(active.sum()),
        "v9_holds": int(held.sum()),
        "in_range_v9_holds": int((held & active).sum()),
        "beam_keep_edge": int(extra.sum()),
        "variety_keep_edge": int((keep & ~extra).sum()),
        "changed": int(changed.sum()),
        "timed_m": [float(t[changed].min()), float(t[changed].max())],
        "families": {
            kind: [
                int((changed & (family == kind) & (roots["model"] == i)).sum())
                for i in (24, 25)
            ]
            for kind in ("proposal", "habitat")
        },
    }
    return changed, stats, ids[extra]


def packets(names, mask):
    result = {}
    for file, i, _ in sorted(names[j] for j in np.flatnonzero(mask)):
        result.setdefault(file, []).append(i)
    return result


def resolve(rows, names, held):
    require(
        all(
            isinstance(f, str)
            and isinstance(ids, list)
            and all(type(i) is int and i >= 0 for i in ids)
            for f, ids in rows.items()
        ),
        "Invalid packet row",
    )
    selected = {(f, i) for f, ids in rows.items() for i in ids}
    mask = np.array([key[:2] in selected for key in names])
    require(
        mask.any() and packets(names, mask) == rows and not (mask & held).any(),
        "Changed, overlapping or unknown row",
    )
    return mask


def check(roots, changed, models):
    """Every packed and unquantized attachment, including tilted feet."""
    _, full = guard.contact_map(roots)
    edge, raw = read_edge(), kit.source()
    report = {}
    for j, n in enumerate(kit.PLANTS):
        old = kit.baseline(raw, n)
        kit.validate(n, old, models[n])
        require(
            [len(m["indices"]) // 3 for m in models[n]] == list(LEVELS),
            "Changed LOD budget",
        )
        require(
            np.array_equal(sector.supports(old), sector.supports(models[n])),
            "Contact changed",
        )
        baseline = np.vstack([kit.arrays(m)[0] for m in old])
        trial = np.vstack([kit.arrays(m)[0] for m in models[n]])
        ids = np.flatnonzero(changed & (roots["model"] == j + 24))
        margins = []
        delta = np.zeros(3)
        for start in range(0, len(ids), 256):
            ix = ids[start : start + 256]
            for mat in (full[ix], guard.transforms(roots[ix])):
                margins.append(sector.audit(trial, baseline, roots[ix], mat))
                for k in range(3):
                    before = kit.arrays(edge[n][k])[0] @ mat[:, 2, :].T
                    after = kit.arrays(models[n][k])[0] @ mat[:, 2, :].T
                    delta[k] = max(delta[k], np.abs(after.max(0) - before.max(0)).max())
                    require(after.min() >= -0.45, "Stem below road guard")
        require(delta.max() < 1e-6, "Changed transformed top")
        report[n] = {
            "roots": len(ids),
            "margins_m": np.vstack(margins).min(0).tolist(),
            "lod_top_delta_m": delta.tolist(),
            "contact_samples": len(sector.supports(old)),
        }
    return report


def encode(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def prepare():
    data = records()
    roots, names, held = data[:3]
    changed, stats, extra = choose(*data)
    models = variant()
    stats["bounds"] = check(roots, changed, models)
    files = sector.bundle(models)
    output = {HOME / "kit" / n: v for n, v in files.items()}
    pins = {
        "v9_sha256": kit.V9_SHA,
        "edge_sha256": EDGE,
        "holds_sha256": HOLDS,
        "kit_sha256": kit.sha(files["hashes.json"]),
    }
    selection = dict(**pins, packets=packets(names, changed))
    require(
        np.array_equal(changed, resolve(selection["packets"], names, held)),
        "Row roundtrip changed",
    )
    output[HOME / "select.json"] = encode(selection)
    stats["additional_edge_beam_rows"] = sorted(names[j] for j in extra)
    report = dict(**pins, select_sha256=kit.sha(encode(selection)), **stats)
    output[HOME / "receipt.json"] = encode(report)
    for path, blob in output.items():
        require(
            not path.exists() or path.read_bytes() == blob,
            "Keep prior ridge registration",
        )
    for path, blob in output.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
    print({k: v for k, v in report.items() if k != "additional_edge_beam_rows"})
    return report


if __name__ == "__main__":
    prepare()
