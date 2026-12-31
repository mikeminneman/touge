"""Section A only. Broad scrub with linked feet and separated shoots.

Fixed Nagao anchors and cutout textures. Geometry uses local ESU metres
internally and the original viewer centimetre convention on disk.
"""

import json
from math import atan2, cos
from random import Random

import numpy as np

from integrations import sky_bamboo as kit
from integrations import sky_bamboo_guard as guard
from integrations.growth_audit_source import transforms
from integrations.growth_sites import require
from scripts.growth_view import encode_patch

AREA = kit.WORK / "lab/sectors/a"
HOME = kit.LAB / "sector-a"
PACK = "d0fe5d47b449035b7879bfb076cb20cceebb35b790d01265fe51892af8c9bf5c.bin"
SOURCE = "f2f5e94b128145ad648e7bfab20cde95c464f97b710c183c269836be2da7f6f5"
RECEIPT = "8c6437fd6d969cec8da42982ce4559dadfbeb7d6cc72b97cddf4ced2be72ed2c"
# Each plant has several deliberately separated forks. The existing ESU yaw
# exposes their high flank, recess or broad plane differently at each root.
CROWNS = {
    "Bamboo": (
        1.0,
        0.86,
        0.49,
        0.96,
        0.76,
        0.86,
        0.61,
        0.76,
        0.74,
        0.51,
        0.46,
        0.91,
        0.53,
        0.38,
        0.88,
        0.68,
        0.54,
        0.43,
        0.46,
        0.72,
        0.62,
        0.87,
        0.41,
        0.54,
    ),
    "Coppice": (
        1.0,
        0.54,
        0.66,
        0.94,
        0.88,
        0.63,
        0.52,
        0.60,
        0.72,
        0.58,
        0.35,
        0.53,
        0.85,
        0.39,
        0.64,
        0.80,
        0.48,
        0.69,
        0.39,
        0.85,
        0.58,
        0.74,
        0.39,
        0.59,
    ),
}


def inputs():
    """Match every sector A transform to one exact packed row."""
    source = kit.checked(AREA / "plants.jsonl", SOURCE)
    kit.checked(AREA / "receipt.json", RECEIPT)
    source = [json.loads(s) for s in source.splitlines()]
    index = {encode_patch(p): p for p in source}
    data = guard.packet({"file": PACK, "compressed": True, "size": 721 * 36})
    packed = np.frombuffer(data, dtype=guard.DTYPE)
    require(
        len(index) == len(packed) == 721
        and {row.tobytes() for row in packed} == set(index),
        "Changed sector rows",
    )
    records = [index[p.tobytes()] for p in packed]
    require(
        [int((packed["model"] == i).sum()) for i in (24, 25, 26)] == [335, 176, 210],
        "Missing sector A species",
    )
    return records, packed


def station(planes, angle, z, reach):
    """Fit both the old lateral waist and the upper convex silhouette."""
    p = kit.inside(planes, angle, 0.97, reach)
    if z > 0.97:
        q = kit.inside(planes, angle, z, reach)
        if np.linalg.norm(q[:2]) < np.linalg.norm(p[:2]):
            p = q
    p[2] = z
    return p


def spray(name, i, src, planes):
    bamboo = name == "Bamboo"
    rng = Random((18800 if bamboo else 32720) + i)
    foot, leader = src[i, 0], src[0, -1]
    theta = atan2(*foot.mean(0)[1::-1])
    elevation = leader[0, 2] * CROWNS[name][i]
    side_shoot = i in (
        {2, 6, 7, 9, 10, 12, 13, 17, 18, 22}
        if bamboo
        else {1, 2, 5, 6, 8, 10, 13, 16, 18, 22}
    )
    # Side shoots keep foliage close to ground. Broader, leaning lower
    # coppice bows turn into three unequal forks. Bamboo has offset leaders
    # with shorter fans at the inside of the cut.
    bend = (0.52 if bamboo else 0.64) * cos(theta - 0.3) + rng.uniform(-0.22, 0.19)
    half = (1.16 if bamboo else 1.03) + rng.uniform(-0.24, 0.18)
    radius = 0.994 if i < 8 else rng.uniform(0.77, 0.998)
    stem = np.array([foot.copy()] + [np.zeros((2, 3)) for _ in range(3)])
    basal = rng.uniform(0.08, 0.155)
    if i >= 8:
        basal += rng.uniform(0, 0.22)
    for j, sign in enumerate((-1, 1)):
        toe = theta + sign * half + rng.uniform(-0.32, 0.42)
        lift = 0.115 + 0.09 * cos(i * 0.82) if sign * (i % 3 - 1) > 0 else 0
        knee = min(elevation * 0.45, basal + rng.uniform(-0.028, 0.029) + lift)
        stem[1, j] = station(planes, toe, knee, radius)
        az = theta + bend * 0.67 + sign * half * rng.uniform(0.76, 1.02)
        height = elevation * rng.uniform(0.52, 0.70)
        stem[2, j] = station(planes, az, height, rng.uniform(0.90, 0.995))
        top = elevation * (1 - rng.uniform(0, 0.245))
        az = theta + bend + sign * half * rng.uniform(0.50, 1.05) + 0.24 * cos(i * 0.68)
        stem[3, j] = (
            leader[j] if not i else station(planes, az, top, rng.uniform(0.905, 0.998))
        )
    # Unequal half angles, broad low fans and complete spear tips. At the
    # first bend map live tissue across the ends of the foot.
    layer = (i + i // 3) % 2
    width = [0.35, 0.24 if side_shoot else 0.33, 0.46, 0.486]
    tex = np.zeros((4, 2, 2))
    v = [0.96, 0.54 if side_shoot else 0.69, 0.37, 0.012]
    for j, sign in enumerate((-1, 1)):
        for k in range(4):
            tex[k, j] = [
                0.5 * (layer + 0.5 + sign * width[k] * (-1 if i % 3 else 1)),
                0.5 * (kit.PLANTS.index(name) + v[k]),
            ]
    return stem, tex


def shape(name, original):
    planes = kit.hull(original)
    root = kit.arrays(original[0])[0].reshape(24, 4, 2, 3)
    sprites = [spray(name, i, root, planes) for i in range(24)]
    result = []
    for lod, indices in enumerate(
        (list(range(24)), list(range(14)), list(kit.FAR[name]))
    ):
        pos, uv, tri = [], [], []
        for i in indices:
            x, t = sprites[i]
            if lod:
                x = x[[0, 1, 3]]
                t = t[[0, 1, 3]]
            if lod == 2:
                center = (np.floor(t[:, :, 0] * 2) + 0.5) * 0.5
                t[:, :, 0] = center + 0.79 * (t[:, :, 0] - center)
            start = len(pos)
            pos.extend(x.reshape(-1, 3))
            uv.extend(t.reshape(-1, 2))
            for k in range(start, len(pos) - 2, 2):
                tri.extend((k, k + 2, k + 1, k + 1, k + 2, k + 3))
        result.append(
            {
                "pos": np.round(np.asarray(pos) * 100, 5).tolist(),
                "uv": np.round(uv, 8).tolist(),
                "indices": tri,
            }
        )
    kit.validate(name, original, result)
    return result


def audit(cloud, reference, rows, transforms):
    old = reference @ transforms.transpose(0, 2, 1)
    now = cloud @ transforms.transpose(0, 2, 1)
    radius = np.linalg.norm(now[:, :, :2], axis=2).max(1)
    top = now[:, :, 2].max(1)
    base = now[:, :, 2].min(1)
    margin = np.column_stack(
        [
            rows["radius"] - radius,
            rows["height"] - top,
            np.linalg.norm(old[:, :, :2], axis=2).max(1) - radius,
            old[:, :, 2].max(1) - top,
            base - old[:, :, 2].min(1),
        ]
    )
    require(
        np.min(margin[:, :2]) >= 0 and np.min(margin[:, 2:]) >= -1e-7,
        "Escaped a V9 sector volume",
    )
    return margin


def verify(records, packed, variant):
    files = kit.source()
    raw = (
        transforms([x[2:12] for x in records])[:, 3:]
        .reshape(-1, 3, 3)
        .transpose(0, 2, 1)
    )
    coded = guard.transforms(packed)
    report = {}
    for j, name in enumerate(kit.PLANTS):
        take = packed["model"] == j + 24
        ref = kit.baseline(files, name)
        kit.validate(name, ref, variant[name])
        original = np.vstack([kit.arrays(m)[0] for m in ref])
        cloud = np.vstack([kit.arrays(m)[0] for m in variant[name]])
        margin = np.vstack(
            [
                audit(cloud, original, packed[take], basis[take])
                for basis in (raw, coded)
            ]
        )
        report[name] = {"plants": int(take.sum()), "margins": margin.min(0).tolist()}
    return report


FIRST = "769c10de9de06fed4ab8b3185deba80da4d1d1541ec64a447e4dcc20d2e0d877"


def variant():
    files = kit.source()
    return {name: shape(name, kit.baseline(files, name)) for name in kit.PLANTS}


def supports(lods):
    """Compare full basal edges at all section A audit sampling positions."""
    result = []
    for m in lods:
        v, _, faces = kit.arrays(m)
        for a, b in ((0, 1), (1, 2), (2, 0)):
            left, right = v[faces[:, a]], v[faces[:, b]]
            take = (left[:, 2] < 0) & (right[:, 2] < 0)
            for t in (0, 0.25, 0.5, 0.75, 1):
                result.append(left[take] * (1 - t) + right[take] * t)
    return np.unique(np.vstack(result).round(9), axis=0)


def replay(models):
    from io import BytesIO

    from integrations import growth_limits, growth_surface
    from integrations import sector_a_check as check
    from integrations import sector_a_views as views

    items, packed = inputs()
    envelope = verify(items, packed, models)
    rows = np.load(BytesIO(kit.checked(AREA / "first.npy", FIRST)))
    d, u, prior = check.fit.read()
    records = check.fit.records(d, rows)
    require(sorted(items) == sorted(records), "Proposal changed since fit")
    clouds, feet, cost = check.geometry()
    for name in kit.PLANTS:
        key = "touge_hedge_" + name.lower()
        lods = models[name]
        pts = supports(lods)
        require(np.array_equal(pts, feet[key]), "Changed stem support samples")
        clouds[key] = np.unique(np.vstack([kit.arrays(m)[0] for m in lods]), axis=0)
        require(
            cost[key] == [len(m["indices"]) // 3 for m in lods],
            "Changed triangle count",
        )
    with growth_surface.open_surface(directory=HOME / "sampler") as query:
        geometry = check.confirm(
            d, u, prior, rows, records, query, (clouds, feet, cost)
        )
    ready, counts, margins = views.visible(d, rows, growth_limits.load())
    require(np.array_equal(ready, rows), "A required opening is obstructed")
    return {
        "packet": PACK,
        "source": SOURCE,
        "receipt": RECEIPT,
        "first": FIRST,
        "envelope": envelope,
        "geometry": geometry,
        "replay": counts,
        "clearance_m": margins,
        "triangles": cost,
        "station_segments": len(views.screens()[1]),
        "ray_batches": views.turf.BATCHES,
    }


def bundle(models):
    """Identical texture bytes. Only the six original geometry files may change."""
    files = kit.source()
    for name in kit.PLANTS:
        kit.validate(name, kit.baseline(files, name), models[name])
        for i, mesh in enumerate(models[name]):
            files[f"{name}/grass-{i}.json"] = json.dumps(
                mesh, separators=(",", ":"), allow_nan=False
            ).encode()
    pins = {k: kit.sha(v) for k, v in files.items()}
    files["hashes.json"] = (json.dumps(pins, sort_keys=True, indent=2) + "\n").encode()
    return files


def prepare():
    models = variant()
    report = replay(models)
    files = bundle(models)
    sha = kit.sha(files["hashes.json"])
    report["kit"] = sha
    report["wind"] = False
    report["binding"] = {"file": PACK, "models": [24, 25], "holds": []}
    out = {HOME / "kit" / name: data for name, data in files.items()}
    out[HOME / "receipt.json"] = (
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()
    for path, data in out.items():
        require(
            not path.exists() or path.read_bytes() == data,
            "Retain reviewed regional kit",
        )
    for path, data in out.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    return sha


if __name__ == "__main__":
    print(prepare())
